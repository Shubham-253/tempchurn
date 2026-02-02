"""
Generate All Database CSVs
==========================

Generates all database table CSVs from prediction output:
- Segments table CSV
- Forecast table CSV
- Trend table CSV

Note: Site-level data is included in forecast_table.csv via the top_sites column.

Usage:
    python scripts/generate_all_database_csvs.py --prediction-csv outputs/predictions/churn_predictions_with_drivers.csv
"""

import pandas as pd
import argparse
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_segments_csv import generate_segments_table
from scripts.generate_forecast_csv import generate_forecast_table
from scripts.generate_trend_csv import generate_trend_table
from data_processing.monthly_churn import main as calculate_monthly_churn
from utils.config import OUTPUTS_DATABASE_TABLES_DIR, OUTPUTS_PREDICTIONS_DIR, OUTPUTS_DIR


def main():
    parser = argparse.ArgumentParser(description='Generate all database table CSVs')
    parser.add_argument('--prediction-csv', 
                       default=None,
                       help='Path to prediction CSV file (default: latest in outputs/predictions/)')
    parser.add_argument('--region', 
                       default=None,
                       help='Processing specific region (default: all)')
    
    args = parser.parse_args()
    
    # Find prediction CSV if not provided
    prediction_csv_path = args.prediction_csv
    
    # If provided, verify it exists
    if prediction_csv_path and not os.path.exists(prediction_csv_path):
        print(f"ERROR: Prediction CSV file not found: {prediction_csv_path}")
        sys.exit(1)
        
    if prediction_csv_path:
        print(f"Using prediction CSV: {prediction_csv_path}")
        
        # Generate segments table CSV (Global)
        if not args.region: # Only do global if no region specified
            print("\n" + "=" * 80)
            segments_output = generate_segments_table(prediction_csv_path)
            
            # Generate forecast table CSV (Global)
            print("\n" + "=" * 80)
            forecast_output = generate_forecast_table(prediction_csv_path)
    else:
        print("No global prediction CSV provided. Skipping global table generation.")
        print("Will look for region-specific prediction files.")
    
    # Generate monthly churn rates and trend table for EACH region
    print("\n" + "=" * 80)
    print("GENERATING REGIONAL DATABASE TABLES")
    print("=" * 80)
    
    from utils.config import REGION_IDS, get_database_output_dir
    
    all_regions = ['SouthEast', 'West', 'NorthEast']
    if args.region:
        if args.region not in all_regions:
             print(f"Error: Region {args.region} not found in {all_regions}")
             sys.exit(1)
        regions = [args.region]
    else:
        regions = all_regions
    
    for region_name in regions:
        print(f"\n----------------------------------------------------------------")
        print(f"Processing Region: {region_name}")
        print(f"----------------------------------------------------------------")
        
        # Get Region ID
        region_id = REGION_IDS.get(region_name, region_name)
        print(f"  Region ID: {region_id}")
        
        # Define output directory for this region
        region_db_dir = get_database_output_dir(region_name)
        print(f"  Output Directory: {region_db_dir}")
        
        # Paths for region-specific files
        churn_output_file = os.path.join(region_db_dir, 'monthly_churn_rates.csv')
        trend_output_file = os.path.join(region_db_dir, 'trend_table.csv')
        forecast_output_file = os.path.join(region_db_dir, 'forecast_table.csv')
        segments_output_file = os.path.join(region_db_dir, 'segments_table.csv')
        
        # Determine prediction CSV for this region
        region_prediction_csv = prediction_csv_path
        
        # If no global CSV, try to find region-specific one
        if not region_prediction_csv:
            region_specific_path = os.path.join(OUTPUTS_PREDICTIONS_DIR, region_name, 'churn_predictions_with_drivers.csv')
            if os.path.exists(region_specific_path):
                region_prediction_csv = region_specific_path
                print(f"  Using region-specific prediction CSV: {region_prediction_csv}")
            else:
                print(f"  ⚠ Warning: No prediction CSV found for {region_name}")
                print(f"  Skipping database table generation for this region.")
                continue

        # 1. Calculate Monthly Churn (Region Specific)
        try:
            print(f"  Generating monthly churn rates...")
            calculate_monthly_churn(target_region=region_name, output_file=churn_output_file)
            print(f"  ✓ Monthly churn rates generated: {churn_output_file}")
        except Exception as e:
            print(f"  ⚠ Warning: Could not generate monthly churn rates for {region_name}: {e}")
            
        # 2. Generate Trend Table (New file for this region)
        try:
            print(f"  Generating trend table...")
            # Note: We pass region_id (UUID) to the function now, not the name
            generate_trend_table(
                prediction_csv_path=region_prediction_csv,
                output_path=trend_output_file,  # Specific path
                region=region_id,               # Pass UUID
                churn_csv_path=churn_output_file
            )
        except Exception as e:
            print(f"  ⚠ Warning: Could not generate trend table for {region_name}: {e}")

        # 3. Generate Forecast Table (Region Specific)

        try:
            print(f"  Generating forecast table...")
            generate_forecast_table(
                prediction_csv_path=region_prediction_csv,
                output_path=forecast_output_file,
                region_filter=region_name
            )
        except Exception as e:
            print(f"  ⚠ Warning: Could not generate forecast table for {region_name}: {e}")
            
        # 4. Generate Segments Table (Region Specific)
        try:
            print(f"  Generating segments table...")
            generate_segments_table(
                prediction_csv_path=region_prediction_csv,
                output_path=segments_output_file,
                region_filter=region_name
            )
        except Exception as e:
            print(f"  ⚠ Warning: Could not generate segments table for {region_name}: {e}")
        
    print("\n" + "=" * 80)
    print("ALL REGIONAL TABLES GENERATED")
    print("=" * 80)
    print(f"Output Directory: {OUTPUTS_DATABASE_TABLES_DIR}/<RegionName>/")

    
    print("\n" + "=" * 80)
    print("ALL DATABASE CSVs GENERATED")
    print("=" * 80)
    
    # Get output paths
    segments_path = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'segments_table.csv')
    forecast_path = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'forecast_table.csv')
    trend_path = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, 'trend_table.csv')
    
    print(f"\n✅ Segments table: {segments_path}")
    print("\nReady for database import!")


if __name__ == '__main__':
    main()

