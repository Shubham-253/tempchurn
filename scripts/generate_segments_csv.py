"""
Generate Segments Table CSV
===========================

Generates CSV file for retainiq_suggested_segments table from prediction CSV.
Combines segment definition (segment_id, segment_name) with segment metrics.

Usage:
    python scripts/generate_segments_csv.py --prediction-csv outputs/predictions/churn_predictions_with_drivers_2025_01_11.csv
"""

import pandas as pd
import numpy as np
import json
import argparse
import os
import sys
import re
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import (
    OUTPUTS_DATABASE_TABLES_DIR,
    LOW_RISK_THRESHOLD, MEDIUM_RISK_THRESHOLD, AT_RISK_THRESHOLD,
    LEGACY_SEGMENT_IDS, LEGACY_SEGMENT_ID_TO_NAME
)

# Segment metadata from SEGMENT_MAPPING.md
# Segment ID mapping uses LEGACY_SEGMENT_IDS from utils.config
# Updated Jan 2026: More business-friendly segment names
# SEG001=Billing Issue Risk, SEG002=Low Engagement, SEG003=Visit Decline Trend, SEG004=Decreasing Wallet Share, SEG005=Early Usage Risk

SEGMENT_DESCRIPTIONS = {
    'Billing Issue Risk': 'Payment-related issues that indicate financial problems',
    'Low Engagement': 'Customers who have become inactive or stopped engaging',
    'Visit Decline Trend': 'Declining visit frequency and engagement patterns',
    'Decreasing Wallet Share': 'Declining spending patterns and monetary value',
    'Early Usage Risk': 'Customer lifecycle and account status risks'
}

SEGMENT_FEATURES = {
    # Updated Jan 2026 - Feature Optimization: Removed 5 redundant, added 10 composite features
    'Billing Issue Risk': [
        'failed_payment_ratio', 'days_since_last_billing', 'days_since_last_successful_payment',
        'recent_payment_failures_30d',  # 60d/90d removed as redundant
        'consecutive_failed_payments',
        'has_payment_issue_status', 'historical_payment_issue_count',
        'days_until_next_bill', 'recurring_plan_status_id',  # MOVED from Early Usage Risk
        'payment_streak'  # NEW: Consecutive successful payments (inverted risk indicator)
    ],
    'Low Engagement': [
        'days_since_last_visit', 'visit_gap_days', 'recently_inactive_flag',
        'has_voluntary_churn_status',
        'has_active_recurring_plan',  # MOVED from Early Usage Risk
        'days_since_status_change',  # NEW: Status instability indicator  
        'voluntary_churn_risk',  # NEW: Voluntary churn + inactivity interaction
        'critical_inactivity',  # NEW: Multiple inactivity risk signals
        'engagement_score',  # NEW: Composite engagement metric (inverted)
        'billing_engagement_score'  # NEW: Payment relationship health (inverted)
    ],
    'Visit Decline Trend': [
        'visit_trend_ratio',  # Declining trend ratio
        'visit_acceleration',  # NEW: Negative acceleration = rapid decline
        'visit_consistency_score',  # NEW: Erratic behavior indicator (inverted)
        'accelerated_decline'  # NEW: Rapid engagement drop flag
        # NOTE: items_last_* features removed - no purchase data in billing
    ],
    'Decreasing Wallet Share': [
        'total_billing_amount', 'total_recurring_amount', 'billing_amount_trend',
        'billing_change_status', 'high_value_flag',
        'billing_to_plan_ratio'  # NEW: Underbilling = reduced usage indicator
    ],
    'Early Usage Risk': [
        'customer_tenure_days', 'new_customer_flag',
        'account_active',  # May not exist in current data
        'num_washbook_accounts'
        # REMOVED: has_multiple_washbooks (redundant with num_washbook_accounts)
        # MOVED OUT: days_until_next_bill, recurring_plan_status_id → Billing Issue Risk
        # MOVED OUT: has_active_recurring_plan → Low Engagement
    ]
}

SEGMENT_CAMPAIGNS = {
    'Billing Issue Risk': 'Payment Resolution Campaign',
    'Low Engagement': 'Win-Back Inactive Members',
    'Visit Decline Trend': 'Re-engagement Visit Campaign',
    'Decreasing Wallet Share': 'Spend Recovery Campaign',
    'Early Usage Risk': 'New Customer Onboarding'
}

SEGMENT_COMMUNICATION = {
    'Billing Issue Risk': 'email',
    'Low Engagement': 'email',
    'Visit Decline Trend': 'email',
    'Decreasing Wallet Share': 'email',
    'Early Usage Risk': 'email'
}


def get_risk_level(avg_prob):
    """
    Determine risk level from average churn probability (decimal 0-1).
    
    Risk thresholds (from utils/config.py, updated Jan 2026):
    - LOW_RISK_THRESHOLD = 0.50 (50%) - Below this is Low
    - MEDIUM_RISK_THRESHOLD = 0.60 (60%) - Above this is High
    
    Risk Level Definitions:
    - 'High': avg_prob >= 0.60 (60% or higher) - Immediate attention required
    - 'Medium': 0.50 <= avg_prob < 0.60 (50-60%) - Monitor closely
    - 'Low': avg_prob < 0.50 (below 50%) - Standard monitoring
    
    Note: For campaign targeting, we use AT_RISK_THRESHOLD (50%) which includes
    both Medium and High risk customers (avg_prob >= 50%).
    
    Returns:
    - 'High': avg_prob >= 0.70 (70% or higher)
    - 'Medium': 0.50 <= avg_prob < 0.70 (50-70%)
    - 'Low': avg_prob < 0.50 (below 50%)
    """
    if avg_prob >= MEDIUM_RISK_THRESHOLD:
        return 'High'
    elif avg_prob >= LOW_RISK_THRESHOLD:
        return 'Medium'
    else:
        return 'Low'


def aggregate_top_drivers_by_segment(df, segment_id, horizon='30d'):
    """
    Aggregate top 5 churn drivers for a specific legacy driver segment and horizon.
    Collects drivers from top_1 through top_5 features and aggregates by frequency.
    Returns JSONB array format.
    
    Args:
        df: Predictions DataFrame
        segment_id: Segment ID (e.g., 'SEG001', 'SEG002') - NOT segment name
        horizon: Forecast window ('30d', '60d', '90d')
    
    Returns:
        JSON string with top 5 drivers by frequency across all top_1 through top_5 features
    """
    segment_col = f'top_segment_id_{horizon}'
    if segment_col not in df.columns:
        return None

    segment_df = df[df[segment_col] == segment_id]
    if len(segment_df) == 0:
        return None
    
    # Collect all driver features from top_1 through top_5
    all_drivers = []
    for rank in range(1, 6):  # top_1 through top_5
        driver_col = f'driver_{horizon}_top_{rank}_feature'
        if driver_col in segment_df.columns:
            # Get all non-null driver features for this rank
            drivers_at_rank = segment_df[driver_col].dropna()
            drivers_at_rank = drivers_at_rank[drivers_at_rank != '']
            all_drivers.extend(drivers_at_rank.tolist())
    
    if len(all_drivers) == 0:
        return None
    
    # Count frequency of each driver across all ranks
    driver_counts = pd.Series(all_drivers).value_counts().head(5)
    drivers = []
    
    for driver, count in driver_counts.items():
        if pd.notna(driver) and driver != '':
            drivers.append({
                "driver": driver,
                "count": int(count)
            })
    
    return json.dumps(drivers) if drivers else None


def generate_segments_table(prediction_csv_path=None, output_path=None, region_filter=None):
    """
    Generate segments table from prediction CSV.
    
    Args:
        prediction_csv_path (str): Path to prediction CSV
        output_path (str): Path to save partial CSV
        region_filter (str): Region name to filter by
    """
    print("=" * 80)
    print("GENERATING SEGMENTS TABLE CSV")
    print("=" * 80)
    
    # Load prediction data
    print(f"\nLoading prediction data from: {prediction_csv_path}")
    df = pd.read_csv(prediction_csv_path)
    print(f"  ✓ Loaded {len(df):,} customer predictions")
    
    # Extract snapshot date from prediction data (preferred method)
    # Process ALL snapshots found in the prediction file
    # Process ALL snapshots found in the prediction file
    if 'snapshot_timestamp' in df.columns:
        # Filter by region if requested
        if region_filter:
            print(f"  Filtering by region: {region_filter}")
            if 'region' in df.columns:
                df = df[df['region'] == region_filter]
            elif 'region_id' in df.columns:
                df = df[df['region_id'] == region_filter]
            print(f"  ✓ Filtered to {len(df):,} rows")

        # Grouping
        group_cols = ['snapshot_timestamp']
        has_region = False
        if 'region' in df.columns:
            group_cols.append('region')
            has_region = True
        elif 'region_id' in df.columns:
            group_cols.append('region_id')
            has_region = True

        try:
            groups = df.groupby(group_cols).size().reset_index()[group_cols]
        except KeyError:
             print("  ⚠ Grouping columns not found!")
             groups = pd.DataFrame({'snapshot_timestamp': [df['snapshot_timestamp'].iloc[0]]})

        all_segment_rows = []
        segment_rows = []
        
        # Iterate over unique combinations
        for _, group_row in groups.iterrows():
            snapshot_timestamp_str = str(group_row['snapshot_timestamp'])
            
            # Extract region_id if available
            region_id = ''
            if 'region_id' in group_cols:
                region_id = str(group_row['region_id'])
            elif has_region and 'region' in group_cols:
                 # Map name to ID if needed
                 from utils.config import REGION_IDS
                 r_name = str(group_row['region'])
                 region_id = REGION_IDS.get(r_name, r_name)

            # Filter dataframe to this group
            mask = (df['snapshot_timestamp'] == snapshot_timestamp_str)
            if has_region:
                if 'region' in group_cols:
                    mask &= (df['region'] == group_row['region'])
                else:
                    mask &= (df['region_id'] == group_row['region_id'])
            
            snapshot_df = df[mask].copy()
            
            print(f"  Processing snapshot: {snapshot_timestamp_str} (Region: {region_id}) - {len(snapshot_df)} rows")

            snapshot_segment_rows = []
            
            # Use Legacy segments for now (consistent with fallback)
            legacy_segment_names = list(LEGACY_SEGMENT_IDS.keys())
            
            # Initialize row_id (should probably look up max, but for now local increment is okay if we append carefully)
            # If we are inside the 'if' block, we haven't set row_id yet
            if 'row_id' not in locals():
                 row_id = 1 

            for horizon in ['30d', '60d', '90d']:
                prob_col = f'churn_{horizon}_probability'
                segment_col = f'top_segment_id_{horizon}'
                
                if segment_col not in snapshot_df.columns or prob_col not in snapshot_df.columns:
                    continue

                for segment_name in legacy_segment_names:
                    segment_id = LEGACY_SEGMENT_IDS[segment_name]
                    
                    # Filter to this segment
                    segment_df = snapshot_df[snapshot_df[segment_col] == segment_id]
                    
                    # Filter to at-risk (for metrics)
                    at_risk_mask = segment_df[prob_col] >= AT_RISK_THRESHOLD
                    at_risk_segment_df = segment_df[at_risk_mask]

                    total_segment_count = len(segment_df)
                    target_customer_count = len(at_risk_segment_df)
                    
                    if target_customer_count == 0:
                        avg_churn_probability = 0.0
                        risk_level = 'Low'
                        top_churn_drivers = None
                    else:
                        avg_churn_probability = at_risk_segment_df[prob_col].mean()
                        risk_level = get_risk_level(avg_churn_probability)
                    
                    if target_customer_count > 0:
                        at_risk_df = snapshot_df[snapshot_df[prob_col] >= AT_RISK_THRESHOLD].copy()
                        top_churn_drivers = aggregate_top_drivers_by_segment(at_risk_df, segment_id, horizon)
                    else:
                        top_churn_drivers = None
                    
                    segment_description = SEGMENT_DESCRIPTIONS.get(segment_name, '')
                    segment_features = SEGMENT_FEATURES.get(segment_name, [])
                    segment_attributes = {
                        'focus': segment_description,
                        'features': segment_features,
                        'feature_count': len(segment_features)
                    }
                    
                    if target_customer_count > 0:
                        avg_prob_pct = round(avg_churn_probability * 100, 2)
                        why_suggested = f"{segment_description}. Average churn probability: {avg_prob_pct}% for {target_customer_count:,} customers."
                    else:
                        why_suggested = f"{segment_description}. No customers currently in this segment."
                    
                    suggested_campaign_name = SEGMENT_CAMPAIGNS.get(segment_name, '')
                    communication_type = SEGMENT_COMMUNICATION.get(segment_name, 'email')
                    priority_score = round(avg_churn_probability * target_customer_count, 2) if target_customer_count > 0 else 0.0
                    
                    row = {
                        'id': row_id,
                        'region_id': region_id,  # Populated region_id
                        'snapshot_timestamp': snapshot_timestamp_str,
                        'forecast_window': horizon,
                        'segment_name': segment_name,
                        'segment_id': segment_id,
                        'segment_description': segment_description,
                        'target_customer_count': int(target_customer_count),
                        'avg_churn_probability': round(avg_churn_probability * 100, 2),
                        'risk_level': risk_level,
                        'segment_attributes': json.dumps(segment_attributes),
                        'top_churn_drivers': top_churn_drivers if top_churn_drivers else '',
                        'why_suggested': why_suggested,
                        'suggested_campaign_name': suggested_campaign_name,
                        'communication_type': communication_type,
                        'status': 'PENDING',
                        'dismissed_reason': '',
                        'dismissed_at': '',
                        'created_segment_id': '',
                        'created_campaign_id': '',
                        'priority_score': priority_score,
                        'rank': 0,
                        'sync_batch_id': '',
                        'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    snapshot_segment_rows.append(row)
                    row_id += 1
            
            all_segment_rows.extend(snapshot_segment_rows)
        
        # Use collected rows from all snapshots
        segment_rows = all_segment_rows
        # Use most recent snapshot date for display
        snapshot_date = snapshot_date if 'snapshot_date' in locals() else None
        snapshot_timestamp = snapshot_timestamp if 'snapshot_timestamp' in locals() else None
    else:
        # Fallback: Extract snapshot date from filename (format: churn_predictions_with_drivers_YYYY_MM_DD.csv)
        filename = os.path.basename(prediction_csv_path)
        date_match = re.search(r'(\d{4})_(\d{2})_(\d{2})', filename)
        if date_match:
            year, month, day = date_match.groups()
            snapshot_date = f"{year}-{month}-{day}"
            snapshot_timestamp = f"{snapshot_date} 00:00:00"
            print(f"  ✓ Extracted snapshot date from filename: {snapshot_date}")
        else:
            # Last resort: Use current time
            snapshot_timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            snapshot_date = datetime.now().strftime('%Y-%m-%d')
            print(f"  ⚠ Warning: Could not extract snapshot date, using current date: {snapshot_date}")
    
    # If we didn't process snapshots above (no snapshot_timestamp column), process single snapshot
    if 'segment_rows' not in locals():
        # Generate rows: one per segment per horizon (5 segments × 3 horizons = 15 rows)
        segment_rows = []
        
        # Get starting row_id (check existing file if appending)
        output_path_default = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'segments_table.csv')
        if os.path.exists(output_path_default):
            try:
                existing_df = pd.read_csv(output_path_default, low_memory=False)
                row_id = existing_df['id'].max() + 1 if 'id' in existing_df.columns and len(existing_df) > 0 else 1
            except (pd.errors.EmptyDataError, ValueError, Exception) as e:
                print(f"    ⚠ Warning: Could not read existing segments file (may be empty): {e}")
                row_id = 1
        else:
            row_id = 1
        
        # Legacy 5 driver segments from SEGMENT_MAPPING.md
        # Get segment names and IDs from config
        legacy_segment_names = list(LEGACY_SEGMENT_IDS.keys())
        legacy_segment_ids = list(LEGACY_SEGMENT_IDS.values())

        for horizon in ['30d', '60d', '90d']:
            prob_col = f'churn_{horizon}_probability'
            risk_col = f'churn_{horizon}_risk_category'
            segment_col = f'top_segment_id_{horizon}'

            # Require the segment column; everything derives from that
            if segment_col not in df.columns:
                print(f"  ⚠ Warning: Missing segment column {segment_col} for {horizon}, skipping")
                continue

            if prob_col not in df.columns:
                print(f"  ⚠ Warning: Missing probability column {prob_col} for {horizon}, skipping")
                continue
            
            # Use the 5 legacy driver segments (Fixed list)
            all_segments = legacy_segment_names

            print(f"  Processing {horizon}: {len(all_segments)} legacy segments (will compute metrics even if 0 customers)")
            
            # Process ALL defined segments (even if they have 0 customers)
            for segment_name in all_segments:
                if segment_name == '' or pd.isna(segment_name):
                    continue
                
                # Get segment ID for this segment
                segment_id = LEGACY_SEGMENT_IDS[segment_name]
                
                # Filter to this segment by ID (prediction CSV now has IDs, not names)
                segment_df = df[df[segment_col] == segment_id]
            
            # Process ALL defined segments (even if they have 0 customers)
            for segment_name in all_segments:
                if segment_name == '' or pd.isna(segment_name):
                    continue
                
                # Get segment ID for this segment
                segment_id = LEGACY_SEGMENT_IDS[segment_name]
                
                # Filter to this segment by ID (prediction CSV now has IDs, not names)
                segment_df = df[df[segment_col] == segment_id]
                
                # IMPORTANT: target_customer_count should only include AT-RISK customers
                # 
                # AT-RISK DEFINITION (for retention campaign targeting):
                # - AT_RISK_THRESHOLD = 0.50 (50% churn probability)
                # - Includes both Medium Risk (50-70%) + High Risk (>=70%)
                # - Why: We only want to target customers who actually need intervention
                # - Low risk customers (<50%) are excluded from campaign targeting
                #
                # RISK CATEGORIZATION (for reporting):
                # - Low Risk: <50% probability
                # - Medium Risk: 50-70% probability  
                # - High Risk: >=70% probability
                #
                # Filter to only at-risk customers (Medium + High risk, probability >= 50%)
                # Always recalculate from probabilities to ensure we use new thresholds (don't trust stored risk categories)
                at_risk_mask = segment_df[prob_col] >= AT_RISK_THRESHOLD
                at_risk_segment_df = segment_df[at_risk_mask]
                
                # Calculate metrics (handle 0 customers case)
                # target_customer_count = count of AT-RISK customers in this segment (for campaign targeting)
                # This ensures we only target customers who are actually at risk, not low-risk customers
                total_segment_count = len(segment_df)
                target_customer_count = len(at_risk_segment_df)
                low_risk_count = total_segment_count - target_customer_count
                
                # Debug logging to help diagnose discrepancies
                if total_segment_count > 0 and target_customer_count != total_segment_count:
                    print(f"    {segment_name} ({horizon}): {total_segment_count:,} total, {target_customer_count:,} at-risk, {low_risk_count:,} low-risk")
                
                if target_customer_count == 0:
                    # Segment has no at-risk customers - use default values
                    avg_churn_probability = 0.0
                    risk_level = 'Low'
                    top_churn_drivers = None
                    print(f"    ⚠ {segment_name}: 0 at-risk customers (included with default values)")
                else:
                    # Segment has at-risk customers - calculate metrics
                    # Use at-risk customers only for avg_churn_probability (since that's who we're targeting)
                    avg_churn_probability = at_risk_segment_df[prob_col].mean()
                    risk_level = get_risk_level(avg_churn_probability)
                
                # Top churn drivers for this segment (only if segment has at-risk customers)
                # Filter to at-risk customers when aggregating drivers
                if target_customer_count > 0:
                    # Aggregate drivers from at-risk customers only
                    # aggregate_top_drivers_by_segment filters by segment_id internally,
                    # so we need to pass a df that's already filtered to at-risk customers
                    # Create a temporary df with only at-risk customers, then function will filter by segment
                    # Always recalculate from probabilities to ensure we use new thresholds
                    at_risk_df = df[df[prob_col] >= AT_RISK_THRESHOLD].copy()
                    top_churn_drivers = aggregate_top_drivers_by_segment(at_risk_df, segment_id, horizon)
                else:
                    top_churn_drivers = None
                
                # Populate segment metadata
                segment_description = SEGMENT_DESCRIPTIONS.get(segment_name, '')
                segment_features = SEGMENT_FEATURES.get(segment_name, [])
                segment_attributes = {
                    'focus': segment_description,
                    'features': segment_features,
                    'feature_count': len(segment_features)
                }
                
                # Generate why_suggested from description and probability
                # Format: "Description. Average churn probability: X% for Y customers."
                if target_customer_count > 0:
                    avg_prob_pct = round(avg_churn_probability * 100, 2)
                    why_suggested = f"{segment_description}. Average churn probability: {avg_prob_pct}% for {target_customer_count:,} customers."
                else:
                    why_suggested = f"{segment_description}. No customers currently in this segment."
                
                # Map to campaign and communication type
                suggested_campaign_name = SEGMENT_CAMPAIGNS.get(segment_name, '')
                communication_type = SEGMENT_COMMUNICATION.get(segment_name, 'email')
                
                # Calculate priority score: avg_churn_probability (decimal) * target_customer_count
                # This represents the "expected churn count" for the segment
                # Higher score = more customers at risk = higher priority
                # Example: 0.68 probability * 9856 customers = 6,702 expected churn events
                priority_score = round(avg_churn_probability * target_customer_count, 2) if target_customer_count > 0 else 0.0
                
                # Create row
                row = {
                    # Primary Key (bigserial - sequential)
                    'id': row_id,
                    
                    # Region (empty - no region data)
                    'region_id': '',
                    
                    # Time Dimension
                    'snapshot_timestamp': snapshot_timestamp,
                    
                    # Forecast Window
                    'forecast_window': horizon,
                    
                    # Segment Details (legacy 5 driver segments)
                    'segment_name': segment_name,
                    'segment_id': segment_id,  # Segment ID: SEG001-SEG005
                    'segment_description': segment_description,
                    
                    # Audience Metrics
                    'target_customer_count': int(target_customer_count),
                    'avg_churn_probability': round(avg_churn_probability * 100, 2),  # Convert to percentage
                    
                    # Risk Classification
                    'risk_level': risk_level,
                    
                    # Segment Criteria (JSONB) – populated from SEGMENT_MAPPING.md
                    'segment_attributes': json.dumps(segment_attributes),
                    
                    # Top Churn Drivers (JSONB)
                    'top_churn_drivers': top_churn_drivers if top_churn_drivers else '',
                    
                    # Why suggested - generated from description and metrics
                    'why_suggested': why_suggested,
                    
                    # audience_segment_attributes: REMOVED - duplicate of segment_attributes
                    
                    # suggested_campaign_name: Mapped from segment
                    'suggested_campaign_name': suggested_campaign_name,
                    
                    # communication_type: Derived from segment
                    'communication_type': communication_type,
                    
                    # Status Tracking
                    'status': 'PENDING',  # Default status
                    'dismissed_reason': '',
                    'dismissed_at': '',
                    
                    # Links to Created Entities
                    'created_segment_id': '',
                    'created_campaign_id': '',
                    
                    # Priority/Ranking - calculated
                    'priority_score': priority_score,
                    
                    # rank: Will be calculated after all rows are created
                    'rank': 0,
                    
                    # Sync Metadata
                    'sync_batch_id': '',
                    'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
                
                segment_rows.append(row)
                row_id += 1  # Increment for next row
    
    # Create DataFrame
    segments_df = pd.DataFrame(segment_rows)
    
    # Calculate rank within each horizon (by priority_score descending)
    if len(segments_df) > 0:
        segments_df['rank'] = segments_df.groupby('forecast_window')['priority_score'].rank(method='dense', ascending=False).astype(int)
    
    # Set output path
    if output_path is None:
        os.makedirs(OUTPUTS_DATABASE_TABLES_DIR, exist_ok=True)
        output_path = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'segments_table.csv')
    
    # Append to existing file if it exists, otherwise create new
    if os.path.exists(output_path):
        try:
            existing_df = pd.read_csv(output_path, low_memory=False)
            # Check if file is empty
            if len(existing_df) == 0:
                existing_df = pd.DataFrame()  # Create empty DataFrame with no columns
        except (pd.errors.EmptyDataError, ValueError, Exception) as e:
            # File exists but is empty or invalid
            print(f"  ⚠ Warning: Could not read existing segments file (may be empty): {e}")
            existing_df = pd.DataFrame()
        
        # Check which snapshots we're processing and remove existing rows for those snapshots
        if len(existing_df) > 0 and 'snapshot_timestamp' in existing_df.columns and len(segments_df) > 0:
            # Get unique snapshot dates from new rows
            new_snapshot_dates = segments_df['snapshot_timestamp'].str[:10].unique()
            existing_snapshots = existing_df['snapshot_timestamp'].str[:10].unique()
            
            # Remove existing rows for any snapshots we're regenerating
            snapshots_to_remove = [s for s in new_snapshot_dates if s in existing_snapshots]
            if snapshots_to_remove:
                print(f"  ⚠ Warning: Removing existing rows for snapshots: {snapshots_to_remove}")
                for snap_date in snapshots_to_remove:
                    existing_df = existing_df[~existing_df['snapshot_timestamp'].str.startswith(snap_date)]
        
        # Append new rows
        segments_df = pd.concat([existing_df, segments_df], ignore_index=True)
        print(f"  ✓ Appended to existing file")
    else:
        print(f"  ✓ Creating new file")
    
    # Sort by snapshot timestamp, horizon, and segment name for consistency
    if len(segments_df) > 0:
        if 'snapshot_timestamp' in segments_df.columns:
            segments_df = segments_df.sort_values(['snapshot_timestamp', 'forecast_window', 'segment_name'], ascending=[False, True, True])
        else:
            segments_df = segments_df.sort_values(['segment_name', 'target_customer_count'], ascending=[True, False])
    
    # Save CSV
    segments_df.to_csv(output_path, index=False, encoding='utf-8')
    print(f"\n✓ Saved segments table to: {output_path}")
    print(f"  Total rows: {len(segments_df)} (including {len(segment_rows)} new rows)")
    print(f"  Columns: {len(segments_df.columns)}")
    
    # Print summary
    if len(segments_df) > 0:
        print(f"\n  Summary:")
        print(f"    Total segments: {len(segments_df)}")
        print(f"    Unique segment names: {segments_df['segment_name'].nunique()}")
        if 'snapshot_timestamp' in segments_df.columns:
            unique_snapshots = segments_df['snapshot_timestamp'].str[:10].nunique()
            print(f"    Unique snapshots: {unique_snapshots}")
    
    return segments_df


def main():
    parser = argparse.ArgumentParser(description='Generate segments table CSV')
    parser.add_argument('--prediction-csv', required=True,
                       help='Path to prediction CSV file')
    parser.add_argument('--output', default=None,
                       help='Output CSV path (default: outputs/database_tables/segments_table.csv)')
    
    args = parser.parse_args()
    
    generate_segments_table(args.prediction_csv, args.output)


if __name__ == '__main__':
    main()

