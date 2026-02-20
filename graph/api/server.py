"""
Graph API Server for UPI Fraud Detection - IMPROVED VERSION

This Flask API provides endpoints for graph-based fraud detection.
It integrates with Neo4j to provide real-time fraud analysis.

Enhanced Features:
- Fraud rings with risk levels (HIGH: 5+, MEDIUM: 3-4)
- Cyclic transaction detection (money laundering patterns)
- Time-based mule account detection
- Amount similarity analysis for structured fraud
- Combined signals for shared device detection
- Real-time graph risk scoring

Endpoints:
- /health - Health check
- /graph/score - Get graph-based risk score for a transaction
- /graph/real-time/score - Real-time risk scoring for new transactions
- /graph/fraud-rings - Get all detected fraud rings
- /graph/fraud-rings/enhanced - Get fraud rings with risk levels
- /graph/cyclic-transactions - Detect cyclic money laundering patterns
- /graph/mule-accounts - Get all detected mule accounts
- /graph/mule-accounts/enhanced - Mule accounts with time & amount analysis
- /graph/shared-devices - Get all shared devices
- /graph/shared-devices/enhanced - Shared devices with combined signals
- /graph/alerts - Get all fraud alerts
- /graph/sync - Sync data from MongoDB to Neo4j
- /graph/stats - Get database statistics
- /graph/user/<user_id> - Get graph around specific user

Usage:
    python api/server.py
"""

import os
import sys
from pathlib import Path
from flask import Flask, jsonify, request
from flask_cors import CORS
import logging
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# Import both clients - improved and base
from graph.neo4j_client_improved import Neo4jClientImproved
from graph.neo4j_client import Neo4jClient
from graph.fraud_ring_detection import FraudRingDetector, get_ring_alerts
from graph.mule_account_detection import MuleAccountDetector, get_mule_alerts
from graph.sync_from_mongodb import full_sync, incremental_sync

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__)
CORS(app)

# Neo4j clients
neo4j_client = None
neo4j_client_improved = None


def get_neo4j():
    """Get or create Neo4j client (base version)."""
    global neo4j_client
    if neo4j_client is None:
        neo4j_client = Neo4jClient()
    return neo4j_client


def get_neo4j_improved():
    """Get or create Neo4j client (improved version with enhanced detection)."""
    global neo4j_client_improved
    if neo4j_client_improved is None:
        neo4j_client_improved = Neo4jClientImproved()
    return neo4j_client_improved


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    client = get_neo4j()
    neo4j_status = client.verify_connectivity() if client.driver else False
    
    return jsonify({
        "status": "healthy" if neo4j_status else "degraded",
        "neo4j": "connected" if neo4j_status else "disconnected",
        "timestamp": __import__('datetime').datetime.now().isoformat()
    })


@app.route('/graph/score', methods=['POST', 'GET'])
def get_graph_score():
    """
    Get graph-based risk score for a transaction.
    
    POST Request body:
    {
        "fromUserId": "user123",
        "toVpaId": "recipient@upi"
    }
    
    GET Query params:
    ?fromUserId=user123&toVpaId=recipient@upi
    
    Response:
    {
        "graph_score": 45,
        "factors": ["shared_device", "mule_account"],
        "is_suspicious": true
    }
    """
    # Support both GET and POST
    if request.method == 'GET':
        from_user_id = request.args.get('fromUserId')
        to_vpa_id = request.args.get('toVpaId')
    else:
        data = request.json or {}
        from_user_id = data.get('fromUserId')
        to_vpa_id = data.get('toVpaId')
    
    if not from_user_id or not to_vpa_id:
        return jsonify({
            "error": "Missing required fields",
            "message": "Please provide fromUserId and toVpaId",
            "example_post": {"fromUserId": "user123", "toVpaId": "recipient@upi"},
            "example_get": "/graph/score?fromUserId=user123&toVpaId=recipient@upi"
        }), 400
    
    try:
        client = get_neo4j()
        
        # Get payee risk score
        payee_score = client.get_payee_risk_score(to_vpa_id)
        
        # Get transaction-specific graph analysis
        graph_analysis = client.calculate_transaction_graph_score(from_user_id, to_vpa_id)
        
        # Combine scores
        final_score = max(payee_score, graph_analysis.get("graph_score", 0))
        
        return jsonify({
            "graph_score": final_score,
            "factors": graph_analysis.get("factors", []),
            "payee_risk": payee_score,
            "is_suspicious": final_score > 30
        })
        
    except Exception as e:
        logger.error(f"Error calculating graph score: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/fraud-rings', methods=['GET'])
def get_fraud_rings():
    """
    Get all detected fraud rings.
    
    Query parameters:
    - minUsers: Minimum number of users in ring (default: 3)
    
    Response:
    {
        "rings": [
            {
                "members": ["user1", "user2"],
                "common_payees": ["payee1@upi"],
                "ring_size": 2
            }
        ]
    }
    """
    min_users = int(request.args.get('minUsers', 3))
    
    try:
        client = get_neo4j()
        detector = FraudRingDetector(client)
        rings = detector.find_all_rings(min_users=min_users)
        
        return jsonify({"rings": rings, "count": len(rings)})
        
    except Exception as e:
        logger.error(f"Error finding fraud rings: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/fraud-rings/enhanced', methods=['GET'])
def get_fraud_rings_enhanced():
    """
    Get fraud rings with risk levels using improved detection.
    
    Risk Levels:
    - HIGH: 5+ users sharing common payees
    - MEDIUM: 3-4 users sharing common payees
    - LOW: <3 users (below threshold)
    
    Query parameters:
    - minUsers: Minimum number of users (default: 3)
    """
    min_users = int(request.args.get('minUsers', 3))
    
    try:
        client = get_neo4j_improved()
        rings = client.find_fraud_rings(min_users=min_users)
        
        return jsonify({
            "rings": rings, 
            "count": len(rings),
            "risk_levels": {
                "HIGH": "5+ users - Likely organized fraud ring",
                "MEDIUM": "3-4 users - Potential fraud activity",
                "LOW": "<3 users - Below threshold"
            }
        })
        
    except Exception as e:
        logger.error(f"Error finding enhanced fraud rings: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/cyclic-transactions', methods=['GET'])
def get_cyclic_transactions():
    """
    Detect cyclic transaction patterns (money laundering).
    
    Cyclic patterns:
    User A -> Payee B -> User B -> Payee C -> User C -> Payee A
    """
    try:
        client = get_neo4j_improved()
        cycles = client.find_cyclic_transactions()
        
        return jsonify({
            "cycles": cycles,
            "count": len(cycles),
            "description": "Cyclic transactions indicate possible money laundering"
        })
        
    except Exception as e:
        logger.error(f"Error finding cyclic transactions: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/mule-accounts', methods=['GET'])
def get_mule_accounts():
    """
    Get all detected mule accounts.
    
    Query parameters:
    - minSenders: Minimum number of senders (default: 5)
    
    Response:
    {
        "mules": [
            {
                "vpa_id": "mule@upi",
                "sender_count": 10,
                "risk_score": 75
            }
        ]
    }
    """
    min_senders = int(request.args.get('minSenders', 5))
    
    try:
        client = get_neo4j()
        detector = MuleAccountDetector(client)
        mules = detector.find_all_mule_accounts(min_senders=min_senders)
        
        return jsonify({"mules": mules, "count": len(mules)})
        
    except Exception as e:
        logger.error(f"Error finding mule accounts: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/shared-devices', methods=['GET'])
def get_shared_devices():
    """
    Get all shared devices.
    
    Query parameters:
    - minUsers: Minimum number of users (default: 2)
    
    Response:
    {
        "devices": [
            {
                "device_id": "device123",
                "user_count": 3,
                "risk_score": 60
            }
        ]
    }
    """
    min_users = int(request.args.get('minUsers', 2))
    
    try:
        client = get_neo4j()
        analyzer = DeviceGraphAnalyzer(client)
        devices = analyzer.find_shared_devices(min_users=min_users)
        
        return jsonify({"devices": devices, "count": len(devices)})
        
    except Exception as e:
        logger.error(f"Error finding shared devices: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/alerts', methods=['GET'])
def get_alerts():
    """
    Get all fraud alerts from graph analysis.
    
    Response:
    {
        "alerts": [
            {
                "type": "FRAUD_RING",
                "severity": "HIGH",
                "risk_score": 75
            }
        ]
    }
    """
    try:
        client = get_neo4j()
        
        alerts = []
        
        # Get fraud ring alerts
        ring_alerts = get_ring_alerts(client)
        alerts.extend(ring_alerts)
        
        # Get mule account alerts (standalone function creates its own client)
        mule_alerts = get_mule_alerts()
        alerts.extend(mule_alerts)
        
        # Get device alerts
        device_alerts = get_device_alerts(client)
        alerts.extend(device_alerts)
        
        return jsonify({"alerts": alerts, "count": len(alerts)})
        
    except Exception as e:
        logger.error(f"Error getting alerts: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/sync', methods=['POST'])
def sync_data():
    """
    Sync data from MongoDB to Neo4j.
    
    Response:
    {
        "success": true,
        "results": {...}
    }
    """
    try:
        client = get_neo4j()
        
        # Check if MongoDB is available
        from graph.sync_from_mongodb import get_mongo_collection
        test_collection = get_mongo_collection("users")
        if test_collection is None:
            return jsonify({
                "success": False,
                "error": "MongoDB not available"
            }), 503
        
        # Perform full sync
        results = full_sync(client)
        
        return jsonify({
            "success": True,
            "results": results
        })
        
    except Exception as e:
        logger.error(f"Error syncing data: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/graph/stats', methods=['GET'])
def get_stats():
    """
    Get Neo4j database statistics.
    
    Response:
    {
        "User": 100,
        "Device": 50,
        "Payee": 200,
        "relationships": 500
    }
    """
    try:
        client = get_neo4j()
        stats = client.get_stats()
        
        return jsonify(stats)
        
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/graph/user/<user_id>', methods=['GET'])
def get_user_graph(user_id):
    """
    Get graph around a specific user.
    
    Response:
    {
        "nodes": [...],
        "relationships": [...]
    }
    """
    try:
        client = get_neo4j()
        depth = int(request.args.get('depth', 2))
        
        graph = client.get_user_graph(user_id, depth=depth)
        
        return jsonify(graph)
        
    except Exception as e:
        logger.error(f"Error getting user graph: {e}")
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    port = int(os.getenv('GRAPH_API_PORT', 5002))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    
    print(f"""
🚀 Graph API Server for UPI Fraud Detection
==========================================
Port: {port}
Debug: {debug}

Endpoints:
- http://localhost:{port}/health
- http://localhost:{port}/graph/score
- http://localhost:{port}/graph/fraud-rings
- http://localhost:{port}/graph/mule-accounts
- http://localhost:{port}/graph/shared-devices
- http://localhost:{port}/graph/alerts
- http://localhost:{port}/graph/sync
- http://localhost:{port}/graph/stats
- http://localhost:{port}/graph/user/<user_id>
    """)
    
    app.run(host='0.0.0.0', port=port, debug=debug)
