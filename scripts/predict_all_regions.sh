#!/bin/bash

# Define regions
REGIONS=("SouthEast" "West" "NorthEast")

echo "================================================================"
echo "RUNNING PREDICTIONS FOR ALL REGIONS"
echo "================================================================"

for region in "${REGIONS[@]}"; do
    echo ""
    echo "================================================================"
    echo "Predicting for bucket: $region"
    echo "================================================================"
    
    python3 prediction/predict_batch.py --region "$region"
    
    if [ $? -ne 0 ]; then
        echo "❌ $region prediction failed"
        exit 1
    fi
    echo "✅ $region prediction completed"
done


echo ""
echo "================================================================"
echo "MERGING PREDICTIONS"
echo "================================================================"
python3 scripts/merge_predictions.py

echo ""
echo "================================================================"
echo "GENERATING DATABASE CSVS"
echo "================================================================"
# Get the latest merged file pattern
MERGED_FILE=$(ls -t outputs/predictions/churn_predictions_with_drivers_ALL_*.csv | head -n 1)

if [ -z "$MERGED_FILE" ]; then
    echo "❌ Error: Could not find merged prediction file"
    exit 1
fi

echo "Using merged file: $MERGED_FILE"
python3 scripts/generate_all_database_csvs.py --prediction-csv "$MERGED_FILE"

echo ""
echo "================================================================"
echo "🎉 ALL REGIONS COMPLETED SUCCESSFULLY"
echo "================================================================"
