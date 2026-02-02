# Database Schema Files

This directory contains PostgreSQL schema definitions for all database tables used in the churn prediction system.

## Schema Files

### 1. `churn_predictions_schema.sql`
**Table:** `churn_predictions_with_drivers`

Customer-level churn predictions with driver explanations for 30d, 60d, and 90d horizons.

**Key Columns:**
- `customer_id`: Customer identifier
- `churn_30d_probability`, `churn_60d_probability`, `churn_90d_probability`: Churn probabilities (0.0000 to 1.0000)
- `churn_30d_risk_category`, `churn_60d_risk_category`, `churn_90d_risk_category`: Risk categories (Low, Medium, High)
- Driver explanation columns for each horizon (top 5 features, values, SHAP values, impacts)
- Segment assignments (legacy 5-segment driver system)

**Data Source:** `outputs/predictions/churn_predictions_with_drivers_batch.csv`

---

### 2. `segments_table_schema.sql`
**Table:** `retainiq_suggested_segments`

Suggested customer segments for churn prevention campaigns, aggregated by segment and forecast window.

**Key Columns:**
- `segment_name`: Segment name (e.g., "Failed Payment Risk", "High Inactivity")
- `segment_id`: Segment identifier (e.g., "SEG001", "SEG002")
- `forecast_window`: Forecast horizon (30d, 60d, 90d)
- `target_customer_count`: Number of customers in segment
- `avg_churn_probability`: Average churn probability for segment (as percentage)
- `risk_level`: Risk category (Low, Medium, High)
- `priority_score`: Calculated priority (avg_churn_probability * target_customer_count)
- `rank`: Rank within forecast_window by priority_score
- `segment_attributes`: JSONB with segment criteria and features
- `top_churn_drivers`: JSONB array of top churn drivers

**Data Source:** `outputs/database_tables/segments_table.csv`

**Generation:** Run `python scripts/generate_segments_csv.py --prediction-csv <path>`

---

### 3. `forecast_table_schema.sql`
**Table:** `retainiq_metrics_snapshot`

Forecast metrics snapshot for churn prediction horizons, aggregated across all customers.

**Key Columns:**
- `forecast_window`: Forecast horizon (30d, 60d, 90d)
- `active_customers`: Number of active customers
- `at_risk_customers`: Number of customers with churn probability >= 50%
- `revenue_at_risk`: Total revenue at risk from at-risk customers
- `monthly_churn_rate`: Historical monthly churn rate (as percentage)
- `projected_churn_rate`: Projected churn rate based on predictions (as percentage)
- `projected_churn_mom_change`: Month-over-month change in projected churn rate
- `low_risk_count`, `medium_risk_count`, `high_risk_count`: Risk distribution counts
- `top_churn_drivers`: JSONB array of top churn drivers across all customers

**Data Source:** `outputs/database_tables/forecast_table.csv`

**Generation:** Run `python scripts/generate_forecast_csv.py --prediction-csv <path>`

---

### 4. `trend_table_schema.sql`
**Table:** `retainiq_monthly_trends`

Monthly churn rate trends over time.

**Key Columns:**
- `year`, `month`: Time dimension
- `monthly_churn_rate`: Monthly churn rate for this month/year (as percentage)
- `reduction_in_churn`: Reduction in churn rate due to interventions (as percentage)
- `avg_membership_len_impact`: Average membership length impact on churn (in days)

**Data Source:** `outputs/database_tables/trend_table.csv`

**Generation:** Run `python scripts/generate_trend_csv.py`

**Note:** Requires monthly churn rates to be calculated first via `python data_processing/monthly_churn.py`

---

## Usage

### Creating All Tables

To create all tables in PostgreSQL, run:

```bash
# Create churn predictions table
psql -d your_database -f schema/churn_predictions_schema.sql

# Create segments table
psql -d your_database -f schema/segments_table_schema.sql

# Create forecast table
psql -d your_database -f schema/forecast_table_schema.sql

# Create trend table
psql -d your_database -f schema/trend_table_schema.sql
```

### Importing Data

After creating tables, import CSV data:

```bash
# Import churn predictions
psql -d your_database -c "\COPY churn_predictions_with_drivers FROM 'outputs/predictions/churn_predictions_with_drivers_batch.csv' WITH CSV HEADER;"

# Import segments
psql -d your_database -c "\COPY retainiq_suggested_segments FROM 'outputs/database_tables/segments_table.csv' WITH CSV HEADER;"

# Import forecast
psql -d your_database -c "\COPY retainiq_metrics_snapshot FROM 'outputs/database_tables/forecast_table.csv' WITH CSV HEADER;"

# Import trends
psql -d your_database -c "\COPY retainiq_monthly_trends FROM 'outputs/database_tables/trend_table.csv' WITH CSV HEADER;"
```

### Generating All Database Tables

To generate all CSV files for database import:

```bash
python scripts/generate_all_database_csvs.py
```

This will:
1. Generate segments table CSV
2. Generate forecast table CSV
3. Calculate monthly churn rates (if needed)
4. Generate trend table CSV

All files will be saved to `outputs/database_tables/`.

---

## Table Relationships

```
churn_predictions_with_drivers (customer-level)
    ↓
retainiq_suggested_segments (segment-level aggregation)
    ↓
retainiq_metrics_snapshot (forecast-level aggregation)
    ↓
retainiq_monthly_trends (time-series trends)
```

---

## Notes

- All schemas use PostgreSQL-specific features (JSONB, BIGSERIAL, UUID, etc.)
- Indexes are included for common query patterns
- Constraints ensure data integrity (CHECK constraints, UNIQUE constraints)
- Comments document each column's purpose
- Timestamps use `TIMESTAMP` type (without timezone) - adjust if timezone support is needed

