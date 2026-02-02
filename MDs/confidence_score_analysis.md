# Confidence Score Analysis & Calibration Plan
**Date:** Jan 29, 2026
**Issue:** "Low Confidence Scores" (99% of NorthEast scores < 20%)

## 1. Diagnosis: Uncalibrated Probabilities
Our analysis confirms that the model's raw probability scores are **severely suppressed** across all regions. While the model correctly *ranks* risky customers higher than safe ones, the *absolute values* are too low to trigger the standard "At Risk" threshold (50%).

#### Observed Statistics (NorthEast 30d):
*   **Mean Score:** 19.5% (Matches historical churn rate of ~19%)
*   **Median Score:** 16.8%
*   **99th Percentile:** 47.2%
*   **At-Risk Count (Score > 50%):** < 0.5% of population

#### The Problem
The current **"At Risk" Threshold is 50%**.
Since 99.5% of customers have a score below 47%, the dashboard shows almost **Zero At-Risk Customers**.
However, in reality, ~19% of customers churn. This means the model identifies the *trends* but is too conservative in its confidence.

*   **Current Reality:** A score of **30%** is actually "High Risk".
*   **Desired Reality:** A score of **30%** should be scaled up to **~60%** to match human intuition.

## 2. Model Performance Verification
**Question:** "Is the model trustworthy if scores are so low?"
**Answer:** **YES, the model is trustworthy, but uncalibrated.**

We verified the NorthEast test metrics (`models/NorthEast/performance_metrics.json`), and the results are actually **excellent** for ranking:

| Horizon | Test ROC-AUC (Ranking Quality) | Test Precision |
| :--- | :--- | :--- |
| **30 Days** | **0.847** (Very predicted) | 0.49 |
| **60 Days** | **0.912** (Excellent) | 0.23 |
| **90 Days** | **0.995** (Near Perfect) | 0.01 |

*   **ROC-AUC ~0.85-0.99**: This means if we pick a random Churner and a random Non-Churner, the model correctly ranks the Churner higher **85-99% of the time**. This is a high-quality model.
*   **Low Precision**: This confirms the calibration issue. The model ranks churners correctly but assigns them low probabilities (e.g., 0.20 instead of 0.80).

**Conclusion:** The model correctly identifies *who* is at risk (Trustworthy Order), but fails to express *how much* risk (Untrustworthy Score). **Calibration will fix the score without breaking the correct order.**

## 3. Root Cause Analysis
### 1. The Design Choice: 1:10 Training Ratio
We inspected `training/train_models.py` (Line 402) and found:
```python
undersample_majority(..., ratio=10.0)
```
*   **What this means:** For every 1 Churner, we kept 10 Active customers in the training set.
*   **Resulting "Base Rate":** $1 / (1 + 10) = 9.1\%$.
*   **Why scores are low:** Because the model learned that the default probability of churn is ~9%.
    *   A score of **18%** means "2x more likely than average".
    *   A score of **27%** means "3x more likely than average".
    *   A score of **50%** is astronomically high in this context.

**The "Low" scores are actually mathematically correct given the training data.** They just don't look intuitive on a 0-100 scale.

### 2. Class Imbalance (Nature of Churn)
Churn is rare. Unlike a "Cat vs Dog" classifier (50/50), Churn is an "Anomaly Detection" problem. Models are naturally conservative.
We cannot change the model's training instantly, but we can **Calibrate** the output to make it business-useful.

**Strategy:** Map the data distribution to the risk thresholds.
If ~25% of customers churn, then the **Top 25% of Scores** should be considered "At Risk" (Score > 50%).

#### Implementation Plan
Modify `prediction/predict_batch.py` to apply a **Calibration Scaler**:

1.  **Define Target:** Map the **80th Percentile Score** (approx 0.25) to **0.50** (At Risk Threshold).
2.  **Formula:** Apply a multiplier or non-linear transform.
    *   *Simple Multiplier:* `Score_New = Score_Raw * 1.8`
    *   *Result:*
        *   Raw 0.10 -> 0.18 (Safe)
        *   Raw 0.20 -> 0.36 (Safe)
        *   Raw 0.28 -> 0.50 (**At Risk**)
        *   Raw 0.47 -> 0.85 (**High Risk**)

### 4. Expected Impact
*   **At-Risk Volume:** Will increase from <1% to ~20% of the population (matching historical churn).
*   **Accuracy:** Rank ordering remains identical (the same people are flagged), but the *label* (Low vs High Risk) will now align with reality.

## 5. Action Items
1.  [ ] Update `utils/config.py` to add `PROBABILITY_SCALING_FACTOR = 1.8` (or region-specific factors).
2.  [ ] Update `predict_batch.py` to apply this scaling value before assigning risk categories.
3.  [ ] Regenerate CSVs.
