"""
Segment Explanation Generator
=============================

Generates single explanation column per segment that explains why a customer
was assigned to that segment, combining SHAP values with feature values.
"""

import pandas as pd
import numpy as np
from prediction.explain_drivers import get_top_drivers, compute_shap_values


def generate_segment_explanation(customer_features, top_drivers, shap_values, 
                                 feature_names, customer_idx, segment_name, 
                                 churn_probability, horizon='60d'):
    """
    Generate human-readable explanation for why customer was assigned to segment.
    
    Args:
        customer_features: DataFrame row or dict with customer features
        top_drivers: List of top drivers from get_top_drivers()
        shap_values: Array of SHAP values
        feature_names: List of feature names
        customer_idx: Index of the customer
        segment_name: Name of the assigned segment
        churn_probability: Predicted churn probability
        horizon: Prediction horizon
    
    Returns:
        Human-readable explanation string
    """
    explanation_parts = [f"Assigned to {segment_name} because:"]
    
    # Get top 4-5 drivers that are relevant to the segment
    for i, (feature_name, shap_value, rank) in enumerate(top_drivers[:5], 1):
        # Get feature value
        if isinstance(customer_features, pd.Series):
            feature_value = customer_features.get(feature_name, 0)
        elif isinstance(customer_features, dict):
            feature_value = customer_features.get(feature_name, 0)
        else:
            feature_value = customer_features.iloc[0][feature_name] if hasattr(customer_features, 'iloc') else 0
        
        # Format feature value for display
        if pd.isna(feature_value):
            feature_value = 0
        
        # Create human-readable description
        description = format_feature_description(feature_name, feature_value, shap_value)
        
        # Format impact
        impact_direction = "increases" if shap_value > 0 else "decreases"
        impact_magnitude = abs(shap_value)
        
        explanation_parts.append(
            f"  ({i}) {description} (impact: {impact_direction} risk by {impact_magnitude:.3f})"
        )
    
    return "\n".join(explanation_parts)


def format_feature_description(feature_name, feature_value, shap_value):
    """
    Format feature name and value into human-readable description.
    
    Args:
        feature_name: Name of the feature
        feature_value: Value of the feature
        shap_value: SHAP contribution value
    
    Returns:
        Human-readable description string
    """
    # Handle days since features
    if 'days_since' in feature_name:
        if pd.isna(feature_value) or feature_value == 0:
            return f"No {feature_name.replace('days_since_last_', '').replace('_', ' ')} recorded"
        elif feature_value < 30:
            return f"Last {feature_name.replace('days_since_last_', '').replace('_', ' ')} {int(feature_value)} days ago (recent)"
        elif feature_value < 90:
            return f"Last {feature_name.replace('days_since_last_', '').replace('_', ' ')} {int(feature_value)} days ago (moderate inactivity)"
        elif feature_value < 180:
            return f"Last {feature_name.replace('days_since_last_', '').replace('_', ' ')} {int(feature_value)} days ago (high inactivity)"
        else:
            return f"Last {feature_name.replace('days_since_last_', '').replace('_', ' ')} {int(feature_value)} days ago (very high inactivity)"
    
    # Handle probability features
    if 'probability' in feature_name:
        prob_pct = feature_value * 100
        if prob_pct < 33:
            return f"Churn probability {prob_pct:.1f}% (low risk)"
        elif prob_pct < 66:
            return f"Churn probability {prob_pct:.1f}% (medium risk)"
        else:
            return f"Churn probability {prob_pct:.1f}% (high risk)"
    
    # Handle amount features
    if 'amount' in feature_name or 'purchase' in feature_name:
        if feature_value >= 1000:
            return f"{feature_name.replace('_', ' ').title()} ${feature_value:,.0f} (high value)"
        elif feature_value >= 500:
            return f"{feature_name.replace('_', ' ').title()} ${feature_value:,.0f} (medium value)"
        else:
            return f"{feature_name.replace('_', ' ').title()} ${feature_value:,.0f} (low value)"
    
    # Handle flag features
    if 'flag' in feature_name:
        flag_value = "yes" if feature_value == 1 else "no"
        return f"{feature_name.replace('_', ' ').title()} = {flag_value}"
    
    # Handle ratio/trend features
    if 'ratio' in feature_name or 'trend' in feature_name:
        if feature_value < 0.7:
            return f"{feature_name.replace('_', ' ').title()} = {feature_value:.2f} (declining trend)"
        elif feature_value > 1.3:
            return f"{feature_name.replace('_', ' ').title()} = {feature_value:.2f} (increasing trend)"
        else:
            return f"{feature_name.replace('_', ' ').title()} = {feature_value:.2f} (stable)"
    
    # Handle count features
    if 'last' in feature_name and ('30d' in feature_name or '60d' in feature_name or '90d' in feature_name):
        return f"{feature_name.replace('_', ' ').title()} = {int(feature_value)}"
    
    # Handle payment features
    if 'payment' in feature_name or 'decline' in feature_name or 'failed' in feature_name:
        if feature_value > 0:
            return f"{feature_name.replace('_', ' ').title()} = {feature_value} (payment issues detected)"
        else:
            return f"{feature_name.replace('_', ' ').title()} = {feature_value} (no payment issues)"
    
    # Default formatting
    return f"{feature_name.replace('_', ' ').title()} = {feature_value}"


def generate_segment_explanations_for_horizon(df, model, X_scaled, feature_names, 
                                             horizon='60d', top_n=5, shap_values=None):
    """
    Generate segment explanations for all customers for a specific horizon.
    
    Args:
        df: DataFrame with customer features, predictions, and assigned segments
        model: Trained model for SHAP computation
        X_scaled: Scaled feature matrix
        feature_names: List of feature names
        horizon: Prediction horizon ('30d', '60d', or '90d')
        top_n: Number of top drivers to include in explanation
    
    Returns:
        DataFrame with segment_explanation_{horizon} column added
    """
    prob_col = f'churn_{horizon}_probability'
    segment_id_col = f'top_segment_id_{horizon}'
    explanation_col = f'segment_explanation_{horizon}'
    
    if segment_id_col not in df.columns:
        print(f"  ⚠ Warning: {segment_id_col} not found, skipping explanation generation")
        df[explanation_col] = ''
        return df
    
    # Look up segment names from config
    from utils.config import SEGMENT_IDS
    seg_id_to_name = {v: k for k, v in SEGMENT_IDS.items()}
    
    print(f"  Generating segment explanations for {horizon}...")
    
    # Initialize explanation column
    df[explanation_col] = ''
    
    # Compute SHAP values for all customers (or reuse precomputed values)
    if shap_values is None:
        print(f"    Computing SHAP values...")
        shap_values = compute_shap_values(model, X_scaled, feature_names, show_progress=False)
    
    # Generate explanations
    print(f"    Generating explanations...")
    explanations = []
    
    # Use enumerate to get positional index (SHAP values are indexed by position, not DataFrame index)
    for pos_idx, (orig_idx, row) in enumerate(df.iterrows()):
        if pd.isna(row[segment_id_col]) or row[segment_id_col] == '':
            explanations.append('')
            continue
        
        # Get segment name from ID
        segment_id = row[segment_id_col]
        segment_name = seg_id_to_name.get(segment_id, segment_id)
        
        # Get top drivers for this customer (use positional index, not DataFrame index)
        customer_shap = shap_values[pos_idx]
        top_drivers = get_top_drivers(shap_values, feature_names, pos_idx, top_n=top_n)
        
        # Generate explanation
        explanation = generate_segment_explanation(
            row, top_drivers, shap_values, feature_names, pos_idx,
            segment_name, row[prob_col], horizon
        )
        explanations.append(explanation)
    
    df[explanation_col] = explanations
    
    print(f"    ✓ Generated explanations for {len([e for e in explanations if e])} customers")
    
    return df


def generate_segment_explanations(df, models_dict, X_scaled_dict, feature_names_dict,
                                  shap_values_dict=None):
    """
    Generate segment explanations for all horizons.
    
    Args:
        df: DataFrame with customer features, predictions, and assigned segments
        models_dict: Dictionary mapping horizon to model {'30d': model, '60d': model, '90d': model}
        X_scaled_dict: Dictionary mapping horizon to scaled features
        feature_names_dict: Dictionary mapping horizon to feature names
    
    Returns:
        DataFrame with segment_explanation columns added
    """
    print("\n[SEGMENT EXPLANATIONS] Generating explanations...")
    
    for horizon in ['30d', '60d', '90d']:
        if horizon not in models_dict or horizon not in X_scaled_dict:
            print(f"  ⚠ Skipping {horizon} - missing model or features")
            df[f'segment_explanation_{horizon}'] = ''
            continue
        
        # Get precomputed SHAP values for this horizon if available
        shap_values = None
        if shap_values_dict is not None and horizon in shap_values_dict:
            shap_values = shap_values_dict[horizon]
        
        df = generate_segment_explanations_for_horizon(
            df, models_dict[horizon], X_scaled_dict[horizon],
            feature_names_dict[horizon], horizon, shap_values=shap_values
        )
    
    return df

