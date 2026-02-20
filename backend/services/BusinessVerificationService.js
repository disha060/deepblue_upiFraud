/**
 * Business Verification Service
 * Handles business verification and validation for UPI fraud prevention
 */

class BusinessVerificationService {
  /**
   * Get business verification status for a given VPA
   */
  static async getBusinessVerificationStatus(vpa, description, transactionData) {
    // In a real implementation, this would check against a database of verified businesses
    // For now, we'll implement a basic check
    
    // Check if VPA belongs to a known business
    const knownBusinessVPAs = [
      'paytm@paytm', 'amazon@apl', 'flipkart@fkrt', 'swiggy@icici', 
      'zomato@kotak', 'uber@hdfcbank', 'ola@icici', 'ola@ybl'
    ];
    
    // Check if VPA is from a known business bank/brand
    const businessBanks = ['paytm', 'apl', 'fkrt', 'icici', 'kotak', 'hdfcbank', 'ybl'];
    const vpaDomain = vpa.split('@')[1];
    
    const isKnownBusiness = knownBusinessVPAs.includes(vpa.toLowerCase()) || 
                           businessBanks.includes(vpaDomain);
    
    // Check description for business-related keywords
    const businessKeywords = ['refund', 'order', 'purchase', 'payment', 'booking', 'service'];
    const hasBusinessKeyword = description && businessKeywords.some(keyword => 
      description.toLowerCase().includes(keyword));
    
    // Analyze transaction data for patterns
    let riskScore = 0;
    let reason = '';
    
    if (isKnownBusiness) {
      // Verified business - low risk
      riskScore = 5; // Very low risk score
      reason = 'Verified business partner';
    } else if (hasBusinessKeyword) {
      // Could be impersonation - medium risk
      riskScore = 40;
      reason = 'Business-related keyword detected but VPA not verified';
    } else {
      // Unknown VPA - check for common impersonation patterns
      riskScore = 20;
      reason = 'Unknown VPA requesting payment';
      
      // Look for impersonation patterns
      const impersonationKeywords = ['agoda', 'hotel', 'booking', 'flight', 'airline'];
      const hasImpersonationKeyword = description && impersonationKeywords.some(keyword => 
        description.toLowerCase().includes(keyword));
      
      if (hasImpersonationKeyword) {
        riskScore = 70;
        reason = 'Potential business impersonation detected';
      }
    }
    
    return {
      isVerified: isKnownBusiness,
      riskScore,
      reason,
      details: {
        vpa,
        isKnownBusiness,
        hasBusinessKeyword,
        transactionAmount: transactionData?.amount,
        timestamp: transactionData?.timestamp
      }
    };
  }

  /**
   * Verify if a business is legitimate
   */
  static async verifyBusiness(vpa, businessInfo = {}) {
    // In a real implementation, this would contact external verification APIs
    // For now, return a basic verification result
    return {
      isVerified: false,
      verificationLevel: 'unverified',
      lastChecked: new Date(),
      ...businessInfo
    };
  }

  /**
   * Add a business to the verified whitelist
   */
  static async addToWhitelist(vpa, businessDetails) {
    // In a real implementation, this would add to a database
    return {
      success: true,
      vpa,
      addedAt: new Date(),
      ...businessDetails
    };
  }
}

module.exports = BusinessVerificationService;