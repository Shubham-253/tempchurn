# Code Assumptions & Formulas

**Version:** 2.0  
**Last Updated:** January 26, 2026

This document lists all critical assumptions, formulas, and business rules embedded in the codebase.

---

## Data Filtering Rules

### Rule 1: Active Recurring Members Only
**Location:** `data_processing/load_data.py`

**Assumption:**
```python
# Customer must have active recurring subscription
(is_recurring_washbook == 1) OR (recurring_plan_status_id == 1)
```

**Rationale:**
- Non-recurring customers don't have predictable churn
- Focus retention on subscription revenue
- Applies to BOTH training and prediction

**Impact:**
- Training set: ~12,101 customers (from ~19k total)
- Prediction set: ~19,541 customers
- Excludes: One-time customers, inactive subscriptions

---

### Rule 2: Active Washbook Accounts
**Location:** `data_processing/load_data.py`

**Assumption:**
```python
# Washbook account must be active
washbook_accounts.is_active == 1
```

**Rationale:**
- Inactive accounts can't churn (already churned)
- Focuses on current active base
- Aligns with business definition of churn

**Impact:**
- Filters from 71,827 → ~46,546 accounts
- Excludes dormant/closed accounts

---

### Rule 3: No Annual Plans
**Location:** `data_processing/load_data.py`

**Assumption:**
```python
# Exclude annual plan customers
annual_plan == 0
```

**Rationale:**
- Annual contracts have different churn dynamics
- Churn happens at renewal (predictable date)
- Monthly models not applicable

**Impact:**
- Filters ~163 customers from dataset
- Requires annual_plan column in source data

**Note:** If column missing, rule skipped with warning

---

## Churn Labeling Logic

### Predictive Labeling (v2)
**Location:** `data_processing/churn_labeling_v3.py`

**Definition of Churn:**
```python
# Customer churned if FUTURE activity drops to zero
churned = (future_visits == 0) AND (future_billing == 0) AND (NOT has_active_recurring)
```

**Windows:**
- 30-day: Check 30 days AFTER snapshot
- 60-day: Check 60 days AFTER snapshot
- 90-day: Check 90 days AFTER snapshot

**Formula:**
```python
churn_30d = (
    (visits_in_window[snapshot_date : snapshot_date+30] == 0) AND
    (billing_in_window[snapshot_date : snapshot_date+30] == 0) AND
    (recurring_plan_status_at_end != 1)
)
```

**Assumptions:**
1. **Zero activity = Churn:** No visits + no billing + inactive subscription
2. **Forward-looking:** Label based on FUTURE behavior (not current)
3. **Binary:** Customer either churned (1) or retained (0)

**Impact:**
- Training labels are FUTURE truth
- Requires data beyond snapshot date for labeling
- Test set uses 2025-12-31 snapshot (needs data through Apr 2026)

---

## Feature Engineering Assumptions

### Missing Values
**Location:** `data_processing/feature_engineering.py`

**Rule:** Missing values = 0

**Examples:**
- No visit history → visits_last_30d = 0
- No billing history → total_billing_amount = 0
- No payment history → failed_payment_ratio = 0

**Rationale:**
- XGBoost handles zeros well
- Zero = "no activity" (meaningful signal)
- Avoids imputation complexity

**Impact:**
- New customers have many zeros (expected)
- No separate "missing" category

---

### Date Calculations
**Location:** `data_processing/feature_engineering.py`

**Current Date Assumption:**
```python
current_date = snapshot_date  # Not system date!
```

**Examples:**
```python
days_since_last_visit = (snapshot_date - last_visit_date).days
days_until_next_bill = (next_bill_date - snapshot_date).days
```

**Rationale:**
- Reproducible (same features for same snapshot)
- Batch processing friendly
- No real-time requirement

**Impact:**
- Features are snapshot-specific
- Can regenerate past predictions exactly

---

### Composite Feature Scaling
**Location:** `data_processing/feature_engineering.py`

**engagement_score Formula:**
```python
# Normalized weighted sum
engagement_score = (
    0.5 × normalize(visits_last_30d) +
    0.3 × normalize(1 / days_since_last_visit + 1) +  # Inverted
    0.2 × normalize(visit_trend_ratio)
)
# Scaled to [0, 1]
```

**Assumption:** Equal importance to visits, recency, and trend

**visit_acceleration Formula:**
```python
visit_acceleration = (
    (visits_last_30d - visits_last_60d/2) / (visits_last_60d/2 + 1)
)
# Range: -1.0 to +1.0
```

**Assumption:** Linear acceleration calculation

**payment_streak Formula:**
```python
payment_streak = (
    days_since_last_successful_payment / (consecutive_failed_payments + 1)
)
```

**Assumption:** Inverted - higher is better (unlike other features)

---

## Model Training Assumptions

### Temporal Holdout Strategy
**Location:** `training/train_models.py`

**Assumption:** No data leakage across time

**Splits:**
```python
TRAIN: Data up to 2025-06-30
VAL:   Data up to 2025-09-30  
TEST:  Data up to 2025-12-31
```

**Labels:**
- TRAIN labels: events 30/60/90 days after 2025-06-30
- VAL labels: events 30/60/90 days after 2025-09-30
- TEST labels: events 30/60/90 days after 2025-12-31

**Impact:**
- Training never sees validation/test data
- Realistic temporal validation
- Requires data through Apr 2026 for labels

---

### Feature Standardization
**Location:** `training/train_models.py`

**Method:** StandardScaler (z-score normalization)

**Formula:**
```python
scaled_feature = (feature - mean) / std_dev
```

**Assumptions:**
1. Fit on TRAIN only
2. Transform train/val/test using same parameters
3. Features roughly normally distributed

**Impact:**
- Features on same scale (0 mean, 1 std)
- No train/test leakage
- Saved scaler used for predictions

---

### Class Imbalance Handling
**Location:** `training/train_models.py`

**Assumption:** Natural class distribution

**Approach:** No SMOTE, no undersampling

**Rationale:**
- XGBoost handles imbalance well with scale_pos_weight
- Natural distribution reflects reality
- Precision optimized for true positive rate

**Typical Distribution:**
- Churned: 1-5% of samples
- Retained: 95-99% of samples

---

## Prediction Assumptions

### At-Risk Threshold
**Location:** `scripts/generate_forecast_csv.py`

**Value:** 50% probability

```python
at_risk = (churn_probability >= 0.50)
```

**Rationale:**
- Industry standard
- Balanced actionability vs list size
- Medium + High risk combined

**Impact:**
- All "at-risk" metrics derived from this
- Campaign targeting threshold

---

### Risk Level Boundaries
**Location:** `scripts/generate_forecast_csv.py`

**Formula:**
```python
if prob < 0.50:
    risk_level = "Low"
elif prob < 0.70:
    risk_level = "Medium"
else:
    risk_level = "High"
```

**Assumptions:**
- 50-70% = Medium (actionable, not urgent)
- ≥70% = High (urgent intervention)
- <50% = Low (monitored only)

**Impact:**
- Risk tier assignment
- Campaign urgency levels

---

### Priority Score Calculation
**Location:** `scripts/generate_segments_csv.py`

**Formula:**
```python
priority_score = (avg_churn_probability / 100) × target_customer_count
```

**Assumption:** Optimize for total churners prevented

**Rationale:**
- Large medium-risk > small high-risk
- Business goal: minimize TOTAL churn
- Not just highest individual risk

**Example:**
```
1000 customers × 60% = 600 priority
100 customers × 90% = 90 priority
→ Focus on first group (600 > 90)
```

---

### Revenue at Risk Calculation
**Location:** `prediction/predict_batch.py`, `scripts/generate_forecast_csv.py`

**Formula:**
```python
revenue_at_risk = SUM(monthly_recurring_revenue WHERE churn_probability >= 0.50)
```

**Assumptions:**
1. Only at-risk customers contribute (not all revenue)
2. Monthly recurring value (not lifetime)
3. Current plan price (no future price changes)

**Impact:**
- Focuses on actionable revenue exposure
- Justifies retention investment

---

## Segmentation Assumptions

### Hierarchical Ordering
**Location:** `prediction/segment_assignment.py`

**Assumption:** Priority determines resolution

**Order:**
1. High Inactivity (most urgent)
2. Failed Payment Risk
3. Strong Visit Drop
4. Tenure Risk
5. Spend Drop

**Rationale:**
- Engagement issues trump payment issues
- Current behavior > lifecycle stage
- Most actionable first

**Impact:**
- Customer in multiple criteria → assigned to highest priority
- ~30-35% don't match any criteria

---

### Segment Mutually Exclusive
**Location:** `prediction/segment_assignment.py`

**Assumption:** One segment per customer

**Implementation:** First match wins (hierarchical)

**Rationale:**
- Clear campaign ownership
- No confusion about which intervention
- Simplifies measurement

**Impact:**
- Segment counts sum to LESS than total at-risk
- Some customers have mixed signals

---

## Monthly Churn Calculation

### Active at Month Start
**Location:** `data_processing/monthly_churn.py`

**Formula:**
```python
active_at_start = COUNT(
    customers with active recurring plan on first day of month
)
```

**Assumption:** Snapshot at month boundary

---

### Churned During Month
**Location:** `data_processing/monthly_churn.py`

**Formula:**
```python
churned = COUNT(
    customers active at start BUT inactive by month end
    AND (no visits in month) AND (no billing in month)
)
```

**Definition of Churn:** Lost all 3:
1. Active recurring status
2. Visit activity
3. Billing activity

---

### Monthly Churn Rate
**Formula:**
```python
monthly_churn_rate = (churned_count / active_at_start) × 100
```

**Assumptions:**
- Denominator = start of month (not average)
- Churned = lost during month (not cumulative)
- Excludes customers who joined during month

---

## SHAP Driver Extraction

### Top Driver Selection
**Location:** `prediction/explain_drivers.py`

**Formula:**
```python
top_5_drivers = sorted(abs(shap_values), descending=True)[:5]
```

**Assumptions:**
1. Absolute value (direction doesn't matter for ranking)
2. Top 5 sufficient for actionability
3. SHAP values represent feature contribution

**Impact:**
- Segments show aggregate top drivers
- Individual predictions have customer-specific drivers

---

### Driver Aggregation
**Location:** `scripts/generate_segments_csv.py`

**Formula:**
```python
# For each feature, count how many customers have it in top 5
driver_count = COUNT(customers WHERE feature in top_5_drivers)
```

**Assumption:** Frequency = importance for segment

**Impact:**
- Segment-level drivers show common patterns
- Not weighted by SHAP magnitude (just frequency)

---

## Data Quality Assumptions

### Customer ID Format
**Assumption:**
```python
customer_id = "site_id:device_id" (e.g., "622:1001")
```

**Impact:**
- Composite key, no parsing needed
- Unique across entire system

---

### Date Formats
**Assumption:** All dates in `YYYY-MM-DD` or `YYYY-MM-DD HH:MM:SS`

**Impact:**
- Consistent pandas parsing
- No timezone handling

---

### Required Columns
**Minimum for Training:**
- customer_id
- washbook_usage (visits)
- billing_history
- recurring_plans
- washbook_accounts
- customer (optional, derived if missing)

**Minimum for Prediction:**
- Same as training
- Data up to snapshot_date

---

## Limitations & Known Issues

### 1. No Real-Time Prediction
- **Assumption:** Batch processing only
- **Impact:** Daily/weekly refreshes, not live

### 2. No Multi-Site Support Yet
- **Assumption:** Single region/business
- **Impact:** top_sites aggregated, not site-specific models

### 3. Annual Plan Exclusion
- **Assumption:** Different churn mechanics
- **Impact:** Not covered by current models

### 4. No Cohort Analysis
- **Assumption:** All customers treated equally
- **Impact:** New vs old customers use same model

### 5. No External Factors
- **Assumption:** Churn driven by internal behavior only
- **Impact:** Seasonality, economy, competition not modeled

---

## Formula Reference Quick Lookup

| Metric | Formula | Location |
|--------|---------|----------|
| At-Risk | prob ≥ 0.50 | generate_forecast_csv.py |
| Priority | (prob/100) × count | generate_segments_csv.py |
| Churn Rate | churned / active_start × 100 | monthly_churn.py |
| Engagement Score | Weighted sum | feature_engineering.py |
| Risk Level | Threshold-based | generate_forecast_csv.py |
| Revenue Risk | SUM(MRR WHERE at-risk) | predict_batch.py |

---

**Document Version:** 1.0  
**Last Updated:** January 26, 2026
