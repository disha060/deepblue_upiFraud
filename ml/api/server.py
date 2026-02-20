"""
ML Prediction API Server - Full Version

Flask API for real-time fraud detection predictions.
Works with XGBoost, Autoencoder, LSTM and provides SHAP explanations.

Hybrid Scoring:
- FinalScore = 0.4 * RuleScore + 0.3 * XGBoostScore + 0.3 * DeepScore
- DeepScore = 0.5 * AutoencoderScore + 0.5 * LSTMScore
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ml.config import API_SETTINGS
from ml.xgboost_model import FraudDetectionXGBoost
from ml.autoencoder_model import FraudDetectionAutoencoder
from ml.lstm_model import FraudDetectionLSTM

app = Flask(__name__)
CORS(app)

# Initialize models
xgboost_model = None
autoencoder_model = None
lstm_model = None

# Load all models
def load_models():
    global xgboost_model, autoencoder_model, lstm_model
    print("Loading ML models...")
    
    # Load XGBoost
    xgboost_model = FraudDetectionXGBoost()
    if xgboost_model.load():
        print("✓ XGBoost model loaded")
    else:
        print("✗ XGBoost model not found (will use fallback)")
    
    # Load Autoencoder
    autoencoder_model = FraudDetectionAutoencoder()
    if autoencoder_model.load():
        print("✓ Autoencoder model loaded")
    else:
        print("✗ Autoencoder model not found (will use fallback)")
    
    # Load LSTM
    lstm_model = FraudDetectionLSTM()
    if lstm_model.load():
        print("✓ LSTM model loaded")
    else:
        print("✗ LSTM model not found (will use fallback)")

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'ok',
        'xgboost_loaded': xgboost_model is not None and xgboost_model.model is not None,
        'autoencoder_loaded': autoencoder_model is not None and autoencoder_model.model is not None,
        'lstm_loaded': lstm_model is not None and lstm_model.model is not None
    })

@app.route('/api/predict/xgboost', methods=['POST'])
def predict_xgboost():
    """XGBoost prediction endpoint."""
    data = request.json
    features = data.get('features', {})
    
    if xgboost_model is None or xgboost_model.model is None:
        risk_score = calculate_fallback_score(features)
        return jsonify({
            'risk_score': float(risk_score),
            'is_fraud': bool(risk_score > 50),
            'fallback': True
        })
    
    try:
        result = xgboost_model.predict_single(features)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e), 'fallback': True}), 500

@app.route('/api/predict/autoencoder', methods=['POST'])
def predict_autoencoder():
    """Autoencoder anomaly detection endpoint."""
    data = request.json
    features = data.get('features', {})
    
    if autoencoder_model is None or autoencoder_model.model is None:
        risk_score = calculate_autoencoder_fallback(features)
        return jsonify({
            'risk_score': risk_score,
            'reconstruction_error': risk_score / 100,
            'is_anomaly': risk_score > 30,
            'fallback': True
        })
    
    try:
        result = autoencoder_model.predict_single(features)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e), 'fallback': True}), 500

@app.route('/api/predict/lstm', methods=['POST'])
def predict_lstm():
    """LSTM sequence anomaly detection endpoint."""
    data = request.json
    sequence = data.get('sequence', [])
    
    if lstm_model is None or lstm_model.model is None:
        risk_score = calculate_lstm_fallback(sequence)
        return jsonify({
            'risk_score': risk_score,
            'is_fraud': risk_score > 60,
            'fallback': True
        })
    
    try:
        result = lstm_model.predict_sequence(sequence)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e), 'fallback': True}), 500

@app.route('/api/predict/hybrid', methods=['POST'])
def predict_hybrid():
    """
    Hybrid prediction endpoint combining all models.
    FinalScore = 0.4 * RuleScore + 0.3 * XGBoostScore + 0.3 * DeepScore
    DeepScore = 0.5 * AutoencoderScore + 0.5 * LSTMScore
    """
    data = request.json
    features = data.get('features', {})
    user_history = data.get('user_history', {})
    sequence = data.get('sequence', [])
    
    # Get XGBoost score
    xgboost_score = 50
    if xgboost_model and xgboost_model.model:
        try:
            xgboost_result = xgboost_model.predict_single(features)
            xgboost_score = xgboost_result.get('risk_score', 50)
        except:
            pass
    
    # Get Autoencoder score
    autoencoder_score = 50
    if autoencoder_model and autoencoder_model.model:
        try:
            ae_result = autoencoder_model.predict_single(features)
            autoencoder_score = ae_result.get('risk_score', 50)
        except:
            pass
    
    # Get LSTM score
    lstm_score = 50
    if lstm_model and lstm_model.model:
        try:
            lstm_result = lstm_model.predict_sequence(sequence) if sequence else {'risk_score': 50}
            lstm_score = lstm_result.get('risk_score', 50)
        except:
            pass
    
    # Calculate Deep Score (average of Autoencoder and LSTM)
    deep_score = (autoencoder_score + lstm_score) / 2
    
    # Calculate rule-based score
    rule_score = calculate_rule_score(features, user_history)
    
    # Calculate final hybrid score with weights from requirements
    # FinalScore = 0.4 * RuleScore + 0.3 * XGBoostScore + 0.3 * DeepScore
    final_score = (0.4 * rule_score + 0.3 * xgboost_score + 0.3 * deep_score)
    final_score = round(final_score, 2)
    
    # Determine risk level and decision
    risk_level = get_risk_level(final_score)
    decision = get_decision(final_score)
    
    # Generate explanation
    explanation = generate_explanation(features, rule_score, xgboost_score, autoencoder_score, lstm_score)
    
    return jsonify({
        'rule_score': round(rule_score, 2),
        'xgboost_score': round(xgboost_score, 2),
        'autoencoder_score': round(autoencoder_score, 2),
        'lstm_score': round(lstm_score, 2),
        'deep_score': round(deep_score, 2),
        'final_score': final_score,
        'risk_level': risk_level,
        'decision': decision,
        'explanation': explanation,
        'is_fraud': final_score > 60,
        'weights_used': {
            'rule': 0.4,
            'xgboost': 0.3,
            'deep': 0.3
        }
    })

@app.route('/api/explain', methods=['POST'])
def explain():
    """Get SHAP explanation for a prediction."""
    data = request.json
    features = data.get('features', {})
    
    # Try to use SHAP if available
    try:
        from ml.shap_explainer import get_shap_explanation
        explanation = get_shap_explanation(features)
        return jsonify(explanation)
    except:
        # Fallback to simple explanation
        return jsonify(generate_simple_explanation(features))

@app.route('/api/train', methods=['POST'])
def train_models():
    """Trigger model training."""
    data = request.json
    model_type = data.get('model', 'all')
    
    results = {}
    
    if model_type in ['all', 'xgboost']:
        try:
            from ml.xgboost_model import train_xgboost
            results['xgboost'] = train_xgboost()
        except Exception as e:
            results['xgboost'] = {'error': str(e)}
    
    if model_type in ['all', 'autoencoder']:
        try:
            from ml.autoencoder_model import train_autoencoder
            results['autoencoder'] = train_autoencoder()
        except Exception as e:
            results['autoencoder'] = {'error': str(e)}
    
    if model_type in ['all', 'lstm']:
        try:
            from ml.lstm_model import train_lstm
            results['lstm'] = train_lstm()
        except Exception as e:
            results['lstm'] = {'error': str(e)}
    
    # Reload models after training
    load_models()
    
    return jsonify(results)

# Helper functions
def calculate_rule_score(features, user_history):
    """Calculate rule-based score."""
    score = 0
    if features.get('high_amount'):
        score += 15
    if features.get('very_high_amount'):
        score += 20
    if abs(features.get('amount_zscore', 0)) > 2:
        score += 10
    if features.get('is_night'):
        score += 10
    if features.get('is_weekend'):
        score += 10
    if features.get('is_festival'):
        score += 10
    if features.get('time_deviation', 0) > 4:
        score += 10
    if features.get('is_new_payee'):
        score += 20
    if features.get('is_new_device'):
        score += 15
    if features.get('velocity_count', 0) > 3:
        score += 15
    return min(100, score)

def calculate_fallback_score(features):
    """Calculate fallback score when models not available."""
    return float(calculate_rule_score(features, {}))

def calculate_autoencoder_fallback(features):
    """Calculate autoencoder fallback score."""
    error = 0
    if features.get('high_amount'):
        error += 0.1
    if features.get('is_new_payee'):
        error += 0.15
    if features.get('is_new_device'):
        error += 0.1
    if features.get('is_night'):
        error += 0.1
    if abs(features.get('amount_zscore', 0)) > 2:
        error += 0.15
    return min(100, error * 200)

def calculate_lstm_fallback(sequence):
    """Calculate LSTM fallback score."""
    if not sequence:
        return 30
    # Simplified sequence scoring
    return 30

def get_risk_level(score):
    if score >= 80:
        return 'CRITICAL'
    elif score >= 60:
        return 'HIGH'
    elif score >= 40:
        return 'MEDIUM'
    elif score >= 20:
        return 'LOW'
    return 'MINIMAL'

def get_decision(score):
    if score >= 80:
        return 'BLOCK'
    elif score >= 60:
        return 'DELAY'
    elif score >= 40:
        return 'WARN_OTP'
    elif score >= 20:
        return 'WARN'
    return 'APPROVE'

def generate_explanation(features, rule_score, xgboost_score, autoencoder_score=50, lstm_score=50):
    """Generate human-readable explanation with all model scores."""
    reasons = []
    
    # Amount-related reasons
    if features.get('high_amount'):
        reasons.append('High transaction amount')
    if features.get('very_high_amount'):
        reasons.append('Very high transaction amount')
    if abs(features.get('amount_zscore', 0)) > 2:
        reasons.append('Unusual amount for this user')
    
    # Recipient-related reasons
    if features.get('is_new_payee'):
        reasons.append('New recipient')
    
    # Device-related reasons
    if features.get('is_new_device'):
        reasons.append('New device used')
    
    # Time-related reasons
    if features.get('is_night'):
        reasons.append('Late night transaction')
    if features.get('is_weekend'):
        reasons.append('Weekend transaction')
    if features.get('is_festival'):
        reasons.append('Festival season transaction')
    if features.get('time_deviation', 0) > 4:
        reasons.append('Unusual transaction time')
    
    # Velocity-related reasons
    if features.get('velocity_count', 0) > 3:
        reasons.append('High transaction velocity')
    
    # Add ML model insights
    if xgboost_score > 60:
        reasons.append('XGBoost flagged as suspicious')
    if autoencoder_score > 60:
        reasons.append('Autoencoder detected anomaly')
    if lstm_score > 60:
        reasons.append('Sequence pattern unusual')
    
    if not reasons:
        reasons.append('Multiple subtle risk factors detected')
    
    return ' | '.join(reasons)

def generate_simple_explanation(features):
    """Generate simple explanation."""
    reasons = []
    if features.get('high_amount'):
        reasons.append('High transaction amount')
    if features.get('is_new_payee'):
        reasons.append('New recipient')
    if features.get('is_new_device'):
        reasons.append('New device')
    if features.get('is_night'):
        reasons.append('Late night transaction')
    return {'explanation': ' | '.join(reasons) if reasons else 'Risk factors detected'}


if __name__ == '__main__':
    load_models()
    host = API_SETTINGS.get('host', '0.0.0.0')
    port = API_SETTINGS.get('port', 5001)
    debug = API_SETTINGS.get('debug', False)
    print(f"\n{'='*60}\nML API Server starting on {host}:{port}\n{'='*60}\n")
    app.run(host=host, port=port, debug=debug)
