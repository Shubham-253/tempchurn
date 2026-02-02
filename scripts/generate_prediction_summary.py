import pandas as pd
import os
import numpy as np

REGIONS = ['SouthEast', 'West', 'NorthEast']
BASE_DIR = 'outputs/predictions'

def generate_summary():
    print("# Churn Prediction Summary - Jan 2026\n")
    print("## Overview by Region\n")
    print("| Region | Customers | Avg Churn Risk (30d) | Avg Churn Risk (60d) | Avg Churn Risk (90d) |")
    print("|---|---|---|---|---|")
    
    region_stats = {}
    
    for region in REGIONS:
        file_path = os.path.join(BASE_DIR, region, 'churn_predictions_with_drivers.csv')
        if not os.path.exists(file_path):
            print(f"| {region} | ❌ Missing | - | - | - |")
            continue
            
        try:
            df = pd.read_csv(file_path, low_memory=False)
            
            # basic stats
            count = len(df)
            avg_30 = df['churn_30d_probability'].mean()
            avg_60 = df['churn_60d_probability'].mean()
            avg_90 = df['churn_90d_probability'].mean()
            
            print(f"| {region} | {count:,} | {avg_30:.1%} | {avg_60:.1%} | {avg_90:.1%} |")
            
            # Segment distribution (30d)
            if 'top_segment_id_30d' in df.columns:
                seg_counts = df['top_segment_id_30d'].value_counts()
                region_stats[region] = (count, seg_counts)
                
        except Exception as e:
            print(f"| {region} | Error: {str(e)} | - | - | - |")

    print("\n## Segment Distribution (30-Day Horizon)\n")
    
    # Segment mapping
    SEGMENT_NAMES = {
        'SEG001': 'Billing Issue Risk',
        'SEG002': 'Low Engagement',
        'SEG003': 'Visit Decline Trend',
        'SEG004': 'Decreasing Wallet Share',
        'SEG005': 'Early Usage Risk'
    }
    
    for region in REGIONS:
        if region not in region_stats:
            continue
            
        total, counts = region_stats[region]
        print(f"### {region} ({total:,} customers)\n")
        print("| Segment Code | Segment Name | Count | Percentage |")
        print("|---|---|---|---|")
        
        for seg_code in sorted(SEGMENT_NAMES.keys()):
            count = counts.get(seg_code, 0)
            pct = count / total if total > 0 else 0
            name = SEGMENT_NAMES.get(seg_code, "Unknown")
            print(f"| {seg_code} | {name} | {count:,} | {pct:.1%} |")
        
        # Check for unassigned
        unassigned = total - sum(counts.get(k, 0) for k in SEGMENT_NAMES.keys())
        if unassigned > 0:
            print(f"| - | Unassigned | {unassigned:,} | {unassigned/total:.1%} |")
            
        print("")

if __name__ == "__main__":
    generate_summary()
