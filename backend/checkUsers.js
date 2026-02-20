const mongoose = require('mongoose');

mongoose.connect('mongodb://localhost:27017/upifrauddb')
  .then(async () => {
    const users = await mongoose.connection.collection('users').find({}, {email: 1, username: 1}).toArray();
    console.log(JSON.stringify(users, null, 2));
    process.exit(0);
  })
  .catch(e => {
    console.error(e);
    process.exit(1);
  });
