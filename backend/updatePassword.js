const mongoose = require('mongoose');
const bcrypt = require('bcryptjs');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    const newPassword = 'abcd1234';
    const hashedPassword = await bcrypt.hash(newPassword, 10);
    
    const result = await mongoose.connection.collection('users').updateOne(
      { email: '2023.disha.kulkarni@ves.ac.in' },
      { $set: { password: hashedPassword } }
    );
    
    if (result.modifiedCount > 0) {
      console.log('✅ Password updated successfully!');
      console.log('Email: 2023.disha.kulkarni@ves.ac.in');
      console.log('New Password: abcd1234');
    } else {
      console.log('⚠️ User not found or password unchanged');
    }
    process.exit(0);
  })
  .catch(e => {
    console.error('Error:', e);
    process.exit(1);
  });
