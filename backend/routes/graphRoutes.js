const express = require('express');
const router = express.Router();
const { getGraphData } = require('../controllers/graphController');

// GET /api/graph-data
// Returns graph nodes and edges for the fraud detection dashboard
router.get('/graph-data', getGraphData);

module.exports = router;
