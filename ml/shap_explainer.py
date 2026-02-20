"""
SHAP Explainer for UPI Fraud Detection

Provides explainable AI for ML models using SHAP values.
Shows why a transaction was flagged as fraudulent.
"""

import numpy as np
import pandas as pd
import json
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.config import MODELS_DIR


class SHAPExplainer:
    """SHAP-based explainer for fraud detection models."""
    
    def __init__(self, model_type='xgboost'):
        """
        Initialize SHAP explainer.
        
        Args:
            model_type: Type of model ('xgboost', 'autoencoder', 'lstm')
        """
        self.model_type = model_type
        self.explainer = None
        self.feature_names = None
        
    def explain_xgboost(self, model, features):
        """
        Explain XGBoost model prediction using SHAP.
        
        Args:
            model: Trained XGBoost model
            features: Feature values (dict or array)
            
        Returns:
            dict: SHAP values and explanations
        """
        try:
            import shap
            
            # Load or create background data
            if Path(MODELS_DIR / "training_background.npy").exists():
                background = np.load(MODELS_DIR / "training_background.npy")
            else:
                # Use a small sample as background
                background = None
            
            # Create explainer
            if hasattr(model, 'predict_proba'):
                self.explainer = shap.TreeExplainer(model)
            else:
                self.explainer = shap.Explainer(model)
                
            # Convert features to array
            if isinstance(features, dict):
                if self.feature_names:
                    X = np.array([[features.get(f, 0) for f in self.feature_names]])
                else:
                    X = np.array([list(features.values())])
            else:
                X = np.array([features])
                
            # Get SHAP values
            shap_values = self.explainer.shap_values(X)
            
            # Handle binary classification (take positive class)
            if isinstance(shap_values, list):
                shap_values = shap_values[1]  # Fraud class
                
            # Get feature contributions
            contributions = []
            if self.feature_names:
                for i, fname in enumerate(self.feature_names):
                    contributions.append({
                        'feature': fname,
                        'value': float(X[0, i]),
                        'contribution': float(shap_values[0, i])
                    })
            else:
                for i in range(len(shap_values[0])):
                    contributions.append({
                        'feature': f'feature_{i}',
                        'value': float(X[0, i]),
                        'contribution': float(shap_values[0, i])
                    })
            
            # Sort by absolute contribution
            contributions.sort(key=lambda x: abs(x['contribution']), reverse=True)
            
            # Get prediction
            base_value = float(self.explainer.expected_value)
            if isinstance(base_value, (list, np.ndarray)):
                base_value = base_value[1] if len(base_value) > 1 else base_value[0]
            
            final_prediction = base_value + sum(shap_values[0])
            
            return {
                'base_value': round(base_value, 4),
                'prediction': round(final_prediction, 4),
                'top_features': contributions[:5],
                'all_contributions': contributions,
                'explanation': self._generate_text_explanation(contributions[:5])
            }
            
        except ImportError:
            return self._fallback_explanation(features)
        except Exception as e:
            return self._fallback_explanation(features, error=str(e))
    
    def explain_autoencoder(self, model, features, reconstruction_error):
        """
        Explain autoencoder anomaly detection.
        
        Args:
            model: Trained autoencoder model
            features: Feature values
            reconstruction_error: MSE from autoencoder
            
        Returns:
            dict: Explanation of anomaly
        """
        # For autoencoder, we use feature-wise reconstruction error
        if isinstance(features, dict):
            X = np.array([list(features.values())])
        else:
            X = np.array([features])
            
        # Calculate per-feature contribution (simplified)
        # Features with high deviation contribute more to anomaly
        contributions = []
        for i, (fname, fval) in enumerate(features.items()) if isinstance(features, dict) else enumerate(range(len(features))):
            # Simplified contribution based on absolute value
            contribution = abs(fval) * reconstruction_error
            contributions.append({
                'feature': fname if isinstance(features, dict) else f'feature_{i}',
                'value': float(fval),
                'contribution': float(contribution)
            })
            
        contributions.sort(key=lambda x: x['contribution'], reverse=True)
        
        return {
            'reconstruction_error': round(reconstruction_error, 6),
            'top_features': contributions[:5],
            'explanation': self._generate_anomaly_explanation(contributions[:5])
        }
    
    def _generate_text_explanation(self, top_features):
        """Generate human-readable explanation."""
        if not top_features:
            return "Unable to generate explanation."
            
        explanations = []
        for feat in top_features[:3]:
            direction = "increased" if feat['contribution'] > 0 else "decreased"
            explanations.append(
                f"{feat['feature']}={feat['value']:.2f} {direction} fraud risk"
            )
            
        return " | ".join(explanations)
    
    def _generate_anomaly_explanation(self, top_features):
        """Generate explanation for anomaly detection."""
        if not top_features:
            return "Transaction differs from normal patterns."
            
        explanations = []
        for feat in top_features[:3]:
            explanations.append(
                f"Unusual {feat['feature']}: {feat['value']:.2f}"
            )
            
        return " | ".join(explanations)
    
    def _fallback_explanation(self, features, error=None):
        """Fallback explanation when SHAP is not available."""
        explanations = []
        
        if isinstance(features, dict):
            # Simple heuristic explanations
            if features.get('high_amount', 0) == 1:
                explanations.append("High transaction amount")
            if features.get('is_new_payee', 0) == 1:
                explanations.append("New recipient")
            if features.get('is_new_device', 0) == 1:
                explanations.append("New device used")
            if features.get('is_night', 0) == 1:
                explanations.append("Late night transaction")
            if features.get('velocity_count', 0) > 3:
                explanations.append("High transaction velocity")
                
        if not explanations:
            explanations = ["Multiple risk factors detected"]
            
        return {
            'explanation': " | ".join(explanations),
            'note': 'Simplified explanation (SHAP not available)' + (f': {error}' if error else '')
        }
    
    def get_global_importance(self, model, X):
        """
        Get global feature importance across dataset.
        
        Args:
            model: Trained model
            X: Feature matrix
            
        Returns:
            dict: Global feature importance
        """
        try:
            import shap
            
            if self.model_type == 'xgboost':
                explainer = shap.TreeExplainer(model)
                shap_values = explainer.shap_values(X)
                
                if isinstance(shap_values, list):
                    shap_values = shap_values[1]
                    
                # Mean absolute SHAP values
                importance = np.mean(np.abs(shap_values), axis=0)
                
                feature_importance = []
                for i, fname in enumerate(self.feature_names or [f'feature_{i}' for i in range(len(importance))]):
                    feature_importance.append({
                        'feature': fname,
                        'importance': float(importance[i])
                    })
                    
                feature_importance.sort(key=lambda x: x['importance'], reverse=True)
                
                return {
                    'global_importance': feature_importance,
                    'top_10': feature_importance[:10]
                }
        except:
            pass
            
        return {'note': 'Global importance not available'}


def create_explainer(model_type='xgboost'):
    """Factory function to create explainer."""
    return SHAPExplainer(model_type=model_type)


if __name__ == "__main__":
    # Test
    explainer = create_explainer('xgboost')
    print("SHAP Explainer initialized")
    print(f"Model type: {explainer.model_type}")
