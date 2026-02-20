const express = require('express');
const mongoose = require('mongoose');
const dotenv = require('dotenv');
const cors = require('cors');
const rateLimit = require('express-rate-limit');

// Load environment variables
dotenv.config();

// Import routes
const authRoutes = require('./routes/authRoutes');
const adminRoutes = require('./routes/adminRoutes');
const transactionRoutes = require('./routes/transactionRoutes');
const analysisRoutes = require('./routes/analysisRoutes');
const alertRoutes = require('./routes/alertRoutes');
const blacklistRoutes = require('./routes/blacklistRoutes');
const feedbackRoutes = require('./routes/feedbackRoutes');
const circleRoutes = require('./routes/circleRoutes');
const blockVpaRoutes = require('./routes/blockVpaRoutes');
const graphRoutes = require('./routes/graphRoutes');
const businessRoutes = require('./routes/businessRoutes');
const paymentRequestRoutes = require('./routes/paymentRequestRoutes');
const errorHandler = require('./middleware/errorHandler');

// Import Redis connection
const { connectRedis } = require('./config/redis');

const app = express();

// Rate limiting
const limiter = rateLimit({
  windowMs: 15 * 60 * 1000, // 15 minutes
  max: 100, // Limit each IP to 100 requests per windowMs
  message: 'Too many requests from this IP, please try again later.'
});
app.use(limiter);

// CORS middleware
const allowedOrigins = [
  'http://localhost:5173', 
  'http://localhost:5174', 
  'http://localhost:5175',
  'http://localhost:5500',
  'http://127.0.0.1:5500'
];
app.use(cors({
  origin: true,
  credentials: true
}));

// Body parser middleware
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true, limit: '10mb' }));

// Routes
app.use('/api/auth', authRoutes);
app.use('/api/admin', adminRoutes);
app.use('/api/transactions', transactionRoutes);
app.use('/api/analysis', analysisRoutes);
app.use('/api/alerts', alertRoutes);
app.use('/api/lists', blacklistRoutes);
app.use('/api/circle', circleRoutes);
app.use('/api', graphRoutes);


// New blacklist API routes (NPCI-like)
app.use('/api/blacklist', blacklistRoutes);

// Feedback routes for auto-learning
app.use('/api/feedback', feedbackRoutes);

// Block VPA routes (user-level blocking with auto-escalation)
app.use('/api/block-vpa', blockVpaRoutes);

// Business verification routes
app.use('/api/business', businessRoutes);

// Payment request routes
app.use('/api/payment-requests', paymentRequestRoutes);

// Health check route
app.get('/', (req, res) => {
  res.status(200).json({
    success: true,
    message: 'UPI Fraud Detection Backend API is running!',
    timestamp: new Date().toISOString()
  });
});

// Handle 404
app.use('*', (req, res) => {
  res.status(404).json({
    success: false,
    message: 'Route not found',
  });
});

// Error handling middleware
app.use(errorHandler);

const PORT = process.env.PORT || 5000;

const connectDB = require('./config/db');

// Start server after connecting to DB
const startServer = async () => {
  try {
    await connectDB();
    
    // Connect to Redis (optional - app works without Redis)
    await connectRedis();

    app.listen(PORT, () => {
      console.log(`Server running on port ${PORT}`);
    });
  } catch (error) {
    console.error('Failed to start server:', error);
    process.exit(1);
  }
};


startServer();

module.exports = app;