/**
 * Graph-Based Fraud Detection Service
 * 
 * This service provides graph-based fraud detection using MongoDB aggregations.
 * It detects:
 * - Fraud rings (multiple users paying to same payees)
 * - Mule accounts (receiving from many users)
 * - Shared devices (multiple users on same device)
 * 
 * This is a fallback when Neo4j is not available,
 * but provides similar functionality using MongoDB.
 */

const Transaction = require('../models/Transaction');
const User = require('../models/User');

class GraphDetectionService {
  constructor() {
    this.isAvailable = true;
  }

  /**
   * Detect if a payee is a potential mule account
   * (receives from many different users)
   */
  async detectMuleAccount(recipientVPA) {
    try {
      const pipeline = [
        {
          $match: {
            recipientVPA: recipientVPA,
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: '$userId',
            count: { $sum: 1 },
            totalAmount: { $sum: '$amount' }
          }
        },
        {
          $count: 'uniqueSenders'
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      const uniqueSenders = result.length > 0 ? result[0].uniqueSenders : 0;

      // Calculate risk score based on number of unique senders
      let riskScore = 0;
      if (uniqueSenders > 10) riskScore = 80;
      else if (uniqueSenders > 5) riskScore = 60;
      else if (uniqueSenders > 2) riskScore = 40;
      else riskScore = 10;

      return {
        isMuleAccount: uniqueSenders > 5,
        uniqueSenders,
        riskScore,
        factors: uniqueSenders > 5 ? ['multiple_senders'] : []
      };
    } catch (error) {
      console.error('[Graph] Error detecting mule account:', error);
      return { isMuleAccount: false, uniqueSenders: 0, riskScore: 0 };
    }
  }

  /**
   * Detect fraud rings - users who paid to same set of payees
   */
  async detectFraudRing(userId) {
    try {
      // Get user's payees
      const userPayees = await Transaction.distinct('recipientVPA', {
        userId: userId,
        status: { $in: ['completed', 'pending'] }
      });

      if (userPayees.length === 0) {
        return { isInFraudRing: false, ringSize: 0, riskScore: 0 };
      }

      // Find other users who paid to at least 2 of the same payees
      const pipeline = [
        {
          $match: {
            userId: { $ne: userId },
            recipientVPA: { $in: userPayees },
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: '$userId',
            commonPayees: { $addToSet: '$recipientVPA' }
          }
        },
        {
          $project: {
            userId: '$_id',
            commonPayees: 1,
            commonCount: { $size: '$commonPayees' }
          }
        },
        {
          $match: {
            commonCount: { $gte: 2 }  // At least 2 common payees
          }
        },
        {
          $count: 'potentialRingMembers'
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      const ringSize = result.length > 0 ? result[0].potentialRingMembers : 0;

      let riskScore = 0;
      if (ringSize > 5) riskScore = 80;
      else if (ringSize > 2) riskScore = 60;
      else if (ringSize > 0) riskScore = 40;

      return {
        isInFraudRing: ringSize > 2,
        ringSize,
        riskScore,
        factors: ringSize > 0 ? ['shared_payees'] : []
      };
    } catch (error) {
      console.error('[Graph] Error detecting fraud ring:', error);
      return { isInFraudRing: false, ringSize: 0, riskScore: 0 };
    }
  }

  /**
   * Detect shared devices - multiple users on same device
   */
  async detectSharedDevice(userId, deviceId) {
    try {
      if (!deviceId) {
        return { isSharedDevice: false, sharedUsers: 0, riskScore: 0 };
      }

      // Find users who have transactions from same device
      const pipeline = [
        {
          $match: {
            deviceId: deviceId,
            userId: { $ne: userId },
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: null,
            uniqueUsers: { $addToSet: '$userId' }
          }
        },
        {
          $project: {
            sharedUsers: { $size: '$uniqueUsers' }
          }
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      const sharedUsers = result.length > 0 ? result[0].sharedUsers : 0;

      let riskScore = 0;
      if (sharedUsers > 3) riskScore = 70;
      else if (sharedUsers > 1) riskScore = 50;
      else if (sharedUsers > 0) riskScore = 20;

      return {
        isSharedDevice: sharedUsers > 1,
        sharedUsers,
        riskScore,
        factors: sharedUsers > 0 ? ['shared_device'] : []
      };
    } catch (error) {
      console.error('[Graph] Error detecting shared device:', error);
      return { isSharedDevice: false, sharedUsers: 0, riskScore: 0 };
    }
  }

  /**
   * Calculate transaction graph risk score
   */
  async calculateGraphRiskScore(transactionData) {
    const { userId, recipientVPA, deviceId } = transactionData;

    console.log('[Graph] Calculating graph-based risk score...');

    // Run checks in parallel
    const [muleResult, fraudRingResult, sharedDeviceResult] = await Promise.all([
      this.detectMuleAccount(recipientVPA),
      this.detectFraudRing(userId),
      this.detectSharedDevice(userId, deviceId)
    ]);

    // Combine scores
    let totalScore = 0;
    const factors = [];

    if (muleResult.riskScore > 0) {
      totalScore += muleResult.riskScore;
      factors.push(...muleResult.factors);
    }

    if (fraudRingResult.riskScore > 0) {
      totalScore += fraudRingResult.riskScore;
      factors.push(...fraudRingResult.factors);
    }

    if (sharedDeviceResult.riskScore > 0) {
      totalScore += sharedDeviceResult.riskScore;
      factors.push(...sharedDeviceResult.factors);
    }

    // Cap at 100
    totalScore = Math.min(totalScore, 100);

    return {
      graphScore: totalScore,
      factors: [...new Set(factors)], // Remove duplicates
      details: {
        muleAccount: muleResult,
        fraudRing: fraudRingResult,
        sharedDevice: sharedDeviceResult
      },
      isSuspicious: totalScore > 30
    };
  }

  /**
   * Get all potential mule accounts in the system
   */
  async getAllMuleAccounts(minSenders = 5) {
    try {
      const pipeline = [
        {
          $match: {
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: '$recipientVPA',
            senderCount: { $addToSet: '$userId' },
            transactionCount: { $sum: 1 },
            totalAmount: { $sum: '$amount' }
          }
        },
        {
          $project: {
            recipientVPA: '$_id',
            senderCount: { $size: '$senderCount' },
            transactionCount: 1,
            totalAmount: 1
          }
        },
        {
          $match: {
            senderCount: { $gte: minSenders }
          }
        },
        {
          $sort: { senderCount: -1 }
        },
        {
          $limit: 20
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      return result;
    } catch (error) {
      console.error('[Graph] Error getting mule accounts:', error);
      return [];
    }
  }

  /**
   * Get all fraud rings in the system
   */
  async getAllFraudRings() {
    try {
      // This is a simplified detection
      const pipeline = [
        {
          $match: {
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: { payee: '$recipientVPA', user: '$userId' },
            count: { $sum: 1 }
          }
        },
        {
          $group: {
            _id: '$_id.payee',
            users: { $addToSet: '$_id.user' }
          }
        },
        {
          $project: {
            recipientVPA: '$_id',
            userCount: { $size: '$users' }
          }
        },
        {
          $match: {
            userCount: { $gte: 3 }
          }
        },
        {
          $sort: { userCount: -1 }
        },
        {
          $limit: 20
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      return result;
    } catch (error) {
      console.error('[Graph] Error getting fraud rings:', error);
      return [];
    }
  }

  /**
   * Get all shared devices in the system
   */
  async getAllSharedDevices(minUsers = 2) {
    try {
      const pipeline = [
        {
          $match: {
            deviceId: { $exists: true, $ne: null },
            status: { $in: ['completed', 'pending'] }
          }
        },
        {
          $group: {
            _id: '$deviceId',
            users: { $addToSet: '$userId' },
            transactionCount: { $sum: 1 }
          }
        },
        {
          $project: {
            deviceId: '$_id',
            userCount: { $size: '$users' },
            transactionCount: 1
          }
        },
        {
          $match: {
            userCount: { $gte: minUsers }
          }
        },
        {
          $sort: { userCount: -1 }
        },
        {
          $limit: 20
        }
      ];

      const result = await Transaction.aggregate(pipeline);
      return result;
    } catch (error) {
      console.error('[Graph] Error getting shared devices:', error);
      return [];
    }
  }
}

// Export singleton instance
module.exports = new GraphDetectionService();
