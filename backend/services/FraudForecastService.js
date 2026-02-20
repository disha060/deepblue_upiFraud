const axios = require('axios');
const Transaction = require('../models/Transaction');
const UserFeedback = require('../models/UserFeedback');

const ML_API_URL = 'http://localhost:5001'; // Assuming ML API runs on port 5001

/**
 * Get ML-based fraud score from the ML API.
 * @param {Object} features - Transaction features
 * @param {Object} user_history - User history
 * @param {Array} sequence - Transaction sequence
 * @returns {Promise<number>} - The final_score from the ML API
 */
const getMLScore = async (features, user_history, sequence) => {
  try {
    const response = await axios.post(`${ML_API_URL}/api/predict/hybrid`, {
      features,
      user_history,
      sequence
    });
    return response.data.final_score || 0;
  } catch (error) {
    console.error('Error getting ML score:', error.message);
    // Fallback to a default score or simple rule-based score
    return 30;
  }
};

/**
 * Fraud Forecasting Service
 * Predicts user's likelihood of being targeted by fraud in the next 7 days
 */
class FraudForecastService {
  constructor() {
    // Risk factors and their weights for forecasting
    this.forecastWeights = {
      transactionVelocity: 0.20,
      amountAnomaly: 0.20,
      timePatternAnomaly: 0.15,
      newPayeeRatio: 0.15,
      weekendFactor: 0.10,
      recentFraudReports: 0.20
    };

    // High-risk days (Friday=5, Saturday=6, Sunday=0)
    this.highRiskDays = [0, 5, 6];
    
    // Fraud pattern multipliers
    this.fraudPatterns = {
      salaryDay: { dates: [1, 2], multiplier: 1.3 }, // 1st-2nd of month
      festivalSeason: { months: [10, 11], multiplier: 1.4 }, // Nov-Dec
      weekend: { days: [0, 5, 6], multiplier: 1.2 }
    };
  }

  /**
   * Generate 7-day fraud risk forecast for a user
   * @param {string} userId - User ID
   * @returns {Promise<Object>} Forecast result
   */
  async generateForecast(userId) {
    try {
      // Get user's recent transaction history (last 30 days)
      const thirtyDaysAgo = new Date();
      thirtyDaysAgo.setDate(thirtyDaysAgo.getDate() - 30);

      const recentTransactions = await Transaction.find({
        userId,
        timestamp: { $gte: thirtyDaysAgo }
      }).sort({ timestamp: -1 });

      // Prepare data for ML API
      const features = this._extractFeatures(recentTransactions);
      const user_history = {}; // This can be enriched with more user data
      const sequence = recentTransactions.map(tx => ({
        amount: tx.amount,
        timestamp: tx.timestamp
      }));

      // Get forecast score from ML API
      let forecastScore = await getMLScore(features, user_history, sequence);

      // Apply seasonal/temporal multipliers (can be removed if ML model handles this)
      // forecastScore = this._applyTemporalMultipliers(forecastScore);

      // Cap at 100
      forecastScore = Math.min(Math.round(forecastScore), 100);

      // Generate daily breakdown for next 7 days
      const dailyForecast = this._generateDailyForecast(forecastScore, recentTransactions);

      // Determine risk level and message
      const { riskLevel, message, tips } = this._generateRiskAssessment(forecastScore, dailyForecast);

      return {
        success: true,
        forecast: {
          overallRisk: forecastScore,
          riskLevel,
          message,
          tips,
          dailyForecast,
          contributingFactors: features, // Use extracted features
          generatedAt: new Date().toISOString(),
          validUntil: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString()
        }
      };

    } catch (error) {
      console.error('Error generating fraud forecast:', error);
      return {
        success: false,
        error: 'Failed to generate forecast',
        forecast: null
      };
    }
  }

  /**
   * Extract features from transactions for the ML model.
   * @param {Array} transactions
   * @returns {Object}
   */
  _extractFeatures(transactions) {
    if (transactions.length === 0) {
      return {
        high_amount: false,
        very_high_amount: false,
        amount_zscore: 0,
        is_night: false,
        time_deviation: 0,
        is_new_payee: false,
        is_new_device: false,
        velocity_count: 0,
        is_weekend: false,
        is_festival: false
      };
    }

    const lastTx = transactions[0];
    const txDate = new Date(lastTx.timestamp);
    const dayOfWeek = txDate.getDay();
    const month = txDate.getMonth();
    
    const amounts = transactions.map(tx => tx.amount);
    const avgAmount = amounts.reduce((a, b) => a + b, 0) / amounts.length;
    const stdDev = Math.sqrt(amounts.map(x => Math.pow(x - avgAmount, 2)).reduce((a, b) => a + b) / amounts.length);

    const hour = txDate.getHours();

    return {
      high_amount: lastTx.amount > 10000,
      very_high_amount: lastTx.amount > 50000,
      amount_zscore: stdDev > 0 ? (lastTx.amount - avgAmount) / stdDev : 0,
      is_night: hour >= 23 || hour <= 5,
      time_deviation: 0, // Placeholder
      is_new_payee: !transactions.slice(1).some(tx => tx.recipientVPA === lastTx.recipientVPA),
      is_new_device: false, // Placeholder
      velocity_count: transactions.filter(tx => new Date(tx.timestamp) > new Date(Date.now() - 24 * 60 * 60 * 1000)).length,
      is_weekend: this.highRiskDays.includes(dayOfWeek),
      is_festival: this.fraudPatterns.festivalSeason.months.includes(month)
    };
  }

  /**
   * Apply temporal multipliers (salary day, festivals, etc.)
   */
  _applyTemporalMultipliers(baseScore) {
    const now = new Date();
    const dayOfMonth = now.getDate();
    const month = now.getMonth();
    const dayOfWeek = now.getDay();

    let multiplier = 1.0;

    // Salary day multiplier
    if (dayOfMonth <= 2) {
      multiplier *= this.fraudPatterns.salaryDay.multiplier;
    }

    // Festival season multiplier
    if (this.fraudPatterns.festivalSeason.months.includes(month)) {
      multiplier *= this.fraudPatterns.festivalSeason.multiplier;
    }

    // Weekend multiplier
    if (this.fraudPatterns.weekend.days.includes(dayOfWeek)) {
      multiplier *= this.fraudPatterns.weekend.multiplier;
    }

    return baseScore * multiplier;
  }

  /**
   * Generate daily forecast for next 7 days
   */
  _generateDailyForecast(baseScore, transactions) {
    const dailyForecast = [];
    const today = new Date();

    for (let i = 0; i < 7; i++) {
      const date = new Date(today);
      date.setDate(date.getDate() + i);
      
      const dayOfWeek = date.getDay();
      const isWeekend = this.highRiskDays.includes(dayOfWeek);
      
      // The risk is now directly from the ML model
      let dayRisk = baseScore;

      dailyForecast.push({
        date: date.toISOString().split('T')[0],
        dayName: date.toLocaleDateString('en-US', { weekday: 'long' }),
        riskScore: Math.round(dayRisk),
        riskLevel: this._getRiskLevel(dayRisk),
        isWeekend
      });
    }

    return dailyForecast;
  }

  /**
   * Generate risk assessment message and tips
   */
  _generateRiskAssessment(forecastScore, dailyForecast) {
    const maxDailyRisk = Math.max(...dailyForecast.map(d => d.riskScore));
    const highRiskDays = dailyForecast.filter(d => d.riskScore >= 60);

    let riskLevel, message, tips;

    if (forecastScore >= 70) {
      riskLevel = 'CRITICAL';
      message = `You're ${forecastScore}% likely to be targeted by fraud this week. ${highRiskDays.length} high-risk days detected.`;
      tips = [
        'Enable 2FA immediately',
        'Verify all UPI IDs before paying',
        'Avoid large transactions on weekends',
        'Report suspicious VPAs to your circle'
      ];
    } else if (forecastScore >= 50) {
      riskLevel = 'HIGH';
      message = `You're ${forecastScore}% likely to be targeted. Stay cautious on ${highRiskDays.map(d => d.dayName).join(', ')}.`;
      tips = [
        'Double-check recipient details',
        'Use trusted payees only',
        'Set transaction limits',
        'Enable payment notifications'
      ];
    } else if (forecastScore >= 30) {
      riskLevel = 'MEDIUM';
      message = `Moderate risk (${forecastScore}%). Some unusual patterns detected in your transactions.`;
      tips = [
        'Review your recent transactions',
        'Be cautious with new payees',
        'Avoid sharing UPI PIN'
      ];
    } else {
      riskLevel = 'LOW';
      message = `Low risk (${forecastScore}%). Your transaction patterns look safe.`;
      tips = [
        'Continue safe practices',
        'Update your security settings',
        'Share fraud alerts with your circle'
      ];
    }

    return { riskLevel, message, tips };
  }

  /**
   * Get risk level from score
   */
  _getRiskLevel(score) {
    if (score >= 70) return 'CRITICAL';
    if (score >= 50) return 'HIGH';
    if (score >= 30) return 'MEDIUM';
    return 'LOW';
  }
}

module.exports = new FraudForecastService();
