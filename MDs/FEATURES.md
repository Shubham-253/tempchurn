# Feature Definitions

**Version:** 2.0 (42 Features)  
**Last Updated:** January 26, 2026

This document defines all 42 features used in the churn prediction models, organized by category.

---

## Payment Features (10)

### 1. days_since_last_successful_payment
- **Type:** Recency
- **Formula:** Current date - Last successful payment date
- **Description:** Days since customer's last successful payment (excluding failed payments)
- **Range:** 0 to thousands
- **Importance:** #1 feature (17.13% in 30d model)
- **Interpretation:** Higher = higher risk (payment disengagement)

### 2. days_since_last_billing
- **Type:** Recency
- **Formula:** Current date - Last billing event date
- **Description:** Days since last billing attempt (any status)
- **Range:** 0 to thousands
- **Importance:** #4 (6.42% in 30d model)
- **Interpretation:** Higher = less engaged with billing

### 3. failed_payment_ratio
- **Type:** Historical ratio
- **Formula:** Failed payments / Total payment attempts
- **Description:** Overall failure rate across all payment history
- **Range:** 0.0 to 1.0
- **Importance:** #10 (3.32% in 30d model)
- **Interpretation:** Higher = payment reliability issues

### 4. consecutive_failed_payments
- **Type:** Streak count
- **Formula:** Count of consecutive failed payments (no successful payment in between)
- **Description:** Current streak of uninterrupted payment failures
- **Range:** 0 to ~10+
- **Importance:** #8 (4.80% in 30d model)
- **Interpretation:** Higher = immediate payment crisis

### 5. recent_payment_failures_30d
- **Type:** Recent count
- **Formula:** Count of failed payments in last 30 days
- **Description:** Short-term payment failure indicator
- **Range:** 0 to ~10
- **Importance:** Moderate
- **Interpretation:** Captures recent payment degradation

### 6. card_issue_rate
- **Type:** Calculated ratio
- **Formula:** (Payment failures with status=2 or 4) / Total failures
- **Description:** Proportion of failures due to card issues vs other reasons
- **Range:** 0.0 to 1.0
- **Importance:** Low-Medium
- **Interpretation:** Higher = technical payment issues (fixable)

### 7. is_zombie_payer
- **Type:** Boolean flag
- **Formula:** Has failed payments but total_billing_amount > 0
- **Description:** Customer with payment failures but some billing history
- **Range:** 0 or 1
- **Importance:** Low
- **Interpretation:** 1 = mixed payment history

### 8. payment_streak (NEW v2.0)
- **Type:** Composite health score
- **Formula:** 
  ```python
  days_since_last_successful_payment / (consecutive_failed_payments + 1)
  Higher score = better payment health (inverted risk)
  ```
- **Description:** Payment reliability indicator combining recency and failures
- **Range:** 0 to thousands
- **Importance:** #5 in 30d model (6.01%)
- **Interpretation:** Higher = more reliable payer (inverted from other features)

### 9. historical_payment_issue_count
- **Type:** Historical count
- **Formula:** Count of all payment failures with status=2 (card issues)
- **Description:** Lifetime count of card-related payment failures
- **Range:** 0 to hundreds
- **Importance:** Low-Medium
- **Interpretation:** Higher = chronic card problems

### 10. has_payment_issue_status
- **Type:** Boolean flag
- **Formula:** Customer has status indicating payment issues (status=2 or 4)
- **Description:** Current account marked with payment problem
- **Range:** 0 or 1
- **Importance:** Low
- **Interpretation:** 1 = flagged for payment issues

---

## Engagement Features (10)

### 11. days_since_last_visit
- **Type** Recency
- **Formula:** Current date - Last visit date
- **Description:** Days since customer last visited/used service
- **Range:** 0 to thousands
- **Importance:** #2 (12.53% in 30d model)
- **Interpretation:** Higher = higher churn risk

### 12. visits_last_30d
- **Type:** Recent count
- **Formula:** Count of visits in last 30 days
- **Description:** Short-term engagement frequency
- **Range:** 0 to ~100+
- **Importance:** #6 (6.21% in 30d model)
- **Interpretation:** Lower = reduced engagement

### 13. visits_last_60d
- **Type:** Recent count
- **Formula:** Count of visits in last 60 days
- **Description:** Medium-term engagement frequency
- **Range:** 0 to ~200+
- **Importance:** Medium
- **Interpretation:** Trend comparison with 30d

### 14. visits_last_90d
- **Type:** Recent count
- **Formula:** Count of visits in last 90 days
- **Description:** Long-term engagement frequency
- **Range:** 0 to ~300+
- **Importance:** Medium
- **Interpretation:** Baseline engagement level

### 15. visit_trend_ratio
- **Type:** Calculated ratio
- **Formula:** visits_last_30d / (visits_last_90d / 3)
- **Description:** Recent vs baseline engagement trend
- **Range:** 0.0 to 5.0+
- **Importance:** Medium
- **Interpretation:** <1.0 = declining, >1.0 = increasing

### 16. visit_gap_days
- **Type:** Time difference
- **Formula:** Last visit date - Previous visit date
- **Description:** Days between two most recent visits
- **Range:** 0 to thousands
- **Importance:** Low-Medium
- **Interpretation:** Higher = sporadic usage pattern

### 17. recently_inactive_flag
- **Type:** Boolean flag
- **Formula:** days_since_last_visit > 30
- **Description:** Customer inactive for over a month
- **Range:** 0 or 1
- **Importance:** #7 (5.51% in 30d model)
- **Interpretation:** 1 = disengaged customer

### 18. engagement_score (NEW v2.0)
- **Type:** Composite score
- **Formula:**
  ```python
  normalized_score = weighted_sum of:
  - visits_last_30d (weight: 0.5)
  - days_since_last_visit (inverted, weight: 0.3)
  - visit_trend_ratio (weight: 0.2)
  Scaled to [0, 1]
  ```
- **Description:** Overall engagement health indicator
- **Range:** 0.0 to 1.0
- **Importance:** #3 in 60d model (6.17%), #8 in 30d (4.47%)
- **Interpretation:** Higher = better engagement

### 19. visit_acceleration (NEW v2.0)
- **Type:** Momentum indicator
- **Formula:**
  ```python
  (visits_last_30d - visits_last_60d/2) / (visits_last_60d/2 + 1)
  Measures rate of change in engagement
  ```
- **Description:** Engagement momentum (speeding up or slowing down)
- **Range:** -1.0 to +1.0
- **Importance:** #5 in 60d (7.18%), #6 in 30d (6.21%)
- **Interpretation:** Negative = decelerating (risk), Positive = accelerating

### 20. visit_consistency_score (NEW v2.0)
- **Type:** Variance measure
- **Formula:**
  ```python
  1 - (std_dev of weekly visits / mean weekly visits)
  Measures regularity of usage
  ```
- **Description:** How consistent customer's visit pattern is
- **Range:** 0.0 to 1.0
- **Importance:** Low (0.85%)
- **Interpretation:** Higher = more predictable usage

---

## Status & Lifecycle Features (8)

### 21. customer_tenure_days
- **Type:** Duration
- **Formula:** Current date - Customer created date
- **Description:** Days since customer account creation
- **Range:** 0 to thousands
- **Importance:** Low-Medium
- **Interpretation:** Very low or very high can indicate risk

### 22. new_customer_flag
- **Type:** Boolean flag
- **Formula:** customer_tenure_days <= 90
- **Description:** Customer in first 3 months
- **Range:** 0 or 1
- **Importance:** Low
- **Interpretation:** 1 = new, needs onboarding support

### 23. has_active_recurring_plan
- **Type:** Boolean flag
- **Formula:** recurring_plan_status_id == 1
- **Description:** Customer has currently active recurring subscription
- **Range:** 0 or 1
- **Importance:** Low (used for filtering)
- **Interpretation:** Should be 1 for all predictions (filter)

### 24. has_voluntary_churn_status
- **Type:** Boolean flag
- **Formula:** washbook_status_id == 7 (voluntary cancellation)
- **Description:** Account marked for voluntary cancellation
- **Range:** 0 or 1
- **Importance:** Low
- **Interpretation:** 1 = customer initiated cancellation

### 25. recurring_plan_status_id
- **Type:** Categorical
- **Formula:** Status code from recurring_plans table
- **Description:** Current subscription status (1=active, 2=paused, etc)
- **Range:** 1 to 7
- **Importance:** Low (used in segmentation)
- **Interpretation:** 1 = active (expected)

### 26. days_since_status_change (NEW v2.0)
- **Type:** Recency
- **Formula:** Current date - Last status change date
- **Description:** Days since account status last changed
- **Range:** 0 to thousands
- **Importance:** Low
- **Interpretation:** Very low = recent change (potential instability)

### 27. days_since_last_recurring
- **Type:** Recency
- **Formula:** Current date - Last recurring event date
- **Description:** Days since last recurring subscription activity
- **Range:** 0 to thousands
- **Importance:** Low-Medium
- **Interpretation:** Higher = subscription stagnation

### 28. days_until_next_bill
- **Type:** Forward-looking
- **Formula:** Next billing date - Current date
- **Description:** Days remaining until next scheduled bill
- **Range:** -30 to +90
- **Importance:** Low-Medium
- **Interpretation:** Negative = overdue, reveals billing cadence

---

## Monetary Features (6)

### 29. total_billing_amount
- **Type:** Cumulative sum
- **Formula:** Sum of all billing amounts (lifetime)
- **Description:** Total revenue generated by customer
- **Range:** $0 to thousands
- **Importance:** Low-Medium
- **Interpretation:** Higher = more valuable (but not directly predictive)

### 30. total_recurring_amount
- **Type:** Cumulative sum
- **Formula:** Sum of all recurring plan amounts (lifetime)
- **Description:** Total subscription revenue
- **Range:** $0 to thousands
- **Importance:** Low
- **Interpretation:** Context for customer value

### 31. billing_amount_trend
- **Type:** Calculated change
- **Formula:** (Recent 30d billing - Previous 30d billing) / Previous 30d
- **Description:** Trend in billing amounts
- **Range:** -1.0 to +5.0
- **Importance:** Low-Medium
- **Interpretation:** Negative = declining spend

### 32. high_value_flag
- **Type:** Boolean flag
- **Formula:** total_billing_amount > 75th percentile
- **Description:** Top 25% revenue generating customers
- **Range:** 0 or 1
- **Importance:** Low
- **Interpretation:** 1 = high-value customer (retention priority)

### 33. billing_change_status
- **Type:** Categorical
- **Formula:** 
  - 0 = No billing
  - 1 = Increasing
  - 2 = Stable
  - 3 = Decreasing
- **Description:** Billing trend classification
- **Range:** 0 to 3
- **Importance:** Low
- **Interpretation:** 3 = declining revenue signal

### 34. billing_to_plan_ratio (NEW v2.0)
- **Type:** Calculated ratio
- **Formula:** total_billing_amount / total_recurring_amount
- **Description:** Actual billing vs planned subscription ratio
- **Range:** 0.0 to 2.0+
- **Importance:** Low (1.12%)
- **Interpretation:** <1.0 = underbilling, >1.0 = upsells/extras

---

## Account Metadata Features (4)

### 35. num_washbook_accounts
- **Type:** Count
- **Formula:** Count of washbook accounts for this customer
- **Description:** Number of service accounts customer has
- **Range:** 1 to 5+
- **Importance:** Low
- **Interpretation:** <1 unusual, >1 may indicate business

### 36. has_ever_visited
- **Type:** Boolean flag
- **Formula:** Historical visit count > 0
- **Description:** Customer has at least one recorded visit
- **Range:** 0 or 1
- **Importance:** Low (data quality check)
- **Interpretation:** 0 = no usage history (unusual)

### 37. has_ever_billed
- **Type:** Boolean flag
- **Formula:** Historical billing count > 0
- **Description:** Customer has billing history
- **Range:** 0 or 1
- **Importance:** Low (data quality check)
- **Interpretation:** Should be 1 for active recurring

### 38. has_ever_recurring
- **Type:** Boolean flag
- **Formula:** Historical recurring count > 0
- **Description:** Customer has subscription history
- **Range:** 0 or 1
- **Importance:** Low (data quality check)
- **Interpretation:** Should be 1 (filter)

---

## Composite Risk Features (4)

### 39. billing_engagement_score (NEW v2.0)
- **Type:** Composite score
- **Formula:**
  ```python
  normalized_score = weighted_sum of:
  - days_since_last_billing (inverted, weight: 0.4)
  - failed_payment_ratio (inverted, weight: 0.3)
  - billing_to_plan_ratio (weight: 0.3)
  Scaled to [0, 1]
  ```
- **Description:** Overall billing relationship health
- **Range:** 0.0 to 1.0
- **Importance:** #10 in 30d (3.40%), #9 in 60d (3.07%)
- **Interpretation:** Higher = healthier billing relationship

### 40. voluntary_churn_risk (NEW v2.0)
- **Type:** Boolean combination
- **Formula:** has_voluntary_churn_status AND recently_inactive_flag
- **Description:** Customer flagged for voluntary exit AND inactive
- **Range:** 0 or 1
- **Importance:** Very low (0.00%)
- **Interpretation:** 1 = explicit + behavioral churn signal (rare)

### 41. critical_inactivity (NEW v2.0)
- **Type:** Boolean combination
- **Formula:** recently_inactive AND (failed_payment_ratio > 0.5) AND (visits_last_30d == 0)
- **Description:** Multiple critical warning signs simultaneously
- **Range:** 0 or 1
- **Importance:** Very low (0.00%)
- **Interpretation:** 1 = multiple failure modes (very rare)

### 42. accelerated_decline (NEW v2.0)
- **Type:** Boolean combination
- **Formula:** visit_acceleration < -0.3 AND has_active_recurring_plan
- **Description:** Rapid decline in engagement while still subscribed
- **Range:** 0 or 1
- **Importance:** Very low (0.00%)
- **Interpretation:** 1 = early warning of disengagement

---

## Feature Categories Summary

| Category | Count | Top Feature | Avg Importance |
|----------|-------|-------------|----------------|
| **Payment** | 10 | days_since_last_successful_payment (17.13%) | High |
| **Engagement** | 10 | days_since_last_visit (12.53%) | High |
| **Status/Lifecycle** | 8 | days_since_status_change | Low |
| **Monetary** | 6 | billing_amount_trend | Low-Medium |
| **Account Metadata** | 4 | num_washbook_accounts | Low |
| **Composite Risk** | 4 | billing_engagement_score (3.40%) | Low-Medium |

---

## V2.0 Feature Changes (Jan 2026)

### Removed (5 features)
- `recent_payment_failures_60d` - Redundant with 30d
- `recent_payment_failures_90d` - Redundant with 30d
- `has_multiple_washbooks` - Same as num_washbook_accounts > 1
- `items_last_30d/60d/90d` - Incorrect interpretation (not actual items)

### Added (10 features)
- `engagement_score` - Composite engagement health (#3 importance in 60d)
- `billing_engagement_score` - Composite billing health (#10 in 30d)
- `visit_acceleration` - Momentum indicator (#5 in 60d, #6 in 30d)
- `visit_consistency_score` - Usage regularity
- `payment_streak` - Payment reliability (#5 in 30d)
- `billing_to_plan_ratio` - Billing vs subscription ratio
- `days_since_status_change` - Status stability
- `voluntary_churn_risk` - Explicit churn signal (low use)
- `critical_inactivity` - Multiple risk flags (low use)
- `accelerated_decline` - Rapid disengagement (low use)

### Net Change
- **37 → 42 features** (+5 net)
- **New features contribute 25.49%** importance in 30d model
- **Feature quality improved** - removed redundant, added composite indicators

---

## Usage Notes

1. **Normalization:** All features standardized using StandardScaler before training
2. **Missing Values:** Set to 0 for features not computable (e.g., no billing history)
3. **Feature Engineering:** Computed at prediction time using `feature_engineering.py`
4. **Model Input:** Features must be in exact order as saved in `final_feature_names.pkl`
5. **SHAP Analysis:** Top features by importance shown in model training output

---

**Document Version:** 1.0  
**Last Updated:** January 26, 2026
