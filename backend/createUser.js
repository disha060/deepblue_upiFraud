const mongoose = require('mongoose');
const bcrypt = require('bcryptjs');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    const newPassword = 'T@12345';
    const hashedPassword = await bcrypt.hash(newPassword, 10);
    
    const newUser = {
      username: 'taniya_nagdev',
      email: '2023.taniya.nagdev@ves.ac.in',
      password: hashedPassword,
      role: 'user',
      isActive: true,
      profile: {
        firstName: 'Taniya',
        lastName: 'Nagdev'
      },
      languagePreference: 'en',
      knownDevices: [],
      trustedCircle: [],
      circleFraudReports: [],
      phoneNumber: '',
      privacySettings: {
        anonymousSharing: true,
        aiDetection: true,
        behaviorLearning: false
      },
      adaptiveWeights: {
        AMOUNT_ANOMALY: 25,
        TIME_PATTERN: 15,
        NEW_PAYEE: 20,
        DEVICE_FINGERPRINT: 15,
        LOCATION_ANOMALY: 10,
        VELOCITY_CHECK: 10,
        BLACKLIST_HIT: 100,
        WHITELIST_HIT: -100
      },
      learningStats: {
        totalFeedbackCount: 0,
        falsePositiveCount: 0,
        falseNegativeCount: 0,
        learningConfidence: 0
      },
      dailyTransactionLimit: null,
      lastLogoutAll: null,
      twoFactorSecret: null,
      twoFactorEnabled: false,
      backupCodes: [],
      devices: [],
      transactions: [],
      blockedVPAs: [],
      createdAt: new Date(),
      updatedAt: new Date()
    };
    
    const result = await mongoose.connection.collection('users').insertOne(newUser);
    
    if (result.insertedId) {
      console.log('✅ User created successfully!');
      console.log('Email: 2023.taniya.nagdev@ves.ac.in');
      console.log('Password: T@12345');
    }
    process.exit(0);
  })
  .catch(e => {
    console.error('Error:', e);
    process.exit(1);
  });
