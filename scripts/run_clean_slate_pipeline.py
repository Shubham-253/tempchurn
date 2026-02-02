
import os
import shutil
import subprocess
import sys
import glob

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import OUTPUTS_PREDICTIONS_DIR, OUTPUTS_DATABASE_TABLES_DIR, AVAILABLE_REGIONS

def run_command(command, description):
    print(f"\n[{description}]")
    print(f"Running: {command}")
    try:
        subprocess.run(command, shell=True, check=True)
        print("✓ Success")
    except subprocess.CalledProcessError as e:
        print(f"❌ Error running command: {e}")
        sys.exit(1)

def clean_directories():
    print("=" * 80)
    print("CLEANING OUTPUT DIRECTORIES")
    print("=" * 80)
    
    dirs_to_clean = [
        OUTPUTS_PREDICTIONS_DIR,
        OUTPUTS_DATABASE_TABLES_DIR
    ]
    
    for directory in dirs_to_clean:
        if os.path.exists(directory):
            print(f"Cleaning {directory}...")
            # Walk and remove files, keep directories structure if needed or just recreate
            # Actually, let's keep the directories but remove all files including files in subdirs
            for root, dirs, files in os.walk(directory):
                for file in files:
                    file_path = os.path.join(root, file)
                    # Don't delete .gitkeep or similar strictly if not needed, but here we want clean slate
                    try:
                        os.remove(file_path)
                        # print(f"  Deleted {file_path}")
                    except Exception as e:
                        print(f"  Warning: Could not delete {file_path}: {e}")
            print("✓ Cleaned")
        else:
            print(f"Directory {directory} does not exist (will be created)")

def main():
    print("STARTING CLEAN SLATE PIPELINE RUN")
    print(f"Regions: {AVAILABLE_REGIONS}")
    
    # 1. Clean Slate
    clean_directories()
    
    # 2. Prediction Loop
    snapshots = ['2025-12-22', '2026-01-22']
    
    for snapshot in snapshots:
        print("\n" + "=" * 80)
        print(f"PROCESSING SNAPSHOT: {snapshot}")
        print("=" * 80)
        
        for region in AVAILABLE_REGIONS:
            print(f"\n--- Region: {region} ---")
            
            # Run prediction for this snapshot and region
            # predict_batch.py append logic handles existing files
            cmd = f"python3 prediction/predict_batch.py --snapshot-date {snapshot} --region {region} --model-type active_recurring"
            run_command(cmd, f"Running Prediction for {region} @ {snapshot}")

    # 3. Merge Predictions
    print("\n" + "=" * 80)
    print("MERGING PREDICTIONS")
    print("=" * 80)
    
    # Check if we have files to merge
    has_files = False
    for region in AVAILABLE_REGIONS:
        region_dir = os.path.join(OUTPUTS_PREDICTIONS_DIR, region)
        if os.path.exists(region_dir) and len(glob.glob(os.path.join(region_dir, "*.csv"))) > 0:
            has_files = True
            break
            
    if has_files:
        run_command("python3 scripts/merge_predictions.py", "Merging Regional Predictions")
    else:
        print("❌ No prediction files found to merge!")
        sys.exit(1)

    # 4. Generate Database CSVs
    print("\n" + "=" * 80)
    print("GENERATING DATABASE TABLES")
    print("=" * 80)
    
    # Find the merged file (scripts/merge_predictions.py saves with timestamp)
    # We need to find the one we just created
    list_of_files = glob.glob(os.path.join(OUTPUTS_PREDICTIONS_DIR, 'churn_predictions_with_drivers_ALL_*.csv'))
    if list_of_files:
        latest_file = max(list_of_files, key=os.path.getctime)
        print(f"Using merged file: {latest_file}")
        
        run_command(f"python3 scripts/generate_all_database_csvs.py --prediction-csv \"{latest_file}\"", "Generating Database CSVs")
    else:
        print("❌ Error: Could not find merged prediction file")
        sys.exit(1)
        
    print("\n" + "=" * 80)
    print("🎉 PIPELINE COMPLETED SUCCESSFULLY")
    print("=" * 80)

if __name__ == "__main__":
    main()
