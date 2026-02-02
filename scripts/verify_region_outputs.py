import pandas as pd
import os
import glob

# Config
REGIONS = ['SouthEast', 'West', 'NorthEast']
BASE_DIR = 'outputs/predictions'

SEGMENT_MAP = {
    'SEG001': 'Billing Issue Risk',
    'SEG002': 'Low Engagement',
    'SEG003': 'Visit Decline Trend',
    'SEG004': 'Decreasing Wallet Share',
    'SEG005': 'Early Usage Risk'
}

def verify_region(region):
    file_path = os.path.join(BASE_DIR, region, 'churn_predictions_with_drivers.csv')
    print(f"\n{'='*50}")
    print(f"VERIFYING REGION: {region}")
    print(f"{'='*50}")
    
    if not os.path.exists(file_path):
        print(f"❌ File not found: {file_path}")
        return
        
    try:
        df = pd.read_csv(file_path, low_memory=False)
        print(f"✅ File loaded. Row count: {len(df):,}")
        
        # Check 1: Customer Count Logic
        if region == 'SouthEast':
            if 80000 < len(df) < 90000:
                print(f"✅ Customer count looks correct (~85k)")
            else:
                print(f"⚠️ Customer count unexpected: {len(df):,}")

        # Check 2: Confidence Scores
        # Look at 30d horizon
        cols_to_check = ['top_segment_id_30d'] + [f'seg{i}_conf_30d' for i in range(1, 6)]
        
        # Filter for rows that have predictions
        if 'top_segment_id_30d' in df.columns:
            # Check for non-zero confidence
            conf_cols = [f'seg{i}_conf_30d' for i in range(1, 6)]
            
            # Count rows with all zeros (bad)
            all_zeros = df[conf_cols].sum(axis=1) == 0
            if all_zeros.sum() > 0:
                print(f"⚠️ Found {all_zeros.sum()} rows with ALL ZERO confidence scores!")
            else:
                print(f"✅ All rows have at least one non-zero confidence score")
                
            # Check alignment (Assigned segment should have high score)
            matches = 0
            penalties_visible = 0
            
            sample = df[cols_to_check].head(5)
            print("\nSample Data (First 5 rows):")
            print(sample)
            
            print("\nAnalyzing Alignment logic on 1000 rows...")
            for idx, row in df.head(1000).iterrows():
                assigned_id = row['top_segment_id_30d']
                if pd.isna(assigned_id) or assigned_id == '':
                    continue
                    
                # Find which seg column corresponds to assigned ID
                assigned_seg_idx = -1
                for code, name in SEGMENT_MAP.items():
                    if code == assigned_id:
                        # Map code back to index 1-5? 
                        # Wait, SEG001 is seg1, SEG002 is seg2...
                        assigned_seg_idx = int(assigned_id.replace('SEG', ''))
                        break
                
                if assigned_seg_idx != -1:
                    assigned_score = row[f'seg{assigned_seg_idx}_conf_30d']
                    
                    # Find max score in row
                    row_scores = [row[f'seg{i}_conf_30d'] for i in range(1, 6)]
                    max_score = max(row_scores)
                    
                    if assigned_score == max_score:
                        matches += 1
                    
                    # Check if we have visible penalized scores 
                    # (i.e. a score that is non-zero but lower than winner)
                    non_zeros = [s for s in row_scores if s > 0]
                    if len(non_zeros) > 1:
                        penalties_visible += 1

            print(f"✅ Assigned segment is the Highest Scoring Segment in {matches/1000:.1%} of checked rows")
            print(f"✅ Visible secondary scores (penalties working) in {penalties_visible/1000:.1%} of checked rows")

    except Exception as e:
        print(f"❌ Error inspecting file: {e}")

for region in REGIONS:
    verify_region(region)
