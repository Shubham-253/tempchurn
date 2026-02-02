
import pandas as pd
import numpy as np
import pickle
import os
import sys
from sklearn.ensemble import RandomForestClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, accuracy_score, precision_score, recall_score, brier_score_loss

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Configuration
REGION = 'NorthEast'  # Target region for POC
MODEL_DIR = f'models/{REGION}/30d'
BASE_DIR = f'models/{REGION}'
RANDOM_STATE = 42

def load_data():
    print(f"Loading data for {REGION}...")
    train_path = os.path.join(BASE_DIR, 'train_data.csv')
    val_path = os.path.join(BASE_DIR, 'val_data.csv')
    test_path = os.path.join(BASE_DIR, 'test_data.csv')
    
    train_df = pd.read_csv(train_path)
    val_df = pd.read_csv(val_path)
    test_df = pd.read_csv(test_path)
    
    # Load feature names
    with open(os.path.join(BASE_DIR, 'final_feature_names.pkl'), 'rb') as f:
        feature_cols = pickle.load(f)
        
    print(f"  Features: {len(feature_cols)}")
    
    # Prepare X and y
    X_train = train_df[feature_cols].values
    y_train = train_df['churn_30d'].values
    
    X_val = val_df[feature_cols].values
    y_val = val_df['churn_30d'].values
    
    X_test = test_df[feature_cols].values
    y_test = test_df['churn_30d'].values
    
    # Scale
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)
    
    return X_train_scaled, y_train, X_val_scaled, y_val, X_test_scaled, y_test

def undersample_majority(X, y, ratio=10.0, random_state=42):
    """Undersample majority class to specified ratio."""
    pos_indices = np.where(y == 1)[0]
    neg_indices = np.where(y == 0)[0]
    
    n_pos = len(pos_indices)
    target_n_neg = int(n_pos * ratio)
    
    if len(neg_indices) <= target_n_neg:
        return X, y
        
    np.random.seed(random_state)
    sampled_neg_indices = np.random.choice(neg_indices, size=target_n_neg, replace=False)
    keep_indices = np.concatenate([pos_indices, sampled_neg_indices])
    np.random.shuffle(keep_indices)
    
    return X[keep_indices], y[keep_indices]

def evaluate_distribution(probs, name):
    print(f"\n[{name}] Probability Distribution:")
    print(f"  Mean:   {probs.mean():.4f}")
    print(f"  Median: {np.median(probs):.4f}")
    print(f"  Max:    {probs.max():.4f}")
    print(f"  99th %: {np.percentile(probs, 99):.4f}")
    
    at_risk = (probs >= 0.50).sum()
    print(f"  At Risk (>= 0.50): {at_risk:,} ({at_risk/len(probs)*100:.2f}%)")

def main():
    print("="*80)
    print("CALIBRATION PROOF OF CONCEPT (NorthEast 30d)")
    print("="*80)
    
    # 1. Load Data
    X_train, y_train, X_val, y_val, X_test, y_test = load_data()
    
    # 2. Train Base Model (Uncalibrated)
    print("\nTraining Base Model (RandomForest)...")
    X_train_bal, y_train_bal = undersample_majority(X_train, y_train, ratio=10.0)
    
    rf = RandomForestClassifier(
        n_estimators=300,
        max_depth=20,
        class_weight='balanced_subsample',
        random_state=RANDOM_STATE,
        n_jobs=-1
    )
    rf.fit(X_train_bal, y_train_bal)
    
    # Base Predictions on Test
    base_probs = rf.predict_proba(X_test)[:, 1]
    evaluate_distribution(base_probs, "BASE MODEL")
    
    # 3. Train Calibrated Model
    print("\nTraining Calibrated Classifier (Isotonic)...")
    # Wrap the fitted RF and calibrate on Validation set
    # method='isotonic' is usually better for large datasets, 'sigmoid' for small
    calibrated_clf = CalibratedClassifierCV(rf, method='isotonic', cv='prefit')
    calibrated_clf.fit(X_val, y_val)
    
    # Calibrated Predictions on Test
    cal_probs = calibrated_clf.predict_proba(X_test)[:, 1]
    evaluate_distribution(cal_probs, "CALIBRATED MODEL")
    
    # 4. Compare Performance (Ranking mainly)
    base_auc = roc_auc_score(y_test, base_probs)
    cal_auc = roc_auc_score(y_test, cal_probs)
    
    print("\n Performance Comparison (Test Set):")
    print(f"  Base AUC:       {base_auc:.4f}")
    print(f"  Calibrated AUC: {cal_auc:.4f}")
    print("  (AUC should remain roughly similar, preserving ranking)")
    
    base_brier = brier_score_loss(y_test, base_probs)
    cal_brier = brier_score_loss(y_test, cal_probs)
    print(f"  Base Brier Loss: {base_brier:.4f}")
    print(f"  Calibrated Brier: {cal_brier:.4f}")
    print("  (Lower Brier score indicates better calibration)")

if __name__ == "__main__":
    main()
