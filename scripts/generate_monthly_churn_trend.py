#!/usr/bin/env python3
"""
Generate Monthly Churn Trend (V2 - Subscription Based)
======================================================
Generates a trend CSV showing actual churned customers per month based on subscription status.

Logic (Strict Bookkeeping):
1. Start Count (S): Active plans at start of month.
2. End Count (E): Active plans at end of month.
3. New Count (N): Plans created during the month.
4. Churn Count (C): S - (E - N)
5. Churn Rate: C / S

Data Source: recurring_plans.parquet
"""

import pandas as pd
import numpy as np
import os
import sys
from datetime import datetime, date
from calendar import monthrange
from dateutil.relativedelta import relativedelta

# Add workspace root to path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_ROOT)

from utils.config import RECURRING_PLANS_PATH, OUTPUTS_DIR

# Configuration
OUTPUT_DIR = os.path.join(OUTPUTS_DIR, 'monthly_churn_output')
OUTPUT_FILE = os.path.join(OUTPUT_DIR, 'monthly_churn_rates.csv')

def load_subscription_data():
    """Run data loading and preprocessing"""
    print(f"Loading subscription data from: {RECURRING_PLANS_PATH}")
    if not os.path.exists(RECURRING_PLANS_PATH):
        print("Error: Recurring plans file not found")
        return None
        
    df = pd.read_parquet(RECURRING_PLANS_PATH)
    print(f"  ✓ Loaded {len(df):,} rows")
    
    # Standardize dates
    df['recurring_created_date'] = pd.to_datetime(df['recurring_created_date'])
    df['next_bill_date'] = pd.to_datetime(df['next_bill_date'])
    df['last_bill_date'] = pd.to_datetime(df['last_bill_date'])
    
    # -------------------------------------------------------------------------
    # DETERMINE EFFECTIVE DATES
    # -------------------------------------------------------------------------
    # Start Date: Creation date
    df['start_date'] = df['recurring_created_date']
    
    # End Date: "Paid Through" date
    # Logic:
    # - If Active: NaT (indefinite)
    # - If Inactive: Use next_bill_date (paid until then)
    # - Fallback: If next_bill_date missing for inactive, use last_bill_date
    
    # Initialize end_date as NaT
    df['end_date'] = pd.NaT
    
    # Identify inactive rows
    inactive_mask = df['recurring_status_name'] != 'Active'
    
    # Assign end dates for inactive plans
    # 1. Primary: next_bill_date
    df.loc[inactive_mask, 'end_date'] = df.loc[inactive_mask, 'next_bill_date']
    
    # 2. Fallback: last_bill_date (only where end_date is still NaT)
    still_missing_end = inactive_mask & df['end_date'].isna()
    df.loc[still_missing_end, 'end_date'] = df.loc[still_missing_end, 'last_bill_date']
    
    # 3. Last Resort: created_date (churned immediately)
    still_missing_end = inactive_mask & df['end_date'].isna()
    df.loc[still_missing_end, 'end_date'] = df.loc[still_missing_end, 'recurring_created_date']
    
    # IMPORTANT: Filter out future starts (bad data)
    now = pd.Timestamp.now()
    df = df[df['start_date'] <= now].copy()
    
    print(f"  ✓ Processed dates for {len(df):,} plans")
    return df

def generate_month_ranges(start_date='2022-01-01', end_date=None):
    """Generate list of (start, end) tuples for each month"""
    if end_date is None:
        end_date = datetime.now().strftime('%Y-%m-%d')
        
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    
    months = []
    current = start.replace(day=1)
    
    while current <= end:
        # Month Start: 1st of month
        m_start = current
        
        # Month End: Last day of month
        last_day = monthrange(current.year, current.month)[1]
        m_end = current.replace(day=last_day) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1) # End of day
        
        months.append((m_start, m_end))
        
        # Move to next month
        current = current + relativedelta(months=1)
        
    return months

def calculate_monthly_churn(df):
    """Calculate churn metrics for each month"""
    months = generate_month_ranges(start_date='2022-01-01') # Start from 2022 as per previous logic
    
    results = []
    
    print("\nCalculating monthly churn...")
    print(f"{'Month':<10} | {'Start (S)':<10} | {'End (E)':<10} | {'New (N)':<10} | {'Churn (C)':<10} | {'Rate %':<10}")
    print("-" * 80)
    
    for m_start, m_end in months:
        # Date thresholds
        m_start_ts = m_start
        m_end_ts = m_end
        
        # ---------------------------------------------------------------------
        # S: Count at Start (Active on 1st of Month)
        # ---------------------------------------------------------------------
        # Started before month start AND (Ended after month start OR Active/NaT)
        start_mask = (df['start_date'] < m_start_ts) & \
                     ((df['end_date'] >= m_start_ts) | (df['end_date'].isna()))
        S = start_mask.sum()
        
        # ---------------------------------------------------------------------
        # E: Count at End (Active on Last Day of Month)
        # ---------------------------------------------------------------------
        # Started before/during month AND (Ended after month end OR Active/NaT)
        end_mask = (df['start_date'] <= m_end_ts) & \
                   ((df['end_date'] > m_end_ts) | (df['end_date'].isna()))
        E = end_mask.sum()
                
        # ---------------------------------------------------------------------
        # N: New Count (Joined during Month)
        # ---------------------------------------------------------------------
        # Started between month start and month end
        new_mask = (df['start_date'] >= m_start_ts) & (df['start_date'] <= m_end_ts)
        N = new_mask.sum()
        
        # ---------------------------------------------------------------------
        # C: Churn Count (S - (E - N))
        # ---------------------------------------------------------------------
        churn_calc = S - (E - N)
        
        # Safety check - sometimes data gaps might cause negative churn (though formula is sound)
        # Mathematically: S + N - C = E  =>  C = S + N - E
        C = max(0, churn_calc) # Ensure non-negative
        
        # Rate
        churn_rate = (C / S * 100) if S > 0 else 0.0
        
        results.append({
            'month_end_date': m_end.strftime('%Y-%m-%d'),
            'year': m_start.year,
            'month': m_start.month,
            'active_customers_at_start': int(S), # S
            'active_customers_at_end': int(E),   # E
            'new_customers': int(N),             # N
            'churned_count': int(C),             # C
            'churn_percentage': round(churn_rate, 2),
            'churned_customer_ids': '' # Placeholder for strict compatibility
        })
        
        print(f"{m_start.strftime('%Y-%m'):<10} | {S:<10} | {E:<10} | {N:<10} | {C:<10} | {churn_rate:<.2f}%")

    return pd.DataFrame(results)

def main():
    print("=" * 80)
    print("MONTHLY CHURN CALCULATION (V2)")
    print("Formula: Churn = Start_Count - (End_Count - New_Count)")
    print("=" * 80)
    
    # 1. Load Data
    df = load_subscription_data()
    if df is None:
        return
        
    # 2. Calculate
    churn_df = calculate_monthly_churn(df)
    
    # 3. Save
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    churn_df.to_csv(OUTPUT_FILE, index=False)
    
    print("\n" + "=" * 80)
    print(f"✓ Saved results to: {OUTPUT_FILE}")
    print(f"rows: {len(churn_df)}")
    print("=" * 80)

if __name__ == "__main__":
    main()
