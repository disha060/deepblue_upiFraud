const mongoose = require('mongoose');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    const Transaction = require('./models/Transaction');
    const tx = await Transaction.find().limit(5).lean();
    console.log('Found transactions:', tx.length);
    console.log(JSON.stringify(tx, null, 2));
    process.exit(0);
  })
  .catch(e => {
    console.log('Error:', e.message);
    process.exit(1);
  });
