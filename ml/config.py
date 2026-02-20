"""
ML Configuration Settings for UPI Fraud. Detection
"""
import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
API_DIR = BASE_DIR / "api"

# Create directories if they don't exist
MODELS_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
API_DIR.mkdir(exist_ok=True)

# Model settings
MODEL_SETTINGS = {
    "xgboost": {
        "n_estimators": 100,
        "max_depth": 6,
        "learning_rate": 0.1,
        "objective": "binary:logistic",
        "eval_metric": "auc",
        "random_state": 42
    },
    "autoencoder": {
        "encoding_dim": 32,
        "epochs": 50,
        "batch_size": 256,
        "learning_rate": 0.001
    },
    "lstm": {
        "sequence_length": 10,
        "embedding_dim": 64,
        "lstm_units": 64,
        "epochs": 30,
        "batch_size": 128,
        "learning_rate": 0.001
    }
}

# Feature settings
FEATURE_SETTINGS = {
    "amount_zscore_threshold": 3.0,
    "time_deviation_threshold": 4.0,
    "velocity_window_minutes": 30,
    "normalization_method": "standard"  # or "minmax"
}

# Scoring weights (for hybrid scoring)
SCORING_WEIGHTS = {
    "rule_based": 0.4,
    "xgboost": 0.3,
    "deep_learning": 0.3
}

# Decision thresholds
DECISION_THRESHOLDS = {
    "approve": (0, 20),
    "warn": (21, 40),
    "warn_otp": (41, 60),
    "delay": (61, 80),
    "block": (81, 100)
}

# MongoDB connection (for extracting existing data)
# User's MongoDB Atlas connection string
MONGODB_SETTINGS = {
    "uri": os.getenv("MONGODB_URI", "mongodb+srv://disha:abcd1234@cluster0.4fhftgq.mongodb.net/UpiFraudDeepBlue"),
    "database": "UpiFraudDeepBlue",
    "collection": "transactions"
}

# API settings
API_SETTINGS = {
    "host": "0.0.0.0",
    "port": 5001,
    "debug": False
}

# Training settings
TRAINING_SETTINGS = {
    "test_size": 0.2,
    "validation_size": 0.1,
    "random_state": 42,
    "early_stopping_patience": 5
}

# Federated Learning settings
FEDERATED_SETTINGS = {
    "clients_per_round": 10,
    "rounds": 100,
    "client_epochs": 1,
    "server_learning_rate": 1.0
}

print(f"ML Configuration loaded from {BASE_DIR}")
print(f"Models directory: {MODELS_DIR}")
print(f"Data directory: {DATA_DIR}")
