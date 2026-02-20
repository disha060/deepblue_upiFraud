const { getRedisClient } = require('../config/redis');
const PaymentRequest = require('../models/PaymentRequest');
const GraphDetectionService = require('./GraphDetectionService');

class SenderRiskHistoryService {
  constructor() {
    this.redis = null;
    this.initRedis();
  }

  async initRedis() {
    try {
      this.redis = getRedisClient();
    } catch (error) {
      console.error('SenderRiskHistoryService: Failed to get Redis client:', error.message);
    }
  }

  /**
   * Get comprehensive risk history for a sender VPA
   */
  async getSenderRiskProfile(senderVPA, recipientVPA) {
    try {
      // Get multiple risk factors in parallel
      const [
        flaggedRequests,
        suspiciousActivity,
        graphRisk,
        recentRequests
      ] = await Promise.all([
        this.getFlaggedRequestsCount(senderVPA),
        this.getSuspiciousActivity(senderVPA),
        this.getGraphRiskLevel(senderVPA),
        this.getRecentRequests(senderVPA)
      ]);

      // Calculate overall sender risk score
      const senderRiskScore = this.calculateSenderRiskScore({
        flaggedRequests,
        suspiciousActivity,
        graphRisk,
        recentRequests
      });

      return {
        senderVPA: senderVPA.toLowerCase(),
        riskProfile: {
          flaggedRequests,
          suspiciousActivity,
          graphRisk,
          recentRequestCount: recentRequests,
          overallRiskScore: senderRiskScore,
          riskLevel: this.getRiskLevelFromScore(senderRiskScore)
        },
        // Additional context
        details: {
          lastActivity: await this.getLastActivityTime(senderVPA),
          requestFrequency: this.getRequestFrequency(recentRequests),
          connectedDevices: await this.getConnectedDevices(senderVPA)
        }
      };
    } catch (error) {
      console.error('SenderRiskHistoryService: Error getting sender risk profile:', error.message);
      return {
        senderVPA: senderVPA.toLowerCase(),
        riskProfile: {
          flaggedRequests: 0,
          suspiciousActivity: { totalActivities: 0 },
          graphRisk: { riskLevel: 'UNKNOWN' },
          recentRequestCount: 0,
          overallRiskScore: 0,
          riskLevel: 'UNKNOWN'
        },
        error: error.message
      };
    }
  }

  /**
   * Count previously flagged requests from this sender
   */
  async getFlaggedRequestsCount(senderVPA) {
    try {
      const count = await PaymentRequest.countDocuments({
        senderVPA: senderVPA.toLowerCase(),
        $or: [
          { 'fraudAnalysis.isSuspicious': true },
          { riskLevel: { $in: ['HIGH', 'CRITICAL'] } }
        ]
      });
      return count;
    } catch (error) {
      console.error('SenderRiskHistoryService: Error counting flagged requests:', error.message);
      return 0;
    }
  }

  /**
   * Get suspicious activity summary for sender
   */
  async getSuspiciousActivity(senderVPA) {
    try {
      const SuspiciousBusinessMonitor = require('./SuspiciousBusinessMonitor');
      return await SuspiciousBusinessMonitor.getSuspiciousActivitySummary(senderVPA);
    } catch (error) {
      console.error('SenderRiskHistoryService: Error getting suspicious activity:', error.message);
      return { totalActivities: 0 };
    }
  }

  /**
   * Get graph-based risk level for sender
   */
  async getGraphRiskLevel(senderVPA) {
    try {
      if (!GraphDetectionService || !GraphDetectionService.calculateGraphRiskScore) {
        return { riskLevel: 'UNKNOWN', riskScore: 0 };
      }
      
      const graphAnalysis = await GraphDetectionService.calculateGraphRiskScore({
        recipientVPA: senderVPA,
        userId: null, // Not available in this context
        deviceId: null // Not available in this context
      });
      
      const riskScore = graphAnalysis.graphScore || 0;
      const riskLevel = this.getRiskLevelFromScore(riskScore);

      return {
        riskLevel: riskLevel,
        riskScore: riskScore,
        muleAccount: graphAnalysis.details?.muleAccount?.isMuleAccount || false,
        fraudRing: graphAnalysis.details?.fraudRing?.isInFraudRing || false,
        sharedDevice: graphAnalysis.details?.sharedDevice?.isSharedDevice || false
      };
    } catch (error) {
      console.error('SenderRiskHistoryService: Error getting graph risk:', error.message);
      return { riskLevel: 'UNKNOWN', riskScore: 0 };
    }
  }

  /**
   * Get count of recent requests from sender (last 24 hours)
   */
  async getRecentRequests(senderVPA) {
    try {
      const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000);
      return await PaymentRequest.countDocuments({
        senderVPA: senderVPA.toLowerCase(),
        requestedAt: { $gte: yesterday }
      });
    } catch (error) {
      console.error('SenderRiskHistoryService: Error getting recent requests:', error.message);
      return 0;
    }
  }

  /**
   * Get last activity time for sender
   */
  async getLastActivityTime(senderVPA) {
    try {
      const lastRequest = await PaymentRequest.findOne({
        senderVPA: senderVPA.toLowerCase()
      }).sort({ requestedAt: -1 }).select('requestedAt');

      return lastRequest ? lastRequest.requestedAt : null;
    } catch (error) {
      console.error('SenderRiskHistoryService: Error getting last activity:', error.message);
      return null;
    }
  }

  /**
   * Get connected devices count (simplified)
   */
  async getConnectedDevices(senderVPA) {
    // This would typically query the transaction/device history
    // For now, return a simplified response
    try {
      const uniqueDevices = await PaymentRequest.distinct('device', {
        senderVPA: senderVPA.toLowerCase()
      });
      return {
        count: uniqueDevices.filter(d => d).length,
        isShared: uniqueDevices.filter(d => d).length > 1
      };
    } catch (error) {
      return { count: 1, isShared: false };
    }
  }

  /**
   * Calculate overall sender risk score
   */
  calculateSenderRiskScore(data) {
    let score = 0;

    // Flagged requests (0-35 points)
    score += Math.min(data.flaggedRequests * 15, 35);

    // Suspicious activity (0-30 points)
    if (data.suspiciousActivity?.totalActivities) {
      score += Math.min(data.suspiciousActivity.totalActivities * 8, 30);
    }

    // Graph risk (mule account and fraud ring)
    if (data.graphRisk?.muleAccount) {
      score += 25;
    }
    if (data.graphRisk?.fraudRing) {
      score += 35;
    }

    // High frequency (0-15 points)
    if (data.recentRequests > 10) {
      score += 15;
    } else if (data.recentRequests > 5) {
      score += 8;
    }

    return Math.min(score, 100);
  }

  /**
   * Get risk level from score
   */
  getRiskLevelFromScore(score) {
    if (score >= 85) return 'CRITICAL';
    if (score >= 65) return 'HIGH';
    if (score >= 35) return 'MEDIUM';
    if (score >= 15) return 'LOW';
    return 'MINIMAL';
  }

  /**
   * Get request frequency description
   */
  getRequestFrequency(recentCount) {
    if (recentCount === 0) return 'No recent activity';
    if (recentCount <= 2) return 'Low';
    if (recentCount <= 5) return 'Moderate';
    if (recentCount <= 10) return 'High';
    return 'Very High (Potential Bot)';
  }

  /**
   * Record a suspicious request for future tracking
   */
  async recordSuspiciousRequest(senderVPA, riskData) {
    if (!this.redis) {
      await this.initRedis();
    }

    if (!this.redis) return;

    try {
      const key = `suspicious:${senderVPA}:requests`;
      await this.redis.lpush(key, JSON.stringify({
        ...riskData,
        timestamp: new Date().toISOString()
      }));
      // Keep only last 100
      await this.redis.ltrim(key, 0, 99);
      // Expire after 30 days
      await this.redis.expire(key, 30 * 24 * 60 * 60);
    } catch (error) {
      console.error('SenderRiskHistoryService: Error recording suspicious request:', error.message);
    }
  }
}

module.exports = new SenderRiskHistoryService();
