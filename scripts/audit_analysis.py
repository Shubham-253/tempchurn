
import pandas as pd
import numpy as np
import sys
import os
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import get_region_output_dir, WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH
from data_processing.load_data import load_data
from data_processing.snapshot_utils import get_status_at_snapshot

def audit_analysis(region="NorthEast"):
    print("=" * 80)
    print(f"🕵️‍♂️  NORTH EAST RETROSPECTIVE AUDIT")
    print("=" * 80)

    # 1. VERIFY PREDICTIONS FILE
    print("\n[AUDIT 1] Verifying Prediction File Integrity")
    output_dir = get_region_output_dir(region)
    pred_file = os.path.join(output_dir, 'churn_predictions_with_drivers.csv')
    
    if not os.path.exists(pred_file):
        print("❌ Prediction file missing!")
        return

    df_preds = pd.read_csv(pred_file, low_memory=False)
    
    # Check assertions
    snapshots = df_preds['snapshot_timestamp'].unique()
    print(f"  ✓ Found {len(df_preds):,} total rows")
    print(f"  ✓ Found {len(snapshots)} distinct snapshots:")
    
    for snap in sorted(snapshots):
        subset = df_preds[df_preds['snapshot_timestamp'] == snap]
        avg_prob = subset['churn_30d_probability'].mean()
        print(f"    - {snap}: {len(subset):,} rows, Avg Prob={avg_prob:.4f}")

    if len(snapshots) < 4:
        print("  ⚠️  WARNING: Expected 4 snapshots (Sep-Dec), found fewer!")
    else:
        print("  ✓ Prediction file looks strictly correct (snapshots are distinct).")

    # 2. AUDIT CHURN LOGIC (Ground Truth)
    print("\n[AUDIT 2] Verifying Churn Logic (Ground Truth)")
    # Load activity history
    activity_history = pd.read_parquet(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH)
    
    # Filter to region if possible (activity history might need joining capabilities, but let's assume global is fine for lookup)
    # Actually, we need to be careful with IDs. Inspect a few specific cases.
    
    # Let's pick the SEP 30 snapshot
    sep_snap = "2025-09-30"
    target_date = "2025-10-30"  # 30 days later
    
    print(f"  Audit Snapshot: {sep_snap}")
    print(f"  Target Date:    {target_date}")
    
    # Re-run status logic locally
    status_at_snap = get_status_at_snapshot(activity_history, sep_snap)
    status_at_target = get_status_at_snapshot(activity_history, target_date)
    
    # Map for easy lookup
    snap_map = dict(zip(status_at_snap['customer_id'].astype(str), status_at_snap['washbook_recurring_status_id']))
    target_map = dict(zip(status_at_target['customer_id'].astype(str), status_at_target['washbook_recurring_status_id']))
    
    # Find CHURNERS: Active (1) at Snap, Not Active (!=1) at Target
    churners = []
    active_survivors = []
    
    for cid, status_start in snap_map.items():
        if status_start != 1: continue # Only care about active starts
        
        status_end = target_map.get(cid, None) # If missing, assume no change? Wait, get_status returns last known.
        # If missing in target_map, it means they had NO history up to target? No, get_status handles that?
        # Let's look at missing keys
        
        if status_end is None:
            # If they were in snap_map (had history), they should be in target_map (accumulated history)
            # Unless get_status filters?
            continue
            
        if status_end != 1:
            churners.append(cid)
        else:
            active_survivors.append(cid)
            
    print(f"  Identified {len(churners):,} churners vs {len(active_survivors):,} survivors in this check.")
    
    # Inspect 3 Churners
    print("\n  🔍 DEEP DIVE: Inspecting 3 'Churned' Customers")
    sample_churners = churners[:3] if len(churners) >=3 else churners
    
    for cid in sample_churners:
        print(f"\n    Customer {cid}:")
        # Get history between snap and target
        hist = activity_history[activity_history['customer_id'].astype(str) == cid].sort_values('activity_timestamp')
        
        # Events just before snap
        pre_snap = hist[hist['activity_timestamp'] <= sep_snap].tail(1)
        # Events between snap and target
        window_events = hist[(hist['activity_timestamp'] > sep_snap) & (hist['activity_timestamp'] <= target_date)]
        
        current_status_val = snap_map.get(cid)
        future_status_val = target_map.get(cid)
        
        print(f"      Status @ Sep 30: {current_status_val}")
        print(f"      Status @ Oct 30: {future_status_val}")
        print(f"      Events in window ({len(window_events)}):")
        
        if len(window_events) > 0:
            # Check available columns first
            cols = window_events.columns.tolist()
            # Try to find the type column
            type_col = next((c for c in ['activity_type', 'event_type', 'type', 'status_change_reason'] if c in cols), None)
            
            for _, row in window_events.iterrows():
                event_desc = row[type_col] if type_col else "Unknown Event"
                print(f"        - {row['activity_timestamp']}: {event_desc} (New Status: {row['new_washbook_recurring_status_id']})")
        else:
            print("        (No events - verify why status changed?)")
            
    # Inspect 1 Survivor
    print("\n  🔍 DEEP DIVE: Inspecting 1 'Survivor' (Active -> Active)")
    if active_survivors:
        cid = active_survivors[0]
        print(f"\n    Customer {cid}:")
        hist = activity_history[activity_history['customer_id'].astype(str) == cid].sort_values('activity_timestamp')
        window_events = hist[(hist['activity_timestamp'] > sep_snap) & (hist['activity_timestamp'] <= target_date)]
        
        print(f"      Status @ Sep 30: {snap_map.get(cid)}")
        print(f"      Status @ Oct 30: {target_map.get(cid)}")
        if len(window_events) > 0:
            for _, row in window_events.iterrows():
                print(f"        - {row['activity_timestamp']}: {row['activity_type']}")
        else:
            print("        (No events - status carried forward correctly)")

if __name__ == "__main__":
    audit_analysis()
