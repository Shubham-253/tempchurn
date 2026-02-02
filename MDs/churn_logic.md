# Monthly Churn Calculation Logic

**Last Updated:** Jan 29, 2026
**Script:** `data_processing/monthly_churn.py`
**Type:** Inactivity-Based Churn (Behavioral)

## 1. Core Concept
The system defines "Churn" based on **customer inactivity**. It answers the question: 
*"Of the customers who were active (visiting) at the start of the month, how many stopped visiting completely during this month?"*

*   **Churn Definition**: A customer is "Churned" if they were **Active at Start of Month** but **Inactive at End of Month**.
*   **"Active" Definition**: A customer is considered active on a specific date if they have had **at least 1 visit** (washbook redemption) in the last **60 days** (`CHURN_DEFINITION_DAYS`).

## 2. ROI & Business Logic
This behavioral metric detects customers who have effectively stopped using the service, even if they haven't formally cancelled their subscription yet ("Hidden Churn").

## 3. Data Sources & Exact Columns

### A. Visits Data (`data/raw/washbook_usage.parquet`)
Used to determine customer activity.
*   `customer_id`: Unique identifier.
*   `usage_timestamp` → Converted to `visit_timestamp`.
*   `region`: Used for region-specific churn calculation.
*   `washbook_redemption`: Filtered for values `< 0` (negative values indicate usage/redemption).

### B. Population Filters
We only calculate churn for **Active Recurring Customers**. This population is defined by intersecting two sources:

#### 1. Washbook Accounts (`data/raw/washbook_account.parquet`)
*   `customer_id`
*   `is_active`: Must be `1` (Active Washbook Only).
*   `annual_plan`: Must be `0` (Exclude annual plans).
*   `is_recurring_washbook`: Used as one method to identify recurring status.

#### 2. Recurring Plans (`data/raw/recurring_plans.parquet`)
*   `customer_id`
*   `annual_plan`: Must be `0`.
*   `washbook_recurring_status_id`: Must be `1` (Active) if available.

**Final Population Rule:**
> Customer must be in **Washbook Accounts** (Active=1) **AND** be identified as **Recurring** (via Plans file OR Account flag).

## 4. Step-by-Step Calculation Logic

For every month (e.g., "March 2024"):

### Step 1: Define Time Windows
*   **Month Start**: 2024-03-01
*   **Month End**: 2024-03-31
*   **Lookback Window**: 60 days (Configurable).

### Step 2: Identify "Active at Start" ($Active_{start}$)
*   Look at visits in the window: `[Month Start - 60 days]` to `[Month Start]`.
*   **Logic**: Did the customer visit in the 60 days *before* March 1st?
*   If YES -> Included in $Active_{start}$.

### Step 3: Identify "Active at End" ($Active_{end}$)
*   Look at visits in the window: `[Month Start]` to `[Month End]`.
*   **Logic**: Did the customer visit *at all* during March (Mar 1 - Mar 31)?
*   If YES -> Included in $Active_{end}$.

***Correction Note:** The script strictly checks for presence in the current month for "End Activity". If a customer visited 5 days before the month started but not *during* the month, they are technically "Inactive for this month's visit cycle", contributing to churn.*

### Step 4: Calculate Churn
*   **Churned Customers**: Any customer in $Active_{start}$ who is **NOT** in $Active_{end}$.
    $$ ChurnedSet = ActiveSet_{start} - ActiveSet_{end} $$
*   **Churn Rate**:
    $$ ChurnRate \% = \left( \frac{\text{Count}(ChurnedSet)}{\text{Count}(ActiveSet_{start})} \right) \times 100 $$

## 5. Region-Specific Logic
The script supports a `--region` argument (e.g., `SouthEast`).
1.  **Filter Usage**: `washbook_usage.parquet` is filtered where `region == 'SouthEast'`.
2.  **Calculate**: The entire logic above is applied *only* to the visits from that region.
3.  **Result**: Produces a regional churn rate (e.g., 27.68%) specific to that geography.

## 6. Output
*   **File**: `outputs/monthly_churn_output/monthly_churn_rates.csv`
*   **Columns**:
    *   `month`: YYYY-MM
    *   `active_at_start`: Count of active base.
    *   `churned_count`: Number of customers lost.
    *   `monthly_churn_rate`: The calculated percentage.
