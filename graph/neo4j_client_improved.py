"""
Neo4j Client for UPI Fraud Detection Graph Database - IMPROVED VERSION

This module provides enhanced functionality for graph-based fraud detection
with improved detection algorithms.

Improvements over base version:
- Fraud rings with risk levels (HIGH: 5+, MEDIUM: 3-4, LOW: <3)
- Cyclic transaction detection (money laundering patterns)
- Time-based mule account detection
- Amount similarity analysis for fraud patterns
- Combined signals for shared device detection
- Real-time graph risk scoring
"""

import os
import sys
from pathlib import Path
from neo4j import GraphDatabase
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Neo4jClientImproved:
    """Enhanced Neo4j client for graph-based fraud detection."""
    
    def __init__(self, uri: str = None, username: str = None, password: str = None):
        """Initialize Neo4j client."""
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
    
    # ==================== IMPROVED FRAUD RING DETECTION ====================
    
    def find_fraud_rings(self, min_users: int = 3) -> List[Dict[str, Any]]:
        """
        Find potential fraud rings with risk levels.
        
        Risk Levels:
        - HIGH: 5+ users sharing common payees
        - MEDIUM: 3-4 users sharing common payees
        - LOW: <3 users (below threshold)
        """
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
                rings = []
                for record in result:
                    ring_size = record["ringSize"]
                    # Add risk level based on threshold
                    if ring_size >= 5:
                        risk_level = "HIGH"
                    elif ring_size >= 3:
                        risk_level = "MEDIUM"
                    else:
                        risk_level = "LOW"
                    
                    rings.append({
                        "users": record["users"],
                        "payees": record["payees"],
                        "ringSize": ring_size,
                        "risk_level": risk_level,
                        "description": self._get_fraud_ring_description(ring_size, risk_level)
                    })
                return rings
        except Exception as e:
            logger.error(f"Failed to find fraud rings: {e}")
            return []
    
    def _get_fraud_ring_description(self, ring_size: int, risk_level: str) -> str:
        """Get human-readable description of fraud ring."""
        if risk_level == "HIGH":
            return f"CRITICAL: {ring_size} users sharing suspicious payees - likely organized fraud ring"
        elif risk_level == "MEDIUM":
            return f"WARNING: {ring_size} users sharing payees - potential fraud activity"
        else:
            return f"LOW: {ring_size} users - below threshold"
    
    # ==================== CYCLIC TRANSACTION DETECTION ====================
    
    def find_cyclic_transactions(self) -> List[Dict[str, Any]]:
        """
        Detect cyclic transaction patterns (money laundering).
        
        This detects patterns like:
        User A -> Payee B
        User B -> Payee C  
        User C -> Payee A
        
        This is a classic money laundering pattern.
        """
        query = """
        MATCH path = (u1:User)-[:PAID_TO]->(p1:Payee)<-[:PAID_TO]-(u2:User)-[:PAID_TO]->(p2:Payee)<-[:PAID_TO]-(u3:User)-[:PAID_TO]->(p3:Payee)<-[:PAID_TO]-(u1)
        RETURN u1.userId as user1, u2.userId as user2, u3.userId as user3,
               collect(p1.vpaId) as payees, length(path) as cycleLength
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query)
                cycles = []
                for record in result:
                    cycles.append({
                        "users": [record["user1"], record["user2"], record["user3"]],
                        "payees": record["payees"],
                        "cycle_length": record["cycleLength"],
                        "pattern": "cyclic_laundering",
                        "risk_score": 90,  # Cyclic patterns are high risk
                        "description": "Cyclic transaction pattern detected - possible money laundering"
                    })
                return cycles
        except Exception as e:
            logger.error(f"Failed to find cyclic transactions: {e}")
            return []
    
    # ==================== IMPROVED MULE ACCOUNT DETECTION ====================
    
    def find_mule_accounts(self, min_senders: int = 5) -> List[Dict[str, Any]]:
        """
        Find potential mule accounts with time-based and amount analysis.
        
        Improvements:
        - Time windows to distinguish between normal merchants and mule accounts
        - Amount similarity analysis to detect structured fraud patterns
        """
        query = """
        MATCH (u:User)-[r:PAID_TO]->(mule:Payee)
        WITH mule, count(DISTINCT u) as senderCount, 
             collect(r.timestamp) as txTimestamps,
             collect(r.amount) as txAmounts
        WHERE senderCount >= $minSenders
        RETURN mule.vpaId as vpaId, senderCount as senderCount, 
               txTimestamps, txAmounts, size(txAmounts) as totalTransactions
        ORDER BY senderCount DESC
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minSenders=min_senders)
                mule_accounts = []
                for record in result:
                    vpa_id = record["vpaId"]
                    sender_count = record["senderCount"]
                    
                    # Analyze time pattern
                    timestamps = record.get("txTimestamps", [])
                    time_analysis = self._analyze_mule_time_pattern(timestamps)
                    
                    # Analyze amount patterns (NEW!)
                    amounts = record.get("txAmounts", [])
                    amount_analysis = self._analyze_amount_patterns(amounts)
                    
                    # Combine risk scores (time + amount)
                    combined_risk = max(time_analysis["risk_score"], amount_analysis["risk_score"])
                    
                    mule_accounts.append({
                        "vpaId": vpa_id,
                        "senderCount": sender_count,
                        "totalTransactions": record["totalTransactions"],
                        "time_pattern": time_analysis["pattern"],
                        "amount_pattern": amount_analysis["pattern"],
                        "risk_score": combined_risk,
                        "time_risk": time_analysis["risk_score"],
                        "amount_risk": amount_analysis["risk_score"],
                        "description": f"{time_analysis['description']} | {amount_analysis['description']}",
                        "amount_details": {
                            "structured_ratio": amount_analysis.get("structured_ratio", 0),
                            "coeff_of_variation": amount_analysis.get("coeff_of_variation", 0),
                            "sample_amounts": amount_analysis.get("sample_amounts", [])
                        }
                    })
                return mule_accounts
        except Exception as e:
            logger.error(f"Failed to find mule accounts: {e}")
            return []
    
    def find_mule_accounts_with_amount_analysis(self, min_senders: int = 5) -> List[Dict[str, Any]]:
        """
        Find potential mule accounts with enhanced amount similarity analysis.
        
        This method focuses on detecting structured fraud patterns:
        - Repeated similar amounts
        - Amounts near threshold values (₹10,000, ₹5,000, etc.)
        - Low variance in transaction amounts
        """
        query = """
        MATCH (u:User)-[r:PAID_TO]->(mule:Payee)
        WITH mule, 
             count(DISTINCT u) as senderCount, 
             collect(r.amount) as amounts,
             collect(r.timestamp) as timestamps
        WHERE senderCount >= $minSenders
        RETURN mule.vpaId as vpaId, 
               senderCount, 
               amounts,
               timestamps,
               size(amounts) as totalTransactions
        ORDER BY senderCount DESC
        LIMIT 30
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minSenders=min_senders)
                mule_accounts = []
                for record in result:
                    vpa_id = record["vpaId"]
                    amounts = record.get("amounts", [])
                    timestamps = record.get("timestamps", [])
                    
                    # Time pattern analysis
                    time_analysis = self._analyze_mule_time_pattern(timestamps)
                    
                    # Amount pattern analysis (enhanced)
                    amount_analysis = self._analyze_amount_patterns(amounts)
                    
                    # Combined risk score
                    combined_risk = self._calculate_combined_mule_risk(
                        time_analysis["risk_score"],
                        amount_analysis["risk_score"],
                        len(amounts)
                    )
                    
                    mule_accounts.append({
                        "vpaId": vpa_id,
                        "senderCount": record["senderCount"],
                        "totalTransactions": record["totalTransactions"],
                        "time_analysis": time_analysis,
                        "amount_analysis": amount_analysis,
                        "combined_risk_score": combined_risk,
                        "is_suspicious": combined_risk > 50,
                        "fraud_indicators": self._get_fraud_indicators(time_analysis, amount_analysis)
                    })
                return mule_accounts
        except Exception as e:
            logger.error(f"Failed to find mule accounts with amount analysis: {e}")
            return []
    
    def _calculate_combined_mule_risk(self, time_risk: float, amount_risk: float, tx_count: int) -> float:
        """Calculate combined risk score for mule accounts."""
        # Weight the risks - amount patterns are more indicative of structured fraud
        combined = (time_risk * 0.4) + (amount_risk * 0.6)
        
        # Boost risk for high transaction counts
        if tx_count > 50:
            combined += 10
        elif tx_count > 100:
            combined += 15
        
        return min(combined, 100)
    
    def _get_fraud_indicators(self, time_analysis: Dict, amount_analysis: Dict) -> List[str]:
        """Get list of fraud indicators from analysis."""
        indicators = []
        
        if time_analysis.get("pattern") in ["rapid_burst", "elevated"]:
            indicators.append("HIGH_VELOCITY")
        
        if amount_analysis.get("pattern") == "structured_fraud":
            indicators.append("STRUCTURED_AMOUNTS")
        
        if amount_analysis.get("pattern") == "suspicious_pattern":
            indicators.append("SUSPICIOUS_AMOUNT_PATTERN")
        
        if amount_analysis.get("coeff_of_variation", 1) < 0.3:
            indicators.append("LOW_AMOUNT_VARIANCE")
        
        if amount_analysis.get("structured_ratio", 0) > 0.5:
            indicators.append("THRESHOLD_AMOUNTS")
        
        return indicators
    
    def _analyze_mule_time_pattern(self, timestamps: List) -> Dict[str, Any]:
        """
        Analyze time pattern to distinguish mule accounts from normal merchants.
        
        Mule accounts typically receive money from many people in a SHORT time.
        Normal merchants receive from regular customers over LONGER time.
        """
        if not timestamps or len(timestamps) < 2:
            return {
                "pattern": "insufficient_data",
                "risk_score": 0,
                "description": "Insufficient transaction data"
            }
        
        # Sort timestamps
        sorted_times = sorted(timestamps)
        
        # Calculate time span
        time_span = sorted_times[-1] - sorted_times[0]
        hours_span = time_span / 3600000  # Convert ms to hours
        
        # Calculate transactions per hour
        transactions_per_hour = len(timestamps) / max(hours_span, 1)
        
        if transactions_per_hour > 10:  # More than 10 tx/hour
            return {
                "pattern": "rapid_burst",
                "risk_score": 85,
                "description": f"High velocity: {transactions_per_hour:.1f} transactions/hour - LIKELY MULE"
            }
        elif transactions_per_hour > 5:  # 5-10 tx/hour
            return {
                "pattern": "elevated",
                "risk_score": 60,
                "description": f"Elevated velocity: {transactions_per_hour:.1f} transactions/hour - SUSPICIOUS"
            }
        else:
            return {
                "pattern": "normal",
                "risk_score": 20,
                "description": f"Normal velocity: {transactions_per_hour:.1f} transactions/hour - LIKELY MERCHANT"
            }
    
    def _analyze_amount_patterns(self, amounts: List[float]) -> Dict[str, Any]:
        """
        Analyze amount patterns to detect structured fraud.
        
        Structured fraud often involves similar amounts to avoid detection:
        e.g., ₹9,999, ₹10,002, ₹9,950 - amounts close to round numbers or each other.
        
        This method detects:
        - Amount clustering (many amounts in similar range)
        - Structured amounts (amounts near threshold like ₹10,000)
        - Repeated exact amounts
        """
        if not amounts or len(amounts) < 3:
            return {
                "pattern": "insufficient_data",
                "risk_score": 0,
                "description": "Insufficient transaction data for amount analysis"
            }
        
        amounts = [float(a) for a in amounts if a]
        
        # 1. Check for amounts near common thresholds (structured amounts)
        threshold_amounts = [5000, 10000, 15000, 20000, 25000, 50000]
        threshold_tolerance = 500  # Within ₹500 of threshold
        
        structured_count = 0
        for amount in amounts:
            for threshold in threshold_amounts:
                if abs(amount - threshold) <= threshold_tolerance:
                    structured_count += 1
                    break
        
        structured_ratio = structured_count / len(amounts) if amounts else 0
        
        # 2. Check for amount clustering (coefficient of variation)
        mean_amount = sum(amounts) / len(amounts)
        if mean_amount > 0:
            variance = sum((x - mean_amount) ** 2 for x in amounts) / len(amounts)
            std_dev = variance ** 0.5
            coeff_of_variation = std_dev / mean_amount
            
            # Low CV means amounts are very similar (suspicious)
            is_clustered = coeff_of_variation < 0.5
        else:
            coeff_of_variation = 1
            is_clustered = False
        
        # 3. Check for repeated exact amounts
        from collections import Counter
        amount_counts = Counter(amounts)
        repeated_amounts = {amt: count for amt, count in amount_counts.items() if count >= 2}
        
        # Calculate risk score based on patterns
        risk_score = 0
        pattern_description = ""
        
        if structured_ratio > 0.5:  # More than 50% near thresholds
            risk_score += 40
            pattern_description += f"HIGH: {structured_ratio:.0%} of amounts near thresholds - "
        elif structured_ratio > 0.3:
            risk_score += 25
            pattern_description += f"MEDIUM: {structured_ratio:.0%} of amounts near thresholds - "
        
        if is_clustered and len(amounts) >= 5:
            risk_score += 35
            pattern_description += "Amount clustering detected (low variance) - "
        
        if repeated_amounts:
            max_repeat = max(repeated_amounts.values())
            if max_repeat >= 3:
                risk_score += 30
                pattern_description += f"Repeated exact amounts (max {max_repeat}x) - "
            elif max_repeat >= 2:
                risk_score += 15
                pattern_description += f"Some repeated amounts - "
        
        risk_score = min(risk_score, 100)
        
        if risk_score >= 70:
            pattern = "structured_fraud"
            description = f"STRUCTURED FRAUD PATTERN: {pattern_description} HIGH RISK"
        elif risk_score >= 40:
            pattern = "suspicious_pattern"
            description = f"SUSPICIOUS: {pattern_description} MEDIUM RISK"
        elif risk_score > 0:
            pattern = "elevated"
            description = f"Amounts show some similarity - LOW RISK"
        else:
            pattern = "normal"
            description = "Amounts appear varied and normal"
        
        return {
            "pattern": pattern,
            "risk_score": risk_score,
            "description": description,
            "structured_ratio": structured_ratio,
            "coeff_of_variation": coeff_of_variation,
            "repeated_amounts": len(repeated_amounts),
            "sample_amounts": amounts[:5] if amounts else []
        }
    
    # ==================== IMPROVED SHARED DEVICE DETECTION ====================
    
    def find_shared_devices(self, min_users: int = 2) -> List[Dict[str, Any]]:
        """
        Find devices used by multiple users with combined signal analysis.
        
        Improvement: Now combines with account age and transaction patterns
        to reduce false positives (family sharing, shop devices).
        """
        query = """
        MATCH (u:User)-[:USES_DEVICE]->(d:Device)
        WITH d, collect(DISTINCT u.userId) as users, collect(u.createdAt) as accountAges
        WHERE size(users) >= $minUsers
        RETURN d.deviceId as deviceId, users, size(users) as userCount, 
               accountAges, size(accountAges) as totalAccounts
        ORDER BY userCount DESC
        LIMIT 20
        """
        try:
            with self.driver.session() as session:
                result = session.run(query, minUsers=min_users)
                shared_devices = []
                for record in result:
                    device_id = record["deviceId"]
                    user_count = record["userCount"]
                    account_ages = record.get("accountAges", [])
                    
                    # Analyze if this is likely fraud or legitimate sharing
                    analysis = self._analyze_shared_device_pattern(user_count, account_ages)
                    
                    shared_devices.append({
                        "deviceId": device_id,
                        "users": record["users"],
                        "userCount": user_count,
                        "totalAccounts": record["totalAccounts"],
                        "pattern": analysis["pattern"],
                        "risk_score": analysis["risk_score"],
                        "description": analysis["description"]
                    })
                return shared_devices
        except Exception as e:
            logger.error(f"Failed to find shared devices: {e}")
            return []
    
    def _analyze_shared_device_pattern(self, user_count: int, account_ages: List) -> Dict[str, Any]:
        """
        Analyze shared device pattern to distinguish fraud from legitimate sharing.
        
        Fraud indicators:
        - Many new accounts on same device
        - Recently created accounts
        
        Legitimate indicators:
        - Few accounts with established history
        - Family/shop sharing patterns
        """
        if not account_ages:
            return {
                "pattern": "unknown",
                "risk_score": 50,
                "description": "Cannot determine account ages"
            }
        
        # Count new accounts (created in last 7 days)
        now = datetime.now().timestamp() * 1000
        week_ago = now - (7 * 24 * 60 * 60 * 1000)
        new_accounts = sum(1 for age in account_ages if age and age > week_ago)
        
        new_account_ratio = new_accounts / len(account_ages) if account_ages else 0
        
        if user_count >= 4 and new_account_ratio > 0.5:
            return {
                "pattern": "fraud_suspicious",
                "risk_score": 85,
                "description": f"{user_count} users, {new_account_ratio:.0%} new accounts - LIKELY FRAUD"
            }
        elif user_count >= 3:
            return {
                "pattern": "elevated",
                "risk_score": 50,
                "description": f"{user_count} users - ELEVATED RISK, requires review"
            }
        else:
            return {
                "pattern": "legitimate",
                "risk_score": 20,
                "description": f"{user_count} users - Likely legitimate (family/shop)"
            }
    
    # ==================== GRAPH RISK SCORE CALCULATION ====================
    
    def calculate_transaction_graph_score(
        self, 
        from_user_id: str, 
        to_vpa_id: str
    ) -> Dict[str, Any]:
        """
        Calculate enhanced risk score based on graph analysis.
        
        Combines multiple signals:
        - Mule account detection
        - Device sharing
        - Fraud ring involvement
        - Cyclic patterns
        """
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
            "is_suspicious": risk_score > 30,
            "risk_level": self._get_risk_level(risk_score),
            "recommendation": self._get_recommendation(risk_score)
        }
    
    def _get_risk_level(self, score: float) -> str:
        """Get risk level from score."""
        if score >= 80:
            return "CRITICAL"
        elif score >= 60:
            return "HIGH"
        elif score >= 40:
            return "MEDIUM"
        elif score >= 20:
            return "LOW"
        else:
            return "MINIMAL"
    
    def _get_recommendation(self, score: float) -> str:
        """Get recommendation based on score."""
        if score >= 80:
            return "BLOCK transaction immediately and alert user"
        elif score >= 60:
            return "DELAY transaction and require manual review"
        elif score >= 40:
            return "WARN user and require OTP verification"
        elif score >= 20:
            return "NOTIFY user of transaction"
        else:
            return "APPROVE transaction"
    
    # ==================== REAL-TIME GRAPH UPDATE ====================
    
    def process_real_time_transaction(
        self,
        from_user_id: str,
        to_vpa_id: str,
        amount: float,
        transaction_id: str,
        device_id: str = None,
        timestamp: str = None
    ) -> Dict[str, Any]:
        """
        Process a new transaction in real-time and update graph risk score.
        
        This is called for every new transaction to:
        1. Add the transaction to the graph
        2. Calculate risk score
        3. Update graph metrics in real-time
        """
        # Create nodes and relationships
        self.create_user_node(from_user_id, {"lastActive": timestamp or datetime.now().isoformat()})
        self.create_payee_node(to_vpa_id, {"lastTransaction": timestamp or datetime.now().isoformat()})
        
        if device_id:
            self.create_device_node(device_id, {"lastUsed": timestamp or datetime.now().isoformat()})
            self.create_device_relationship(from_user_id, device_id)
        
        # Create transaction relationship with amount
        self.create_transaction_relationship(
            from_user_id,
            to_vpa_id,
            transaction_id,
            {
                "amount": amount,
                "timestamp": timestamp or datetime.now().isoformat(),
                "status": "pending"
            }
        )
        
        # Calculate risk score
        risk_analysis = self.calculate_transaction_graph_score(from_user_id, to_vpa_id)
        
        return {
            "transaction_id": transaction_id,
            "graph_score": risk_analysis["graph_score"],
            "risk_level": risk_analysis["risk_level"],
            "factors": risk_analysis["factors"],
            "recommendation": risk_analysis["recommendation"],
            "is_suspicious": risk_analysis["is_suspicious"]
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


def get_neo4j_client() -> Optional[Neo4jClientImproved]:
    """Get or create the Neo4j client singleton."""
    global _client
    if _client is None:
        _client = Neo4jClientImproved()
    return _client


if __name__ == "__main__":
    # Test connection
    client = Neo4jClientImproved()
    if client.verify_connectivity():
        print("Connected to Neo4j successfully!")
        print(f"Stats: {client.get_stats()}")
        
        # Test improved methods
        print("\n--- Testing Improved Methods ---")
        
        # Test fraud rings with risk levels
        rings = client.find_fraud_rings()
        print(f"\nFraud Rings: {len(rings)} found")
        for ring in rings[:3]:
            print(f"  - {ring.get('ringSize')} users, Risk: {ring.get('risk_level')}")
        
        # Test cyclic transactions
        cycles = client.find_cyclic_transactions()
        print(f"\nCyclic Transactions: {len(cycles)} found")
        
        # Test mule accounts with time analysis
        mules = client.find_mule_accounts()
        print(f"\nMule Accounts: {len(mules)} found")
        for mule in mules[:3]:
            print(f"  - {mule.get('vpaId')}: {mule.get('description')}")
        
        # Test shared devices with combined signals
        devices = client.find_shared_devices()
        print(f"\nShared Devices: {len(devices)} found")
        for dev in devices[:3]:
            print(f"  - {dev.get('deviceId')}: {dev.get('description')}")
    else:
        print("Failed to connect to Neo4j")
        print("Make sure Neo4j is running and credentials are correct")
