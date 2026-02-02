# Segment Definitions

**Version:** 2.0  
**Last Updated:** January 26, 2026

This document defines the 5 customer segments, their formulas, importance, and feature mappings.

---

## Overview

Customers are assigned to **one primary segment** based on hierarchical rules. Segments are designed to be **actionable** - each represents a distinct retention strategy.

**Segmentation Logic:**
- Rule-based (not clustering)
- Hierarchical priority (top segments checked first)
- Only **at-risk customers** (churn probability ≥ 50%) are segmented
- Mutually exclusive (one segment per customer)

---

## Segment 1: High Inactivity

### Definition
Customers who have stopped engaging with the service despite active subscription.

### Assignment Formula
```python
(days_since_last_visit > 30) AND 
(engagement_score < 0.3) AND
(churn_probability >= 0.50)
```

### Priority
**Rank 1** (checked first)

### Typical Profile
- **Days since last visit:** >30 days
- **Engagement score:** <0.3 (low)
- **Visit trend:** Declining or zero
- **Churn probability:** High (typically 60-70%)

### Key Features
Primary drivers (feature mapping):
- `days_since_last_visit` - Inactivity duration
- `recently_inactive_flag` - Binary inactive marker
- `engagement_score` - Overall engagement health
- `visit_gap_days` - Time between visits
- `visits_last_30d/60d/90d` - Usage frequency
- `visit_trend_ratio` - Engagement trajectory
- `visit_acceleration` - Engagement momentum
- `visit_consistency_score` - Usage regularity
- `has_ever_visited` - Data quality check
- `has_voluntary_churn_status` - Intentional cancellation flag

### Importance (Jan 23, 2026 Results)
- **Customer Count:** 2,632 (30d), 2,358 (60d), 1,931 (90d)
- **Avg Churn Probability:** 63.5% (30d)
- **Priority Score:** 1,670.78 (highest)
- **% of At-Risk:** 40.8% (largest segment)

### Recommended Actions
1. **Win-back campaigns** with re-engagement incentives
2. **Usage reminders** via email/SMS
3. **Special offers** to reignite interest
4. **Check service quality** - why did they stop?
5. **Proactive outreach** before complete disengagement

### Success Metrics
- Increase in visits_last_30d
- Decrease in days_since_last_visit
- Improvement in engagement_score

---

## Segment 2: Failed Payment Risk

### Definition
Customers experiencing payment failures and billing issues.

### Assignment Formula
```python
(
    (consecutive_failed_payments > 0) OR
    (failed_payment_ratio > 0.3) OR
    (days_since_last_successful_payment > 45)
) AND
(churn_probability >= 0.50)
```

### Priority
**Rank 2** (checked after High Inactivity)

### Typical Profile
- **Consecutive failures:** 1-3
- **Failed payment ratio:** >30%
- **Days since successful payment:** >45
- **Card issues:** Often present
- **Churn probability:** Medium-high (50-65%)

### Key Features
Primary drivers (feature mapping):
- `consecutive_failed_payments` - Current failure streak
- `failed_payment_ratio` - Historical failure rate
- `days_since_last_successful_payment` - Payment recency
- `recent_payment_failures_30d` - Short-term failures
- `card_issue_rate` - Technical vs intentional
- `payment_streak` - Payment reliability
- `days_since_last_billing` - Billing engagement
- `billing_engagement_score` - Overall billing health
- `has_payment_issue_status` - Account flagged
- `historical_payment_issue_count` - Chronic issues
- `is_zombie_payer` - Mixed payment history

###Importance (Jan 23, 2026 Results)
- **Customer Count:** 1,243 (30d), 1,170 (60d), 965 (90d)
- **Avg Churn Probability:** 52.8% (30d)
- **Priority Score:** 656.14 (second highest)
- **% of At-Risk:** 19.3%

### Recommended Actions
1. **Payment method update** campaigns
2. **Billing issue resolution** support
3. **Payment plan options** for temporary issues
4. **Card expiration** reminders
5. **Account reactivation** assistance

### Success Metrics
- Decrease in consecutive_failed_payments
- Improvement in failed_payment_ratio
- Successful payment within 7 days

---

## Segment 3: Strong Visit Drop

### Definition
Customers showing rapid decline in engagement while still active.

### Assignment Formula
```python
(visit_acceleration < -0.25) AND
(visit_trend_ratio < 0.7) AND
(churn_probability >= 0.50)
```

### Priority
**Rank 3** (after High Inactivity and Failed Payment)

### Typical Profile
- **Visit acceleration:** Negative (declining fast)
- **Visit trend ratio:** <0.7 (30% drop)
- **Current visits:** Decreasing month-over-month
- **Churn probability:** Medium-high (55-60%)

### Key Features
Primary drivers (feature mapping):
- `visit_acceleration` - Momentum indicator
- `visit_trend_ratio` - Engagement trend
- `visits_last_30d` vs `visits_last_60d/90d` - Decline rate
- `engagement_score` - Overall engagement
- `days_since_last_visit` - Recency
- `visit_consistency_score` - Pattern change

### Importance (Jan 23, 2026 Results)
- **Customer Count:** 344 (30d), 325 (60d), 291 (90d)
- **Avg Churn Probability:** 57.7% (30d)
- **Priority Score:** 198.34
- **% of At-Risk:** 5.3%

### Recommended Actions
1. **Re-engagement nudges** to reverse trend
2. **Value reminders** of service benefits
3. **Usage incentives** to boost visits
4. **Feedback surveys** to understand decline
5. **Service improvements** based on feedback

### Success Metrics
- Positive visit_acceleration
- Increase in visits_last_30d
- visit_trend_ratio > 1.0

---

## Segment 4: Tenure Risk

### Definition
New customers in early lifecycle (onboarding risk) or very long-tenure customers potentially outgrowing service.

### Assignment Formula
```python
(
    (customer_tenure_days < 90) OR
    (customer_tenure_days > 730)
) AND
(churn_probability >= 0.50)
```

### Priority
**Rank 4** (after engagement/payment segments)

### Typical Profile
- **Tenure:** <90 days (new) or >730 days (long-term)
- **New customers:** Onboarding challenges
- **Long-term:** Lifecycle changes, outgrowing service
- **Churn probability:** Medium (52-55%)

### Key Features
Primary drivers (feature mapping):
- `customer_tenure_days` - Account age
- `new_customer_flag` - Recent signup
- `days_since_status_change` - Recent changes
- `engagement_score` - Early engagement
- `visits_last_30d` - Usage establishment

### Importance (Jan 23, 2026 Results)
- **Customer Count:** 13 (30d), 0 (60d), 273 (90d)
- **Avg Churn Probability:** 54.0% (30d)
- **Priority Score:** 7.02
- **% of At-Risk:** 0.2% (30d), very low overall

### Recommended Actions
**For New Customers (<90 days):**
1. **Enhanced onboarding** with personal support
2. **Usage tutorials** and feature walkthroughs
3. **Early engagement** campaigns
4. **Quick wins** to demonstrate value

**For Long-Term (>730 days):**
1. **Loyalty rewards** and recognition
2. **Service upgrade** options
3. **Feedback surveys** on evolving needs
4. **Account refresh** consultation

### Success Metrics
- New: Increase visits_last_30d to baseline
- Long-term: Maintain engagement_score

---

## Segment 5: Spend Drop

### Definition
Customers showing declining spending patterns despite active subscription.

### Assignment Formula
```python
(billing_amount_trend < -0.3) AND
(billing_change_status == 3) AND  # Decreasing
(churn_probability >= 0.50)
```

### Priority
**Rank 5** (lowest priority - catch-all for billing issues)

### Typical Profile
- **Billing trend:** -30%+ decline
- **Spending:** Decreasing over time
- **Total billing:** Previously higher
- **Churn probability:** Medium (52-54%)

### Key Features
Primary drivers (feature mapping):
- `billing_amount_trend` - Revenue trajectory
- `billing_change_status` - Trend classification
- `total_billing_amount` - Lifetime value
- `billing_to_plan_ratio` - Actual vs planned
- `high_value_flag` - Priority indicator
- `billing_engagement_score` - Billing health

### Importance (Jan 23, 2026 Results)
- **Customer Count:** 2 (30d), 137 (60d), 11 (90d)
- **Avg Churn Probability:** 53.0% (30d)
- **Priority Score:** 1.06
- **% of At-Risk:** 0.03% (minimal)

### Recommended Actions
1. **Value demonstration** campaigns
2. **Upsell opportunities** to increase engagement
3. **Usage analysis** - are they getting value?
4. **Pricing review** - affordability issues?
5. **Service bundle** offers

### Success Metrics
- billing_amount_trend reversal (positive)
- Increase in total_billing_amount
- billing_to_plan_ratio improvement

---

## Segmentation Statistics (Jan 23, 2026)

### 30-Day Horizon

| Segment | Count | Avg Prob | Priority | % of At-Risk |
|---------|-------|----------|----------|--------------|
| High Inactivity | 2,632 | 63.5% | 1,670.78 | 40.8% |
| Failed Payment Risk | 1,243 | 52.8% | 656.14 | 19.3% |
| Strong Visit Drop | 344 | 57.7% | 198.34 | 5.3% |
| Tenure Risk | 13 | 54.0% | 7.02 | 0.2% |
| Spend Drop | 2 | 53.0% | 1.06 | 0.03% |
| **Not Segmented** | 2,213 | - | - | 34.3% |
| **Total At-Risk** | 6,447 | 46.6% | - | 100% |

**Note:** ~34% of at-risk customers don't match any segment criteria - still at-risk but mixed signals.

---

## Feature Mapping by Segment

### High Inactivity → Engagement Features
Maps to **10 features:**
1. days_since_last_visit (primary)
2. recently_inactive_flag
3. engagement_score
4. visit_gap_days
5. visits_last_30d/60d/90d
6. visit_trend_ratio
7. visit_acceleration
8. visit_consistency_score
9. has_ever_visited
10. has_voluntary_churn_status

### Failed Payment Risk → Payment Features
Maps to **9 features:**
1. consecutive_failed_payments (primary)
2. failed_payment_ratio
3. days_since_last_successful_payment
4. recent_payment_failures_30d
5. card_issue_rate
6. payment_streak
7. billing_engagement_score
8. has_payment_issue_status
9. historical_payment_issue_count

### Strong Visit Drop → Momentum Features
Maps to **6 features:**
1. visit_acceleration (primary)
2. visit_trend_ratio
3. visits_last_30d/60d/90d (comparison)
4. engagement_score
5. days_since_last_visit
6. visit_consistency_score

### Tenure Risk → Lifecycle Features
Maps to **5 features:**
1. customer_tenure_days (primary)
2. new_customer_flag
3. days_since_status_change
4. engagement_score
5. visits_last_30d

### Spend Drop → Monetary Features
Maps to **6 features:**
1. billing_amount_trend (primary)
2. billing_change_status
3. total_billing_amount
4. billing_to_plan_ratio
5. high_value_flag
6. billing_engagement_score

---

## Segment Assignment Logic

### Hierarchical Order
```
1. Check High Inactivity (most urgent)
   ↓ if no match
2. Check Failed Payment Risk (payment issues)
   ↓ if no match
3. Check Strong Visit Drop (declining engagement)
   ↓ if no match
4. Check Tenure Risk (lifecycle)
   ↓ if no match
5. Check Spend Drop (monetary decline)
   ↓ if no match
6. No segment assigned (mixed/weak signals)
```

### Implementation
- Located in: `prediction/segment_assignment.py`
- Applied during prediction step
- Stored in: `top_segment_id_30d/60d/90d` columns

---

## Usage Notes

1. **Mutually Exclusive:** One customer = one segment (highest priority match)
2. **At-Risk Only:** Segmentation applied only to customers with prob ≥ 50%
3. **Multiple Horizons:** Same customer may have different segments across 30d/60d/90d
4. **Not All Segmented:** ~30-35% of at-risk customers don't match segment criteria
5. **Action-Oriented:** Each segment maps to specific retention strategy

---

**Document Version:** 1.0  
**Last Updated:** January 26, 2026
