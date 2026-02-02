"""
Generate Trend Table CSV
========================

Generates CSV file for retainiq_monthly_trends table from monthly churn rates data.

Usage:
    python scripts/generate_trend_csv.py
"""

import pandas as pd
import argparse
import os
import sys
import uuid
import ast
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import (
    OUTPUTS_DATABASE_TABLES_DIR, MONTHLY_CHURN_RATES_PATH, OUTPUTS_PREDICTIONS_DIR,
    RECURRING_PLANS_PATH
)
import re
from datetime import timedelta


def extract_snapshot_timestamp_from_prediction_csv(prediction_csv_path):
    """
    Extract snapshot_timestamp from prediction CSV file.
    If multiple snapshots exist, returns the most recent one.
    Matches the logic used in generate_forecast_csv.py and generate_segments_csv.py.
    """
    if not prediction_csv_path or not os.path.exists(prediction_csv_path):
        return None
    
    try:
        # Read only the snapshot_timestamp column to get all unique values efficiently
        # First check if column exists
        header = pd.read_csv(prediction_csv_path, nrows=0)
        if 'snapshot_timestamp' not in header.columns:
            return None
        
        # Read only the snapshot_timestamp column
        df = pd.read_csv(prediction_csv_path, usecols=['snapshot_timestamp'])
        if len(df) == 0:
            return None
        
        # Get the most recent snapshot (max value)
        snapshot_timestamp = str(df['snapshot_timestamp'].max())
        # Extract date part (YYYY-MM-DD) from timestamp
        if ' ' in snapshot_timestamp:
            snapshot_date = snapshot_timestamp.split(' ')[0]
        else:
            snapshot_date = snapshot_timestamp[:10]
        # Return in format: YYYY-MM-DD HH:MM:SS
        if len(snapshot_timestamp) >= 19:
            return snapshot_timestamp
        else:
            return f"{snapshot_date} 00:00:00"
    except Exception as e:
        print(f"  ⚠ Warning: Could not read snapshot_timestamp from prediction CSV: {e}")
    
    # Fallback: Extract snapshot date from filename (format: churn_predictions_with_drivers_YYYY_MM_DD.csv)
    filename = os.path.basename(prediction_csv_path)
    match = re.search(r'(\d{4})[_-](\d{2})[_-](\d{2})', filename)
    if match:
        year, month, day = match.groups()
        snapshot_date = f"{year}-{month}-{day}"
        return f"{snapshot_date} 00:00:00"
    
    return None


def calculate_avg_membership_length_impact(month_start, month_end, churned_customer_ids, recurring_df, verbose=False):
    """
    Calculate average membership length impact for a given month.
    
    Definition (from extra_info.txt):
    - For each membership, measure how long it was active:
      From the date it is created or reactivated
      Until the date it is cancelled
      For currently active memberships, measure up to the current date
    - Average membership length = total active time across all memberships ÷ number of memberships
    
    Impact calculation:
    - avg_length_churned: Average membership length for customers who churned in this month
    - avg_length_retained: Average membership length for customers who were retained
    - Impact = avg_length_churned - avg_length_retained (difference in days)
    
    Args:
        month_start: Start date of month (YYYY-MM-DD)
        month_end: End date of month (YYYY-MM-DD)
        churned_customer_ids: List of customer_id values who churned (format: "customer_id:sales_device_id")
        recurring_df: DataFrame with recurring plans data
        verbose: If True, print progress messages
    
    Returns:
        float: Average membership length impact (difference in days), or empty string if cannot calculate
    """
    try:
        if verbose:
            print(f"      Calculating avg_membership_len_impact for {month_start} to {month_end}...")
        month_start_dt = pd.to_datetime(month_start)
        month_end_dt = pd.to_datetime(month_end)
        
        # Convert churned customer IDs to set for fast lookup
        churned_set = set(str(cid) for cid in churned_customer_ids if pd.notna(cid) and str(cid) != '[]')
        
        if len(churned_set) == 0:
            return ''  # No churned customers this month
        
        # Use pre-processed recurring_df (should already have customer_id and dates parsed)
        # Filter to memberships that existed during this month
        relevant_recurring = recurring_df[
            recurring_df['recurring_created_date'] <= month_end_dt
        ].copy()
        
        if verbose:
            print(f"        Found {len(relevant_recurring):,} relevant recurring plans")
        
        if len(relevant_recurring) == 0:
            return ''  # No recurring plans data for this month
        
        # Calculate membership length for each plan
        membership_lengths = []
        
        for _, plan in relevant_recurring.iterrows():
            start_date = plan['recurring_created_date']
            if pd.isna(start_date):
                continue
            
            # Determine end date
            # If cancelled (status_id = 7), use modified_date or last_bill_date
            if plan['washbook_recurring_status_id'] == 7:  # Cancelled
                if pd.notna(plan['recurring_modified_date']):
                    end_date = pd.to_datetime(plan['recurring_modified_date'], errors='coerce')
                elif pd.notna(plan['last_bill_date']):
                    end_date = pd.to_datetime(plan['last_bill_date'], errors='coerce')
                else:
                    end_date = month_end_dt  # Fallback to month end
            else:
                # Active membership - use month_end as cutoff
                end_date = month_end_dt
            
            if pd.isna(end_date):
                end_date = month_end_dt
            
            # Calculate length in days
            length_days = (end_date - start_date).days
            if length_days < 0:
                continue  # Skip invalid dates
            
            membership_lengths.append({
                'customer_id': plan['customer_id'],
                'length_days': length_days
            })
        
        if len(membership_lengths) == 0:
            return ''
        
        membership_df = pd.DataFrame(membership_lengths)
        
        # Separate churned vs retained customers
        membership_df['churned'] = membership_df['customer_id'].isin(churned_set)
        
        # Calculate averages
        churned_lengths = membership_df[membership_df['churned']]['length_days']
        retained_lengths = membership_df[~membership_df['churned']]['length_days']
        
        if len(churned_lengths) == 0 or len(retained_lengths) == 0:
            return ''  # Need both groups to calculate impact
        
        avg_length_churned = churned_lengths.mean()
        avg_length_retained = retained_lengths.mean()
        
        # Impact = difference (churned - retained)
        # Positive means churned customers had longer memberships (worse)
        # Negative means retained customers had longer memberships (better)
        impact = avg_length_churned - avg_length_retained
        
        return round(impact, 2)
    
    except Exception as e:
        print(f"  ⚠ Warning: Could not calculate avg_membership_len_impact: {e}")
        return ''


def calculate_reduction_in_churn(month_start, month_end):
    """
    Calculate reduction in churn rate due to interventions.
    
    Definition:
    - reduction_in_churn = baseline_churn_rate - actual_churn_rate_after_intervention
    
    Requirements (from extra_info.txt):
    - Need to track when retention discounts were applied
    - Need baseline churn rate before intervention
    - Need actual churn rate after intervention
    
    Current status:
    - We do not have intervention tracking data
    - This metric requires a separate intervention/retention_offers table
    - Returns empty string until intervention tracking is implemented
    
    Args:
        month_start: Start date of month (YYYY-MM-DD)
        month_end: End date of month (YYYY-MM-DD)
    
    Returns:
        str: Empty string (requires intervention tracking data)
    """
    # TODO: Implement when intervention tracking data is available
    # This requires:
    # 1. Table tracking retention offers (when applied, which customers, discount amount)
    # 2. Baseline churn rate calculation (before intervention)
    # 3. Actual churn rate calculation (after intervention)
    # 4. reduction_in_churn = baseline - actual
    
    return ''  # Empty until intervention tracking is implemented


def generate_trend_table(prediction_csv_path=None, output_path=None, region=None, churn_csv_path=None):
    """
    Generate trend table CSV from monthly churn rates.
    
    Args:
        prediction_csv_path: Optional path to prediction CSV to extract snapshot_timestamp
        output_path: Optional output path (defaults to outputs/database_tables/trend_table.csv)
        region: Optional region ID to populate (e.g., 'SouthEast')
        churn_csv_path: Optional path to monthly churn CSV (defaults to config path)
    """
    print("=" * 80)
    print("GENERATING TREND TABLE CSV")
    if region:
        print(f"REGION: {region}")
    print("=" * 80)
    
    # Load monthly churn rates
    input_path = churn_csv_path if churn_csv_path else MONTHLY_CHURN_RATES_PATH
    print(f"\nLoading monthly churn rates from: {input_path}")
    
    if not os.path.exists(input_path):
        print(f"  ✗ Error: Monthly churn rates file not found: {input_path}")
        print(f"  Please run calculate_monthly_churn.py first to generate monthly churn data.")
        return None
    
    df = pd.read_csv(input_path)
    print(f"  ✓ Loaded {len(df):,} months of data")
    
    # Load recurring plans to calculate membership length
    print("\nLoading and pre-processing recurring plans data for membership length calculations...")
    recurring_df = None # Initialize recurring_df
    try:
        if RECURRING_PLANS_PATH.endswith('.parquet'):
            recurring_df = pd.read_parquet(RECURRING_PLANS_PATH)
        else:
            recurring_df = pd.read_csv(RECURRING_PLANS_PATH, low_memory=False)
            # Handle both cases: customer_id may be composite ("customer_id:sales_device_id") or separate
            if recurring_df['customer_id'].dtype == 'object':
                # Check if customer_id already contains ":" (composite format)
                sample_id = str(recurring_df['customer_id'].iloc[0]) if len(recurring_df) > 0 else ''
                if ':' in sample_id:
                    # Already composite format - use as-is
                    recurring_df['customer_id'] = recurring_df['customer_id'].astype(str)
                else:
                    # Separate columns - create composite
                    recurring_df['customer_id'] = (
                        recurring_df['customer_id'].astype(str) + ':' + 
                        recurring_df['sales_device_id'].astype(str)
                    )
            else:
                # Numeric customer_id - create composite
                recurring_df['customer_id'] = (
                    recurring_df['customer_id'].astype(str) + ':' + 
                    recurring_df['sales_device_id'].astype(str)
                )
            
            print(f"  ✓ Pre-processing complete")
    except Exception as e:
        print(f"  ⚠ Warning: Could not load recurring plans: {e}")
        recurring_df = None

    
    # Get snapshot timestamp from prediction CSV (REQUIRED - must come from predictions table)
    snapshot_timestamp = None
    if prediction_csv_path:
        print(f"\nExtracting snapshot_timestamp from prediction CSV: {prediction_csv_path}")
        snapshot_timestamp = extract_snapshot_timestamp_from_prediction_csv(prediction_csv_path)
        if snapshot_timestamp:
            print(f"  ✓ Extracted snapshot_timestamp: {snapshot_timestamp}")
        else:
            print(f"  ⚠ Could not extract from provided prediction CSV, trying to find latest...")
    
    # If still not found, try to find latest prediction CSV
    if not snapshot_timestamp:
        if os.path.exists(OUTPUTS_PREDICTIONS_DIR):
            csv_files = [f for f in os.listdir(OUTPUTS_PREDICTIONS_DIR) if f.endswith('.csv')]
            if csv_files:
                # Get most recent file
                csv_files.sort(key=lambda x: os.path.getmtime(os.path.join(OUTPUTS_PREDICTIONS_DIR, x)), reverse=True)
                latest_csv = os.path.join(OUTPUTS_PREDICTIONS_DIR, csv_files[0])
                print(f"\nTrying latest prediction CSV: {latest_csv}")
                snapshot_timestamp = extract_snapshot_timestamp_from_prediction_csv(latest_csv)
                if snapshot_timestamp:
                    print(f"  ✓ Extracted snapshot_timestamp: {snapshot_timestamp}")
    
    # REQUIRED: snapshot_timestamp must come from predictions table
    if not snapshot_timestamp:
        snapshot_timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"  ✗ ERROR: Could not extract snapshot_timestamp from prediction CSV!")
        print(f"  ⚠ Warning: Using current date as fallback: {snapshot_timestamp}")
        print(f"  ⚠ This should not happen - snapshot_timestamp should come from predictions table")
    else:
        print(f"  ✓ Using snapshot_timestamp from predictions table: {snapshot_timestamp}")
    
    # Generate rows
    trend_rows = []
    total_months = len(df)
    print(f"\nProcessing {total_months} months of data...")
    
    for idx, (_, row) in enumerate(df.iterrows(), 1):
        if idx % 5 == 0 or idx == 1:
            print(f"  Processing month {idx}/{total_months}: {row.get('month', 'N/A')}")
        if 'year' in row and 'month' in row:
            year = int(row['year'])
            month = int(row['month'])
        else:
            # Fallback for old format
            month_str = str(row['month'])
            if '-' in month_str:
                year, month = month_str.split('-')
                year = int(year)
                month = int(month)
            else:
                # Try to parse as integer (e.g., 202301 for Jan 2023)
                if len(month_str) == 6:
                    year = int(month_str[:4])
                    month = int(month_str[4:])
                else:
                    print(f"  ⚠ Warning: Could not parse month for row: {row}")
                    continue
        
        trend_row = {
            # Primary Key (UUID)
            'id': str(uuid.uuid4()),
            
            # Region (populated if provided)
            'region_id': region if region else '',
            
            # Time Dimension
            'snapshot_timestamp': snapshot_timestamp,
            
            # Trend Metrics
            'month': int(month),
            'year': int(year),
            'monthly_churn_rate': float(row['monthly_churn_rate']) if pd.notna(row['monthly_churn_rate']) else '',
            
            # Reduction in churn (requires intervention tracking data)
            # Definition: baseline_churn_rate - actual_churn_rate_after_intervention
            # Status: Empty - requires intervention/retention_offers tracking table
            'reduction_in_churn': calculate_reduction_in_churn(
                row.get('month_end_date', f"{year}-{month:02d}-01"),
                row.get('month_end_date', f"{year}-{month:02d}-28")
            ),
            
            # Average membership length impact
            # Definition: avg_length_churned - avg_length_retained (difference in days)
            # Positive = churned customers had longer memberships (worse retention)
            # Negative = retained customers had longer memberships (better retention)
            'avg_membership_len_impact': calculate_avg_membership_length_impact(
                row.get('month_end_date', f"{year}-{month:02d}-01"),
                row.get('month_end_date', f"{year}-{month:02d}-28"),
                ast.literal_eval(row['churned_customer_ids']) if 'churned_customer_ids' in row and pd.notna(row['churned_customer_ids']) and str(row['churned_customer_ids']) != '' and str(row['churned_customer_ids']) != '[]' else [],
                recurring_df,
                verbose=(idx % 5 == 0)  # Show progress every 5 months
            ) if recurring_df is not None else '',
            
            # Timestamp
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        trend_rows.append(trend_row)
    
    # Create DataFrame
    trend_df = pd.DataFrame(trend_rows)
    
    # Set output path
    if output_path is None:
        os.makedirs(OUTPUTS_DATABASE_TABLES_DIR, exist_ok=True)
        output_path = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'trend_table.csv')
    
    # Extract snapshot date for deduplication
    if snapshot_timestamp:
        snapshot_date = snapshot_timestamp[:10] if len(snapshot_timestamp) >= 10 else snapshot_timestamp.split(' ')[0]
    else:
        snapshot_date = None
    
    # Append to existing file if it exists
    if os.path.exists(output_path):
        existing_df = pd.read_csv(output_path)
        
        # Check if this snapshot already exists and remove duplicates
        if snapshot_date and 'snapshot_timestamp' in existing_df.columns:
            # Remove existing rows for this snapshot (same snapshot_timestamp + month + year + region)
            
            # If region is provided, only remove matching region
            if region:
                if 'region_id' in existing_df.columns:
                    # Filter existing rows: KEEP rows where (timestamp != snapshot) OR (region != current_region)
                    # Effectively: DROP rows where (timestamp == snapshot) AND (region == current_region)
                    
                    # Be careful with NaN region_id in existing file
                    existing_df['region_id'] = existing_df['region_id'].fillna('')
                    
                    condition = (existing_df['snapshot_timestamp'].str.startswith(snapshot_date)) & (existing_df['region_id'] == region)
                    if condition.any():
                        print(f"  ⚠ Warning: Snapshot {snapshot_date} for region {region} already exists. Updating...")
                        existing_df = existing_df[~condition]
            else:
                # If no region provided (global), remove global rows (empty region) or all for snapshot? 
                # Let's assume global replaces global
                if 'region_id' in existing_df.columns:
                    existing_df['region_id'] = existing_df['region_id'].fillna('')
                    condition = (existing_df['snapshot_timestamp'].str.startswith(snapshot_date)) & (existing_df['region_id'] == '')
                    if condition.any():
                        print(f"  ⚠ Warning: Snapshot {snapshot_date} (global) already exists. Updating...")
                        existing_df = existing_df[~condition]
                else: 
                     # Old format without region_id, just remove by snapshot
                     existing_snapshots = existing_df['snapshot_timestamp'].str[:10].unique()
                     if snapshot_date in existing_snapshots:
                         print(f"  ⚠ Warning: Snapshot {snapshot_date} already exists. Updating...")
                         existing_df = existing_df[~existing_df['snapshot_timestamp'].str.startswith(snapshot_date)]
        
        # Append new rows
        trend_df = pd.concat([existing_df, trend_df], ignore_index=True)
        print(f"  ✓ Appended to existing file")
    else:
        print(f"  ✓ Creating new file")
    
    # Sort by snapshot timestamp, year, month for consistency
    if len(trend_df) > 0:
        if 'snapshot_timestamp' in trend_df.columns:
            trend_df = trend_df.sort_values(['snapshot_timestamp', 'year', 'month'], ascending=[False, False, False])
        elif 'year' in trend_df.columns and 'month' in trend_df.columns:
            trend_df = trend_df.sort_values(['year', 'month'], ascending=[False, False])
    
    # Save CSV
    trend_df.to_csv(output_path, index=False, encoding='utf-8')
    print(f"\n✓ Saved trend table to: {output_path}")
    print(f"  Rows: {len(trend_df)} (one per month)")
    print(f"  Columns: {len(trend_df.columns)}")
    
    return trend_df


def main():
    parser = argparse.ArgumentParser(description='Generate trend table CSV')
    parser.add_argument('--prediction-csv', default=None,
                       help='Path to prediction CSV to extract snapshot_timestamp (optional)')
    parser.add_argument('--output', default=None,
                       help='Output CSV path (default: outputs/database_tables/trend_table.csv)')
    parser.add_argument('--region', default=None, help='Region ID (e.g. SouthEast)')
    parser.add_argument('--churn-csv', default=None, help='Path to monthly churn CSV input')
    
    args = parser.parse_args()
    
    generate_trend_table(
        prediction_csv_path=args.prediction_csv, 
        output_path=args.output,
        region=args.region,
        churn_csv_path=args.churn_csv
    )


if __name__ == '__main__':
    main()

