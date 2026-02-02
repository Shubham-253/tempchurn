"""
Hybrid SHAP + Rule-Based Segment Assignment
============================================

This module implements a hybrid approach combining:
1. SHAP values (what actually drives churn for each customer)
2. Business rules (validate assignments make logical sense)

Approach:
- Calculate SHAP contribution for each segment's features
- Check if customer meets segment's business rules
- Assign to segment with highest SHAP score among qualifying segments
- If no rules match, use pure SHAP (most impactful segment)

This gives realistic distribution based on actual churn drivers while maintaining business logic.
"""

import numpy as np
import pandas as pd

# Feature mapping: which features belong to which segment
SEGMENT_FEATURE_MAPPING = {
    'Billing Issue Risk': [
        'failed_payment_ratio', 'days_since_last_billing', 'days_since_last_successful_payment',
        'consecutive_failed_payments', 'payment_streak', 'has_payment_issue_status',
        'historical_payment_issue_count', 'days_until_next_bill', 'recurring_plan_status_id'
    ],
    'Low Engagement': [
        'days_since_last_visit', 'visit_gap_days', 'engagement_score',
        'billing_engagement_score', 'critical_inactivity', 'recently_inactive_flag',
        'has_voluntary_churn_status', 'voluntary_churn_risk', 'days_since_status_change',
        'has_active_recurring_plan'
    ],
    'Visit Decline Trend': [
        'visit_trend_ratio', 'visit_acceleration', 'visit_consistency_score',
        'accelerated_decline', 'visits_last_30d', 'visits_last_60d', 'visits_last_90d'
    ],
    'Decreasing Wallet Share': [
        'billing_amount_trend', 'billing_to_plan_ratio', 'total_billing_amount',
        'total_recurring_amount', 'billing_change_status', 'high_value_flag'
    ],
    'Early Usage Risk': [
        'customer_tenure_days', 'new_customer_flag', 'num_washbook_accounts'
    ]
}



def calculate_segment_shap_scores_from_values(shap_matrix, feature_names, segment_features_map):
    """
    Calculate SHAP contribution score for each segment using ACTUAL SHAP values.
    
    Score = Average Absolute SHAP Value of features in the segment.
    
    Args:
        shap_matrix: Numpy array of SHAP values (n_samples, n_features)
        feature_names: List of all feature names (corresponding to shap_matrix columns)
        segment_features_map: Dict mapping segment names to list of feature names
        
    Returns:
        DataFrame with columns: segment names, values: computed scores
    """
    if shap_matrix is None or feature_names is None:
        return None
        
    scores_dict = {}
    feature_to_idx = {name: i for i, name in enumerate(feature_names)}
    
    for seg_name, features in segment_features_map.items():
        # Find indices of features belonging to this segment
        indices = [feature_to_idx[f] for f in features if f in feature_to_idx]
        
        if indices:
            # Calculate average absolute SHAP value for these features
            # (n_samples, n_segment_features) -> mean -> (n_samples,)
            segment_shap_values = shap_matrix[:, indices]
            # Use mean of absolute values to capture magnitude of impact (positive or negative)
            avg_abs_impact = np.mean(np.abs(segment_shap_values), axis=1)
            scores_dict[seg_name] = avg_abs_impact
        else:
            scores_dict[seg_name] = np.zeros(shap_matrix.shape[0])
            
    return pd.DataFrame(scores_dict)


def assign_segments_hybrid_shap_rules(
    predictions: pd.DataFrame,
    shap_values_dict=None,
    feature_names=None,
    horizons=('30d', '60d', '90d'),
    use_relaxed_rules=True,
    verbose=True
) -> pd.DataFrame:
    """
    Assign segments using HYBRID SHAP + rule-based approach.
    
    For each customer:
    1. Calculate SHAP score for each segment (average absolute SHAP value)
    2. Check which segments they qualify for (relaxed business rules)
    3. Assign to segment with highest SHAP score among qualifying segments
    4. If no segments qualify, use pure SHAP (highest scoring)
    5. POPULATE CONFIDENCE SCORE using the SHAP score
    
    Args:
        predictions: DataFrame with customer features
        shap_values_dict: Dictionary {horizon: shap_matrix}
        feature_names: List of feature names
        horizons: Horizons to process
        use_relaxed_rules: If True, uses relaxed rules
        verbose: Print progress
    
    Returns:
        predictions DataFrame with segment assignments and CONFIDENCE SCORES
    """
    from utils.config import LEGACY_SEGMENT_IDS
    
    df = predictions.copy()
    SEGMENT_TO_ID = LEGACY_SEGMENT_IDS
    
    if verbose:
        print("\n[SEGMENT ASSIGNMENT] Using HYBRID SHAP + Rule-based assignment")
        print("  - SHAP scores calculated from ACTUAL SHAP values (average magnitude)")
        print("  - Business rules used for validation")
        print("  - Assignment: Highest SHAP score among qualifying segments")
    
    for horizon in horizons:
        seg_col = f'top_segment_id_{horizon}'
        df[seg_col] = ''
        
        # Initialize segment ID and confidence columns
        for idx, seg_name in enumerate(SEGMENT_FEATURE_MAPPING.keys(), start=1):
            seg_id = SEGMENT_TO_ID[seg_name]
            id_col = f"seg{idx}_id_{horizon}"
            conf_col = f"seg{idx}_conf_{horizon}"
            df[id_col] = seg_id
            df[conf_col] = 0.0
        
        if verbose:
            print(f"\n  Processing {horizon} horizon for {len(df):,} customers...")
            
        # Get SHAP values for this horizon
        shap_matrix = None
        if shap_values_dict and horizon in shap_values_dict:
            shap_matrix = shap_values_dict[horizon]
            
        # Calculate scores
        # If SHAP values provided, use them. Else fallback to feature value proxy (legacy behavior)
        if shap_matrix is not None and feature_names is not None:
            # Use real SHAP values
            segment_scores_df = calculate_segment_shap_scores_from_values(
                shap_matrix, feature_names, SEGMENT_FEATURE_MAPPING
            )
            # Ensure index matches df (shap_matrix order corresponds to df order if passed correctly)
            segment_scores_df.index = df.index
        else:
            if verbose:
                print("    ⚠️ No SHAP values provided, falling back to feature value proxy")
            # Fallback: calculate_segment_shap_scores (defined locally above, uses feature values)
            from prediction.segment_assignment_hybrid import calculate_segment_shap_scores
            segment_scores_df = calculate_segment_shap_scores(df, SEGMENT_FEATURE_MAPPING)

        # VECTORIZED ASSIGNMENT OF CONFIDENCE SCORES
        # Populate ALL confidence columns with their calculated scores
        for idx, seg_name in enumerate(SEGMENT_FEATURE_MAPPING.keys(), start=1):
            conf_col = f"seg{idx}_conf_{horizon}"
            # Fill with calculated scores, ensure minimum 0.0
            if seg_name in segment_scores_df.columns:
                 df[conf_col] = segment_scores_df[seg_name].clip(lower=0.0)

        assigned_counts = {seg_id: 0 for seg_id in SEGMENT_TO_ID.values()}
        fallback_count = 0

        for idx in df.index:
            row = df.loc[idx]
            
            # Get raw SHAP scores for this customer
            customer_scores = segment_scores_df.loc[idx]
            
            # 1. Identify which segments PASS the rules (Qualifying Segments)
            qualifying_segments = set()
            
            if use_relaxed_rules:
                # Billing Issue
                if (row.get('consecutive_failed_payments', 0) >= 1 or
                    row.get('days_since_last_successful_payment', 0) > 45 or
                    row.get('has_payment_issue_status', 0) == 1):
                    qualifying_segments.add('Billing Issue Risk')
                
                # Low Engagement
                if (row.get('days_since_last_visit', 0) >= 45 or
                    row.get('engagement_score', 1) < 0.3):
                    qualifying_segments.add('Low Engagement')
                
                # Visit Decline Trend
                if (row.get('visit_trend_ratio', 1) < 0.8 or
                    row.get('visit_acceleration', 0) < -0.1):
                    qualifying_segments.add('Visit Decline Trend')
                
                # Decreasing Wallet Share
                if (row.get('billing_amount_trend', 0) < -0.2 or
                    row.get('billing_to_plan_ratio', 1) < 0.5):
                    qualifying_segments.add('Decreasing Wallet Share')
                
                # Early Usage Risk
                if row.get('customer_tenure_days', 999) < 90:
                    qualifying_segments.add('Early Usage Risk')
            
            # 2. Update Confidence Scores based on Rules (with Penalty)
            # If a segment fails rules, we apply a PENALTY factor (e.g., x0.2) rather than zeroing it.
            # This ensures:
            # - Disqualified segments rank lower than qualified ones (usually)
            # - We still show a non-zero score to indicate "underlying" risk
            
            RULE_PENALTY_FACTOR = 0.25  # Reduce score by 75% if rules are not met
            
            final_segment_scores = {}
            for seg_name in SEGMENT_FEATURE_MAPPING.keys():
                raw_score = customer_scores.get(seg_name, 0.0)
                
                if seg_name in qualifying_segments:
                     # Passes rules: Keep raw SHAP score (100%)
                     final_segment_scores[seg_name] = raw_score
                else:
                     # Fails rules: Apply penalty (25%)
                     # This "quantifies" the failure while keeping some signal visible
                     final_segment_scores[seg_name] = raw_score * RULE_PENALTY_FACTOR

            # 3. Populate Confidence Columns with the FINAL (Rule-Adjusted) Scores
            for i, seg_name in enumerate(SEGMENT_FEATURE_MAPPING.keys(), start=1):
                conf_col = f"seg{i}_conf_{horizon}"
                # Ensure minimum 0.0 (no negative confidence)
                # For display, if it's extremely small, we can floor it, but float is fine
                df.at[idx, conf_col] = float(max(final_segment_scores[seg_name], 0.0))

            # 4. Assign Top Segment (Winner is highest valid confidence)
            # Find max score among the final_segment_scores
            top_segment = max(final_segment_scores, key=final_segment_scores.get)
            top_score = final_segment_scores[top_segment]

            # Handle case where all scores effectively zero (very rare with penalty, but possible)
            if top_score < 0.001:
                 # Fallback: Use pure SHAP score if everything failed rules? 
                 top_segment = customer_scores.idxmax()
                 fallback_count += 1
                 
            # Assign segment ID
            df.at[idx, seg_col] = SEGMENT_TO_ID[top_segment]
            assigned_counts[SEGMENT_TO_ID[top_segment]] += 1

        
        # Summary
        if verbose:
            from utils.config import LEGACY_SEGMENT_ID_TO_NAME
            print(f"    ✓ {horizon} segments assigned (hybrid):") 
            total_assigned = sum(assigned_counts.values())
            for seg_id, count in assigned_counts.items():
                if count > 0:
                    seg_name = LEGACY_SEGMENT_ID_TO_NAME.get(seg_id, seg_id)
                    pct = (count / len(df) * 100) if len(df) > 0 else 0
                    print(f"      - {seg_id} ({seg_name}): {count:,} customers ({pct:.1f}%)")
            if fallback_count > 0:
                pct = (fallback_count / len(df) * 100) if len(df) > 0 else 0
                print(f"      - Pure SHAP assignments (no rules matched): {fallback_count:,} ({pct:.1f}%)")
    
    return df
