# Documentation Index

**Churn Prediction System v2.0**  
**Last Updated:** January 26, 2026

Welcome to the comprehensive documentation for the churn prediction system. This folder contains all technical specifications, business logic, and analysis results.

---

## Documentation Files

### 1. [FEATURES.md](FEATURES.md)
**Purpose:** Complete feature definitions and specifications

**Contents:**
- All 42 features with formulas and descriptions
- Feature categories (Payment, Engagement, Status, Monetary, Composite)
- Importance rankings from model training
- Feature engineering logic
- V2.0 changes (removed 5, added 10)
- Usage notes and interpretations

**When to use:**
- Understanding what each feature represents
- Interpreting feature importance
- Adding new features
- Debugging feature calculations

---

### 2. [SEGMENTS.md](SEGMENTS.md)
**Purpose:** Customer segment definitions and targeting strategies

**Contents:**
- 5 segment definitions with assignment formulas
- Hierarchical priority ordering
- Feature mappings per segment
- Real results (Jan 23, 2026)
- Recommended retention actions
- Success metrics per segment

**When to use:**
- Planning retention campaigns
- Understanding segment logic
- Interpreting segment assignments
- Campaign prioritization

---

### 3. [DATABASE_KPIS.md](DATABASE_KPIS.md)
**Purpose:** Database table metrics and business KPIs

**Contents:**
- All metrics in 3 database tables
- Formula definitions and calculations
- Business importance explanations
- Cross-table consistency checks
- Usage by role (Executive, Retention, Finance, Operations)
- Query examples

**When to use:**
- Building dashboards
- Understanding metric definitions
- Database import validation
- Executive reporting

---

### 4. [ASSUMPTIONS.md](ASSUMPTIONS.md)
**Purpose:** Code assumptions, formulas, and business rules

**Contents:**
- Data filtering rules (3 critical rules)
- Churn labeling logic
- Feature engineering assumptions
- Model training strategy
- Prediction thresholds and formulas
- Known limitations

**When to use:**
- Understanding system behavior
- Modifying business logic
- Debugging unexpected results
- Technical audits

---

### 5. [RESULTS_ANALYSIS.md](RESULTS_ANALYSIS.md)
**Purpose:** Analysis of actual prediction results (Jan 23, 2026)

**Contents:**
- Executive summary with key metrics
- Customer base and risk distribution analysis
- Revenue impact assessment
- Segment breakdown with priorities
- Churn driver analysis
- Model performance evaluation
- Historical trends
- Recommended actions and success metrics

**When to use:**
- Understanding current state
- Business planning and strategy
- Campaign prioritization
- Executive presentations

---

## Quick Reference

### For Business Users

**"What's the current churn risk?"**
→ See [RESULTS_ANALYSIS.md](RESULTS_ANALYSIS.md) - Executive Summary

**"Which customers should we target?"**
→ See [SEGMENTS.md](SEGMENTS.md) - Segment priorities

**"What's causing churn?"**
→ See [RESULTS_ANALYSIS.md](RESULTS_ANALYSIS.md) Section 5 - Churn Drivers

**"How much revenue is at risk?"**
→ See [RESULTS_ANALYSIS.md](RESULTS_ANALYSIS.md) Section 3 - Revenue Impact

---

### For Technical Users

**"How is feature X calculated?"**
→ See [FEATURES.md](FEATURES.md) - Find feature by name

**"What's the formula for metric Y?"**
→ See [DATABASE_KPIS.md](DATABASE_KPIS.md) - Metric definitions

**"Why did customer get assigned to segment Z?"**
→ See [SEGMENTS.md](SEGMENTS.md) - Assignment formulas

**"What assumptions does the model make?"**
→ See [ASSUMPTIONS.md](ASSUMPTIONS.md) - All assumptions listed

**"How do I validate the data?"**
→ See [DATABASE_KPIS.md](DATABASE_KPIS.md) - Consistency checks

---

### For Data Scientists

**"What features matter most?"**
→ See [FEATURES.md](FEATURES.md) - Importance rankings

**"How is training/test split done?"**
→ See [ASSUMPTIONS.md](ASSUMPTIONS.md) - Temporal holdout strategy

**"What's the model performance?"**
→ See [RESULTS_ANALYSIS.md](RESULTS_ANALYSIS.md) Section 6 - Model Performance

**"How are composite features calculated?"**
→ See [FEATURES.md](FEATURES.md) - Composite Risk Features section

---

## System Overview Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    RAW DATA (6 CSVs)                        │
│  customer, washbook_usage, billing, recurring, ...          │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ├──> 3 FILTERING RULES
                     │    (active recurring only)
                     │
┌────────────────────▼────────────────────────────────────────┐
│               FEATURE ENGINEERING                           │
│  42 features: Payment, Engagement, Status, Monetary         │
└────────────────────┬────────────────────────────────────────┘
                     │
            ┌────────┴────────┐
            │                 │
┌───────────▼──────┐  ┌──────▼─────────────┐
│  MODEL TRAINING  │  │   BATCH PREDICTION │
│  XGBoost (3)     │  │   19,541 customers │
│  30d / 60d / 90d │  │   + SHAP drivers   │
└───────────┬──────┘  └──────┬─────────────┘
            │                 │
            │         ┌───────▼────────┐
            │         │  SEGMENTATION  │
            │         │  5 segments    │
            │         └───────┬────────┘
            │                 │
            │         ┌───────▼────────────────────────┐
            │         │   DATABASE CSV GENERATION      │
            │         │   • Segments Table (15 rows)   │
            │         │   • Forecast Table (3 rows)    │
            │         │   • Trend Table (49 rows)      │
            │         └────────────────────────────────┘
            │
            └──> Model files (.pkl)
                 Feature importance (.csv)
```

---

## Document Relationships

```
FEATURES.md
    ↓ (used to calculate)
SEGMENTS.md
    ↓ (creates)
DATABASE_KPIS.md
    ↓ (analyzed in)
RESULTS_ANALYSIS.md

ASSUMPTIONS.md → (governs all)
```

---

## Maintenance

### When to Update

**FEATURES.md:**
- Adding/removing features
- Changing feature calculations
- After model retraining (importance changes)

**SEGMENTS.md:**
- Modifying segment criteria
- Adding new segments
- After prediction runs (update stats)

**DATABASE_KPIS.md:**
- Changing metric definitions
- Adding new tables/columns
- Database schema updates

**ASSUMPTIONS.md:**
- Changing business rules
- Modifying thresholds
- System behavior changes

**RESULTS_ANALYSIS.md:**
- After each prediction run (monthly)
- When presenting to stakeholders
- Significant trend changes

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | Jan 26, 2026 | Initial documentation creation |

---

## Contact

For questions about:
- **Business logic:** See ASSUMPTIONS.md
- **Metrics:** See DATABASE_KPIS.md
- **Technical implementation:** See repository README.md
- **Current results:** See RESULTS_ANALYSIS.md

---

**Documentation Status:** ✅ Complete  
**Last Review:** January 26, 2026  
**Next Review:** February 2026 (after next prediction run)
