#!/usr/bin/env python
"""Test script for ML API"""
import requests
import json

# Test the XGBoost prediction endpoint
url = "http://localhost:5001/api/predict/xgboost"
data = {
    "features": {
        "amount": 50000,
        "amount_zscore": 2.5,
        "is_new_payee": 1
    }
}

print("Testing XGBoost prediction endpoint...")
print(f"URL: {url}")
print(f"Data: {json.dumps(data)}")

try:
    response = requests.post(url, json=data)
    print(f"\nStatus: {response.status_code}")
    print(f"Response: {response.text}")
except Exception as e:
    print(f"Error: {e}")
