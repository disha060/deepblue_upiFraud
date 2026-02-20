# Graph Detection Upgrade TODO

## Task: Implement Improved Neo4j Graph Detection Features

### Phase 1: Update API Server (`graph/api/server.py`)
- [x] Import Neo4jClientImproved instead of Neo4jClient
- [ ] Add endpoint: `/graph/cyclic-transactions` - Detect cyclic money laundering patterns
- [ ] Add endpoint: `/graph/mule-accounts/enhanced` - Mule accounts with time & amount analysis
- [ ] Add endpoint: `/graph/shared-devices/enhanced` - Shared devices with combined signals
- [ ] Add endpoint: `/graph/real-time/score` - Real-time risk scoring for transactions
- [ ] Add endpoint: `/graph/fraud-rings/enhanced` - Fraud rings with risk levels
- [ ] Enhance existing endpoints to use improved detection

### Phase 2: Enhance Visualization (`graph/visualize_graph_interactive.py`)
- [ ] Add support for cyclic pattern visualization
- [ ] Add more visual indicators for enhanced detection features

### Phase 3: Update Integration
- [ ] Ensure GraphDetectionService.js can use improved features if available
