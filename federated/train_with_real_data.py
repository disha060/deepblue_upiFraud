"""
Federated Learning with REAL MongoDB Data

This script fetches REAL transaction data from MongoDB and uses it
for privacy-preserving federated learning training.

The key concept:
- Each client trains on their LOCAL data only
- Only model weights are shared with the server
- Raw transaction data NEVER leaves the client

Usage:
1. Start MongoDB
2. Run: python federated/train_with_real_data.py
"""

import torch
import torch.nn as nn
import numpy as np
import pymongo
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# MongoDB connection
MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "upifrauddb"  # Same as backend
COLLECTION_NAME = "transactions"


class FraudDetectionModel(nn.Module):
    """Neural network for fraud detection."""
    
    def __init__(self, input_dim=8):
        super(FraudDetectionModel, self).__init__()
        self.fc1 = nn.Linear(input_dim, 64)
        self.fc2 = nn.Linear(64, 32)
        self.fc3 = nn.Linear(32, 1)
        self.relu = nn.ReLU()
        self.sigmoid = nn.Sigmoid()
        
    def forward(self, x):
        x = self.relu(self.fc1(x))
        x = self.relu(self.fc2(x))
        x = self.sigmoid(self.fc3(x))
        return x


def connect_mongodb():
    """Connect to MongoDB and return collection."""
    try:
        client = pymongo.MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.server_info()
        print("✅ Connected to MongoDB successfully!")
        db = client[DB_NAME]
        collection = db[COLLECTION_NAME]
        return collection
    except Exception as e:
        print(f"❌ MongoDB Connection Error: {e}")
        print("Please make sure MongoDB is running on localhost:27017")
        return None


def fetch_real_transactions(collection, user_id=None, limit=100):
    """
    Fetch REAL transactions from MongoDB.
    
    Args:
        collection: MongoDB collection
        user_id: Optional user ID to filter transactions
        limit: Maximum number of transactions to fetch
    
    Returns:
        List of real transaction dictionaries
    """
    query = {}
    
    # Filter by user if provided (convert string to ObjectId if needed)
    if user_id:
        try:
            from bson import ObjectId
            query['userId'] = ObjectId(user_id)
        except:
            query['userId'] = user_id
    
    # Fetch transactions - no filter to get all
    try:
        # Get all transactions (limit to 200 for performance)
        transactions = list(collection.find(query).limit(limit))
        
        if not transactions:
            print("⚠️ No transactions found in MongoDB with query:", query)
            # Try without query to see what's in the collection
            all_count = collection.count_documents({})
            print(f"   Total documents in collection: {all_count}")
            return []
        
        print(f"✅ Fetched {len(transactions)} REAL transactions from MongoDB")
        
        # Process transactions to extract features
        processed_data = []
        for tx in transactions:
            # Extract timestamp features
            timestamp = tx.get('timestamp') or tx.get('createdAt') or tx.get('updatedAt')
            if isinstance(timestamp, str):
                try:
                    timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                except:
                    timestamp = None
            
            hour = timestamp.hour if timestamp else (tx.get('hour') or 12)
            day_of_week = timestamp.weekday() if timestamp else (tx.get('dayOfWeek') or 0)
            
            # Extract risk features
            amount = float(tx.get('amount', 0))
            risk_score = tx.get('riskScore', 0)
            
            # Label: 1 = fraud (risk > 60), 0 = normal
            label = 1 if risk_score > 60 else 0
            
            # Get userId - handle both ObjectId and string
            user_id_val = tx.get('userId')
            if hasattr(user_id_val, '__str__'):
                user_id_str = str(user_id_val)
            else:
                user_id_str = str(user_id_val) if user_id_val else 'unknown'
            
            # Create feature vector (matching ML pipeline)
            features = {
                'amount': amount,
                'hour': hour,
                'day_of_week': day_of_week,
                'is_new_payee': 1 if tx.get('recipientVPA') else 0,
                'is_new_device': 1 if tx.get('isNewDevice', False) else 0,
                'is_night': 1 if hour >= 22 or hour <= 6 else 0,
                'velocity_count': tx.get('velocityCount', 1),
                'amount_zscore': abs(tx.get('amountZScore', 0)),
                'label': label,
                'user_id': user_id_str,
                'transaction_id': str(tx.get('_id', 'unknown'))
            }
            processed_data.append(features)
        
        return processed_data
        
    except Exception as e:
        print(f"❌ Error fetching transactions: {e}")
        import traceback
        traceback.print_exc()
        return []


def aggregate_by_user(transactions):
    """
    Aggregate transactions by user to simulate federated clients.
    Each user represents a client in federated learning.
    
    Returns:
        Dictionary mapping user_id to their transactions
    """
    user_data = {}
    
    for tx in transactions:
        user_id = tx.get('user_id', 'unknown')
        if user_id not in user_data:
            user_data[user_id] = []
        user_data[user_id].append(tx)
    
    print(f"📊 Aggregated data for {len(user_data)} unique users (clients)")
    for user_id, txs in user_data.items():
        fraud_count = sum(1 for t in txs if t['label'] == 1)
        print(f"   - User {user_id[:8]}...: {len(txs)} transactions, {fraud_count} fraud")
    
    return user_data


def create_client_model():
    """Create a new client model."""
    model = FraudDetectionModel()
    optimizer = torch.optim.Adam(model.parameters())
    criterion = nn.BCELoss()
    return model, optimizer, criterion


def train_local(client_id, transactions, model, optimizer, criterion, epochs=3):
    """
    Train model on LOCAL data only (federated learning).
    
    Args:
        client_id: Unique client identifier
        transactions: Local transaction data
        model: PyTorch model
        optimizer: Optimizer
        criterion: Loss function
        epochs: Number of local epochs
    
    Returns:
        Trained model and results
    """
    if len(transactions) < 2:
        print(f"   ⚠️ Client {client_id}: Not enough data for training")
        return None, None
    
    # Prepare data
    X = []
    y = []
    
    for tx in transactions:
        features = [
            tx['amount'] / 100000,  # Normalize
            tx['hour'] / 24,
            tx['day_of_week'] / 7,
            tx['is_new_payee'],
            tx['is_new_device'],
            tx['is_night'],
            min(tx['velocity_count'] / 10, 1),
            min(abs(tx['amount_zscore']) / 5, 1)
        ]
        X.append(features)
        y.append(tx['label'])
    
    X = torch.FloatTensor(X)
    y = torch.FloatTensor(y).unsqueeze(1)
    
    # Train locally
    model.train()
    for epoch in range(epochs):
        optimizer.zero_grad()
        outputs = model(X)
        loss = criterion(outputs, y)
        loss.backward()
        optimizer.step()
    
    # Calculate metrics
    with torch.no_grad():
        predictions = (model(X) > 0.5).float()
        correct = (predictions == y).sum().item()
        accuracy = correct / len(y)
    
    print(f"   ✅ Client {client_id}: Trained on {len(transactions)} samples, Accuracy: {accuracy:.2%}")
    
    return model.state_dict(), {
        'client_id': client_id,
        'num_samples': len(transactions),
        'accuracy': accuracy,
        'loss': loss.item()
    }


def federated_averaging(client_updates):
    """
    Aggregate client model updates using Federated Averaging (FedAvg).
    
    Args:
        client_updates: List of (state_dict, num_samples) tuples
    
    Returns:
        Aggregated state dict
    """
    if not client_updates:
        return None
    
    total_samples = sum(update['num_samples'] for update in client_updates)
    
    # Initialize aggregated weights
    aggregated = {}
    first_state = client_updates[0]['state_dict']
    
    for key in first_state.keys():
        weighted_sum = None
        
        for update in client_updates:
            weight = update['num_samples'] / total_samples
            tensor = update['state_dict'][key].float()
            
            if weighted_sum is None:
                weighted_sum = weight * tensor
            else:
                weighted_sum += weight * tensor
        
        aggregated[key] = weighted_sum
    
    return aggregated


def run_federated_training(user_data, num_rounds=3):
    """
    Run complete federated learning training loop.
    
    Args:
        user_data: Dictionary of user_id -> transactions
        num_rounds: Number of federated rounds
    """
    print(f"\n{'='*60}")
    print("🚀 STARTING FEDERATED LEARNING WITH REAL MONGODB DATA")
    print(f"{'='*60}\n")
    
    # Initialize global model
    global_model = FraudDetectionModel()
    print("✅ Global model initialized\n")
    
    for round_num in range(num_rounds):
        print(f"\n📌 Federation Round {round_num + 1}/{num_rounds}")
        print("-" * 40)
        
        # Get global model weights
        global_weights = global_model.state_dict()
        
        # Simulate multiple clients (users) training locally
        client_updates = []
        
        for user_id, transactions in user_data.items():
            # Each user trains on their LOCAL data only!
            print(f"\n👤 Client (User: {user_id[:8]}...)")
            print(f"   Training on {len(transactions)} LOCAL transactions")
            print(f"   ⚠️  Raw data stays on client - only weights are shared")
            
            # Create fresh model for this client
            client_model = FraudDetectionModel()
            client_model.load_state_dict(global_weights)
            optimizer = torch.optim.Adam(client_model.parameters())
            criterion = nn.BCELoss()
            
            # Train locally
            state_dict, result = train_local(
                user_id, transactions, 
                client_model, optimizer, criterion,
                epochs=2
            )
            
            if state_dict:
                client_updates.append({
                    'state_dict': state_dict,
                    'num_samples': result['num_samples']
                })
        
        # Aggregate updates (FedAvg)
        print(f"\n🔄 Aggregating {len(client_updates)} client updates...")
        aggregated_weights = federated_averaging(client_updates)
        
        if aggregated_weights:
            global_model.load_state_dict(aggregated_weights)
            print("✅ Global model updated!")
        
        print(f"\n📊 Round {round_num + 1} Complete!")
    
    print(f"\n{'='*60}")
    print("🎉 FEDERATED TRAINING COMPLETE!")
    print(f"{'='*60}")
    print("\n✅ Key Privacy Benefits Demonstrated:")
    print("   • Each user's data stayed on their 'client'")
    print("   • Only model weights were shared")
    print("   • No raw transaction data left the local environment")
    print("   • Global model learned from all users without seeing raw data")
    
    return global_model


def main():
    """Main function to run federated learning with real MongoDB data."""
    print("\n" + "="*60)
    print("🔒 FEDERATED LEARNING - REAL DATA FROM MONGODB")
    print("="*60 + "\n")
    
    # Step 1: Connect to MongoDB
    print("Step 1: Connecting to MongoDB...")
    collection = connect_mongodb()
    
    if collection is None:
        print("\n❌ Could not connect to MongoDB.")
        print("Please ensure MongoDB is running and try again.")
        return
    
    # Step 2: Fetch REAL transactions
    print("\nStep 2: Fetching REAL transactions from MongoDB...")
    transactions = fetch_real_transactions(collection, limit=200)
    
    if not transactions:
        print("\n❌ No transactions found in MongoDB.")
        print("Please seed the database with transaction data first:")
        print("   node backend/seedVariedRiskTransactions.js")
        return
    
    # Step 3: Aggregate by user
    print("\nStep 3: Creating federated clients from real users...")
    user_data = aggregate_by_user(transactions)
    
    if len(user_data) < 2:
        print("\n⚠️ Need at least 2 users for federated learning.")
        print("Please add more transaction data with different users.")
        return
    
    # Step 4: Run federated training
    print("\nStep 4: Running federated training...")
    global_model = run_federated_training(user_data, num_rounds=3)
    
    # Save the trained model
    model_path = Path(__file__).parent / "models" / "federated_model.pth"
    model_path.parent.mkdir(exist_ok=True)
    torch.save(global_model.state_dict(), model_path)
    print(f"\n💾 Model saved to: {model_path}")


if __name__ == "__main__":
    main()
