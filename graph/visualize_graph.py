"""
Graph Visualization Script for Neo4j Fraud Detection

This script generates visualization data for the Neo4j graph that can be:
1. Viewed directly in Neo4j Browser with custom styles
2. Exported to JSON for custom visualization
3. Used with D3.js or Cytoscape.js for web visualization

Features:
- Highlights fraud rings in RED
- Shows thick edges for frequent transactions
- Highlights suspicious clusters
- Color-codes nodes by risk level
"""

import os
import sys
from pathlib import Path
from neo4j import GraphDatabase
import json
from typing import List, Dict, Any, Optional

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from graph.neo4j_client_improved import Neo4jClientImproved
except ImportError:
    from graph.neo4j_client import Neo4jClient


class GraphVisualizer:
    """Generate visualization data for Neo4j fraud detection graph."""
    
    def __init__(self):
        try:
            self.client = Neo4jClientImproved()
        except:
            self.client = Neo4jClient()
        
        # Color scheme for visualization
        self.colors = {
            # Node colors
            "User": "#4A90E2",        # Blue
            "Device": "#50C878",      # Green
            "Payee": "#9B59B6",       # Purple
            "Location": "#F39C12",    # Orange
            
            # Risk level colors
            "HIGH_RISK": "#E74C3C",    # Red
            "MEDIUM_RISK": "#F39C12",  # Orange
            "LOW_RISK": "#2ECC71",     # Green
            
            # Special colors
            "FRAUD_RING": "#E74C3C",   # Red
            "MULE_ACCOUNT": "#9B59B6",  # Purple
            "SUSPICIOUS_DEVICE": "#E67E22"  # Dark Orange
        }
        
        # Edge thickness mapping
        self.edge_thickness = {
            "high": 5,
            "medium": 3,
            "low": 1
        }
    
    def get_visualization_data(self, limit: int = 100) -> Dict[str, Any]:
        """
        Get complete visualization data for the graph.
        
        Returns:
            Dictionary with nodes, edges, and metadata for visualization
        """
        # Get database stats
        stats = self.client.get_stats()
        
        # Get fraud detection results
        fraud_rings = self.client.find_fraud_rings()
        mule_accounts = self.client.find_mule_accounts()
        shared_devices = self.client.find_shared_devices()
        
        # Get sample transactions for visualization
        transactions = self._get_transaction_sample(limit)
        
        # Build nodes and edges
        nodes = []
        edges = []
        node_ids = set()
        
        # Process transactions to build graph
        for tx in transactions:
            # Add user node
            user_id = tx.get("user_id") or tx.get("from")
            if user_id and user_id not in node_ids:
                node_ids.add(user_id)
                user_risk = self._check_user_risk(user_id, fraud_rings, shared_devices)
                nodes.append({
                    "id": user_id,
                    "label": "User",
                    "type": "User",
                    "risk": user_risk,
                    "color": self._get_node_color("User", user_risk),
                    "size": 20 if user_risk == "HIGH" else 15
                })
            
            # Add payee node
            payee_id = tx.get("payee_vpa") or tx.get("to")
            if payee_id and payee_id not in node_ids:
                node_ids.add(payee_id)
                payee_risk = self._check_payee_risk(payee_id, mule_accounts)
                nodes.append({
                    "id": payee_id,
                    "label": payee_id[:20] + "..." if len(payee_id) > 20 else payee_id,
                    "type": "Payee",
                    "risk": payee_risk,
                    "color": self._get_node_color("Payee", payee_risk),
                    "size": 20 if payee_risk == "HIGH" else 15
                })
            
            # Add edge
            if user_id and payee_id:
                amount = tx.get("amount", 0)
                edges.append({
                    "from": user_id,
                    "to": payee_id,
                    "amount": amount,
                    "thickness": self._get_edge_thickness(amount),
                    "label": f"₹{amount}"
                })
        
        # Add fraud ring highlights
        fraud_ring_data = self._build_fraud_ring_visualization(fraud_rings)
        
        # Add mule account highlights
        mule_data = self._build_mule_visualization(mule_accounts)
        
        # Add shared device highlights
        device_data = self._build_shared_device_visualization(shared_devices)
        
        return {
            "nodes": nodes,
            "edges": edges,
            "stats": stats,
            "fraud_rings": fraud_ring_data,
            "mule_accounts": mule_data,
            "shared_devices": device_data,
            "colors": self.colors,
            "legend": self._generate_legend()
        }
    
    def _get_transaction_sample(self, limit: int) -> List[Dict]:
        """Get sample transactions for visualization."""
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee)
        RETURN u.userId as user_id, p.vpaId as payee_vpa, r.amount as amount
        LIMIT $limit
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, limit=limit)
                return [
                    {
                        "user_id": record["user_id"],
                        "payee_vpa": record["payee_vpa"],
                        "amount": record.get("amount", 0)
                    }
                    for record in result
                ]
        except Exception as e:
            print(f"Error getting transactions: {e}")
            return []
    
    def _check_user_risk(self, user_id: str, fraud_rings: List, shared_devices: List) -> str:
        """Check if user is involved in fraud rings or shared devices."""
        # Check fraud rings
        for ring in fraud_rings:
            if user_id in ring.get("users", []):
                return "HIGH"
        
        # Check shared devices
        for device in shared_devices:
            if user_id in device.get("users", []):
                if device.get("risk_score", 0) > 70:
                    return "HIGH"
                elif device.get("risk_score", 0) > 40:
                    return "MEDIUM"
        
        return "LOW"
    
    def _check_payee_risk(self, payee_id: str, mule_accounts: List) -> str:
        """Check if payee is a mule account."""
        for mule in mule_accounts:
            if payee_id == mule.get("vpaId"):
                if mule.get("risk_score", 0) > 70:
                    return "HIGH"
                elif mule.get("risk_score", 0) > 40:
                    return "MEDIUM"
        return "LOW"
    
    def _get_node_color(self, node_type: str, risk: str) -> str:
        """Get color for node based on type and risk."""
        if risk == "HIGH":
            return self.colors["HIGH_RISK"]
        elif risk == "MEDIUM":
            return self.colors["MEDIUM_RISK"]
        else:
            return self.colors.get(node_type, "#95A5A6")
    
    def _get_edge_thickness(self, amount: float) -> int:
        """Get edge thickness based on transaction amount."""
        if amount > 50000:
            return self.edge_thickness["high"]
        elif amount > 10000:
            return self.edge_thickness["medium"]
        else:
            return self.edge_thickness["low"]
    
    def _build_fraud_ring_visualization(self, fraud_rings: List) -> Dict:
        """Build visualization data for fraud rings."""
        ring_nodes = []
        ring_edges = []
        
        for i, ring in enumerate(fraud_rings):
            ring_id = f"fraud_ring_{i+1}"
            
            # Add ring metadata
            ring_nodes.append({
                "id": ring_id,
                "label": f"Fraud Ring {i+1}",
                "type": "FraudRing",
                "risk": ring.get("risk_level", "HIGH"),
                "color": self.colors["FRAUD_RING"],
                "size": 30,
                "metadata": {
                    "users": ring.get("users", []),
                    "payees": ring.get("payees", []),
                    "ringSize": ring.get("ringSize", 0)
                }
            })
            
            # Connect users to ring
            for user in ring.get("users", []):
                ring_edges.append({
                    "from": ring_id,
                    "to": user,
                    "type": "member_of",
                    "color": self.colors["FRAUD_RING"],
                    "thickness": 3
                })
        
        return {
            "nodes": ring_nodes,
            "edges": ring_edges,
            "count": len(fraud_rings)
        }
    
    def _build_mule_visualization(self, mule_accounts: List) -> Dict:
        """Build visualization data for mule accounts."""
        mule_nodes = []
        
        for mule in mule_accounts:
            mule_nodes.append({
                "id": mule.get("vpaId"),
                "label": mule.get("vpaId", "Unknown")[:15],
                "type": "MuleAccount",
                "risk": "HIGH" if mule.get("risk_score", 0) > 70 else "MEDIUM",
                "color": self.colors["MULE_ACCOUNT"],
                "size": 25,
                "metadata": {
                    "senderCount": mule.get("senderCount", 0),
                    "pattern": mule.get("pattern", "unknown"),
                    "risk_score": mule.get("risk_score", 0)
                }
            })
        
        return {
            "nodes": mule_nodes,
            "count": len(mule_accounts)
        }
    
    def _build_shared_device_visualization(self, shared_devices: List) -> Dict:
        """Build visualization data for shared devices."""
        device_nodes = []
        
        for device in shared_devices:
            device_nodes.append({
                "id": device.get("deviceId"),
                "label": device.get("deviceId", "Unknown")[:15],
                "type": "SharedDevice",
                "risk": "HIGH" if device.get("risk_score", 0) > 70 else "MEDIUM",
                "color": self.colors["SUSPICIOUS_DEVICE"],
                "size": 22,
                "metadata": {
                    "userCount": device.get("userCount", 0),
                    "pattern": device.get("pattern", "unknown"),
                    "risk_score": device.get("risk_score", 0)
                }
            })
        
        return {
            "nodes": device_nodes,
            "count": len(shared_devices)
        }
    
    def _generate_legend(self) -> List[Dict]:
        """Generate legend for visualization."""
        return [
            {
                "label": "User (Normal)",
                "color": self.colors["User"],
                "size": 15
            },
            {
                "label": "User (High Risk)",
                "color": self.colors["HIGH_RISK"],
                "size": 20
            },
            {
