"""
Interactive Graph Visualization for UPI Fraud Detection

This module provides an interactive HTML-based graph visualization using Cytoscape.js.
It creates a visual representation of the fraud detection graph with:
- Nodes color-coded by risk level (red for suspicious, green for normal)
- Edges with thickness based on transaction frequency
- Highlighted fraud rings and mule account clusters
- Real-time filtering and exploration

Usage:
    python visualize_graph_interactive.py
    
Then open http://localhost:5000 in your browser.
"""

import os
import sys
from pathlib import Path
from neo4j import GraphDatabase
from flask import Flask, render_template_string, jsonify, request
import json
import logging

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# HTML Template for the visualization
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>UPI Fraud Detection Graph Visualization</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.26.0/cytoscape.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/dagre/0.8.5/dagre.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape-dagre/2.5.0/cytoscape-dagre.min.js"></script>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 0;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            color: #fff;
        }
        
        #header {
            background: rgba(0, 0, 0, 0.3);
            padding: 15px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 2px solid #0f3460;
        }
        
        #header h1 {
            margin: 0;
            font-size: 24px;
            color: #00d9ff;
        }
        
        #stats {
            display: flex;
            gap: 20px;
        }
        
        .stat-box {
            background: rgba(255, 255, 255, 0.1);
            padding: 10px 15px;
            border-radius: 8px;
            text-align: center;
        }
        
        .stat-box .number {
            font-size: 24px;
            font-weight: bold;
            color: #00d9ff;
        }
        
        .stat-box .label {
            font-size: 12px;
            color: #aaa;
        }
        
        #controls {
            background: rgba(0, 0, 0, 0.3);
            padding: 15px 20px;
            display: flex;
            gap: 15px;
            flex-wrap: wrap;
            align-items: center;
        }
        
        button {
            background: #0f3460;
            color: #fff;
            border: 1px solid #00d9ff;
            padding: 8px 16px;
            border-radius: 5px;
            cursor: pointer;
            transition: all 0.3s;
        }
        
        button:hover {
            background: #00d9ff;
            color: #1a1a2e;
        }
        
        button.active {
            background: #e94560;
            border-color: #e94560;
        }
        
        select {
            background: #0f3460;
            color: #fff;
            border: 1px solid #00d9ff;
            padding: 8px 12px;
            border-radius: 5px;
        }
        
        #cy {
            width: 100%;
            height: calc(100vh - 150px);
        }
        
        #legend {
            position: absolute;
            bottom: 20px;
            left: 20px;
            background: rgba(0, 0, 0, 0.8);
            padding: 15px;
            border-radius: 8px;
            z-index: 100;
        }
        
        .legend-item {
            display: flex;
            align-items: center;
            gap: 10px;
            margin: 5px 0;
        }
        
        .legend-color {
            width: 20px;
            height: 20px;
            border-radius: 50%;
        }
        
        #info-panel {
            position: absolute;
            top: 120px;
            right: 20px;
            width: 300px;
            background: rgba(0, 0, 0, 0.8);
            padding: 15px;
            border-radius: 8px;
            z-index: 100;
            display: none;
        }
        
        #info-panel h3 {
            margin-top: 0;
            color: #00d9ff;
        }
        
        .risk-critical { background: #e94560; }
        .risk-high { background: #ff6b6b; }
        .risk-medium { background: #ffd93d; }
        .risk-low { background: #6bcb77; }
        .risk-minimal { background: #4d96ff; }
        
        .loading {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            font-size: 24px;
            color: #00d9ff;
        }
    </style>
</head>
<body>
    <div id="header">
        <h1>🔍 UPI Fraud Detection Graph</h1>
        <div id="stats">
            <div class="stat-box">
                <div class="number" id="userCount">0</div>
                <div class="label">Users</div>
            </div>
            <div class="stat-box">
                <div class="number" id="payeeCount">0</div>
                <div class="label">Payees</div>
            </div>
            <div class="stat-box">
                <div class="number" id="deviceCount">0</div>
                <div class="label">Devices</div>
            </div>
            <div class="stat-box">
                <div class="number" id="fraudCount">0</div>
                <div class="label">Fraud Rings</div>
            </div>
        </div>
    </div>
    
    <div id="controls">
        <button onclick="loadGraphData()">🔄 Refresh</button>
        <button onclick="fitGraph()">⊞ Fit</button>
        <button onclick="toggleLayout()">📊 Toggle Layout</button>
        <select id="riskFilter" onchange="filterByRisk()">
            <option value="all">All Risk Levels</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
        </select>
        <select id="typeFilter" onchange="filterByType()">
            <option value="all">All Types</option>
            <option value="User">Users</option>
            <option value="Payee">Payees</option>
            <option value="Device">Devices</option>
        </select>
        <button onclick="highlightFraudRings()">💰 Highlight Fraud Rings</button>
        <button onclick="highlightMuleAccounts()">🚨 Highlight Mule Accounts</button>
    </div>
    
    <div id="cy"></div>
    
    <div id="legend">
        <h4 style="margin: 0 0 10px 0;">Legend</h4>
        <div class="legend-item">
            <div class="legend-color" style="background: #e94560;"></div>
            <span>Critical Risk</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #ff6b6b;"></div>
            <span>High Risk</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #ffd93d;"></div>
            <span>Medium Risk</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #6bcb77;"></div>
            <span>Low Risk</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #4d96ff;"></div>
            <span>Minimal Risk</span>
        </div>
        <hr style="border-color: #333;">
        <div class="legend-item">
            <div class="legend-color" style="background: #fff; border: 2px solid #00d9ff;"></div>
            <span>User</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #fff; border: 2px solid #e94560;"></div>
            <span>Payee (Mule)</span>
        </div>
        <div class="legend-item">
            <div class="legend-color" style="background: #fff; border: 2px solid #ffd93d;"></div>
            <span>Device</span>
        </div>
    </div>
    
    <div id="info-panel">
        <h3>Node Details</h3>
        <div id="info-content"></div>
    </div>
    
    <div class="loading" id="loading">Loading graph data...</div>

    <script>
        var cy;
        var currentLayout = 'dagre';
        
        // Initialize Cytoscape
        document.addEventListener('DOMContentLoaded', function() {
            loadGraphData();
        });
        
        function loadGraphData() {
            document.getElementById('loading').style.display = 'block';
            
            fetch('/api/graph-data')
                .then(response => response.json())
                .then(data => {
                    document.getElementById('loading').style.display = 'none';
                    
                    // Update stats
                    document.getElementById('userCount').textContent = data.stats.users;
                    document.getElementById('payeeCount').textContent = data.stats.payees;
                    document.getElementById('deviceCount').textContent = data.stats.devices;
                    document.getElementById('fraudCount').textContent = data.fraud_rings.length;
                    
                    // Create Cytoscape instance
                    cy = cytoscape({
                        container: document.getElementById('cy'),
                        elements: data.elements,
                        style: [
                            {
                                selector: 'node',
                                style: {
                                    'background-color': 'data(color)',
                                    'label': 'data(label)',
                                    'color': '#fff',
                                    'font-size': '10px',
                                    'text-valign': 'center',
                                    'text-halign': 'bottom',
                                    'width': 'data(size)',
                                    'height': 'data(size)',
                                    'border-width': 2,
                                    'border-color': 'data(borderColor)'
                                }
                            },
                            {
                                selector: 'edge',
                                style: {
                                    'width': 'data(width)',
                                    'line-color': 'data(color)',
                                    'target-arrow-color': 'data(color)',
                                    'target-arrow-shape': 'triangle',
                                    'opacity': 0.7
                                }
                            },
                            {
                                selector: ':selected',
                                style: {
                                    'border-width': 4,
                                    'border-color': '#00d9ff'
                                }
                            }
                        ],
                        layout: {
                            name: 'dagre',
                            rankDir: 'LR',
                            padding: 50,
                            nodeSep: 50,
                            rankSep: 100
                        }
                    });
                    
                    // Add click event to show node info
                    cy.on('tap', 'node', function(evt){
                        var node = evt.target;
                        showNodeInfo(node.data());
                    });
                    
                    // Add click event to close info panel
                    cy.on('tap', function(evt){
                        if(evt.target === cy){
                            document.getElementById('info-panel').style.display = 'none';
                        }
                    });
                })
                .catch(error => {
                    document.getElementById('loading').textContent = 'Error loading data: ' + error;
                });
        }
        
        function showNodeInfo(data) {
            var panel = document.getElementById('info-panel');
            var content = document.getElementById('info-content');
            
            var html = '<p><strong>ID:</strong> ' + data.id + '</p>';
            html += '<p><strong>Type:</strong> ' + data.type + '</p>';
            html += '<p><strong>Risk Level:</strong> ' + (data.riskLevel || 'N/A') + '</p>';
            html += '<p><strong>Risk Score:</strong> ' + (data.riskScore || 'N/A') + '</p>';
            
            if (data.details) {
                html += '<hr><h4>Details:</h4>';
                for (var key in data.details) {
                    html += '<p><strong>' + key + ':</strong> ' + data.details[key] + '</p>';
                }
            }
            
            content.innerHTML = html;
            panel.style.display = 'block';
        }
        
        function fitGraph() {
            cy.fit(50);
        }
        
        function toggleLayout() {
            if (currentLayout === 'dagre') {
                currentLayout = 'cose';
            } else {
                currentLayout = 'dagre';
            }
            
            cy.layout({
                name: currentLayout,
                rankDir: 'LR',
                padding: 50
            }).run();
        }
        
        function filterByRisk() {
            var risk = document.getElementById('riskFilter').value;
            
            if (risk === 'all') {
                cy.elements().removeClass('faded');
            } else {
                cy.elements().removeClass('faded');
                cy.elements().not('[riskLevel = "' + risk + '"]').addClass('faded');
            }
        }
        
        function filterByType() {
            var type = document.getElementById('typeFilter').value;
            
            if (type === 'all') {
                cy.elements().removeClass('faded');
            } else {
                cy.elements().removeClass('faded');
                cy.elements().not('[type = "' + type + '"]').addClass('faded');
            }
        }
        
        function highlightFraudRings() {
            cy.elements().removeClass('highlighted');
            cy.elements('[isInFraudRing = "true"]').addClass('highlighted');
            
            cy.elements().not('.highlighted').addClass('faded');
            cy.elements('.highlighted').removeClass('faded');
        }
        
        function highlightMuleAccounts() {
            cy.elements().removeClass('highlighted');
            cy.elements('[isMuleAccount = "true"]').addClass('highlighted');
            
            cy.elements().not('.highlighted').addClass('faded');
            cy.elements('.highlighted').removeClass('faded');
        }
        
        // Add styles for faded elements
        cy && cy.style()
            .selector('.faded')
            .style({'opacity': 0.1})
            .selector('.highlighted')
            .style({'opacity': 1, 'border-width': 4})
            .update();
    </script>
</body>
</html>
"""


class GraphVisualizationServer:
    """Flask server for serving the interactive graph visualization."""
    
    def __init__(self, neo4j_uri=None, username=None, password=None):
        self.uri = neo4j_uri or os.getenv("NEO4J_URI", "neo4j://localhost:7687")
        self.username = username or os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password")
        self.driver = None
        self.app = Flask(__name__)
        self._setup_routes()
        self._connect()
    
    def _connect(self):
        """Establish connection to Neo4j."""
        try:
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.username, self.password)
            )
            logger.info(f"Connected to Neo4j at {self.uri}")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            self.driver = None
    
    def _setup_routes(self):
        """Set up Flask routes."""
        
        @self.app.route('/')
        def index():
            return render_template_string(HTML_TEMPLATE)
        
        @self.app.route('/api/graph-data')
        def get_graph_data():
            return jsonify(self._get_graph_data())
    
    def _get_graph_data(self):
        """Get graph data from Neo4j for visualization."""
        if not self.driver:
            return {"elements": [], "stats": {}, "fraud_rings": []}
        
        elements = []
        fraud_rings = []
        stats = {"users": 0, "payees": 0, "devices": 0}
        
        try:
            with self.driver.session() as session:
                # Get all nodes
                result = session.run("""
                    MATCH (n) 
                    RETURN labels(n)[0] as type, n.userId as userId, n.vpaId as vpaId, 
                           n.deviceId as deviceId, n.name as name, n.riskScore as riskScore
                    LIMIT 100
                """)
                
                node_map = {}
                for record in result:
                    node_type = record["type"]
                    node_id = record["userId"] or record["vpaId"] or record["deviceId"] or "unknown"
                    
                    # Determine risk level and color
                    risk_score = record.get("riskScore") or 0
                    risk_level, color, border_color = self._get_risk_colors(risk_score, node_type)
                    
                    # Calculate node size based on type
                    size = 30 if node_type == "User" else 40 if node_type == "Payee" else 25
                    
                    # Create label
                    label = node_id[:15] + "..." if len(str(node_id)) > 15 else str(node_id)
                    
                    elements.append({
                        "data": {
                            "id": node_id,
                            "label": label,
                            "type": node_type,
                            "riskLevel": risk_level,
                            "riskScore": risk_score,
                            "color": color,
                            "borderColor": border_color,
                            "size": size,
                            "isInFraudRing": "false",
                            "isMuleAccount": "false",
                            "details": {
                                "Type": node_type,
                                "Risk Score": str(risk_score)
                            }
                        }
                    })
                    
                    node_map[node_id] = True
                    if node_type == "User":
                        stats["users"] += 1
                    elif node_type == "Payee":
                        stats["payees"] += 1
                    elif node_type == "Device":
                        stats["devices"] += 1
                
                # Get fraud rings
                ring_result = session.run("""
                    MATCH (u:User)-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
                    WITH u, collect(DISTINCT p.vpaId) as payees, collect(DISTINCT other.userId) as users
                    WHERE size(users) >= 2
                    RETURN users, payees, size(users) as ringSize
                    LIMIT 10
                """)
                
                for record in ring_result:
                    fraud_rings.append({
                        "users": record["users"],
                        "payees": record["payees"],
                        "ringSize": record["ringSize"]
                    })
                    
                    # Mark nodes in fraud rings
                    for user in record["users"]:
                        for elem in elements:
                            if elem["data"]["id"] == user:
                                elem["data"]["isInFraudRing"] = "true"
                                elem["data"]["riskLevel"] = "high"
                                elem["data"]["color"] = "#ff6b6b"
                
                # Get mule accounts
                mule_result = session.run("""
                    MATCH (u:User)-[r:PAID_TO]->(p:Payee)
                    WITH p, count(DISTINCT u) as senderCount
                    WHERE senderCount >= 5
                    RETURN p.vpaId as vpaId, senderCount
                    LIMIT 20
                """)
                
                for record in mule_result:
                    vpa_id = record["vpaId"]
                    for elem in elements:
                        if elem["data"]["id"] == vpa_id:
                            elem["data"]["isMuleAccount"] = "true"
                            elem["data"]["riskLevel"] = "critical"
                            elem["data"]["color"] = "#e94560"
                            elem["data"]["details"]["Senders"] = str(record["senderCount"])
                
                # Get edges (transactions)
                edge_result = session.run("""
                    MATCH (u:User)-[r:PAID_TO]->(p:Payee)
                    RETURN u.userId as source, p.vpaId as target, r.amount as amount
                    LIMIT 150
                """)
                
                for record in edge_result:
                    source = record["source"]
                    target = record["target"]
                    amount = record["amount"] or 0
                    
                    # Determine edge width based on amount
                    width = min(max(amount / 1000, 1), 10)
                    
                    # Color based on amount (red for high amounts)
                    if amount > 10000:
                        edge_color = "#e94560"
                    elif amount > 5000:
                        edge_color = "#ffd93d"
                    else:
                        edge_color = "#4d96ff"
                    
                    elements.append({
                        "data": {
                            "source": source,
                            "target": target,
                            "width": width,
                            "color": edge_color,
                            "amount": amount
                        }
                    })
        
        except Exception as e:
            logger.error(f"Error getting graph data: {e}")
        
        return {
            "elements": elements,
            "stats": stats,
            "fraud_rings": fraud_rings
        }
    
    def _get_risk_colors(self, risk_score, node_type):
        """Get risk level and colors based on risk score and node type."""
        # For Payees with high transaction counts
        if node_type == "Payee" and risk_score > 70:
            return "critical", "#e94560", "#ff0000"
        elif node_type == "Payee" and risk_score > 40:
            return "high", "#ff6b6b", "#ff4444"
        elif node_type == "Device":
            return "low", "#6bcb77", "#4CAF50"
        
        # For Users based on risk score
        if risk_score >= 80:
            return "critical", "#e94560", "#ff0000"
        elif risk_score >= 60:
            return "high", "#ff6b6b", "#ff4444"
        elif risk_score >= 40:
            return "medium", "#ffd93d", "#FFC107"
        elif risk_score >= 20:
            return "low", "#6bcb77", "#4CAF50"
        else:
            return "minimal", "#4d96ff", "#2196F3"
    
    def run(self, host='0.0.0.0', port=5000):
        """Run the Flask server."""
        print(f"\n🚀 Starting Graph Visualization Server...")
        print(f"   Open http://localhost:{port} in your browser")
        print(f"   Press Ctrl+C to stop\n")
        self.app.run(host=host, port=port, debug=False)


def main():
    """Main entry point."""
    server = GraphVisualizationServer()
    server.run()


if __name__ == "__main__":
    main()
