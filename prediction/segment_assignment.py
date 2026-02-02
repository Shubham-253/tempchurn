"""
Rule-Based Segment Assignment (Hierarchical Priority System)
============================================================

This module implements **rule-based, hierarchical segment assignment**.
Segments are assigned based on business rules, NOT SHAP values.

Core Principles:
1. Segment assignment is rule-based and hierarchical
2. Segments represent mutually exclusive risk states
3. NO SHAP values used for segment ownership
4. SHAP may be used AFTER assignment for risk severity scoring
5. Once a customer matches a higher-priority segment, evaluation stops

Legacy 5-Segment Driver System (Updated Jan 2026)
=================================
SEG001 — Billing Issue Risk (was: Failed Payment Risk)
SEG002 — Low Engagement (was: High Inactivity)
SEG003 — Visit Decline Trend (was: Strong Visit Drop)
SEG004 — Decreasing Wallet Share (was: Spend Drop)
SEG005 — Early Usage Risk (was: Tenure Risk)
"""

import numpy as np
import pandas as pd

try:
    from utils.config import (
        LEGACY_SEGMENT_IDS, LEGACY_SEGMENT_ID_TO_NAME,
        SEGMENT_ASSIGNMENT_THRESHOLDS
    )
except ImportError:
    # Fallback if config not available
    # Legacy 5-segment system (Updated Jan 2026 - more business-friendly names)
    LEGACY_SEGMENT_IDS = {
        'Billing Issue Risk': 'SEG001',  # Was: Failed Payment Risk
        'Low Engagement': 'SEG002',  # Was: High Inactivity
        'Visit Decline Trend': 'SEG003',  # Was: Strong Visit Drop
        'Decreasing Wallet Share': 'SEG004',  # Was: Spend Drop
        'Early Usage Risk': 'SEG005'  # Was: Tenure Risk
    }
    LEGACY_SEGMENT_ID_TO_NAME = {v: k for k, v in LEGACY_SEGMENT_IDS.items()}
    SEGMENT_ASSIGNMENT_THRESHOLDS = {}

# Default thresholds (fallback if config not available)
DEFAULT_THRESHOLDS = {
    'high_inactivity_days': 60,  # days_since_last_visit >= 60
    'visit_drop_ratio': 0.7,  # visit_trend_ratio < 0.7
    'visit_drop_max_days': 60,  # days_since_last_visit < 60
    'spend_drop_trend': -0.3,  # billing_amount_trend < -0.3
    'spend_drop_min_items': 1,  # items_last_30d >= 1
    'tenure_risk_days': 90,  # customer_tenure_days < 90
    'billing_cycle_length': 30,  # Default billing cycle (days)
}


def _get_thresholds(thresholds):
    """Get thresholds, using config defaults if not provided."""
    if thresholds is None:
        if SEGMENT_ASSIGNMENT_THRESHOLDS:
            return SEGMENT_ASSIGNMENT_THRESHOLDS
        return DEFAULT_THRESHOLDS
    return thresholds


def is_billing_issue_risk(row, thresholds=None):
    """
    SEG001 — Billing Issue Risk (was: Failed Payment Risk)
    
    Assign if ANY of the following are true:
    - has_payment_issue_status == 1
    - consecutive_failed_payments >= 1
    - days_since_last_successful_payment > billing_cycle_length
    - days_until_next_bill < 0 (overdue)
    """
    thresholds = _get_thresholds(thresholds)
    
    # Check if any payment risk condition is met
    if pd.notna(row.get('has_payment_issue_status')) and row.get('has_payment_issue_status') == 1:
        return True
    
    if pd.notna(row.get('consecutive_failed_payments')) and row.get('consecutive_failed_payments') >= 1:
        return True
    
    # Check if last successful payment is beyond billing cycle
    billing_cycle = thresholds.get('billing_cycle_length', 30)
    if pd.notna(row.get('days_since_last_successful_payment')):
        if row.get('days_since_last_successful_payment') > billing_cycle:
            return True
    
    # Check if bill is overdue
    if pd.notna(row.get('days_until_next_bill')) and row.get('days_until_next_bill') < 0:
        return True
    
    return False


def is_low_engagement(row, thresholds=None):
    """
    SEG002 — Low Engagement (was: High Inactivity)
    
    Assign if ALL of the following are true:
    - days_since_last_visit >= 60
    - has_active_recurring_plan == 1
    - has_voluntary_churn_status == 0
    """
    thresholds = _get_thresholds(thresholds)
    min_days = thresholds.get('high_inactivity_days', 60)
    
    # All conditions must be true
    condition1 = pd.notna(row.get('days_since_last_visit')) and row.get('days_since_last_visit') >= min_days
    condition2 = pd.notna(row.get('has_active_recurring_plan')) and row.get('has_active_recurring_plan') == 1
    condition3 = pd.notna(row.get('has_voluntary_churn_status')) and row.get('has_voluntary_churn_status') == 0
    
    return condition1 and condition2 and condition3


def is_visit_decline_trend(row, thresholds=None):
    """
    SEG003 — Visit Decline Trend (was: Strong Visit Drop)
    
    Assign if ALL of the following are true:
    - visit_trend_ratio < 0.7
    - visits_last_30d < visits_last_60d (declining visit frequency)
    - days_since_last_visit < 60
    """
    thresholds = _get_thresholds(thresholds)
    max_ratio = thresholds.get('visit_drop_ratio', 0.7)
    max_days = thresholds.get('visit_drop_max_days', 60)
    
    # All conditions must be true
    condition1 = pd.notna(row.get('visit_trend_ratio')) and row.get('visit_trend_ratio') < max_ratio
    condition2 = (pd.notna(row.get('visits_last_30d')) and pd.notna(row.get('visits_last_60d')) and 
                  row.get('visits_last_30d') < row.get('visits_last_60d'))
    condition3 = pd.notna(row.get('days_since_last_visit')) and row.get('days_since_last_visit') < max_days
    
    return condition1 and condition2 and condition3


def is_decreasing_wallet_share(row, thresholds=None):
    """
    SEG004 — Decreasing Wallet Share (was: Spend Drop)
    
    Assign if ALL of the following are true:
    - billing_amount_trend < -0.3
    - visits_last_30d >= 1 (still making visits/purchases)
    - visit_trend_ratio >= 0.7 (visits not declining)
    """
    thresholds = _get_thresholds(thresholds)
    min_trend = thresholds.get('spend_drop_trend', -0.3)
    min_items = thresholds.get('spend_drop_min_items', 1)
    min_ratio = thresholds.get('visit_drop_ratio', 0.7)
    
    # All conditions must be true
    condition1 = pd.notna(row.get('billing_amount_trend')) and row.get('billing_amount_trend') < min_trend
    condition2 = pd.notna(row.get('visits_last_30d')) and row.get('visits_last_30d') >= min_items
    condition3 = pd.notna(row.get('visit_trend_ratio')) and row.get('visit_trend_ratio') >= min_ratio
    
    return condition1 and condition2 and condition3


def is_early_usage_risk(row, thresholds=None):
    """
    SEG005 — Early Usage Risk (was: Tenure Risk)
    
    Assign if the following is true:
    - customer_tenure_days < 90
    
    Note: account_active condition removed - all customers are pre-filtered to be active
    """
    thresholds = _get_thresholds(thresholds)
    max_tenure = thresholds.get('tenure_risk_days', 90)
    
    # Condition: new customer (tenure < 90 days)
    # Note: account_active was removed from feature engineering because all customers
    # are already filtered to be active (Rule 2: Active washbook only)
    condition1 = pd.notna(row.get('customer_tenure_days')) and row.get('customer_tenure_days') < max_tenure
    
    return condition1


def assign_segments_rule_based(
    predictions: pd.DataFrame,
    horizons=('30d', '60d', '90d'),
    thresholds=None,
    verbose=True
) -> pd.DataFrame:
    """
    Assign segments using rule-based, hierarchical logic.
    
    NO SHAP VALUES USED FOR ASSIGNMENT.
    Segments are assigned based on business rules in priority order.
    
    Args:
        predictions: DataFrame with one row per customer and feature values.
        horizons: Iterable of horizons to process (for consistency, but rules are horizon-agnostic)
        thresholds: Optional dict of threshold overrides
        verbose: Whether to print progress messages
    
    Returns:
        predictions DataFrame with new columns:
            - top_segment_id_{horizon} (string, segment ID like 'SEG001' or '')
            - seg1_id_{horizon} through seg5_id_{horizon} (always SEG001-SEG005)
            - seg1_conf_{horizon} through seg5_conf_{horizon} (0.0 for now, can be filled with SHAP later)
    """
    thresholds = _get_thresholds(thresholds)
    df = predictions.copy()
    
    # Segment name to segment ID mapping
    SEGMENT_TO_ID = LEGACY_SEGMENT_IDS
    
    # Define all 5 segments in priority order
    assignment_priority = [
        'Billing Issue Risk',    # SEG001
        'Low Engagement',        # SEG002 
        'Visit Decline Trend',   # SEG003
        'Decreasing Wallet Share',  # SEG004
        'Early Usage Risk'       # SEG005
    ]
    
    if verbose:
        print("\n[SEGMENT ASSIGNMENT] Using RULE-BASED hierarchical assignment")
        print("  - Priority order: SEG001 → SEG002 → SEG003 → SEG004 → SEG005")
        print("  - NO SHAP values used for assignment")
        print("  - First matching segment wins, evaluation stops")
    
    for horizon in horizons:
        seg_col = f'top_segment_id_{horizon}'
        
        # Initialize top segment column
        df[seg_col] = ''
        
        # Initialize ID and confidence columns for all 5 segments
        segment_confidence_cols = {}
        segment_id_cols = {}
        for idx, seg_name in enumerate(assignment_priority, start=1):
            seg_id = SEGMENT_TO_ID[seg_name]
            id_col_name = f"seg{idx}_id_{horizon}"
            conf_col_name = f"seg{idx}_conf_{horizon}"
            
            # Initialize ID column with segment ID
            df[id_col_name] = seg_id
            # Initialize confidence column with 0.0 (can be filled with SHAP later)
            df[conf_col_name] = 0.0
            
            segment_confidence_cols[seg_name] = conf_col_name
            segment_id_cols[seg_name] = id_col_name
        
        if verbose:
            print(f"\n  Processing {horizon} horizon for {len(df):,} customers...")
        
        # Assign segments using hierarchical rule-based logic
        assigned_counts = {seg_id: 0 for seg_id in SEGMENT_TO_ID.values()}
        
        for idx in df.index:
            row = df.loc[idx]
            assigned = False
            
            # Priority 1: Billing Issue Risk
            if is_billing_issue_risk(row, thresholds):
                df.at[idx, seg_col] = SEGMENT_TO_ID['Billing Issue Risk']
                assigned_counts[SEGMENT_TO_ID['Billing Issue Risk']] += 1
                assigned = True
            
            # Priority 2: Low Engagement (only if not already assigned)
            elif not assigned and is_low_engagement(row, thresholds):
                df.at[idx, seg_col] = SEGMENT_TO_ID['Low Engagement']
                assigned_counts[SEGMENT_TO_ID['Low Engagement']] += 1
                assigned = True
            
            # Priority 3: Visit Decline Trend (only if not already assigned)
            elif not assigned and is_visit_decline_trend(row, thresholds):
                df.at[idx, seg_col] = SEGMENT_TO_ID['Visit Decline Trend']
                assigned_counts[SEGMENT_TO_ID['Visit Decline Trend']] += 1
                assigned = True
            
            # Priority 4: Decreasing Wallet Share (only if not already assigned)
            elif not assigned and is_decreasing_wallet_share(row, thresholds):
                df.at[idx, seg_col] = SEGMENT_TO_ID['Decreasing Wallet Share']
                assigned_counts[SEGMENT_TO_ID['Decreasing Wallet Share']] += 1
                assigned = True
            
            # Priority 5: Early Usage Risk (only if not already assigned)
            elif not assigned and is_early_usage_risk(row, thresholds):
                df.at[idx, seg_col] = SEGMENT_TO_ID['Early Usage Risk']
                assigned_counts[SEGMENT_TO_ID['Early Usage Risk']] += 1
                assigned = True
            
            # If no segment matched, leave blank (customer doesn't fit any risk category)
        
        # Summary
        if verbose:
            print(f"    ✓ {horizon} segments assigned:")
            total_assigned = sum(assigned_counts.values())
            for seg_id, count in assigned_counts.items():
                if count > 0:
                    seg_name = LEGACY_SEGMENT_ID_TO_NAME.get(seg_id, seg_id)
                    pct = (count / len(df) * 100) if len(df) > 0 else 0
                    print(f"      - {seg_id} ({seg_name}): {count:,} customers ({pct:.1f}%)")
            unassigned = len(df) - total_assigned
            if unassigned > 0:
                pct = (unassigned / len(df) * 100) if len(df) > 0 else 0
                print(f"      - Unassigned: {unassigned:,} customers ({pct:.1f}%)")
    
    return df


# Legacy function name for backward compatibility (but now uses rule-based logic)
def assign_top_segments_from_drivers(
    predictions: pd.DataFrame,
    shap_values_dict=None,  # Not used anymore, kept for API compatibility
    feature_names=None,  # Not used anymore, kept for API compatibility
    horizons=('30d', '60d', '90d'),
    use_average_for_selection=None,  # Not used anymore, kept for API compatibility
    **kwargs
) -> pd.DataFrame:
    """
    Legacy function name - now calls rule-based assignment.
    
    SHAP values are NOT used for segment assignment.
    They can be used later for risk severity scoring within segments.
    """
    return assign_segments_rule_based(
        predictions=predictions,
        horizons=horizons,
        thresholds=kwargs.get('thresholds'),
        verbose=kwargs.get('verbose', True)
    )
