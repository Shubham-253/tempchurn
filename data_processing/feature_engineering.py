"""
Feature Engineering (Updated Jan 2026 - Data Team Validated)
=============================================================

Functions to compute features for churn prediction models.
Updated based on data team feedback to remove duplicates and invalid features.

🚨 CRITICAL PREREQUISITES:
==========================
Data MUST be loaded with load_data() which applies 3 mandatory rules:
- Rule 1: Recurring members only (is_recurring_washbook=1 OR in recurring_plans)
- Rule 2: Active washbook only (is_active=1)
- Rule 3: No annual plans (annual_plan=0)

See CRITICAL_DATA_RULES.md for details.

KEY DATA FACTS (from data team validation):
- washbook_redemption = -1 is a FLAG (not money)
- visits = washbook_usage (identical - all rows are redemptions)
- No tag_price or monetary data in washbook_usage
"""

import pandas as pd
import numpy as np
from datetime import timedelta
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def compute_features(snapshot_date, visits, washbook_usage, billing, recurring, washbook_accounts, customer, verbose=True):
    """
    Compute all features for a given snapshot date.
    
    Updated for new data structure (validated by data team):
    - customer_id is the unique identifier (already composite)
    - Removed duplicate features (visits = washbook_usage)
    - Removed invalid monetary features (washbook_redemption is flag, not money)
    - Removed account_active (no variance after filtering)
    
    Args:
        snapshot_date: Date string in YYYY-MM-DD format
        visits: DataFrame with visit data (derived from washbook redemptions)
        washbook_usage: DataFrame with washbook usage data (identical to visits)
        billing: DataFrame with billing history
        recurring: DataFrame with recurring plans
        washbook_accounts: DataFrame with washbook accounts
        customer: DataFrame with customer master data
        verbose: Whether to print progress messages
    
    Returns:
        DataFrame with customer_id and computed features (includes payment category and voluntary churn features)
    """
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    if verbose:
        print(f"\n  Computing features for snapshot: {snapshot_date}")
    
    # Get customers who existed at snapshot
    customers_at_snapshot = customer[customer['created_date'] <= snapshot_dt][['customer_id']].copy()
    if verbose:
        print(f"    Customers at snapshot: {len(customers_at_snapshot):,}")
    
    # Use customer_id as primary identifier
    features = customers_at_snapshot.copy()
    
    # Filter historical data
    visits_hist = visits[visits['visit_timestamp'] <= snapshot_dt].copy()
    billing_hist = billing[billing['billing_timestamp'] <= snapshot_dt].copy()
    recurring_hist = recurring[recurring['recurring_created_date'] <= snapshot_dt].copy()
    
    if verbose:
        print(f"    Historical data up to {snapshot_date}:")
        print(f"      - {len(visits_hist):,} visits")
        print(f"      - {len(billing_hist):,} billing records")
    
    # Time windows
    window_30d = snapshot_dt - timedelta(days=30)
    window_60d = snapshot_dt - timedelta(days=60)
    window_90d = snapshot_dt - timedelta(days=90)
    
    # ========================================================================
    # RECENCY FEATURES (4 features)
    # ========================================================================
    if verbose:
        print("    Computing recency features...")
    
    # Last visit
    last_visit = visits_hist.groupby('customer_id')['visit_timestamp'].max().reset_index()
    last_visit = last_visit.rename(columns={'visit_timestamp': 'last_visit_date'})
    features = features.merge(last_visit, on='customer_id', how='left')
    features['days_since_last_visit'] = (snapshot_dt - features['last_visit_date']).dt.days
    
    # Last billing
    last_billing = billing_hist.groupby('customer_id')['billing_timestamp'].max().reset_index()
    last_billing = last_billing.rename(columns={'billing_timestamp': 'last_billing_date'})
    features = features.merge(last_billing, on='customer_id', how='left')
    features['days_since_last_billing'] = (snapshot_dt - features['last_billing_date']).dt.days
    
    # Last recurring
    if len(recurring_hist) > 0 and 'customer_id' in recurring_hist.columns:
        last_recurring = recurring_hist.groupby('customer_id')['recurring_created_date'].max().reset_index()
        last_recurring = last_recurring.rename(columns={'recurring_created_date': 'last_recurring_date'})
        features = features.merge(last_recurring, on='customer_id', how='left')
        features['days_since_last_recurring'] = (snapshot_dt - features['last_recurring_date']).dt.days
    else:
        features['days_since_last_recurring'] = np.nan
    
    # Visit gaps
    visit_gaps = visits_hist.sort_values('visit_timestamp').groupby('customer_id')['visit_timestamp'].apply(
        lambda x: x.diff().dt.days.mean() if len(x) > 1 else np.nan
    ).reset_index()
    visit_gaps = visit_gaps.rename(columns={'visit_timestamp': 'visit_gap_days'})
    features = features.merge(visit_gaps, on='customer_id', how='left')
    
    # ========================================================================
    # FREQUENCY FEATURES (3 features)
    # ========================================================================
    if verbose:
        print("    Computing frequency features...")
    
    # Visits (redemptions only - no separate washbook_usage features)
    visits_30d = visits_hist[
        (visits_hist['visit_timestamp'] > window_30d) & 
        (visits_hist['visit_timestamp'] <= snapshot_dt)
    ].groupby('customer_id').size().reset_index(name='visits_last_30d')
    
    visits_60d = visits_hist[
        (visits_hist['visit_timestamp'] > window_60d) & 
        (visits_hist['visit_timestamp'] <= snapshot_dt)
    ].groupby('customer_id').size().reset_index(name='visits_last_60d')
    
    visits_90d = visits_hist[
        (visits_hist['visit_timestamp'] > window_90d) & 
        (visits_hist['visit_timestamp'] <= snapshot_dt)
    ].groupby('customer_id').size().reset_index(name='visits_last_90d')
    
    features = features.merge(visits_30d, on='customer_id', how='left')
    features = features.merge(visits_60d, on='customer_id', how='left')
    features = features.merge(visits_90d, on='customer_id', how='left')
    # ========================================================================
    # MONETARY FEATURES (2 features)
    # ========================================================================
    if verbose:
        print("    Computing monetary features...")
    
    # Filter to successful Payment transactions only (not failed, not refunds)
    # Status 1 = Approved (successful)
    # Type 1 or 'Payment' = Payment transaction (not Refund)
    successful_payments = billing_hist.copy()
    if 'washbook_billing_history_status_id' in billing_hist.columns:
        # Explicitly exclude NaN status (treat as unknown/invalid)
        successful_payments = successful_payments[
            successful_payments['washbook_billing_history_status_id'].notna() &
            (successful_payments['washbook_billing_history_status_id'] == 1)
        ]
    if 'washbook_billing_history_type_id' in billing_hist.columns:
        # Explicitly exclude NaN type (treat as unknown/invalid)
        successful_payments = successful_payments[
            successful_payments['washbook_billing_history_type_id'].notna() &
            (successful_payments['washbook_billing_history_type_id'] == 1)
        ]
    elif 'washbook_billing_history_type' in billing_hist.columns:
        # Explicitly exclude NaN type
        successful_payments = successful_payments[
            successful_payments['washbook_billing_history_type'].notna() &
            (successful_payments['washbook_billing_history_type'] == 'Payment')
        ]
    
    if verbose:
        total_billing = len(billing_hist)
        successful_count = len(successful_payments)
        print(f"      Filtered to successful Payment transactions: {successful_count:,} / {total_billing:,} total billing records")
    
    # Billing aggregation (only successful Payment transactions)
    if len(successful_payments) > 0:
        billing_agg = successful_payments.groupby('customer_id')['amount'].sum().reset_index()
        billing_agg.columns = ['customer_id', 'total_billing_amount']
        features = features.merge(billing_agg, on='customer_id', how='left')
    else:
        if verbose:
            print("      ⚠ Warning: No successful Payment transactions found")
        features['total_billing_amount'] = 0.0
    
    # Billing amount trend (Spend Drop detection) - only successful Payment transactions
    if verbose:
        print("      Computing billing amount trend...")
    billing_30d_data = successful_payments[(successful_payments['billing_timestamp'] > window_30d) & (successful_payments['billing_timestamp'] <= snapshot_dt)]
    billing_60d_data = successful_payments[(successful_payments['billing_timestamp'] > window_60d) & (successful_payments['billing_timestamp'] <= snapshot_dt)]
    
    if len(billing_30d_data) > 0 and len(billing_60d_data) > 0:
        mean_30d = billing_30d_data.groupby('customer_id')['amount'].mean().reset_index()
        mean_30d.columns = ['customer_id', 'mean_billing_30d']
        mean_60d = billing_60d_data.groupby('customer_id')['amount'].mean().reset_index()
        mean_60d.columns = ['customer_id', 'mean_billing_60d']
        
        billing_trend = mean_30d.merge(mean_60d, on='customer_id', how='outer')
        billing_trend['billing_amount_trend'] = np.where(
            billing_trend['mean_billing_60d'] > 0,
            billing_trend['mean_billing_30d'] / billing_trend['mean_billing_60d'],
            1.0
        )
        features = features.merge(billing_trend[['customer_id', 'billing_amount_trend']], on='customer_id', how='left')
        features['billing_amount_trend'] = features['billing_amount_trend'].fillna(1.0)
    else:
        features['billing_amount_trend'] = 1.0
    
    # Recurring aggregation (use LATEST recurring plan amount)
    if len(recurring_hist) > 0 and 'customer_id' in recurring_hist.columns and 'amount' in recurring_hist.columns:
        recurring_hist['amount'] = pd.to_numeric(recurring_hist['amount'], errors='coerce')
        recurring_with_amount = recurring_hist[recurring_hist['amount'].notna() & (recurring_hist['amount'] > 0)]
        
        if len(recurring_with_amount) > 0:
            # Get the LATEST recurring plan per customer
            recurring_sorted = recurring_with_amount.sort_values('recurring_created_date', ascending=False)
            latest_recurring_amount = recurring_sorted.groupby('customer_id').first().reset_index()
            latest_recurring_amount = latest_recurring_amount[['customer_id', 'amount']].rename(
                columns={'amount': 'total_recurring_amount'}
            )
            features = features.merge(latest_recurring_amount, on='customer_id', how='left')
            if verbose:
                matched = features['total_recurring_amount'].notna().sum()
                print(f"      Recurring amounts: {matched:,} customers matched")
        else:
            if verbose:
                print(f"      ⚠ Warning: No valid amount values in recurring_plans data")
            features['total_recurring_amount'] = np.nan
    else:
        features['total_recurring_amount'] = np.nan
    
    # Billing vs Recurring Plan Comparison Feature
    # Tracks if billing is higher than recurring amount and whether it's upgraded or reduced
    if verbose:
        print("      Computing billing vs recurring plan comparison...")
    
    if len(billing_hist) > 0 and 'amount' in billing_hist.columns:
        billing_hist['amount'] = pd.to_numeric(billing_hist['amount'], errors='coerce')
        
        # Filter to successful Payment transactions only (same as total_billing_amount)
        billing_for_comparison = billing_hist[billing_hist['amount'].notna() & (billing_hist['amount'] > 0)].copy()
        if 'washbook_billing_history_status_id' in billing_for_comparison.columns:
            billing_for_comparison = billing_for_comparison[
                billing_for_comparison['washbook_billing_history_status_id'].notna() &
                (billing_for_comparison['washbook_billing_history_status_id'] == 1)
            ]
        if 'washbook_billing_history_type_id' in billing_for_comparison.columns:
            billing_for_comparison = billing_for_comparison[
                billing_for_comparison['washbook_billing_history_type_id'].notna() &
                (billing_for_comparison['washbook_billing_history_type_id'] == 1)
            ]
        elif 'washbook_billing_history_type' in billing_for_comparison.columns:
            billing_for_comparison = billing_for_comparison[
                billing_for_comparison['washbook_billing_history_type'].notna() &
                (billing_for_comparison['washbook_billing_history_type'] == 'Payment')
            ]
        
        if len(billing_for_comparison) > 0:
            # Get last two successful Payment billing amounts per customer (for comparison)
            billing_sorted = billing_for_comparison.sort_values(['customer_id', 'billing_timestamp'], ascending=[True, False])
            
            # Last billing amount
            last_billing = billing_sorted.groupby('customer_id').first().reset_index()
            last_billing = last_billing[['customer_id', 'amount']].rename(columns={'amount': 'last_billing_amount'})
            
            # Previous billing amount (second most recent)
            billing_sorted['rank'] = billing_sorted.groupby('customer_id').cumcount()
            prev_billing = billing_sorted[billing_sorted['rank'] == 1][['customer_id', 'amount']].rename(
                columns={'amount': 'prev_billing_amount'}
            )
            
            # Merge with features
            features = features.merge(last_billing, on='customer_id', how='left')
            features = features.merge(prev_billing, on='customer_id', how='left')
            
            # Initialize billing_change_status feature
            # 0 = normal (billing <= recurring amount or no billing data)
            # 1 = upgraded (billing > recurring AND increased from previous)
            # 2 = reduced but still above plan (billing > recurring AND decreased from previous)
            # 3 = above plan, no previous data (billing > recurring, no previous billing to compare)
            features['billing_change_status'] = 0
            
            # Only compute if we have both billing and recurring amounts
            has_both = features['last_billing_amount'].notna() & features['total_recurring_amount'].notna()
            
            # Check if billing is higher than recurring amount
            billing_above_plan = has_both & (features['last_billing_amount'] > features['total_recurring_amount'])
            
            # For customers with billing above plan, check if it's upgraded or reduced
            has_prev = billing_above_plan & features['prev_billing_amount'].notna()
            
            # Upgraded: billing > recurring AND last_billing > prev_billing
            upgraded = has_prev & (features['last_billing_amount'] > features['prev_billing_amount'])
            features.loc[upgraded, 'billing_change_status'] = 1
            
            # Reduced: billing > recurring AND last_billing < prev_billing
            reduced = has_prev & (features['last_billing_amount'] < features['prev_billing_amount'])
            features.loc[reduced, 'billing_change_status'] = 2
            
            # Above plan but no previous data to compare
            no_prev = billing_above_plan & features['prev_billing_amount'].isna()
            features.loc[no_prev, 'billing_change_status'] = 3
            
            # Clean up temporary columns
            features = features.drop(columns=['last_billing_amount', 'prev_billing_amount'], errors='ignore')
            
            if verbose:
                normal = (features['billing_change_status'] == 0).sum()
                upgraded_count = (features['billing_change_status'] == 1).sum()
                reduced_count = (features['billing_change_status'] == 2).sum()
                above_no_prev = (features['billing_change_status'] == 3).sum()
                print(f"        Normal (billing <= plan): {normal:,}")
                print(f"        Upgraded (billing > plan, increased): {upgraded_count:,}")
                print(f"        Reduced (billing > plan, decreased): {reduced_count:,}")
                print(f"        Above plan, no previous data: {above_no_prev:,}")
        else:
            features['billing_change_status'] = 0
            if verbose:
                print(f"      ⚠ Warning: No valid successful Payment billing amounts found")
    else:
        features['billing_change_status'] = 0
    
    # ========================================================================
    # BEHAVIORAL RATIOS (1 feature)
    # ========================================================================
    if verbose:
        print("    Computing behavioral ratios...")
    
    # Visit trend ratio (removed washbook_trend_ratio - duplicate)
    features['visit_trend_ratio'] = np.where(
        features['visits_last_60d'] > 0,
        features['visits_last_30d'] / features['visits_last_60d'],
        1.0
    )
    
    # Removed: washbook_trend_ratio (duplicate of visit_trend_ratio)
    # Removed: washbook_per_visit (always ≈1, meaningless since visits = washbook_usage)
    
    # Failed payment ratio
    if 'washbook_billing_history_status_id' in billing_hist.columns:
        failed_payments = billing_hist[billing_hist['washbook_billing_history_status_id'] != 1].groupby('customer_id').size().reset_index(name='failed_count')
        total_payments = billing_hist.groupby('customer_id').size().reset_index(name='total_count')
        payment_stats = total_payments.merge(failed_payments, on='customer_id', how='left')
        payment_stats['failed_count'] = payment_stats['failed_count'].fillna(0)
        payment_stats['failed_payment_ratio'] = payment_stats['failed_count'] / payment_stats['total_count']
        features = features.merge(payment_stats[['customer_id', 'failed_payment_ratio']], on='customer_id', how='left')
        
        # Card issue rate (Actionable payment insights)
        # Status 3 = Card Expired, Status 4 = Card Number Bad
        card_issues = billing_hist[billing_hist['washbook_billing_history_status_id'].isin([3, 4])].groupby('customer_id').size().reset_index(name='card_issue_count')
        payment_stats_with_card = payment_stats.merge(card_issues, on='customer_id', how='left')
        payment_stats_with_card['card_issue_count'] = payment_stats_with_card['card_issue_count'].fillna(0)
        payment_stats_with_card['card_issue_rate'] = payment_stats_with_card['card_issue_count'] / payment_stats_with_card['total_count']
        features = features.merge(payment_stats_with_card[['customer_id', 'card_issue_rate']], on='customer_id', how='left')
        features['card_issue_rate'] = features['card_issue_rate'].fillna(0.0)
    else:
        features['failed_payment_ratio'] = 0.0
        features['card_issue_rate'] = 0.0
    
    # ========================================================================
    # ENHANCED PAYMENT FEATURES (for segmentation)
    # ========================================================================
    if verbose:
        print("    Computing enhanced payment features...")
    
    # Days since last successful payment
    if 'washbook_billing_history_status_id' in billing_hist.columns:
        successful_billing = billing_hist[billing_hist['washbook_billing_history_status_id'] == 1].copy()
        if len(successful_billing) > 0:
            last_successful = successful_billing.groupby('customer_id')['billing_timestamp'].max().reset_index()
            last_successful = last_successful.rename(columns={'billing_timestamp': 'last_successful_payment_date'})
            features = features.merge(last_successful, on='customer_id', how='left')
            features['days_since_last_successful_payment'] = (snapshot_dt - features['last_successful_payment_date']).dt.days
        else:
            features['days_since_last_successful_payment'] = np.nan
    else:
        features['days_since_last_successful_payment'] = features['days_since_last_billing']
    
    # Recent payment failures (30d, 60d, 90d)
    if 'washbook_billing_history_status_id' in billing_hist.columns:
        failed_billing = billing_hist[billing_hist['washbook_billing_history_status_id'] != 1].copy()
        
        for days, suffix in [(30, '30d')]:
            window = snapshot_dt - timedelta(days=days)
            recent_failed = failed_billing[
                (failed_billing['billing_timestamp'] > window) & 
                (failed_billing['billing_timestamp'] <= snapshot_dt)
            ].groupby('customer_id').size().reset_index(name=f'recent_payment_failures_{suffix}')
            features = features.merge(recent_failed, on='customer_id', how='left')
            features[f'recent_payment_failures_{suffix}'] = features[f'recent_payment_failures_{suffix}'].fillna(0)
    else:
        for suffix in ['30d']:
            features[f'recent_payment_failures_{suffix}'] = 0
    
    # Consecutive failed payments
    if 'washbook_billing_history_status_id' in billing_hist.columns and len(billing_hist) > 0:
        billing_sorted = billing_hist.sort_values(['customer_id', 'billing_timestamp'], ascending=[True, False])
        billing_sorted['is_failed'] = (billing_sorted['washbook_billing_history_status_id'] != 1).astype(int)
        
        def count_consecutive_failures(group):
            if len(group) == 0:
                return 0
            consecutive = 0
            for _, row in group.iterrows():
                if row['is_failed'] == 1:
                    consecutive += 1
                else:
                    break
            return consecutive
        
        consecutive_failures = billing_sorted.groupby('customer_id').apply(count_consecutive_failures).reset_index()
        consecutive_failures.columns = ['customer_id', 'consecutive_failed_payments']
        features = features.merge(consecutive_failures, on='customer_id', how='left')
        features['consecutive_failed_payments'] = features['consecutive_failed_payments'].fillna(0)
    else:
        features['consecutive_failed_payments'] = 0
    
    # ========================================================================
    # RECURRING PLAN FEATURES (for segmentation)
    # ========================================================================
    if verbose:
        print("    Computing recurring plan features...")
    
    if len(recurring_hist) > 0 and 'customer_id' in recurring_hist.columns:
        # Get latest recurring plan per customer
        recurring_sorted = recurring_hist.sort_values('recurring_created_date', ascending=False)
        latest_recurring = recurring_sorted.groupby('customer_id').first().reset_index()
        
        if verbose:
            print(f"      Latest recurring plans: {len(latest_recurring):,} unique customers")
            if 'washbook_recurring_status_id' in latest_recurring.columns:
                active_count = (latest_recurring['washbook_recurring_status_id'] == 1).sum()
                print(f"      Active recurring plans (status=1): {active_count:,}")
        
        # Recurring plan status (from LATEST plan)
        if 'washbook_recurring_status_id' in latest_recurring.columns:
            recurring_status = latest_recurring[['customer_id', 'washbook_recurring_status_id']].copy()
            recurring_status.columns = ['customer_id', 'recurring_plan_status_id']
            features = features.merge(recurring_status, on='customer_id', how='left')
            features['recurring_plan_status_id'] = features['recurring_plan_status_id'].fillna(0)
            
            # Has active recurring plan (status = 1)
            if 'washbook_recurring_status_id' in recurring_hist.columns:
                customers_with_any_active = recurring_hist[
                    recurring_hist['washbook_recurring_status_id'] == 1
                ]['customer_id'].unique()
                features['has_active_recurring_plan'] = features['customer_id'].isin(customers_with_any_active).astype(int)
                if verbose:
                    has_active = features['has_active_recurring_plan'].sum()
                    print(f"      Customers with ANY active recurring plan: {has_active:,}")
            else:
                features['has_active_recurring_plan'] = (features['recurring_plan_status_id'] == 1).astype(int)
            
            # PAYMENT CATEGORY FEATURES (Status 2, 4)
            # Status 2 and 4 are payment-related issues
            features['has_payment_issue_status'] = features['recurring_plan_status_id'].isin([2, 4]).astype(int)
            
            # Historical payment issue count (status 2 or 4)
            if 'washbook_recurring_status_id' in recurring_hist.columns:
                payment_issue_hist = recurring_hist[recurring_hist['washbook_recurring_status_id'].isin([2, 4])].groupby('customer_id').size().reset_index(name='count_payment_issues')
                features = features.merge(payment_issue_hist, on='customer_id', how='left')
                features['historical_payment_issue_count'] = features['count_payment_issues'].fillna(0).astype(int)
                features = features.drop(columns=['count_payment_issues'], errors='ignore')
                
                if verbose:
                    has_payment_issue = features['has_payment_issue_status'].sum()
                    print(f"      Payment issue status (2 or 4): {has_payment_issue:,}")
            else:
                features['historical_payment_issue_count'] = 0
            
            # VOLUNTARY CHURN FEATURE (Status 7)
            features['has_voluntary_churn_status'] = (features['recurring_plan_status_id'] == 7).astype(int)
            
            if verbose:
                has_voluntary_churn = features['has_voluntary_churn_status'].sum()
                print(f"      Voluntary churn status (7): {has_voluntary_churn:,}")
        else:
            features['recurring_plan_status_id'] = 0
            features['has_active_recurring_plan'] = 0
        
        # Days until next bill (Derived from Last Approved Bill)
        # Logic: Next Bill = Last Approved Bill + 30 Days (assuming monthly)
        # User Logic: "checking if it was approved... we can know the next date as well"
        
        # 1. Get Last Approved Bill Date
        # Note: We already computed last_billing_date above, but we need to ensure it was APPROVED.
        # Let's re-compute locally for safety using billing_hist (which is filtered to <= snapshot)
        
        if len(billing_hist) > 0 and 'billing_status_id' in billing_hist.columns:
            # Status 1 = Approved
            last_approved = billing_hist[billing_hist['billing_status_id'] == 1].groupby('customer_id')['billing_timestamp'].max().reset_index()
            last_approved.columns = ['customer_id', 'last_approved_bill_date']
            features = features.merge(last_approved, on='customer_id', how='left')
            
            # 2. Calculate Next Bill Date = Last Approved + 30 Days
            features['next_bill_date_derived'] = features['last_approved_bill_date'] + pd.Timedelta(days=30)
            
            # 3. Calculate Days Until
            features['days_until_next_bill'] = (features['next_bill_date_derived'] - snapshot_dt).dt.days
            
            # Clean up
            features = features.drop(columns=['last_approved_bill_date', 'next_bill_date_derived'], errors='ignore')
            features['days_until_next_bill'] = features['days_until_next_bill'].fillna(np.nan)
            
        else:
             # Fallback if no billing status or history
             features['days_until_next_bill'] = np.nan

        # Deprecate direct usage of 'next_bill_date' from recurring plan to avoid leakage/staleness
        if 'next_bill_date' in features.columns:
             features = features.drop(columns=['next_bill_date'])
        
        # Removed: declined_attempts (near-zero importance <0.05%)
    else:
        features['recurring_plan_status_id'] = 0
        features['has_active_recurring_plan'] = 0
        features['days_until_next_bill'] = np.nan
        features['recurring_plan_failed_attempts'] = 0
        features['recurring_plan_declined_attempts'] = 0
        # Payment category features (only 2)
        features['has_payment_issue_status'] = 0
        features['historical_payment_issue_count'] = 0
        # Voluntary churn feature (only 1)
        features['has_voluntary_churn_status'] = 0
    
    # ========================================================================
    # ZOMBIE PAYER DETECTION
    # ========================================================================
    if verbose:
        print("    Computing zombie payer detection...")
    
    # Zombie payers: 180+ days inactive BUT still has active recurring plan
    features['is_zombie_payer'] = (
        (features['days_since_last_visit'] >= 180) &
        (features['has_active_recurring_plan'] == 1)
    ).astype(int)
    
    # ========================================================================
    # CUSTOMER PROFILE
    # ========================================================================
    if verbose:
        print("    Computing customer profile features...")
    
    # Merge customer tenure data
    customer_tenure = customer[['customer_id', 'created_date']].copy()
    customer_tenure = customer_tenure[customer_tenure['customer_id'].isin(features['customer_id'])]
    customer_tenure['customer_tenure_days'] = (snapshot_dt - customer_tenure['created_date']).dt.days
    
    features = features.merge(customer_tenure[['customer_id', 'customer_tenure_days']], on='customer_id', how='left')
    
    # Removed: account_active (no variance - all customers filtered to be active already)
    
    # Compute derived features
    features['new_customer_flag'] = (features['customer_tenure_days'] < 90).astype(int)
    features['recently_inactive_flag'] = (features['days_since_last_visit'] > 30).astype(int)
    
    # High value flag based on billing amounts
    if 'total_billing_amount' in features.columns and features['total_billing_amount'].notna().sum() > 0:
        value_75th = features['total_billing_amount'].quantile(0.75)
        features['high_value_flag'] = (features['total_billing_amount'] >= value_75th).astype(int)
    else:
        features['high_value_flag'] = 0
    
    # ========================================================================
    # MULTI-WASHBOOK FLAG
    # ========================================================================
    if verbose:
        print("    Computing multi-washbook flag...")
    
    # Count distinct washbook accounts per customer
    if 'washbook_account_id' in washbook_accounts.columns or 'washbook_account_unique_id' in washbook_accounts.columns:
        account_col = 'washbook_account_id' if 'washbook_account_id' in washbook_accounts.columns else 'washbook_account_unique_id'
        washbook_count = washbook_accounts.groupby('customer_id')[account_col].nunique().reset_index()
        washbook_count.columns = ['customer_id', 'num_washbook_accounts']
        features = features.merge(washbook_count, on='customer_id', how='left')
        features['num_washbook_accounts'] = features['num_washbook_accounts'].fillna(0).astype(int)
        # Removed: has_multiple_washbooks (redundant with num_washbook_accounts > 1)
        if verbose:
            # multi_count = features['has_multiple_washbooks'].sum() # Removed
            # print(f"      Customers with multiple washbooks: {multi_count:,}") # Removed
            pass # Keep the verbose block structure
    else:
        features['num_washbook_accounts'] = 1
        # features['has_multiple_washbooks'] = 0 # Removed
    
    # ========================================================================
    # COMPOSITE & INTERACTION FEATURES (10 features - Feature Optimization Jan 2026)
    # ========================================================================
    if verbose:
        print("    Computing composite engagement features...")
    
    # 1. Engagement Score (composite of visits, recency, trend)
    max_visits_30d = features['visits_last_30d'].max() if features['visits_last_30d'].max() > 0 else 1
    features['engagement_score'] = (
        (features['visits_last_30d'] / max_visits_30d) * 0.4 +  # Recent activity
        (1 / (features['days_since_last_visit'] + 1)) * 0.3 +  # Recency
        (features['visit_trend_ratio']) * 0.3  # Trending up
    )
    
    # 2. Billing Engagement Score
    max_billing = features['total_billing_amount'].max() if features['total_billing_amount'].max() > 0 else 1
    features['billing_engagement_score'] = (
        (1 / (features['days_since_last_billing'] + 1)) * 0.5 +  # Recent billing
        (1 - features['failed_payment_ratio']) * 0.3 +  # Payment success
        (features['total_billing_amount'] / max_billing) * 0.2  # Value
    )
    
    # 3. Visit Acceleration (momentum indicator)
    visit_rate_30d = features['visits_last_30d'] / 30
    visit_rate_60d = features['visits_last_60d'] / 60
    features['visit_acceleration'] = visit_rate_30d - visit_rate_60d
    
    # 4. Days Since Status Change
    latest_recurring_dates = recurring_hist.groupby('customer_id')['recurring_created_date'].max().reset_index()
    features = features.merge(latest_recurring_dates, on='customer_id', how='left')
    features['days_since_status_change'] = (snapshot_dt - features['recurring_created_date']).dt.days
    features['days_since_status_change'] = features['days_since_status_change'].fillna(730)
    features = features.drop('recurring_created_date', axis=1)
    
    # 5. Visit Consistency Score (lower std = more consistent)
    visit_counts_monthly = visits_hist.groupby([
        'customer_id',
        pd.Grouper(key='visit_timestamp', freq='M')
    ]).size().reset_index(name='monthly_visits')
    visit_std = visit_counts_monthly.groupby('customer_id')['monthly_visits'].std().reset_index()
    visit_std.columns = ['customer_id', 'visit_std']
    features = features.merge(visit_std, on='customer_id', how='left')
    features['visit_std'] = features['visit_std'].fillna(features['visit_std'].max() if len(features) > 0 and features['visit_std'].max() > 0 else 10)
    features['visit_consistency_score'] = 1 / (1 + features['visit_std'])
    features = features.drop('visit_std', axis=1)
    
    # 6. Payment Streak (consecutive successful payments)
    def count_payment_streak(group):
        if len(group) == 0:
            return 0
        sorted_payments = group.sort_values('billing_timestamp', ascending=False)
        streak = 0
        for status in sorted_payments['washbook_billing_history_status_id']:
            if status == 1:  # Successful
                streak += 1
            else:
                break
        return streak
    
    if len(billing_hist) > 0 and 'washbook_billing_history_status_id' in billing_hist.columns:
        payment_streaks = billing_hist.groupby('customer_id').apply(count_payment_streak).reset_index()
        payment_streaks.columns = ['customer_id', 'payment_streak']
        features = features.merge(payment_streaks, on='customer_id', how='left')
        features['payment_streak'] = features['payment_streak'].fillna(0).astype(int)
    else:
        features['payment_streak'] = 0
    
    # 7. Billing to Plan Ratio (actual vs expected)
    expected_billing = (features['customer_tenure_days'] / 30) * features['total_recurring_amount']
    features['billing_to_plan_ratio'] = np.where(
        expected_billing > 0,
        features['total_billing_amount'] / expected_billing,
        1.0
    )
    features['billing_to_plan_ratio'] = features['billing_to_plan_ratio'].clip(0, 2)  # Cap at 200%
    
    # 8. Voluntary Churn Risk Flag (interaction feature)
    features['voluntary_churn_risk'] = (
        (features['has_voluntary_churn_status'] == 1) & 
        (features['days_since_last_visit'] > 60)
    ).astype(int)
    
    # 9. Critical Inactivity Flag (multiple risk signals)
    features['critical_inactivity'] = (
        (features['days_since_last_visit'] > 90) &
        (features['days_since_last_billing'] > 60) &
        (features['visit_trend_ratio'] < 0.5)
    ).astype(int)
    
    # 10. Accelerated Decline Flag (rapid drop in engagement)
    features['accelerated_decline'] = (
        (features['visit_acceleration'] < -0.1) &
        (features['days_since_last_visit'] < 60)
    ).astype(int)
    
    if verbose:
        print(f"      Engagement score range: [{features['engagement_score'].min():.2f}, {features['engagement_score'].max():.2f}]")
        print(f"      Billing engagement range: [{features['billing_engagement_score'].min():.2f}, {features['billing_engagement_score'].max():.2f}]")
        print(f"      Visit acceleration range: [{features['visit_acceleration'].min():.2f}, {features['visit_acceleration'].max():.2f}]")
        voluntary_risk_count = features['voluntary_churn_risk'].sum()
        critical_inactivity_count = features['critical_inactivity'].sum()
        accelerated_decline_count = features['accelerated_decline'].sum()
        print(f"      Voluntary churn risk flags: {voluntary_risk_count:,}")
        print(f"      Critical inactivity flags: {critical_inactivity_count:,}")
        print(f"      Accelerated decline flags: {accelerated_decline_count:,}")
    
    # ========================================================================
    # ZERO ACTIVITY DETECTION FLAGS (Issue #16 fix)
    # ========================================================================
    if verbose:
        print("    Computing zero-activity detection flags...")
    
    # Distinguish between "dormant but had activity" vs "never had activity"
    # These flags help model understand data sparsity
    features['has_ever_visited'] = (features['days_since_last_visit'] < 730).astype(int)
    features['has_ever_billed'] = (features['days_since_last_billing'] < 730).astype(int)
    features['has_ever_recurring'] = (features['days_since_last_recurring'] < 730).astype(int)
    
    if verbose:
        never_visited = (features['has_ever_visited'] == 0).sum()
        never_billed = (features['has_ever_billed'] == 0).sum()
        never_recurring = (features['has_ever_recurring'] == 0).sum()
        print(f"      Customers with NO visit history: {never_visited:,}")
        print(f"      Customers with NO billing history: {never_billed:,}")
        print(f"      Customers with NO recurring history: {never_recurring:,}")
    
    # ========================================================================
    # CLEANUP
    # ========================================================================
    
    # Define which features should default to 0 vs remain NaN when missing
    count_features = [
        'visits_last_30d', 'visits_last_60d', 'visits_last_90d',
        'recent_payment_failures_30d',  # 60d/90d removed as redundant
        'consecutive_failed_payments',
        'num_washbook_accounts',
        'historical_payment_issue_count',
        'payment_streak'  # New composite feature
    ]
    
    flag_features = [
        'has_active_recurring_plan', 'is_zombie_payer', 'new_customer_flag',
        'recently_inactive_flag', 'high_value_flag',  # has_multiple_washbooks removed
        'has_payment_issue_status', 'has_voluntary_churn_status',
        'has_ever_visited', 'has_ever_billed', 'has_ever_recurring',  # Zero-activity flags
        'voluntary_churn_risk', 'critical_inactivity', 'accelerated_decline'  # New interaction flags
    ]
    
    ratio_features = [
        'visit_trend_ratio',
        'engagement_score', 'billing_engagement_score', 'visit_consistency_score',  # New composite scores
        'billing_to_plan_ratio'  # New ratio feature
    ]
    
    monetary_features = [
        'total_billing_amount', 'total_recurring_amount'
    ]
    
    trend_features = [
        'billing_amount_trend',
        'visit_acceleration'  # New trend feature
    ]
    
    per_visit_features = ['failed_payment_ratio', 'card_issue_rate']
    
    days_features = [
        'days_since_last_visit', 'days_since_last_billing',
        'days_since_last_recurring', 'days_since_last_successful_payment',
        'days_until_next_bill',  # RE-ENABLED: Testing with corrected labels
        'visit_gap_days', 'customer_tenure_days',
        'days_since_status_change'  # New days feature
    ]
    
    status_features = ['recurring_plan_status_id', 'billing_change_status']
    
    # Fill specific feature categories
    for col in count_features + flag_features + status_features:
        if col in features.columns:
            features[col] = features[col].fillna(0).astype(int)
    
    for col in monetary_features + per_visit_features:
        if col in features.columns:
            features[col] = features[col].fillna(0.0)
    
    for col in ratio_features + trend_features:
        if col in features.columns:
            features[col] = features[col].fillna(1.0)
    
    # For days features, fill with a large number (730 days = 2 years)
    for col in days_features:
        if col in features.columns:
            features[col] = features[col].replace([np.inf, -np.inf], np.nan)
            if col.startswith('days_since') or col == 'visit_gap_days' or col == 'customer_tenure_days':
                features[col] = features[col].fillna(730)
            elif col.startswith('days_until'):
                features[col] = features[col].fillna(0)
    
    # Drop any remaining date columns
    date_cols = [col for col in features.columns if '_date' in col]
    features = features.drop(columns=date_cols, errors='ignore')
    
    if verbose:
        num_features = len(features.columns) - 1  # Exclude customer_id
        print(f"    ✓ Generated {num_features} features for {len(features):,} customers")
        print(f"    Feature Optimization (Jan 2026): Removed 5 redundant, added 10 composite features")
    
    return features
