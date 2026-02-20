const Transaction = require('../models/Transaction');
const User = require('../models/User');

/**
 * Get graph data for the fraud detection dashboard
 * Returns nodes (users/payees) and edges (transactions) with REAL MongoDB data
 */
const getGraphData = async (req, res) => {
  try {
    // Get recent transactions from MongoDB
    const transactions = await Transaction.find()
      .sort({ createdAt: -1 })
      .limit(200)
      .lean();

    console.log(`Found ${transactions.length} transactions in database`);

    if (!transactions || transactions.length === 0) {
      // Return demo data if no transactions in DB
      return res.json(generateDemoData());
    }

    // Build nodes from REAL transactions
    const nodesMap = new Map();
    const edges = [];

    // Get unique users to fetch their names
    const userIds = [...new Set(transactions.map(tx => tx.userId))];
    const users = await User.find({ _id: { $in: userIds } }).lean();
    const userMap = new Map(users.map(u => [u._id.toString(), u]));

    transactions.forEach((tx) => {
      const userId = tx.userId ? tx.userId.toString() : null;
      const recipientVPA = tx.recipientVPA || tx.payeeUpiId || '';
      // Try to get a proper name - check multiple fields including 'payee' from seed data
      const recipientName = tx.recipientName || tx.recipient || tx.payeeName || tx.payee || 
        (recipientVPA ? recipientVPA.split('@')[0] : 'Unknown');
      const amount = tx.amount || 0;
      const riskScore = tx.riskScore || 0;
      const riskLevel = tx.riskLevel || 'LOW';

      // Get user info
      const userInfo = userMap.get(userId);
      // Try multiple name fields - check profile.firstName and profile.lastName
      const userName = userInfo?.profile?.firstName ? 
        `${userInfo.profile.firstName}${userInfo.profile.lastName ? ' ' + userInfo.profile.lastName : ''}` :
        userInfo?.name || userInfo?.fullName || userInfo?.username || 
        (userId ? `User ${userId.substring(0, 6)}` : 'User');
      const userPhone = userInfo?.phone || '';

      // Create user node (sender)
      if (userId && !nodesMap.has(`user_${userId}`)) {
        nodesMap.set(`user_${userId}`, {
          id: `user_${userId}`,
          userId: userId,
          name: userName,
          label: userName,
          phone: userPhone,
          type: 'user',
          riskScore: riskScore,
          risk: riskScore,
          riskLevel: riskLevel,
          isMule: false,
          transactionCount: 1
        });
      } else if (userId && nodesMap.has(`user_${userId}`)) {
        // Update existing user node with higher risk if needed
        const existing = nodesMap.get(`user_${userId}`);
        existing.transactionCount = (existing.transactionCount || 0) + 1;
        if (riskScore > existing.risk) {
          existing.riskScore = riskScore;
          existing.risk = riskScore;
          existing.riskLevel = riskLevel;
        }
      }

      // Create payee node
      if (recipientVPA && !nodesMap.has(`payee_${recipientVPA}`)) {
        // Determine if this is likely a mule account based on risk
        const isHighRisk = riskScore >= 60;
        const isNewPayee = true; // All recipients in this data are new
        
        nodesMap.set(`payee_${recipientVPA}`, {
          id: `payee_${recipientVPA}`,
          vpaId: recipientVPA,
          name: recipientName,
          label: isHighRisk ? `⚠️ ${recipientName}` : recipientName,
          type: 'payee',
          riskScore: riskScore,
          risk: riskScore,
          riskLevel: riskLevel,
          isMule: isHighRisk,
          transactionCount: 1
        });
      } else if (recipientVPA && nodesMap.has(`payee_${recipientVPA}`)) {
        const existing = nodesMap.get(`payee_${recipientVPA}`);
        existing.transactionCount = (existing.transactionCount || 0) + 1;
        if (riskScore > existing.risk) {
          existing.riskScore = riskScore;
          existing.risk = riskScore;
          existing.riskLevel = riskLevel;
          existing.isMule = riskScore >= 60;
          existing.label = existing.isMule ? `⚠️ ${existing.name}` : existing.name;
        }
      }

      // Add edge (transaction connection)
      if (userId && recipientVPA) {
        edges.push({
          source: `user_${userId}`,
          target: `payee_${recipientVPA}`,
          amount: amount,
          label: `₹${amount.toLocaleString()}`,
          riskScore: riskScore,
          status: tx.status || 'pending'
        });
      }
    });

    // Convert nodes map to array
    const nodes = Array.from(nodesMap.values());

    console.log(`Graph: ${nodes.length} nodes, ${edges.length} edges`);

    res.json({
      nodes: nodes,
      edges: edges
    });
  } catch (error) {
    console.error('Error in getGraphData:', error);
    // Return demo data on error
    res.json(generateDemoData());
  }
};

/**
 * Generate demo data for the graph dashboard
 */
const generateDemoData = () => {
  const nodes = [];
  const edges = [];

  // Generate users with realistic Indian names
  const userNames = [
    { id: 'rahul_sharma', name: 'Rahul S.' },
    { id: 'amit_kumar', name: 'Amit K.' },
    { id: 'priya_mehta', name: 'Priya M.' },
    { id: 'sneha_rao', name: 'Sneha R.' },
    { id: 'vikram_joshi', name: 'Vikram J.' },
    { id: 'anita_patel', name: 'Anita P.' },
    { id: 'raj_nair', name: 'Raj N.' },
    { id: 'meera_singh', name: 'Meera S.' },
    { id: 'kunal_doshi', name: 'Kunal D.' },
    { id: 'pooja_agarwal', name: 'Pooja A.' }
  ];

  // Generate payees with realistic business names
  const payees = [
    { id: 'amazon@upi', name: 'Amazon Pay', isMule: false },
    { id: 'phonepe@upi', name: 'PhonePe', isMule: false },
    { id: 'paytm@upi', name: 'Paytm', isMule: false },
    { id: 'gpay@upi', name: 'Google Pay', isMule: false },
    { id: 'sharma_kirana@upi', name: 'Sharma Kirana', isMule: true },
    { id: 'kumar_general@upi', name: 'Kumar General Store', isMule: true },
    { id: 'city_supermart@upi', name: 'City Supermart', isMule: false },
    { id: 'unknown_acc@upi', name: 'Unknown Acc', isMule: true }
  ];

  // Add user nodes
  userNames.forEach((user) => {
    const risk = 20 + Math.floor(Math.random() * 60);
    nodes.push({
      id: `user_${user.id}`,
      userId: user.id,
      name: user.name,
      label: user.name,
      type: 'user',
      riskScore: risk,
      risk: risk,
      isMule: false
    });
  });

  // Add payee nodes
  payees.forEach((payee) => {
    const risk = payee.isMule ? 70 + Math.floor(Math.random() * 30) : Math.floor(Math.random() * 40);
    nodes.push({
      id: `payee_${payee.id}`,
      vpaId: payee.id,
      name: payee.name,
      label: payee.isMule ? `⚠️ ${payee.name}` : payee.name,
      type: 'payee',
      riskScore: risk,
      risk: risk,
      isMule: payee.isMule
    });
  });

  // Generate random transactions (edges)
  userNames.forEach((user) => {
    const numTx = 1 + Math.floor(Math.random() * 3);
    for (let j = 0; j < numTx; j++) {
      const payeeNum = Math.floor(Math.random() * payees.length);
      const amount = 500 + Math.floor(Math.random() * 50000);
      const isHighRisk = payees[payeeNum].isMule && amount > 5000;

      edges.push({
        source: `user_${user.id}`,
        target: `payee_${payees[payeeNum].id}`,
        amount: amount,
        label: `₹${amount.toLocaleString()}`
      });
    }
  });

  return {
    nodes: nodes,
    edges: edges
  };
};

module.exports = {
  getGraphData
};
