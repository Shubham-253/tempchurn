#!/bin/bash
# Train all regions - helper script
# This script trains models for all available regions sequentially

echo "================================================================"
echo "TRAINING MODELS FOR ALL REGIONS"
echo "================================================================"
echo ""

# Define regions
regions=("SouthEast" "West" "NorthEast")

# Train each region
for region in "${regions[@]}"; do
    echo ""
    echo "================================================================"
    echo "Training models for: $region"
    echo "================================================================"
    echo ""
    
    python3 training/train_models.py --region "$region"
    
    if [ $? -eq 0 ]; then
        echo ""
        echo "✅ $region training completed successfully"
    else
        echo ""
        echo "❌ $region training failed"
        exit 1
    fi
done

echo ""
echo "================================================================"
echo "✅ ALL REGION MODELS TRAINED SUCCESSFULLY!"
echo "================================================================"
echo ""
echo "Models saved to:"
for region in "${regions[@]}"; do
    echo "  - models/$region/"
done
echo ""
