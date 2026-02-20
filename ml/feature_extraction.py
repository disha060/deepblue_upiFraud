"""
Feature Extraction Module for UPI Fraud Detection

Extracts ML-ready features from transaction data for:
- XGBoost classifier
- Autoencoder anomaly detection
- LSTM sequence modeling
"""

import numpy as np
import pandas as pd
from pathlib import Path
import sys
import json
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import DATA_DIR, FEATURE_SETTINGS

class FeatureExtractor:
    """Extract features from transaction data for ML models."""
    
    def __init__(self):
        self.feature_settings = FEATURE_SETTINGS
        
    def extract_features(self, transaction, user_history=None):
        """
        Extract all features from a single transaction.
        
        Args:
            transaction: dict with transaction details
            user_history: dict with user's historical transaction data
            
        Returns:
            dict: Feature dictionary
        """
        features = {}
        
        # ===== Amount Features =====
        features['amount'] = float(transaction.get('amount', 0))
        features['amount_log'] = np.log1p(features['amount'])
        features['high_amount'] = 1 if features['amount'] > 10000 else 0
        features['very_high_amount'] = 1 if features['amount'] > 50000 else 0
        
        # Amount z-score (if user history available)
        if user_history and 'avg_amount' in user_history:
            avg = user_history.get('avg_amount', features['amount'])
            std = user_history.get('std_amount', 1)
            if std > 0:
                features['amount_zscore'] = (features['amount'] - avg) / std
                features['amount_zscore'] = max(-3, min(3, features['amount_zscore']))
            else:
                features['amount_zscore'] = 0
        else:
            features['amount_zscore'] = 0
            
        # ===== Time Features =====
        timestamp = transaction.get('timestamp')
        if isinstance(timestamp, str):
            try:
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            except:
                dt = datetime.now()
        elif isinstance(timestamp, datetime):
            dt = timestamp
        else:
            dt = datetime.now()
            
        features['hour'] = dt.hour
        features['day_of_week'] = dt.weekday()
        features['is_night'] = 1 if (dt.hour >= 22 or dt.hour < 6) else 0
        features['is_weekend'] = 1 if dt.weekday() >= 5 else 0
        
        # Time deviation from typical
        if user_history and 'typical_hours' in user_history:
            typical = user_history['typical_hours']
            if typical:
                min_typical = min(typical)
                max_typical = max(typical)
                if dt.hour < min_typical:
                    features['time_deviation'] = min_typical - dt.hour
                elif dt.hour > max_typical:
                    features['time_deviation'] = dt.hour - max_typical
                else:
                    features['time_deviation'] = 0
            else:
                features['time_deviation'] = 0
        else:
            features['time_deviation'] = 0
            
        # ===== Recipient Features =====
        features['is_new_payee'] = int(transaction.get('is_new_payee', 1))
        
        # ===== Device Features =====
        features['is_new_device'] = int(transaction.get('is_new_device', 1))
        
        # ===== Location Features =====
        location = transaction.get('location', {})
        if location:
            features['latitude'] = float(location.get('latitude', 0))
            features['longitude'] = float(location.get('longitude', 0))
        else:
            features['latitude'] = 0
            features['longitude'] = 0
            
        # ===== Velocity Features =====
        features['velocity_count'] = int(transaction.get('velocity_count', 0))
        
        # ===== User History Features =====
        if user_history:
            features['known_payees'] = int(user_history.get('known_payees', 10))
            features['known_devices'] = int(user_history.get('known_devices', 1))
            features['avg_amount'] = float(user_history.get('avg_amount', features['amount']))
            features['user_transaction_count'] = int(user_history.get('transaction_count', 100))
        else:
            features['known_payees'] = 10
            features['known_devices'] = 1
            features['avg_amount'] = features['amount']
            features['user_transaction_count'] = 100
            
        return features
    
    def extract_batch(self, transactions, user_histories=None):
        """
        Extract features from a batch of transactions.
        
        Args:
            transactions: list of transaction dicts
            user_histories: dict mapping user_id to their history
            
        Returns:
            pd.DataFrame: Feature matrix
        """
        features_list = []
        
        for i, tx in enumerate(transactions):
            user_id = tx.get('user_id')
            user_history = None
            
            if user_histories and user_id in user_histories:
                user_history = user_histories[user_id]
                
            features = self.extract_features(tx, user_history)
            features['transaction_id'] = tx.get('transaction_id', f'TXN_{i}')
            features['label'] = tx.get('label', 0)  # For training data
            features_list.append(features)
            
        return pd.DataFrame(features_list)
    
    def normalize_features(self, df, method='standard'):
        """
        Normalize numerical features.
        
        Args:
            df: DataFrame with features
            method: 'standard' or 'minmax'
            
        Returns:
            pd.DataFrame: Normalized features
        """
        numerical_cols = ['amount', 'amount_log', 'amount_zscore', 'hour', 
                         'day_of_week', 'time_deviation', 'latitude', 'longitude',
                         'velocity_count', 'known_payees', 'known_devices', 
                         'avg_amount', 'user_transaction_count']
        
        df_normalized = df.copy()
        
        if method == 'standard':
            for col in numerical_cols:
                if col in df.columns:
                    mean = df[col].mean()
                    std = df[col].std()
                    if std > 0:
                        df_normalized[col] = (df[col] - mean) / std
                    else:
                        df_normalized[col] = 0
        elif method == 'minmax':
            for col in numerical_cols:
                if col in df.columns:
                    min_val = df[col].min()
                    max_val = df[col].max()
                    if max_val > min_val:
                        df_normalized[col] = (df[col] - min_val) / (max_val - min_val)
                    else:
                        df_normalized[col] = 0
                        
        return df_normalized
    
    def get_feature_names(self):
        """Return list of feature names."""
        return [
            'amount', 'amount_log', 'amount_zscore', 'high_amount', 'very_high_amount',
            'hour', 'day_of_week', 'is_night', 'is_weekend', 'time_deviation',
            'is_new_payee', 'is_new_device',
            'latitude', 'longitude',
            'velocity_count',
            'known_payees', 'known_devices', 'avg_amount', 'user_transaction_count'
        ]
    
    def get_xgboost_features(self, df):
        """Get features formatted for XGBoost."""
        feature_cols = self.get_feature_names()
        available_cols = [c for c in feature_cols if c in df.columns]
        return df[available_cols]
    
    def get_autoencoder_features(self, df):
        """Get features formatted for Autoencoder (normalized)."""
        feature_cols = self.get_feature_names()
        available_cols = [c for c in feature_cols if c in df.columns]
        df_norm = self.normalize_features(df[available_cols], method='standard')
        return df_norm
    
    def get_lstm_sequence(self, transactions, sequence_length=10):
        """
        Create sequences for LSTM from transaction history.
        
        Args:
            transactions: list of transactions in chronological order
            sequence_length: length of sequence to create
            
        Returns:
            np.array: Shape (n_sequences, sequence_length, n_features)
        """
        sequences = []
        labels = []
        
        for i in range(len(transactions) - sequence_length + 1):
            seq_txns = transactions[i:i + sequence_length]
            seq_features
