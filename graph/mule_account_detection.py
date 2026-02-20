"""
Mule Account Detection Module

This module provides functionality to detect mule accounts in the UPI transaction graph.
A mule account is a payee who receives money from many different users, often used
to launder money in fraudulent schemes.

Features:
- Detect potential mule accounts based on transaction patterns
- Calculate mule risk scores
- Identify high-risk recipients
- Generate alerts for suspicious accounts
"""

from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class MuleAccountDetector:
    """Detect mule accounts in the transaction graph."""
    
    def __init__(self, neo4j_client):
        """
        Initialize mule account detector.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.client = neo4j_client
    
    def find_all_mule_accounts(self, min_senders: int = 5) -> List[Dict[str, Any]]:
        """
        Find all potential mule accounts.
        
        Args:
            min_senders: Minimum number of unique senders to flag as mule
        
        Returns:
            List of potential mule accounts with details
        """
        query = """
        // Find payees who receive from many different users
        MATCH (u:User)-[r:PAID_TO]->(p:Payee)
        
        WITH p, 
             count(DISTINCT u) as senderCount,
             sum(r.amount) as totalReceived,
             count(r) as transactionCount,
             avg(r.amount) as avgAmount
        
        WHERE senderCount >= $minSenders
        
        RETURN p.vpaId as vpaId,
               p.name as name,
               senderCount,
               totalReceived,
               transactionCount,
               avgAmount
        ORDER BY senderCount DESC
        LIMIT 50
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, minSenders=min_senders)
                mules = []
                for record in result:
                    mules.append({
                        "vpa_id": record["vpaId"],
                        "name": record.get("name"),
                        "sender_count": record["senderCount"],
                        "total_received": record["totalReceived"],
                        "transaction_count": record["transactionCount"],
                        "average_amount": record["avgAmount"],
                        "risk_score": self.calculate_mule_risk_score(
                            record["senderCount"],
                            record["avgAmount"],
                            record["transactionCount"]
                        )
                    })
                return mules
        except Exception as e:
            logger.error(f"Failed to find mule accounts: {e}")
            return []
    
    def calculate_mule_risk_score(
        self, 
        sender_count: int, 
        avg_amount: float, 
        transaction_count: int
    ) -> float:
        """
        Calculate risk score for a potential mule account.
        
        Args:
            sender_count: Number of unique senders
            avg_amount: Average transaction amount
            transaction_count: Total number of transactions
        
        Returns:
            Risk score (0-100)
        """
        risk_score = 0
        
        # Factor 1: Number of senders (primary indicator)
        if sender_count >= 20:
            risk_score += 50
        elif sender_count >= 15:
            risk_score += 40
        elif sender_count >= 10:
            risk_score += 30
        elif sender_count >= 5:
            risk_score += 20
        
        # Factor 2: Transaction velocity
        if transaction_count >= 100:
            risk_score += 25
        elif transaction_count >= 50:
            risk_score += 15
        elif transaction_count >= 20:
            risk_score += 10
        
        # Factor 3: Average amount (lower can indicate money laundering)
        if avg_amount < 1000:
            risk_score += 15
        elif avg_amount < 5000:
            risk_score += 10
        
        return min(risk_score, 100)
    
    def check_transaction_recipient(self, vpa_id: str) -> Dict[str, Any]:
        """
        Check if a recipient is a potential mule account.
        
        Args:
            vpa_id: VPA to check
        
        Returns:
            Dictionary with analysis results
        """
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee {vpaId: $vpaId})
        
        OPTIONAL MATCH (p:Payee)<-[r2:PAID_TO]-(other:User)
        WHERE other.userId <> u.userId
        
        RETURN count(DISTINCT u) as senderCount,
               sum(r.amount) as totalReceived,
               count(r) as transactionCount,
               avg(r.amount) as avgAmount,
               count(DISTINCT other) as otherSenders
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, vpaId=vpa_id)
                record = result.single()
                
                if record and record["senderCount"] > 0:
                    sender_count = record["senderCount"]
                    risk_score = self.calculate_mule_risk_score(
                        sender_count,
                        record["avgAmount"] or 0,
                        record["transactionCount"]
                    )
                    
                    return {
                        "is_mule": sender_count >= 5,
                        "vpa_id": vpa_id,
                        "sender_count": sender_count,
                        "total_received": record["totalReceived"],
                        "transaction_count": record["transactionCount"],
                        "average_amount": record["avgAmount"],
                        "risk_score": risk_score,
                        "factors": self._get_risk_factors(
                            sender_count,
                            record["avgAmount"] or 0,
                            record["transactionCount"]
                        )
                    }
                return {
                    "is_mule": False,
                    "vpa_id": vpa_id,
                    "sender_count": 0,
                    "risk_score": 0
                }
        except Exception as e:
            logger.error(f"Failed to check recipient: {e}")
            return {"error": str(e)}
    
    def _get_risk_factors(
        self, 
        sender_count: int, 
        avg_amount: float, 
        transaction_count: int
    ) -> List[str]:
        """Get list of risk factors."""
        factors = []
        
        if sender_count >= 10:
            factors.append("high_sender_count")
        elif sender_count >= 5:
            factors.append("moderate_sender_count")
        
        if transaction_count >= 50:
            factors.append("high_velocity")
        
        if avg_amount < 1000:
            factors.append("low_avg_amount")
        
        return factors
    
    def find_recent_mules(self, days: int = 7, min_senders: int = 3) -> List[Dict[str, Any]]:
        """
        Find mule accounts that have become active recently.
        
        Args:
            days: Number of days to look back
            min_senders: Minimum senders in the period
        
        Returns:
            List of recent mule accounts with risk level
        """
        # Note: This assumes transactions have a timestamp property
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee)
        WHERE r.timestamp > timestamp() - ($days * 24 * 60 * 60 * 1000)
        
        WITH p, 
             count(DISTINCT u) as recentSenders,
             sum(r.amount) as recentTotal,
             count(r) as recentTransactions
        
        WHERE recentSenders >= $minSenders
        
        RETURN p.vpaId as vpaId,
               recentSenders,
               recentTotal,
               recentTransactions
        ORDER BY recentSenders DESC
        LIMIT 20
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, days=days, minSenders=min_senders)
                mules = []
                for record in result:
                    recent_senders = record["recentSenders"]
                    # NEW: Time window risk level
                    # 10+ users in 1 hour = HIGH RISK, 10+ users in 7 days = MEDIUM
                    if days == 1 and recent_senders >= 10:
                        risk_level = "HIGH"
                    elif recent_senders >= 10:
                        risk_level = "MEDIUM"
                    else:
                        risk_level = "LOW"
                    
                    mules.append({
                        "vpa_id": record["vpaId"],
                        "recent_senders": recent_senders,
                        "recent_total": record["recentTotal"],
                        "recent_transactions": record["recentTransactions"],
                        "risk_level": risk_level,
                        "time_window_days": days
                    })
                return mules
        except Exception as e:
            logger.error(f"Failed to find recent mules: {e}")
            return []
    
    def detect_amount_similarity(self, vpa_id: str, tolerance: float = 0.1) -> Dict[str, Any]:
        """
        NEW FEATURE: Detect structured fraud patterns based on similar amounts
        This detects if a mule account receives repeated similar amounts like
        ₹9,999, ₹10,002, ₹9,950 - which is a classic structuring pattern.
        
        Args:
            vpa_id: VPA to check
            tolerance: Tolerance for amount similarity (default 10%)
        
        Returns:
            Dictionary with amount similarity analysis
        """
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee {vpaId: $vpaId})
        RETURN collect(r.amount) as amounts
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, vpaId=vpa_id)
                record = result.single()
                
                if not record or not record["amounts"]:
                    return {"has_pattern": False, "vpa_id": vpa_id}
                
                amounts = record["amounts"]
                if len(amounts) < 3:
                    return {"has_pattern": False, "vpa_id": vpa_id, "reason": "insufficient_transactions"}
                
                # Check for similar amounts (structured fraud pattern)
                similar_groups = []
                for i, amount in enumerate(amounts):
                    group = [amount]
                    for j, other_amount in enumerate(amounts[i+1:], i+1):
                        # Check if amounts are within tolerance
                        if abs(amount - other_amount) / amount <= tolerance:
                            group.append(other_amount)
                    if len(group) >= 3:
                        similar_groups.append(group)
                
                has_pattern = len(similar_groups) > 0
                risk_level = "HIGH" if has_pattern else "LOW"
                
                return {
                    "has_pattern": has_pattern,
                    "vpa_id": vpa_id,
                    "similar_groups_count": len(similar_groups),
                    "total_transactions": len(amounts),
                    "risk_level": risk_level,
                    "pattern": "STRUCTURED_AMOUNTS" if has_pattern else None
                }
        except Exception as e:
            logger.error(f"Failed to detect amount similarity: {e}")
            return {"error": str(e)}
    
    def find_time_based_mules(self, hours: int = 1, min_senders: int = 10) -> List[Dict[str, Any]]:
        """
        NEW FEATURE: Find mule accounts based on time window
        10+ users in 1 hour = HIGH RISK (potential coordinated mule)
        10+ users in 6 months = Normal merchant
        
        Args:
            hours: Time window in hours
            min_senders: Minimum senders in the time window
        
        Returns:
            List of time-based mule accounts
        """
        # Convert hours to milliseconds
        time_window_ms = hours * 60 * 60 * 1000
        
        query = """
        MATCH (u:User)-[r:PAID_TO]->(p:Payee)
        WHERE r.timestamp > timestamp() - $timeWindowMs
        
        WITH p, 
             count(DISTINCT u) as senderCount,
             sum(r.amount) as totalReceived,
             count(r) as transactionCount
        
        WHERE senderCount >= $minSenders
        
        RETURN p.vpaId as vpaId,
               p.name as name,
               senderCount,
               totalReceived,
               transactionCount,
               $hours as timeWindowHours
        ORDER BY senderCount DESC
        LIMIT 20
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(
                    query, 
                    timeWindowMs=time_window_ms, 
                    minSenders=min_senders,
                    hours=hours
                )
                mules = []
                for record in result:
                    sender_count = record["senderCount"]
                    # Time-based risk levels
                    if hours == 1 and sender_count >= 10:
                        risk_level = "HIGH"
                        recommendation = "URGENT: Coordinated mule activity detected - block immediately"
                    elif hours <= 24 and sender_count >= 5:
                        risk_level = "MEDIUM"
                        recommendation = "High activity in short time - monitor closely"
                    else:
                        risk_level = "LOW"
                        recommendation = "Monitor for unusual activity"
                    
                    mules.append({
                        "vpa_id": record["vpaId"],
                        "name": record.get("name"),
                        "sender_count": sender_count,
                        "total_received": record["totalReceived"],
                        "transaction_count": record["transactionCount"],
                        "time_window_hours": record["timeWindowHours"],
                        "risk_level": risk_level,
                        "recommendation": recommendation
                    })
                return mules
        except Exception as e:
            logger.error(f"Failed to find time-based mules: {e}")
            return []
    
    def get_mule_alerts(self, min_senders: int = 5) -> List[Dict[str, Any]]:
        """
        Get all mule account alerts.
        
        Args:
            min_senders: Minimum senders to trigger alert
        
        Returns:
            List of alerts
        """
        mules = self.find_all_mule_accounts(min_senders=min_senders)
        
        alerts = []
        for mule in mules:
            if mule["risk_score"] > 40:
                severity = "HIGH" if mule["risk_score"] > 70 else "MEDIUM"
                alerts.append({
                    "type": "MULE_ACCOUNT",
                    "severity": severity,
                    "vpa_id": mule["vpa_id"],
                    "name": mule.get("name"),
                    "sender_count": mule["sender_count"],
                    "total_received": mule["total_received"],
                    "risk_score": mule["risk_score"],
                    "recommendation": "Block this VPA and investigate source of funds"
                })
        
        return alerts


def detect_mule_network(neo4j_client, vpa_id: str) -> Dict[str, Any]:
    """
    Detect the full network around a potential mule account.
    
    Args:
        neo4j_client: Neo4j client
        vpa_id: Suspected mule VPA
    
    Returns:
        Network details
    """
    query = """
    // Get all senders to this mule
    MATCH (u:User)-[r:PAID_TO]->(p:Payee {vpaId: $vpaId})
    
    // Get other recipients these senders have paid to
    OPTIONAL MATCH (u)-[:PAID_TO]->(other:Payee)
    WHERE other.vpaId <> $vpaId
    
    RETURN u.userId as senderId,
           collect(DISTINCT other.vpaId) as otherRecipients,
           sum(r.amount) as amountSent
    ORDER BY amountSent DESC
    LIMIT 20
    """
    try:
        with neo4j_client.driver.session() as session:
            result = session.run(query, vpaId=vpa_id)
            senders = []
            for record in result:
                senders.append({
                    "sender_id": record["senderId"],
                    "other_recipients": record["otherRecipients"],
                    "amount_sent": record["amountSent"]
                })
            
            return {
                "mule_vpa": vpa_id,
                "senders": senders,
                "network_size": len(senders)
            }
    except Exception as e:
        logger.error(f"Failed to detect mule network: {e}")
        return {"error": str(e)}


# Standalone function for API imports
def get_mule_alerts(min_senders: int = 5):
    from graph.neo4j_client import Neo4jClient
    client = Neo4jClient()
    if not client.verify_connectivity():
        return [{"error": "Could not connect to Neo4j"}]
    detector = MuleAccountDetector(client)
    return detector.get_mule_alerts(min_senders=min_senders)

if __name__ == "__main__":
    # Test the mule account detector
    from neo4j_client import Neo4jClient
    
    client = Neo4jClient()
    if client.verify_connectivity():
        print("✅ Connected to Neo4j")
        
        # Find mule accounts
        detector = MuleAccountDetector(client)
        mules = detector.find_all_mule_accounts(min_senders=5)
        print(f"\nFound {len(mules)} potential mule accounts:")
        for mule in mules[:5]:
            print(f"  - {mule['vpa_id']}: {mule['sender_count']} senders, risk: {mule['risk_score']}")
        
        # Get alerts
        alerts = detector.get_mule_alerts()
        print(f"\nGenerated {len(alerts)} alerts")
    else:
        print("❌ Failed to connect to Neo4j")
