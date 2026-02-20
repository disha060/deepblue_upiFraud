"""
Graph Risk Score Integration Module

This module combines Neo4j graph features with ML model predictions
to create a hybrid fraud detection system.

Features:
- Combine graph metrics with ML predictions
- Calculate unified risk scores
- Real-time risk scoring for new transactions
- Feed graph scores back to ML models

Hybrid Scoring:
- FinalScore = 0.4 * RuleScore + 0.3 * XGBoostScore + 0.3 * DeepScore
"""

import sys
from pathlib import Path
from typing import Dict, Any, List
import logging

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logger = logging.getLogger(__name__)


class GraphRiskScorer:
    """
    Hybrid ML + Graph Risk Scorer
    
    Combines Neo4j graph features with ML model predictions for
    more accurate fraud detection.
    """
    
    def __init__(self, neo4j_client):
        """
        Initialize the Graph Risk Scorer.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.client = neo4j_client
        self.ml_model = None
        self._load_ml_model()
    
    def _load_ml_model(self):
        """Load the ML model for predictions."""
        try:
            # Try to import ML models
            from ml.xgboost_model import FraudDetectionXGBoost
            self.ml_model = FraudDetectionXGBoost()
            if self.ml_model.load():
                logger.info("✅ ML model loaded successfully")
            else:
                logger.warning("⚠️ ML model not found, using graph-only scoring")
        except Exception as e:
            logger.warning(f"⚠️ Could not load ML model: {e}")
            self.ml_model = None
    
    def calculate_graph_features(self, from_user_id: str, to_vpa_id: str) -> Dict[str, Any]:
        """
        Calculate graph-based features for a transaction.
        
        Args:
            from_user_id: Sender user ID
            to_vpa_id: Recipient VPA ID
        
        Returns:
            Dictionary of graph features
        """
        features = {}
        
        # Feature 1: Recipient sender count (mule detection)
        query = """
        MATCH (u:User)-[:PAID_TO]->(p:Payee {vpaId: $vpaId})
        RETURN count(DISTINCT u) as senderCount
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, vpaId=to_vpa_id)
                record = result.single()
                features['recipient_sender_count'] = record['senderCount'] if record else 0
        except Exception as e:
            logger.error(f"Failed to get sender count: {e}")
            features['recipient_sender_count'] = 0
        
        # Feature 2: Fraud ring involvement
        query = """
        MATCH (u:User {userId: $userId})-[:PAID_TO]->(p:Payee)<-[:PAID_TO]-(other:User)
        RETURN count(DISTINCT other) as ringSize
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userId=from_user_id)
                record = result.single()
                features['fraud_ring_size'] = record['ringSize'] if record else 0
        except Exception as e:
            logger.error(f"Failed to get ring size: {e}")
            features['fraud_ring_size'] = 0
        
        # Feature 3: Shared device count
        query = """
        MATCH (u:User {userId: $userId})-[:USES_DEVICE]->(d:Device)<-[:USES_DEVICE]-(other:User)
        RETURN count(DISTINCT other) as sharedDeviceUsers
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userId=from_user_id)
                record = result.single()
                features['shared_device_count'] = record['sharedDeviceUsers'] if record else 0
        except Exception as e:
            logger.error(f"Failed to get shared device count: {e}")
            features['shared_device_count'] = 0
        
        # Feature 4: Transaction velocity (last 24 hours)
        query = """
        MATCH (u:User {userId: $userId})-[r:PAID_TO]->(p:Payee)
        WHERE r.timestamp > timestamp() - (24 * 60 * 60 * 1000)
        RETURN count(r) as recentTxCount
        """
        try:
            with self.client.driver.session() as session:
                result = session.run(query, userId=from_user_id)
                record = result.single()
                features['recent_tx_velocity'] = record['recentTxCount'] if record else 0
        except Exception as e:
            logger.error(f"Failed to get tx velocity: {e}")
            features['recent_tx_velocity'] = 0
        
        # Feature 5: Check if recipient is known mule
        features['is_known_mule'] = 1 if features['recipient_sender_count'] > 10 else 0
        
        # Feature 6: Check if user in fraud ring
        features['in_fraud_ring'] = 1 if features['fraud_ring_size'] > 2 else 0
        
        return features
    
    def get_ml_prediction(self, features: Dict[str, Any]) -> Dict[str, float]:
        """
        Get ML model prediction.
        
        Args:
            features: Feature dictionary
        
        Returns:
            Dictionary with ML prediction scores
        """
        if self.ml_model is None or self.ml_model.model is None:
            return {
                'xgboost_score': 50.0,
                'autoencoder_score': 50.0,
                'lstm_score': 50.0,
                'ml_available': False
            }
        
        try:
            # Prepare features for ML model
            ml_features = {
                'amount': features.get('amount', 0),
                'amount_zscore': features.get('amount_zscore', 0),
                'is_new_payee': features.get('is_new_payee', 0),
                'recipient_sender_count': features.get('recipient_sender_count', 0),
                'fraud_ring_size': features.get('fraud_ring_size', 0),
                'shared_device_count': features.get('shared_device_count', 0),
                'recent_tx_velocity': features.get('recent_tx_velocity', 0)
            }
            
            # Get XGBoost prediction
            result = self.ml_model.predict_single(ml_features)
            
            return {
                'xgboost_score': result.get('risk_score', 50.0),
                'ml_available': True
            }
        except Exception as e:
            logger.error(f"ML prediction failed: {e}")
            return {
                'xgboost_score': 50.0,
                'ml_available': False
            }
    
    def calculate_hybrid_score(
        self, 
        from_user_id: str, 
        to_vpa_id: str,
        amount: float = 0,
        rule_based_score: float = 0
    ) -> Dict[str, Any]:
        """
        Calculate hybrid risk score combining graph + ML + rules.
        
        Formula:
        FinalScore = 0.4 * RuleScore + 0.3 * XGBoostScore + 0.3 * DeepScore
        
        Args:
            from_user_id: Sender user ID
            to_vpa_id: Recipient VPA ID
            amount: Transaction amount
            rule_based_score: Rule-based risk score (0-100)
        
        Returns:
            Dictionary with hybrid risk score and details
        """
        # Get graph features
        graph_features = self.calculate_graph_features(from_user_id, to_vpa_id)
        graph_features['amount'] = amount
        
        # Get ML prediction
        ml_prediction = self.get_ml_prediction(graph_features)
        
        # Calculate graph score (0-100)
        graph_score = self._calculate_graph_score(graph_features)
        
        # Hybrid scoring weights
        rule_weight = 0.4
        xgboost_weight = 0.3
        deep_weight = 0.3
        
        xgboost_score = ml_prediction.get('xgboost_score', 50.0)
        
        # Final hybrid score
        final_score = (
            rule_weight * rule_based_score +
            xgboost_weight * xgboost_score +
            deep_weight * graph_score
        )
        
        # Determine risk level
        if final_score >= 80:
            risk_level = "CRITICAL"
            action = "BLOCK"
        elif final_score >= 60:
            risk_level = "HIGH"
            action = "OTP_REQUIRED"
        elif final_score >= 40:
            risk_level = "MEDIUM"
            action = "WARN"
        else:
            risk_level = "LOW"
            action = "APPROVE"
        
        return {
            'final_score': round(final_score, 2),
            'risk_level': risk_level,
            'action': action,
            'rule_score': rule_based_score,
            'xgboost_score': xgboost_score,
            'graph_score': graph_score,
            'graph_features': graph_features,
            'ml_available': ml_prediction.get('ml_available', False)
        }
    
    def _calculate_graph_score(self, features: Dict[str, Any]) -> float:
        """
        Calculate graph-based risk score from features.
        
        Args:
            features: Graph features dictionary
        
        Returns:
            Risk score (0-100)
        """
        score = 0
        
        # Factor 1: Recipient sender count (mule indicator)
        sender_count = features.get('recipient_sender_count', 0)
        if sender_count > 20:
            score += 40
        elif sender_count > 10:
            score += 30
        elif sender_count > 5:
            score += 20
        
        # Factor 2: Fraud ring involvement
        ring_size = features.get('fraud_ring_size', 0)
        if ring_size > 5:
            score += 35
        elif ring_size > 2:
            score += 25
        
        # Factor 3: Shared devices
        shared_devices = features.get('shared_device_count', 0)
        if shared_devices > 3:
            score += 25
        elif shared_devices > 1:
            score += 15
        
        # Factor 4: Transaction velocity
        velocity = features.get('recent_tx_velocity', 0)
        if velocity > 20:
            score += 20
        elif velocity > 10:
            score += 10
        
        return min(score, 100)


def get_hybrid_risk_score(from_user_id: str, to_vpa_id: str, amount: float = 0, rule_score: float = 0) -> Dict[str, Any]:
    """
    Standalone function to get hybrid risk score.
    
    Args:
        from_user_id: Sender user ID
        to_vpa_id: Recipient VPA ID
        amount: Transaction amount
        rule_score: Rule-based risk score
    
    Returns:
        Hybrid risk score result
    """
    from graph.neo4j_client import Neo4jClient
    
    client = Neo4jClient()
    if not client.verify_connectivity():
        return {'error': 'Could not connect to Neo4j'}
    
    scorer = GraphRiskScorer(client)
    return scorer.calculate_hybrid_score(from_user_id, to_vpa_id, amount, rule_score)


if __name__ == "__main__":
    # Test the hybrid scorer
    from graph.neo4j_client import Neo4jClient
    
    client = Neo4jClient()
    if client.verify_connectivity():
        print("✅ Connected to Neo4j")
        
        scorer = GraphRiskScorer(client)
        
        # Test with sample data
        result = scorer.calculate_hybrid_score(
            from_user_id="user123",
            to_vpa_id="merchant@upi",
            amount=5000,
            rule_score=30
        )
        
        print(f"\nHybrid Risk Score Result:")
        print(f"  Final Score: {result.get('final_score')}")
        print(f"  Risk Level: {result.get('risk_level')}")
        print(f"  Action: {result.get('action')}")
        print(f"  Graph Score: {result.get('graph_score')}")
        print(f"  XGBoost Score: {result.get('xgboost_score')}")
    else:
        print("❌ Failed to connect to Neo4j")
