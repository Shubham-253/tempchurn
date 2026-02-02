"""
Predictive Churn Labeling (V2 - Updated for customer_id)
=========================================================

Generates churn labels based on ACTUAL FUTURE BEHAVIOR.
Updated to use customer_id directly (no customer_unique_id).

Key Principle: 
- Label = "Did customer have NO activity in future window?" (binary)
- Model learns: "What behaviors predict this outcome?"
- Simple, objective definition based on actual future activity
"""

import pandas as pd
import numpy as np
from datetime import timedelta
from data_processing.snapshot_utils import get_status_at_snapshot


def generate_predictive_labels(snapshot_date, visits, washbook_usage, billing, 
                               customer, activity_history=None, horizon='60d'):
    """
    Generate predictive churn labels based on ACTUAL FUTURE ACTIVITY and STATUS CHANGE.
    
    Updated Jan 2026:
    - Supports 'activity_history' to check for explicit cancellation (Active -> Cancelled).
    
    Args:
        snapshot_date: Snapshot date string (YYYY-MM-DD)
        visits: DataFrame with visit data (customer_id, visit_timestamp)
        washbook_usage: Not used
        billing: DataFrame with billing history
        customer: DataFrame with customer master data
        activity_history: Optional DataFrame with recurring activity history
        horizon: Prediction horizon ('30d', '60d', '90d')
    
    Returns:
        DataFrame with columns:
        - customer_id (composite key)
        - churn_30d, churn_60d, churn_90d (binary labels: 1 = churned, 0 = active)
    """
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    # Get all customers at snapshot
    customers_at_snapshot = customer[customer['created_date'] <= snapshot_dt][
        ['customer_id']
    ].copy()
    
    labels_df = customers_at_snapshot.copy()
    
    # Helper function to create active customer set from transactional data
    def create_active_customer_set(df, timestamp_col, window_start, window_end):
        """Create set of active customer_ids in the window."""
        if len(df) == 0:
            return set()
        
        window_df = df[
            (df[timestamp_col] > window_start) & 
            (df[timestamp_col] <= window_end)
        ].copy()
        
        if len(window_df) == 0:
            return set()
        
        if 'customer_id' in window_df.columns:
            return set(window_df['customer_id'].unique())
        else:
            return set()
    
    # For each horizon, determine who was active in the future window
    for h in ['30d', '60d', '90d']:
        h_days = int(h.replace('d', ''))
        window_end = snapshot_dt + timedelta(days=h_days)
        
        # 1. PASSIVE CHURN CHECK (No Activity)
        # Find customers who had ANY activity in the future window
        visits_active = create_active_customer_set(
            visits, 'visit_timestamp', snapshot_dt, window_end
        )
        billing_active = create_active_customer_set(
            billing, 'billing_timestamp', snapshot_dt, window_end
        )
        
        # Active based on behavior = had any activity (visit OR billing)
        behaviorally_active = visits_active | billing_active
        
        # 2. EXPLICIT CHURN CHECK (Status Change)
        status_active_ids = set()
        has_history = False
        
        if activity_history is not None and len(activity_history) > 0:
            has_history = True
            # Get status at END of window
            # If they are Active (1) at end of window, they are "Contractually Active"
            # User Definition: Status 2 (Issue), 4 (Issue), 7 (Cancelled) are CHURN.
            # Only Status 1 (Active) is NON-CHURN.
            status_at_window_end = get_status_at_snapshot(activity_history, window_end)
            
            # Identify customers who are Active (1) at window end
            active_status_df = status_at_window_end[status_at_window_end['washbook_recurring_status_id'] == 1]
            status_active_ids = set(active_status_df['customer_id'].unique())
            
        # COMBINE LABELS
        if has_history:
            # Logic: Churn if customer is NOT in the active_status_set at window end
            # This covers:
            # - Status 7 (Cancelled)
            # - Status 2, 4 (Payment Issues)
            # - No status (Explicitly lost plan)
            labels_df[f'churn_{h}'] = (
                ~labels_df['customer_id'].isin(status_active_ids)
            ).astype(int)
        else:
            # Fallback to behavior churn if no history (legacy/safety)
            labels_df[f'churn_{h}'] = (
                ~labels_df['customer_id'].isin(behaviorally_active)
            ).astype(int)
    
    return labels_df


def analyze_label_distribution(labels_df, features_df=None):
    """
    Analyze the churn label distribution and provide insights.
    
    Updated: Uses customer_id directly.
    
    Args:
        labels_df: DataFrame with churn labels
        features_df: Optional DataFrame with features for correlation analysis
    
    Returns:
        Dictionary with analysis results
    """
    analysis = {}
    
    for h in ['30d', '60d', '90d']:
        col = f'churn_{h}'
        if col in labels_df.columns:
            churn_count = labels_df[col].sum()
            total = len(labels_df)
            churn_rate = labels_df[col].mean()
            
            analysis[h] = {
                'churn_count': int(churn_count),
                'total': int(total),
                'churn_rate': float(churn_rate),
                'active_rate': float(1 - churn_rate)
            }
            
            # If features provided, check correlation with days inactive
            if features_df is not None and 'days_since_last_visit' in features_df.columns:
                merged = labels_df.merge(
                    features_df[['customer_id', 'days_since_last_visit']],
                    on='customer_id',
                    how='left'
                )
                
                # Check churn rate by inactivity level
                for threshold in [30, 60, 90, 180]:
                    mask = merged['days_since_last_visit'] >= threshold
                    if mask.sum() > 0:
                        inactive_churn_rate = merged.loc[mask, col].mean()
                        analysis[h][f'inactive_{threshold}d_churn_rate'] = float(inactive_churn_rate)
                        analysis[h][f'inactive_{threshold}d_count'] = int(mask.sum())
    
    return analysis
