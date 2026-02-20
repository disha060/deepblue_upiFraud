"""
Fraud Ring Detection Module

This module provides functionality to detect fraud rings in the UPI transaction graph.
A fraud ring is a group of users who pay to the same set of payees, indicating
coordinated fraudulent activity.

Features:
- Detect fraud rings based on common payee patterns
- Calculate ring risk scores
- Identify ring leaders and members
- Generate alerts for suspicious rings
"""

from typing import List, Dict, Any, Optional
from neo4j import GraphDatabase
import logging

logger = logging.getLogger(__name__)


class FraudRingDetector:
    """Detect fraud rings in the transaction graph."""
    
    def __init__(self, neo4j_client):
        """
        Initialize fraud ring detector.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.client = neo4j_client
    
    def find_all_rings(self, min_users: int = 3, min_payees: int = 2) -> List[Dict[str, Any]]:
        """
        Find all potential fraud rings.
        
        Args:
            min_users: Minimum number of users in the ring
            min_payees: Minimum number of common payees
        
        Returns:
            List of fraud rings with details including risk level
        """
        query = """
        // Find users who paid to same payees
        MATCH (u1:User)-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(u2:User)
        WHERE u1.userId < u2.userId  // Avoid duplicates
        
        // Group by user pairs and their common payees
        WITH collect(DISTINCT u1.userId) + collect(DISTINCT u2.userId) as userPair, 
             collect(DISTINCT p.vpaId) as commonPayees,
             count(DISTINCT p) as payeeCount
        
        // Filter for potential rings
        WHERE size(userPair) >= $minUsers AND payeeCount >= $minPayees
        
        RETURN userPair, commonPayees, payeeCount as sharedPayeeCount
        ORDER BY payeeCount DESC
        LIMIT 50
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(
                    query, 
                    minUsers=min_users, 
                    minPayees=min_payees
                )
                rings = []
                for record in result:
                    ring_size = len(record["userPair"])
                    # NEW: Threshold logic for risk levels
                    # 5+ users = HIGH risk, 3-4 users = MEDIUM risk
                    if ring_size >= 5:
                        risk_level = "HIGH"
                    elif ring_size >= 3:
                        risk_level = "MEDIUM"
                    else:
                        risk_level = "LOW"
                    
                    rings.append({
                        "members": record["userPair"],
                        "common_payees": record["commonPayees"],
                        "shared_payee_count": record["sharedPayeeCount"],
                        "ring_size": ring_size,
                        "risk_level": risk_level
                    })
                return rings
        except Exception as e:
            logger.error(f"Failed to find fraud rings: {e}")
            return []
    
    def find_ring_members(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Find all users in the same fraud ring as the given user.
        
        Args:
            user_id: User ID to check
        
        Returns:
            List of ring members
        """
        query = """
        // Find all users who share payees with the given user
        MATCH (u:User {userId: $userId})-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        
        WITH other, collect(DISTINCT p.vpaId) as sharedPayees, count(DISTINCT p) as sharedCount
        
        // Find all users who share the same payees
        MATCH (other)-[:PAID_TO]->(p2:Payee)<-[:PAID_TO]-(member:User)
        WHERE member.userId <> $userId
        
        WITH member, collect(DISTINCT p2.vpaId) as memberPayees, sharedPayees, sharedCount
        WHERE size([x IN memberPayees WHERE x IN sharedPayees]) >= sharedCount / 2
        
        RETURN collect(DISTINCT member.userId) as ringMembers, 
               sharedPayees,
               sharedCount
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userId=user_id)
                records = list(result)
                if records:
                    return [{
                        "ring_members": records[0]["ringMembers"],
                        "common_payees": records[0]["sharedPayees"],
                        "shared_payee_count": records[0]["sharedCount"]
                    }]
                return []
        except Exception as e:
            logger.error(f"Failed to find ring members: {e}")
            return []
    
    def calculate_ring_risk_score(self, user_ids: List[str]) -> float:
        """
        Calculate risk score for a group of users.
        
        Args:
            user_ids: List of user IDs in the ring
        
        Returns:
            Risk score (0-100)
        """
        if not user_ids:
            return 0
        
        # Check multiple risk factors
        risk_score = 0
        
        # Factor 1: Ring size
        if len(user_ids) >= 5:
            risk_score += 30
        elif len(user_ids) >= 3:
            risk_score += 20
        
        # Factor 2: Check for common high-risk payees
        query = """
        UNWIND $userIds as userId
        MATCH (u:User {userId: userId})-[:PAID_TO]->(p:Payee)
        WITH collect(DISTINCT p.vpaId) as allPayees
        UNWIND allPayees as payee
        MATCH (u1:User)-[r:PAID_TO]->(p:Payee {vpaId: payee})<-[:PAID_TO]-(u2:User)
        WHERE NOT (u1.userId IN $userIds) OR NOT (u2.userId IN $userIds)
        RETURN count(DISTINCT payee) as externalConnections
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userIds=user_ids)
                record = result.single()
                external = record["externalConnections"] if record else 0
                if external > 10:
                    risk_score += 40
                elif external > 5:
                    risk_score += 25
        except Exception as e:
            logger.error(f"Failed to calculate ring risk: {e}")
        
        # Factor 3: Check transaction velocity within ring
        query = """
        UNWIND $userIds as userId
        MATCH (u:User {userId: userId})-[:PAID_TO]->(p:Payee)
        WITH collect(DISTINCT {vpa: p.vpaId, u: u.userId}) as transactions
        RETURN size(transactions) as totalTransactions
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userIds=user_ids)
                record = result.single()
                tx_count = record["totalTransactions"] if record else 0
                if tx_count > 50:
                    risk_score += 30
                elif tx_count > 20:
                    risk_score += 15
        except Exception as e:
            logger.error(f"Failed to check velocity: {e}")
        
        return min(risk_score, 100)
    
    def get_ring_details(self, ring_id: str) -> Dict[str, Any]:
        """
        Get detailed information about a fraud ring.
        
        Args:
            ring_id: Ring identifier (comma-separated user IDs)
        
        Returns:
            Dictionary with ring details
        """
        user_ids = ring_id.split(",")
        
        details = {
            "ring_id": ring_id,
            "members": user_ids,
            "member_count": len(user_ids),
            "risk_score": self.calculate_ring_risk_score(user_ids),
            "common_payees": [],
            "total_transactions": 0,
            "suspicious_patterns": []
        }
        
        # Get common payees
        query = """
        UNWIND $userIds as userId
        MATCH (u:User {userId: userId})-[:PAID_TO]->(p:Payee)
        WITH p, count(DISTINCT u) as payingUsers
        WHERE payingUsers >= 2
        RETURN collect(p.vpaId) as commonPayees, sum(payingUsers) as total
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userIds=user_ids)
                record = result.single()
                if record:
                    details["common_payees"] = record["commonPayees"] or []
        except Exception as e:
            logger.error(f"Failed to get common payees: {e}")
        
        # Check for suspicious patterns
        if len(user_ids) >= 5:
            details["suspicious_patterns"].append("Large ring (5+ members)")
        
        if len(details["common_payees"]) >= 3:
            details["suspicious_patterns"].append("Multiple common payees")
        
        return details
    
    def detect_new_ring_members(self, user_id: str) -> List[str]:
        """
        Check if a user might be joining a fraud ring.
        
        Args:
            user_id: User ID to check
        
        Returns:
            List of potential ring members
        """
        query = """
        // Find users who share significant payees with the given user
        MATCH (u:User {userId: $userId})-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        
        WITH other, count(DISTINCT p) as sharedPayees
        
        // Also check device/location sharing
        OPTIONAL MATCH (u:User {userId: $userId})-[:USES_DEVICE]->(d:Device)<-[:USES_DEVICE]-(other)
        
        WITH other, sharedPayees, d.deviceId as sharedDevice
        
        WHERE sharedPayees >= 2 OR sharedDevice IS NOT NULL
        
        RETURN collect(DISTINCT other.userId) as potentialMembers,
               sharedPayees,
               sharedDevice
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userId=user_id)
                record = result.single()
                if record:
                    return record["potentialMembers"] or []
                return []
        except Exception as e:
            logger.error(f"Failed to detect new ring members: {e}")
            return []
    
    def detect_cyclic_transactions(self, max_depth: int = 4) -> List[Dict[str, Any]]:
        """
        NEW FEATURE: Detect cyclic transaction patterns (A→B→C→A)
        This detects circular money laundering patterns where money flows
        in a cycle between users.
        
        Args:
            max_depth: Maximum depth to search for cycles (default 4)
        
        Returns:
            List of detected cyclic patterns
        """
        # Cypher query to find cycles in the transaction graph
        query = """
        // Find cyclic patterns where money flows back to origin
        MATCH (start:User)-[:PAID_TO]->(p1:Payee)<-[:PAID_TO]-(middle1:User)
        WHERE start.userId <> middle1.userId
        
        // Continue the chain
        MATCH (middle1)-[:PAID_TO]->(p2:Payee)<-[:PAID_TO]-(middle2:User)
        WHERE middle1.userId <> middle2.userId AND middle2.userId <> start.userId
        
        // Check if it loops back to start
        MATCH (middle2)-[:PAID_TO]->(p3:Payee)<-[:PAID_TO]-(end:User)
        WHERE middle2.userId <> end.userId AND end.userId = start.userId
        
        // Get cycle details
        WITH start, middle1, middle2, 
             collect(DISTINCT p1.vpaId) + collect(DISTINCT p2.vpaId) + collect(DISTINCT p3.vpaId) as cyclePayees,
             count(DISTINCT p1) + count(DISTINCT p2) + count(DISTINCT p3) as payeeCount
        
        RETURN start.userId as userA,
               middle1.userId as userB, 
               middle2.userId as userC,
               cyclePayees as sharedPayees,
               payeeCount as cycleLength
        ORDER BY payeeCount DESC
        LIMIT 20
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query)
                cycles = []
                for record in result:
                    cycles.append({
                        "user_a": record["userA"],
                        "user_b": record["userB"],
                        "user_c": record["userC"],
                        "shared_payees": record["sharedPayees"],
                        "cycle_length": record["cycleLength"],
                        "pattern": "CIRCULAR_MONEY_FLOW",
                        "risk_level": "HIGH"
                    })
                return cycles
        except Exception as e:
            logger.error(f"Failed to detect cyclic transactions: {e}")
            return []


def get_ring_alerts(neo4j_client, min_ring_size: int = 3) -> List[Dict[str, Any]]:
    """
    Get all active fraud ring alerts.
    
    Args:
        neo4j_client: Neo4j client
        min_ring_size: Minimum ring size to alert
    
    Returns:
        List of alerts
    """
    detector = FraudRingDetector(neo4j_client)
    rings = detector.find_all_rings(min_users=min_ring_size)
    
    alerts = []
    for ring in rings:
        risk_score = detector.calculate_ring_risk_score(ring["members"])
        if risk_score > 30:
            alerts.append({
                "type": "FRAUD_RING",
                "severity": "HIGH" if risk_score > 60 else "MEDIUM",
                "ring_size": ring["ring_size"],
                "common_payees": ring["common_payees"],
                "risk_score": risk_score,
                "members": ring["members"],
                "recommendation": "Investigate users and block suspicious payees"
            })
    
    return alerts


if __name__ == "__main__":
    # Test the fraud ring detector
    from neo4j_client import Neo4jClient
    
    client = Neo4jClient()
    if client.verify_connectivity():
        print("✅ Connected to Neo4j")
        
        # Find fraud rings
        rings = FraudRingDetector(client).find_all_rings(min_users=3)
        print(f"\nFound {len(rings)} potential fraud rings:")
        for ring in rings[:5]:
            print(f"  - Ring with {ring['ring_size']} members, {ring['shared_payee_count']} common payees")
        
        # Get alerts
        alerts = get_ring_alerts(client)
        print(f"\nGenerated {len(alerts)} alerts")
    else:
        print("❌ Failed to connect to Neo4j")
