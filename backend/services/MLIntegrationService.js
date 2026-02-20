/**
 * ML Integration Service
 * 
 * Integrates Python ML models (XGBoost, Autoencoder, LSTM) with Node.js backend.
 * Provides unified scoring API for hybrid fraud detection.
 * 
 * Also includes Graph-Based Detection using MongoDB aggregations.
 */

const axios = require('axios');
const { spawn } = require('child_process');
const path = require('path');
const GraphDetectionService = require('./GraphDetectionService');

// ML API configuration
const ML_API_HOST = process.env.ML_API_HOST || 'localhost';
const ML_API_PORT = process.env.ML_API_PORT || 5001;
const ML_API_URL = `http://${ML_API_HOST}:${ML_API_PORT}`;

/**
 * ML Integration Service class
 * Handles communication with Python ML microservices
 * and provides graph-based fraud detection
 */
class MLIntegrationService {
  constructor() {
    this.isAvailable = false;
    this.graphService = GraphDetectionService;
    this.checkConnection();
  }

  /**
   * Check if ML API is available
   */
  async checkConnection() {
    try {
      const response = await axios.get(`${ML_API_URL}/health`, { timeout: 2000 });
      this.isAvailable = response.data.status === 'ok';
      console.log(`[ML Service] ${this.isAvailable ? 'Connected' : 'Not available'}`);
    } catch (error) {
      console.log('[ML Service] ML API not available - using fallback scoring');
      this.isAvailable = false;
    }
  }

  /**
   * Extract features from transaction data
   * @param {Object} transaction - Transaction data
   * @param {Object} userHistory - User's transaction history
   * @returns {Object} Features for ML models
   */
  extractFeatures(transaction, userHistory = {}) {
    const amount = parseFloat(transaction.amount) || 0;
    const timestamp = transaction.timestamp ? new Date(transaction.timestamp) : new Date();
    const hour = timestamp.getHours();
    const dayOfWeek = timestamp.getDay();

    // Calculate amount z-score
    const avgAmount = userHistory.avgAmount || amount;
    const stdAmount = userHistory.stdAmount || 1;
    const amountZScore = stdAmount > 0 ? (amount - avgAmount) / stdAmount : 0;

    // Calculate time deviation
    const typicalHours = userHistory.typicalHours || [];
    let timeDeviation = 0;
    if (typicalHours.length > 0) {
      const minHour = Math.min(...typicalHours);
      const maxHour = Math.max(...typicalHours);
      if (hour < minHour) timeDeviation = minHour - hour;
      else if (hour > maxHour) timeDeviation = hour - maxHour;
    }

    // Velocity count
    const velocityCount = transaction.velocityCount || 0;

    return {
      // Amount features
      amount: amount,
      amount_log: Math.log1p(amount),
      amount_zscore: Math.max(-3, Math.min(3, amountZScore)),
      high_amount: amount > 10000 ? 1 : 0,
      very_high_amount: amount > 50000 ? 1 : 0,

      // Time features
      hour: hour,
      day_of_week: dayOfWeek,
      is_night: (hour >= 22 || hour < 6) ? 1 : 0,
      is_weekend: dayOfWeek >= 5 ? 1 : 0,
      time_deviation: timeDeviation,

      // Recipient features
      is_new_payee: transaction.isNewPayee || transaction.isNewRecipient ? 1 : 0,

      // Device features
      is_new_device: transaction.isNewDevice ? 1 : 0,

      // Location features
      latitude: parseFloat(transaction.location?.latitude) || 0,
      longitude: parseFloat(transaction.location?.longitude) || 0,

      // Velocity features
      velocity_count: velocityCount,

      // User history features
      known_payees: userHistory.knownPayees || 10,
      known_devices: userHistory.knownDevices || 1,
      avg_amount: avgAmount,
      user_transaction_count: userHistory.transactionCount || 100
    };
  }

  /**
   * Get hybrid risk score from all ML models
   * @param {Object} transaction - Transaction data
   * @param {Object} userHistory - User's transaction history
   * @returns {Object} Combined risk score
   */
  async getHybridScore(transaction, userHistory = {}) {
    // Extract features
    const features = this.extractFeatures(transaction, userHistory);

    if (!this.isAvailable) {
      // Use fallback scoring
      return this.getFallbackScore(transaction, userHistory, features);
    }

    try {
      // Call ML API
      const response = await axios.post(`${ML_API_URL}/api/predict/hybrid`, {
        features: features,
        user_history: userHistory
      }, { timeout: 5000 });

      return response.data;
    } catch (error) {
      console.error('[ML Service] Error calling ML API:', error.message);
      return this.getFallbackScore(transaction, userHistory, features);
    }
  }

  /**
   * Get XGBoost score
   * @param {Object} features - Transaction features
   * @returns {Object} XGBoost prediction
   */
  async getXGBoostScore(features) {
    if (!this.isAvailable) {
      return this.getXGBoostFallback(features);
    }

    try {
      const response = await axios.post(`${ML_API_URL}/api/predict/xgboost`, {
        features: features
      }, { timeout: 3000 });
      return response.data;
    } catch (error) {
      console.error('[ML Service] XGBoost prediction failed:', error.message);
      return this.getXGBoostFallback(features);
    }
  }

  /**
   * Get Autoencoder anomaly score
   * @param {Object} features - Transaction features
   * @returns {Object} Autoencoder prediction
   */
  async getAutoencoderScore(features) {
    if (!this.isAvailable) {
      return this.getAutoencoderFallback(features);
    }

    try {
      const response = await axios.post(`${ML_API_URL}/api/predict/autoencoder`, {
        features: features
      }, { timeout: 3000 });
      return response.data;
    } catch (error) {
      console.error('[ML Service] Autoencoder prediction failed:', error.message);
      return this.getAutoencoderFallback(features);
    }
  }

  /**
   * Get LSTM sequence score
   * @param {Array} sequence - Transaction sequence
   * @returns {Object} LSTM prediction
   */
  async getLSTMScore(sequence) {
    if (!this.isAvailable) {
      return this.getLSTMFallback(sequence);
    }

    try {
      const response = await axios.post(`${ML_API_URL}/api/predict/lstm`, {
        sequence: sequence
      }, { timeout: 3000 });
      return response.data;
    } catch (error) {
      console.error('[ML Service] LSTM prediction failed:', error.message);
      return this.getLSTMFallback(sequence);
    }
  }

  /**
   * Fallback scoring when ML API is not available
   */
  getFallbackScore(transaction, userHistory, features) {
    // Calculate simple risk score based on features
    let riskScore = 0;

    // Amount risk (0-25)
    if (features.high_amount) riskScore += 15;
    if (features.very_high_amount) riskScore += 20;
    if (Math.abs(features.amount_zscore) > 2) riskScore += 10;

    // Time risk (0-15)
    if (features.is_night) riskScore += 10;
    if (features.time_deviation > 4) riskScore += 10;

    // Recipient risk (0-20)
    if (features.is_new_payee) riskScore += 15;

    // Device risk (0-15)
    if (features.is_new_device) riskScore += 15;

    // Velocity risk (0-15)
    if (features.velocity_count > 3) riskScore += 15;

    // Location risk (0-10)
    if (features.latitude === 0 && features.longitude === 0) riskScore += 5;

    riskScore = Math.min(100, riskScore);

    return {
      rule_score: riskScore,
      xgboost_score: riskScore,
      autoencoder_score: riskScore,
      lstm_score: riskScore,
      deep_score: riskScore,
      final_score: riskScore,
      risk_level: this.getRiskLevel(riskScore),
      decision: this.getDecision(riskScore),
      is_fallback: true,
      explanation: 'Using fallback scoring (ML API unavailable)'
    };
  }

  /**
   * XGBoost fallback scoring
   */
  getXGBoostFallback(features) {
    let score = 0;
    if (features.high_amount) score += 20;
    if (features.is_new_payee) score += 25;
    if (features.is_new_device) score += 20;
    if (features.is_night) score += 15;
    if (features.velocity_count > 2) score += 15;

    return {
      risk_score: Math.min(100, score),
      is_fraud: score > 50,
      is_fallback: true
    };
  }

  /**
   * Autoencoder fallback scoring
   */
  getAutoencoderFallback(features) {
    // Use reconstruction error proxy
    let error = 0;
    if (features.high_amount) error += 0.1;
    if (features.is_new_payee) error += 0.15;
    if (features.is_new_device) error += 0.1;
    if (features.is_night) error += 0.1;
    if (Math.abs(features.amount_zscore) > 2) error += 0.15;

    const riskScore = Math.min(100, error * 200);

    return {
      risk_score: riskScore,
      reconstruction_error: error,
      is_anomaly: error > 0.3,
      is_fallback: true
    };
  }

  /**
   * LSTM fallback scoring
   */
  getLSTMFallback(sequence) {
    // Simplified sequence scoring
    return {
      risk_score: 30,
      is_fraud: false,
      is_fallback: true
    };
  }

  /**
   * Get risk level from score
   */
  getRiskLevel(score) {
    if (score >= 80) return 'CRITICAL';
    if (score >= 60) return 'HIGH';
    if (score >= 40) return 'MEDIUM';
    if (score >= 20) return 'LOW';
    return 'MINIMAL';
  }

  /**
   * Get decision from score
   */
  getDecision(score) {
    if (score >= 80) return 'BLOCK';
    if (score >= 60) return 'DELAY';
    if (score >= 40) return 'WARN_OTP';
    if (score >= 20) return 'WARN';
    return 'APPROVE';
  }

  /**
   * Get SHAP explanation for a prediction
   * @param {Object} features - Transaction features
   * @returns {Object} Explanation
   */
  async getExplanation(features) {
    if (!this.isAvailable) {
      // Generate simple explanation
      const reasons = [];
      if (features.high_amount) reasons.push('High transaction amount');
      if (features.is_new_payee) reasons.push('New recipient');
      if (features.is_new_device) reasons.push('New device');
      if (features.is_night) reasons.push('Late night transaction');
      if (features.velocity_count > 3) reasons.push('High transaction velocity');

      return {
        explanation: reasons.join(' | ') || 'Multiple risk factors',
        is_fallback: true
      };
    }

    try {
      const response = await axios.post(`${ML_API_URL}/api/explain`, {
        features: features
      }, { timeout: 3000 });
      return response.data;
    } catch (error) {
      return {
        explanation: 'Explanation unavailable',
        error: error.message
      };
    }
  }

  /**
   * Get graph-based risk score using MongoDB aggregations
   * This provides Layer 4 graph-based detection without needing Neo4j
   * @param {Object} transactionData - Transaction data with userId, recipientVPA, deviceId
   * @returns {Object} Graph-based risk score and factors
   */
  async getGraphScore(transactionData) {
    try {
      console.log('[ML Service] Calculating graph-based risk score...');
      const graphResult = await this.graphService.calculateGraphRiskScore(transactionData);
      return graphResult;
    } catch (error) {
      console.error('[ML Service] Graph scoring error:', error);
      return {
        graphScore: 0,
        factors: [],
        isSuspicious: false,
        error: error.message
      };
    }
  }

  /**
   * Get complete hybrid score including graph-based detection
   * Combines: Rule-based + XGBoost + Deep Learning + Graph
   * @param {Object} transaction - Transaction data
   * @param {Object} userHistory - User's transaction history
   * @returns {Object} Complete hybrid score with all layers
   */
  async getCompleteHybridScore(transaction, userHistory = {}) {
    const features = this.extractFeatures(transaction, userHistory);

    // Get all scores in parallel
    const [mlResult, graphResult] = await Promise.all([
      this.getHybridScore(transaction, userHistory),
      this.getGraphScore(transaction)
    ]);

    // Extract individual scores
    const ruleScore = mlResult.rule_score || 0;
    const xgboostScore = mlResult.xgboost_score || 0;
    const deepScore = mlResult.deep_score || 0;
    const graphScore = graphResult.graph_score || 0;

    // Check for Graph Escalation Override
    // Graph patterns indicate organized fraud - escalate to HIGH/CRITICAL
    const graphDetails = graphResult.details || {};
    const hasCyclicPattern = graphDetails.cyclic_pattern === true;
    const hasHighRiskMule = graphDetails.mule_risk_level === 'HIGH' || graphDetails.mule_risk_level === 'CRITICAL';
    const hasFraudRing = graphDetails.fraud_ring === true;
    const isGraphEscalation = hasCyclicPattern || hasHighRiskMule || hasFraudRing;
    
    // Calculate final score with IMPROVED weights (v2.0)
    // Graph weight increased to 0.20 (detects organized fraud rings)
    // FinalScore = 0.30 * Rule + 0.25 * XGBoost + 0.25 * Deep + 0.20 * Graph
    let finalScore = (
      0.30 * ruleScore +
      0.25 * xgboostScore +
      0.25 * deepScore +
      0.20 * graphScore
    );
    
    // Apply Graph Escalation Override
    // If graph detects severe patterns, boost score to at least 75
    if (isGraphEscalation) {
      finalScore = Math.max(finalScore, 75);
      console.log('[ML Service] 🚨 GRAPH ESCALATION: Organized fraud pattern detected!');
    }

    let riskLevel = this.getRiskLevel(finalScore);
    let decision = this.getDecision(finalScore);
    
    // If Graph Escalation triggered, force HIGH/CRITICAL
    if (isGraphEscalation) {
      riskLevel = 'CRITICAL';
      decision = 'BLOCK';
      finalScore = Math.max(finalScore, 80);
    }

    // Build detailed graph intelligence findings
    const graphIntelligenceFindings = [];
    if (graphDetails.sharedPayees && graphDetails.sharedPayees > 0) {
      graphIntelligenceFindings.push(`✔ User linked to ${graphDetails.sharedPayees} suspicious payees`);
    }
    if (graphDetails.senderCount && graphDetails.senderCount > 5) {
      graphIntelligenceFindings.push(`✔ Payee linked to ${graphDetails.senderCount} unique senders`);
    }
    if (graphDetails.sharedDevices && graphDetails.sharedDevices > 0) {
      graphIntelligenceFindings.push(`✔ Shared device across ${graphDetails.sharedDevices} accounts`);
    }
    if (hasCyclicPattern) {
      graphIntelligenceFindings.push('✔ Cyclic transaction pattern detected (money laundering)');
    }
    if (hasHighRiskMule) {
      graphIntelligenceFindings.push('✔ High-risk mule account pattern detected');
    }
    if (hasFraudRing) {
      graphIntelligenceFindings.push('✔ Fraud ring involvement detected');
    }

    // Combine all factors
    const allFactors = [
      ...(mlResult.explanation ? [mlResult.explanation] : []),
      ...(graphResult.factors || [])
    ];
    
    // Add graph escalation factor
    if (isGraphEscalation) {
      allFactors.unshift('🚨 GRAPH ESCALATION: Organized fraud pattern detected');
    }

    return {
      // Layer scores
      rule_score: ruleScore,
      xgboost_score: xgboostScore,
      deep_score: deepScore,
      graph_score: graphScore,
      
      // Final combined score
      final_score: Math.round(finalScore * 100) / 100,
      risk_level: riskLevel,
      decision: decision,
      
      // Graph escalation flag
      graph_escalation: isGraphEscalation,
      graph_escalation_reason: isGraphEscalation ? 
        (hasCyclicPattern ? 'Cyclic transaction pattern' : 
         hasHighRiskMule ? 'High-risk mule account' : 
         hasFraudRing ? 'Fraud ring involvement' : 'Unknown') : null,
      
      // Explanations
      explanation: allFactors.join(' | '),
      
      // Graph details with intelligence findings
      graph_details: {
        ...graphDetails,
        graph_intelligence_findings: graphIntelligenceFindings
      },
      
      // Metadata
      layers_used: ['rule', 'xgboost', 'deep', 'graph'],
      weights_used: {
        rule: 0.30,
        xgboost: 0.25,
        deep: 0.25,
        graph: 0.20
      },
      
      is_fraud: finalScore > 60
    };
  }
}

// Export singleton instance
module.exports = new MLIntegrationService();
