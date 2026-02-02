
import pandas as pd
import os
import glob
import sys
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import OUTPUTS_PREDICTIONS_DIR

def merge_predictions():
    print("="*80)
    print("MERGING REGIONAL PREDICTIONS")
    print("="*80)
    
    regions = ["SouthEast", "West", "NorthEast"]
    all_dfs = []
    
    for region in regions:
        region_dir = os.path.join(OUTPUTS_PREDICTIONS_DIR, region)
        # Find latest file
        if not os.path.exists(region_dir):
            print(f"Warning: Directory not found for {region}: {region_dir}")
            continue
            
        csv_files = [f for f in os.listdir(region_dir) if f.startswith("churn_predictions") and f.endswith(".csv")]
        if not csv_files:
            print(f"Warning: No prediction files found for {region}")
            continue
            
        # Get most recent
        csv_files.sort(key=lambda x: os.path.getmtime(os.path.join(region_dir, x)), reverse=True)
        latest_file = os.path.join(region_dir, csv_files[0])
        
        print(f"Loading {region}: {latest_file}")
        try:
            df = pd.read_csv(latest_file, low_memory=False)
            if 'region_id' not in df.columns:
                df['region_id'] = region
            all_dfs.append(df)
        except Exception as e:
            print(f"Error reading {latest_file}: {e}")

    if not all_dfs:
        print("No data found to merge.")
        return None

    merged_df = pd.concat(all_dfs, ignore_index=True)
    print(f"Merged {len(merged_df)} total rows.")
    
    # Save
    timestamp = datetime.now().strftime("%Y_%m_%d")
    output_path = os.path.join(OUTPUTS_PREDICTIONS_DIR, f"churn_predictions_with_drivers_ALL_{timestamp}.csv")
    merged_df.to_csv(output_path, index=False)
    print(f"Saved to: {output_path}")
    return output_path

if __name__ == "__main__":
    merge_predictions()
