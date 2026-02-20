"""
LSTM Model for UPI Fraud Detection

Trains LSTM to detect suspicious transaction sequences.
Detects patterns like: Login → New Payee → Small Test → Large Transfer

Supports both TensorFlow/Keras and PyTorch.
"""

import numpy as np
import pandas as pd
import json
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import joblib
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import MODELS_DIR, DATA_DIR, MODEL_SETTINGS

# Try to import TensorFlow
try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers, Sequential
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


class FraudDetectionLSTM:
    """LSTM for sequence-based fraud detection."""
    
    def __init__(self):
        self.model = None
        self.scaler = None
        self.sequence_length = 10
        self.n_features = 19
        self.model_path = MODELS_DIR / "lstm_model.keras"
        self.pytorch_path = MODELS_DIR / "lstm_model.pth"
        self.scaler_path = MODELS_DIR / "lstm_scaler.pkl"
        self.config_path = MODELS_DIR / "lstm_config.json"
        self.use_pytorch = False
        
    def build_model(self):
        """Build LSTM model using Keras."""
        model = Sequential([
            layers.LSTM(64, return_sequences=True, input_shape=(self.sequence_length, self.n_features)),
            layers.Dropout(0.2),
            layers.LSTM(32),
            layers.Dropout(0.2),
            layers.Dense(16, activation='relu'),
            layers.Dense(1, activation='sigmoid')
        ])
        
        model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=0.001),
            loss='binary_crossentropy',
            metrics=['accuracy']
        )
        
        return model
    
    def create_sequences(self, X, y=None, sequence_length=10):
        """Create sequences from transaction data."""
        sequences = []
        labels = []
        
        for i in range(len(X) - sequence_length + 1):
            seq = X[i:i + sequence_length]
            sequences.append(seq)
            
            if y is not None:
                labels.append(y[i + sequence_length - 1])
                
        if y is not None:
            return np.array(sequences), np.array(labels)
        return np.array(sequences)
    
    def train(self, X, y, sequence_length=10, epochs=30, batch_size=128):
        """Train LSTM model."""
        print("=" * 60)
        print("Training LSTM Fraud Detection Model")
        print("=" * 60)
        
        self.sequence_length = sequence_length
        
        print("\n[1] Scaling features...")
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X)
        
        print("\n[2] Creating sequences...")
        X_seq, y_seq = self.create_sequences(X_scaled, y, sequence_length)
        print(f"    Sequences: {len(X_seq)}, Shape: {X_seq.shape}")
        
        self.n_features = X_seq.shape[2]
        
        print("\n[3] Splitting data...")
        X_train, X_test, y_train, y_test = train_test_split(
            X_seq, y_seq, test_size=0.2, random_state=42, stratify=y_seq
        )
        print(f"    Train: {len(X_train)}, Test: {len(X_test)}")
        
        print("\n[4] Building model...")
        self.model = self.build_model()
        self.model.summary()
        
        print("\n[5] Training...")
        early_stop = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=5,
            restore_best_weights=True
        )
        
        history = self.model.fit(
            X_train, y_train,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=0.2,
            callbacks=[early_stop],
            verbose=1
        )
        
        print("\n[6] Evaluating...")
        y_pred = (self.model.predict(X_test, verbose=0) > 0.5).astype(int).flatten()
        
        results = {
            'test_accuracy': accuracy_score(y_test, y_pred),
            'test_precision': precision_score(y_test, y_pred, zero_division=0),
            'test_recall': recall_score(y_test, y_pred, zero_division=0),
            'test_f1': f1_score(y_test, y_pred, zero_division=0),
            'epochs_trained': len(history.history['loss'])
        }
        
        print(f"\n    Accuracy:  {results['test_accuracy']:.4f}")
        print(f"    Precision: {results['test_precision']:.4f}")
        print(f"    Recall:    {results['test_recall']:.4f}")
        print(f"    F1 Score:  {results['test_f1']:.4f}")
        
        self.save()
        
        print("\n" + "=" * 60)
        print("LSTM Training Complete!")
        print("=" * 60)
        
        return results
    
    def predict_sequence(self, sequence):
        """Predict fraud for a sequence of transactions."""
        if self.model is None:
            self.load()
            
        seq = np.array(sequence)
        if seq.shape[0] < self.sequence_length:
            pad = np.zeros((self.sequence_length - seq.shape[0], seq.shape[1]))
            seq = np.vstack([pad, seq])
            
        seq_scaled = self.scaler.transform(seq)
        seq_scaled = seq_scaled.reshape(1, self.sequence_length, self.n_features)
        
        if self.use_pytorch:
            seq_tensor = torch.FloatTensor(seq_scaled)
            with torch.no_grad():
                prob = float(self.model(seq_tensor).numpy()[0, 0])
        else:
            prob = float(self.model.predict(seq_scaled, verbose=0)[0, 0])
        
        risk_score = round(prob * 100, 2)
        
        return {
            'fraud_probability': float(round(prob, 4)),
            'risk_score': float(risk_score),
            'is_fraud': bool(prob > 0.5),
            'risk_level': self._get_risk_level(risk_score)
        }
    
    def predict_single(self, features, history_features):
        """Predict fraud using transaction and its history."""
        all_features = history_features[-self.sequence_length+1:] + [features]
        return self.predict_sequence(all_features)
    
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
                'sequence_length': self.sequence_length,
                'n_features': self.n_features,
                'model_type': 'lstm',
                'version': '1.0'
            }
            with open(self.config_path, 'w') as f:
                json.dump(config, f, indent=2)
            print(f"Config saved to {self.config_path}")
    
    def load(self):
        """Load model from disk - supports both TensorFlow and PyTorch"""
        # Try Keras first
        if self.model_path.exists():
            try:
                self.model = keras.models.load_model(str(self.model_path))
                print(f"✓ Keras LSTM loaded from {self.model_path}")
                
                self.scaler = joblib.load(self.scaler_path)
                print(f"✓ Scaler loaded from {self.scaler_path}")
                
                if self.config_path.exists():
                    with open(self.config_path, 'r') as f:
                        config = json.load(f)
                        self.sequence_length = config.get('sequence_length', 10)
                        self.n_features = config.get('n_features', 19)
                        
                self.use_pytorch = False
                return True
            except Exception as e:
                print(f"Failed to load Keras model: {e}")
        
        # Try PyTorch
        if self.pytorch_path.exists():
            try:
                if self.config_path.exists():
                    with open(self.config_path, 'r') as f:
                        config = json.load(f)
                        self.sequence_length = config.get('sequence_length', 10)
                        self.n_features = config.get('n_features', 19)
                
                class PyTorchLSTM(nn.Module):
                    def __init__(self, input_dim, hidden_dim=64, num_layers=2):
                        super().__init__()
                        self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers, 
                                           batch_first=True, dropout=0.2)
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
                
                # Load checkpoint - handle different formats
                checkpoint = torch.load(str(self.pytorch_path), map_location='cpu')
                
                # Check if it's a checkpoint dict with model_state_dict
                if isinstance(checkpoint, dict) and 'model_state_dict' in checkpoint:
                    state_dict = checkpoint['model_state_dict']
                else:
                    state_dict = checkpoint
                
                self.model = PyTorchLSTM(self.n_features)
                self.model.load_state_dict(state_dict)
                self.model.eval()
                print(f"✓ PyTorch LSTM loaded from {self.pytorch_path}")
                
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
    X = df[feature_cols].values
    y = df['label'].values
    
    print(f"Dataset: {len(X)} samples, {len(feature_cols)} features")
    
    model = FraudDetectionLSTM()
    results = model.train(X, y)
    
    return model, results


if __name__ == "__main__":
    model, results = train_from_csv()
    
    print("\n" + "=" * 60)
    print("FINAL MODEL METRICS")
    print("=" * 60)
    for key, value in results.items():
        print(f"{key}: {value}")
