# Churn Prediction System

A machine learning system for predicting customer churn with interpretable segment-based recommendations for retention campaigns.

## Overview

This system analyzes customer behavior patterns to:
- Predict churn probability across 30d, 60d, and 90d horizons
- Segment at-risk customers into actionable groups
- Generate retention campaign recommendations
- Provide interpretable churn drivers using SHAP explanations

**Model Performance:** 98-99% ROC-AUC across all horizons  
**Features:** 42 optimized behavioral and transactional features  
**Output:** Production-ready database tables for BI integration

---

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Prepare Data

Place raw data CSVs in `data/raw/` and `data/updated_raw/`:
- `customer_with_visit_payment_recurring.csv`
- `sales_device_with_site_names.csv`
- `recurring_plans_dataset.csv`

Configure paths in `utils/config.py`

### 3. Train Models

```bash
python training/train_models.py
```

Output: Trained models in `models/30d/`, `models/60d/`, `models/90d/`

### 4. Generate Predictions

```bash
python prediction/predict_batch.py --snapshot YYYY-MM-DD
```

Output: `outputs/predictions/churn_predictions_with_drivers.csv`

### 5. Create Database CSVs

```bash
python scripts/generate_all_database_csvs.py \
    --prediction-csv outputs/predictions/churn_predictions_with_drivers.csv
```

Output:
- `outputs/database_tables/segments_table.csv` (campaign segments)
- `outputs/database_tables/forecast_table.csv` (executive KPIs)
- `outputs/database_tables/trend_table.csv` (historical trends)

---

## Project Structure

```
.
├── data_processing/
│   ├── load_data.py              # Data loading utilities
│   ├── feature_engineering.py    # 42-feature computation
│   ├── churn_labeling_v3.py      # Target label generation
│   └── monthly_churn.py          # Historical churn calculation
│
├── training/
│   ├── train_models.py           # Main training script
│   └── train_models_active_recurring.py  # Model training logic
│
├── prediction/
│   ├── predict_batch.py          # Batch prediction script
│   ├── feature_mapping.py        # Feature-to-segment mapping
│   ├── segment_assignment.py     # Rule-based segmentation
│   └── explain_drivers.py        # SHAP driver extraction
│
├── scripts/
│   ├── generate_all_database_csvs.py  # Generate all tables
│   ├── generate_segments_csv.py       # Segment table
│   ├── generate_forecast_csv.py       # Forecast table
│   └── generate_trend_csv.py          # Trend table
│
├── utils/
│   └── config.py                 # Configuration & constants
│
├── schema/
│   └── README.md                 # Database schemas
│
├── MDs/                          # Detailed documentation
│   ├── README.md                 # Documentation index
│   ├── SYSTEM_GUIDE.md           # Complete system guide
│   ├── FEATURES_AND_SEGMENTS.md  # Feature definitions
│   ├── LOGIC_AND_RULES.md        # Business logic
│   └── ...
│
└── README.md                     # This file
```

---

## Key Features

### 42 Optimized Features

**Payment Features (10):**
- Payment recency, failures, streaks, ratios
- Billing patterns and health indicators

**Engagement Features (10):**
- Visit frequency, recency, trends
- Acceleration and consistency scores  
- Engagement composite metrics

**Status Features (8):**
- Account lifecycle, tenure, flags
- Status change tracking

**Monetary Features (6):**
- Billing amounts, trends, ratios
- High-value customer indicators

**Recurring Features (8):**
- Plan status, billing dates
- Recurring payment patterns

### 5 Customer Segments

1. **High Inactivity** - Disengaged customers
2. **Failed Payment Risk** - Payment issues
3. **Strong Visit Drop** - Declining engagement
4. **Spend Drop** - Declining revenue
5. **Tenure Risk** - New customer lifecycle

---

## Model Architecture

**Algorithm:** XGBoost (Gradient Boosting Trees)  
**Horizons:** 30-day, 60-day, 90-day  
**Training:** Stratified train/val/test split with class balancing  
**Explainability:** SHAP values for individual predictions  

**Performance (Test Set):**
| Horizon | ROC-AUC | Accuracy | Recall |
|---------|---------|----------|--------|
| 30d | 98.12% | 99.02% | 93.33% |
| 60d | 99.40% | 98.79% | 88.89% |
| 90d | 99.33% | 98.84% | 90.91% |

---

## Database Output

### Segments Table (`retainiq_suggested_segments`)

**Purpose:** Campaign targeting groups  
**Granularity:** 15 rows per snapshot (5 segments × 3 horizons)

**Key Columns:**
- `target_customer_count` - At-risk customers per segment
- `avg_churn_probability` - Average probability (%)
- `priority_score` - Ranking metric for urgency
- `segment_attributes` - JSONB feature definitions
- `top_churn_drivers` - JSONB top 5 drivers with counts

### Forecast Table (`retainiq_metrics_snapshot`)

**Purpose:** Executive dashboard KPIs  
**Granularity:** 3 rows per snapshot (1 per horizon)

**Key Columns:**
- `active_customers` - Total customer base
- `at_risk_customers` - Count with prob ≥ 50%
- `projected_churn_rate` - % at-risk
- `revenue_at_risk` - MRR exposure
- `low/medium/high_risk_count` - Risk distribution

### Trend Table (`retainiq_monthly_trends`)

**Purpose:** Historical churn analysis  
**Granularity:** 1 row per month

**Key Columns:**
- `monthly_churn_rate` - Actual historical %
- `avg_membership_len_impact` - Retention metric

---

## Configuration

Edit `utils/config.py` to set:

```python
# Data paths
DATA_RAW_DIR = 'data/raw'
DATA_UPDATED_RAW_DIR = 'data/updated_raw'

# Risk thresholds
AT_RISK_THRESHOLD = 0.50         # 50% - Medium + High risk
LOW_RISK_THRESHOLD = 0.50        # Below = Low risk
MEDIUM_RISK_THRESHOLD = 0.70     # Above = High risk

# Feature windows
CHURN_WINDOW_30D = 30
CHURN_WINDOW_60D = 60
CHURN_WINDOW_90D = 90
```

---

## Usage Examples

### Monthly Refresh

```bash
# 1. Calculate monthly churn trends
python data_processing/monthly_churn.py

# 2. Train models on latest data
python training/train_models.py

# 3. Generate predictions
python prediction/predict_batch.py --snapshot $(date +%Y-%m-%d)

# 4. Create database CSVs
python scripts/generate_all_database_csvs.py \
    --prediction-csv outputs/predictions/churn_predictions_with_drivers.csv
```

### Custom Snapshot

```bash
# Predict for specific date
python prediction/predict_batch.py --snapshot 2026-01-23

# Generate only segments table
python scripts/generate_segments_csv.py \
    --prediction-csv outputs/predictions/churn_predictions_with_drivers.csv
```

---

## Metrics Explained

### At-Risk Definition
**Threshold:** Churn probability ≥ 50%  
**Includes:** Medium Risk (50-70%) + High Risk (≥70%)  
**Use Case:** Campaign targeting

### Priority Score
**Formula:** `(avg_probability / 100) × customer_count`  
**Interpretation:** Expected churners in segment  
**Use Case:** Segment ranking

### Projected Churn Rate
**Formula:** `(at_risk_customers / active_customers) × 100`  
**Interpretation:** % of base likely to churn  
**Use Case:** Executive KPIs

---

## Documentation

**Quick Reference:**
- See `MDs/QUICK_REFERENCE.md` for command cheat sheet
- See `MDs/SYSTEM_GUIDE.md` for complete guide
- See `MDs/FEATURES_AND_SEGMENTS.md` for feature definitions
- See `schema/README.md` for database schemas

**Technical Details:**
- See `MDs/LOGIC_AND_RULES.md` for business rules
- See `MDs/DATA_STRUCTURE_UPDATE_JAN2026.md` for latest changes

---

## Requirements

```
pandas>=1.5.0
numpy>=1.23.0
scikit-learn>=1.2.0
xgboost>=1.7.0
shap>=0.41.0
```

---

## Version History

**v2.0 (Current)** - Jan 2026
- Feature optimization: 37 → 42 features (+10 composite, -5 redundant)
- Improved model performance (98-99% ROC-AUC)
- Updated database CSV generators
- Comprehensive documentation

**v1.0** - Initial release
- Basic churn prediction models
- 37 initial features
- Database table generation

---

## License

MIT License

---

## Support

For questions or issues:
1. Check documentation in `MDs/` directory
2. Review `schema/README.md` for database questions
3. See `MDs/SYSTEM_GUIDE.md` for end-to-end workflows

---

**Last Updated:** January 26, 2026  
**Status:** Production Ready ✅
