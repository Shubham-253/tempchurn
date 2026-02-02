
import pandas as pd
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.config import OUTPUTS_PREDICTIONS_DIR, AVAILABLE_REGIONS

def analyze_scores():
    print("="*80)
    print("CHURN PROBABILITY DISTRIBUTION ANALYSIS")
    print("="*80)
    
    for region in AVAILABLE_REGIONS:
        print(f"\nREGION: {region}")
        file_path = os.path.join(OUTPUTS_PREDICTIONS_DIR, region, 'churn_predictions_with_drivers.csv')
        
        if not os.path.exists(file_path):
            print(f"  ❌ File not found: {file_path}")
            continue
            
        try:
            # Read probability columns
            cols = ['churn_30d_probability', 'churn_60d_probability', 'churn_90d_probability']
            df = pd.read_csv(file_path, usecols=cols)
            
            for col in cols:
                print(f"  \n  ANALYZING: {col}")
                scores = df[col]
                
                print(f"    Count: {len(scores):,}")
                print(f"    Mean:  {scores.mean():.4f}")
                print(f"    Median: {scores.median():.4f}")
                print(f"    Max:   {scores.max():.4f}")
                
                print("    Percentiles:")
                for p in [10, 25, 50, 75, 90, 95, 99]:
                    print(f"      {p}th: {scores.quantile(p/100):.4f}")
                    
                # Count below 0.20
                low_count = (scores < 0.20).sum()
                low_pct = (low_count / len(scores)) * 100
                print(f"    Scores < 0.20: {low_count:,} ({low_pct:.2f}%)")
                
                # Count between 0.45 and 0.55 (uncertainty zone)
                mid_count = ((scores >= 0.45) & (scores <= 0.55)).sum()
                mid_pct = (mid_count / len(scores)) * 100
                print(f"    Uncertain (0.45-0.55): {mid_count:,} ({mid_pct:.2f}%)")
            
        except Exception as e:
            print(f"  Error reading file: {e}")

if __name__ == "__main__":
    analyze_scores()
