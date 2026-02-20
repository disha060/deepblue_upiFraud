const mongoose = require('mongoose');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    const result = await mongoose.connection.collection('users').updateOne(
      { email: '2023.disha.kulkarni@ves.ac.in' },
      { 
        $set: { 
          upiId: 'disha@bank',
          'profile.upiId': 'disha@bank'
        } 
      }
    );
    
    if (result.modifiedCount > 0) {
      console.log('✅ UPI ID added successfully!');
      console.log('UPI ID: disha@bank');
    } else {
      console.log('⚠️ User not found or already has UPI ID');
    }
    process.exit(0);
  })
  .catch(e => {
    console.error('Error:', e);
    process.exit(1);
  });
