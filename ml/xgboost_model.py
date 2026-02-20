"""
XGBoost Model for UPI Fraud Detection

Trains and evaluates XGBoost classifier for fraud detection.
"""

import numpy as np
import pandas as pd
import joblib
import json
from pathlib import Path
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import (accuracy_score, precision_score, recall_score, 
                             f1_score, roc_auc_score, confusion_matrix,
                             classification_report)
import xgboost as xgb
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import MODELS_DIR, DATA_DIR, MODEL_SETTINGS, TRAINING_SETTINGS


class FraudDetectionXGBoost:
    """XGBoost classifier for fraud detection."""
    
    def __init__(self):
        self.model = None
        self.feature_names = None
        self.model_path = MODELS_DIR / "xgboost_fraud_model.json"
        self.config_path = MODELS_DIR / "xgboost_config.json"
        
    def train(self, X, y, test_size=None, use_cross_validation=True):
        """
        Train XGBoost model.
        
        Args:
            X: Feature matrix (DataFrame or array)
            y: Target labels
            test_size: Fraction for test split (if not using CV)
            use_cross_validation: Use cross-validation instead of holdout
            
        Returns:
            dict: Training metrics
        """
        print("=" * 60)
        print("Training XGBoost Fraud Detection Model")
        print("=" * 60)
        
        # Convert to DataFrame if needed
        if isinstance(X, pd.DataFrame):
            self.feature_names = X.columns.tolist()
            X = X.values
        else:
            self.feature_names = [f"feature_{i}" for i in range(X.shape[1])]
            
        # Get model settings
        settings = MODEL_SETTINGS.get('xgboost', {})
        
        # Initialize model
        self.model = xgb.XGBClassifier(
            n_estimators=settings.get('n_estimators', 100),
            max_depth=settings.get('max_depth', 6),
            learning_rate=settings.get('learning_rate', 0.1),
            objective=settings.get('objective', 'binary:logistic'),
            eval_metric=settings.get('eval_metric', 'auc'),
            random_state=settings.get('random_state', 42),
            use_label_encoder=False,
            verbosity=1
        )
        
        # Training results
        results = {}
        
        if use_cross_validation:
            print("\n[1] Performing 5-fold Cross Validation...")
            cv_scores = cross_val_score(self.model, X, y, cv=5, scoring='f1')
            results['cv_f1_mean'] = float(np.mean(cv_scores))
            results['cv_f1_std'] = float(np.std(cv_scores))
            print(f"    CV F1 Scores: {cv_scores}")
            print(f"    Mean F1: {results['cv_f1_mean']:.4f} (+/- {results['cv_f1_std']:.4f})")
            
            # Train on full data
            print("\n[2] Training on full dataset...")
            self.model.fit(X, y)
            
            # Get training predictions
            y_pred = self.model.predict(X)
            y_pred_proba = self.model.predict_proba(X)[:, 1]
            
        else:
            # Use train/test split
            if test_size is None:
                test_size = TRAINING_SETTINGS.get('test_size', 0.2)
                
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=test_size, 
                random_state=TRAINING_SETTINGS.get('random_state', 42),
                stratify=y
            )
            
            print(f"\n[1] Train/Test Split: {len(X_train)} / {len(X_test)}")
            
            # Train
            print("\n[2] Training model...")
            self.model.fit(X_train, y_train)
            
            # Evaluate
            y_pred = self.model.predict(X_test)
            y_pred_proba = self.model.predict_proba(X_test)[:, 1]
            
            results['test_accuracy'] = accuracy_score(y_test, y_pred)
            results['test_precision'] = precision_score(y_test, y_pred, zero_division=0)
            results['test_recall'] = recall_score(y_test, y_pred, zero_division=0)
            results['test_f1'] = f1_score(y_test, y_pred, zero_division=0)
            results['test_auc'] = roc_auc_score(y_test, y_pred_proba)
            
            print(f"\n[3] Test Results:")
            print(f"    Accuracy:  {results['test_accuracy']:.4f}")
            print(f"    Precision: {results['test_precision']:.4f}")
            print(f"    Recall:    {results['test_recall']:.4f}")
            print(f"    F1 Score:  {results['test_f1']:.4f}")
            print(f"    AUC:       {results['test_auc']:.4f}")
            
            # Confusion matrix
            cm = confusion_matrix(y_test, y_pred)
            print(f"\n    Confusion Matrix:")
            print(f"    TN={cm[0,0]}, FP={cm[0,1]}")
            print(f"    FN={cm[1,0]}, TP={cm[1,1]}")
        
        # Feature importance
        if hasattr(self.model, 'feature_importances_'):
            importance = self.model.feature_importances_
            feature_importance = dict(zip(self.feature_names, importance.tolist()))
            results['feature_importance'] = feature_importance
            
            # Top 5 features
            sorted_importance = sorted(feature_importance.items(), 
                                       key=lambda x: x[1], reverse=True)
            results['top_features'] = sorted_importance[:5]
            
            print(f"\n[4] Top 5 Important Features:")
            for feat, imp in results['top_features']:
                print(f"    {feat}: {imp:.4f}")
        
        # Save model
        self.save()
        
        print("\n" + "=" * 60)
        print("XGBoost Training Complete!")
        print("=" * 60)
        
        return results
    
    def predict(self, X):
        """
        Predict fraud probability.
        
        Args:
            X: Feature matrix
            
        Returns:
            dict: Predictions with probabilities
        """
        if self.model is None:
            self.load()
            
        if isinstance(X, pd.DataFrame):
            X = X.values
            
        # Get predictions
        predictions = self.model.predict(X)
        probabilities = self.model.predict_proba(X)[:, 1]
        
        # Convert to risk scores (0-100)
        risk_scores = (probabilities * 100).round(2)
        
        return {
            'predictions': predictions.tolist(),
            'probabilities': probabilities.tolist(),
            'risk_scores': risk_scores.tolist()
        }
    
    def predict_single(self, features):
        """
        Predict fraud for a single transaction.
        
        Args:
            features: dict or list of features
            
        Returns:
            dict: Prediction result
        """
        if self.model is None:
            self.load()
            
        # Convert to array
        if isinstance(features, dict):
            if self.feature_names:
                X = np.array([[features.get(f, 0) for f in self.feature_names]])
            else:
                X = np.array([list(features.values())])
        else:
            X = np.array([features])
            
    # Predict - convert to Python float to avoid JSON serialization issues
        prob = float(self.model.predict_proba(X)[0, 1])
        risk_score = round(prob * 100, 2)

        return {
            'is_fraud': bool(prob > 0.5),
            'fraud_probability': float(round(prob, 4)),
            'risk_score': float(risk_score),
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
        if self.model is not None:
            self.model.save_model(str(self.model_path))
            print(f"Model saved to {self.model_path}")
            
            # Save config
            config = {
                'feature_names': self.feature_names,
                'model_type': 'xgboost',
                'version': '1.0'
            }
            with open(self.config_path, 'w') as f:
                json.dump(config, f, indent=2)
            print(f"Config saved to {self.config_path}")
    
    def load(self):
        """Load model from disk."""
        if self.model_path.exists():
            self.model = xgb.XGBClassifier()
            self.model.load_model(str(self.model_path))
            print(f"Model loaded from {self.model_path}")
            
            # Load config
            if self.config_path.exists():
                with open(self.config_path, 'r') as f:
                    config = json.load(f)
                    self.feature_names = config.get('feature_names', [])
                    
            return True
        return False


def train_from_csv(csv_path=None):
    """Train model from CSV file."""
    if csv_path is None:
        csv_path = DATA_DIR / "training_features.csv"
        
    print(f"Loading data from {csv_path}...")
    df = pd.read_csv(csv_path)
    
    # Separate features and target
    feature_cols = [c for c in df.columns if c not in ['label', 'transaction_id']]
    X = df[feature_cols]
    y = df['label']
    
    print(f"Dataset: {len(X)} samples, {len(feature_cols)} features")
    print(f"Class distribution: {dict(y.value_counts())}")
    
    # Train
    model = FraudDetectionXGBoost()
    results = model.train(X, y)
    
    return model, results


if __name__ == "__main__":
    # Train from CSV
    model, results = train_from_csv()
    
    # Print final metrics
    print("\n" + "=" * 60)
    print("FINAL MODEL METRICS")
    print("=" * 60)
    for key, value in results.items():
        if key != 'feature_importance':
            print(f"{key}: {value}")
