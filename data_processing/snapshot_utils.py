
import pandas as pd
import numpy as np

def get_status_at_snapshot(activity_df, snapshot_date):
    """
    Reconstructs the recurring status of customers at a specific snapshot date
    using the activity history log.
    
    Args:
        activity_df: DataFrame containing washbook_recurring_activity_history
        snapshot_date: Date string or datetime/Timestamp to reconstruct status for
        
    Returns:
        DataFrame with ['customer_id', 'washbook_recurring_status_id', 'status_date']
        containing the status effective at that date.
    """
    if activity_df is None or len(activity_df) == 0:
        return pd.DataFrame(columns=['customer_id', 'washbook_recurring_status_id', 'status_date'])
        
    snapshot_dt = pd.to_datetime(snapshot_date)
    
    # 1. Filter events that happened ON or BEFORE the snapshot date
    # We want the latest state as of this date.
    if 'activity_timestamp' not in activity_df.columns:
        raise ValueError("activity_df missing required column: activity_timestamp")
        
    # Ensure datetime
    if not pd.api.types.is_datetime64_any_dtype(activity_df['activity_timestamp']):
        activity_df['activity_timestamp'] = pd.to_datetime(activity_df['activity_timestamp'])
        
    history_subset = activity_df[activity_df['activity_timestamp'] <= snapshot_dt].copy()
    
    if len(history_subset) == 0:
        return pd.DataFrame(columns=['customer_id', 'washbook_recurring_status_id', 'status_date'])

    # 2. Sort by customer and date (latest last)
    history_subset = history_subset.sort_values(['customer_id', 'activity_timestamp'], ascending=[True, True])
    
    # 3. Handle non-status-changing events (e.g., Payment Date Changed) where status is NaN
    # We forward fill the status for each customer to propagate the last known status
    history_subset['new_washbook_recurring_status_id'] = history_subset.groupby('customer_id')['new_washbook_recurring_status_id'].ffill()
    
    # 3b. Get the last record per customer
    # This represents their status at the snapshot moment
    latest_status = history_subset.groupby('customer_id').last().reset_index()
    
    # 4. Extract relevant columns
    # new_washbook_recurring_status_id is the status AFTER the event
    result = latest_status[['customer_id', 'new_washbook_recurring_status_id', 'activity_timestamp']].copy()
    result = result.rename(columns={
        'new_washbook_recurring_status_id': 'washbook_recurring_status_id',
        'activity_timestamp': 'status_date'
    })
    
    # Ensure status is int if possible
    # FILLNA with 1 (Active) instead of 0. 
    # Rationale: If we have events (activity) but no explicit status change, 
    # it implies the customer is active. Cancellation/Termination would explicitly set status.
    result['washbook_recurring_status_id'] = result['washbook_recurring_status_id'].fillna(1).astype(int)
    
    return result

def get_eligible_customers_at_snapshot(activity_df, washbook_accounts, snapshot_date, verbose=False):
    """
    Identifies customers who were eligible (Active Recurring + Active Washbook)
    at the snapshot date.
    
    Args:
        activity_df: DataFrame with activity history
        washbook_accounts: DataFrame with washbook account info (for is_active check)
        snapshot_date: Snapshot date
        verbose: Print debug info
        
    Returns:
        Set of eligible customer_ids
    """
    # 1. Get recurring status at snapshot from history
    status_at_snapshot = get_status_at_snapshot(activity_df, snapshot_date)
    
    # Active Recurring Rule: status_id == 1
    active_recurring = status_at_snapshot[status_at_snapshot['washbook_recurring_status_id'] == 1]
    active_recurring_ids = set(active_recurring['customer_id'].unique())
    
    if verbose:
        print(f"  [Snapshot {snapshot_date}] Reconstructed Status:")
        print(f"    - Found {len(status_at_snapshot):,} customers with valid history")
        print(f"    - Active Recurring (Status=1): {len(active_recurring_ids):,}")
    
    # 2. Get Active Washbook Accounts
    # Note: washbook_accounts doesn't typically have a full history log, 
    # so we often have to rely on the current 'is_active' flag or 'created_date'.
    # A conservative approach is: created_date <= snapshot AND (is_active=1 OR we assume they were active if they had recurring)
    # The user request specifically mentioned "Rule 2: Active Washbook = is_active=1 in washbook_account".
    # Ideally we'd reconstruction this too, but we might lack logs. 
    # For now, we will use the standard check but ensure they existed.
    
    active_washbook_ids = set()
    if washbook_accounts is not None and len(washbook_accounts) > 0:
        # Filter 1: Must exist by snapshot date
        wb_subset = washbook_accounts.copy()
        if 'created_date' in wb_subset.columns:
            wb_subset['created_date'] = pd.to_datetime(wb_subset['created_date'], errors='coerce')
            # If created_date is NaT, we assume valid/old enough if not sure, or filter out?
            # Let's include them if NaT to be safe, or strictly filter?
            # Safest: created <= snapshot OR NaT
            wb_subset = wb_subset[
                (wb_subset['created_date'] <= pd.to_datetime(snapshot_date)) | 
                (wb_subset['created_date'].isna())
            ]
            
        # Filter 2: is_active=1 (Current status - simplest proxy)
        # Improvement: If we had status change logs for accounts, we'd use them. 
        # Without them, we assume is_active=1 (currently) implies they are valid. 
        # However, a customer might have BEEN active then and Cancelled now.
        # If they are distinct from the Recurring Status, this is tricky.
        # BUT: For churn prediction, we generally focus on those *currently* active at that moment.
        # If `is_active` in washbook_accounts is purely "Account Open", it rarely changes unless banned/deleted?
        # Let's stick to the Rule 2 logic: is_active=1
        
        if 'is_active' in wb_subset.columns:
            active_wb = wb_subset[wb_subset['is_active'] == 1]
            active_washbook_ids = set(active_wb['customer_id'].unique())
        else:
            # If no is_active column, assume all in list are valid
            active_washbook_ids = set(wb_subset['customer_id'].unique())
            
    if verbose:
         print(f"    - Active Washbook Accounts (approx): {len(active_washbook_ids):,}")

    # 3. Intersection
    eligible_ids = active_recurring_ids.intersection(active_washbook_ids)
    
    if verbose:
        print(f"    - TOTAL ELIGIBLE (Recurring + Washbook): {len(eligible_ids):,}")
        
    return eligible_ids

def calculate_next_bill_date(billing_df, snapshot_date):
    """
    This function is a placeholder. 
    Ideally, next bill date is derived from the recurring plan's LAST successful payment 
    + 1 month (or frequency).
    
    For now, feature engineering often handles this or we rely on 'next_bill_date' from the
    recurring file if we trust it, but that file is overwritten.
    
    A robust way: Look at billing history <= snapshot.
    Find last 'Payment'.
    Next bill = Last Payment Date + 30 days.
    """
    pass
