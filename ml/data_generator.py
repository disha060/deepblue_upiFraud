"""
UPI Fraud Detection - Synthetic Data Generator

Generates labeled transaction data for training:
- Normal transactions (label = 0)
- Fraudulent transactions (label = 1)

Features include:
- Amount statistics
- Time-based features
- Device features
- Location features
- Velocity features
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import random
import json
import os
from pathlib import Path

# Add parent directory to path for imports
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import DATA_DIR, MODELS_DIR

class TransactionDataGenerator:
    """Generate synthetic UPI transaction data for ML training."""
    
    def __init__(self, seed=42):
        self.seed = seed
        np.random.seed(seed)
        random.seed(seed)
        
        # Indian cities for location simulation
        self.cities = [
            ("Mumbai", "Maharashtra", 19.076, 72.877),
            ("Delhi", "Delhi", 28.704, 77.102),
            ("Bangalore", "Karnataka", 12.971, 77.594),
            ("Chennai", "Tamil Nadu", 13.082, 80.271),
            ("Kolkata", "West Bengal", 22.573, 88.362),
            ("Hyderabad", "Telangana", 17.385, 78.486),
            ("Pune", "Maharashtra", 18.520, 73.856),
            ("Ahmedabad", "Gujarat", 23.022, 72.571),
            ("Jaipur", "Rajasthan", 26.912, 75.787),
            ("Lucknow", "Uttar Pradesh", 26.846, 80.946)
        ]
        
        # Common UPI transaction amounts (in INR)
        self.normal_amounts = [100, 200, 500, 1000, 2000, 5000, 10000]
        self.fraud_amounts = [5000, 10000, 25000, 50000, 100000]
        
        # Typical transaction hours (6 AM - 11 PM)
        self.typical_hours = list(range(6, 23))
        self.unusual_hours = [0, 1, 2, 3, 4, 5]
        
    def generate_user_profiles(self, n_users=1000):
        """Generate user profiles with transaction patterns."""
        users = []
        
        for i in range(n_users):
            # Random city assignment
            city_data = random.choice(self.cities)
            
            user = {
                "user_id": f"USER_{i:06d}",
                "city": city_data[0],
                "state": city_data[1],
                "latitude": city_data[2] + np.random.uniform(-0.1, 0.1),
                "longitude": city_data[3] + np.random.uniform(-0.1, 0.1),
                # Transaction patterns
                "avg_amount": np.random.lognormal(7, 1),  # Mean ~1500 INR
                "std_amount": np.random.uniform(500, 3000),
                "typical_hours": sorted(random.sample(self.typical_hours, k=random.randint(4, 10))),
                "avg_transactions_per_day": np.random.uniform(1, 5),
                "known_devices": random.randint(1, 5),
                "known_payees": random.randint(5, 50),
                "fraud_probability": np.random.uniform(0, 0.1)  # Base fraud probability
            }
            users.append(user)
            
        return users
    
    def generate_transaction(self, user, is_fraud=False, timestamp=None):
        """Generate a single transaction for a user."""
        
        if timestamp is None:
            # Generate timestamp based on user's typical hours
            if is_fraud:
                # Fraudulent transactions often at unusual hours
                hour = random.choice(self.unusual_hours + [random.choice(user["typical_hours"])])
            else:
                hour = random.choice(user["typical_hours"])
            
            # Random day within last 90 days
            days_ago = random.randint(0, 90)
            timestamp = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23), minutes=random.randint(0, 59))
        
        # Generate amount based on fraud status
        if is_fraud:
            # Fraud amounts tend to be higher
            amount = random.choice(self.fraud_amounts)
            # Sometimes mimic normal amounts to be sneaky
            if random.random() < 0.3:
                amount = random.choice(self.normal_amounts)
        else:
            # Normal amount with some variation
            amount = max(10, np.random.normal(user["avg_amount"], user["std_amount"]))
            amount = round(amount / 10) * 10  # Round to nearest 10
        
        # Generate device info
        is_new_device = random.random() < (0.1 if not is_fraud else 0.7)
        
        # Generate location
        if is_fraud and random.random() < 0.6:
            # Fraud from different location
            fraud_city = random.choice([c for c in self.cities if c[0] != user["city"]])
            lat, lng = fraud_city[2], fraud_city[3]
        else:
            lat, lng = user["latitude"], user["longitude"]
        
        # Generate payee
        is_new_payee = random.random() < (0.1 if not is_fraud else 0.8)
        
        # Generate velocity (transactions in last 30 min)
        velocity_count = 0 if not is_fraud else random.randint(2, 10)
        
        # Time deviation from typical
        hour = timestamp.hour
        time_deviation = 0
        if hour not in user["typical_hours"]:
            time_deviation = min(abs(hour - min(user["typical_hours"])), 
                               abs(hour - max(user["typical_hours"])), 8)
        
        # Amount z-score
        amount_zscore = (amount - user["avg_amount"]) / user["std_amount"]
        amount_zscore = max(-3, min(3, amount_zscore))  # Cap at 3
        
        # Transaction features
        transaction = {
            "timestamp": timestamp.isoformat(),
            "hour": hour,
            "day_of_week": timestamp.weekday(),
            "amount": amount,
            "amount_zscore": round(amount_zscore, 2),
            "is_new_payee": int(is_new_payee),
            "is_new_device": int(is_new_device),
            "time_deviation": time_deviation,
            "velocity_count": velocity_count,
            "latitude": round(lat + np.random.uniform(-0.01, 0.01), 6),
            "longitude": round(lng + np.random.uniform(-0.01, 0.01), 6),
            "city": user["city"],
            "state": user["state"],
            "known_payees": user["known_payees"],
            "known_devices": user["known_devices"],
            "avg_amount": round(user["avg_amount"], 2),
            "user_transaction_count": random.randint(10, 500),
            # Target label
            "label": 1 if is_fraud else 0
        }
        
        return transaction
    
    def generate_dataset(self, n_users=1000, fraud_rate=0.1, n_transactions=10000):
        """Generate complete dataset."""
        print(f"Generating dataset with {n_users} users and {n_transactions} transactions...")
        
        # Generate user profiles
        users = self.generate_user_profiles(n_users)
        
        # Calculate number of fraud transactions
        n_fraud = int(n_transactions * fraud_rate)
        n_normal = n_transactions - n_fraud
        
        transactions = []
        
        # Generate normal transactions
        print(f"Generating {n_normal} normal transactions...")
        for i in range(n_normal):
            user = random.choice(users)
            tx = self.generate_transaction(user, is_fraud=False)
            tx["transaction_id"] = f"TXN_NORMAL_{i:06d}"
            transactions.append(tx)
            
        # Generate fraudulent transactions
        print(f"Generating {n_fraud} fraudulent transactions...")
        for i in range(n_fraud):
            user = random.choice(users)
            tx = self.generate_transaction(user, is_fraud=True)
            tx["transaction_id"] = f"TXN_FRAUD_{i:06d}"
            transactions.append(tx)
        
        # Shuffle
        random.shuffle(transactions)
        
        # Create DataFrame
        df = pd.DataFrame(transactions)
        
        # Add derived features
        df["amount_log"] = np.log1p(df["amount"])
        df["is_night_transaction"] = df["hour"].apply(lambda x: 1 if x >= 22 or x < 6 else 0)
        df["is_weekend"] = df["day_of_week"].apply(lambda x: 1 if x >= 5 else 0)
        df["high_amount"] = df["amount"].apply(lambda x: 1 if x > 10000 else 0)
        df["very_high_amount"] = df["amount"].apply(lambda x: 1 if x > 50000 else 0)
        
        return df
    
    def save_dataset(self, df, filename="training_data.csv"):
        """Save dataset to CSV."""
        filepath = DATA_DIR / filename
        df.to_csv(filepath, index=False)
        print(f"Dataset saved to {filepath}")
        print(f"Shape: {df.shape}")
        print(f"Fraud rate: {df['label'].mean():.2%}")
        return filepath
    
    def load_existing_data(self, mongo_uri="mongodb://localhost:27017", db_name="upi_fraud_detection"):
        """Load existing transaction data from MongoDB."""
        try:
            from pymongo import MongoClient
            client = MongoClient(mongo_uri)
            db = client[db_name]
            transactions = list(db.transactions.find({}, {"_id": 0}))
            
            if transactions:
                df = pd.DataFrame(transactions)
                print(f"Loaded {len(df)} transactions from MongoDB")
                return df
            else:
                print("No transactions found in MongoDB")
                return None
                
        except Exception as e:
            print(f"Error loading from MongoDB: {e}")
            return None
    
    def augment_with_features(self, df):
        """Add ML-ready features to the dataset."""
        
        # Feature engineering
        features = pd.DataFrame()
        
        # Amount features
        features["amount"] = df["amount"]
        features["amount_log"] = np.log1p(df["amount"])
        features["amount_zscore"] = df.get("amount_zscore", 0)
        features["high_amount"] = (df["amount"] > 10000).astype(int)
        features["very_high_amount"] = (df["amount"] > 50000).astype(int)
        
        # Time features
        features["hour"] = df["hour"]
        features["day_of_week"] = df["day_of_week"]
        features["is_night"] = ((df["hour"] >= 22) | (df["hour"] < 6)).astype(int)
        features["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
        features["time_deviation"] = df.get("time_deviation", 0)
        
        # Recipient features
        features["is_new_payee"] = df.get("is_new_payee", 0)
        
        # Device features
        features["is_new_device"] = df.get("is_new_device", 0)
        
        # Velocity features
        features["velocity_count"] = df.get("velocity_count", 0)
        
        # Location features
        features["latitude"] = df.get("latitude", 0)
        features["longitude"] = df.get("longitude", 0)
        
        # User history features
        features["known_payees"] = df.get("known_payees", 10)
        features["known_devices"] = df.get("known_devices", 1)
        features["avg_amount"] = df.get("avg_amount", df["amount"].mean())
        features["user_transaction_count"] = df.get("user_transaction_count", 100)
        
        # Target
        features["label"] = df["label"]
        
        return features


def main():
    """Main function to generate and save training data."""
    print("=" * 60)
    print("UPI Fraud Detection - Synthetic Data Generator")
    print("=" * 60)
    
    # Initialize generator
    generator = TransactionDataGenerator(seed=42)
    
    # Try to load existing data from MongoDB first
    print("\n[1] Checking for existing MongoDB data...")
    existing_df = generator.load_existing_data()
    
    if existing_df is not None and len(existing_df) > 1000:
        print(f"Found {len(existing_df)} existing transactions")
        # Augment with ML features
        features_df = generator.augment_with_features(existing_df)
        filepath = generator.save_dataset(features_df, "existing_data.csv")
    else:
        # Generate synthetic data
        print("\n[2] Generating synthetic training data...")
        df = generator.generate_dataset(
            n_users=1000,
            fraud_rate=0.15,  # 15% fraud rate
            n_transactions=10000
        )
        
        # Save raw data
        filepath = generator.save_dataset(df, "training_data.csv")
        
        # Also generate ML-ready features
        features_df = generator.augment_with_features(df)
        features_path = generator.save_dataset(features_df, "training_features.csv")
    
    # Generate a smaller test dataset
    print("\n[3] Generating test dataset...")
    test_df = generator.generate_dataset(
        n_users=200,
        fraud_rate=0.15,
        n_transactions=1000
    )
    test_features = generator.augment_with_features(test_df)
    test_path = generator.save_dataset(test_features, "test_data.csv")
    
    # Print summary
    print("\n" + "=" * 60)
    print("Data Generation Complete!")
    print("=" * 60)
    print(f"Training data: {filepath}")
    print(f"Test data: {test_path}")
    
    # Show class distribution
    print("\nClass Distribution:")
    print(f"  Normal (0): {(features_df['label'] == 0).sum()}")
    print(f"  Fraud (1): {(features_df['label'] == 1).sum()}")
    
    print("\nFeature names:")
    for col in features_df.columns:
        print(f"  - {col}")
    
    return features_df


if __name__ == "__main__":
    main()
