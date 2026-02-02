"""
Batch Churn Prediction Script
==============================

Predict customer churn for active recurring customers.

Updated Jan 2026:
- Single prediction file (consolidated)
- Automatically filters to customers with active recurring plans (status_id = 1)
- Supports standard or active_recurring model types
- Auto-detects latest available date (optional --snapshot-date)

Usage:
    # Full batch (auto-detects latest date, uses active_recurring models by default)
    python prediction/predict_batch.py

    # Full batch with specific date
    python prediction/predict_batch.py --snapshot-date 2026-01-23

    # Batch mode with customer IDs
    python prediction/predict_batch.py --mode batch --customer-ids "123:1001,456:1002"
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pickle
import argparse
import sys
import os
import json
import time
import warnings
warnings.filterwarnings('ignore')

# Add workspace root to path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_ROOT)

# Import data processing modules
from data_processing.load_data import load_data
from data_processing.feature_engineering import compute_features
from data_processing.snapshot_utils import get_eligible_customers_at_snapshot, get_status_at_snapshot

# Import driver explanation and segment modules
try:
    from prediction.explain_drivers import compute_drivers_for_customers, compute_shap_values
    from prediction.feature_mapping import get_feature_segment
    from prediction.segment_assignment import assign_top_segments_from_drivers
except ImportError as e:
    print(f"\nERROR: Could not import required modules: {e}")
    print("Make sure all prediction modules are in the prediction/ directory.")
    sys.exit(1)

# Import configuration
from utils.config import (
    MODEL_30D_PATH, MODEL_60D_PATH, MODEL_90D_PATH,
    FEATURE_NAMES_PATH, FEATURE_SCALER_PATH,
    MODELS_DIR, MODELS_30D_DIR, MODELS_60D_DIR, MODELS_90D_DIR,
    OUTPUTS_PREDICTIONS_DIR,
    DEFAULT_DRIVER_THRESHOLD, DEFAULT_TOP_N_DRIVERS,
    LOW_RISK_THRESHOLD, MEDIUM_RISK_THRESHOLD,
    SEGMENT_IDS,
    get_region_model_dir, get_region_output_dir
)


def load_customer_ids_from_file(file_path):
    """
    Load composite customer_id values (customer_id:sales_device_id) from a file.
    Supports CSV (with customer_id column or one per line) or JSON (array of strings).
    """
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == '.json':
        with open(file_path, 'r') as f:
            data = json.load(f)
            if isinstance(data, list):
                return [str(id_) for id_ in data]
            elif isinstance(data, dict) and 'customer_ids' in data:
                return [str(id_) for id_ in data['customer_ids']]
            else:
                raise ValueError(f"JSON file must contain a list or dict with 'customer_ids' key")
    
    elif ext == '.csv':
        df = pd.read_csv(file_path)
        # Prefer explicit customer_id column
        if 'customer_id' in df.columns:
            return df['customer_id'].astype(str).tolist()
        # Otherwise, assume first column contains composite IDs
        elif len(df.columns) > 0:
            return df.iloc[:, 0].astype(str).tolist()
        else:
            raise ValueError(f"CSV file must have at least one column with customer_id values")
    
    else:
        # Try to read as text file (one composite ID per line)
        with open(file_path, 'r') as f:
            lines = f.readlines()
            return [line.strip() for line in lines if line.strip()]


def parse_customer_ids(customer_ids_str):
    """
    Parse comma-separated customer_id values from command line.
    Updated Jan 2026: customer_id is already composite (e.g., "123:1001").
    """
    return [id_.strip() for id_ in customer_ids_str.split(',') if id_.strip()]


def filter_features_by_customer_ids(features, customer_ids):
    """
    Filter features DataFrame to only include specified customer_id values.
    Updated Jan 2026: customer_id is already composite (e.g., "123:1001").
    """
    if customer_ids is None or len(customer_ids) == 0:
        return features
    
    if 'customer_id' not in features.columns:
        print("  ⚠ Warning: customer_id column not found in features")
        return features
    
    # Convert to strings for comparison
    available_ids = set(features['customer_id'].astype(str).unique())
    requested_ids = set(str(id_) for id_ in customer_ids)
    
    missing_ids = requested_ids - available_ids
    if missing_ids:
        print(f"  ⚠ Warning: {len(missing_ids)} customer_id values not found in features")
        if len(missing_ids) <= 10:
            print(f"    Missing IDs: {sorted(list(missing_ids))}")
    
    filtered = features[features['customer_id'].astype(str).isin(requested_ids)].copy()
    print(f"  ✓ Filtered to {len(filtered):,} customers (from {len(customer_ids):,} requested)")
    
    return filtered


def assign_risk_category(prob):
    """Assign risk category based on probability."""
    if prob < LOW_RISK_THRESHOLD:
        return 'Low'
    elif prob < MEDIUM_RISK_THRESHOLD:
        return 'Medium'
    else:
        return 'High'


def calculate_revenue_at_risk(predictions, recurring, verbose=True):
    """
    Calculate revenue_at_risk for predictions by matching with recurring plans.
    
    This function is designed to be robust and handle edge cases:
    - Missing columns
    - Empty data
    - Multiple recurring plans per customer (uses latest)
    - Composite key matching
    
    Args:
        predictions: DataFrame with predictions (must have 'customer_id' column with composite keys)
        recurring: DataFrame with recurring plans data
        verbose: Whether to print progress messages
    
    Returns:
        Series with revenue_at_risk values (indexed by predictions index)
    """
    # Initialize with zeros
    revenue_at_risk = pd.Series(0.0, index=predictions.index)
    
    # Validate inputs
    if len(predictions) == 0:
        if verbose:
            print("  ⚠ Warning: Empty predictions DataFrame, revenue_at_risk set to 0")
        return revenue_at_risk
    
    if len(recurring) == 0:
        if verbose:
            print("  ⚠ Warning: No recurring plans data available, revenue_at_risk set to 0")
        return revenue_at_risk
    
    # Check required columns
    required_recurring_cols = ['customer_id', 'amount']
    missing_cols = [col for col in required_recurring_cols if col not in recurring.columns]
    if missing_cols:
        if verbose:
            print(f"  ⚠ Warning: Missing required columns in recurring plans: {missing_cols}, revenue_at_risk set to 0")
        return revenue_at_risk
    
    if 'customer_id' not in predictions.columns:
        if verbose:
            print("  ⚠ Warning: Missing 'customer_id' column in predictions, revenue_at_risk set to 0")
        return revenue_at_risk
    
    try:
        # Filter to active recurring plans (status_id = 1)
        # Updated Jan 2026: customer_id is already composite in new data structure
        if 'washbook_recurring_status_id' in recurring.columns:
            active_recurring = recurring[recurring['washbook_recurring_status_id'] == 1].copy()
            if verbose and len(active_recurring) < len(recurring):
                print(f"  ✓ Filtered to {len(active_recurring):,} active recurring plans (from {len(recurring):,} total)")
        else:
            active_recurring = recurring.copy()
            if verbose:
                print(f"  ✓ Using all {len(active_recurring):,} recurring plans (no status filter available)")
        
        if len(active_recurring) == 0:
            if verbose:
                print("  ⚠ Warning: No active recurring plans found, revenue_at_risk set to 0")
            return revenue_at_risk
        
        # Convert amount to numeric (handle errors)
        active_recurring['amount'] = pd.to_numeric(active_recurring['amount'], errors='coerce')
        
        # Remove rows with invalid amounts
        valid_amounts = active_recurring['amount'].notna() & (active_recurring['amount'] > 0)
        active_recurring = active_recurring[valid_amounts].copy()
        
        if len(active_recurring) == 0:
            if verbose:
                print("  ⚠ Warning: No recurring plans with valid amounts, revenue_at_risk set to 0")
            return revenue_at_risk
        
        # Updated Jan 2026: customer_id is already composite in new data structure
        # Sort by date if available (to get latest plan per customer)
        if 'recurring_created_date' in active_recurring.columns:
            active_recurring = active_recurring.sort_values('recurring_created_date', ascending=False)
            # Get latest recurring plan per customer (in case of multiple plans)
            latest_recurring = active_recurring.groupby('customer_id').first().reset_index()
        else:
            # If no date, just take first per customer
            latest_recurring = active_recurring.groupby('customer_id').first().reset_index()
        
        # customer_id is already composite, no need to create it
        # Create mapping dictionary
        revenue_map = latest_recurring.set_index('customer_id')['amount'].to_dict()
        
        # Map using customer_id column (which contains composite keys in predictions)
        revenue_at_risk = predictions['customer_id'].map(revenue_map).fillna(0.0)
        
        # Report results
        matched_count = (revenue_at_risk > 0).sum()
        total_revenue = revenue_at_risk.sum()
        if verbose:
            print(f"  ✓ Matched {matched_count:,} customers with recurring plans ({matched_count/len(predictions)*100:.2f}%)")
            print(f"  ✓ Total revenue at risk: ${total_revenue:,.2f}")
            if matched_count > 0:
                avg_revenue = revenue_at_risk[revenue_at_risk > 0].mean()
                print(f"  ✓ Average revenue per matched customer: ${avg_revenue:,.2f}")
            if verbose:
                print(f"  ✓ Matched {matched_count:,} customers with recurring plans")
    
    except Exception as e:
        if verbose:
            print(f"  ✗ Error calculating revenue_at_risk: {e}")
            print("  Revenue_at_risk set to 0 for all customers")
        revenue_at_risk = pd.Series(0.0, index=predictions.index)
    
    return revenue_at_risk


def calculate_site_visits(predictions, visits, verbose=True):
    """
    Calculate site_visits JSON for each customer showing which sites they visited and how many times.
    
    Args:
        predictions: DataFrame with customer predictions
        visits: DataFrame with visit records
        verbose: Whether to print progress
    
    Returns:
        Series with site_visits JSON (indexed by predictions index)
    """
    import json
    from data_processing.load_data import load_data
    
    site_visits = pd.Series('[]', index=predictions.index)
    
    try:
        if verbose:
            print("\n  Calculating site_visits...")
        
        if predictions.empty:
            if verbose:
                print("  ⚠ Warning: Empty predictions DataFrame, site_visits set to empty")
            return site_visits
        
        if visits is None or visits.empty:
            if verbose:
                print("  ⚠ Warning: No visits data available, site_visits set to empty")
            return site_visits
        
        # Load site mapping
        try:
            from utils.config import DATA_RAW_DIR
            site_mapping_path = os.path.join(DATA_RAW_DIR, 'luv_site_sales_device.csv')
            
            if os.path.exists(site_mapping_path):
                # Load CSV properly
                site_mapping = pd.read_csv(site_mapping_path, low_memory=False)
                
                # Check columns
                required_cols = ['site_id', 'name']
                if all(col in site_mapping.columns for col in required_cols):
                    # Filter out ECOMM sites if code column exists
                    if 'code' in site_mapping.columns:
                        site_mapping = site_mapping[site_mapping['code'] != 'ECOMM'].copy()
                        
                    # Get unique site_id -> site_name mapping
                    site_id_to_name = site_mapping.groupby('site_id')['name'].first().to_dict()
                    if verbose:
                        print(f"  ✓ Loaded site mapping for {len(site_id_to_name)} sites")
                else:
                    if verbose:
                        print(f"  ⚠ Warning: Site mapping file missing required columns: {required_cols}")
                    site_id_to_name = {}
            else:
                if verbose:
                    print(f"  ⚠ Warning: Site mapping file not found at {site_mapping_path}, using site IDs only")
                site_id_to_name = {}
        except Exception as e:
            if verbose:
                print(f"  ⚠ Warning: Could not load site mapping: {e}, using site IDs only")
            site_id_to_name = {}
        
        # Group visits by customer and site
        # Note: visits dataframe uses 'usage_site_id' not 'site_id'
        site_col = 'usage_site_id' if 'usage_site_id' in visits.columns else 'site_id'
        
        if 'customer_id' in visits.columns and site_col in visits.columns:
            # Count visits per customer per site
            visit_counts = visits.groupby(['customer_id', site_col]).size().reset_index(name='visit_count')
            visit_counts = visit_counts.rename(columns={site_col: 'site_id'})  # Normalize to site_id
            
            # Create JSON for each customer
            site_visits_map = {}
            for customer_id, group in visit_counts.groupby('customer_id'):
                site_list = []
                for _, row in group.iterrows():
                    site_id = int(row['site_id'])
                    site_name = site_id_to_name.get(site_id, f"Site {site_id}")
                    site_list.append({
                        "site_id": site_id,
                        "site_name": site_name,
                        "visit_count": int(row['visit_count'])
                    })
                # Sort by visit count descending
                site_list.sort(key=lambda x: x['visit_count'], reverse=True)
                site_visits_map[customer_id] = json.dumps(site_list)
            
            # Map to predictions
            site_visits = predictions['customer_id'].map(site_visits_map).fillna('[]')
            
            if verbose:
                matched_count = (site_visits != '[]').sum()
                total_sites = visit_counts['site_id'].nunique()
                print(f"  ✓ Matched {matched_count:,} customers with site visit data")
                print(f"  ✓ Total unique sites: {total_sites}")
        else:
            if verbose:
                print("  ⚠ Warning: Missing required columns in visits data")
    
    except Exception as e:
        if verbose:
            print(f"  ✗ Error calculating site_visits: {e}")
            import traceback
            traceback.print_exc()
        site_visits = pd.Series('[]', index=predictions.index)
    
    return site_visits


def add_additional_features(predictions, snapshot_date, washbook_accounts, recurring, visits=None, verbose=True):
    """
    Add additional features to predictions:
    - snapshot_timestamp for identifying the snapshot
    - month, year from snapshot_date
    - is_active from washbook_accounts
    - revenue_at_risk from recurring plans (robust calculation)
    """
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    # Add snapshot_timestamp (for identifying which snapshot this row belongs to)
    predictions['snapshot_timestamp'] = f"{snapshot_date} 00:00:00"
    
    # Add month and year
    predictions['month'] = snapshot_dt.month
    predictions['year'] = snapshot_dt.year
    
    # Add is_active from washbook_accounts (customer_id is already composite in new data structure)
    # Updated Jan 2026: Match new data structure
    if verbose:
        print("\n  Adding is_active flag...")
    if 'is_active' in washbook_accounts.columns:
        # customer_id is already composite in new data structure
        active_accounts = washbook_accounts[washbook_accounts['is_active'] == 1]
        if 'customer_id' in predictions.columns and 'customer_id' in active_accounts.columns:
            active_customers = set(active_accounts['customer_id'].unique())
            predictions['is_active'] = predictions['customer_id'].isin(active_customers).astype(int)
            if verbose:
                active_count = predictions['is_active'].sum()
                print(f"  ✓ Marked {active_count:,} customers as active ({active_count/len(predictions)*100:.2f}%)")
        else:
            predictions['is_active'] = 0
            if verbose:
                print("  ⚠ Warning: Could not match washbook accounts, is_active set to 0")
    else:
        predictions['is_active'] = 0
        if verbose:
            print("  ⚠ Warning: No 'is_active' column in washbook_accounts, is_active set to 0")
    
    # Add revenue_at_risk from recurring plans (using robust calculation)
    if verbose:
        print("\n  Calculating revenue_at_risk...")
    predictions['revenue_at_risk'] = calculate_revenue_at_risk(predictions, recurring, verbose=verbose)
    
    # Add site_visits JSON
    if visits is not None:
        predictions['site_visits'] = calculate_site_visits(predictions, visits, verbose=verbose)
    else:
        predictions['site_visits'] = '[]'
        if verbose:
            print("  ⚠ Warning: No visits data provided, site_visits set to empty")
    
    # Legacy 5-segment assignment will be done later from SHAP drivers.
    # Initialize segment ID and confidence columns for now.
    from utils.config import LEGACY_SEGMENT_IDS
    for horizon in ['30d', '60d', '90d']:
        predictions[f'top_segment_id_{horizon}'] = ''
        # Initialize ID and confidence columns for all 5 segments
        # Format: seg1_id_{horizon}, seg1_conf_{horizon}, seg2_id_{horizon}, seg2_conf_{horizon}, etc.
        for idx, (seg_name, seg_id) in enumerate(LEGACY_SEGMENT_IDS.items(), start=1):
            predictions[f'seg{idx}_id_{horizon}'] = seg_id
            predictions[f'seg{idx}_conf_{horizon}'] = 0.0
    
    return predictions


def predict_batch(
    snapshot_date: str,
    mode: str = 'full',
    customer_ids: list = None,
    customer_ids_file: str = None,
    driver_threshold: float = DEFAULT_DRIVER_THRESHOLD,
    top_n_drivers: int = DEFAULT_TOP_N_DRIVERS,
    compute_for_all: bool = False,
    verbose: bool = False,
    use_average_segment_selection: bool = True,  # Use average instead of sum for segment selection (standard approach)
    model_type: str = 'active_recurring',  # Only option: active_recurring models (standard models removed)
    region: str = None,  # NEW: Region name for region-specific models
) -> pd.DataFrame:
    """
    Main prediction function supporting both full and customer_id batch modes.
    
    Args:
        snapshot_date: Snapshot date in YYYY-MM-DD format
        mode: 'full' (all customers) or 'batch' (specific customer IDs)
        customer_ids: List of customer IDs (for batch mode, by numeric customer_id)
        customer_ids_file: Path to file with customer IDs (for batch mode, by numeric customer_id)
        use_average_segment_selection: If True (default), uses AVERAGE of absolute SHAP values
                                      for segment selection instead of SUM. This gives all segments
                                      equal opportunity regardless of feature count. Confidence scores
                                      still use SUM (proportion of total impact). If False, uses SUM
                                      which favors segments with more features.
        customer_ids: List of composite customer_id values (customer_id:sales_device_id)
        customer_ids_file: Path to file with composite IDs (for batch mode)
        driver_threshold: Minimum probability to compute drivers
        top_n_drivers: Number of top drivers to include
        compute_for_all: Compute drivers for all customers (slower)
        region: Optional region name for region-specific models (e.g., 'SouthEast', 'West', 'NorthEast')
    
    Returns:
        DataFrame with predictions
    """
    print("=" * 80)
    print("BATCH CHURN PREDICTION")
    print("=" * 80)
    print(f"\nSnapshot Date: {snapshot_date}")
    print(f"Mode: {mode}")
    if region:
        print(f"🌍 Region: {region}")
    
    # Validate date format
    try:
        snapshot_dt = pd.to_datetime(snapshot_date)
        window_30d = snapshot_dt + timedelta(days=30)
        window_60d = snapshot_dt + timedelta(days=60)
        window_90d = snapshot_dt + timedelta(days=90)
        print(f"\n  Forecast windows:")
        print(f"    30-day: {snapshot_date} → {window_30d.strftime('%Y-%m-%d')}")
        print(f"    60-day: {snapshot_date} → {window_60d.strftime('%Y-%m-%d')}")
        print(f"    90-day: {snapshot_date} → {window_90d.strftime('%Y-%m-%d')}")
    except:
        print(f"\nERROR: Invalid date format. Use YYYY-MM-DD (e.g., 2025-01-11)")
        return None
    
    # Handle customer IDs for batch mode
    if mode == 'batch':
        # Prefer composite customer_id if provided
        if customer_ids_file:
            print(f"\n  Loading composite customer_id values from file: {customer_ids_file}")
            customer_ids = load_customer_ids_from_file(customer_ids_file)
            print(f"  ✓ Loaded {len(customer_ids):,} composite customer IDs")
        elif customer_ids:
            print(f"\n  Using {len(customer_ids):,} composite customer_id values from command line")
        elif customer_ids_file:
            print(f"\n  Loading customer IDs from file: {customer_ids_file}")
            customer_ids = load_customer_ids_from_file(customer_ids_file)
            print(f"  ✓ Loaded {len(customer_ids):,} customer IDs")
        elif customer_ids:
            print(f"\n  Using {len(customer_ids):,} customer IDs from command line")
        else:
            print("\nERROR: Batch mode requires one of: "
                  "--customer-unique-ids / --customer-unique-ids-file "
                  "or --customer-ids / --customer-ids-file")
            return None
    else:
        customer_ids = None
        customer_ids = None
        print(f"\n  Full batch mode: predicting for all customers")
    
    # Load data
    print(f"\n[STEP 1] Loading data...")
    visits, washbook_usage, billing, recurring, washbook_accounts, customer, activity_history = load_data(
        verbose=verbose, 
        apply_filters=True,
        region=region,
        require_active=False  # Allow manual snapshot-aware filtering
    )
    
    # Check data coverage
    max_visit = visits['visit_timestamp'].max()
    print(f"\n  Data coverage check:")
    print(f"    Latest visit: {max_visit.strftime('%Y-%m-%d')}")
    if max_visit < snapshot_dt:
        print(f"    ⚠️  WARNING: Latest data ({max_visit.strftime('%Y-%m-%d')}) is before snapshot date")
    
    # ----------------------------------------------------------------------------
    # ANTI-LEAKAGE & STATUS CORRECTION (For Historical Predictions)
    # ----------------------------------------------------------------------------
    # If predicting for a past date, we must ensure 'recurring' table reflects data KNOWN at that time.
    
    # 1. Filter recurring plans to those created BEFORE snapshot
    if 'recurring_created_date' in recurring.columns:
        original_rec_count = len(recurring)
        recurring = recurring[recurring['recurring_created_date'] <= snapshot_dt]
        if len(recurring) < original_rec_count:
            print(f"\n  LEAKAGE FIX: Removed {original_rec_count - len(recurring):,} future recurring plans")
            
    # 2. STATUS CORRECTION: Update recurring status to match snapshot time
    if len(activity_history) > 0 and 'washbook_recurring_status_id' in recurring.columns:
        print(f"  STATUS FIX: Patching recurring status keys to match snapshot date ({snapshot_date})...")
        status_df = get_status_at_snapshot(activity_history, snapshot_date)
        
        status_subset = status_df[['customer_id', 'washbook_recurring_status_id']].copy()
        status_subset = status_subset.rename(columns={'washbook_recurring_status_id': 'status_at_snapshot'})
        
        recurring = recurring.merge(status_subset, on='customer_id', how='left')
        mask = recurring['status_at_snapshot'].notna()
        recurring.loc[mask, 'washbook_recurring_status_id'] = recurring.loc[mask, 'status_at_snapshot']
        recurring = recurring.drop(columns=['status_at_snapshot'])
        
        print(f"  ✓ Patched status for {mask.sum():,} recurring plans")

    # Compute features (with performance tracking)
    print(f"\n[STEP 2] Computing features...")
    start_time = time.time()
    features = compute_features(snapshot_date, visits, washbook_usage, billing,
                                recurring, washbook_accounts, customer, verbose=verbose)
    feature_time = time.time() - start_time
    print(f"  ⏱ Feature engineering took {feature_time:.1f} seconds")
    
    # Filter to eligible customers (Active Recurring + Active Washbook) at SNAPSHOT DATE
    print(f"\n[STEP 2.1] Filtering to eligible customers (Active Recurring + Washbook) at {snapshot_date}...")
    
    # Use reconstruction logic form snapshot_utils
    eligible_customer_ids = get_eligible_customers_at_snapshot(activity_history, washbook_accounts, snapshot_date, verbose=verbose)
    
    if len(eligible_customer_ids) == 0:
        print(f"  ⚠️ WARNING: No eligible customers found at {snapshot_date}!")
        return None
        
    print(f"  ✓ Found {len(eligible_customer_ids):,} eligible customers")
    
    # Filter features
    initial_count = len(features)
    if 'customer_id' in features.columns:
        features = features[features['customer_id'].isin(eligible_customer_ids)].copy()
    else:
        print("  ⚠ WARNING: customer_id column not found in features")
        return None
    
    filtered_count = len(features)
    print(f"  ✓ Filtered to {filtered_count:,} features (from {initial_count:,} total)")
    
    # Filter by customer IDs if in batch mode
    if mode == 'batch':
        if customer_ids:
            print(f"\n[STEP 2.5] Filtering to specified customer_id values...")
            features = filter_features_by_customer_ids(features, customer_ids)
        else:
            print("\nERROR: Batch mode requested but no customer IDs provided")
            return None
        
        if len(features) == 0:
            print("\nERROR: No customers found after filtering")
            return None
    
    # Load models (active_recurring only - standard models removed)
    print(f"\n[STEP 3] Loading trained models...")
    
    # Determine model paths based on region
    if region:
        print(f"    🌍 Using region-specific models for: {region}")
        # Use region-specific models
        models_30d_dir = get_region_model_dir(region, 30)
        models_60d_dir = get_region_model_dir(region, 60)
        models_90d_dir = get_region_model_dir(region, 90)
        models_base_dir = os.path.join(MODELS_DIR, region)
        
        model_30d_path = os.path.join(models_30d_dir, 'final_model_30d.pkl')
        model_60d_path = os.path.join(models_60d_dir, 'final_model_60d.pkl')
        model_90d_path = os.path.join(models_90d_dir, 'final_model_90d.pkl')
        feature_scaler_path = os.path.join(models_base_dir, 'feature_scaler.pkl')
        feature_names_path = os.path.join(models_base_dir, 'final_feature_names.pkl')
    else:
        # Use active_recurring models (only option)
        model_30d_path = os.path.join(MODELS_30D_DIR, 'active_recurring', 'final_model_30d_active_recurring.pkl')
        model_60d_path = os.path.join(MODELS_60D_DIR, 'active_recurring', 'final_model_60d_active_recurring.pkl')
        model_90d_path = os.path.join(MODELS_90D_DIR, 'active_recurring', 'final_model_90d_active_recurring.pkl')
        feature_scaler_path = os.path.join(MODELS_DIR, 'active_recurring', 'feature_scaler_active_recurring.pkl')
        feature_names_path = os.path.join(MODELS_DIR, 'active_recurring', 'final_feature_names_active_recurring.pkl')
        print(f"    Using active_recurring models (matches 19k active recurring customer set)")
    
    if not os.path.exists(model_30d_path):
        print(f"ERROR: Model file not found: {model_30d_path}")
        return None
    
    with open(model_30d_path, 'rb') as f:
        model_30d = pickle.load(f)
    print(f"    ✓ Loaded 30-day model")
    
    with open(model_60d_path, 'rb') as f:
        model_60d = pickle.load(f)
    print(f"    ✓ Loaded 60-day model")
    
    with open(model_90d_path, 'rb') as f:
        model_90d = pickle.load(f)
    print(f"    ✓ Loaded 90-day model")
    
    with open(feature_names_path, 'rb') as f:
        feature_names = pickle.load(f)
    print(f"    ✓ Loaded feature names ({len(feature_names)} features)")
    
    with open(feature_scaler_path, 'rb') as f:
        scaler = pickle.load(f)
    print(f"    ✓ Loaded feature scaler")
    
    # Align features
    print(f"\n[STEP 4] Aligning features with model requirements...")
    missing_features = []
    for feat in feature_names:
        if feat not in features.columns:
            features[feat] = 0
            missing_features.append(feat)
    
    if missing_features:
        print(f"    ⚠ Added {len(missing_features)} missing features (set to 0)")
    
    X = features[feature_names].values
    
    # Get customer identifiers (using composite key if available)
    if 'customer_id' in features.columns:
        customer_ids = features['customer_id'].values
    else:
        customer_ids = features['customer_id'].astype(str).values
    
    # Scale features
    X_scaled = scaler.transform(X)
    
    # Predict (optimized - all models predict in parallel where possible)
    print(f"\n[STEP 5] Generating predictions...")
    start_time = time.time()
    y_30d_prob = model_30d.predict_proba(X_scaled)[:, 1]
    y_60d_prob = model_60d.predict_proba(X_scaled)[:, 1]
    y_90d_prob = model_90d.predict_proba(X_scaled)[:, 1]
    predict_time = time.time() - start_time
    print(f"  ⏱ Model predictions took {predict_time:.1f} seconds")
    
    # Assign risk categories
    risk_30d = np.array([assign_risk_category(p) for p in y_30d_prob])
    risk_60d = np.array([assign_risk_category(p) for p in y_60d_prob])
    risk_90d = np.array([assign_risk_category(p) for p in y_90d_prob])
    
    # Create base predictions DataFrame (with composite key support)
    predictions = pd.DataFrame({
        'customer_id': customer_ids,
        'churn_30d_probability': y_30d_prob,
        'churn_30d_risk_category': risk_30d,
        'churn_60d_probability': y_60d_prob,
        'churn_60d_risk_category': risk_60d,
        'churn_90d_probability': y_90d_prob,
        'churn_90d_risk_category': risk_90d
    })
    
    print(f"    ✓ Generated predictions for {len(predictions):,} customers")
    print(f"\n  Prediction Summary:")
    print(f"    30-day average: {y_30d_prob.mean():.2%}")
    print(f"    60-day average: {y_60d_prob.mean():.2%}")
    print(f"    90-day average: {y_90d_prob.mean():.2%}")
    
    # Compute drivers
    print(f"\n[STEP 6] Computing churn drivers...")
    
    # Identify customers for driver computation
    if compute_for_all:
        high_risk_indices_30d = np.arange(len(predictions))
        high_risk_indices_60d = np.arange(len(predictions))
        high_risk_indices_90d = np.arange(len(predictions))
        print(f"  Computing drivers for ALL customers ({len(predictions):,})")
    else:
        high_risk_indices_30d = np.where(y_30d_prob >= driver_threshold)[0]
        high_risk_indices_60d = np.where(y_60d_prob >= driver_threshold)[0]
        high_risk_indices_90d = np.where(y_90d_prob >= driver_threshold)[0]
        print(f"  Computing drivers for high-risk customers (prob >= {driver_threshold}):")
        print(f"    30-day: {len(high_risk_indices_30d):,}")
        print(f"    60-day: {len(high_risk_indices_60d):,}")
        print(f"    90-day: {len(high_risk_indices_90d):,}")
    
    # Initialize driver columns
    for model_type in ['30d', '60d', '90d']:
        for rank in range(1, top_n_drivers + 1):
            predictions[f'driver_{model_type}_top_{rank}_feature'] = ''
            predictions[f'driver_{model_type}_top_{rank}_value'] = np.nan
            predictions[f'driver_{model_type}_top_{rank}_shap'] = np.nan
            predictions[f'driver_{model_type}_top_{rank}_impact'] = np.nan
        predictions[f'driver_{model_type}_explanation'] = ''
    
    # Compute SHAP values
    # If compute_for_all is True, we compute for everyone (expensive).
    # If False (default), we only compute for high-risk customers to save time.
    # Note: Segment assignment uses SHAP values if available. If we don't compute them for low-risk,
    # segment assignment will fallback to rule-based logic for those customers.
    
    print(f"\n  Calculating SHAP values...")
    shap_start_time = time.time()
    
    if compute_for_all:
        print(f"  Note: Computing SHAP for ALL {len(predictions):,} customers (compute_for_all=True)")
        # Compute for all
        shap_values_30d = compute_shap_values(model_30d, X_scaled, feature_names, show_progress=True)
        shap_values_60d = compute_shap_values(model_60d, X_scaled, feature_names, show_progress=True)
        shap_values_90d = compute_shap_values(model_90d, X_scaled, feature_names, show_progress=True)
    else:
        # Optimization: Only compute SHAP for unique high-risk customers across any horizon
        # This significantly reduces computation time if high-risk % is low
        
        # 1. Identify union of all customers who need SHAP (high risk in 30d OR 60d OR 90d)
        high_risk_union_indices = np.union1d(high_risk_indices_30d, high_risk_indices_60d)
        high_risk_union_indices = np.union1d(high_risk_union_indices, high_risk_indices_90d)
        
        unique_count = len(high_risk_union_indices)
        print(f"  Optimization: Computing SHAP only for {unique_count:,} unique at-risk customers")
        print(f"  (Skipping {len(predictions) - unique_count:,} low-risk customers)")
        
        if unique_count == 0:
            shap_values_30d = None
            shap_values_60d = None
            shap_values_90d = None
        elif unique_count == len(X_scaled):
             # If everyone is at risk, just compute all
             shap_values_30d = compute_shap_values(model_30d, X_scaled, feature_names, show_progress=True)
             shap_values_60d = compute_shap_values(model_60d, X_scaled, feature_names, show_progress=True)
             shap_values_90d = compute_shap_values(model_90d, X_scaled, feature_names, show_progress=True)
        else:
            # Initialize with NaNs/Zeroes
            # TreeExplainer outputs (n_samples, n_features)
            n_features = X_scaled.shape[1]
            n_samples = X_scaled.shape[0]
            
            # Helper to compute partial
            def compute_partial_shap(model, X_full, indices):
                X_subset = X_full[indices]
                values_subset = compute_shap_values(model, X_subset, feature_names, show_progress=False)
                
                # Create full array with zeros (or NaNs?)
                # Zeros is safer for downstream additive ops, but might be misleading.
                # However, since we only use these for drivers/segments of high-risk customers, 
                # zeros for low-risk customers is acceptable (they won't be queried for drivers).
                values_full = np.zeros((n_samples, n_features))
                values_full[indices] = values_subset
                return values_full

            print(f"    Computing 30d SHAP subset...")
            shap_values_30d = compute_partial_shap(model_30d, X_scaled, high_risk_union_indices)
            
            print(f"    Computing 60d SHAP subset...")
            shap_values_60d = compute_partial_shap(model_60d, X_scaled, high_risk_union_indices)
            
            print(f"    Computing 90d SHAP subset...")
            shap_values_90d = compute_partial_shap(model_90d, X_scaled, high_risk_union_indices)

    total_shap_time = time.time() - shap_start_time
    print(f"  ⏱ SHAP calculation took {total_shap_time:.1f} seconds")
    
    # Compute drivers for each model, reusing the precomputed SHAP values
    models = {
        '30d': (model_30d, high_risk_indices_30d, shap_values_30d),
        '60d': (model_60d, high_risk_indices_60d, shap_values_60d),
        '90d': (model_90d, high_risk_indices_90d, shap_values_90d)
    }
    
    # Note: Segment score columns removed - segments are now assigned via behavior rules, not SHAP scores
    
    # Compute drivers with performance tracking
    driver_start_time = time.time()
    for model_type, (model, indices, shap_values_full) in models.items():
        if len(indices) > 0:
            print(f"\n  Computing {model_type} model drivers...")
            model_start = time.time()
            drivers = compute_drivers_for_customers(
                model, X_scaled, feature_names, features,
                indices, top_n=top_n_drivers, model_type=model_type,
                shap_values_full=shap_values_full
            )
            model_time = time.time() - model_start
            print(f"    ⏱ {model_type} drivers computed in {model_time:.1f} seconds")
            
            # Add drivers and segment scores to predictions
            if len(drivers) > 0:
                for customer_idx, driver_info in drivers.items():
                    # Driver details
                    driver_dict = driver_info['driver_dict']
                    for key, value in driver_dict.items():
                        predictions.loc[customer_idx, f'driver_{model_type}_{key}'] = value
                    predictions.loc[customer_idx, f'driver_{model_type}_explanation'] = driver_info['explanation']
    
                    # Note: Segment scores removed - segments are now assigned via behavior rules, not SHAP scores
    
    total_driver_time = time.time() - driver_start_time
    print(f"\n  ⏱ Total driver computation time (excluding SHAP precomputation): {total_driver_time:.1f} seconds")
    
    # Add additional features
    print(f"\n[STEP 7] Adding additional features...")
    predictions = add_additional_features(predictions, snapshot_date, washbook_accounts, recurring, visits=visits, verbose=True)
    print(f"    ✓ Added month, year, is_active, revenue_at_risk columns")
    
    # Assign segments using rule-based hierarchical logic (NO SHAP for assignment)
    print(f"\n[STEP 8] Assigning segments using rule-based hierarchical logic...")
    from prediction.segment_assignment import assign_segments_rule_based
    from utils.config import SEGMENT_ASSIGNMENT_THRESHOLDS
    
    # Merge all features into predictions DataFrame (needed for rule-based segment assignment)
    # Features DataFrame contains all computed features needed for segment rules
    if 'customer_id' in features.columns and 'customer_id' in predictions.columns:
        # Get all feature columns (exclude customer_id to avoid duplicate)
        feature_cols = [col for col in features.columns if col != 'customer_id' and col not in predictions.columns]
        if feature_cols:
            features_to_merge = features[['customer_id'] + feature_cols]
            predictions = predictions.merge(features_to_merge, on='customer_id', how='left')
            if verbose:
                print(f"    ✓ Merged {len(feature_cols)} features for hybrid segment assignment")
        else:
            if verbose:
                print(f"    ✓ All features already present in predictions DataFrame")
    
    # Use hybrid SHAP + rule-based segment assignment
    from prediction.segment_assignment_hybrid import assign_segments_hybrid_shap_rules
    
    # Bundle SHAP values for assignment
    shap_values_dict = {
        '30d': shap_values_30d,
        '60d': shap_values_60d,
        '90d': shap_values_90d
    }
    
    predictions = assign_segments_hybrid_shap_rules(
        predictions,
        shap_values_dict=shap_values_dict,
        feature_names=feature_names,
        horizons=['30d', '60d', '90d'],
        use_relaxed_rules=True,  # Use relaxed rules for better distribution
        verbose=verbose
    )
    
    # Sort by churn probability
    predictions = predictions.sort_values('churn_30d_probability', ascending=False)
    
    # Add region_id if available
    if region:
        predictions['region_id'] = region
    else:
        # If no region specified, look for it in customer data or default to 'All'
        if 'region' in predictions.columns:
            predictions['region_id'] = predictions['region']
        else:
            predictions['region_id'] = 'All'
    
    # Filter output columns (keep only final predictions, drivers, segments, and metadata)
    # This removes all intermediate engineered features to keep the file size manageable
    columns_to_keep = [
        'customer_id',
        'churn_30d_probability', 'churn_30d_risk_category',
        'churn_60d_probability', 'churn_60d_risk_category',
        'churn_90d_probability', 'churn_90d_risk_category',
        'snapshot_timestamp', 'month', 'year',
        'region_id',  # Added region_id
        'is_active', 'revenue_at_risk',
        'site_visits',
        'top_segment_id_30d', 'top_segment_id_60d', 'top_segment_id_90d'
    ]
    
    # Add driver columns
    for horizon in ['30d', '60d', '90d']:
        columns_to_keep.append(f'driver_{horizon}_explanation')
        for i in range(1, 6):
            columns_to_keep.extend([
                f'driver_{horizon}_top_{i}_feature',
                f'driver_{horizon}_top_{i}_value',
                f'driver_{horizon}_top_{i}_shap',
                f'driver_{horizon}_top_{i}_impact'
            ])
            
    # Add segment confidence columns
    for horizon in ['30d', '60d', '90d']:
        for i in range(1, 6):
            columns_to_keep.extend([
                f'seg{i}_id_{horizon}', 
                f'seg{i}_conf_{horizon}'
            ])
            
    # Filter columns (intersection with existing columns)
    final_cols = [col for col in columns_to_keep if col in predictions.columns]
    predictions = predictions[final_cols]
    print(f"    ✓ Filtered to {len(final_cols)} final columns (removed engineered features)")
    
    # Save (append to single file for all snapshots)
    # Use region-specific output directory if region is specified
    if region:
        output_dir = get_region_output_dir(region)
    else:
        output_dir = OUTPUTS_PREDICTIONS_DIR
    
    os.makedirs(output_dir, exist_ok=True)
    mode_suffix = f"_{mode}" if mode == 'batch' else ""
    output_file = os.path.join(output_dir, f'churn_predictions_with_drivers{mode_suffix}.csv')
    
    # Track number of new rows for reporting
    new_rows_count = len(predictions)
    
    # Append to existing file if it exists, otherwise create new
    if os.path.exists(output_file):
        existing_df = pd.read_csv(output_file, low_memory=False)
        # Remove unwanted columns from existing file too
        existing_columns_to_drop = []
        if 'sales_device_id' in existing_df.columns:
            existing_columns_to_drop.append('sales_device_id')
        for horizon in ['30d', '60d', '90d']:
            if f'segment_explanation_{horizon}' in existing_df.columns:
                existing_columns_to_drop.append(f'segment_explanation_{horizon}')
            if f'top_segment_{horizon}' in existing_df.columns:
                existing_columns_to_drop.append(f'top_segment_{horizon}')
            if f'top_segment_confidence_{horizon}' in existing_df.columns:
                existing_columns_to_drop.append(f'top_segment_confidence_{horizon}')
            # Remove old SEG001-SEG005_confidence columns (replaced by seg1-seg5_id and seg1-seg5_conf)
            for seg_id in ['SEG001', 'SEG002', 'SEG003', 'SEG004', 'SEG005']:
                old_col = f'{seg_id}_confidence_{horizon}'
                if old_col in existing_df.columns:
                    existing_columns_to_drop.append(old_col)
        
        # Rename customer_id to customer_id if it exists
        if 'customer_id' in existing_df.columns and 'customer_id' not in existing_df.columns:
            existing_df = existing_df.rename(columns={'customer_id': 'customer_id'})
        
        if existing_columns_to_drop:
            existing_df = existing_df.drop(columns=existing_columns_to_drop)
        
        # Check if this snapshot already exists
        if 'snapshot_timestamp' in existing_df.columns:
            existing_snapshots = existing_df['snapshot_timestamp'].str[:10].unique()  # Get date part
            if snapshot_date in existing_snapshots:
                print(f"  ⚠ Warning: Snapshot {snapshot_date} already exists. Updating existing rows...")
                # Remove existing rows for this snapshot
                existing_df = existing_df[~existing_df['snapshot_timestamp'].str.startswith(snapshot_date)]
        
        # Append new rows
        predictions = pd.concat([existing_df, predictions], ignore_index=True)
        print(f"  ✓ Appended to existing file")
    else:
        print(f"  ✓ Creating new file")
    
    # Sort by snapshot_timestamp (newest first) and then by churn probability
    if 'snapshot_timestamp' in predictions.columns:
        predictions = predictions.sort_values(['snapshot_timestamp', 'churn_30d_probability'], 
                                             ascending=[False, False])
    
    # Optimize CSV writing - use faster compression or chunking for large files
    start_time = time.time()
    predictions.to_csv(output_file, index=False, encoding='utf-8')
    save_time = time.time() - start_time
    print(f"  ⏱ File save took {save_time:.1f} seconds")
    
    print(f"\n[STEP 8] ✓ Predictions saved to:")
    print(f"  {output_file}")
    print(f"  Total rows: {len(predictions):,} (including {new_rows_count:,} new rows for snapshot {snapshot_date})")
    
    print("\n" + "=" * 80)
    print("PREDICTION COMPLETE!")
    print("=" * 80)
    
    return predictions


def main():
    """
    Main entry point for batch prediction.
    
    Supports:
    - Full batch mode: Predict for all active recurring customers
    - Batch mode: Predict for specific customer IDs
    - Model type selection: standard or active_recurring models
    """
    parser = argparse.ArgumentParser(
        description='Batch Churn Prediction - Predicts churn for active recurring customers',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full batch (auto-detects latest date, active_recurring models)
  python prediction/predict_batch.py --model-type active_recurring

  # Full batch with specific date
  python prediction/predict_batch.py --snapshot-date 2025-12-22 --model-type active_recurring

  # Full batch with region-specific models
  python prediction/predict_batch.py --snapshot-date 2025-12-22 --region SouthEast

  # Batch mode with customer IDs
  python prediction/predict_batch.py --mode batch --customer-ids "123:1001,456:1002"
        """
    )
    parser.add_argument('--snapshot-date', type=str, default=None,
                       help='Snapshot date in YYYY-MM-DD format. If not provided, auto-detects latest available date minus 90 days')
    parser.add_argument('--mode', choices=['full', 'batch'], default='full',
                       help='Prediction mode: full (all customers) or batch (specific customer IDs)')
    parser.add_argument('--customer-ids', type=str, default=None,
                       help='Comma-separated list of NUMERIC customer IDs (for batch mode, legacy)')
    parser.add_argument('--customer-ids-file', type=str, default=None,
                       help='Path to file with NUMERIC customer IDs (CSV, JSON, or text file)')
    parser.add_argument('--customer-unique-ids', type=str, default=None,
                       help='Comma-separated list of composite customer_id values '
                            '(customer_id:sales_device_id) for batch mode')
    parser.add_argument('--customer-unique-ids-file', type=str, default=None,
                       help='Path to file with customer_id values (CSV with customer_id '
                            'column, JSON, or text file)')
    parser.add_argument('--driver-threshold', type=float, default=DEFAULT_DRIVER_THRESHOLD,
                       help=f'Minimum probability to compute drivers (default: {DEFAULT_DRIVER_THRESHOLD})')
    parser.add_argument('--top-n-drivers', type=int, default=DEFAULT_TOP_N_DRIVERS,
                       help=f'Number of top drivers to include (default: {DEFAULT_TOP_N_DRIVERS})')
    parser.add_argument('--compute-for-all', action='store_true',
                       help='Compute drivers for all customers (slower, default: only high-risk)')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose output for feature engineering')
    parser.add_argument('--use-sum-segment-selection', action='store_true',
                       help='Use SUM of SHAP values for segment selection (default: uses AVERAGE)')
    
    parser.add_argument('--model-type', type=str, choices=['active_recurring'],
                       default='active_recurring',
                       help='Model type to use: "active_recurring" (only option - standard models removed)')
    
    parser.add_argument('--region', type=str, default=None,
                       help='Region name for region-specific models and filtering (e.g., SouthEast, West, NorthEast). '
                            'If specified, uses region-specific models and filters data to that region.')
    
    args = parser.parse_args()
    
    # Auto-detect latest snapshot date if not provided
    snapshot_date = args.snapshot_date
    if snapshot_date is None:
        print("\n[Auto-detecting latest snapshot date from data...]")
        from data_processing.load_data import load_data
        visits, washbook_usage, billing, recurring, washbook_accounts, customer, _ = load_data(verbose=False, apply_filters=True)
        
        # Find latest date across all data sources
        latest_dates = []
        if len(visits) > 0 and 'visit_timestamp' in visits.columns:
            latest_dates.append(visits['visit_timestamp'].max())
        if len(billing) > 0 and 'billing_timestamp' in billing.columns:
            latest_dates.append(billing['billing_timestamp'].max())
        
        if latest_dates:
            overall_latest = max([d for d in latest_dates if pd.notna(d)])
            # For prediction, use the latest available date (no need to subtract days)
            snapshot_date = overall_latest.strftime('%Y-%m-%d')
            print(f"  ✓ Latest data date: {overall_latest.strftime('%Y-%m-%d')}")
            print(f"  ✓ Using snapshot date: {snapshot_date} (latest available)")
        else:
            print("  ⚠️  ERROR: Could not determine latest date from data")
            print("  Please provide --snapshot-date explicitly")
            sys.exit(1)
    
    # Parse customer IDs if provided
    customer_ids = None
    if args.customer_ids:
        customer_ids = parse_customer_ids(args.customer_ids)
    
    # Run prediction
    predictions = predict_batch(
        snapshot_date=snapshot_date,
        mode=args.mode,
        customer_ids=customer_ids,
        customer_ids_file=args.customer_ids_file,
        driver_threshold=args.driver_threshold,
        top_n_drivers=args.top_n_drivers,
        compute_for_all=args.compute_for_all,
        verbose=args.verbose,
        use_average_segment_selection=not args.use_sum_segment_selection,  # Default to True (average), unless --use-sum is specified
        model_type=args.model_type,
        region=args.region  # NEW: Pass region parameter for region-specific models
    )
    
    if predictions is not None and len(predictions) > 0:
        print(f"\n✅ Predictions completed: {len(predictions):,} customers")
    else:
        print("\n❌ No predictions generated")
        sys.exit(1)


if __name__ == '__main__':
    main()

