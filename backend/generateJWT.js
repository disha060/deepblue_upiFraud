const mongoose = require('mongoose');
const dotenv = require('dotenv');
const User = require('./models/User');
const { generateToken } = require('./utils/jwt');

dotenv.config({ path: './.env' });

const connectDB = async () => {
  try {
    await mongoose.connect(process.env.MONGODB_URI || 'mongodb://localhost:27017/upifrauddb', {
      useNewUrlParser: true,
      useUnifiedTopology: true,
    });
    console.log('MongoDB Connected for JWT generation');
  } catch (error) {
    console.error('Database connection error:', error);
    process.exit(1);
  }
};

const generateAdminToken = async () => {
  try {
    await connectDB();

    const adminUser = await User.findOne({ role: 'admin' });

    if (!adminUser) {
      console.error('Admin user not found!');
      process.exit(1);
    }

    const token = generateToken({ id: adminUser._id, role: adminUser.role });

    console.log('Generated JWT Token:');
    console.log(token);

    process.exit(0);
  } catch (error) {
    console.error('Error generating token:', error);
    process.exit(1);
  }
};

generateAdminToken();
