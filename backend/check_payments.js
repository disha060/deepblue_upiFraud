const mongoose = require('mongoose');
require('dotenv').config();

// Use the same connection as in your app
const db = process.env.MONGODB_URI || 'mongodb://localhost:27017/upi_fraud_detection';
console.log('Connecting to:', db);

mongoose.connect(db);

const connection = mongoose.connection;

connection.once('open', async () => {
  console.log('Connected to database');
  
  try {
    // List all collections
    const collections = await connection.db.collections();
    console.log('Collections:', collections.map(c => c.collectionName));
    
    // Look for payment requests collection (might be named differently)
    const paymentRequestCollections = collections.filter(col => 
      col.collectionName.includes('payment') || col.collectionName.includes('request')
    );
    
    console.log('Payment-related collections:', paymentRequestCollections.map(c => c.collectionName));
    
    for (const collection of paymentRequestCollections) {
      const count = await collection.countDocuments();
      console.log(`\n${collection.collectionName} - Total documents: ${count}`);
      
      if (count > 0) {
        const sampleDocs = await collection.find({}).limit(3).toArray();
        sampleDocs.forEach((doc, idx) => {
          console.log(`  ${idx+1}. ID: ${doc._id}, Sender: ${doc.senderVPA || doc.sender}, Recipient: ${doc.recipientVPA || doc.recipient}, Status: ${doc.status}, UserID: ${doc.userId || doc.userId}`);
        });
      }
    }
    
    mongoose.connection.close();
  } catch (err) {
    console.error('Error:', err);
    mongoose.connection.close();
  }
});

connection.on('error', (err) => {
  console.error('Database connection error:', err);
});