/**
 * Suspicious Business Monitor Service
 * Monitors and tracks suspicious business activity for UPI fraud prevention
 */

class SuspiciousBusinessMonitor {
  /**
   * Get suspicious activity summary for a given VPA
   */
  static async getSuspiciousActivitySummary(vpa) {
    // In a real implementation, this would check against a database of reported suspicious activities
    // For now, we'll implement a basic check
    
    // Simulate checking for reported suspicious activities
    const suspiciousVPAs = [
      'agoda@ybl', 'booking@icici', 'airline@hdfcbank', 'hotel@paytm'
    ];
    
    const isReportedSuspicious = suspiciousVPAs.includes(vpa.toLowerCase());
    
    // Simulate historical data for this VPA
    const simulatedActivity = {
      totalActivities: isReportedSuspicious ? 5 : 0,  // 5 reports if suspicious, 0 if not
      lastReported: isReportedSuspicious ? new Date(Date.now() - 86400000) : null, // Yesterday if suspicious
      riskLevel: isReportedSuspicious ? 'HIGH' : 'LOW',
      reports: isReportedSuspicious ? [
        {
          reportedBy: 'user123',
          reason: 'Business impersonation',
          timestamp: new Date(Date.now() - 86400000),
          severity: 'HIGH'
        },
        {
          reportedBy: 'user456',
          reason: 'Fake refund request',
          timestamp: new Date(Date.now() - 172800000), // 2 days ago
          severity: 'MEDIUM'
        }
      ] : []
    };

    return isReportedSuspicious ? simulatedActivity : {
      totalActivities: 0,
      lastReported: null,
      riskLevel: 'LOW',
      reports: []
    };
  }

  /**
   * Report a suspicious business
   */
  static async reportSuspiciousBusiness(vpa, reportData) {
    // In a real implementation, this would save to a database
    // For now, just return a confirmation
    
    return {
      success: true,
      vpa,
      reportedAt: new Date(),
      ...reportData
    };
  }

  /**
   * Get trending suspicious patterns
   */
  static async getTrendingSuspiciousPatterns() {
    // In a real implementation, this would analyze recent reports
    // For now, return some sample patterns
    
    return {
      trends: [
        {
          pattern: 'Business impersonation',
          frequency: 25,
          affectedVPAs: ['agoda@ybl', 'booking@icici'],
          lastDetected: new Date()
        },
        {
          pattern: 'Fake refund requests',
          frequency: 18,
          affectedVPAs: ['hotel@paytm', 'airline@hdfcbank'],
          lastDetected: new Date()
        }
      ],
      totalReports: 43,
      period: 'last_7_days'
    };
  }
}

module.exports = SuspiciousBusinessMonitor;