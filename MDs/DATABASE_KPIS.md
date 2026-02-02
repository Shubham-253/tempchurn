# Database KPIs & Metrics

**Version:** 2.0  
**Last Updated:** January 26, 2026

This document defines all KPIs in the database tables, their formulas, business importance, and usage.

---

## Table 1: Segments Table (`retainiq_suggested_segments`)

**Purpose:** Campaign targeting groups for retention strategies  
**Granularity:** 15 rows per snapshot (5 segments × 3 horizons)

### KPIs

#### 1. target_customer_count
- **Formula:** `COUNT(customers WHERE segment_id = X AND churn_prob >= 0.5)`
- **Description:** Number of at-risk customers in this segment
- **Range:** 0 to thousands
- **Why Important:** Campaign size - determines resource allocation
- **Usage:** Define email list size, budget requirements

#### 2. avg_churn_probability
- **Formula:** `AVG(churn_probability WHERE segment_id = X)`
- **Description:** Average churn risk within segment (percentage)
- **Range:** 50.0% to 100.0%
- **Why Important:** Urgency indicator - higher = more urgent intervention
- **Usage:** Prioritize campaigns, set intervention intensity

#### 3. priority_score
- **Formula:**
  ```python
  (avg_churn_probability / 100) × target_customer_count
  ```
- **Description:** Expected number of churners in segment
- **Range:** 0 to thousands
- **Why Important:** **PRIMARY RANKING METRIC** - combines size and risk
- **Usage:** 
  - Sort segments by priority (highest first)
  - Allocate retention budget
  - Measure expected impact

**Example:**
```
Segment A: 1,000 customers × 60% prob = 600 priority
Segment B: 100 customers × 90% prob = 90 priority
→ Prioritize Segment A (more total churners expected)
```

#### 4. risk_level
- **Formula:**
  ```python
  if avg_churn_probability < 50%: "Low"
  elif avg_churn_probability < 70%: "Medium"
  else: "High"
  ```
- **Description:** Categorical risk classification
- **Why Important:** Simple visual indicator for dashboards
- **Usage:** Color coding in UI, filtering

#### 5. segment_attributes (JSONB)
- **Formula:** JSON object with segment metadata
- **Structure:**
  ```json
  {
    "formula": "days_since_last_visit > 30 AND engagement_score < 0.3",
    "features": ["days_since_last_visit", "engagement_score", ...]
  }
  ```
- **Why Important:** Traceability - understand what defines segment
- **Usage:** Technical reference, debugging, audit trail

#### 6. top_churn_drivers (JSONB)
- **Formula:** Top 5 SHAP features aggregated across segment
- **Structure:**
  ```json
  [
    {"driver": "days_since_last_visit", "count": 2543, "avg_impact": 0.23},
    {"driver": "days_since_last_billing", "count": 2401, "avg_impact": 0.18}
  ]
  ```
- **Why Important:** Actionable insights - what's causing churn in this segment
- **Usage:** 
  - Campaign copywriting
  - Personalization tactics
  - Root cause analysis

#### 7. rank
- **Formula:** `ROW_NUMBER() OVER (PARTITION BY forecast_window ORDER BY priority_score DESC)`
- **Description:** Ranking within horizon (1 to 5)
- **Range:** 1 to 5
- **Why Important:** Quick sorting for dashboards
- **Usage:** Display top 3 segments, visual prioritization

---

## Table 2: Forecast Table (`retainiq_metrics_snapshot`)

**Purpose:** Executive dashboard KPIs for high-level reporting  
**Granularity:** 3 rows per snapshot (one per horizon)

### KPIs

#### 1. active_customers
- **Formula:** `COUNT(customers WHERE has_active_recurring_plan = 1)`
- **Description:** Total customer base size
- **Range:** Thousands to tens of thousands
- **Why Important:** **BASE METRIC** - context for all other metrics
- **Usage:** 
  - Calculate percentages
  - Track customer base growth
  - Revenue forecasting base

#### 2. at_risk_customers
- **Formula:** `COUNT(customers WHERE churn_probability >= 0.50)`
- **Description:** Customers likely to churn in forecast window
- **Range:** Hundreds to thousands
- **Why Important:** **INTERVENTION TARGET SIZE** - how many need retention
- **Usage:**
  - Campaign budget calculation
  - Resource allocation
  - Success metric tracking

#### 3. projected_churn_rate
- **Formula:**
  ```python
  (at_risk_customers / active_customers) × 100
  ```
- **Description:** Percentage of base expected to churn
- **Range:** 0% to 100%
- **Why Important:** **PRIMARY HEALTH METRIC** - single number health indicator
- **Usage:**
  - Executive reporting
  - Goal setting (reduce by X%)
  - Trend monitoring

**Benchmark Interpretation:**
- <15%: Healthy
- 15-25%: Moderate concern
- 25-35%: High concern
- >35%: Critical (urgent action)

#### 4. revenue_at_risk
- **Formula:**
  ```python
  SUM(monthly_recurring_revenue WHERE churn_probability >= 0.50)
  ```
- **Description:** Monthly revenue from at-risk customers
- **Range:** Thousands to millions
- **Why Important:** **ROI JUSTIFICATION** - financial impact of churn
- **Usage:**
  - Budget allocation (spend up to X% of revenue at risk)
  - Board reporting
  - Campaign ROI calculation

**Example ROI:**
```
Revenue at risk: $250,000/month
Campaign cost: $10,000
Retention improvement: 10%
Saved revenue: $25,000/month = 2.5x ROI
```

#### 5. low_risk_count / medium_risk_count / high_risk_count
- **Formulas:**
  - Low: `COUNT WHERE prob < 0.50`
  - Medium: `COUNT WHERE 0.50 <= prob < 0.70`
  - High: `COUNT WHERE prob >= 0.70`
- **Description:** Risk distribution across customer base
- **Why Important:** Understand risk composition
- **Usage:**
  - Segment campaigns by urgency
  - Resource allocation by risk tier
  - Monitor risk distribution shifts

**Example Distribution (Healthy):**
- Low: 70% (monitored)
- Medium: 25% (targeted campaigns)
- High: 5% (urgent intervention)

#### 6. monthly_churn_rate
- **Formula:** Actual historical churn from `trend_table`
- **Description:** Real churn that occurred in most recent month
- **Range:** 0% to 30%+
- **Why Important:** **BASELINE COMPARISON** - reality check vs predictions
- **Usage:**
  - Compare projected vs actual
  - Model calibration
  - Trend analysis

#### 7. projected_churn_mom_change
- **Formula:**
  ```python
  (current_projected_churn_rate - previous_month_projected_rate) / previous_month_projected_rate × 100
  ```
- **Description:** Month-over-month change in churn forecast
- **Range:** -100% to +100%
- **Why Important:** Trend indicator - improving or worsening?
- **Usage:**
  - Alert on sudden increases
  - Measure intervention effectiveness
  - Board reporting on progress

#### 8. top_sites (JSONB)
- **Formula:** Top 5 sites ranked by at-risk customer count
- **Structure:**
  ```json
  [
    {"site_id": "SITE_001", "site_name": "Main Location", 
     "at_risk_count": 450, "at_risk_pct": 35.2%},
    {...}
  ]
  ```
- **Why Important:** Geographic/location-specific insights
- **Usage:**
  - Site-level retention focus
  - Regional manager accountability
  - Location-specific campaigns

---

## Table 3: Trend Table (`retainiq_monthly_trends`)

**Purpose:** Historical churn analysis and benchmarking  
**Granularity:** 1 row per month (49 months: Jan 2022 - Jan 2026)

### KPIs

#### 1. monthly_churn_rate
- **Formula:**
  ```python
  churned_this_month / active_at_month_start × 100
  ```
- **Description:** Actual historical churn percentage
- **Range:** 0% to 30%+
- **Why Important:** **TRUTH METRIC** - what actually happened
- **Usage:**
  - Validate predictions
  - Identify seasonal patterns
  - Set realistic goals

**Historical Pattern (2022-2026):**
- Average: 9.40%
- Min: 0% (Jan 2022, startup)
- Max: 26.85% (Jan 2026, concerning spike)
- Typical range: 7-14%

#### 2. reduction_in_churn
- **Formula:** Future use - impact of retention interventions
- **Description:** Percentage point reduction from campaigns
- **Current Value:** NULL (not yet implemented)
- **Why Important:** Measure retention ROI
- **Usage (Future):**
  - Before/after campaign comparison
  - A/B test results
  - Total program impact

#### 3. avg_membership_len_impact
- **Formula:**
  ```python
  AVG(membership_days WHERE churned) - AVG(membership_days WHERE retained)
  ```
- **Description:** Membership length difference (churned vs retained)
- **Current Value:** NULL (needs recurring_modified_date)
- **Why Important:** Identify high-risk lifecycle stages
- **Usage (Future):**
  - Lifecycle stage analysis
  - Onboarding effectiveness
  - Long-term retention patterns

---

## Cross-Table KPI Relationships

### Consistency Checks

#### Check 1: Active Customers Match
```sql
-- Should match across tables
SELECT 
    f.active_customers as forecast,
    COUNT(DISTINCT p.customer_id) as predictions
FROM retainiq_metrics_snapshot f
JOIN predictions p ON f.snapshot_timestamp = p.snapshot_timestamp
WHERE f.forecast_window = '30d';
```
**Expected:** forecast = predictions

#### Check 2: At-Risk Sum vs Segments
```sql
-- Forecast at-risk >= Segment sum (segments don't cover all at-risk)
SELECT
    f.at_risk_customers as total_at_risk,
    SUM(s.target_customer_count) as segmented
FROM retainiq_metrics_snapshot f
LEFT JOIN retainiq_suggested_segments s 
    ON f.snapshot_timestamp = s.snapshot_timestamp 
    AND f.forecast_window = s.forecast_window
WHERE f.forecast_window = '30d';
```
**Expected:** total_at_risk > segmented (30-35% not segmented)

#### Check 3: Risk Distribution Sums
```sql
-- Risk counts should sum to active customers
SELECT
    active_customers,
    low_risk_count + medium_risk_count + high_risk_count as risk_sum
FROM retainiq_metrics_snapshot
WHERE forecast_window = '30d';
```
**Expected:** active_customers = risk_sum

---

## KPI Usage by Role

### Executive Team
**Primary KPIs:**
1. projected_churn_rate - Health indicator
2. revenue_at_risk - Financial impact
3. monthly_churn_rate - Historical performance
4. projected_churn_mom_change - Trend direction

**Dashboard:** Line chart of projected vs actual churn over time

### Retention Team
**Primary KPIs:**
1. priority_score - Segment ranking
2. target_customer_count - Campaign size
3. top_churn_drivers - Action insights
4. avg_churn_probability - Urgency

**Dashboard:** Segment cards sorted by priority with top drivers

### Finance Team
**Primary KPIs:**
1. revenue_at_risk - Budget justification
2. active_customers - Revenue base
3. at_risk_customers × avg_revenue - Loss exposure
4. reduction_in_churn (future) - ROI measurement

**Dashboard:** Revenue risk trends, intervention ROI

### Operations Team
**Primary KPIs:**
1. top_sites - Location performance
2. monthly_churn_rate by site - Site ranking
3. at_risk_count by site - Resource allocation
4. segment distribution by site - Local campaigns

**Dashboard:** Site-level scorecards

---

## Critical Business Rules

### 1. At-Risk Threshold
**Value:** 50% probability  
**Rationale:** Balance between actionable list size and precision  
**Impact:** Determines all "at-risk" metrics

### 2. Risk Level Boundaries
- Low: < 50%
- Medium: 50-69.99%
- High: ≥ 70%
**Rationale:** Industry standard, actionable tiers

### 3. Priority Score Formula
**Why (probability × count) not just probability?**
- Optimizes for total churners prevented
- Large medium-risk group > small high-risk group
- Aligns with business goal: minimize total churn

**Example:**
- Segment A: 100 customers × 90% = 90 expected churners
- Segment B: 1000 customers × 60% = 600 expected churners
- **Prioritize B** (saves 600 vs 90)

### 4. Revenue at Risk Calculation
**Only includes at-risk customers** (prob ≥ 50%)  
**Not total revenue** - that's active_customers × avg_revenue  
**Rationale:** Focuses on actionable financial exposure

---

## Metric Evolution (Jan 23, 2026 Snapshot)

### Key Findings

**Churn Rate Alert:**
- Historical average: 9.40%
- Jan 2026 actual: 26.85%
- **+17.45 percentage points** (185% increase)
- **Interpretation:** Significant spike - requires investigation

**At-Risk Population:**
- 30d: 6,447 (33.0% of base)
- 60d: 5,755 (29.5% of base)
- 90d: 5,206 (26.6% of base)
- **Interpretation:** Elevated risk across all horizons

**Revenue Exposure:**
- 30d revenue at risk: $230,606
- Total base MRR: $728,878
- **31.6% of revenue at risk**
- **Interpretation:** High financial exposure

**Segment Concentration:**
- High Inactivity: 40.8% of at-risk
- Failed Payment: 19.3% of at-risk
- **Top 2 segments = 60.1%** of problem
- **Interpretation:** Focus retention on these two

---

## Dashboard Query Examples

### Executive Summary
```sql
SELECT
    forecast_window,
    active_customers,
    at_risk_customers,
    projected_churn_rate,
    revenue_at_risk,
    medium_risk_count + high_risk_count as action_needed
FROM retainiq_metrics_snapshot
WHERE snapshot_timestamp = (SELECT MAX(snapshot_timestamp) FROM retainiq_metrics_snapshot)
ORDER BY CASE forecast_window WHEN '30d' THEN 1 WHEN '60d' THEN 2 ELSE 3 END;
```

### Top Priority Campaigns
```sql
SELECT
    segment_name,
    target_customer_count,
    ROUND(avg_churn_probability, 1) as avg_prob_pct,
    ROUND(priority_score, 0) as priority,
    why_suggested,
    suggested_campaign_name
FROM retainiq_suggested_segments
WHERE snapshot_timestamp = (SELECT MAX(snapshot_timestamp) FROM retainiq_suggested_segments)
AND forecast_window = '30d'
ORDER BY priority_score DESC
LIMIT 5;
```

### Churn Trend (Last 12 Months)
```sql
SELECT
    year,
    month,
    ROUND(monthly_churn_rate, 2) as churn_pct
FROM retainiq_monthly_trends
WHERE snapshot_timestamp = (SELECT MAX(snapshot_timestamp) FROM retainiq_monthly_trends)
ORDER BY year DESC, month DESC
LIMIT 12;
```

---

**Document Version:** 1.0  
**Last Updated:** January 26, 2026
