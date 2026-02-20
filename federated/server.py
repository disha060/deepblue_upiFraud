"""
Federated Learning Server for UPI Fraud Detection

PyTorch-based server for aggregating model updates from clients.
Performs federated averaging to create global model.
"""

import numpy as np
import torch
import torch.nn as nn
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


class FederatedServer:
    """PyTorch-based server for federated fraud detection training."""
    
    def __init__(self):
        self.global_model = None
        self.client_updates = []
        self.rounds = 0
        self.total_clients = 0
        
    def initialize_model(self):
        """Initialize global model."""
        self.global_model = FraudDetectionModel()
        print("Global model initialized (PyTorch)")
        
    def get_model_weights(self):
        """Get current global model weights."""
        if self.global_model is None:
            self.initialize_model()
        return self.global_model.state_dict()
    
    def receive_client_update(self, client_id, state_dict, num_samples):
        """Receive model update from a client."""
        self.client_updates.append({
            'client_id': client_id,
            'state_dict': state_dict,
            'num_samples': num_samples
        })
        print(f"Received update from client {client_id} ({num_samples} samples)")
        
    def federated_averaging(self):
        """Perform federated averaging of client updates."""
        if not self.client_updates:
            print("No client updates to aggregate")
            return self.get_model_weights()
            
        total_samples = sum(update['num_samples'] for update in self.client_updates)
        
        # Initialize averaged state dict
        averaged_state_dict = {}
        
        for key in self.client_updates[0]['state_dict'].keys():
            weighted_sum = None
            
            for update in self.client_updates:
                weight = update['num_samples'] / total_samples
                tensor = update['state_dict'][key].float()
                
                if weighted_sum is None:
                    weighted_sum = weight * tensor
                else:
                    weighted_sum += weight * tensor
            
            averaged_state_dict[key] = weighted_sum
            
        self.rounds += 1
        print(f"Federated averaging complete - Round {self.rounds}")
        self.client_updates = []
        
        return averaged_state_dict
    
    def broadcast_global_model(self):
        """Broadcast global model to all clients."""
        weights = self.get_model_weights()
        print(f"Broadcasting global model to clients (round {self.rounds})")
        return weights
    
    def evaluate_global_model(self, test_data):
        """Evaluate global model on test data."""
        if self.global_model is None:
            return {'error': 'Model not initialized'}
            
        X_test = []
        y_test = []
        
        for tx in test_data:
            features = [
                tx.get('amount', 0), tx.get('hour', 12), tx.get('day_of_week', 0),
                tx.get('is_new_payee', 0), tx.get('is_new_device', 0), tx.get('is_night', 0),
                tx.get('velocity_count', 0), tx.get('amount_zscore', 0),
            ]
            X_test.append(features)
            y_test.append(tx.get('label', 0))
            
        X_test = torch.FloatTensor(X_test)
        y_test = torch.FloatTensor(y_test)
        
        self.global_model.eval()
        with torch.no_grad():
            predictions = self.global_model(X_test).squeeze()
            loss_fn = nn.BCELoss()
            loss = loss_fn(predictions, y_test).item()
            correct = ((predictions > 0.5).float() == y_test).sum().item()
            accuracy = correct / len(y_test) if len(y_test) > 0 else 0
        
        return {
            'round': self.rounds,
            'test_loss': float(loss),
            'test_accuracy': float(accuracy),
            'num_test_samples': len(test_data)
        }
    
    def train_round(self, clients, local_epochs=1):
        """Perform one round of federated training."""
        print(f"\n{'='*50}\nStarting Federated Training Round {self.rounds + 1}\n{'='*50}")
        
        global_weights = self.broadcast_global_model()
        
        for client in clients:
            client.set_model_weights(global_weights)
            result = client.train_local(epochs=local_epochs)
            self.receive_client_update(result['client_id'], result['state_dict'], result['num_samples'])
        
        aggregated_weights = self.federated_averaging()
        self.global_model.load_state_dict(aggregated_weights)
        
        return {'round': self.rounds, 'num_clients': len(clients), 'status': 'complete'}


def create_server():
    """Factory function to create federated server."""
    return FederatedServer()


if __name__ == "__main__":
    server = create_server()
    server.initialize_model()
    print("Federated server initialized (PyTorch version)")
