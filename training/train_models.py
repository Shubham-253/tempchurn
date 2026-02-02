"""
MODEL TRAINING PIPELINE - Updated Jan 2026
===========================================

Train churn models with validated feature set:
- 30 features (data team validated, zero redundancy)
- Proper train/validation/test splits
- Feature normalization
- Temporal holdout for realistic validation
- V2 predictive churn labeling
- 3 critical data filtering rules implemented

Jan 2026 Updates:
- Removed duplicate features (visits = washbook_usage)
- Removed invalid monetary features (washbook_redemption is flag, not money)
- Updated to use customer_id (not customer_unique_id)
- Implemented proper washbook_account join
- Final: 30 validated, non-redundant features
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pickle
import os
import sys
import json
import argparse

from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score, accuracy_score, precision_score, recall_score
import warnings
warnings.filterwarnings('ignore')

# Configuration - Updated for current workspace
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Add parent directory to path for imports
sys.path.insert(0, WORKSPACE_ROOT)
from utils.config import MODELS_DIR, MODELS_30D_DIR, MODELS_60D_DIR, MODELS_90D_DIR, get_region_model_dir
from data_processing.load_data import load_data
from data_processing.snapshot_utils import get_eligible_customers_at_snapshot, get_status_at_snapshot

# Parse command line arguments
parser = argparse.ArgumentParser(
    description='Train churn prediction models with optional region-specific training',
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog="""
Examples:
  # Train for all regions combined (default)
  python training/train_models.py
  
  # Train for specific region
  python training/train_models.py --region SouthEast
  python training/train_models.py --region West
  python training/train_models.py --region NorthEast
"""
)
parser.add_argument('--region', type=str, default=None,
                   help='Region name to train models for (e.g., SouthEast, West, NorthEast). '
                        'If not specified, trains on all regions combined.')
args = parser.parse_args()

# Set output directories based on region
if args.region:
    print(f"\n🌍 Training models for region: {args.region}")
    print(f"   Models will be saved to: models/{args.region}/")
    # Use region-specific directories
    MODELS_30D_DIR = get_region_model_dir(args.region, 30)
    MODELS_60D_DIR = get_region_model_dir(args.region, 60)
    MODELS_90D_DIR = get_region_model_dir(args.region, 90)
    OUTPUT_DIR = os.path.join(MODELS_DIR, args.region)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
else:
    print(f"\n🌍 Training models for ALL regions combined")
    print(f"   Models will be saved to: models/")
    # Use default directories
    OUTPUT_DIR = MODELS_DIR

RANDOM_STATE = 42

# Ensure horizon-specific directories exist
os.makedirs(MODELS_30D_DIR, exist_ok=True)
os.makedirs(MODELS_60D_DIR, exist_ok=True)
os.makedirs(MODELS_90D_DIR, exist_ok=True)

# Training strategy: Use temporal splits
# Temporal train/val/test split dates (UPDATED Jan 2026 - more training data)
# These are the snapshot dates - we predict churn AFTER these dates
TRAIN_SNAPSHOT = '2025-06-30'  # Train on data up to this date (more data)
VAL_SNAPSHOT = '2025-09-30'    # Validation on data up to this date
TEST_SNAPSHOT = '2025-12-31'   # Test on data up to this date (latest)

os.makedirs(OUTPUT_DIR, exist_ok=True)

print("=" * 80)
print("MODEL TRAINING PIPELINE - Jan 2026 (30 Features)")
if args.region:
    print(f"REGION: {args.region}")
print("=" * 80)
print(f"\nTemporal Split Strategy:")
print(f"  TRAIN: Data up to {TRAIN_SNAPSHOT} → Predict 30/60/90 days after {TRAIN_SNAPSHOT}")
print(f"  VAL:   Data up to {VAL_SNAPSHOT} → Predict 30/60/90 days after {VAL_SNAPSHOT}")
print(f"  TEST:  Data up to {TEST_SNAPSHOT} → Predict 30/60/90 days after {TEST_SNAPSHOT}")
print(f"\nOutput Directory: {OUTPUT_DIR}")

# ============================================================================
# STEP 1: LOAD ALL DATA
# ============================================================================
print("\n" + "=" * 80)
print("STEP 1: LOADING DATA (Updated_raw folder)")
print("=" * 80)
print("Applying 3 critical filtering rules:")
print("  Rule 1: Recurring members only (is_recurring_washbook=1 OR in recurring_plans)")
print("  Rule 2: Active washbook only (is_active=1)")
print("  Rule 3: No annual plans (annual_plan=0)")

# ============================================================================
# STEP 2: IMPORT FEATURE ENGINEERING (30 validated features)
# ============================================================================

# Use feature_engineering module - generates 30 non-redundant features
# Data team validated: removed duplicates and invalid features
from data_processing.feature_engineering import compute_features

# ============================================================================
# STEP 3: IMPORT PREDICTIVE CHURN LABELING (V2 - Updated for customer_id)
# ============================================================================

# Use predictive churn labeling - simple definition based on actual future activity
# Updated for new data structure with customer_id as composite key
from data_processing.churn_labeling_v2 import generate_predictive_labels

# Old labeling function removed - now using V2 predictive labeling
# (V3 true churn labeling available but not currently used)

def generate_labels_old_reference(snapshot_date, visits, washbook_usage, billing, customer):
    """Generate churn labels for 30, 60 and 90 days using composite key."""
    
    snapshot_dt = pd.to_datetime(snapshot_date)
    window_30d_end = snapshot_dt + timedelta(days=30)
    window_60d_end = snapshot_dt + timedelta(days=60)
    window_90d_end = snapshot_dt + timedelta(days=90)
    
    print(f"    Label window 30d: ({snapshot_date}, {window_30d_end.strftime('%Y-%m-%d')}]")
    print(f"    Label window 60d: ({snapshot_date}, {window_60d_end.strftime('%Y-%m-%d')}]")
    print(f"    Label window 90d: ({snapshot_date}, {window_90d_end.strftime('%Y-%m-%d')}]")
    
    # Get all customers at snapshot (using composite key)
    customers_at_snapshot = customer[customer['created_date'] <= snapshot_dt][['customer_unique_id', 'id', 'sales_device_id']].copy()
    customers_at_snapshot = customers_at_snapshot.rename(columns={'id': 'customer_id'})
    
    # Find active customers in windows (using composite key)
    def create_composite_key_set(df, timestamp_col):
        """Create set of customer_unique_id from dataframe."""
        if len(df) == 0:
            return set()
        df_copy = df.copy()
        df_copy['customer_unique_id'] = df_copy['customer_id'].astype(str) + ':' + df_copy['sales_device_id'].astype(str)
        return set(df_copy['customer_unique_id'].unique())
    
    visits_30d = create_composite_key_set(
        visits[(visits['visit_timestamp'] > snapshot_dt) & (visits['visit_timestamp'] <= window_30d_end)],
        'visit_timestamp'
    )
    washbook_30d = create_composite_key_set(
        washbook_usage[(washbook_usage['usage_timestamp'] > snapshot_dt) & (washbook_usage['usage_timestamp'] <= window_30d_end)],
        'usage_timestamp'
    )
    billing_30d = create_composite_key_set(
        billing[(billing['billing_timestamp'] > snapshot_dt) & (billing['billing_timestamp'] <= window_30d_end)],
        'billing_timestamp'
    )
    active_30d = visits_30d | washbook_30d | billing_30d
    
    visits_60d = create_composite_key_set(
        visits[(visits['visit_timestamp'] > snapshot_dt) & (visits['visit_timestamp'] <= window_60d_end)],
        'visit_timestamp'
    )
    washbook_60d = create_composite_key_set(
        washbook_usage[(washbook_usage['usage_timestamp'] > snapshot_dt) & (washbook_usage['usage_timestamp'] <= window_60d_end)],
        'usage_timestamp'
    )
    billing_60d = create_composite_key_set(
        billing[(billing['billing_timestamp'] > snapshot_dt) & (billing['billing_timestamp'] <= window_60d_end)],
        'billing_timestamp'
    )
    active_60d = visits_60d | washbook_60d | billing_60d
    
    visits_90d = create_composite_key_set(
        visits[(visits['visit_timestamp'] > snapshot_dt) & (visits['visit_timestamp'] <= window_90d_end)],
        'visit_timestamp'
    )
    washbook_90d = create_composite_key_set(
        washbook_usage[(washbook_usage['usage_timestamp'] > snapshot_dt) & (washbook_usage['usage_timestamp'] <= window_90d_end)],
        'usage_timestamp'
    )
    billing_90d = create_composite_key_set(
        billing[(billing['billing_timestamp'] > snapshot_dt) & (billing['billing_timestamp'] <= window_90d_end)],
        'billing_timestamp'
    )
    active_90d = visits_90d | washbook_90d | billing_90d
    
    labels_df = customers_at_snapshot[['customer_unique_id', 'customer_id', 'sales_device_id']].copy()
    labels_df['churn_30d'] = labels_df['customer_unique_id'].apply(lambda x: 0 if x in active_30d else 1)
    labels_df['churn_60d'] = labels_df['customer_unique_id'].apply(lambda x: 0 if x in active_60d else 1)
    labels_df['churn_90d'] = labels_df['customer_unique_id'].apply(lambda x: 0 if x in active_90d else 1)
    
    print(f"    30d churn: {labels_df['churn_30d'].sum():,} / {len(labels_df):,} ({labels_df['churn_30d'].mean():.2%})")
    print(f"    60d churn: {labels_df['churn_60d'].sum():,} / {len(labels_df):,} ({labels_df['churn_60d'].mean():.2%})")
    print(f"    90d churn: {labels_df['churn_90d'].sum():,} / {len(labels_df):,} ({labels_df['churn_90d'].mean():.2%})")
    
    return labels_df

# ============================================================================
# MAIN EXECUTION
# ============================================================================

# Load all data using centralized load_data function with optional region filtering
# This handles composite keys (customer_id + sales_device_id) properly
visits, washbook_usage, billing, recurring, washbook_accounts, customer, activity_history = load_data(
    verbose=True, 
    region=args.region,
    require_active=False
)


# Check data availability for test snapshot
test_90d_end = pd.to_datetime(TEST_SNAPSHOT) + timedelta(days=90)
max_data_date = max(
    visits['visit_timestamp'].max(),
    washbook_usage['usage_timestamp'].max() if len(washbook_usage) > 0 else pd.Timestamp('2020-01-01'),
    billing['billing_timestamp'].max()
)

print(f"\n  Data availability check:")
print(f"    Latest data: {max_data_date.strftime('%Y-%m-%d')}")
print(f"    Test 90d window ends: {test_90d_end.strftime('%Y-%m-%d')}")

if max_data_date < test_90d_end:
    print(f"    ⚠️  WARNING: May not have enough data for test labels")
    print(f"    Adjusting TEST_SNAPSHOT to ensure sufficient data...")
    TEST_SNAPSHOT = (max_data_date - timedelta(days=90)).strftime('%Y-%m-%d')
    print(f"    New TEST_SNAPSHOT: {TEST_SNAPSHOT}")

# ============================================================================
# STEP 2: BUILD TRAINING, VALIDATION, AND TEST SETS
# ============================================================================
print("\n" + "=" * 80)
print("STEP 2: BUILDING TRAIN/VAL/TEST DATASETS")
print("=" * 80)

# Helper function for dynamic snapshot filtering
def filter_data_at_snapshot(snapshot_date, verbose=True):
    if verbose:
        print(f"  Filtering data to eligible customers at {snapshot_date}...")
    
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    # 1. Get eligible IDs and Status DF (Active Recurring + Active Washbook at snapshot)
    status_df = get_status_at_snapshot(activity_history, snapshot_date)
    eligible_ids = get_eligible_customers_at_snapshot(activity_history, washbook_accounts, snapshot_date, verbose=verbose)
    
    if len(eligible_ids) == 0:
        print(f"  ⚠️ WARNING: No eligible customers found at {snapshot_date}!")
        return (
            customer[0:0], visits[0:0], washbook_usage[0:0], 
            billing[0:0], recurring[0:0]
        )
        
    # 2. Filter datasets to eligible customers
    cust_filtered = customer[customer['customer_id'].isin(eligible_ids)].copy()
    vis_filtered = visits[visits['customer_id'].isin(eligible_ids)].copy()
    wb_filtered = washbook_usage[washbook_usage['customer_id'].isin(eligible_ids)].copy()
    bill_filtered = billing[billing['customer_id'].isin(eligible_ids)].copy()
    rec_filtered = recurring[recurring['customer_id'].isin(eligible_ids)].copy()
    
    # 3. ANTI-LEAKAGE: Filter recurring plans to those created BEFORE snapshot
    # compute_features does NOT filter this, so we must do it here.
    if 'recurring_created_date' in rec_filtered.columns:
        original_count = len(rec_filtered)
        rec_filtered = rec_filtered[rec_filtered['recurring_created_date'] <= snapshot_dt]
        if verbose and len(rec_filtered) < original_count:
            print(f"    LEAKAGE FIX: Removed {original_count - len(rec_filtered):,} future recurring plans")
            
    # 4. STATUS CORRECTION: Update recurring status to match snapshot time
    # The 'recurring' table contains LATEST status (e.g., Cancelled in 2026).
    # We must patch it with the status from 'status_df' (e.g., Active in 2025).
    # Feature engineering uses: 'washbook_recurring_status_id'
    
    if 'washbook_recurring_status_id' in rec_filtered.columns:
        # Merge status_df to get correct status
        status_subset = status_df[['customer_id', 'washbook_recurring_status_id']].copy()
        status_subset = status_subset.rename(columns={'washbook_recurring_status_id': 'status_at_snapshot'})
        
        # We need to update the status in rec_filtered.
        # Issue: rec_filtered might have multiple rows per customer (multiple plans).
        # We want to update the status of the 'Active' plan (or all?).
        # Simplest approach: Update ALL plans for that customer to the snapshot status?
        # Or just join and overwrite? 
        # Feature engineering sorts by date and takes the latest.
        # If we overwrite the status of ALL plans for that customer in rec_filtered with 'status_at_snapshot',
        # then the "latest" plan picked by feature engineering will have the correct status.
        
        rec_filtered = rec_filtered.merge(status_subset, on='customer_id', how='left')
        
        # Overwrite status where we have a snapshot status
        mask = rec_filtered['status_at_snapshot'].notna()
        rec_filtered.loc[mask, 'washbook_recurring_status_id'] = rec_filtered.loc[mask, 'status_at_snapshot']
        
        # Drop temporary column
        rec_filtered = rec_filtered.drop(columns=['status_at_snapshot'])
        
        if verbose:
             print(f"    STATUS FIX: patched recurring status for {mask.sum():,} plans using historical data")

    return cust_filtered, vis_filtered, wb_filtered, bill_filtered, rec_filtered

print("\n[TRAIN SET] Snapshot:", TRAIN_SNAPSHOT)
# 1. Filter to eligible customers at this snapshot
train_cust, train_vis, train_wb, train_bill, train_rec = filter_data_at_snapshot(TRAIN_SNAPSHOT)

# 2. Compute features using filtered data
train_features = compute_features(TRAIN_SNAPSHOT, train_vis, train_wb, train_bill, train_rec, washbook_accounts, train_cust)

# 3. Generate labels (using activity history for cancellation detection)
train_labels = generate_predictive_labels(TRAIN_SNAPSHOT, train_vis, train_wb, train_bill, train_cust, activity_history=activity_history)

train_data = train_features.merge(train_labels[['customer_id', 'churn_30d', 'churn_60d', 'churn_90d']], 
                                  on='customer_id', how='inner')

# Analyze label distribution
from data_processing.churn_labeling_v2 import analyze_label_distribution
label_analysis = analyze_label_distribution(train_labels, train_features)
print(f"  ✓ Train: {len(train_data):,} samples")
print(f"  Churn rates: 30d={label_analysis['30d']['churn_rate']:.1%}, "
      f"60d={label_analysis['60d']['churn_rate']:.1%}, "
      f"90d={label_analysis['90d']['churn_rate']:.1%}")

print("\n[VALIDATION SET] Snapshot:", VAL_SNAPSHOT)
# 1. Filter
val_cust, val_vis, val_wb, val_bill, val_rec = filter_data_at_snapshot(VAL_SNAPSHOT)

# 2. Compute features
val_features = compute_features(VAL_SNAPSHOT, val_vis, val_wb, val_bill, val_rec, washbook_accounts, val_cust)

# 3. Labels
val_labels = generate_predictive_labels(VAL_SNAPSHOT, val_vis, val_wb, val_bill, val_cust, activity_history=activity_history)

val_data = val_features.merge(val_labels[['customer_id', 'churn_30d', 'churn_60d', 'churn_90d']], 
                               on='customer_id', how='inner')
print(f"  ✓ Val: {len(val_data):,} samples")

print("\n[TEST SET] Snapshot:", TEST_SNAPSHOT)
# 1. Filter
test_cust, test_vis, test_wb, test_bill, test_rec = filter_data_at_snapshot(TEST_SNAPSHOT)

# 2. Compute features
test_features = compute_features(TEST_SNAPSHOT, test_vis, test_wb, test_bill, test_rec, washbook_accounts, test_cust)

# 3. Labels
test_labels = generate_predictive_labels(TEST_SNAPSHOT, test_vis, test_wb, test_bill, test_cust, activity_history=activity_history)

test_data = test_features.merge(test_labels[['customer_id', 'churn_30d', 'churn_60d', 'churn_90d']], 
                                 on='customer_id', how='inner')
print(f"  ✓ Test: {len(test_data):,} samples")

# Save datasets
train_data.to_csv(os.path.join(OUTPUT_DIR, 'train_data.csv'), index=False)
val_data.to_csv(os.path.join(OUTPUT_DIR, 'val_data.csv'), index=False)
test_data.to_csv(os.path.join(OUTPUT_DIR, 'test_data.csv'), index=False)
print(f"\n✓ Datasets saved to {OUTPUT_DIR}")

# ============================================================================
# STEP 4: PREPARE FEATURES WITH NORMALIZATION
# ============================================================================
print("\n" + "=" * 80)
print("STEP 3: FEATURE NORMALIZATION")
print("=" * 80)

feature_cols = [col for col in train_data.columns if col not in ['customer_id', 'churn_30d', 'churn_60d', 'churn_90d']]
print(f"\nFeatures: {len(feature_cols)}")

# Validate feature count
# Base: 30 features (data team validated)
# Added: 9 new features (payment category: status 2,4 and voluntary churn: status 7)
# Total: ~39 features expected
# Note: Feature count is now dynamic - just log it
print(f"  ✓ Feature count: {len(feature_cols)} features")
print(f"    Includes payment category features (status 2,4) and voluntary churn feature (status 7)")
    
print(f"\n  Feature list:")
for i, col in enumerate(sorted(feature_cols), 1):
    print(f"    {i:2d}. {col}")

# Ensure all feature columns are strictly numeric (handles NaT / dates / objects safely)
for df_name, df in [('train', train_data), ('val', val_data), ('test', test_data)]:
    df_before = df[feature_cols].dtypes
    df[feature_cols] = df[feature_cols].apply(pd.to_numeric, errors='coerce')
    df[feature_cols] = df[feature_cols].fillna(0)

X_train = train_data[feature_cols].values
y_train_30d = train_data['churn_30d'].values
y_train_60d = train_data['churn_60d'].values
y_train_90d = train_data['churn_90d'].values

X_val = val_data[feature_cols].values
y_val_30d = val_data['churn_30d'].values
y_val_60d = val_data['churn_60d'].values
y_val_90d = val_data['churn_90d'].values

X_test = test_data[feature_cols].values
y_test_30d = test_data['churn_30d'].values
y_test_60d = test_data['churn_60d'].values
y_test_90d = test_data['churn_90d'].values

print("\nApplying StandardScaler normalization...")
print("  (Fit on train, transform train/val/test)")

scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_val_scaled = scaler.transform(X_val)
X_test_scaled = scaler.transform(X_test)

# Save scaler
with open(os.path.join(OUTPUT_DIR, 'feature_scaler.pkl'), 'wb') as f:
    pickle.dump(scaler, f)
print("  ✓ Scaler saved")

print(f"\n  Feature statistics after scaling (train set):")
print(f"    Mean: {X_train_scaled.mean():.6f} (should be ~0)")
print(f"    Std:  {X_train_scaled.std():.6f} (should be ~1)")

# ============================================================================
# STEP 5: TRAIN MODELS
# ============================================================================
print("\n" + "=" * 80)
print("STEP 4: TRAINING FRESH MODELS")
print("=" * 80)


def undersample_majority(X, y, ratio=10.0, random_state=42):
    """
    Undersample the majority class (0) to specific ratio of minority class (1).
    Example: ratio=10 means 10 negatives for every 1 positive.
    """
    import numpy as np
    
    # Get indices
    pos_indices = np.where(y == 1)[0]
    neg_indices = np.where(y == 0)[0]
    
    n_pos = len(pos_indices)
    n_neg = len(neg_indices)
    
    # Target n_neg
    target_n_neg = int(n_pos * ratio)
    
    if n_neg <= target_n_neg:
        print(f"  Info: No undersampling needed (Neg={n_neg}, Pos={n_pos}, Ratio={n_neg/n_pos:.1f})")
        return X, y
    
    print(f"  Undersampling majority class from {n_neg} to {target_n_neg} (Ratio 1:{ratio})")
    
    # Randomly sample negative indices
    np.random.seed(random_state)
    sampled_neg_indices = np.random.choice(neg_indices, size=target_n_neg, replace=False)
    
    # Combine
    keep_indices = np.concatenate([pos_indices, sampled_neg_indices])
    np.random.shuffle(keep_indices)
    
    return X[keep_indices], y[keep_indices]

print("\n[30-DAY MODEL]")
# Undersample training data (Hybrid approach: Undersample + Class Weight)
print("  Applying hybrid balancing for 30d model...")
X_train_30d_bal, y_train_30d_bal = undersample_majority(X_train_scaled, y_train_30d, ratio=10.0, random_state=RANDOM_STATE)

model_30d = RandomForestClassifier(
    n_estimators=300,
    max_depth=20,
    min_samples_split=20,
    min_samples_leaf=10,
    class_weight='balanced_subsample',  # Updated to balanced_subsample
    random_state=RANDOM_STATE,
    n_jobs=-1,
    verbose=0  # Reduced verbosity
)

print(f"  Training on {len(X_train_30d_bal):,} samples...")
model_30d.fit(X_train_30d_bal, y_train_30d_bal)
print("  ✓ Trained")

# Evaluate on validation
val_pred_30d = model_30d.predict(X_val_scaled)
val_prob_30d = model_30d.predict_proba(X_val_scaled)[:, 1]

val_roc_30d = roc_auc_score(y_val_30d, val_prob_30d)
val_acc_30d = accuracy_score(y_val_30d, val_pred_30d)
val_recall_30d = recall_score(y_val_30d, val_pred_30d)
val_precision_30d = precision_score(y_val_30d, val_pred_30d)

print(f"\n  Validation Performance:")
print(f"    Accuracy: {val_acc_30d:.4f}")
print(f"    ROC-AUC: {val_roc_30d:.4f}")
print(f"    Precision: {val_precision_30d:.4f}")
print(f"    Recall: {val_recall_30d:.4f}")

# Evaluate on test
test_pred_30d = model_30d.predict(X_test_scaled)
test_prob_30d = model_30d.predict_proba(X_test_scaled)[:, 1]

test_roc_30d = roc_auc_score(y_test_30d, test_prob_30d)
test_acc_30d = accuracy_score(y_test_30d, test_pred_30d)
test_recall_30d = recall_score(y_test_30d, test_pred_30d)
test_precision_30d = precision_score(y_test_30d, test_pred_30d)

print(f"\n  Test Performance:")
print(f"    Accuracy: {test_acc_30d:.4f}")
print(f"    ROC-AUC: {test_roc_30d:.4f}")
print(f"    Precision: {test_precision_30d:.4f}")
print(f"    Recall: {test_recall_30d:.4f}")

print(f"\n  Classification Report (Test):")
print(classification_report(y_test_30d, test_pred_30d, target_names=['Active', 'Churned']))

cm_30d = confusion_matrix(y_test_30d, test_pred_30d)
print(f"\n  Confusion Matrix (Test):")
print(f"                  Predicted")
print(f"                  Active    Churned")
print(f"  Actual Active   {cm_30d[0,0]:7,}   {cm_30d[1,0]:7,}")
print(f"         Churned  {cm_30d[0,1]:7,}   {cm_30d[1,1]:7,}")

# Save model in 30d folder
with open(os.path.join(MODELS_30D_DIR, 'final_model_30d.pkl'), 'wb') as f:
    pickle.dump(model_30d, f)
print(f"\n  ✓ Model saved to {MODELS_30D_DIR}")

# Feature importance
importance_30d = pd.DataFrame({
    'feature': feature_cols,
    'importance': model_30d.feature_importances_
}).sort_values('importance', ascending=False)

print(f"\n  Top 10 Features:")
for idx, row in importance_30d.head(10).iterrows():
    print(f"    {row['feature']:30s}: {row['importance']:.6f}")

importance_30d.to_csv(os.path.join(MODELS_30D_DIR, 'final_feature_importance_30d.csv'), index=False)

# Train 60-day model
print("\n" + "=" * 60)

print("\n[60-DAY MODEL]")
# Undersample training data (Hybrid approach)
print("  Applying hybrid balancing for 60d model...")
X_train_60d_bal, y_train_60d_bal = undersample_majority(X_train_scaled, y_train_60d, ratio=10.0, random_state=RANDOM_STATE)

model_60d = RandomForestClassifier(
    n_estimators=300,
    max_depth=20,
    min_samples_split=20,
    min_samples_leaf=10,
    class_weight='balanced_subsample',
    random_state=RANDOM_STATE,
    n_jobs=-1,
    verbose=0
)

print(f"  Training on {len(X_train_60d_bal):,} samples...")
model_60d.fit(X_train_60d_bal, y_train_60d_bal)
print("  ✓ Trained")

# Evaluate on validation
val_pred_60d = model_60d.predict(X_val_scaled)
val_prob_60d = model_60d.predict_proba(X_val_scaled)[:, 1]

val_roc_60d = roc_auc_score(y_val_60d, val_prob_60d)
val_acc_60d = accuracy_score(y_val_60d, val_pred_60d)
val_recall_60d = recall_score(y_val_60d, val_pred_60d)
val_precision_60d = precision_score(y_val_60d, val_pred_60d)

print(f"\n  Validation Performance:")
print(f"    Accuracy: {val_acc_60d:.4f}")
print(f"    ROC-AUC: {val_roc_60d:.4f}")
print(f"    Precision: {val_precision_60d:.4f}")
print(f"    Recall: {val_recall_60d:.4f}")

# Evaluate on test
test_pred_60d = model_60d.predict(X_test_scaled)
test_prob_60d = model_60d.predict_proba(X_test_scaled)[:, 1]

test_roc_60d = roc_auc_score(y_test_60d, test_prob_60d)
test_acc_60d = accuracy_score(y_test_60d, test_pred_60d)
test_recall_60d = recall_score(y_test_60d, test_pred_60d)
test_precision_60d = precision_score(y_test_60d, test_pred_60d)

print(f"\n  Test Performance:")
print(f"    Accuracy: {test_acc_60d:.4f}")
print(f"    ROC-AUC: {test_roc_60d:.4f}")
print(f"    Precision: {test_precision_60d:.4f}")
print(f"    Recall: {test_recall_60d:.4f}")

print(f"\n  Classification Report (Test):")
print(classification_report(y_test_60d, test_pred_60d, target_names=['Active', 'Churned']))

cm_60d = confusion_matrix(y_test_60d, test_pred_60d)
print(f"\n  Confusion Matrix (Test):")
print(f"                  Predicted")
print(f"                  Active    Churned")
print(f"  Actual Active   {cm_60d[0,0]:7,}   {cm_60d[0,1]:7,}")
print(f"         Churned  {cm_60d[1,0]:7,}   {cm_60d[1,1]:7,}")

# Save model in 60d folder
with open(os.path.join(MODELS_60D_DIR, 'final_model_60d.pkl'), 'wb') as f:
    pickle.dump(model_60d, f)
print(f"\n  ✓ Model saved to {MODELS_60D_DIR}")

# Feature importance
importance_60d = pd.DataFrame({
    'feature': feature_cols,
    'importance': model_60d.feature_importances_
}).sort_values('importance', ascending=False)

print(f"\n  Top 10 Features:")
for idx, row in importance_60d.head(10).iterrows():
    print(f"    {row['feature']:30s}: {row['importance']:.6f}")

importance_60d.to_csv(os.path.join(MODELS_60D_DIR, 'final_feature_importance_60d.csv'), index=False)

# Train 90-day model
print("\n" + "=" * 60)

print("\n[90-DAY MODEL]")
# Undersample training data (Hybrid approach)
print("  Applying hybrid balancing for 90d model...")
X_train_90d_bal, y_train_90d_bal = undersample_majority(X_train_scaled, y_train_90d, ratio=10.0, random_state=RANDOM_STATE)

model_90d = RandomForestClassifier(
    n_estimators=300,
    max_depth=20,
    min_samples_split=20,
    min_samples_leaf=10,
    class_weight='balanced_subsample',
    random_state=RANDOM_STATE,
    n_jobs=-1,
    verbose=0
)

print(f"  Training on {len(X_train_90d_bal):,} samples...")
model_90d.fit(X_train_90d_bal, y_train_90d_bal)
print("  ✓ Trained")

# Evaluate on validation
val_pred_90d = model_90d.predict(X_val_scaled)
val_prob_90d = model_90d.predict_proba(X_val_scaled)[:, 1]

val_roc_90d = roc_auc_score(y_val_90d, val_prob_90d)
val_acc_90d = accuracy_score(y_val_90d, val_pred_90d)
val_recall_90d = recall_score(y_val_90d, val_pred_90d)
val_precision_90d = precision_score(y_val_90d, val_pred_90d)

print(f"\n  Validation Performance:")
print(f"    Accuracy: {val_acc_90d:.4f}")
print(f"    ROC-AUC: {val_roc_90d:.4f}")
print(f"    Precision: {val_precision_90d:.4f}")
print(f"    Recall: {val_recall_90d:.4f}")

# Evaluate on test
test_pred_90d = model_90d.predict(X_test_scaled)
test_prob_90d = model_90d.predict_proba(X_test_scaled)[:, 1]

test_roc_90d = roc_auc_score(y_test_90d, test_prob_90d)
test_acc_90d = accuracy_score(y_test_90d, test_pred_90d)
test_recall_90d = recall_score(y_test_90d, test_pred_90d)
test_precision_90d = precision_score(y_test_90d, test_pred_90d)

print(f"\n  Test Performance:")
print(f"    Accuracy: {test_acc_90d:.4f}")
print(f"    ROC-AUC: {test_roc_90d:.4f}")
print(f"    Precision: {test_precision_90d:.4f}")
print(f"    Recall: {test_recall_90d:.4f}")

print(f"\n  Classification Report (Test):")
print(classification_report(y_test_90d, test_pred_90d, target_names=['Active', 'Churned']))

cm_90d = confusion_matrix(y_test_90d, test_pred_90d)
print(f"\n  Confusion Matrix (Test):")
print(f"                  Predicted")
print(f"                  Active    Churned")
print(f"  Actual Active   {cm_90d[0,0]:7,}   {cm_90d[0,1]:7,}")
print(f"         Churned  {cm_90d[1,0]:7,}   {cm_90d[1,1]:7,}")

# Save model in 90d folder
with open(os.path.join(MODELS_90D_DIR, 'final_model_90d.pkl'), 'wb') as f:
    pickle.dump(model_90d, f)
print(f"\n  ✓ Model saved to {MODELS_90D_DIR}")

# Feature importance
importance_90d = pd.DataFrame({
    'feature': feature_cols,
    'importance': model_90d.feature_importances_
}).sort_values('importance', ascending=False)

importance_90d.to_csv(os.path.join(MODELS_90D_DIR, 'final_feature_importance_90d.csv'), index=False)

# Save feature names
with open(os.path.join(OUTPUT_DIR, 'final_feature_names.pkl'), 'wb') as f:
    pickle.dump(feature_cols, f)

# ============================================================================
# SAVE PERFORMANCE METRICS FOR DOCUMENTATION
# ============================================================================
performance_metrics = {
    'training_date': datetime.now().strftime('%Y-%m-%d'),
    'train_snapshot': TRAIN_SNAPSHOT,
    'val_snapshot': VAL_SNAPSHOT,
    'test_snapshot': TEST_SNAPSHOT,
    'train_samples': len(train_data),
    'val_samples': len(val_data),
    'test_samples': len(test_data),
    'n_features': len(feature_cols),
    'model_30d': {
        'val_roc_auc': float(val_roc_30d),
        'val_accuracy': float(val_acc_30d),
        'val_precision': float(val_precision_30d),
        'val_recall': float(val_recall_30d),
        'test_roc_auc': float(test_roc_30d),
        'test_accuracy': float(test_acc_30d),
        'test_precision': float(test_precision_30d),
        'test_recall': float(test_recall_30d),
        'confusion_matrix': cm_30d.tolist()
    },
    'model_60d': {
        'val_roc_auc': float(val_roc_60d),
        'val_accuracy': float(val_acc_60d),
        'val_precision': float(val_precision_60d),
        'val_recall': float(val_recall_60d),
        'test_roc_auc': float(test_roc_60d),
        'test_accuracy': float(test_acc_60d),
        'test_precision': float(test_precision_60d),
        'test_recall': float(test_recall_60d),
        'confusion_matrix': cm_60d.tolist()
    },
    'model_90d': {
        'val_roc_auc': float(val_roc_90d),
        'val_accuracy': float(val_acc_90d),
        'val_precision': float(val_precision_90d),
        'val_recall': float(val_recall_90d),
        'test_roc_auc': float(test_roc_90d),
        'test_accuracy': float(test_acc_90d),
        'test_precision': float(test_precision_90d),
        'test_recall': float(test_recall_90d),
        'confusion_matrix': cm_90d.tolist()
    },
    'top_features_30d': importance_30d.head(10).to_dict('records'),
    'top_features_60d': importance_60d.head(10).to_dict('records'),
    'top_features_90d': importance_90d.head(10).to_dict('records')
}

with open(os.path.join(OUTPUT_DIR, 'performance_metrics.json'), 'w') as f:
    json.dump(performance_metrics, f, indent=2)

# ============================================================================
# FINAL SUMMARY
# ============================================================================
print("\n" + "=" * 80)
print("FRESH MODEL TRAINING COMPLETE!")
print("=" * 80)

print(f"\n📊 Model Performance Summary:")
print(f"\n  30-Day Model:")
print(f"    Train samples: {len(X_train):,}")
print(f"    Val ROC-AUC: {val_roc_30d:.4f}")
print(f"    Test ROC-AUC: {test_roc_30d:.4f}")
print(f"    Test Accuracy: {test_acc_30d:.2%}")
print(f"    Test Precision: {test_precision_30d:.2%}")
print(f"    Test Recall: {test_recall_30d:.2%}")

print(f"\n  60-Day Model:")
print(f"    Train samples: {len(X_train):,}")
print(f"    Val ROC-AUC: {val_roc_60d:.4f}")
print(f"    Test ROC-AUC: {test_roc_60d:.4f}")
print(f"    Test Accuracy: {test_acc_60d:.2%}")
print(f"    Test Precision: {test_precision_60d:.2%}")
print(f"    Test Recall: {test_recall_60d:.2%}")

print(f"\n  90-Day Model:")
print(f"    Train samples: {len(X_train):,}")
print(f"    Val ROC-AUC: {val_roc_90d:.4f}")
print(f"    Test ROC-AUC: {test_roc_90d:.4f}")
print(f"    Test Accuracy: {test_acc_90d:.2%}")
print(f"    Test Precision: {test_precision_90d:.2%}")
print(f"    Test Recall: {test_recall_90d:.2%}")

print(f"\n📁 Files Saved:")
print(f"  Models (in horizon-specific folders):")
print(f"    - {MODELS_30D_DIR}/final_model_30d.pkl")
print(f"    - {MODELS_60D_DIR}/final_model_60d.pkl")
print(f"    - {MODELS_90D_DIR}/final_model_90d.pkl")
print(f"  Shared files (in {OUTPUT_DIR}):")
print(f"    - feature_scaler.pkl (StandardScaler)")
print(f"    - final_feature_names.pkl")
print(f"\n  Feature Importance (in horizon folders):")
print(f"    - {MODELS_30D_DIR}/final_feature_importance_30d.csv")
print(f"    - {MODELS_60D_DIR}/final_feature_importance_60d.csv")
print(f"    - {MODELS_90D_DIR}/final_feature_importance_90d.csv")
print(f"\n  Performance Metrics:")
print(f"    - performance_metrics.json")

print("\n✅ Ready for production use!")
print("=" * 80)
print("\n📝 Next step: Run generate_comprehensive_documentation.py to create detailed reports")

