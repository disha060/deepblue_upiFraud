const { getRedisClient } = require('../config/redis');

// Rate limiting configuration
const RATE_LIMITS = {
  // Max payment requests per hour per sender VPA
  MAX_REQUESTS_PER_HOUR: parseInt(process.env.MAX_REQUESTS_PER_HOUR) || 10,
  
  // Max high-risk requests per day per sender VPA
  MAX_HIGH_RISK_PER_DAY: parseInt(process.env.MAX_HIGH_RISK_PER_DAY) || 5,
  
  // Max requests per hour per recipient (to prevent spam to victims)
  MAX_RECIPIENT_REQUESTS_PER_HOUR: parseInt(process.env.MAX_RECIPIENT_REQUESTS_PER_HOUR) || 20
};

class RateLimitService {
  constructor() {
    this.redis = null;
    this.initRedis();
  }

  async initRedis() {
    try {
      this.redis = getRedisClient();
    } catch (error) {
      console.error('RateLimitService: Failed to get Redis client:', error.message);
    }
  }

  /**
   * Check if sender has exceeded hourly rate limit
   */
  async checkSenderRateLimit(senderVPA) {
    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) {
      // If Redis is not available, allow the request (fail-open)
      console.warn('RateLimitService: Redis not available, allowing request');
      return { allowed: true, remaining: 999, resetIn: 3600 };
    }

    const key = `ratelimit:sender:${senderVPA}:hourly`;
    return await this.incrementAndCheck(key, RATE_LIMITS.MAX_REQUESTS_PER_HOUR, 3600);
  }

  /**
   * Check if sender has exceeded high-risk daily limit
   */
  async checkHighRiskRateLimit(senderVPA, riskLevel) {
    // Only check for MEDIUM, HIGH, CRITICAL
    if (!['MEDIUM', 'HIGH', 'CRITICAL'].includes(riskLevel)) {
      return { allowed: true, remaining: 999, resetIn: 86400 };
    }

    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) {
      return { allowed: true, remaining: 999, resetIn: 86400 };
    }

    const key = `ratelimit:sender:${senderVPA}:highrisk:daily`;
    return await this.incrementAndCheck(key, RATE_LIMITS.MAX_HIGH_RISK_PER_DAY, 86400);
  }

  /**
   * Check if recipient has exceeded hourly rate limit (prevent spam to victims)
   */
  async checkRecipientRateLimit(recipientVPA) {
    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) {
      return { allowed: true, remaining: 999, resetIn: 3600 };
    }

    const key = `ratelimit:recipient:${recipientVPA}:hourly`;
    return await this.incrementAndCheck(key, RATE_LIMITS.MAX_RECIPIENT_REQUESTS_PER_HOUR, 3600);
  }

  /**
   * Increment counter and check if within limit
   */
  async incrementAndCheck(key, maxLimit, ttlSeconds) {
    try {
      const current = await this.redis.incr(key);
      
      // Set expiry on first request
      if (current === 1) {
        await this.redis.expire(key, ttlSeconds);
      }

      const remaining = Math.max(0, maxLimit - current);
      const ttl = await this.redis.ttl(key);
      
      return {
        allowed: current <= maxLimit,
        current,
        remaining,
        resetIn: ttl > 0 ? ttl : ttlSeconds,
        limit: maxLimit
      };
    } catch (error) {
      console.error('RateLimitService: Error checking rate limit:', error.message);
      // Fail-open on error
      return { allowed: true, remaining: 999, resetIn: ttlSeconds };
    }
  }

  /**
   * Get current rate limit status for a sender
   */
  async getSenderStatus(senderVPA) {
    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) {
      return null;
    }

    try {
      const hourlyKey = `ratelimit:sender:${senderVPA}:hourly`;
      const highRiskKey = `ratelimit:sender:${senderVPA}:highrisk:daily`;

      const [hourly, highRisk] = await Promise.all([
        this.redis.get(hourlyKey),
        this.redis.get(highRiskKey)
      ]);

      return {
        hourlyRequests: parseInt(hourly) || 0,
        hourlyLimit: RATE_LIMITS.MAX_REQUESTS_PER_HOUR,
        highRiskRequests: parseInt(highRisk) || 0,
        highRiskLimit: RATE_LIMITS.MAX_HIGH_RISK_PER_DAY
      };
    } catch (error) {
      console.error('RateLimitService: Error getting sender status:', error.message);
      return null;
    }
  }

  /**
   * Record a high-risk request (for tracking)
   */
  async recordHighRiskRequest(senderVPA) {
    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) return;

    try {
      const key = `ratelimit:sender:${senderVPA}:highrisk:daily`;
      await this.redis.incr(key);
      // Ensure TTL is set
      const ttl = await this.redis.ttl(key);
      if (ttl === -1) {
        await this.redis.expire(key, 86400); // 24 hours
      }
    } catch (error) {
      console.error('RateLimitService: Error recording high-risk request:', error.message);
    }
  }

  /**
   * Get rate limit info to include in payment request response
   */
  async getRateLimitInfo(senderVPA, recipientVPA) {
    const [senderHourly, recipientHourly, senderStatus] = await Promise.all([
      this.checkSenderRateLimit(senderVPA),
      this.checkRecipientRateLimit(recipientVPA),
      this.getSenderStatus(senderVPA)
    ]);

    return {
      senderRateLimit: senderHourly,
      recipientRateLimit: recipientHourly,
      senderStatus
    };
  }
}

module.exports = new RateLimitService();
