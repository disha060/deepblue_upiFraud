"""
Federated Learning Client for UPI Fraud Detection

PyTorch-based client for privacy-preserving model training.
Keeps user data on device and only shares model updates.
"""

import torch
import torch.nn as nn
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FraudDetectionModel(nn.Module):
    """Simple neural network for fraud detection."""
    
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


class FederatedClient:
    """PyTorch-based client for federated fraud detection training."""
    
    def __init__(self, client_id):
        self.client_id = client_id
        self.local_data = []
        self.model = None
        self.optimizer = None
        self.criterion = None
        
    def load_local_data(self, transactions):
        """
        Load local transaction data.
        
        Args:
            transactions: List of local transactions
        """
        self.local_data = transactions
        print(f"Client {self.client_id}: Loaded {len(transactions)} local transactions")
        
    def preprocess_data(self):
        """
        Preprocess local data for training.
        
        Returns:
            tuple: (X, y) tensors
        """
        if not self.local_data:
            return None, None
            
        # Extract features and labels
        X = []
        y = []
        
        for tx in self.local_data:
            features = [
                tx.get('amount', 0),
                tx.get('hour', 12),
                tx.get('day_of_week', 0),
                tx.get('is_new_payee', 0),
                tx.get('is_new_device', 0),
                tx.get('is_night', 0),
                tx.get('velocity_count', 0),
                tx.get('amount_zscore', 0),
            ]
            X.append(features)
            y.append(tx.get('label', 0))
            
        X = torch.FloatTensor(X)
        y = torch.FloatTensor(y).unsqueeze(1)
        
        return X, y
    
    def get_model_weights(self):
        """Get current model weights."""
        if self.model is None:
            return None
        return self.model.state_dict()
    
    def set_model_weights(self, state_dict):
        """Set model weights from server."""
        if self.model is None:
            self._build_model()
        self.model.load_state_dict(state_dict)
        
    def _build_model(self):
        """Build local model."""
        self.model = FraudDetectionModel()
        self.optimizer = torch.optim.Adam(self.model.parameters())
        self.criterion = nn.BCELoss()
        
    def train_local(self, epochs=1):
        """
        Train model on local data.
        
        Args:
            epochs: Number of local epochs
            
        Returns:
            dict: Training results
        """
        if self.model is None:
            self._build_model()
            
        X, y = self.preprocess_data()
        if X is None:
            return {'error': 'No local data'}
            
        # Train locally
        self.model.train()
        for epoch in range(epochs):
            self.optimizer.zero_grad()
            outputs = self.model(X)
            loss = self.criterion(outputs, y)
            loss.backward()
            self.optimizer.step()
            
        # Calculate accuracy
        with torch.no_grad():
            predictions = (self.model(X) > 0.5).float()
            correct = (predictions == y).sum().item()
            accuracy = correct / len(y)
        
        # Get updated weights
        state_dict = self.model.state_dict()
        
        return {
            'client_id': self.client_id,
            'num_samples': len(self.local_data),
            'state_dict': state_dict,
            'loss': float(loss.item()),
            'accuracy': float(accuracy)
        }
    
    def evaluate(self, test_data):
        """
        Evaluate model on local test data.
        
        Args:
            test_data: List of test transactions
            
        Returns:
            dict: Evaluation metrics
        """
        if self.model is None:
            return {'error': 'Model not initialized'}
            
        X_test = []
        y_test = []
        
        for tx in test_data:
            features = [
                tx.get('amount', 0),
                tx.get('hour', 12),
                tx.get('day_of_week', 0),
                tx.get('is_new_payee', 0),
                tx.get('is_new_device', 0),
                tx.get('is_night', 0),
                tx.get('velocity_count', 0),
                tx.get('amount_zscore', 0),
            ]
            X_test.append(features)
            y_test.append(tx.get('label', 0))
            
        X_test = torch.FloatTensor(X_test)
        y_test = torch.FloatTensor(y_test).unsqueeze(1)
        
        self.model.eval()
        with torch.no_grad():
            predictions = self.model(X_test)
            loss = self.criterion(predictions, y_test).item()
            correct = ((predictions > 0.5).float() == y_test).sum().item()
            accuracy = correct / len(y_test)
        
        return {
            'client_id': self.client_id,
            'test_loss': float(loss),
            'test_accuracy': float(accuracy),
            'num_test_samples': len(test_data)
        }


def create_client(client_id):
    """Factory function to create federated client."""
    return FederatedClient(client_id)


if __name__ == "__main__":
    # Test
    client = create_client("test_client")
    print(f"Created client: {client.client_id}")
    
    # Simulate local data
    test_data = [
        {'amount': 1000, 'hour': 10, 'day_of_week': 1, 'is_new_payee': 0, 
         'is_new_device': 0, 'is_night': 0, 'velocity_count': 1, 'amount_zscore': 0.5, 'label': 0},
        {'amount': 50000, 'hour': 2, 'day_of_week': 3, 'is_new_payee': 1, 
         'is_new_device': 1, 'is_night': 1, 'velocity_count': 5, 'amount_zscore': 3.0, 'label': 1},
    ]
    
    client.load_local_data(test_data)
    print(f"Local data loaded: {len(client.local_data)} transactions")
    
    # Build model and test
    client._build_model()
    result = client.train_local(epochs=1)
    print(f"Training result: {result}")
