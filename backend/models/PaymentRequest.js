const mongoose = require('mongoose');

const paymentRequestSchema = new mongoose.Schema({
  requestId: {
    type: String,
    required: true,
    unique: true,
    index: true
  },
  recipientVPA: {
    type: String,
    required: true,
    trim: true,
    lowercase: true,
    index: true
  },
  senderVPA: {
    type: String,
    required: true,
    trim: true,
    lowercase: true
  },
  amount: {
    type: Number,
    required: true,
    min: 0
  },
  description: {
    type: String,
    required: false,
    trim: true
  },
  status: {
    type: String,
    enum: ['pending', 'accepted', 'rejected', 'expired', 'cancelled', 'processed'],
    default: 'pending',
    index: true
  },
  riskScore: {
    type: Number,
    default: 0,
    min: 0,
    max: 100
  },
  riskLevel: {
    type: String,
    enum: ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'],
    default: 'LOW'
  },
  riskFactors: [{
    type: String
  }],
  requestedAt: {
    type: Date,
    default: Date.now
  },
  expiresAt: {
    type: Date,
    required: true
  },
  respondedAt: {
    type: Date
  },
  fraudAnalysis: {
    isSuspicious: {
      type: Boolean,
      default: false
    },
    reason: {
      type: String
    },
    details: {
      type: mongoose.Schema.Types.Mixed
    }
  },
  userId: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: true
  }
}, {
  timestamps: true
});

// Index for efficient querying
paymentRequestSchema.index({ recipientVPA: 1, status: 1 });
paymentRequestSchema.index({ userId: 1, status: 1 });
paymentRequestSchema.index({ expiresAt: 1 });

module.exports = mongoose.model('PaymentRequest', paymentRequestSchema);