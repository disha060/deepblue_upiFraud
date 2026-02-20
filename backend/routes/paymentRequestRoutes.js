const express = require('express');
const router = express.Router();
const { protect } = require('../middleware/auth');
const PaymentRequest = require('../models/PaymentRequest');
const RiskScoringEngine = require('../services/RiskScoringEngine');
const BusinessVerificationService = require('../services/BusinessVerificationService');
const SuspiciousBusinessMonitor = require('../services/SuspiciousBusinessMonitor');
const SenderRiskHistoryService = require('../services/SenderRiskHistoryService');
const RateLimitService = require('../services/RateLimitService');
const speakeasy = require('speakeasy');
const crypto = require('crypto');

// GET /api/payment-requests
// Get payment requests for the authenticated user with optional filtering
router.get('/', protect, async (req, res) => {
  try {
    const userId = req.user.id;
    const { filter = 'all' } = req.query;
    
    let query = { userId: userId };
    
    // Apply status filter
    if (filter !== 'all') {
      if (filter === 'pending') {
        query.status = 'pending';
        query.expiresAt = { $gte: new Date() }; // Not expired
      } else {
        query.status = filter;
      }
    } else {
      // For 'all' filter, exclude expired unless they were responded to
      query.$or = [
        { status: { $ne: 'pending' } },
        { status: 'pending', expiresAt: { $gte: new Date() } }
      ];
    }
    
    // Get payment requests for the user
    const paymentRequests = await PaymentRequest.find(query)
      .sort({ requestedAt: -1 })
      .limit(100); // Limit to 100 most recent

    const requestsWithRiskProfile = await Promise.all(
      paymentRequests.map(async (request) => {
        const riskProfile = await SenderRiskHistoryService.getSenderRiskProfile(request.senderVPA);
        return {
          ...request.toObject(),
          senderRiskProfile: riskProfile,
        };
      })
    );

    res.json({
      success: true,
      count: requestsWithRiskProfile.length,
      requests: requestsWithRiskProfile
    });
  } catch (error) {
    console.error('Error fetching payment requests:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while fetching payment requests',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// GET /api/payment-requests/pending
// Get all pending payment requests for the authenticated user
router.get('/pending', protect, async (req, res) => {
  try {
    const userId = req.user.id;
    
    // Get pending payment requests for the user
    const paymentRequests = await PaymentRequest.find({
      userId: userId,
      status: 'pending',
      expiresAt: { $gte: new Date() } // Not expired
    })
    .sort({ requestedAt: -1 })
    .limit(50); // Limit to 50 most recent

    res.json({
      success: true,
      count: paymentRequests.length,
      requests: paymentRequests
    });
  } catch (error) {
    console.error('Error fetching pending payment requests:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while fetching payment requests',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// POST /api/payment-requests
// Create a new payment request (typically called by external systems)
router.post('/', async (req, res) => {
  try {
    const { recipientVPA, senderVPA, amount, description } = req.body;

    if (!recipientVPA || !senderVPA || !amount) {
      return res.status(400).json({
        success: false,
        message: 'Recipient VPA, sender VPA, and amount are required'
      });
    }

    // --- RATE LIMITING START ---
    const senderRateLimit = await RateLimitService.checkSenderRateLimit(senderVPA);
    if (!senderRateLimit.allowed) {
      return res.status(429).json({
        success: false,
        message: 'Too many payment requests from this sender. Please try again later.',
        limitType: 'SENDER_HOURLY',
        retryAfter: senderRateLimit.resetIn
      });
    }

    const recipientRateLimit = await RateLimitService.checkRecipientRateLimit(recipientVPA);
    if (!recipientRateLimit.allowed) {
        return res.status(429).json({
            success: false,
            message: 'This recipient is receiving too many requests. Please try again later.',
            limitType: 'RECIPIENT_HOURLY',
            retryAfter: recipientRateLimit.resetIn
        });
    }
    // --- RATE LIMITING END ---

    // Find the user by their VPA
    const User = require('../models/User'); // Dynamically import to avoid circular dependency
    const user = await User.findOne({ 
      $or: [
        { upiId: recipientVPA.toLowerCase() },
        { email: recipientVPA.toLowerCase() }, // In case VPA is email-based
        { 'profile.upiId': recipientVPA.toLowerCase() }
      ]
    });

    if (!user) {
      return res.status(404).json({
        success: false,
        message: 'User not found for the specified VPA'
      });
    }

    // Analyze the payment request for potential fraud
    const fraudAnalysis = await analyzePaymentRequest(senderVPA, amount, description);

    // --- HIGH-RISK RATE LIMITING START ---
    const highRiskRateLimit = await RateLimitService.checkHighRiskRateLimit(senderVPA, fraudAnalysis.riskLevel);
    if (!highRiskRateLimit.allowed) {
        return res.status(429).json({
            success: false,
            message: 'Too many high-risk requests from this sender today. Please try again tomorrow.',
            limitType: 'SENDER_DAILY_HIGH_RISK',
            retryAfter: highRiskRateLimit.resetIn
        });
    }
    // --- HIGH-RISK RATE LIMITING END ---

    // Create a unique request ID
    const requestId = `REQ-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;

    // Create payment request that expires in 24 hours
    const expiresAt = new Date(Date.now() + 24 * 60 * 60 * 1000); // 24 hours

    const paymentRequest = new PaymentRequest({
      requestId,
      recipientVPA: recipientVPA.toLowerCase(),
      senderVPA: senderVPA.toLowerCase(),
      amount,
      description: description || '',
      userId: user._id,
      expiresAt,
      riskScore: fraudAnalysis.riskScore,
      riskLevel: fraudAnalysis.riskLevel,
      riskFactors: fraudAnalysis.riskFactors,
      fraudAnalysis: {
        isSuspicious: fraudAnalysis.isSuspicious,
        reason: fraudAnalysis.reason,
        details: fraudAnalysis.details
      }
    });

    await paymentRequest.save();

    res.status(201).json({
      success: true,
      message: 'Payment request created successfully',
      request: paymentRequest
    });
  } catch (error) {
    console.error('Error creating payment request:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while creating payment request',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// PUT /api/payment-requests/:id/respond
// Respond to a payment request (accept/reject)
router.put('/:id/respond', protect, async (req, res) => {
  try {
    const { id } = req.params;
    const { action } = req.body; // 'accept' or 'reject'

    if (!action || !['accept', 'reject'].includes(action)) {
      return res.status(400).json({
        success: false,
        message: 'Action is required and must be either "accept" or "reject"'
      });
    }

    const userId = req.user.id;

    // Find the payment request for this user
    const paymentRequest = await PaymentRequest.findOne({
      _id: id,
      userId: userId,
      status: 'pending'
    });

    if (!paymentRequest) {
      return res.status(404).json({
        success: false,
        message: 'Payment request not found or already responded to'
      });
    }

    // Check if the payment request has expired
    if (paymentRequest.expiresAt < new Date()) {
      paymentRequest.status = 'expired';
      await paymentRequest.save();
      return res.status(410).json({
        success: false,
        message: 'Payment request has expired'
      });
    }

    // Update the request status
    paymentRequest.status = action === 'accept' ? 'accepted' : 'rejected';
    paymentRequest.respondedAt = new Date();

    await paymentRequest.save();

    res.json({
      success: true,
      message: `Payment request ${action === 'accept' ? 'accepted' : 'rejected'} successfully`,
      request: paymentRequest
    });
  } catch (error) {
    console.error('Error responding to payment request:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while responding to payment request',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// POST /api/payment-requests/:id/process-payment
// Process an accepted payment request with password verification and 2FA for high-risk transactions
router.post('/:id/process-payment', protect, async (req, res) => {
  try {
    const { id } = req.params;
    const { password, twoFactorCode } = req.body;

    if (!password || typeof password !== 'string' || password.trim() === '') {
      return res.status(400).json({
        success: false,
        message: 'Password is required to process payment'
      });
    }

    const userId = req.user.id;

    // Find the payment request for this user
    const paymentRequest = await PaymentRequest.findOne({
      _id: id,
      userId: userId,
      status: 'accepted'  // Only allow processing of accepted requests
    });

    if (!paymentRequest) {
      return res.status(404).json({
        success: false,
        message: 'Payment request not found, not accepted, or already processed'
      });
    }

    // Verify user password (need to explicitly select password field)
    const User = require('../models/User');
    const user = await User.findById(userId).select('+password +twoFactorSecret');
    if (!user) {
      return res.status(404).json({
        success: false,
        message: 'User not found'
      });
    }

    // Additional safety check before password comparison
    if (!password || typeof password !== 'string' || password.trim() === '') {
      return res.status(400).json({
        success: false,
        message: 'Password is required to process payment'
      });
    }
    
    const isPasswordValid = await user.comparePassword(password);
    if (!isPasswordValid) {
      return res.status(401).json({
        success: false,
        message: 'Invalid password'
      });
    }

    // For HIGH/CRITICAL risk transactions, require 2FA verification
    if (paymentRequest.riskLevel === 'HIGH' || paymentRequest.riskLevel === 'CRITICAL' || paymentRequest.riskLevel === 'MEDIUM') {
      if (!twoFactorCode) {
        return res.status(400).json({
          success: false,
          message: '2FA verification required for this transaction',
          requiresTwoFactor: true
        });
      }

      // Verify 2FA code
      const is2FAValid = await verifyTwoFactorCode(user, twoFactorCode);
      if (!is2FAValid) {
        return res.status(401).json({
          success: false,
          message: 'Invalid 2FA verification code'
        });
      }
    }

    // Create actual transaction from the payment request
    const Transaction = require('../models/Transaction');
    
    // Create transaction record
    const transaction = new Transaction({
      userId: userId,
      amount: paymentRequest.amount,
      recipientVPA: paymentRequest.senderVPA,
      recipientName: paymentRequest.senderVPA.split('@')[0],
      riskScore: paymentRequest.riskScore,
      riskLevel: paymentRequest.riskLevel,
      riskFactors: paymentRequest.riskFactors,
      status: 'completed',
      isBlocked: false,
      location: null, // No location for payment request transactions
      device: 'payment-request-processed',
      timestamp: new Date(),
      decision: 'APPROVE',
      paymentRequestId: paymentRequest._id, // Link to the original payment request
      type: 'payment_request_processed' // Mark as processed from payment request
    });

    await transaction.save();

    // Update payment request status to indicate it's been processed
    paymentRequest.status = 'processed';
    paymentRequest.processedAt = new Date();
    await paymentRequest.save();

    res.json({
      success: true,
      message: 'Payment processed successfully',
      transaction: {
        transactionId: transaction._id,
        amount: transaction.amount,
        recipientVPA: transaction.recipientVPA,
        status: transaction.status,
        timestamp: transaction.timestamp
      }
    });

  } catch (error) {
    console.error('Error processing payment from payment request:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while processing payment',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// GET /api/payment-requests/unread-count
// Get count of unread/pendng payment requests for the authenticated user
router.get('/unread-count', protect, async (req, res) => {
  try {
    const userId = req.user.id;
    
    const count = await PaymentRequest.countDocuments({
      userId: userId,
      status: 'pending',
      expiresAt: { $gte: new Date() } // Not expired
    });

    res.json({
      success: true,
      count: count
    });
  } catch (error) {
    console.error('Error fetching unread payment request count:', error);
    res.status(500).json({
      success: false,
      message: 'Server error while fetching request count',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

// Helper function to verify 2FA code
async function verifyTwoFactorCode(user, code) {
  // First check if it's a backup code (8 characters)
  if (code && code.length === 8) {
    // Check backup codes
    const hashedCode = crypto.createHash('sha256').update(code).digest('hex');
    if (user.backupCodes && user.backupCodes.includes(hashedCode)) {
      // Remove used backup code
      const codeIndex = user.backupCodes.indexOf(hashedCode);
      user.backupCodes.splice(codeIndex, 1);
      await user.save();
      return true;
    }
  }

  // Verify TOTP token
  return speakeasy.totp.verify({
    secret: user.twoFactorSecret,
    encoding: 'base32',
    token: code,
    window: 2
  });
}

// Helper function to analyze payment request for fraud
async function analyzePaymentRequest(senderVPA, amount, description) {
  // Create a transaction object for risk analysis
  const transactionData = {
    amount: amount,
    recipientVPA: senderVPA, // The sender VPA is the one initiating the request
    description: description || '',
    timestamp: new Date(),
    userId: null, // This is a request, not a transaction initiated by user
    payeeUpiId: senderVPA,
    recipientName: senderVPA.split('@')[0],
    deviceId: 'payment-request-device', // Default device ID for payment requests
    location: null // No location for payment requests
  };

  // Perform business impersonation check
  const businessVerification = await BusinessVerificationService.getBusinessVerificationStatus(
    senderVPA,
    description || '',
    { amount, timestamp: new Date() }
  );

  // Perform suspicious activity check
  const suspiciousActivity = await SuspiciousBusinessMonitor.getSuspiciousActivitySummary(senderVPA);

  // Get ML analysis using the same services as transaction analysis
  let mlAnalysis = null;
  try {
    // Prepare data for ML analysis
    const mlTransactionData = {
      amount,
      payeeUpiId: senderVPA,
      recipientVPA: senderVPA,
      deviceId: 'payment-request-device',
      location: null,
      timestamp: new Date(),
      isNewPayee: false, // Payment requests are incoming, not outgoing
      isNewDevice: false,
      hour: new Date().getHours(),
      dayOfWeek: new Date().getDay(),
      velocityCount: 0
    };
    
    const mlUserHistory = {
      avgAmount: amount, // Default to current amount
      stdAmount: amount * 0.5,
      typicalHours: [],
      knownPayees: [senderVPA], // Include the sender VPA
      knownDevices: 1,
      transactionCount: 1
    };
    
    // Get hybrid ML score (XGBoost + Autoencoder + LSTM + Graph)
    const MLIntegrationService = require('../services/MLIntegrationService');
    mlAnalysis = await MLIntegrationService.getCompleteHybridScore(mlTransactionData, mlUserHistory);
    
    console.log('[PaymentRequestRoutes] ML Analysis result:', mlAnalysis);
    
  } catch (mlError) {
    console.error('[PaymentRequestRoutes] ML Analysis Error:', mlError);
    // Continue with rule-based analysis if ML fails
  }

  // Aggregate risk factors
  const riskFactors = [];
  let riskScore = 0;
  let isSuspicious = false;
  let reason = '';

  // Use ML-based score if available, otherwise use rule-based score
  if (mlAnalysis && !mlAnalysis.is_fallback) {
    riskScore = mlAnalysis.final_score;
    
    // Add ML-based risk factors
    if (mlAnalysis.explanation) {
      riskFactors.push(`ML Analysis: ${mlAnalysis.explanation}`);
    }
    
    // Add business verification risk to ML analysis
    if (businessVerification.riskScore > 0) {
      riskScore += businessVerification.riskScore * 0.1; // Lower weight since ML already considers many factors
      riskFactors.push(`Business verification: ${businessVerification.reason}`);
      
      if (businessVerification.riskScore >= 70) {
        isSuspicious = true;
        reason = businessVerification.reason;
      }
    }

    // Add suspicious activity risk
    if (suspiciousActivity && suspiciousActivity.totalActivities > 0) {
      riskScore += Math.min(suspiciousActivity.totalActivities * 5, 15); // Lower weight for payment requests
      riskFactors.push(`Suspicious activity: ${suspiciousActivity.totalActivities} alerts`);
      
      if (suspiciousActivity.totalActivities > 0) {
        isSuspicious = true;
        reason = reason ? `${reason}; ${suspiciousActivity.totalActivities} suspicious activities` : 
                         `${suspiciousActivity.totalActivities} suspicious activities`;
      }
    }
    
    // Determine risk level from ML analysis
    riskLevel = mlAnalysis.risk_level;
    
    // Update isSuspicious based on ML decision
    if (mlAnalysis.decision === 'BLOCK') {
      isSuspicious = true;
      if (!reason) reason = 'ML model classified as high risk';
    }
  
  } else {
    // Fallback to rule-based analysis
    
    // Add business verification risk
    if (businessVerification.riskScore > 0) {
      riskScore += businessVerification.riskScore * 0.6; // Weighted
      riskFactors.push(`Business verification: ${businessVerification.reason}`);
      
      if (businessVerification.riskScore >= 70) {
        isSuspicious = true;
        reason = businessVerification.reason;
      }
    }

    // Add suspicious activity risk
    if (suspiciousActivity && suspiciousActivity.totalActivities > 0) {
      riskScore += Math.min(suspiciousActivity.totalActivities * 15, 40); // Max 40 points
      riskFactors.push(`Suspicious activity: ${suspiciousActivity.totalActivities} alerts`);
      
      if (suspiciousActivity.totalActivities > 0) {
        isSuspicious = true;
        reason = reason ? `${reason}; ${suspiciousActivity.totalActivities} suspicious activities` : 
                         `${suspiciousActivity.totalActivities} suspicious activities`;
      }
    }

    // Add amount-based risk if amount is unusually high
    if (amount > 50000) { // Rs. 50,000
      riskScore += 25;
      riskFactors.push('High amount request');
      if (!isSuspicious) {
        isSuspicious = true;
        reason = 'High amount payment request';
      }
    }

    // Add description-based risk
    if (description) {
      const suspiciousKeywords = ['refund', 'payment', 'confirm', 'verify', 'urgent', 'immediate', 'booking', 'hotel', 'flight', 'airline', 'agoda'];
      const hasSuspiciousKeyword = suspiciousKeywords.some(keyword => 
        description.toLowerCase().includes(keyword)
      );
      
      if (hasSuspiciousKeyword) {
        riskScore += 20;
        riskFactors.push('Suspicious description keywords');
        if (!isSuspicious) {
          isSuspicious = true;
          reason = 'Description contains suspicious keywords';
        }
      }
    }

    // Cap the risk score at 100
    riskScore = Math.min(riskScore, 100);

    // Determine risk level
    let riskLevel = 'LOW';
    if (riskScore >= 80) riskLevel = 'CRITICAL';
    else if (riskScore >= 60) riskLevel = 'HIGH';
    else if (riskScore >= 30) riskLevel = 'MEDIUM';
  }

  return {
    riskScore: Math.round(riskScore),
    riskLevel,
    riskFactors,
    isSuspicious,
    reason,
    details: {
      businessVerification,
      suspiciousActivity,
      amount,
      description,
      mlAnalysis: mlAnalysis || null // Include ML analysis if available
    }
  };
}

module.exports = router;