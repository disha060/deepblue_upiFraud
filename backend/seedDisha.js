const mongoose = require('mongoose');
const User = require('./models/User');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    try {
      const user = await User.create({
        username: 'disha_kulkarni',
        email: '2023.disha.kulkarni@ves.ac.in',
        password: 'abcd1234',
        role: 'user',
        phoneNumber: '9876543211',
        profile: {
          firstName: 'Disha',
          lastName: 'Kulkarni'
        },
        trustedCircle: [],
        circleFraudReports: []
      });

      console.log('✅ User created successfully!');
      console.log('Email: 2023.disha.kulkarni@ves.ac.in');
      console.log('Password: abcd1234');
      process.exit(0);
    } catch (error) {
      if (error.code === 11000) {
        console.log('⚠️ User with this email already exists!');
      } else {
        console.error('Error:', error);
      }
      process.exit(1);
    }
  })
  .catch(e => {
    console.error('Error:', e);
    process.exit(1);
  });
