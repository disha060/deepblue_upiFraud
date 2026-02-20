"""
Autoencoder Model for UPI Fraud Detection

Trains an autoencoder on normal transactions to detect anomalies.
High reconstruction error = potential fraud.

Uses TensorFlow if available, falls back to PyTorch if available.
"""

import numpy as np
import pandas as pd
import json
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import IsolationForest
import joblib
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import MODELS_DIR, DATA_DIR, MODEL_SETTINGS

# Try to import TensorFlow
try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers, Model
    TENSORFLOW_AVAILABLE = True
except ImportError:
    print("Warning: TensorFlow not available")
    TENSORFLOW_AVAILABLE = False

# Try to import PyTorch
try:
    import torch
    import torch.nn as nn
    PYTORCH_AVAILABLE = True
except ImportError:
    print("Warning: PyTorch not available")
    PYTORCH_AVAILABLE = False


class FraudDetectionAutoencoder:
    """Autoencoder for anomaly detection in UPI transactions."""
    
    def __init__(self):
        self.model = None
        self.scaler = None
        self.feature_names = None
        self.threshold = None
        self.model_path = MODELS_DIR / "autoencoder_model.keras"
        self.pytorch_path = MODELS_DIR / "autoencoder_model.pth"
        self.scaler_path = MODELS_DIR / "autoencoder_scaler.pkl"
        self.config_path = MODELS_DIR / "autoencoder_config.json"
        self.use_pytorch = False
        self.input_dim = 15
        
    def build_model(self, input_dim, encoding_dim=32):
        """Build autoencoder model using Keras."""
        encoder_input = keras.Input(shape=(input_dim,))
        x = layers.Dense(64, activation='relu')(encoder_input)
        x = layers.Dense(32, activation='relu')(x)
        encoded = layers.Dense(encoding_dim, activation='relu')(x)
        
        x = layers.Dense(32, activation='relu')(encoded)
        x = layers.Dense(64, activation='relu')(x)
        decoded = layers.Dense(input_dim, activation='linear')(x)
        
        autoencoder = Model(encoder_input, decoded)
        autoencoder.compile(
            optimizer=keras.optimizers.Adam(learning_rate=0.001),
            loss='mse'
        )
        
        return autoencoder
    
    def train(self, X, y=None, epochs=50, batch_size=256, validation_split=0.2):
        """Train autoencoder on normal transactions."""
        print("=" * 60)
        print("Training Autoencoder for Anomaly Detection")
        print("=" * 60)
        
        if isinstance(X, pd.DataFrame):
            self.feature_names = X.columns.tolist()
            X = X.values
        else:
            self.feature_names = [f"feature_{i}" for i in range(X.shape[1])]
        
        self.input_dim = X.shape[1]
        
        if y is not None:
            print("\n[1] Filtering normal transactions for training...")
            normal_mask = y == 0
            X_normal = X[normal_mask]
            print(f"    Using {len(X_normal)} normal transactions")
        else:
            X_normal = X
            
        print("\n[2] Scaling features...")
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X_normal)
        
        print("\n[3] Building model...")
        input_dim = X_scaled.shape[1]
        settings = MODEL_SETTINGS.get('autoencoder', {})
        encoding_dim = settings.get('encoding_dim', 32)
        
        self.model = self.build_model(input_dim, encoding_dim)
        print(f"    Input dim: {input_dim}, Encoding dim: {encoding_dim}")
        
        print("\n[4] Training...")
        early_stop = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=5,
            restore_best_weights=True
        )
        
        history = self.model.fit(
            X_scaled, X_scaled,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=validation_split,
            callbacks=[early_stop],
            verbose=1
        )
        
        print("\n[5] Calculating threshold...")
        X_pred = self.model.predict(X_scaled, verbose=0)
        mse = np.mean(np.power(X_scaled - X_pred, 2), axis=1)
        
        self.threshold = float(np.mean(mse) + 2 * np.std(mse))
        print(f"    Threshold (mean + 2*std): {self.threshold:.6f}")
        
        results = {
            'threshold': self.threshold,
            'train_mse_mean': float(np.mean(mse)),
            'train_mse_std': float(np.std(mse)),
            'epochs_trained': len(history.history['loss'])
        }
        
        self.save()
        
        print("\n" + "=" * 60)
        print("Autoencoder Training Complete!")
        print("=" * 60)
        
        return results
    
    def predict(self, X):
        """Predict anomaly scores."""
        if self.model is None:
            self.load()
            
        X_scaled = self.scaler.transform(X)
        
        if self.use_pytorch:
            X_tensor = torch.FloatTensor(X_scaled)
            with torch.no_grad():
                X_pred = self.model(X_tensor).numpy()
            mse = np.mean(np.power(X_scaled - X_pred, 2), axis=1)
        else:
            X_pred = self.model.predict(X_scaled, verbose=0)
            mse = np.mean(np.power(X_scaled - X_pred, 2), axis=1)
        
        max_mse = self.threshold * 3
        risk_scores = np.clip(mse / max_mse * 100, 0, 100)
        
        return {
            'reconstruction_errors': mse.tolist(),
            'risk_scores': risk_scores.round(2).tolist(),
            'is_anomaly': (mse > self.threshold).tolist()
        }
    
    def predict_single(self, features):
        """Predict anomaly for a single transaction."""
        if self.model is None:
            self.load()
            
        if isinstance(features, dict):
            if self.feature_names:
                X = np.array([[features.get(f, 0) for f in self.feature_names]])
            else:
                X = np.array([list(features.values())])
        else:
            X = np.array([features])
            
        X_scaled = self.scaler.transform(X)
        
        if self.use_pytorch:
            X_tensor = torch.FloatTensor(X_scaled)
            with torch.no_grad():
                X_pred = self.model(X_tensor).numpy()
            mse = float(np.mean(np.power(X_scaled - X_pred, 2)))
        else:
            X_pred = self.model.predict(X_scaled, verbose=0)
            mse = float(np.mean(np.power(X_scaled - X_pred, 2)))
        
        threshold = float(self.threshold)
        risk_score = min(100, round(mse / threshold * 50, 2))
        
        return {
            'reconstruction_error': float(round(mse, 6)),
            'threshold': threshold,
            'risk_score': float(risk_score),
            'is_anomaly': bool(mse > threshold),
            'risk_level': self._get_risk_level(risk_score)
        }
    
    def _get_risk_level(self, score):
        """Get risk level from score."""
        if score >= 80:
            return 'CRITICAL'
        elif score >= 60:
            return 'HIGH'
        elif score >= 40:
            return 'MEDIUM'
        elif score >= 20:
            return 'LOW'
        else:
            return 'MINIMAL'
    
    def save(self):
        """Save model to disk."""
        if self.model is not None and not self.use_pytorch:
            self.model.save(str(self.model_path))
            print(f"Model saved to {self.model_path}")
            
            joblib.dump(self.scaler, self.scaler_path)
            print(f"Scaler saved to {self.scaler_path}")
            
            config = {
                'feature_names': self.feature_names,
                'threshold': self.threshold,
                'model_type': 'autoencoder',
                'version': '1.0',
                'input_dim': self.input_dim
            }
            with open(self.config_path, 'w') as f:
                json.dump(config, f, indent=2)
            print(f"Config saved to {self.config_path}")
    
    def load(self):
        """Load model from disk - supports both TensorFlow (.keras) and PyTorch (.pth)"""
        # First try Keras format
        if self.model_path.exists():
            try:
                self.model = keras.models.load_model(str(self.model_path))
                print(f"✓ Keras Model loaded from {self.model_path}")
                
                self.scaler = joblib.load(self.scaler_path)
                print(f"✓ Scaler loaded from {self.scaler_path}")
                
                if self.config_path.exists():
                    with open(self.config_path, 'r') as f:
                        config = json.load(f)
                        self.feature_names = config.get('feature_names', [])
                        self.threshold = config.get('threshold', 0.1)
                        self.input_dim = config.get('input_dim', 15)
                        
                self.use_pytorch = False
                return True
            except Exception as e:
                print(f"Failed to load Keras model: {e}")
        
        # Try PyTorch format
        if self.pytorch_path.exists():
            try:
                # Load config first
                if self.config_path.exists():
                    with open(self.config_path, 'r') as f:
                        config = json.load(f)
                        self.feature_names = config.get('feature_names', [])
                        self.threshold = config.get('threshold', 0.1)
                        self.input_dim = config.get('input_dim', 15)
                
                class PyTorchAutoencoder(nn.Module):
                    def __init__(self, input_dim, encoding_dim=32):
                        super().__init__()
                        self.encoder = nn.Sequential(
                            nn.Linear(input_dim, 64),
                            nn.ReLU(),
                            nn.Linear(64, 32),
                            nn.ReLU(),
                            nn.Linear(32, encoding_dim),
                            nn.ReLU()
                        )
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
                
                # Load checkpoint - handle different formats
                checkpoint = torch.load(str(self.pytorch_path), map_location='cpu')
                
                # Check if it's a checkpoint dict with model_state_dict
                if isinstance(checkpoint, dict) and 'model_state_dict' in checkpoint:
                    state_dict = checkpoint['model_state_dict']
                    # Also load input_dim from checkpoint if available
                    if 'input_dim' in checkpoint:
                        self.input_dim = checkpoint['input_dim']
                else:
                    state_dict = checkpoint
                
                self.model = PyTorchAutoencoder(self.input_dim, 32)
                self.model.load_state_dict(state_dict)
                self.model.eval()
                print(f"✓ PyTorch Autoencoder loaded from {self.pytorch_path}")
                
                self.scaler = joblib.load(self.scaler_path)
                print(f"✓ Scaler loaded from {self.scaler_path}")
                
                self.use_pytorch = True
                return True
            except Exception as e:
                print(f"Failed to load PyTorch model: {e}")
        
        return False


def train_from_csv(csv_path=None):
    """Train model from CSV file."""
    if csv_path is None:
        csv_path = DATA_DIR / "training_features.csv"
        
    print(f"Loading data from {csv_path}...")
    df = pd.read_csv(csv_path)
    
    feature_cols = [c for c in df.columns if c not in ['label', 'transaction_id']]
    X = df[feature_cols]
    y = df['label']
    
    print(f"Dataset: {len(X)} samples, {len(feature_cols)} features")
    
    model = FraudDetectionAutoencoder()
    results = model.train(X, y)
    
    return model, results


if __name__ == "__main__":
    model, results = train_from_csv()
    
    print("\n" + "=" * 60)
    print("FINAL MODEL METRICS")
    print("=" * 60)
    for key, value in results.items():
        print(f"{key}: {value}")
