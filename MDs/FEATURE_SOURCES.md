# Feature Source Mapping (Data Dictionary)

**Version:** 1.0 (Mapped to Codebase v2.0)
**Last Updated:** January 2026

This document maps the 42 features used in the churn prediction model to their exact raw data sources (tables and columns) and explains the calculation logic used in `data_processing/feature_engineering.py`.

---

## Data Source Definitions

The features are derived from the following raw data files (located in `data/raw/`):

1.  **Billing History** (`billing_history.parquet`)
    *   **Alias**: `billing`
    *   **Key Columns**: `customer_id`, `billing_timestamp`, `amount`, `washbook_billing_history_status_id`, `annual_plan`
    *   **Status Codes**: `1` = Approved (Successful)
2.  **Washbook Usage** (`washbook_usage.parquet`)
    *   **Alias**: `visits` (Derived)
    *   **Key Columns**: `customer_id`, `usage_timestamp`, `washbook_redemption`, `annual_plan`
    *   **Logic**: Visits are identifying by `washbook_redemption < 0` (Redemption Threshold)
3.  **Recurring Plans** (`recurring_plans.parquet`)
    *   **Alias**: `recurring`
    *   **Key Columns**: `customer_id`, `recurring_created_date`, `washbook_recurring_status_id`, `amount`, `annual_plan`
4.  **Washbook Accounts** (`washbook_account.parquet`)
    *   **Alias**: `accounts`
    *   **Key Columns**: `customer_id`, `created_date`, `is_active`, `annual_plan`
5.  **Customer Master** (`customer.parquet`)
    *   **Alias**: `customer`
    *   **Key Columns**: `customer_id`, `created_date`, `annual_plan`

**Global Filters Applied:**
*   `annual_plan == 0` (All tables)
*   `is_active == 1` (Washbook Accounts - for current predictions)
*   `washbook_recurring_status_id == 1` (Recurring Plans - for current predictions)

---

## 1. Payment Features (10)

| Feature Name | Source Table | Key Columns | Calculation Logic |
| :--- | :--- | :--- | :--- |
| **days_since_last_successful_payment** | `billing` | `billing_timestamp`, `washbook_billing_history_status_id` | `Snapshot Date - MAX(billing_timestamp)` where `status_id == 1` |
| **days_since_last_billing** | `billing` | `billing_timestamp` | `Snapshot Date - MAX(billing_timestamp)` (Any status) |
| **failed_payment_ratio** | `billing` | `washbook_billing_history_status_id` | `Count(status_id != 1) / Count(Total Transactions)` |
| **consecutive_failed_payments** | `billing` | `washbook_billing_history_status_id`, `billing_timestamp` | Count of most recent uninterrupted sequence of failures (`status_id != 1`) |
| **recent_payment_failures_30d** | `billing` | `billing_timestamp`, `washbook_billing_history_status_id` | Count of failures (`status_id != 1`) in `[Snapshot - 30d, Snapshot]` |
| **card_issue_rate** | `billing` | `washbook_billing_history_status_id` | `Count(status_id IN [3, 4]) / Count(Total Failures)` |
| **is_zombie_payer** | `billing`, `visits` | `visits.visit_timestamp`, `billing.status_id` | `1` IF `days_since_last_visit >= 180` AND `has_active_recurring_plan == 1` |
| **payment_streak** | `billing` | `washbook_billing_history_status_id`, `billing_timestamp` | Count of most recent uninterrupted sequence of *successful* payments (`status_id == 1`) |
| **historical_payment_issue_count** | `recurring` | `washbook_recurring_status_id` | Count of times customer had `recurring_status_id IN [2, 4]` (Payment Issues) in history |
| **has_payment_issue_status** | `recurring` | `washbook_recurring_status_id` | `1` IF *current* `recurring_status_id IN [2, 4]`, else `0` |

---

## 2. Engagement Features (10)

| Feature Name | Source Table | Key Columns | Calculation Logic |
| :--- | :--- | :--- | :--- |
| **days_since_last_visit** | `visits` | `visit_timestamp` | `Snapshot Date - MAX(visit_timestamp)` |
| **visits_last_30d** | `visits` | `visit_timestamp` | Count of visits in `[Snapshot - 30d, Snapshot]` |
| **visits_last_60d** | `visits` | `visit_timestamp` | Count of visits in `[Snapshot - 60d, Snapshot]` |
| **visits_last_90d** | `visits` | `visit_timestamp` | Count of visits in `[Snapshot - 90d, Snapshot]` |
| **visit_trend_ratio** | `visits` | `visit_timestamp` | `visits_last_30d / visits_last_60d` (Using 60d count) |
| **visit_gap_days** | `visits` | `visit_timestamp` | `Mean(Difference in days between consecutive visits)` |
| **recently_inactive_flag** | `visits` | `visit_timestamp` | `1` IF `days_since_last_visit > 30`, else `0` |
| **engagement_score** | `visits` | `visit_timestamp` | Composite: `0.4*Normalized(visits_30d) + 0.3*Inverse(Recency) + 0.3*Trend` |
| **visit_acceleration** | `visits` | `visit_timestamp` | `(visits_30d/30) - (visits_60d/60)` (Rate of change) |
| **visit_consistency_score** | `visits` | `visit_timestamp` | `1 / (1 + StdDev(Monthly Visit Counts))` |

---

## 3. Status & Lifecycle Features (8)

| Feature Name | Source Table | Key Columns | Calculation Logic |
| :--- | :--- | :--- | :--- |
| **customer_tenure_days** | `customer` | `created_date` | `Snapshot Date - customer.created_date` |
| **new_customer_flag** | `customer` | `created_date` | `1` IF `customer_tenure_days <= 90`, else `0` |
| **has_active_recurring_plan** | `recurring` | `washbook_recurring_status_id` | `1` IF *current* `recurring_status_id == 1`, else `0` |
| **has_voluntary_churn_status** | `recurring` | `washbook_recurring_status_id` | `1` IF *current* `recurring_status_id == 7`, else `0` |
| **recurring_plan_status_id** | `recurring` | `washbook_recurring_status_id` | Raw ID of current recurring plan status |
| **days_since_status_change** | `recurring` | `recurring_created_date` | `Snapshot Date - MAX(recurring_created_date)` |
| **days_since_last_recurring** | `recurring` | `recurring_created_date` | `Snapshot Date - MAX(recurring_created_date)` |
| **days_until_next_bill** | `billing` | `billing_timestamp` | `(Last Approved Bill Date + 30 days) - Snapshot Date` |

---

## 4. Monetary Features (6)

| Feature Name | Source Table | Key Columns | Calculation Logic |
| :--- | :--- | :--- | :--- |
| **total_billing_amount** | `billing` | `amount`, `status_id` | `Sum(amount)` where `status_id == 1` (Lifetime) |
| **total_recurring_amount** | `recurring` | `amount` | `amount` specific to the *latest* recurring plan |
| **billing_amount_trend** | `billing` | `amount`, `billing_timestamp` | `Mean(Bill 30d) / Mean(Bill 60d)` |
| **high_value_flag** | `billing` | `amount` | `1` IF `total_billing_amount > 75th Percentile`, else `0` |
| **billing_change_status** | `billing`, `recurring` | `amount` | `1`=Upgrade (`Bill > Plan & Incr`), `2`=Reduced (`Bill > Plan & Decr`), `3`=No Hist |
| **billing_to_plan_ratio** | `billing`, `recurring` | `amount` | `total_billing_amount / (tenure_months * recurring_plan_amount)` |

---

## 5. Account Metadata Features (4)

| Feature Name | Source Table | Key Columns | Calculation Logic |
| :--- | :--- | :--- | :--- |
| **num_washbook_accounts** | `accounts` | `washbook_account_id` | `Count(Distinct washbook_account_id)` per customer |
| **has_ever_visited** | `visits` | `visit_timestamp` | `1` IF `days_since_last_visit < 730` (2 years) |
| **has_ever_billed** | `billing` | `billing_timestamp` | `1` IF `days_since_last_billing < 730` (2 years) |
| **has_ever_recurring** | `recurring` | `recurring_created_date` | `1` IF `days_since_last_recurring < 730` (2 years) |

---

## 6. Composite Risk Features (4)

| Feature Name | Source Component | Logic |
| :--- | :--- | :--- |
| **billing_engagement_score** | `visits`, `billing` | Composite: `0.5*Inv(Bill Recency) + 0.3*(1-FailRate) + 0.2*Norm(TotalBill)` |
| **voluntary_churn_risk** | `recurring`, `visits` | `1` IF `status_id == 7` AND `days_since_last_visit > 60` |
| **critical_inactivity** | `visits`, `billing` | `1` IF `visit_days > 90` AND `bill_days > 60` AND `trend < 0.5` |
| **accelerated_decline** | `visits` | `1` IF `visit_acceleration < -0.1` AND `visit_days < 60` |
