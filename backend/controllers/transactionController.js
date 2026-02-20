// backend/controllers/transactionController.js
const RiskScoringEngine = require('../services/RiskScoringEngine');
const MLIntegrationService = require('../services/MLIntegrationService');
const Transaction = require('../models/Transaction');

const User = require('../models/User'); // Import User model
const { reverseGeocode } = require('../utils/geocoding');

exports.analyzeTransaction = async (req, res) => {
  try {
    const { amount, payeeUpiId, recipient, location, deviceId } = req.body;
    const userId = req.user.id; // From 'protect' middleware

    console.log('[TransactionController] Initial location from request:', location);


    // --- START: Fetch Real User History ---
    const user = await User.findById(userId);
    const userTransactions = await Transaction.find({ userId: userId, status: 'completed' }).sort({ createdAt: -1 });

    // PRE-ADD device and payee to known lists BEFORE risk analysis
    // This ensures the current transaction doesn't show as "new"
    
    // 1. Add device to known devices if not exists
    if (deviceId && !user.knownDevices.includes(deviceId)) {
      user.knownDevices.push(deviceId);
      await user.save();
      console.log(`[TransactionController] Added device ${deviceId} to known devices`);
    }

    // 2. Add payee to known payees in transactions if not exists
    // We need to also update userHistory.knownPayees with this new payee
    let knownPayeesList = [...new Set(userTransactions.map(t => t.recipientVPA))];
    if (payeeUpiId && !knownPayeesList.includes(payeeUpiId)) {
      knownPayeesList.push(payeeUpiId);
      console.log(`[TransactionController] Added payee ${payeeUpiId} to known payees for this transaction`);
    }

    let userHistory = {
      transactions: userTransactions,
      count: userTransactions.length,
      averageAmount: 0,
      maxAmount: 0,
      knownPayees: knownPayeesList,
      knownDevices: user?.knownDevices || [],
      commonLocation: null // Simplified for now
    };

    if (userTransactions.length > 0) {
      const totalAmount = userTransactions.reduce((sum, t) => sum + t.amount, 0);
      userHistory.averageAmount = totalAmount / userTransactions.length;
      userHistory.maxAmount = Math.max(...userTransactions.map(t => t.amount));
      // FIX: Don't overwrite - knownPayeesList already has the new payee

      // --- START: Calculate Common Location ---
      const locationCounts = userTransactions.reduce((acc, t) => {
        if (t.location && t.location.city) {
          acc[t.location.city] = (acc[t.location.city] || 0) + 1;
        }
        return acc;
      }, {});

      if (Object.keys(locationCounts).length > 0) {
        const commonLocation = Object.keys(locationCounts).reduce((a, b) =>
          locationCounts[a] > locationCounts[b] ? a : b
        );
        userHistory.commonLocation = commonLocation;
        console.log(`[TransactionController] Calculated Common Location: ${commonLocation}`);
      }
      // --- END: Calculate Common Location ---
    }
    console.log(`[TransactionController] Constructed UserHistory for User ${userId}:`, {
        count: userHistory.count,
        averageAmount: userHistory.averageAmount,
        knownPayees: userHistory.knownPayees.length,
        knownDevices: userHistory.knownDevices.length,
        commonLocation: userHistory.commonLocation
    });
    // --- END: Fetch Real User History ---

    // Enrich location data with reverse geocoding
    let enrichedLocation = location;
    if (location && location.latitude && location.longitude) {
      try {
        const geoData = await reverseGeocode(location.latitude, location.longitude);
        enrichedLocation = { ...location, ...geoData };
        console.log('📍 Geocoding successful:', enrichedLocation);
      } catch (error) {
        console.error('Geocoding Error:', error);
        // Proceed with original location data if geocoding fails
      }
    }

    // 1. Run Risk Analysis with enriched location (Rule-based Layer 1)
    const riskAnalysis = await RiskScoringEngine.calculateRiskScore(
      { ...req.body, userId, location: enrichedLocation },
      userHistory
    );

    // ===== START: ML Layer Integration (Layers 2-6) =====
    // Get ML-based hybrid score (XGBoost + Autoencoder + LSTM)
    let mlAnalysis = null;
    try {
      const transactionData = {
        amount,
        payeeUpiId,
        recipientVPA: payeeUpiId,
        deviceId,
        location: enrichedLocation,
        timestamp: new Date(),
        isNewPayee: !userHistory.knownPayees.includes(payeeUpiId),
        isNewDevice: !userHistory.knownDevices.includes(deviceId),
        hour: new Date().getHours(),
        dayOfWeek: new Date().getDay(),
        velocityCount: userTransactions.filter(t => 
          new Date(t.createdAt) > new Date(Date.now() - 30*60*1000)
        ).length
      };
      
      // Get user history for ML features
      const mlUserHistory = {
        avgAmount: userHistory.averageAmount,
        stdAmount: userHistory.maxAmount * 0.5,
        typicalHours: user.transactions?.slice(-50).map(t => new Date(t.timestamp).getHours()) || [],
        knownPayees: userHistory.knownPayees.length,
        knownDevices: userHistory.knownDevices.length,
        transactionCount: userHistory.count
      };
      
      // Call ML service for hybrid scoring
      mlAnalysis = await MLIntegrationService.getHybridScore(transactionData, mlUserHistory);
      
      console.log('[TransactionController] ML Analysis result:', mlAnalysis);
      
    } catch (mlError) {
      console.error('[TransactionController] ML Analysis Error:', mlError);
      // Continue with rule-based analysis if ML fails
    }
    // ===== END: ML Layer Integration =====

    // 2. Combine Rule-based and ML scores for final decision
    let finalScore = riskAnalysis.totalScore;
    let finalDecision = riskAnalysis.decision;
    let finalRiskLevel = riskAnalysis.riskLevel;
    
    if (mlAnalysis && !mlAnalysis.is_fallback) {
      // Use hybrid ML score
      finalScore = mlAnalysis.final_score;
      finalDecision = mlAnalysis.decision;
      finalRiskLevel = mlAnalysis.risk_level;
      
      console.log('[TransactionController] Using ML hybrid score:', finalScore);
    }

    // 3. Decide status
    let status = 'pending';
    if (finalDecision === 'BLOCK') status = 'blocked';
    // If the risk is low, we can consider auto-approving it.
    // For this fix, we will keep it as pending to allow the user to see the analysis.
    // if (riskAnalysis.decision === 'APPROVE') status = 'completed';

    // 3. Save to DB with both Rule-based and ML scores
    const transaction = await Transaction.create({
      userId,
      amount,
      recipientVPA: payeeUpiId,
      recipientName: recipient?.name || 'Unknown',
      riskScore: finalScore,
      status: status,
      isBlocked: finalDecision === 'BLOCK',
      location: enrichedLocation,
      device: deviceId,
      timestamp: new Date(),
      riskAnalysis: {
        ...riskAnalysis,
        ruleScore: riskAnalysis.totalScore,
        mlScore: mlAnalysis ? mlAnalysis.final_score : null,
        xgboostScore: mlAnalysis ? mlAnalysis.xgboost_score : null,
        autoencoderScore: mlAnalysis ? mlAnalysis.autoencoder_score : null,
        lstmScore: mlAnalysis ? mlAnalysis.lstm_score : null,
        mlExplanation: mlAnalysis ? mlAnalysis.explanation : null,
        isMLFallback: mlAnalysis ? mlAnalysis.is_fallback : true
      }
    });

    // Add device to user's known devices if it's new
    if (deviceId && !user.knownDevices.includes(deviceId)) {
        user.knownDevices.push(deviceId);
        await user.save();
    }


    // 4. Send response to frontend with ML analysis - in format frontend expects
    const responseData = {
      // Frontend expects these at top level
      riskScore: finalScore,
      riskLevel: finalRiskLevel,
      decision: finalDecision,
      transactionId: transaction._id,
      status: status,
      detailedReasons: riskAnalysis.detailedReasons,
      // Keep full riskAnalysis for backward compatibility
      riskAnalysis: {
        ...riskAnalysis,
        ruleScore: riskAnalysis.totalScore,
        mlScore: mlAnalysis ? mlAnalysis.final_score : null,
        xgboostScore: mlAnalysis ? mlAnalysis.xgboost_score : null,
        autoencoderScore: mlAnalysis ? mlAnalysis.autoencoder_score : null,
        lstmScore: mlAnalysis ? mlAnalysis.lstm_score : null,
        deepScore: mlAnalysis ? mlAnalysis.deep_score : null,
        mlExplanation: mlAnalysis ? mlAnalysis.explanation : null,
        isMLFallback: mlAnalysis ? mlAnalysis.is_fallback : true,
        hybridScoreUsed: mlAnalysis && !mlAnalysis.is_fallback
      },
      // Add ML analysis data at top level for easy access
      mlAnalysis: mlAnalysis ? {
        mlScore: mlAnalysis.final_score,
        xgboostScore: mlAnalysis.xgboost_score,
        autoencoderScore: mlAnalysis.autoencoder_score,
        lstmScore: mlAnalysis.lstm_score,
        deepScore: mlAnalysis.deep_score,
        explanation: mlAnalysis.explanation,
        isFallback: mlAnalysis.is_fallback
      } : null
    };
    
    console.log('[TransactionController] Final response being sent to frontend:', responseData);
    res.status(200).json({
      success: true,
      data: responseData
    });

  } catch (error) {
    console.error('Analysis Error:', error);
    res.status(500).json({ success: false, message: 'Internal Server Error' });
  }
};