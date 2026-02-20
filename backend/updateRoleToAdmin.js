const mongoose = require('mongoose');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(() => {
    return mongoose.connection.collection('users').updateOne(
      { email: '2023.vaishnavi.kumbhar@ves.ac.in' },
      { $set: { role: 'admin' } }
    );
  })
  .then(() => {
    console.log('✅ Role updated to admin successfully!');
    process.exit(0);
  })
  .catch(e => {
    console.error('Error:', e);
    process.exit(1);
  });
