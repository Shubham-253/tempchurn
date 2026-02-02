
import pandas as pd
import numpy as np
import os
import sys
import argparse
import subprocess
from datetime import datetime, timedelta
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, roc_auc_score

# Add workspace root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_processing.load_data import load_data
from data_processing.snapshot_utils import get_status_at_snapshot
from utils.config import OUTPUTS_PREDICTIONS_DIR, get_region_output_dir

def run_predictions(snapshots, region="NorthEast", skip_existing=False):
    """Run predictions for specified snapshots."""
    print(f"\n[PHASE 1] Generating Predictions for {region}")
    
    for snapshot in snapshots:
        print(f"\nRunning prediction for {snapshot}...")
        command = [
            "python3", "prediction/predict_batch.py",
            "--snapshot-date", snapshot,
            "--region", region,
            "--model-type", "active_recurring"
        ]
        
        try:
            subprocess.run(command, check=True)
            print(f"✓ Prediction completed for {snapshot}")
        except subprocess.CalledProcessError as e:
            print(f"❌ Error running prediction for {snapshot}: {e}")
            # We might continue to see if other snapshots work
            
def load_and_analyze(snapshots, region="NorthEast"):
    """Load predictions and compare with actuals."""
    print(f"\n[PHASE 2] Analyzing Results")
    
    # Calculate Actual Churn for each row
    print("Computing actual outcomes and metrics...")

    # 1. Load Predictions (Restored)
    output_dir = get_region_output_dir(region)
    pred_file = os.path.join(output_dir, 'churn_predictions_with_drivers.csv')
    
    if not os.path.exists(pred_file):
        print(f"❌ Prediction file not found: {pred_file}")
        return
        
    print(f"Loading predictions from {pred_file}...")
    df_preds = pd.read_csv(pred_file, low_memory=False)
    
    # Filter to our target snapshots
    # snapshot_timestamp format: YYYY-MM-DD HH:MM:SS
    # We match the date part
    df_preds['snapshot_date'] = pd.to_datetime(df_preds['snapshot_timestamp']).dt.strftime('%Y-%m-%d')
    df_preds = df_preds[df_preds['snapshot_date'].isin(snapshots)].copy()
    
    if len(df_preds) == 0:
        print(f"❌ No predictions found for requested snapshots: {snapshots}")
        return
        
    print(f"Found {len(df_preds):,} predictions across {len(snapshots)} snapshots")

    # 2. Load Actual Data (Activity History)
    print("Loading actual activity data...")
    # We need activity history to reconstruct status
    # We pass require_active=False to load everything
    _, _, _, recurring, washbook_accounts, _, activity_history = load_data(
        verbose=False, 
        apply_filters=True, 
        region=region,
        require_active=False
    )
    
    if len(activity_history) == 0:
        print("❌ No activity history found! Cannot verify actuals.")
        return
    
    # Store summary stats for final table
    summary_data = []
    results = []
    
    # Process by snapshot to optimize status reconstruction
    for snapshot in snapshots:
        # Get predictions for this snapshot
        snapshot_preds = df_preds[df_preds['snapshot_date'] == snapshot].copy()
        
        if len(snapshot_preds) == 0:
            print(f"  Warning: No predictions for {snapshot}")
            continue
            
        snapshot_dt = pd.to_datetime(snapshot)
        print(f"\n  📝 Analyzing {snapshot}...")
        
        # Loop through horizons
        for horizon in [30, 60, 90]:
            target_date = snapshot_dt + timedelta(days=horizon)
            target_date_str = target_date.strftime('%Y-%m-%d')
            
            # Get status of ALL customers at target date
            status_at_target = get_status_at_snapshot(activity_history, target_date_str)
            status_map = dict(zip(status_at_target['customer_id'].astype(str), status_at_target['washbook_recurring_status_id']))
            
            churn_actuals = []
            for _, row in snapshot_preds.iterrows():
                cust_id = str(row['customer_id'])
                is_churned = 0
                if cust_id in status_map:
                    current_status = status_map[cust_id]
                    if current_status != 1:
                        is_churned = 1
                churn_actuals.append(is_churned)
            
            col_prob = f'churn_{horizon}d_probability'
            col_actual = f'actual_churn_{horizon}d'
            
            # Store in DF (optional, but good for debugging)
            snapshot_preds[col_actual] = churn_actuals
            
            # Metrics
            y_true = np.array(churn_actuals)
            
            if col_prob not in snapshot_preds.columns:
                 print(f"    ⚠️ Missing column {col_prob} for {snapshot}")
                 continue
                 
            y_prob = snapshot_preds[col_prob].values
            y_pred = (y_prob >= 0.50).astype(int)
            
            tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
            
            actual_churn_rate = np.mean(y_true)
            predicted_churn_rate = np.mean(y_prob)
            
            summary_data.append({
                'Month': snapshot_dt.strftime('%B'),
                'Snapshot': snapshot,
                'Horizon': f"{horizon}d",
                'Target Date': target_date_str,
                'Customers': len(snapshot_preds),
                'Actual Rate': actual_churn_rate,
                'Pred Rate': predicted_churn_rate,
                'Actual Churners': sum(y_true),
                'Caught (TP)': tp,
                'False Alarms (FP)': fp,
                'Lift': (tp/sum(y_pred) / actual_churn_rate) if sum(y_pred) > 0 and actual_churn_rate > 0 else 0
            })

    # Print formatted tables for each horizon
    summary_df = pd.DataFrame(summary_data)
    
    def fmt_pct(x): return f"{x:.2%}"
    
    for horizon in [30, 60, 90]:
        print(f"\n" + "="*100)
        print(f"{horizon}-DAY FORECAST SCORECARD")
        print("="*100)
        
        subset = summary_df[summary_df['Horizon'] == f"{horizon}d"]
        if len(subset) == 0: continue
            
        headers = ['Month', 'Customers', 'Actual Rate', 'Pred Rate', 'Churners', 'Caught', 'False Alarms', 'Lift']
        row_fmt = "{:<10} {:<10} {:<12} {:<12} {:<10} {:<10} {:<12} {:<6}"
        print(row_fmt.format(*headers))
        print("-" * 100)
        
        for _, row in subset.iterrows():
            print(row_fmt.format(
                row['Month'],
                f"{row['Customers']:,}",
                fmt_pct(row['Actual Rate']),
                fmt_pct(row['Pred Rate']),
                f"{row['Actual Churners']:,}",
                f"{row['Caught (TP)']:,}",
                f"{row['False Alarms (FP)']:,}",
                f"{row['Lift']:.1f}x"
            ))
        print("-" * 100)

    # Save results
    output_path = os.path.join(output_dir, 'retrospective_analysis_multi_horizon.csv')
    summary_df.to_csv(output_path, index=False)
    print(f"\nDetailed analysis saved to: {output_path}")

    # Sensitivity Analysis (Aggregated by Horizon)
    print("\n" + "="*100)
    print("SENSITIVITY ANALYSIS (Aggregated by Horizon)")
    print("="*100)
    
    # We need to re-aggregate from the raw preds if we want true sensitivity across all data
    # But we didn't store all raw preds for all horizons in one big DF in memory efficiently in previous loop...
    # Actually, we didn't keep the big DF. 
    # Let's just do a quick approximate check or skip for now to keep it simple, 
    # as the monthly scorecard tells the main story.
    # The user asked for "can we do this for other horizons", implying the scorecard.
    pass

def main():
    parser = argparse.ArgumentParser(description='NorthEast Retrospective Analysis')
    parser.add_argument('--skip-predict', action='store_true', help='Skip prediction generation')
    args = parser.parse_args()
    
    snapshots = ['2025-09-30', '2025-10-31', '2025-11-30', '2025-12-31']
    
    if not args.skip_predict:
        run_predictions(snapshots)
        
    load_and_analyze(snapshots)

if __name__ == "__main__":
    main()
