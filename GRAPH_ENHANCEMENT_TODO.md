# Graph Enhancement Implementation TODO

## Status: The improvements already exist in neo4j_client_improved.py but need to be integrated

## Current State:
- ✅ Fraud rings with risk levels - IMPLEMENTED in neo4j_client_improved.py
- ✅ Cyclic transaction detection - IMPLEMENTED in neo4j_client_improved.py  
- ✅ Time-based mule detection - IMPLEMENTED in neo4j_client_improved.py
- ✅ Amount similarity analysis - IMPLEMENTED in neo4j_client_improved.py
- ✅ Combined signals for devices - IMPLEMENTED in neo4j_client_improved.py
- ✅ Real-time graph updates - IMPLEMENTED in neo4j_client_improved.py
- ✅ Graph Risk Score calculation - IMPLEMENTED in neo4j_client_improved.py

## What Needs to Be Done:

### 1. Update graph/api/server.py to expose improved endpoints
- [ ] Add endpoint for cyclic transaction detection
- [ ] Add endpoint for enhanced mule detection with time/amount analysis
- [ ] Add endpoint for enhanced fraud ring detection with thresholds
- [ ] Add endpoint for combined shared device analysis with new account detection

### 2. Update backend/services/GraphDetectionService.js
- [ ] Add time window analysis for mule detection
- [ ] Add amount similarity detection for structured fraud
- [ ] Add cyclic pattern detection
- [ ] Add improved fraud ring thresholds (5+ = HIGH, 3-4 = MEDIUM)
- [ ] Add combined signal detection for shared devices

### 3. Visualization (Optional Enhancement)
- [ ] Ensure Neo4j Bloom visualization is integrated
- [ ] Add red node highlighting for suspicious entities
- [ ] Add edge thickness for transaction frequency

## Implementation Steps:

### Step 1: Update graph/api/server.py
The API server needs to use Neo4jClientImproved and expose all the new endpoints

### Step 2: Update GraphDetectionService.js 
Add the advanced detection methods as fallbacks when Neo4j is unavailable

### Step 3: Test the integration
Verify all endpoints work correctly

---

## Technical Details from neo4j_client_improved.py:

### Fraud Ring Risk Levels:
- HIGH: 5+ users → 30 points
- MEDIUM: 3-4 users → 20 points
- LOW: <3 users → 0 points

### Mule Account Detection:
- Time window: >10 tx/hour = rapid_burst (85 risk)
- Amount similarity: structured_ratio > 0.5 = 40 points
- Coefficient of variation < 0.5 = 35 points (clustering)

### Shared Device Detection:
- Fraud: 4+ users + >50% new accounts = 85 risk
- Elevated: 3+ users = 50 risk
- Legitimate: <3 users = 20 risk

### Graph Risk Score:
- Mule account recipient: +40
- Shared device: +30
- Fraud ring involvement: +35
