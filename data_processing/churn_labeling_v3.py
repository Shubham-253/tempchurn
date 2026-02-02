"""
True Churn Labeling (V3 - Updated Jan 2026)
============================================

Generates churn labels based on TRUE CHURN BEHAVIOR.
Updated for new data structure using customer_id instead of customer_unique_id.

Key Principle: 
- True Churn = Customer was active BEFORE a cutoff date but NOT active AFTER
- This captures actual churn behavior (stopped coming), not just temporary inactivity
- Still supports 30d/60d/90d prediction horizons for model training
"""

import pandas as pd
import numpy as np
from datetime import timedelta


def get_churned_customers_at_cutoff(cutoff_date, visits_df, washbook_usage_df=None, billing_df=None):
    """
    Identify customers who truly churned at a specific cutoff date.
    
    Definition: Customers who had activity BEFORE the cutoff date but NO activity AFTER.
    This is true churn - they were active, then stopped coming.
    
    Updated: Uses customer_id directly (no customer_unique_id needed).
    
    Args:
        cutoff_date: Date string (YYYY-MM-DD) - cutoff date for churn detection
        visits_df: DataFrame with customer_id and visit_timestamp
        washbook_usage_df: Optional DataFrame with washbook usage data
        billing_df: Optional DataFrame with billing data
    
    Returns:
        Set of customer_ids who churned at this cutoff date
    """
    cutoff_dt = pd.to_datetime(cutoff_date)
    
    # Get customers active before cutoff
    visits_before = visits_df[visits_df['visit_timestamp'] < cutoff_dt]
    customers_before = set(visits_before['customer_id'].unique())
    
    # Also check washbook and billing if provided
    if washbook_usage_df is not None and len(washbook_usage_df) > 0:
        washbook_before = washbook_usage_df[washbook_usage_df['usage_timestamp'] < cutoff_dt]
        if 'customer_id' in washbook_before.columns:
            customers_before.update(washbook_before['customer_id'].unique())
    
    if billing_df is not None and len(billing_df) > 0:
        billing_before = billing_df[billing_df['billing_timestamp'] < cutoff_dt]
        if 'customer_id' in billing_before.columns:
            customers_before.update(billing_before['customer_id'].unique())
    
    # Get customers active after cutoff
    visits_after = visits_df[visits_df['visit_timestamp'] >= cutoff_dt]
    customers_after = set(visits_after['customer_id'].unique())
    
    if washbook_usage_df is not None and len(washbook_usage_df) > 0:
        washbook_after = washbook_usage_df[washbook_usage_df['usage_timestamp'] >= cutoff_dt]
        if 'customer_id' in washbook_after.columns:
            customers_after.update(washbook_after['customer_id'].unique())
    
    if billing_df is not None and len(billing_df) > 0:
        billing_after = billing_df[billing_df['billing_timestamp'] >= cutoff_dt]
        if 'customer_id' in billing_after.columns:
            customers_after.update(billing_after['customer_id'].unique())
    
    # True churn = had activity before but not after
    churned_customers = customers_before - customers_after
    
    return churned_customers


def generate_true_churn_labels(snapshot_date, visits, washbook_usage=None, billing=None, 
                               customer=None, horizon='60d'):
    """
    Generate churn labels based on TRUE CHURN BEHAVIOR.
    
    Updated: Uses customer_id directly (already composite key).
    
    For each horizon (30d, 60d, 90d):
    - Check if customer churned by snapshot + horizon days
    - Churn = Customer was active before (snapshot + horizon) but not after
    - This captures actual churn, not just temporary inactivity
    
    Args:
        snapshot_date: Snapshot date string (YYYY-MM-DD) - prediction point
        visits: DataFrame with visit data (must have customer_id and visit_timestamp)
        washbook_usage: Optional DataFrame with washbook usage data
        billing: Optional DataFrame with billing history
        customer: Optional DataFrame with customer master data
        horizon: Prediction horizon ('30d', '60d', '90d') - kept for compatibility
    
    Returns:
        DataFrame with columns:
        - customer_id (composite key)
        - churn_30d, churn_60d, churn_90d (binary labels: 1 = truly churned, 0 = not churned)
    """
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    # Ensure visits has customer_id
    if 'customer_id' not in visits.columns:
        raise ValueError("visits must have customer_id column")
    
    # ------------------------------------------------------------------
    # Determine eligibility: customers with recent activity before snapshot
    # ------------------------------------------------------------------
    lookback_days = 60  # recommended default; can be parameterized
    window_start = snapshot_dt - timedelta(days=lookback_days)
    
    # Start with recent activity from visits
    recent_activity_ids = set()
    if len(visits) > 0:
        if not pd.api.types.is_datetime64_any_dtype(visits['visit_timestamp']):
            visits = visits.copy()
            visits['visit_timestamp'] = pd.to_datetime(visits['visit_timestamp'])
        visits_recent = visits[
            (visits['visit_timestamp'] > window_start) &
            (visits['visit_timestamp'] <= snapshot_dt)
        ]
        recent_activity_ids.update(visits_recent['customer_id'].unique())
    
    # Include recent washbook activity if available
    if washbook_usage is not None and len(washbook_usage) > 0:
        wb = washbook_usage.copy()
        if not pd.api.types.is_datetime64_any_dtype(wb['usage_timestamp']):
            wb['usage_timestamp'] = pd.to_datetime(wb['usage_timestamp'])
        wb_recent = wb[
            (wb['usage_timestamp'] > window_start) &
            (wb['usage_timestamp'] <= snapshot_dt)
        ]
        if 'customer_id' in wb_recent.columns:
            recent_activity_ids.update(wb_recent['customer_id'].unique())
    
    # Include recent billing activity if available
    if billing is not None and len(billing) > 0:
        bill = billing.copy()
        if not pd.api.types.is_datetime64_any_dtype(bill['billing_timestamp']):
            bill['billing_timestamp'] = pd.to_datetime(bill['billing_timestamp'])
        bill_recent = bill[
            (bill['billing_timestamp'] > window_start) &
            (bill['billing_timestamp'] <= snapshot_dt)
        ]
        if 'customer_id' in bill_recent.columns:
            recent_activity_ids.update(bill_recent['customer_id'].unique())
    
    # recent_activity_ids now represents the eligibility cohort by behavior
    
    # Get all customers who existed at snapshot, then intersect with eligibility
    if customer is not None:
        if 'customer_id' in customer.columns:
            customers_at_snapshot = customer[customer['created_date'] <= snapshot_dt][
                ['customer_id']
            ].copy()
        else:
            # Fallback: use all customers who had visits before snapshot
            customers_at_snapshot = pd.DataFrame({
                'customer_id': visits[visits['visit_timestamp'] < snapshot_dt]['customer_id'].unique()
            })
    else:
        # Fallback: use all customers who had visits before snapshot
        customers_at_snapshot = pd.DataFrame({
            'customer_id': visits[visits['visit_timestamp'] < snapshot_dt]['customer_id'].unique()
        })
    
    # Apply eligibility filter: only keep customers with recent activity
    if recent_activity_ids:
        eligible_mask = customers_at_snapshot['customer_id'].isin(recent_activity_ids)
        labels_df = customers_at_snapshot[eligible_mask].copy()
    else:
        # If no recent activity, fall back to full snapshot cohort (edge case)
        labels_df = customers_at_snapshot.copy()
    
    # For each horizon, check if customer truly churned by that date
    for h in ['30d', '60d', '90d']:
        h_days = int(h.replace('d', ''))
        cutoff_date = snapshot_dt + timedelta(days=h_days)
        cutoff_date_str = cutoff_date.strftime('%Y-%m-%d')
        
        # Get customers who truly churned by this cutoff date
        churned_customers = get_churned_customers_at_cutoff(
            cutoff_date_str,
            visits,
            washbook_usage,
            billing
        )
        
        # Label: 1 if truly churned, 0 if not
        labels_df[f'churn_{h}'] = (
            labels_df['customer_id'].isin(churned_customers)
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
