const mongoose = require('mongoose');
const dotenv = require('dotenv');
const User = require('./models/User');

dotenv.config();

const connectDB = async () => {
  try {
    await mongoose.connect(process.env.MONGODB_URI || 'mongodb://localhost:27017/upifrauddb', {
      useNewUrlParser: true,
      useUnifiedTopology: true,
    });
    console.log('MongoDB Connected for seeding');
  } catch (error) {
    console.error('Database connection error:', error);
    process.exit(1);
  }
};

const seedUser = async () => {
  try {
    await connectDB();

    // Create user with your specific email
    const user = await User.create({
      username: 'vaishnavi_kumbhar',
      email: '2023.vaishnavi.kumbhar@ves.ac.in',
      password: 'Vaishnavi@123', // You can change this password
      role: 'user',
      phoneNumber: '9876543210',
      profile: {
        firstName: 'Vaishnavi',
        lastName: 'Kumbhar'
      },
      trustedCircle: [],
      circleFraudReports: []
    });

    console.log('User created successfully:');
    console.log(`Username: ${user.username}`);
    console.log(`Email: ${user.email}`);
    console.log(`Role: ${user.role}`);
    console.log('Password: Vaishnavi@123');

    process.exit(0);
  } catch (error) {
    if (error.code === 11000) {
      console.log('User with this email already exists!');
    } else {
      console.error('Error seeding user:', error);
    }
    process.exit(1);
  }
};

seedUser();
