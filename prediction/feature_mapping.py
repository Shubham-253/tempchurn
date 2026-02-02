"""
Feature Reason & Segment Mapping
================================

This module has two responsibilities:

1. Map technical feature names and values to **human-readable business reasons**
   for churn explanations (`get_feature_reason`).

2. Map technical feature names to the **legacy 5 churn driver segments**
   (`get_feature_segment`), which are used to assign:
     - `top_segment_id_30d`
     - `top_segment_id_60d`
     - `top_segment_id_90d`
   based on the top SHAP driver feature per horizon.

The 5 legacy driver segments (see `SEGMENT_MAPPING.md`) are:
  1. Failed Payment Risk
  2. High Inactivity
  3. Strong Visit Drop
  4. Spend Drop
  5. Tenure Risk
"""

import pandas as pd

# =============================================================================
# 1. Feature → Segment Mapping (Legacy 5-Segment Driver System)
# =============================================================================

# NOTE: Priority order is encoded at the segment list level – the features are
# evaluated against segments in this order, and the **first matching segment**
# wins (most specific → least specific), consistent with SEGMENT_MAPPING.md.

FEATURE_TO_SEGMENT = {
    # 1. Failed Payment Risk (10 features) - UPDATED
    # Focus: Payment-related issues that indicate financial problems
    'failed_payment_ratio': 'Failed Payment Risk',
    'days_since_last_billing': 'Failed Payment Risk',
    'days_since_last_successful_payment': 'Failed Payment Risk',
    'recent_payment_failures_30d': 'Failed Payment Risk',  # 60d/90d removed as redundant
    'consecutive_failed_payments': 'Failed Payment Risk',
    'has_payment_issue_status': 'Failed Payment Risk',  # Status 2,4 (payment issues)
    'historical_payment_issue_count': 'Failed Payment Risk',  # Historical payment issue count
    'days_until_next_bill': 'Failed Payment Risk',  # MOVED: Overdue bills indicate payment risk
    'recurring_plan_status_id': 'Failed Payment Risk',  # MOVED: Status can indicate payment issues
    'payment_streak': 'Failed Payment Risk',  # NEW: Consecutive successful payments (inverted risk)
    # NOTE: Removed recurring_plan_failed_attempts, recurring_plan_declined_attempts (near-zero importance)

    # 2. High Inactivity (10 features) - EXPANDED
    # Focus: Customers who have become inactive or stopped engaging
    'days_since_last_visit': 'High Inactivity',
    'visit_gap_days': 'High Inactivity',
    'recently_inactive_flag': 'High Inactivity',
    'has_voluntary_churn_status': 'High Inactivity',  # Status 7 (voluntary churn - indicates inactivity)
    'has_active_recurring_plan': 'High Inactivity',  # MOVED: Inactive plan = inactivity indicator
    'days_since_status_change': 'High Inactivity',  # NEW: Recent status changes indicate instability
    'voluntary_churn_risk': 'High Inactivity',  # NEW: Voluntary churn + inactivity interaction
    'critical_inactivity': 'High Inactivity',  # NEW: Multiple inactivity risk signals
    'engagement_score': 'High Inactivity',  # NEW: Low engagement composite (inverted)
    'billing_engagement_score': 'High Inactivity',  # NEW: Low billing engagement (inverted)

    # 3. Strong Visit Drop (4 features) - UPDATED
    # Focus: Declining visit frequency and engagement patterns
    'visit_trend_ratio': 'Strong Visit Drop',  # Declining trend ratio
    'visit_acceleration': 'Strong Visit Drop',  # NEW: Negative acceleration = rapid decline
    'visit_consistency_score': 'Strong Visit Drop',  # NEW: Erratic behavior (inverted)
    'accelerated_decline': 'Strong Visit Drop',  # NEW: Rapid engagement drop flag
    # NOTE: items_last features don't exist in current data (no purchase information in billing)

    # 4. Spend Drop (6 features) - EXPANDED
    # Focus: Declining spending patterns and monetary value
    'total_billing_amount': 'Spend Drop',
    'total_recurring_amount': 'Spend Drop',
    'billing_amount_trend': 'Spend Drop',
    'billing_change_status': 'Spend Drop',  # Billing vs recurring plan comparison
    'high_value_flag': 'Spend Drop',
    'billing_to_plan_ratio': 'Spend Drop',  # NEW: Underbilling suggests reduced usage
    # NOTE: Removed features that don't exist: 'avg_purchase_amount', 'total_purchase_amount'

    # 5. Tenure Risk (4 features) - REDUCED
    # Focus: Customer lifecycle and account status risks
    'customer_tenure_days': 'Tenure Risk',
    'new_customer_flag': 'Tenure Risk',
    'account_active': 'Tenure Risk',  # May not exist in current data
    'num_washbook_accounts': 'Tenure Risk',
    # REMOVED: has_multiple_washbooks (redundant with num_washbook_accounts)
    # MOVED OUT: 'days_until_next_bill' → Failed Payment Risk (overdue bills = payment issue)
    # MOVED OUT: 'recurring_plan_status_id' → Failed Payment Risk (status can indicate payment issues)
    # MOVED OUT: 'has_active_recurring_plan' → High Inactivity (inactive plan = inactivity)
}


def get_feature_segment(feature_name: str):
    """
    Map a feature name to one of the 5 legacy churn driver segments.

    Args:
        feature_name: Technical feature name used in the model

    Returns:
        Segment name string, e.g. "High Inactivity", or None if not mapped.
    """
    return FEATURE_TO_SEGMENT.get(feature_name)


# =============================================================================
# 2. Feature → Human-Readable Reason Mapping
# =============================================================================

FEATURE_REASONS = {
    # Recency Features
    'days_since_last_visit': {
        'very_high': lambda v: f'No visit in {int(v)} days - customer has been inactive for a long time',
        'high': lambda v: f'{int(v)} days since last visit - declining engagement',
        'medium': lambda v: f'{int(v)} days since last visit - reduced activity',
        'low': lambda v: f'Recent visit {int(v)} days ago'
    },
    'days_since_last_purchase': {
        'very_high': lambda v: f'No purchase in {int(v)} days - significant purchase gap',
        'high': lambda v: f'{int(v)} days since last purchase - purchase frequency declining',
        'medium': lambda v: f'{int(v)} days since last purchase',
        'low': lambda v: f'Recent purchase {int(v)} days ago'
    },
    'days_since_last_washbook': {
        'very_high': lambda v: f'No washbook usage in {int(v)} days - washbook account inactive',
        'high': lambda v: f'{int(v)} days since last washbook usage',
        'medium': lambda v: f'{int(v)} days since last washbook usage',
        'low': lambda v: f'Recent washbook usage {int(v)} days ago'
    },
    'days_since_last_billing': {
        'very_high': lambda v: f'No billing activity in {int(v)} days - payment issues possible',
        'high': lambda v: f'{int(v)} days since last billing - billing activity declining',
        'medium': lambda v: f'{int(v)} days since last billing',
        'low': lambda v: f'Recent billing {int(v)} days ago'
    },
    'days_since_last_recurring': {
        'very_high': lambda v: f'No recurring plan activity in {int(v)} days',
        'high': lambda v: f'{int(v)} days since last recurring plan activity',
        'medium': lambda v: f'{int(v)} days since last recurring plan activity',
        'low': lambda v: f'Recent recurring plan activity {int(v)} days ago'
    },
    'visit_gap_days': {
        'very_high': lambda v: f'Average {int(v)} days between visits - very infrequent visits',
        'high': lambda v: f'Average {int(v)} days between visits - infrequent visits',
        'medium': lambda v: f'Average {int(v)} days between visits',
        'low': lambda v: f'Average {int(v)} days between visits - regular visits'
    },
    
    # Frequency Features
    'visits_last_30d': {
        'zero': 'No visits in last 30 days - complete inactivity',
        'low': lambda v: f'Only {int(v)} visit(s) in last 30 days - very low engagement',
        'medium': lambda v: f'{int(v)} visits in last 30 days - below average activity',
        'high': lambda v: f'{int(v)} visits in last 30 days - good activity'
    },
    'visits_last_60d': {
        'zero': 'No visits in last 60 days - extended inactivity',
        'low': lambda v: f'Only {int(v)} visit(s) in last 60 days - low engagement',
        'medium': lambda v: f'{int(v)} visits in last 60 days',
        'high': lambda v: f'{int(v)} visits in last 60 days - active customer'
    },
    'visits_last_90d': {
        'zero': 'No visits in last 90 days - long-term inactivity',
        'low': lambda v: f'Only {int(v)} visit(s) in last 90 days - minimal engagement',
        'medium': lambda v: f'{int(v)} visits in last 90 days',
        'high': lambda v: f'{int(v)} visits in last 90 days - regular customer'
    },
    'items_last_30d': {
        'zero': 'No purchases in last 30 days - no recent spending',
        'low': lambda v: f'Only {int(v)} purchase(s) in last 30 days - very low purchase frequency',
        'medium': lambda v: f'{int(v)} purchases in last 30 days - below average',
        'high': lambda v: f'{int(v)} purchases in last 30 days - active buyer'
    },
    'items_last_60d': {
        'zero': 'No purchases in last 60 days - extended purchase gap',
        'low': lambda v: f'Only {int(v)} purchase(s) in last 60 days - low purchase frequency',
        'medium': lambda v: f'{int(v)} purchases in last 60 days',
        'high': lambda v: f'{int(v)} purchases in last 60 days - frequent buyer'
    },
    'items_last_90d': {
        'zero': 'No purchases in last 90 days - long-term purchase inactivity',
        'low': lambda v: f'Only {int(v)} purchase(s) in last 90 days - minimal purchases',
        'medium': lambda v: f'{int(v)} purchases in last 90 days',
        'high': lambda v: f'{int(v)} purchases in last 90 days - regular buyer'
    },
    'washbook_usage_last_30d': {
        'zero': 'No washbook usage in last 30 days',
        'low': lambda v: f'Only {int(v)} washbook usage(s) in last 30 days',
        'medium': lambda v: f'{int(v)} washbook usages in last 30 days',
        'high': lambda v: f'{int(v)} washbook usages in last 30 days - active washbook user'
    },
    'washbook_usage_last_60d': {
        'zero': 'No washbook usage in last 60 days',
        'low': lambda v: f'Only {int(v)} washbook usage(s) in last 60 days',
        'medium': lambda v: f'{int(v)} washbook usages in last 60 days',
        'high': lambda v: f'{int(v)} washbook usages in last 60 days'
    },
    'washbook_usage_last_90d': {
        'zero': 'No washbook usage in last 90 days',
        'low': lambda v: f'Only {int(v)} washbook usage(s) in last 90 days',
        'medium': lambda v: f'{int(v)} washbook usages in last 90 days',
        'high': lambda v: f'{int(v)} washbook usages in last 90 days'
    },
    
    # Monetary Features
    'total_purchase_amount': {
        'zero': 'No total purchase history - new or inactive customer',
        'low': lambda v: f'Low total purchase amount (${v:.2f}) - low lifetime value',
        'medium': lambda v: f'Moderate total purchase amount (${v:.2f})',
        'high': lambda v: f'High total purchase amount (${v:.2f}) - valuable customer'
    },
    'avg_purchase_amount': {
        'zero': 'No average purchase amount - no purchase history',
        'low': lambda v: f'Low average purchase amount (${v:.2f}) - small transaction size',
        'medium': lambda v: f'Average purchase amount (${v:.2f})',
        'high': lambda v: f'High average purchase amount (${v:.2f}) - large transaction size'
    },
    'total_billing_amount': {
        'zero': 'No billing history',
        'low': lambda v: f'Low total billing amount (${v:.2f})',
        'medium': lambda v: f'Moderate total billing amount (${v:.2f})',
        'high': lambda v: f'High total billing amount (${v:.2f})'
    },
    'total_recurring_amount': {
        'zero': 'No recurring plan amount - not on recurring plan',
        'low': lambda v: f'Low recurring plan amount (${v:.2f})',
        'medium': lambda v: f'Moderate recurring plan amount (${v:.2f})',
        'high': lambda v: f'High recurring plan amount (${v:.2f})'
    },
    
    # Behavioral Ratios
    'visit_trend_ratio': {
        'declining': lambda v: f'Visit frequency declining (ratio: {v:.2f}) - activity dropping',
        'stable': lambda v: f'Visit frequency stable (ratio: {v:.2f})',
        'increasing': lambda v: f'Visit frequency increasing (ratio: {v:.2f}) - activity improving'
    },
    'purchase_trend_ratio': {
        'declining': lambda v: f'Purchase frequency declining (ratio: {v:.2f}) - spending dropping',
        'stable': lambda v: f'Purchase frequency stable (ratio: {v:.2f})',
        'increasing': lambda v: f'Purchase frequency increasing (ratio: {v:.2f}) - spending improving'
    },
    'washbook_trend_ratio': {
        'declining': lambda v: f'Washbook usage declining (ratio: {v:.2f})',
        'stable': lambda v: f'Washbook usage stable (ratio: {v:.2f})',
        'increasing': lambda v: f'Washbook usage increasing (ratio: {v:.2f})'
    },
    'items_per_visit': {
        'zero': 'No items per visit - visits without purchases',
        'low': lambda v: f'Low items per visit ({v:.2f}) - small basket size',
        'medium': lambda v: f'Average items per visit ({v:.2f})',
        'high': lambda v: f'High items per visit ({v:.2f}) - large basket size'
    },
    'washbook_per_visit': {
        'zero': 'No washbook usage per visit',
        'low': lambda v: f'Low washbook usage per visit ({v:.2f})',
        'medium': lambda v: f'Average washbook usage per visit ({v:.2f})',
        'high': lambda v: f'High washbook usage per visit ({v:.2f})'
    },
    'failed_payment_ratio': {
        'zero': 'No failed payments - good payment history',
        'low': lambda v: f'Low failed payment ratio ({v:.2%})',
        'medium': lambda v: f'Moderate failed payment ratio ({v:.2%}) - some payment issues',
        'high': lambda v: f'High failed payment ratio ({v:.2%}) - significant payment problems'
    },
    
    # Customer Profile
    'customer_tenure_days': {
        'new': lambda v: f'New customer ({int(v)} days) - short tenure',
        'medium': lambda v: f'Customer tenure: {int(v)} days',
        'long': lambda v: f'Long-term customer ({int(v)} days) - established relationship'
    },
    'account_active': {
        'inactive': 'Account marked as inactive',
        'active': 'Account is active'
    },
    'new_customer_flag': {
        'new': 'New customer (less than 90 days) - early stage relationship',
        'established': 'Established customer (90+ days)'
    },
    'recently_inactive_flag': {
        'inactive': 'Recently inactive (no visit in 30+ days) - engagement dropped',
        'active': 'Recently active (visit within 30 days)'
    },
    'high_value_flag': {
        'high': 'High-value customer (top 25% by purchase amount)',
        'low': 'Not a high-value customer'
    },
    
    # New Composite Features (Feature Optimization Jan 2026)
    'engagement_score': {
        'very_low': lambda v: f'Very low engagement score ({v:.2f}) - customer at high risk',
        'low': lambda v: f'Low engagement score ({v:.2f}) - declining engagement',
        'medium': lambda v: f'Moderate engagement score ({v:.2f})',
        'high': lambda v: f'High engagement score ({v:.2f}) - actively engaged'
    },
    'billing_engagement_score': {
        'very_low': lambda v: f'Very low billing engagement ({v:.2f}) - payment relationship weak',
        'low': lambda v: f'Low billing engagement ({v:.2f}) - billing issues',
        'medium': lambda v: f'Moderate billing engagement ({v:.2f})',
        'high': lambda v: f'High billing engagement ({v:.2f}) - healthy payment status'
    },
    'visit_acceleration': {
        'negative': lambda v: f'Visit frequency declining rapidly ({v:.3f}/day) - accelerating churn',
        'stable': lambda v: f'Visit frequency stable ({v:.3f}/day)',
        'positive': lambda v: f'Visit frequency increasing ({v:.3f}/day) - growing engagement'
    },
    'days_since_status_change': {
        'recent': lambda v: f'Recurring plan status changed recently ({int(v)} days ago) - unstable',
        'medium': lambda v: f'Status changed {int(v)} days ago',
        'stable': lambda v: f'Status stable for {int(v)} days'
    },
    'visit_consistency_score': {
        'inconsistent': lambda v: f'Erratic visit pattern (consistency: {v:.2f}) - unpredictable behavior',
        'medium': lambda v: f'Moderate visit consistency ({v:.2f})',
        'consistent': lambda v: f'Highly consistent visits ({v:.2f}) - reliable customer'
    },
    'payment_streak': {
        'zero': 'No successful payment streak - recent payment failures',
        'low': lambda v: f'Short payment streak ({int(v)} consecutive) - payment issues',
        'medium': lambda v: f'Moderate payment streak ({int(v)} consecutive)',
        'long': lambda v: f'Long payment streak ({int(v)} consecutive) - reliable payer'
    },
    'billing_to_plan_ratio': {
        'very_low': lambda v: f'Underbilling significantly ({v:.0%} of plan) - reduced usage',
        'low': lambda v: f'Underbilling ({v:.0%} of plan) - less active',
        'normal': lambda v: f'Billing matches plan ({v:.0%})',
        'high': lambda v: f'Usage exceeds plan ({v:.0%})'
    },
    'voluntary_churn_risk': {
        'high_risk': 'Voluntary churn status + inactive 60+ days - very high risk',
        'no_risk': 'No voluntary churn risk indicators'
    },
    'critical_inactivity': {
        'critical': 'Critical inactivity detected - multiple risk signals (90+ days inactive, 60+ billing gap, declining visits)',
        'normal': 'No critical inactivity'
    },
    'accelerated_decline': {
        'accelerating': 'Rapid engagement decline detected - visit frequency dropping fast while still somewhat active',
        'stable': 'No accelerated decline detected'
    }
}


def get_feature_reason(feature_name, feature_value, shap_contribution):
    """
    Get human-readable reason for a feature's contribution to churn.
    
    Args:
        feature_name: Name of the feature
        feature_value: Actual value of the feature for this customer
        shap_contribution: SHAP value (positive = increases churn risk, negative = decreases)
    
    Returns:
        Human-readable string explaining the feature's impact
    """
    if feature_name not in FEATURE_REASONS:
        return f"{feature_name} = {feature_value}"
    
    reason_map = FEATURE_REASONS[feature_name]
    
    # Handle different feature types
    if pd.isna(feature_value) or feature_value is None:
        return f"{feature_name}: No data available"
    
    # Determine category based on feature value and type
    if 'days_since' in feature_name:
        # Recency features - higher is worse
        if feature_value >= 90:
            category = 'very_high'
        elif feature_value >= 60:
            category = 'high'
        elif feature_value >= 30:
            category = 'medium'
        else:
            category = 'low'
    elif 'last_30d' in feature_name or 'last_60d' in feature_name or 'last_90d' in feature_name:
        # Frequency features - lower is worse
        if feature_value == 0:
            category = 'zero'
        elif feature_value <= 1:
            category = 'low'
        elif feature_value <= 3:
            category = 'medium'
        else:
            category = 'high'
    elif 'trend_ratio' in feature_name:
        # Trend ratios - < 1 is declining
        if feature_value < 0.7:
            category = 'declining'
        elif feature_value < 1.3:
            category = 'stable'
        else:
            category = 'increasing'
    elif 'ratio' in feature_name:
        # Other ratios
        if feature_value == 0:
            category = 'zero'
        elif feature_value < 0.1:
            category = 'low'
        elif feature_value < 0.3:
            category = 'medium'
        else:
            category = 'high'
    elif 'flag' in feature_name:
        # Binary flags
        if feature_value == 1:
            if feature_name == 'new_customer_flag':
                category = 'new'
            elif feature_name == 'recently_inactive_flag':
                category = 'inactive'
            elif feature_name == 'high_value_flag':
                category = 'high'
            elif feature_name == 'account_active':
                category = 'active'
            else:
                category = 'high'
        else:
            if feature_name == 'account_active':
                category = 'inactive'
            elif feature_name == 'high_value_flag':
                category = 'low'
            else:
                category = 'low'
    elif 'amount' in feature_name or 'total' in feature_name or 'avg' in feature_name:
        # Monetary features
        if feature_value == 0:
            category = 'zero'
        elif feature_value < 50:
            category = 'low'
        elif feature_value < 200:
            category = 'medium'
        else:
            category = 'high'
    elif 'per_visit' in feature_name:
        # Per-visit metrics
        if feature_value == 0:
            category = 'zero'
        elif feature_value < 1:
            category = 'low'
        elif feature_value < 2:
            category = 'medium'
        else:
            category = 'high'
    elif 'tenure' in feature_name:
        # Tenure features
        if feature_value < 90:
            category = 'new'
        elif feature_value < 365:
            category = 'medium'
        else:
            category = 'long'
    else:
        # Default
        category = 'medium'
    
    # Get the reason text
    if category in reason_map:
        reason = reason_map[category]
        if callable(reason):
            return reason(feature_value)
        else:
            return reason
    else:
        return f"{feature_name} = {feature_value}"

