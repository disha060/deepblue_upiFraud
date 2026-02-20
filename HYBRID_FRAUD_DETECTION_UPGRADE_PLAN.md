# Hybrid UPI Fraud Detection System - Upgrade Plan

## Executive Summary
This document outlines a comprehensive upgrade path from the existing rule-based UPI fraud detection system to a multi-layered hybrid system achieving >90% accuracy.

---

## Current System Analysis

### Existing Architecture (Layer 1)
- **RiskScoringEngine.js**: Rule-based scoring (0-100)
- **Weights**: Amount (25%), Time (15%), New Payee (20%), Device (15%), Location (10%), Velocity (10%)
- **Decision Thresholds**: 0-30 (Approve), 30-60 (Warn), 60-80 (Delay), 80-100 (Block)

### Data Models
- **Transaction**: amount, payee, status, timestamp, deviceInfo, location, riskScore, riskLevel, decision
- **User**: profile, devices, transactions, circleFraudReports, adaptiveWeights, learningStats

---

## Upgrade Architecture

### Layer 1: Rule-Based + Statistical Profiling (EXISTING - Keep Intact)
**Location**: `backend/services/RiskScoringEngine.js`
- ✅ Already implemented
- Outputs: Rule-Based Risk Score (0-100)
- Features: Amount anomaly, time patterns, recipient profile, blacklist checks

### Layer 2: Supervised ML - XGBoost Classifier
**New Files**:
- `ml/feature_extraction.py` - Feature extraction from transaction data
- `ml/xgboost_model.py` - XGBoost classifier training
- `ml/xgboost_predict.py` - Real-time prediction API
- `ml/model_registry.py` - Model versioning and management

**Input Features**:
- Amount deviation (z-score from user average)
- Time deviation (hours from typical)
- Recipient risk score (new/infrequent payee)
- Device fingerprint (new/known device)
- Geo-location (city/state deviation)
- Transaction type/frequency
- Velocity (transactions per hour/day)
- Historical fraud rate of recipient

**Integration**:
```
Layer2 Score = 0.5 * RuleScore + 0.5 * MLScore
```

### Layer 3: Deep Learning
**Option A: Autoencoder (Anomaly Detection)**
**New Files**:
- `ml/autoencoder_model.py` - Train on normal transactions
- `ml/autoencoder_predict.py` - Reconstruction error scoring
- Input: Same features as ML or raw transaction features
- Output: Deep Anomaly Score (0-100)

**Option B: LSTM/GRU (Sequence Detection)**
**New Files**:
- `ml/lstm_model.py` - Sequence pattern detection
- `ml/lstm_predict.py` - Sequence anomaly scoring
- Track: Login → New Payee → Small Test Transfer → Large Transfer
- Output: Sequence Anomaly Score (0-100)

**Integration**:
```
DeepScore = 0.5 * AutoencoderScore + 0.5 * LSTMScore
```

### Layer 4: Graph-Based Fraud Detection (Neo4j)
**New Files**:
- `graph/neo4j_client.py` - Neo4j connection and queries
- `graph/fraud_ring_detection.py` - Detect fraud rings
- `graph/mule_account_detection.py` - Detect mule accounts
- `graph/device_graph.py` - Build device-user graph

**Graph Nodes**:
- User (account holder)
- Payee (recipient)
- Device (phone/laptop)
- Location (IP/geo)

**Graph Edges**:
- PAYED_TO (user → payee)
- USED_DEVICE (user → device)
- LOGGED_FROM (user → location)
- SHARED_DEVICE (user ↔ user)

**Detection Patterns**:
- Fraud rings (multiple users → same payee)
- Mule accounts (received from multiple users)
- Reused devices (multiple accounts on same device)
- Velocity patterns (rapid transactions)

### Layer 5: Explainable AI (SHAP)
**New Files**:
- `ml/shap_explainer.py` - SHAP value computation
- `ml/feature_importance.py` - Global feature importance

**Outputs**:
- Why transaction was flagged
- Top contributing features
- Feature importance visualization

### Layer 6: Federated Learning (TensorFlow Federated)
**New Files**:
- `federated/client.py` - TFF client
- `federated/server.py` - TFF server
- `federated/aggregation.py` - Model aggregation

**Privacy Features**:
- Local model training on device
- Only model updates shared
- Differential privacy

---

## Implementation Phases

### Phase 1: ML Infrastructure Setup
- [ ] Set up Python environment with required packages
- [ ] Create feature extraction pipeline
- [ ] Generate sample training dataset
- [ ] Implement XGBoost model

### Phase 2: Deep Learning Models
- [ ] Implement Autoencoder for anomaly detection
- [ ] Implement LSTM for sequence detection
- [ ] Set up training pipeline
- [ ] Create prediction APIs

### Phase 3: Graph-Based Detection
- [ ] Set up Neo4j database
- [ ] Implement graph data sync from MongoDB
- [ ] Create fraud ring detection queries
- [ ] Implement real-time graph lookups

### Phase 4: Integration
- [ ] Create Node.js ↔ Python API integration
- [ ] Implement hybrid scoring logic
- [ ] Add decision thresholds
- [ ] Create SHAP explainer integration

### Phase 5: Federated Learning (Optional)
- [ ] Set up TFF infrastructure
- [ ] Implement client-side training
- [ ] Create aggregation server

### Phase 6: Testing & Optimization
- [ ] Generate comprehensive test dataset
- [ ] Measure accuracy (>90% target)
- [ ] Optimize thresholds
- [ ] Performance testing

---

## File Structure

```
upi-fraud-detection/
├── backend/
│   ├── services/
│   │   ├── RiskScoringEngine.js (existing)
│   │   ├── HybridScoringService.js (new)
│   │   └── MLIntegrationService.js (new)
│   ├── routes/
│   │   ├── mlRoutes.js (new)
│   │   └── graphRoutes.js (new)
│   └── controllers/
│       ├── mlController.js (new)
│       └── graphController.js (new)
├── ml/ (new)
│   ├── requirements.txt
│   ├── config.py
│   ├── feature_extraction.py
│   ├── data_generator.py
│   ├── xgboost_model.py
│   ├── autoencoder_model.py
│   ├── lstm_model.py
│   ├── shap_explainer.py
│   ├── model_registry.py
│   ├── api/
│   │   ├── xgboost_predict.py
│   │   ├── autoencoder_predict.py
│   │   ├── lstm_predict.py
│   │   └── unified_predict.py
│   └── models/
│       ├── xgboost_fraud_model.json
│       ├── autoencoder_model.h5
│       └── lstm_model.h5
├── graph/ (new)
│   ├── neo4j_client.py
│   ├── fraud_ring_detection.py
│   ├── mule_account_detection.py
│   └── device_graph.py
├── federated/ (new)
│   ├── client.py
│   ├── server.py
│   └── aggregation.py
└── docs/
    ├── ARCHITECTURE.md
    └── API_SPEC.md
```

---

## API Endpoints

### ML Endpoints (Python Microservices)
```
POST /api/ml/predict          - XGBoost prediction
POST /api/ml/autoencoder      - Autoencoder anomaly score
POST /api/ml/lstm             - LSTM sequence score
POST /api/ml/hybrid           - Combined ML score
GET  /api/ml/feature-importance - SHAP values
POST /api/ml/train            - Trigger model training
```

### Graph Endpoints (Python/Neo4j)
```
GET  /api/graph/user/{id}           - User graph
GET  /api/graph/payee/{vpa}          - Payee risk score
GET  /api/graph/fraud-rings          - Active fraud rings
GET  /api/graph/mule-accounts       - Suspected mule accounts
POST /api/graph/sync                 - Sync MongoDB to Neo4j
```

### Hybrid Scoring Endpoint (Node.js)
```
POST /api/transactions/hybrid-score
Body: {
  userId, amount, recipientVPA, deviceId, 
  location, timestamp, transactionHistory
}
Response: {
  ruleScore, mlScore, deepScore, graphScore,
  finalScore, riskLevel, decision,
  explanation: { topFeatures, shapValues }
}
```

---

## Scoring Formula

### Final Risk Score Calculation
```
RuleScore = RiskScoringEngine.calculateRiskScore()
MLScore = XGBoost.predict(features)
AutoencoderScore = Autoencoder.predict(features)
LSTMScore = LSTM.predict(sequence)
GraphScore = Neo4jQuery.getRiskScore()

// Combined Deep Score
DeepScore = 0.5 * AutoencoderScore + 0.5 * LSTMScore

// Layer 2 Combined
Layer2Score = 0.5 * RuleScore + 0.5 * MLScore

// Final Risk Score
FinalScore = 0.4 * RuleScore + 0.3 * MLScore + 0.3 * DeepScore

// With Graph (optional boost)
FinalScoreWithGraph = 0.35 * RuleScore + 0.25 * MLScore + 0.25 * DeepScore + 0.15 * GraphScore
```

### Decision Thresholds
```
0-20:    APPROVE (Low Risk)
21-40:   WARN + Notification (Medium-Low Risk)
41-60:   WARN + OTP (Medium Risk)
61-80:   DELAY + Manual Review (Medium-High Risk)
81-100:  BLOCK + Alert (High Risk)
```

---

## Sample Dataset Structure

### Transaction Features
```
json
{
  "transactionId": "TXN123456",
  "userId": "USER123",
  "amount": 5000,
  "hour": 14,
  "dayOfWeek": 2,
  "recipientVPA": "merchant@upi",
  "deviceId": "DEVICE123",
  "location": {
    "city": "Mumbai",
    "state": "Maharashtra",
    "latitude": 19.076,
    "longitude": 72.877
  },
  "isNewPayee": false,
  "isNewDevice": false,
  "amountZScore": 0.5,
  "timeDeviation": 1.2,
  "velocityPerHour": 2,
  "recipientFraudRate": 0.01,
  "label": 0  // 0: normal, 1: fraud
}
```

---

## Success Metrics

### Target Metrics
- **Accuracy**: > 90%
- **Precision**: > 85%
- **Recall**: > 88%
- **F1-Score**: > 86%
- **False Positive Rate**: < 5%

### Performance Targets
- Real-time scoring: < 200ms
- Model inference: < 50ms
- Graph queries: < 100ms

---

## Testing Plan

### Unit Tests
- Feature extraction
- Model predictions
- Scoring logic

### Integration Tests
- API endpoints
- Database connections
- Graph sync

### End-to-End Tests
- Full transaction flow
- Risk scoring accuracy
- Decision thresholds

---

## Next Steps (After Approval)

1. Create Python ML environment and dependencies
2. Generate sample training dataset
3. Implement feature extraction
4. Train XGBoost model
5. Implement Autoencoder
6. Implement LSTM
7. Set up Neo4j
8. Create API integrations
9. Implement hybrid scoring
10. Add SHAP explainability
11. Test and validate

---

## Questions for Clarification

1. Should we use existing MongoDB data or generate new synthetic data for training?
2. Do you have Neo4j installed or should we use a cloud instance?
3. Should federated learning be a priority or focus on Layers 1-5 first?
4. What's the timeline for this implementation?
