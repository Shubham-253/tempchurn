"""
Calculate True Monthly Churn Rate and MoM (Month-over-Month) Churn Percentage
==============================================================================

This script calculates historical monthly churn rates from visit data.
Requires multiple months of historical data to track customer activity.

Usage: python3 calculate_monthly_churn.py
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import configuration
from utils.config import (
    DATA_RAW_DIR, OUTPUTS_DIR,
    WASHBOOK_USAGE_PATH, VISIT_REDEMPTION_THRESHOLD,
    WASHBOOK_ACCOUNTS_PATH, RECURRING_PLANS_PATH,
    ACTIVE_WASHBOOK_ONLY, ACTIVE_RECURRING_ONLY, EXCLUDE_ANNUAL_PLANS
)

# Configuration
OUTPUT_DIR = os.path.join(OUTPUTS_DIR, 'monthly_churn_output')
CHURN_DEFINITION_DAYS = 60  # Customer is "churned" if no visit in this many days

# Define churn: Customer is churned if no visit in last CHURN_DEFINITION_DAYS days
def is_customer_active(visits_df, customer_id, snapshot_date, lookback_days=CHURN_DEFINITION_DAYS):
    """
    Check if customer is active at a snapshot date.
    
    Active = has at least one visit in the last lookback_days
    """
    snapshot_dt = pd.to_datetime(snapshot_date)
    lookback_start = snapshot_dt - timedelta(days=lookback_days)
    
    customer_visits = visits_df[
        (visits_df['customer_id'] == customer_id) &
        (visits_df['visit_timestamp'] >= lookback_start) &
        (visits_df['visit_timestamp'] <= snapshot_dt)
    ]
    
    return len(customer_visits) > 0

def calculate_monthly_churn(visits_df, month_start, month_end, churn_definition_days=CHURN_DEFINITION_DAYS):
    """
    Calculate monthly churn rate for a specific month.
    
    Args:
        visits_df: DataFrame with visit data
        month_start: Start date of month (YYYY-MM-DD)
        month_end: End date of month (YYYY-MM-DD)
        churn_definition_days: Days without visit = churned
    
    Returns:
        dict with churn metrics
    """
    month_start_dt = pd.to_datetime(month_start)
    month_end_dt = pd.to_datetime(month_end)
    
    # Get all unique customers
    all_customers = visits_df['customer_id'].unique()
    
    # Customers active at START of month (visited in prior lookback period)
    lookback_start = month_start_dt - timedelta(days=churn_definition_days)
    active_at_start = visits_df[
        (visits_df['visit_timestamp'] >= lookback_start) &
        (visits_df['visit_timestamp'] < month_start_dt)
    ]['customer_id'].unique()
    
    # Customers active at END of month (visited during month)
    active_at_end = visits_df[
        (visits_df['visit_timestamp'] >= month_start_dt) &
        (visits_df['visit_timestamp'] <= month_end_dt)
    ]['customer_id'].unique()
    
    # Churned customers: Active at start but NOT active at end
    active_at_start_set = set(active_at_start)
    active_at_end_set = set(active_at_end)
    churned_customers = active_at_start_set - active_at_end_set
    
    # Calculate metrics
    active_start_count = len(active_at_start_set)
    churned_count = len(churned_customers)
    monthly_churn_rate = (churned_count / active_start_count * 100) if active_start_count > 0 else 0
    
    return {
        'month': month_start_dt.strftime('%Y-%m'),
        'month_start': month_start,
        'month_end': month_end,
        'active_at_start': active_start_count,
        'active_at_end': len(active_at_end_set),
        'churned_count': churned_count,
        'monthly_churn_rate': monthly_churn_rate,
        'churned_customer_ids': list(churned_customers)
    }

def calculate_mom_churn_percentage(current_month_churn, previous_month_churn):
    """
    Calculate Month-over-Month churn percentage change.
    
    Returns:
        dict with MoM metrics
    """
    if previous_month_churn == 0:
        return {
            'mom_absolute_change': current_month_churn,
            'mom_percentage_change': None,
            'mom_direction': 'increase' if current_month_churn > 0 else 'stable'
        }
    
    absolute_change = current_month_churn - previous_month_churn
    percentage_change = (absolute_change / previous_month_churn) * 100
    
    return {
        'mom_absolute_change': absolute_change,
        'mom_percentage_change': percentage_change,
        'mom_direction': 'increase' if absolute_change > 0 else 'decrease' if absolute_change < 0 else 'stable'
    }

def main(target_region=None, output_file=None):
    """Main execution function."""
    print("=" * 80)
    print("MONTHLY CHURN RATE CALCULATOR")
    if target_region:
        print(f"REGION: {target_region}")
    print("=" * 80)
    
    # Load washbook usage data and derive visits
    print(f"\n[STEP 1] Loading washbook usage data from: {WASHBOOK_USAGE_PATH}")
    if not os.path.exists(WASHBOOK_USAGE_PATH):
        print(f"ERROR: File not found: {WASHBOOK_USAGE_PATH}")
        return
    
    # Load only necessary columns to save memory
    cols = ['customer_id', 'usage_timestamp']
    # Check if we can peek at columns first (for CSV/Parquet) to see if washbook_redemption exists
    # For now, simplistic approach: load minimal.
    
    if WASHBOOK_USAGE_PATH.endswith('.parquet'):
        # For parquet, we can specify columns
        cols_to_load = ['customer_id', 'usage_timestamp']
        
        # Check availability by reading one row - safer than columns=[]
        try:
             # Just optimistically add columns we might need. 
             # It's better to fail with a clear error if they are missing than to silently skip.
             if target_region:
                  cols_to_load.append('region')
             
             # Also add redemption cols if needed? 
             # Let's just try to load them if we can, or rely on them being there.
             # Actually, checking first is good.
             check_df = pd.read_parquet(WASHBOOK_USAGE_PATH, columns=[]) 
             # Note: empty columns check might fail on some pyarrow versions?
             # Let's rely on standard names.
             
             # If we want to be safe about washbook_redemption:
             # Just add 'washbook_redemption' and rely on it being there as per config?
             # Or try/except the read.
             
             # SIMPLIFIED APPROACH:
             # Just add 'region' if target_region is set.
             # Add 'washbook_redemption' always as it is core.
             cols_to_load.append('washbook_redemption')
             
             washbook_usage = pd.read_parquet(WASHBOOK_USAGE_PATH, columns=cols_to_load)
        except Exception:
             # Fallback: load all columns if specific column load fails (e.g. name mismatch)
             print("  ⚠ specific column load failed, trying full load...")
             washbook_usage = pd.read_parquet(WASHBOOK_USAGE_PATH)
    else:
        # For CSV, low_memory=False is memory intensive. Use usecols if possible, but we don't know cols for sure without peeking.
        # Just load with optimizing types?
        washbook_usage = pd.read_csv(WASHBOOK_USAGE_PATH, low_memory=False)

    # Filter by region if requested
    if target_region:
        if 'region' in washbook_usage.columns:
            print(f"  Filtering to region: {target_region}")
            before_count = len(washbook_usage)
            washbook_usage = washbook_usage[washbook_usage['region'] == target_region]
            print(f"  ✓ Filtered {before_count:,} -> {len(washbook_usage):,} usage records")
        elif 'region_id' in washbook_usage.columns:
            # Maybe region matches region_id? Unlikely given string input.
            print(f"  ⚠ Warning: 'region' column missing but 'region_id' found. Ignoring filter as input is string.")
        else:
             print(f"  ⚠ Warning: Region requested '{target_region}' but 'region' column not found in washbook_usage!")
             print(f"  Columns found: {washbook_usage.columns.tolist()}")

    washbook_usage['usage_timestamp'] = pd.to_datetime(washbook_usage['usage_timestamp'])
    
    print(f"✓ Loaded {len(washbook_usage):,} washbook usage records (optimized)")
    
    # Derive visits from washbook redemptions (washbook_redemption < 0)
    print(f"\n  Deriving visits from washbook redemptions...")
    if 'washbook_redemption' in washbook_usage.columns:
        visits = washbook_usage[washbook_usage['washbook_redemption'] < VISIT_REDEMPTION_THRESHOLD].copy()
        visits = visits.rename(columns={'usage_timestamp': 'visit_timestamp'})
        print(f"  ✓ Filtered to {len(visits):,} visits (redemptions)")
    else:
        print("  ⚠ Warning: washbook_redemption column not found, using all washbook_usage as visits")
        visits = washbook_usage.copy()
        visits = visits.rename(columns={'usage_timestamp': 'visit_timestamp'})
    
    visits = visits.sort_values('visit_timestamp')
    
    print(f"✓ Derived {len(visits):,} visits")
    if len(visits) == 0:
        print("❌ No visits found for this region/criteria. Exiting.")
        return

    print(f"  Date range: {visits['visit_timestamp'].min()} to {visits['visit_timestamp'].max()}")
    print(f"  Unique customers (before filtering): {visits['customer_id'].nunique():,}")
    
    # Filter to active recurring customers (same as predictions)
    print(f"\n[STEP 1.5] Filtering to active recurring customers (same population as predictions)...")
    
    # Load washbook_accounts and recurring_plans to apply filters
    if not os.path.exists(WASHBOOK_ACCOUNTS_PATH):
        print(f"  ⚠ Warning: Washbook accounts file not found: {WASHBOOK_ACCOUNTS_PATH}")
        print(f"  Will calculate churn for ALL customers (not filtered)")
    else:
        # Check extension for Parquet support
        if WASHBOOK_ACCOUNTS_PATH.endswith('.parquet'):
             washbook_accounts = pd.read_parquet(WASHBOOK_ACCOUNTS_PATH)
        else:
             washbook_accounts = pd.read_csv(WASHBOOK_ACCOUNTS_PATH, low_memory=False)
             
        print(f"  ✓ Loaded {len(washbook_accounts):,} washbook account records")
        
        # Filter annual plans if enabled
        if EXCLUDE_ANNUAL_PLANS and 'annual_plan' in washbook_accounts.columns:
            before_count = len(washbook_accounts)
            washbook_accounts = washbook_accounts[washbook_accounts['annual_plan'] == 0].copy()
            print(f"    Filtered out annual plans: {before_count:,} → {len(washbook_accounts):,} records")
        
        # Rule 2: Get active washbook customers (is_active = 1)
        active_washbook_customers = set()
        if ACTIVE_WASHBOOK_ONLY and 'is_active' in washbook_accounts.columns:
            active_washbook_customers = set(
                washbook_accounts[washbook_accounts['is_active'] == 1]['customer_id'].unique()
            )
            print(f"  Rule 2 - Active washbook customers (is_active=1): {len(active_washbook_customers):,}")
        else:
            active_washbook_customers = set(washbook_accounts['customer_id'].unique())
        
        # Rule 1: Get recurring customers
        recurring_customers = set()
        if os.path.exists(RECURRING_PLANS_PATH):
            # Check extension for Parquet support
            if RECURRING_PLANS_PATH.endswith('.parquet'):
                recurring = pd.read_parquet(RECURRING_PLANS_PATH)
            else:
                recurring = pd.read_csv(RECURRING_PLANS_PATH, low_memory=False)
                
            print(f"  ✓ Loaded {len(recurring):,} recurring plan records")
            
            # Filter annual plans if enabled
            if EXCLUDE_ANNUAL_PLANS and 'annual_plan' in recurring.columns:
                before_count = len(recurring)
                recurring = recurring[recurring['annual_plan'] == 0].copy()
                print(f"    Filtered out annual plans: {before_count:,} → {len(recurring):,} records")
            
            # Rule 1: Get recurring washbook customers
            if ACTIVE_RECURRING_ONLY:
                # When ACTIVE_RECURRING_ONLY is True, ONLY use active recurring plans (status=1)
                # This ensures we only get the ~19k customers with active recurring plan records
                recurring_customers = set()
                if 'washbook_recurring_status_id' in recurring.columns:
                    # Get latest plan per customer (to get current status)
                    if 'recurring_created_date' in recurring.columns:
                        recurring_sorted = recurring.sort_values('recurring_created_date', ascending=False)
                        latest_recurring = recurring_sorted.groupby('customer_id').first().reset_index()
                    else:
                        latest_recurring = recurring.groupby('customer_id').first().reset_index()
                    
                    # Filter to only active recurring plans (status=1)
                    active_recurring_plans = latest_recurring[
                        latest_recurring['washbook_recurring_status_id'] == 1
                    ]
                    recurring_customers = set(active_recurring_plans['customer_id'].unique())
                    print(f"  Rule 1 - Active recurring plans (status=1) ONLY: {len(recurring_customers):,}")
                else:
                    print("  ⚠ Warning: washbook_recurring_status_id not found, falling back to all recurring plans")
                    recurring_customers = set(recurring['customer_id'].unique())
            else:
                # When ACTIVE_RECURRING_ONLY is False, use OR logic (either method)
                # Method 1: is_recurring_washbook = 1 in washbook_accounts
                recurring_washbook_method1 = set()
                if 'is_recurring_washbook' in washbook_accounts.columns:
                    recurring_washbook_method1 = set(
                        washbook_accounts[washbook_accounts['is_recurring_washbook'] == 1]['customer_id'].unique()
                    )
                    print(f"  Rule 1a - Recurring via is_recurring_washbook=1: {len(recurring_washbook_method1):,}")
                
                # Method 2: exists in recurring_plans
                recurring_washbook_method2 = set(recurring['customer_id'].unique())
                print(f"  Rule 1b - Recurring via recurring_plans: {len(recurring_washbook_method2):,}")
                
                # Rule 1: Combine both methods (OR logic)
                recurring_customers = recurring_washbook_method1 | recurring_washbook_method2
                print(f"  Rule 1 - Total recurring customers (method1 OR method2): {len(recurring_customers):,}")
        else:
            print(f"  ⚠ Warning: Recurring plans file not found: {RECURRING_PLANS_PATH}")
            # Fallback: use is_recurring_washbook only
            if 'is_recurring_washbook' in washbook_accounts.columns:
                recurring_customers = set(
                    washbook_accounts[washbook_accounts['is_recurring_washbook'] == 1]['customer_id'].unique()
                )
            else:
                recurring_customers = set()
        
        # Get eligible customers (intersection of Rule 1 AND Rule 2)
        # Must be: (is_recurring_washbook=1 OR in recurring_plans) AND is_active=1
        eligible_customers = active_washbook_customers & recurring_customers
        
        print(f"\n  ✓ ELIGIBLE CUSTOMERS (Rule 1 AND Rule 2 AND Rule 3): {len(eligible_customers):,}")
        print(f"    = Active washbook ({len(active_washbook_customers):,})")
        print(f"    ∩ Recurring members ({len(recurring_customers):,})")
        print(f"    (already filtered annual_plan=0)")
        
        # Filter visits to only eligible customers
        if len(eligible_customers) > 0:
            before_count = len(visits)
            visits = visits[visits['customer_id'].isin(eligible_customers)].copy()
            print(f"\n  ✓ Filtered visits to eligible customers: {before_count:,} → {len(visits):,} visits")
            print(f"  ✓ Unique customers (after filtering): {visits['customer_id'].nunique():,}")
        else:
            print(f"\n  ⚠ WARNING: No eligible customers found! Churn calculation may be incorrect.")
    
    print(f"\n  Final visit data:")
    print(f"    Total visits: {len(visits):,}")
    print(f"    Unique customers: {visits['customer_id'].nunique():,}")
    print(f"    Date range: {visits['visit_timestamp'].min()} to {visits['visit_timestamp'].max()}")
    
    # Determine available months
    min_date = visits['visit_timestamp'].min()
    max_date = visits['visit_timestamp'].max()
    
    print(f"\n[STEP 2] Calculating monthly churn rates...")
    print(f"  Churn definition: No visit in last {CHURN_DEFINITION_DAYS} days")
    print(f"  Available data: {min_date.strftime('%Y-%m-%d')} to {max_date.strftime('%Y-%m-%d')}")
    
    # Generate monthly periods
    monthly_churn_data = []
    current_date = min_date.replace(day=1)  # Start of first month
    
    while current_date <= max_date:
        # Calculate month boundaries
        if current_date.month == 12:
            next_month = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            next_month = current_date.replace(month=current_date.month + 1, day=1)
        
        month_end = next_month - timedelta(days=1)
        
        # For the last month, use max_date if it's before the month end
        # This allows us to calculate partial months (e.g., Dec 2025 if we only have data until Dec 22)
        actual_month_end = min(month_end, max_date)
        
        # Check if we have enough data to calculate this month
        # We need at least some data before the month starts to determine active_at_start
        # The calculate_monthly_churn function will use whatever historical data is available
        if current_date > max_date:
            # Month start is after our data range
            break
        
        # Calculate churn for this month
        month_str = current_date.strftime('%Y-%m')
        month_start_str = current_date.strftime('%Y-%m-%d')
        month_end_str = actual_month_end.strftime('%Y-%m-%d')
        
        # Check if this is a partial month
        is_partial = actual_month_end < month_end
        partial_note = " (partial month)" if is_partial else ""
        
        print(f"\n  Calculating {month_str}{partial_note}...")
        if is_partial:
            print(f"    Note: Using data up to {actual_month_end.strftime('%Y-%m-%d')} (month end would be {month_end.strftime('%Y-%m-%d')})")
        
        churn_metrics = calculate_monthly_churn(visits, month_start_str, month_end_str)
        monthly_churn_data.append(churn_metrics)
        
        print(f"    Active at start: {churn_metrics['active_at_start']:,}")
        print(f"    Churned: {churn_metrics['churned_count']:,}")
        print(f"    Monthly Churn Rate: {churn_metrics['monthly_churn_rate']:.2f}%")
        
        # Move to next month
        current_date = next_month
        
        # If we just processed a partial month, stop (we've reached the end of available data)
        if is_partial:
            break
    
    if len(monthly_churn_data) < 2:
        print(f"\n⚠  WARNING: Need at least 2 months of data for MoM calculation")
        print(f"   Found {len(monthly_churn_data)} month(s) of data")
        print(f"   Monthly churn rates calculated, but MoM cannot be computed")
    else:
        print(f"\n[STEP 3] Calculating Month-over-Month (MoM) churn percentage...")
        
        # Calculate MoM for each month (except first)
        for i in range(1, len(monthly_churn_data)):
            current = monthly_churn_data[i]
            previous = monthly_churn_data[i-1]
            
            mom_metrics = calculate_mom_churn_percentage(
                current['monthly_churn_rate'],
                previous['monthly_churn_rate']
            )
            
            current.update(mom_metrics)
            
            print(f"\n  {current['month']} vs {previous['month']}:")
            print(f"    Current: {current['monthly_churn_rate']:.2f}%")
            print(f"    Previous: {previous['monthly_churn_rate']:.2f}%")
            if mom_metrics['mom_percentage_change'] is not None:
                print(f"    MoM Change: {mom_metrics['mom_absolute_change']:+.2f}% ({mom_metrics['mom_percentage_change']:+.1f}%)")
                print(f"    Direction: {mom_metrics['mom_direction']}")
    
    # Create summary DataFrame
    df_summary = pd.DataFrame(monthly_churn_data)
    
    # Save results
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    if output_file is None:
        output_file = os.path.join(OUTPUT_DIR, 'monthly_churn_rates.csv')
    
    df_summary.to_csv(output_file, index=False)
    print(f"\n[STEP 4] ✓ Results saved to: {output_file}")
    
    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"\nMonthly Churn Rates:")
    for row in monthly_churn_data:
        print(f"  {row['month']}: {row['monthly_churn_rate']:.2f}% "
              f"({row['churned_count']:,} churned / {row['active_at_start']:,} active at start)")
    
    if len(monthly_churn_data) >= 2:
        print(f"\nMonth-over-Month Changes:")
        for i in range(1, len(monthly_churn_data)):
            current = monthly_churn_data[i]
            previous = monthly_churn_data[i-1]
            if 'mom_percentage_change' in current and current['mom_percentage_change'] is not None:
                print(f"  {current['month']} vs {previous['month']}: "
                      f"{current['mom_absolute_change']:+.2f}% "
                      f"({current['mom_percentage_change']:+.1f}% change)")
    
    # Calculate averages
    avg_churn = df_summary['monthly_churn_rate'].mean()
    print(f"\nAverage Monthly Churn Rate: {avg_churn:.2f}%")
    print(f"Min Monthly Churn Rate: {df_summary['monthly_churn_rate'].min():.2f}%")
    print(f"Max Monthly Churn Rate: {df_summary['monthly_churn_rate'].max():.2f}%")
    
    print("\n" + "=" * 80)
    print("COMPLETE!")
    print("=" * 80)
    
    print("\n")

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Calculate Monthly Churn Rates')
    parser.add_argument('--region', help='Filter by region (e.g., "SouthEast")', default=None)
    parser.add_argument('--output', help='Output file path', default=None)
    args = parser.parse_args()
    
    main(target_region=args.region, output_file=args.output)

