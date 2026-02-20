"""
Neo4j Client for UPI Fraud Detection Graph Database

This module provides functionality to connect to Neo4j and perform
graph-based fraud detection queries.

Features:
- Connect to Neo4j database
- Create user, device, and transaction nodes
- Query fraud rings and mule accounts
- Analyze device sharing patterns
"""

import os
import sys
from pathlib import Path
from neo4j import GraphDatabase
from typing import List, Dict, Any, Optional
import logging

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Neo4jClient:
    """Neo4j client for graph-based fraud detection."""
    
    def __init__(self, uri: str = None, username: str = None, password: str = None):
        """
        Initialize Neo4j client.
        
        Args:
            uri: Neo4j URI (default: from environment or neo4j://localhost:7687)
            username: Neo4j username (default: from environment or "neo4j")
            password: Neo4j password (default: from environment or "password")
        """
        self.uri = uri or os.getenv("NEO4J_URI", "neo4j://localhost:7687")
        self.username = username or os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password")
        self.driver = None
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
    
    def close(self):
        """Close the Neo4j connection."""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def verify_connectivity(self) -> bool:
        """Verify that Neo4j is accessible."""
        try:
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS test")
                return result.single()["test"] == 1
        except Exception as e:
            logger.error(f"Neo4j connectivity check failed: {e}")
            return False
    
    # ==================== NODE CREATION ====================
    
    def create_user_node(self, user_id: str, properties: Dict[str, Any]) -> bool:
        """Create or update a User node."""
        query = """
        MERGE (u:User {userId: $userId})
        SET u += $properties
        RETURN u
        """
        try:
            with self.driver.session() as session:
                session.run(query, userId=user_id, properties=properties)
            return True
        except Exception as e:
            logger.error(f"Failed to create user node: {e}")
            return False
    
    def create_device_node(self, device_id: str, properties: Dict[str, Any]) -> bool:
        """Create or update a Device node."""
        query = """
        MERGE (d:Device {deviceId: $deviceId})
        SET d += $properties
        RETURN d
        """
        try:
            with self.driver.session() as session:
                session.run(query, deviceId=device_id, properties=properties)
            return True
        except Exception as e:
            logger.error(f"Failed to create device node: {e}")
            return False
    
    def create_payee_node(self, vpa_id: str, properties: Dict[str, Any]) -> bool:
        """Create or update a Payee node."""
        query = """
        MERGE (p:Payee {vpaId: $vpaId})
        SET p += $properties
        RETURN p
        """
        try:
            with self.driver.session() as session:
                session.run(query, vpaId=vpa_id, properties=properties)
            return True
        except Exception as e:
            logger.error(f"Failed to create payee node: {e}")
            return False
    
    def create_location_node(self, location_id: str, properties: Dict[str, Any]) -> bool:
        """Create or update a Location node."""
        query = """
        MERGE (l:Location {locationId: $locationId})
        SET l += $properties
        RETURN l
        """
        try:
            with self.driver.session() as session:
                session.run(query, locationId=location_id, properties=properties)
            return True
        except Exception as e:
            logger.error(f"Failed to create location node: {e}")
            return False
    
    # ==================== RELATIONSHIP CREATION ====================
    
    def create_transaction_relationship(
        self, 
        from_user_id: str, 
        to_vpa_id: str, 
        transaction_id: str,
        properties: Dict[str, Any]
    ) -> bool:
        """Create a transaction relationship between User and Payee."""
        query = """
        MATCH (u:User {userId: $fromUser})
        MATCH (p:Payee {vpaId: $toVpa})
        MERGE (u)-[r:PAID_TO {transactionId: $transactionId}]->(p)
        SET r += $properties
        RETURN r
        """
        try:
            with self.driver.session() as session:
                session.run(
                    query, 
                    fromUser=from_user_id, 
                    toVpa=to_vpa_id,
                    transactionId=transaction_id,
                    properties=properties
                )
            return True
        except Exception as e:
            logger.error(f"Failed to create transaction relationship: {e}")
            return False
    
    def create_device_relationship(
        self, 
        user_id: str, 
        device_id: str, 
        properties: Dict[str, Any] = None
    ) -> bool:
        """Create a USED_DEVICE relationship between User and Device."""
        query = """
        MATCH (u:User {userId: $userId})
        MATCH (d:Device {deviceId: $deviceId})
        MERGE (u)-[r:USES_DEVICE]->(d)
        SET r.lastUsed = timestamp()
        """
        if properties:
            query += ", r += $properties"
        query += " RETURN r"
        
        try:
            with self.driver.session() as session:
                session.run(query, userId=user_id, deviceId=device_id, properties=properties or {})
            return True
        except Exception as e:
            logger.error(f"Failed to create device relationship: {e}")
            return False
    
    def create_location_relationship(
        self, 
        user_id: str, 
        location_id: str, 
        properties: Dict[str, Any] = None
    ) -> bool:
        """Create a LOGGED_FROM relationship between User and Location."""
        query = """
        MATCH (u:User {userId: $userId})
        MATCH (l:Location {locationId: $locationId})
        MERGE (u)-[r:LOGGED_FROM]->(l)
        SET r.lastSeen = timestamp()
        """
        if properties:
            query += ", r += $properties"
        query += " RETURN r"
        
        try:
            with self.driver.session() as session:
                session.run(query, userId=user_id, locationId=location_id, properties=properties or {})
            return True
        except Exception as e:
            logger.error(f"Failed to create location relationship: {e}")
            return False
    
    # ==================== REAL-TIME GRAPH UPDATES ====================
    
    def add_transaction_real_time(
        self, 
        from_user_id: str, 
        to_vpa_id: str, 
        transaction_id: str,
        amount: float,
        timestamp: int = None,
        status: str = "completed"
    ) -> Dict[str, Any]:
        """
        NEW FEATURE: Add transaction to graph in real-time.
        This updates the graph immediately when a new transaction occurs.
        
        Args:
            from_user_id: Sender user ID
            to_vpa_id: Recipient VPA ID
            transaction_id: Transaction ID
            amount: Transaction amount
            timestamp: Transaction timestamp (default: current time)
            status: Transaction status
        
        Returns:
            Dictionary with update result
        """
        from datetime import datetime
        
        if timestamp is None:
            timestamp = int(datetime.now().timestamp() * 1000)
        
        try:
            # Create or update user node
            self.create_user_node(from_user_id, {"lastActive": timestamp})
            
            # Create or update payee node
            self.create_payee_node(to_vpa_id, {"lastTransaction": timestamp})
            
            # Create transaction relationship
            properties = {
                "amount": amount,
                "timestamp": timestamp,
                "status": status,
                "transactionId": transaction_id
            }
            
            self.create_transaction_relationship(
                from_user_id=from_user_id,
                to_vpa_id=to_vpa_id,
                transaction_id=transaction_id,
                properties=properties
            )
            
            # Update user risk metrics in real-time
            self._update_user_risk_metrics(from_user_id)
            
            logger.info(f"✅ Real-time transaction added: {from_user_id} -> {to_vpa_id} (₹{amount})")
            
            return {
                "success": True,
                "transaction_id": transaction_id,
                "message": "Transaction added to graph in real-time"
            }
            
        except Exception as e:
            logger.error(f"Failed to add real-time transaction: {e}")
            return {"success": False, "error": str(e)}
    
    def _update_user_risk_metrics(self, user_id: str):
        """
        Update user risk metrics in real-time.
        
        Args:
            user_id: User ID to update
        """
        query = """
        MATCH (u:User {userId: $userId})-[r:PAID_TO]->(p:Payee)
        WHERE r.timestamp > timestamp() - (24 * 60 * 60 * 1000)
        WITH count(r) as recentTx, u
        SET u.recentTxCount = recentTx
        """
        try:
            with self.driver.session() as session:
                session.run(query, userId=user_id)
        except Exception as e:
            logger.error(f"Failed to update user risk metrics: {e}")
    
    def update_device_for_user(self, user_id: str, device_id: str, device_info: Dict[str, Any] = None):
        """
        NEW FEATURE: Update device association for a user in real-time.
        
        Args:
            user_id: User ID
            device_id: Device ID
            device_info: Optional device information
        """
        from datetime import datetime
        
        try:
            # Create device node
            properties = device_info or {}
            properties["lastSeen"] = int(datetime.now().timestamp() * 1000)
            self.create_device_node(device_id, properties)
            
            # Create relationship
            self.create_device_relationship(user_id, device_id)
            
            logger.info(f"✅ Device {device_id} associated with user {user_id}")
            return {"success": True}
        except Exception as e:
            logger.error(f"Failed to update device: {e}")
            return {"success": False, "error": str(e)}
    
    def check_and_update_fraud_ring(self, user_id: str) -> Dict[str, Any]:
        """
        NEW FEATURE: Check if user is part of a fraud ring and update graph.
        
        Args:
            user_id: User ID to check
        
        Returns:
            Dictionary with fraud ring status
        """
        query = """
        MATCH (u:User {userId: $userId})-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        WITH u, other, count(DISTINCT p) as sharedPayees
        WHERE sharedPayees >= 2
        RETURN collect(DISTINCT other.userId) as potentialRing,
               sharedPayees
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, userId=user_id)
                record = result.single()
                
                if record and record["potentialRing"]:
                    # Update user as high risk
                    update_query = """
                    MATCH (u:User {userId: $userId})
                    SET u.inFraudRing = true,
                        u.ringSize = $ringSize,
                        u.updatedAt = timestamp()
                    """
                    session.run(update_query, userId=user_id, ringSize=len(record["potentialRing"]))
                    
                    return {
                        "in_fraud_ring": True,
                        "ring_members": record["potentialRing"],
                        "ring_size": len(record["potentialRing"]),
                        "action": "FLAG_FOR_REVIEW"
                    }
                else:
                    return {"in_fraud_ring": False}
        except Exception as e:
            logger.error(f"Failed to check fraud ring: {e}")
            return {"error": str(e)}
    
    def create_shared_device_relationship(
        self, 
        user_id_1: str, 
        user_id_2: str, 
        device_id: str
    ) -> bool:
        """Create a SHARED_DEVICE relationship between two users."""
        query = """
        MATCH (u1:User {userId: $userId1})
        MATCH (u2:User {userId: $userId2})
        MATCH (d:Device {deviceId: $deviceId})
        MERGE (u1)-[r:SHARED_DEVICE]->(u2)
        SET r.viaDevice = $deviceId, r.detectedAt = timestamp()
        RETURN r
        """
        try:
            with self.driver.session() as session:
                session.run(
                    query, 
                    userId1=user_id_1, 
                    userId2=user_id_2,
                    deviceId=device_id
                )
            return True
        except Exception as e:
            logger.error(f"Failed to create shared device relationship: {e}")
            return False
    
    # ==================== QUERIES ====================
    
    def get_user_graph(self, user_id: str, depth: int = 2) -> Dict[str, Any]:
        """Get the graph around a specific user."""
        query = f"""
        MATCH path = (u:User {{userId: $userId}})-[r*1..{depth}]->(other)
        RETURN nodes(path) as nodes, relationships(path) as rels
        LIMIT 100
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, userId=user_id)
                nodes = []
                rels = []
                for record in result:
                    for node in record["nodes"]:
                        nodes.append(dict(node))
                    for rel in record["rels"]:
                        rels.append(dict(rel))
                return {"nodes": nodes, "relationships": rels}
        except Exception as e:
            logger.error(f"Failed to get user graph: {e}")
            return {"nodes": [], "relationships": []}
    
    def get_payee_risk_score(self, vpa_id: str) -> float:
        """Calculate risk score for a payee based on graph metrics."""
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee {vpaId: $vpaId})
        WITH p, count(DISTINCT u) as senderCount
        OPTIONAL MATCH (u:User)-[r:PAID_TO]->(p)
        WITH p, senderCount, count(r) as transactionCount
        RETURN CASE 
            WHEN senderCount > 10 THEN 80
            WHEN senderCount > 5 THEN 60
            WHEN senderCount > 2 THEN 40
            ELSE 20
        END as riskScore
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, vpaId=vpa_id)
                record = result.single()
                return record["riskScore"] if record else 0
        except Exception as e:
            logger.error(f"Failed to get payee risk score: {e}")
            return 0
    
    def find_fraud_rings(self, min_users: int = 3) -> List[Dict[str, Any]]:
        """Find potential fraud rings with risk levels."""
        query = """
        MATCH (u:User)-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        WITH u, collect(DISTINCT p.vpaId) as payees, collect(DISTINCT other.userId) as users
        WHERE size(users) >= $minUsers
        RETURN users, payees, size(users) as ringSize
        ORDER BY ringSize DESC
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minUsers=min_users)
                return [{"users": record["users"], "payees": record["payees"], "ringSize": record["ringSize"]} 
                        for record in result]
        except Exception as e:
            logger.error(f"Failed to find fraud rings: {e}")
            return []
    
    def find_mule_accounts(self, min_senders: int = 5) -> List[Dict[str, Any]]:
        """Find potential mule accounts."""
        query = """
        MATCH (u:User)-[:PAID_TO]->(mule:Payee)
        WITH mule, count(DISTINCT u) as senderCount
        WHERE senderCount >= $minSenders
        RETURN mule.vpaId as vpaId, senderCount as senderCount
        ORDER BY senderCount DESC
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minSenders=min_senders)
                return [{"vpaId": record["vpaId"], "senderCount": record["senderCount"]} 
                        for record in result]
        except Exception as e:
            logger.error(f"Failed to find mule accounts: {e}")
            return []
    
    def find_shared_devices(self, min_users: int = 2) -> List[Dict[str, Any]]:
        """Find devices used by multiple users."""
        query = """
        MATCH (u:User)-[:USES_DEVICE]->(d:Device)
        WITH d, collect(DISTINCT u.userId) as users
        WHERE size(users) >= $minUsers
        RETURN d.deviceId as deviceId, users, size(users) as userCount
        ORDER BY userCount DESC
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minUsers=min_users)
                return [{"deviceId": record["deviceId"], "users": record["users"], "userCount": record["userCount"]} 
                        for record in result]
        except Exception as e:
            logger.error(f"Failed to find shared devices: {e}")
            return []
    
    def calculate_transaction_graph_score(
        self, 
        from_user_id: str, 
        to_vpa_id: str
    ) -> Dict[str, Any]:
        """Calculate risk score based on graph analysis."""
        factors = []
        risk_score = 0
        
        # Check if recipient is a known mule account
        mule_query = """
        MATCH (u:User)-[:PAID_TO]->(p:Payee {vpaId: $vpaId})
        RETURN count(DISTINCT u) as senderCount
        """
        try:
            with self.driver.session() as session:
                result = session.run(mule_query, vpaId=to_vpa_id)
                record = result.single()
                sender_count = record["senderCount"] if record else 0
                if sender_count > 10:
                    factors.append("recipient_is_mule_account")
                    risk_score += 40
                elif sender_count > 5:
                    factors.append("high_recipient_activity")
                    risk_score += 20
        except Exception as e:
            logger.error(f"Failed to check mule account: {e}")
        
        # Check if sender and recipient share a device
        device_query = """
        MATCH (sender:User {userId: $fromUser})-[:USES_DEVICE]->(d:Device)<-[:USES_DEVICE]-(recipient:Payee {vpaId: $toVpa})
        RETURN d.deviceId as deviceId
        """
        try:
            with self.driver.session() as session:
                result = session.run(device_query, fromUser=from_user_id, toVpa=to_vpa_id)
                if result.single():
                    factors.append("shared_device")
                    risk_score += 30
        except Exception as e:
            logger.error(f"Failed to check shared device: {e}")
        
        # Check for fraud ring involvement
        ring_query = """
        MATCH (u:User {userId: $fromUser})-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        WITH p, collect(DISTINCT other.userId) as ringMembers
        RETURN size(ringMembers) as ringSize
        """
        try:
            with self.driver.session() as session:
                result = session.run(ring_query, fromUser=from_user_id)
                record = result.single()
                ring_size = record["ringSize"] if record else 0
                if ring_size > 3:
                    factors.append("fraud_ring_involved")
                    risk_score += 35
        except Exception as e:
            logger.error(f"Failed to check fraud ring: {e}")
        
        risk_score = min(risk_score, 100)
        
        return {
            "graph_score": risk_score,
            "factors": factors,
            "is_suspicious": risk_score > 30
        }
    
    # ==================== UTILITY ====================
    
    def clear_database(self) -> bool:
        """Clear all nodes and relationships from the database."""
        query = "MATCH (n) DETACH DELETE n"
        try:
            with self.driver.session() as session:
                session.run(query)
            logger.info("Database cleared")
            return True
        except Exception as e:
            logger.error(f"Failed to clear database: {e}")
            return False
    
    def get_stats(self) -> Dict[str, int]:
        """Get database statistics."""
        stats = {}
        node_types = ["User", "Device", "Payee", "Location"]
        
        for node_type in node_types:
            query = f"MATCH (n:{node_type}) RETURN count(n) as count"
            try:
                with self.driver.session() as session:
                    result = session.run(query)
                    record = result.single()
                    stats[node_type] = record["count"] if record else 0
            except:
                stats[node_type] = 0
        
        query = "MATCH ()-[r]->() RETURN count(r) as count"
        try:
            with self.driver.session() as session:
                result = session.run(query)
                record = result.single()
                stats["relationships"] = record["count"] if record else 0
        except:
            stats["relationships"] = 0
        
        return stats


# Singleton instance
_client = None


def get_neo4j_client() -> Optional[Neo4jClient]:
    """Get or create the Neo4j client singleton."""
    global _client
    if _client is None:
        _client = Neo4jClient()
    return _client


if __name__ == "__main__":
    # Test connection
    client = Neo4jClient()
    if client.verify_connectivity():
        print("Connected to Neo4j successfully!")
        print(f"Stats: {client.get_stats()}")
    else:
        print("Failed to connect to Neo4j")
        print("Make sure Neo4j is running and credentials are correct")
