"""
Train ML Models using REAL data from MongoDB

This script extracts real transaction data from MongoDB and trains:
1. XGBoost classifier (supervised learning)
2. Autoencoder (anomaly detection)
3. LSTM (sequence detection)

The models are trained on real data from the upifrauddb database.
"""

import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from pymongo import MongoClient
import json

# Add config to path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MODELS_DIR, DATA_DIR, MONGODB_SETTINGS

# MongoDB connection - use settings from config (includes user's Atlas string)
MONGO_URI = MONGODB_SETTINGS["uri"]
MONGO_DB = MONGODB_SETTINGS["database"]


def get_mongo_client():
    """Get MongoDB client."""
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.server_info()
        print(f"✅ Connected to MongoDB: {MONGO_URI}")
        return client
    except Exception as e:
        print(f"❌ MongoDB connection error: {e}")
        return None


def extract_transactions_from_mongo(client, limit=None):
    """Extract real transactions from MongoDB."""
    db = client[MONGO_DB]
    collection = db['transactions']
    
    query = {}
    if limit:
        transactions = list(collection.find(query).limit(limit))
    else:
        transactions = list(collection.find(query))
    
    print(f"📊 Found {len(transactions)} transactions in MongoDB")
    return transactions


def extract_users_from_mongo(client):
    """Extract users from MongoDB."""
    db = client[MONGO_DB]
    collection = db['users']
    
    users = list(collection.find({}))
    print(f"👥 Found {len(users)} users in MongoDB")
    return users


def create_features_from_transactions(transactions, users):
    """Create ML features from real MongoDB transactions."""
    
    # Create user lookup
    user_profiles = {}
    for user in users:
        user_id = str(user.get('_id', ''))
        user_profiles[user_id] = {
            'known_payees': len(user.get('trustedCircle', [])),
            'devices': len(user.get('devices', [])),
            'state': user.get('profile', {}).get('state', 'Unknown')
        }
    
    # Calculate user statistics
    user_stats = {}
    for tx in transactions:
        user_id = str(tx.get('userId', ''))
        if user_id not in user_stats:
            user_stats[user_id] = {'amounts': [], 'hours': []}
        
        amount = tx.get('amount', 0)
        hour = tx.get('hour', 12)
        
        if amount > 0:
            user_stats[user_id]['amounts'].append(amount)
        user_stats[user_id]['hours'].append(hour)
    
    # Calculate mean/std for each user
    for uid, stats in user_stats.items():
        if stats['amounts']:
            stats['mean_amount'] = np.mean(stats['amounts'])
            stats['std_amount'] = np.std(stats['amounts']) if len(stats['amounts']) > 1 else stats['amounts'][0]
        else:
            stats['mean_amount'] = 0
            stats['std_amount'] = 0
    
    # Create feature dataframe
    features = []
    
    for tx in transactions:
        user_id = str(tx.get('userId', ''))
        amount = tx.get('amount', 0)
        hour = tx.get('hour', 12)
        day_of_week = tx.get('dayOfWeek', 0)
        
        stats = user_stats.get(user_id, {'mean_amount': 0, 'std_amount': 0})
        mean_amount = stats.get('mean_amount', 0)
        std_amount = stats.get('std_amount', 1)
        
        amount_zscore = (amount - mean_amount) / std_amount if std_amount > 0 else 0
        
        risk_score = tx.get('riskScore', 0)
        is_fraud = 1 if (risk_score >= 60 or tx.get('status') == 'blocked') else 0
        
        # Handle riskFactors - could be list or dict
        risk_factors = tx.get('riskFactors', [])
        if isinstance(risk_factors, list):
            is_new_payee = 1 if 'newPayee' in risk_factors else 0
            is_new_device = 1 if 'newDevice' in risk_factors else 0
        else:
            is_new_payee = 1 if risk_factors.get('newPayee') else 0
            is_new_device = 1 if risk_factors.get('newDevice') else 0
        
        feature = {
            'transaction_id': tx.get('transactionId', ''),
            'user_id': user_id,
            'amount': amount,
            'amount_log': np.log1p(amount),
            'amount_zscore': max(-3, min(3, amount_zscore)),
            'hour': hour,
            'day_of_week': day_of_week,
            'is_night': 1 if hour >= 22 or hour < 6 else 0,
            'is_weekend': 1 if day_of_week >= 5 else 0,
            'is_new_payee': is_new_payee,
            'is_new_device': is_new_device,
            'high_amount': 1 if amount > 10000 else 0,
            'very_high_amount': 1 if amount > 50000 else 0,
            'known_payees': user_profiles.get(user_id, {}).get('known_payees', 0),
            'known_devices': user_profiles.get(user_id, {}).get('known_devices', 0),
            'mean_amount': mean_amount,
            'std_amount': std_amount,
            'risk_score': risk_score,
            'is_fraud': is_fraud
        }
        
        features.append(feature)
    
    df = pd.DataFrame(features)
    print(f"✅ Created features for {len(df)} transactions")
    print(f"   Fraud ratio: {df['is_fraud'].mean():.2%}")
    
    return df


def prepare_training_data(df):
    """Prepare training data for ML models."""
    
    feature_cols = [
        'amount', 'amount_log', 'amount_zscore',
        'hour', 'day_of_week', 'is_night', 'is_weekend',
        'is_new_payee', 'is_new_device',
        'high_amount', 'very_high_amount',
        'known_payees', 'known_devices',
        'mean_amount', 'std_amount'
    ]
    
    X = df[feature_cols].fillna(0).values
    y_classification = df['is_fraud'].values
    
    normal_mask = df['is_fraud'] == 0
    X_normal = df[normal_mask][feature_cols].fillna(0).values
    
    print(f"\n📊 Training data prepared:")
    print(f"   Total samples: {len(X)}")
    print(f"   Normal samples: {len(X_normal)}")
    print(f"   Fraud samples: {sum(y_classification)}")
    
    return X, y_classification, X_normal, feature_cols


def train_xgboost(X, y, feature_cols):
    """Train XGBoost classifier."""
    from xgboost import XGBClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score, classification_report
    import joblib
    
    print("\n" + "="*50)
    print("Training XGBoost Classifier...")
    print("="*50)
    
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    
    model = XGBClassifier(
        n_estimators=100,
        max_depth=6,
        learning_rate=0.1,
        random_state=42,
        use_label_encoder=False,
        eval_metric='logloss'
    )
    
    model.fit(X_train, y_train)
    
    y_pred = model.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    
    print(f"\n✅ XGBoost Training Complete!")
    print(f"   Accuracy: {accuracy:.2%}")
    print(f"\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=['Normal', 'Fraud']))
    
    print("\n📊 Feature Importance:")
    importance = model.feature_importances_
    for i, col in enumerate(feature_cols):
        print(f"   {col}: {importance[i]:.4f}")
    
    model_path = MODELS_DIR / "xgboost_fraud_model.joblib"
    joblib.dump(model, model_path)
    print(f"\n💾 Model saved to: {model_path}")
    
    return model


def train_autoencoder(X_normal):
    """Train Autoencoder for anomaly detection using PyTorch."""
    import torch
    import torch.nn as nn
    import torch.optim as optim
    from torch.utils.data import DataLoader, TensorDataset
    import joblib
    
    print("\n" + "="*50)
    print("Training Autoencoder (PyTorch)...")
    print("="*50)
    
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_normal)
    
    # Define Autoencoder using PyTorch
    class Autoencoder(nn.Module):
        def __init__(self, input_dim, encoding_dim=32):
            super(Autoencoder, self).__init__()
            # Encoder
            self.encoder = nn.Sequential(
                nn.Linear(input_dim, 64),
                nn.ReLU(),
                nn.Linear(64, 32),
                nn.ReLU(),
                nn.Linear(32, encoding_dim),
                nn.ReLU()
            )
            # Decoder
            self.decoder = nn.Sequential(
                nn.Linear(encoding_dim, 32),
                nn.ReLU(),
                nn.Linear(32, 64),
                nn.ReLU(),
                nn.Linear(64, input_dim)
            )
        
        def forward(self, x):
            encoded = self.encoder(x)
            decoded = self.decoder(encoded)
            return decoded
    
    # Prepare data
    X_tensor = torch.FloatTensor(X_scaled)
    dataset = TensorDataset(X_tensor, X_tensor)
    dataloader = DataLoader(dataset, batch_size=32, shuffle=True)
    
    # Initialize model
    input_dim = X_scaled.shape[1]
    encoding_dim = 32
    model = Autoencoder(input_dim, encoding_dim)
    criterion = nn.MSELoss()
    optimizer = optim.Adam(model.parameters(), lr=0.001)
    
    # Train
    epochs = 50
    model.train()
    for epoch in range(epochs):
        total_loss = 0
        for batch_x, batch_y in dataloader:
            optimizer.zero_grad()
            outputs = model(batch_x)
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        
        if (epoch + 1) % 10 == 0:
            print(f"   Epoch [{epoch+1}/{epochs}], Loss: {total_loss/len(dataloader):.4f}")
    
    # Save model
    torch.save({
        'model_state_dict': model.state_dict(),
        'input_dim': input_dim,
        'encoding_dim': encoding_dim
    }, MODELS_DIR / "autoencoder_model.pth")
    joblib.dump(scaler, MODELS_DIR / "scaler.pkl")
    
    print(f"\n✅ Autoencoder Training Complete!")
    print(f"💾 Models saved to: {MODELS_DIR}")
    
    return model, scaler


def main():
    """Main function to train models using real MongoDB data."""
    print("="*60)
    print("UPI Fraud Detection - Training ML Models from MongoDB")
    print("="*60)
    
    # Connect to MongoDB
    client = get_mongo_client()
    if not client:
        print("❌ Cannot proceed without MongoDB connection")
        return
    
    # Extract data
    print("\n[1/4] Extracting data from MongoDB...")
    transactions = extract_transactions_from_mongo(client)
    users = extract_users_from_mongo(client)
    
    if len(transactions) == 0:
        print("❌ No transactions found in MongoDB!")
        print("   Please add some transactions to the database first.")
        return
    
    # Create features
    print("\n[2/4] Creating features...")
    df = create_features_from_transactions(transactions, users)
    
    # Prepare training data
    print("\n[3/4] Preparing training data...")
    X, y, X_normal, feature_cols = prepare_training_data(df)
    
    # Train models
    print("\n[4/4] Training models...")
    
    # Train XGBoost if we have fraud samples
    if sum(y) > 0:
        train_xgboost(X, y, feature_cols)
    else:
        print("⚠️ No fraud samples found - skipping XGBoost training")
    
    # Train Autoencoder if we have normal samples
    if len(X_normal) > 10:
        train_autoencoder(X_normal)
    else:
        print("⚠️ Not enough normal samples - skipping Autoencoder training")
    
    print("\n" + "="*60)
    print("✅ TRAINING COMPLETE!")
    print("="*60)
    print(f"\nModels saved to: {MODELS_DIR}")
    print("\nNext steps:")
    print("1. Start ML API: python ml/api/server.py")
    print("2. Start Graph API: python graph/api/server.py")
    print("3. Sync to Neo4j: POST http://localhost:5002/graph/sync")


if __name__ == "__main__":
    main()
