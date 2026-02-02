
import pandas as pd
import sys
import os
import numpy as np
from datetime import datetime

# Add workspace root to path
sys.path.append(os.getcwd())

from data_processing.snapshot_utils import get_status_at_snapshot
from utils.config import (
    WASHBOOK_ACCOUNTS_PATH, 
    RECURRING_PLANS_PATH, 
    WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH
)

def verify_fix():
    print("="*80)
    print("VERIFYING STATUS RECONSTRUCTION FIX")
    print("="*80)

    # 1. Load Data
    print(f"\n[1] Loading Data...")
    try:
        # Load Raw Current State (Ground Truth)
        current_plans = pd.read_parquet(RECURRING_PLANS_PATH)
        print(f"  ✓ Loaded Recurring Plans: {len(current_plans):,}")
        
        # Load Activity History (Source for Reconstruction)
        history = pd.read_parquet(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH)
        print(f"  ✓ Loaded Activity History: {len(history):,}")
        
    except Exception as e:
        print(f"  ✗ Error loading data: {e}")
        return

    # 2. Identify "True Active" Customers from Current Plans
    # We want to see if our reconstruction catches these people.
    # Group by customer and get latest status
    if 'recurring_created_date' in current_plans.columns:
        current_plans = current_plans.sort_values('recurring_created_date', ascending=False)
        
    latest_plans = current_plans.groupby('customer_id').first()
    
    # "True Active" = Status 1 in the live file
    true_active_ids = set(latest_plans[latest_plans['washbook_recurring_status_id'] == 1].index)
    print(f"\n[2] Ground Truth (From {RECURRING_PLANS_PATH})")
    print(f"  Total Customers with Active Plan (Status 1): {len(true_active_ids):,}")
    print("  These are the customers we MUST detect as active.")

    # 3. Reconstruct Status for a Sample (or All)
    # Reconstructing 60k customers might take a minute, so let's do a large statistical sample
    # or all if it's fast enough. Let's try 1000 random active customers first.
    
    sample_size = 1000
    if len(true_active_ids) > sample_size:
        sample_ids = np.random.choice(list(true_active_ids), sample_size, replace=False)
    else:
        sample_ids = list(true_active_ids)
        
    print(f"\n[3] Testing Reconstruction on Sample of {len(sample_ids)} True Active Customers")
    print(f"  Snapshot Date: 2026-01-22 (Recent past)")
    
    snapshot_date = '2026-01-22'
    
    passed = []
    failed = []
    
    # Examples for explanation
    example_fix = None 
    
    # Cache history for speed
    history = history.set_index('customer_id').sort_index()
    
    for i, cid in enumerate(sample_ids):
        if i % 100 == 0:
            print(f"  Processing {i}/{len(sample_ids)}...", end='\r')
            
        try:
            # tailored get for one customer
            if cid in history.index:
                cust_history = history.loc[[cid]].reset_index()
                
                # RECONSTRUCT
                res = get_status_at_snapshot(cust_history, snapshot_date)
                
                if len(res) > 0:
                    status = res['washbook_recurring_status_id'].iloc[0]
                    if status == 1:
                        passed.append(cid)
                    else:
                        # Before the fix, this would catch cases where status came back 0/NaN
                        failed.append((cid, status, 'Wrong Status'))
                        
                        # Capture a good example of the "Null status" issue if found
                        # Look for nulls in the history subset
                        mask = cust_history['activity_timestamp'] <= pd.to_datetime(snapshot_date)
                        subset = cust_history[mask].sort_values('activity_timestamp')
                        last_event = subset.iloc[-1]
                        if pd.isna(last_event.get('new_washbook_recurring_status_id', np.nan)) and example_fix is None:
                            # This implies it WOULD have failed before the fix (if fix wasn't applied)
                            # But since we applied the fix in the code, it should actually PASS now.
                            # So if it fails now, it's a different issue.
                            pass
                else:
                    failed.append((cid, 'None', 'No Result'))
            else:
                failed.append((cid, 'None', 'No History Log'))
                
        except Exception as e:
            failed.append((cid, 'Error', str(e)))

    print(f"  Processing {len(sample_ids)}/{len(sample_ids)}... Done.")
    
    # 4. Results
    recall_rate = len(passed) / len(sample_ids) * 100
    print(f"\n[4] Results")
    print(f"  Correctly Identified as Active: {len(passed)}")
    print(f"  Failed (Identified as Inactive/Unknown): {len(failed)}")
    print(f"  RECALL RATE: {recall_rate:.2f}%")
    
    # 5. Analyze Failures
    print("\n[5] Analyzing Failures")
    if len(failed) > 0:
        print(f"  Inspecting {len(failed)} failures to understand why they weren't captured...")
        
        # Load full history for deep dive if needed (we already have it)
        
        for i, (cid, status, reason) in enumerate(failed):
            print(f"  \n  FAILURE #{i+1}: {cid}")
            print(f"    Reason: {reason}")
            print(f"    Reconstructed Status: {status}")
            
            # Check if they have ANY history
            if cid in history.index:
                cust_history = history.loc[[cid]].reset_index().sort_values('activity_timestamp')
                last_event = cust_history.iloc[-1]
                print(f"    History Range: {cust_history['activity_timestamp'].min()} to {cust_history['activity_timestamp'].max()}")
                print(f"    Total Events: {len(cust_history)}")
                
                # Check events around snapshot
                snapshot_dt = pd.to_datetime(snapshot_date)
                before = cust_history[cust_history['activity_timestamp'] <= snapshot_dt]
                after = cust_history[cust_history['activity_timestamp'] > snapshot_dt]
                
                print(f"    Events <= {snapshot_date}: {len(before)}")
                print(f"    Events >  {snapshot_date}: {len(after)}")
                
                if len(before) > 0:
                    last_before = before.iloc[-1]
                    print(f"    Last Event Before Snapshot: {last_before['activity_timestamp']} - {last_before.get('activity_type_desc')} (Status: {last_before.get('new_washbook_recurring_status_id')})")
                else:
                    print("    NO EVENTS before snapshot date (Customer likely joined AFTER snapshot on the same day)")
                    
                if len(after) > 0:
                    first_after = after.iloc[0]
                    print(f"    First Event After Snapshot: {first_after['activity_timestamp']} - {first_after.get('activity_type_desc')} (Status: {first_after.get('new_washbook_recurring_status_id')})")
                    
                    # Intraday Check
                    if first_after['activity_timestamp'].date() == pd.to_datetime(snapshot_date).date():
                         print(f"    ✅ INTRADAY ACTIVATION: Customer activated clearly AFTER midnight on the snapshot date.")
                         print(f"       Reconstruction (00:00) = Inactive. File (15:00) = Active. -> CORRECT BEHAVIOR")
            else:
                print("    NO HISTORY FOUND at all for this customer.")
    else:
        print("  No failures to analyze!")

if __name__ == "__main__":
    verify_fix()
