const mongoose = require('mongoose');

mongoose.connect('mongodb://127.0.0.1:27017/upifrauddb').then(async () => {
  const User = require('./models/User');
  const PaymentRequest = require('./models/PaymentRequest');
  
  console.log('=== Users ===');
  const users = await User.find({}).select('email upiId profile.upiId username _id').limit(5).lean();
  console.log(JSON.stringify(users, null, 2));
  
  console.log('\n=== Payment Requests ===');
  const requests = await PaymentRequest.find({}).lean();
  console.log(JSON.stringify(requests, null, 2));
  
  process.exit(0);
}).catch(e => {
  console.log('Error:', e);
  process.exit(1);
});
