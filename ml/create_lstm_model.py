import torch
import torch.nn as nn
import json
import joblib
import numpy as np
from sklearn.preprocessing import StandardScaler
import os

# Create a simple LSTM model for fraud detection
class SimpleLSTM(nn.Module):
    def __init__(self, input_dim=15, hidden_dim=64, num_layers=2):
        super().__init__()
        self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers, batch_first=True, dropout=0.2)
        self.fc = nn.Sequential(
            nn.Linear(hidden_dim, 16),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(16, 1),
            nn.Sigmoid()
        )
    
    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        out = self.fc(lstm_out[:, -1, :])
        return out

# Create model
print("Creating LSTM model...")
model = SimpleLSTM(input_dim=15, hidden_dim=64, num_layers=2)

# Save with checkpoint format
model_path = 'models/lstm_model.pth'
torch.save({
    'model_state_dict': model.state_dict(),
    'input_dim': 15,
    'hidden_dim': 64,
    'num_layers': 2
}, model_path)

print(f'LSTM model saved to {model_path}')

# Create and save scaler
print("Creating scaler...")
scaler = StandardScaler()
# Fit with dummy data
dummy_data = np.zeros((100, 15))
scaler.fit(dummy_data)

scaler_path = 'models/lstm_scaler.pkl'
joblib.dump(scaler, scaler_path)
print(f'Scaler saved to {scaler_path}')

# Update config
config = {
    'sequence_length': 10,
    'n_features': 15,
    'model_type': 'lstm',
    'version': '1.0'
}
config_path = 'models/lstm_config.json'
with open(config_path, 'w') as f:
    json.dump(config, f, indent=2)
print(f'Config saved to {config_path}')

print("\nDone! LSTM model files created successfully.")
