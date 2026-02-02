"""
Churn Driver Explanation Module
===============================

Provides functions to compute SHAP values and generate human-readable
explanations for churn predictions.
"""

import numpy as np
import pandas as pd
from prediction.feature_mapping import get_feature_reason

try:
    import shap
    SHAP_AVAILABLE = True
except ImportError:
    SHAP_AVAILABLE = False
    print("WARNING: SHAP library not available. Install with: pip install shap")


def compute_shap_values(model, X_scaled, feature_names, batch_size=1000, show_progress=True):
    """
    Compute SHAP values for customers using TreeExplainer (optimized for performance).
    
    Args:
        model: Trained RandomForest model
        X_scaled: Scaled feature matrix (n_samples, n_features)
        feature_names: List of feature names
        batch_size: Batch size for processing (increased to 1000 for better performance)
        show_progress: Whether to show progress indicators
    
    Returns:
        shap_values: Array of SHAP values (n_samples, n_features)
    """
    if not SHAP_AVAILABLE:
        raise ImportError("SHAP library is required. Install with: pip install shap")
    
    if show_progress:
        print(f"  Computing SHAP values for {len(X_scaled):,} customers...")
    
    # Create explainer with optimized settings for faster computation
    # Using 'tree_path_dependent' is faster than 'interventional' for tree models
    try:
        explainer = shap.TreeExplainer(model, feature_perturbation='tree_path_dependent')
    except:
        # Fallback if feature_perturbation not supported
        explainer = shap.TreeExplainer(model)
    
    # Optimize batch size based on dataset size
    # For large datasets, use larger batches for better performance
    if len(X_scaled) > 5000:
        batch_size = min(batch_size * 2, 2000)  # Use larger batches for very large datasets
    
    # Compute SHAP values (handle batch processing for large datasets)
    if len(X_scaled) > batch_size:
        if show_progress:
            print(f"  Processing in batches of {batch_size:,} (optimized for performance)...")
        shap_values_list = []
        total_batches = (len(X_scaled) + batch_size - 1) // batch_size
        
        # Use vectorized batch processing
        for i in range(0, len(X_scaled), batch_size):
            batch = X_scaled[i:i+batch_size]
            # Use check_additivity=False for faster computation (slight approximation)
            batch_shap = explainer.shap_values(batch, check_additivity=False)
            
            # Handle different SHAP output formats
            if isinstance(batch_shap, list):
                batch_shap = batch_shap[1]  # Positive class (churn=1)
            elif len(batch_shap.shape) == 3:
                batch_shap = batch_shap[:, :, 1]  # Positive class
            
            shap_values_list.append(batch_shap)
            batch_num = i // batch_size + 1
            if show_progress:
                print(f"    Processed {min(i+batch_size, len(X_scaled)):,}/{len(X_scaled):,} customers "
                      f"({batch_num}/{total_batches} batches)...")
        
        shap_values = np.vstack(shap_values_list)
    else:
        # For smaller datasets, compute all at once (faster)
        shap_values = explainer.shap_values(X_scaled, check_additivity=False)
        
        # Handle different SHAP output formats
        if isinstance(shap_values, list):
            shap_values = shap_values[1]  # Positive class (churn=1)
        elif len(shap_values.shape) == 3:
            shap_values = shap_values[:, :, 1]  # Positive class
    
    if show_progress:
        print(f"  ✓ SHAP values computed: shape {shap_values.shape}")
    
    return shap_values


def get_top_drivers(shap_values, feature_names, customer_idx, top_n=3):
    """
    Extract top contributing features (drivers) for a specific customer.
    
    Args:
        shap_values: Array of SHAP values (n_samples, n_features)
        feature_names: List of feature names
        customer_idx: Index of the customer in the dataset
        top_n: Number of top drivers to return
    
    Returns:
        List of tuples: [(feature_name, shap_value, rank), ...]
        Sorted by absolute SHAP value (descending)
    """
    customer_shap = shap_values[customer_idx]
    
    # Get indices sorted by absolute SHAP value (descending)
    sorted_indices = np.argsort(np.abs(customer_shap))[::-1]
    
    top_drivers = []
    for i, idx in enumerate(sorted_indices[:top_n]):
        feature_name = feature_names[idx]
        shap_value = customer_shap[idx]
        top_drivers.append((feature_name, shap_value, i + 1))
    
    return top_drivers


def generate_human_readable_explanation(customer_features, top_drivers, shap_values, 
                                       feature_names, customer_idx, churn_probability):
    """
    Generate human-readable text explanation for a customer's churn risk.
    
    Args:
        customer_features: DataFrame row or dict with customer features
        top_drivers: List of top drivers from get_top_drivers()
        shap_values: Array of SHAP values
        feature_names: List of feature names
        customer_idx: Index of the customer
        churn_probability: Predicted churn probability
    
    Returns:
        Human-readable explanation string
    """
    from utils.config import LOW_RISK_THRESHOLD, MEDIUM_RISK_THRESHOLD
    
    # Determine risk level
    if churn_probability >= MEDIUM_RISK_THRESHOLD: # >= 0.60
        risk_level = "High"
    elif churn_probability >= LOW_RISK_THRESHOLD: # >= 0.50
        risk_level = "Medium"
    else:
        risk_level = "Low"
    
    explanation_parts = [f"{risk_level} churn risk ({churn_probability:.1%} probability) due to:"]
    
    for i, (feature_name, shap_value, rank) in enumerate(top_drivers, 1):
        # Get feature value
        if isinstance(customer_features, pd.Series):
            feature_value = customer_features[feature_name]
        elif isinstance(customer_features, dict):
            feature_value = customer_features.get(feature_name, 0)
        else:
            feature_value = customer_features.iloc[0][feature_name] if hasattr(customer_features, 'iloc') else 0
        
        # Get human-readable reason
        reason = get_feature_reason(feature_name, feature_value, shap_value)
        
        # Format impact
        impact_direction = "increases" if shap_value > 0 else "decreases"
        impact_magnitude = abs(shap_value)
        
        explanation_parts.append(
            f"  ({i}) {reason} (impact: {impact_direction} risk by {impact_magnitude:.3f})"
        )
    
    return "\n".join(explanation_parts)


def map_feature_to_reason(feature_name, feature_value, shap_contribution):
    """
    Convert technical feature to business reason.
    
    This is a wrapper around get_feature_reason for backward compatibility.
    
    Args:
        feature_name: Name of the feature
        feature_value: Value of the feature
        shap_contribution: SHAP contribution value
    
    Returns:
        Human-readable reason string
    """
    return get_feature_reason(feature_name, feature_value, shap_contribution)


def compute_drivers_for_customers(model, X_scaled, feature_names, customer_features_df,
                                 customer_indices, top_n=3, model_type='60d',
                                 shap_values_full=None):
    """
    Compute drivers for a subset of customers (optimized for high-risk customers).
    
    Args:
        model: Trained model
        X_scaled: Full scaled feature matrix
        feature_names: List of feature names
        customer_features_df: DataFrame with customer features (for getting values)
        customer_indices: List/array of customer indices to compute drivers for
        top_n: Number of top drivers to return
        model_type: '60d' or '90d' (for labeling)
    
    Returns:
        Dictionary mapping customer_idx to driver information:
        {
            customer_idx: {
                'top_drivers': [(feature, shap, rank), ...],
                'explanation': 'human readable text',
                'driver_dict': {
                    'top_1_feature': ...,
                    'top_1_value': ...,
                    'top_1_shap': ...,
                    ...
                }
            }
        }
    """
    if len(customer_indices) == 0:
        return {}
    
    print(f"  Computing drivers for {len(customer_indices)} customers ({model_type} model)...")
    
    # Decide which SHAP values to use:
    # - If full-matrix SHAP has been precomputed, just subset it for these customers
    # - Otherwise, fall back to computing SHAP on the subset (backwards compatible)
    if shap_values_full is not None:
        shap_values = shap_values_full[customer_indices]
        X_subset = X_scaled[customer_indices]
    else:
        # Extract subset for SHAP computation (only compute for these customers)
        X_subset = X_scaled[customer_indices]
        # Compute SHAP values (optimized: only for high-risk customers)
        shap_values = compute_shap_values(model, X_subset, feature_names, show_progress=True)
    
    # Get predictions for explanation
    predictions = model.predict_proba(X_subset)[:, 1]
    
    drivers_dict = {}
    
    # Optimize: Pre-extract customer rows to avoid repeated iloc calls
    customer_rows = customer_features_df.iloc[customer_indices]

    # Vectorized computation of top drivers for all customers at once
    for i, customer_idx in enumerate(customer_indices):
        # Get top drivers
        top_drivers = get_top_drivers(shap_values, feature_names, i, top_n=top_n)
        
        # Get customer features (use pre-extracted row)
        customer_row = customer_rows.iloc[i]
        
        # Generate explanation (can be optimized further if needed)
        explanation = generate_human_readable_explanation(
            customer_row, top_drivers, shap_values, feature_names, i, predictions[i]
        )
        
        # Create driver dictionary for CSV output
        driver_dict = {}
        for rank, (feature_name, shap_value, _) in enumerate(top_drivers, 1):
            feature_value = customer_row[feature_name]
            driver_dict[f'top_{rank}_feature'] = feature_name
            driver_dict[f'top_{rank}_value'] = feature_value
            driver_dict[f'top_{rank}_shap'] = shap_value
            driver_dict[f'top_{rank}_impact'] = abs(shap_value)
        
        drivers_dict[customer_idx] = {
            'top_drivers': top_drivers,
            'explanation': explanation,
            'driver_dict': driver_dict
        }
    
    print(f"  ✓ Drivers computed for {len(customer_indices)} customers")
    
    return drivers_dict

