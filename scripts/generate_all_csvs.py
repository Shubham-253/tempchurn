"""
Generate All CSVs for All Regions
=================================

Generates database CSVs (Segments, Forecast, Trend) for all 3 regions.
Iterates through SouthEast, West, and NorthEast, looking for their prediction files,
and generates the corresponding database tables in region-specific output folders.

Usage:
    python scripts/generate_all_csvs.py
"""

import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_segments_csv import generate_segments_table
from scripts.generate_forecast_csv import generate_forecast_table
from scripts.generate_trend_csv import generate_trend_table
from data_processing.monthly_churn import main as calculate_monthly_churn
from utils.config import OUTPUTS_PREDICTIONS_DIR, OUTPUTS_DATABASE_TABLES_DIR

REGIONS = ['SouthEast', 'West', 'NorthEast']

def main():
    print("=" * 80)
    print("GENERATING ALL CSVS FOR ALL REGIONS")
    print("=" * 80)

    # 2. Process Each Region
    for region in REGIONS:
        print("\n" + "-" * 80)
        print(f"PROCESSING REGION: {region}")
        print("-" * 80)

        # 1. Update Monthly Churn Rates for THIS Region (Used for Trend Table)
        print(f"\n[{region}] Updating Historical Monthly Churn Rates...")
        try:
            # Pass region to calculation function
            calculate_monthly_churn(target_region=region)
            
            # Verify file exists
            from utils.config import MONTHLY_CHURN_RATES_PATH
            if not os.path.exists(MONTHLY_CHURN_RATES_PATH):
                 print(f"❌ Error: Monthly churn calculation finished for {region} but file not found: {MONTHLY_CHURN_RATES_PATH}")
            else:
                 print(f"✓ Monthly churn rates confirmed for {region}.")
        except Exception as e:
            print(f"❌ Error executing monthly churn calculation for {region}: {e}")

        # distinct paths
        prediction_csv_path = os.path.join(OUTPUTS_PREDICTIONS_DIR, region, 'churn_predictions_with_drivers.csv')
        region_output_dir = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, region)
        
        # Verify prediction file exists
        if not os.path.exists(prediction_csv_path):
            print(f"❌ Prediction file not found for {region}: {prediction_csv_path}")
            print(f"   Skipping this region.")
            continue
            
        # Create output directory
        os.makedirs(region_output_dir, exist_ok=True)
        print(f"✓ Output Directory: {region_output_dir}")

        # A. Trend Table (First, as requested)
        trend_out = os.path.join(region_output_dir, 'trend_table.csv')
        try:
            generate_trend_table(prediction_csv_path=prediction_csv_path, output_path=trend_out)
        except Exception as e:
            print(f"❌ Error generating Trend Table for {region}: {e}")

        # B. Forecast Table
        forecast_out = os.path.join(region_output_dir, 'forecast_table.csv')
        try:
            generate_forecast_table(prediction_csv_path, output_path=forecast_out)
        except Exception as e:
            print(f"❌ Error generating Forecast Table for {region}: {e}")

        # C. Segments Table
        segments_out = os.path.join(region_output_dir, 'segments_table.csv')
        try:
            generate_segments_table(prediction_csv_path, output_path=segments_out)
        except Exception as e:
            print(f"❌ Error generating Segments Table for {region}: {e}")

    print("\n" + "=" * 80)
    print("✅ GENERATION COMPLETE")
    print("=" * 80)

if __name__ == "__main__":
    main()
