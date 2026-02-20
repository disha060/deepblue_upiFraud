/**
 * Test script to send payment requests from disha@bank to test suspicious request detection
 */

const axios = require('axios');

// Test different scenarios to see how the fraud detection works
async function testPaymentRequests(recipientVPA) {
  console.log(`Testing payment requests sent to: ${recipientVPA}\n`);
  
  const testCases = [
    {
      description: "Agoda refund request from suspicious VPA (likely to be flagged)",
      senderVPA: "agoda@ybl",  // Known suspicious VPA
      amount: 4000,
      description: "Agoda refund for booking #ABCD1234"
    },
    {
      description: "Hotel booking refund from suspicious VPA (likely to be flagged)", 
      senderVPA: "booking@icici",  // Known suspicious VPA
      amount: 8000,
      description: "Hotel booking refund for confirmed reservation"
    },
    {
      description: "Flight ticket refund from suspicious VPA (likely to be flagged)",
      senderVPA: "airline@hdfcbank",  // Known suspicious VPA
      amount: 15000,
      description: "Flight cancellation refund - urgent processing"
    },
    {
      description: "Generic payment request from unknown VPA (medium risk)",
      senderVPA: "unknown@bank",  // Unknown VPA
      amount: 2000,
      description: "Payment for services rendered"
    },
    {
      description: "High amount request from unknown VPA (high risk)",
      senderVPA: "fake@bank",  // Unknown VPA
      amount: 50000,
      description: "Invoice payment"
    }
  ];

  for (let i = 0; i < testCases.length; i++) {
    const testCase = testCases[i];
    console.log(`Test ${i+1}: ${testCase.description}`);
    console.log(`  From: ${testCase.senderVPA}`);
    console.log(`  To: ${recipientVPA}`);
    console.log(`  Amount: ₹${testCase.amount}`);
    console.log(`  Description: ${testCase.description}`);
    
    try {
      const response = await axios.post('http://localhost:5000/api/payment-requests', {
        recipientVPA: recipientVPA,
        senderVPA: testCase.senderVPA,
        amount: testCase.amount,
        description: testCase.description
      });

      console.log(`  Status: ${response.data.success ? 'SUCCESS' : 'FAILED'}`);
      console.log(`  Risk Score: ${response.data.request?.riskScore || 'N/A'}`);
      console.log(`  Risk Level: ${response.data.request?.riskLevel || 'N/A'}`);
      console.log(`  Is Suspicious: ${response.data.request?.fraudAnalysis?.isSuspicious || 'N/A'}`);
      console.log(`  Reason: ${response.data.request?.fraudAnalysis?.reason || 'N/A'}`);
      console.log('');
    } catch (error) {
      console.log(`  Error: ${error.response?.data?.message || error.message}`);
      console.log('');
    }
  }
}

// Main execution
async function main() {
  console.log("=== UPI Payment Request Fraud Detection Test ===\n");
  
  // Get recipient VPA from command line arguments or use a default
  const recipientVPA = process.argv[2] || "disha@bank";
  
  if (!recipientVPA) {
    console.log("Usage: node test_payment_requests.js <recipient_vpa>");
    console.log("Example: node test_payment_requests.js disha@bank");
    process.exit(1);
  }
  
  await testPaymentRequests(recipientVPA);
  
  console.log("Test completed. Check the payment requests in the recipient's dashboard.");
}

main().catch(console.error);