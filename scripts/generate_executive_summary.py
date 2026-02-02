"""
Generate Regional Executive Summary
===================================

Generates a markdown summary report aggregating key metrics 
from all regions (SouthEast, West, NorthEast).

Reads:
- forecast_table.csv (Customer counts, Risk counts)
- trend_table.csv (Latest churn rate)
- segments_table.csv (Top segments)

Outputs:
- outputs/regional_executive_summary.md
"""

import os
import pandas as pd
import sys
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import OUTPUTS_DATABASE_TABLES_DIR, AVAILABLE_REGIONS

OUTPUT_FILE = os.path.join(os.path.dirname(OUTPUTS_DATABASE_TABLES_DIR), 'regional_executive_summary.md')

def format_number(n):
    return f"{int(n):,}"

def main():
    print("Generating Executive Summary...")
    
    summary_rows = []
    
    for region in AVAILABLE_REGIONS:
        region_dir = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, region)
        
        # Initialize metrics
        metrics = {
            'Region': region,
            'Total Customers': 'N/A',
            'At-Risk Customers': 'N/A',
            'Risk %': 'N/A',
            'Latest Churn Rate': 'N/A',
            'Top Segment': 'N/A'
        }
        
        # 1. Forecast Table (Risk & Volume)
        forecast_path = os.path.join(region_dir, 'forecast_table.csv')
        if os.path.exists(forecast_path):
            try:
                df_forecast = pd.read_csv(forecast_path)
                if not df_forecast.empty:
                    # Get latest snapshot
                    latest = df_forecast.iloc[-1]
                    metrics['Total Customers'] = format_number(latest.get('active_customers', 0))
                    
                    # Calculate At-Risk (High + Medium)
                    high = latest.get('high_risk_count', 0)
                    med = latest.get('medium_risk_count', 0)
                    total_risk = high + med
                    metrics['At-Risk Customers'] = format_number(total_risk)
                    
                    if latest.get('active_customers', 0) > 0:
                        risk_pct = (total_risk / latest['active_customers']) * 100
                        metrics['Risk %'] = f"{risk_pct:.1f}%"
            except Exception as e:
                print(f"Error reading forecast for {region}: {e}")

        # 2. Trend Table (Churn Rate)
        trend_path = os.path.join(region_dir, 'trend_table.csv')
        if os.path.exists(trend_path):
            try:
                df_trend = pd.read_csv(trend_path)
                if not df_trend.empty:
                    # Sort by year, month descending to get latest
                    df_trend = df_trend.sort_values(['year', 'month'], ascending=[False, False])
                    latest = df_trend.iloc[0]
                    churn_rate = latest.get('monthly_churn_rate', 0)
                    try:
                        metrics['Latest Churn Rate'] = f"{float(churn_rate):.2f}%"
                    except:
                        metrics['Latest Churn Rate'] = str(churn_rate)
            except Exception as e:
                print(f"Error reading trend for {region}: {e}")

        # 3. Segments Table (Top Segment)
        seg_path = os.path.join(region_dir, 'segments_table.csv')
        if os.path.exists(seg_path):
            try:
                df_seg = pd.read_csv(seg_path)
                if not df_seg.empty:
                    # Group by segment name and sum count (if multiple snapshots, take latest)
                    latest_snapshot = df_seg['snapshot_timestamp'].max()
                    df_latest = df_seg[df_seg['snapshot_timestamp'] == latest_snapshot]
                    
                    if not df_latest.empty:
                        top_seg = df_latest.sort_values('target_customer_count', ascending=False).iloc[0]
                        metrics['Top Segment'] = f"{top_seg['segment_name']} ({format_number(top_seg['target_customer_count'])})"
            except Exception as e:
                print(f"Error reading segments for {region}: {e}")
        
        summary_rows.append(metrics)

    # Convert to DataFrame for easier markdown generation
    df_summary = pd.DataFrame(summary_rows)
    
    # Generate Markdown
    md_content = f"""# Regional Executive Summary
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

## Overview Status
| Region | Total Customers | At-Risk (Med+High) | At-Risk % | Latest Monthly Churn Used | Top Segment |
| :--- | :--- | :--- | :--- | :--- | :--- |
"""
    
    for _, row in df_summary.iterrows():
        md_content += f"| **{row['Region']}** | {row['Total Customers']} | {row['At-Risk Customers']} | {row['Risk %']} | {row['Latest Churn Rate']} | {row['Top Segment']} |\n"
    
    md_content += "\n\n*Note: 'Latest Monthly Churn Used' reflects the historical churn rate used for trend plotting, not the predicted future churn.*"
    
    with open(OUTPUT_FILE, 'w') as f:
        f.write(md_content)
        
    print(f"Summary written to: {OUTPUT_FILE}")
    print("\nContent Preview:")
    print(md_content)

if __name__ == "__main__":
    main()
