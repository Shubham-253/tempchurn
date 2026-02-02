"""
Centralized Configuration
========================

Shared configuration for all modules including paths, constants, and mappings.
"""

import os

# ============================================================================
# PATHS
# ============================================================================

# Get workspace root (parent of utils/)
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Data directories
DATA_DIR = os.path.join(WORKSPACE_ROOT, 'data')
DATA_RAW_DIR = os.path.join(DATA_DIR, 'raw')  # Legacy data directory
DATA_UPDATED_RAW_DIR = os.path.join(DATA_DIR, 'raw')  # All data now in raw/ folder (Jan 2026)
DATA_PROCESSED_DIR = os.path.join(DATA_DIR, 'processed')

# Model directories
MODELS_DIR = os.path.join(WORKSPACE_ROOT, 'models')
MODELS_30D_DIR = os.path.join(MODELS_DIR, '30d')
MODELS_60D_DIR = os.path.join(MODELS_DIR, '60d')
MODELS_90D_DIR = os.path.join(MODELS_DIR, '90d')

# Output directories
OUTPUTS_DIR = os.path.join(WORKSPACE_ROOT, 'outputs')
OUTPUTS_PREDICTIONS_DIR = os.path.join(OUTPUTS_DIR, 'predictions')
OUTPUTS_DASHBOARD_DIR = os.path.join(OUTPUTS_DIR, 'dashboard')
OUTPUTS_DATABASE_TABLES_DIR = os.path.join(OUTPUTS_DIR, 'database_tables')

# Customer file (NEW: customer_id is already composite key format like "622:1001")
# No need to parse or create customer_unique_id - customer_id IS the unique identifier
# Updated Jan 2026: Using Parquet format for space optimization
CUSTOMER_FILE = os.path.join(DATA_UPDATED_RAW_DIR, 'customer.parquet')
if not os.path.exists(CUSTOMER_FILE):
    # Fallback to old CSV format if parquet doesn't exist
    CUSTOMER_FILE = os.path.join(DATA_RAW_DIR, 'customer.csv')
if not os.path.exists(CUSTOMER_FILE):
    CUSTOMER_FILE = None

# ============================================================================
# MODEL CONFIGURATION
# ============================================================================

# Model file names
MODEL_30D_FILE = 'final_model_30d.pkl'
MODEL_60D_FILE = 'final_model_60d.pkl'
MODEL_90D_FILE = 'final_model_90d.pkl'
FEATURE_NAMES_FILE = 'final_feature_names.pkl'
FEATURE_SCALER_FILE = 'feature_scaler.pkl'

# Model paths (saved in horizon-specific folders)
MODEL_30D_PATH = os.path.join(MODELS_30D_DIR, MODEL_30D_FILE)
MODEL_60D_PATH = os.path.join(MODELS_60D_DIR, MODEL_60D_FILE)
MODEL_90D_PATH = os.path.join(MODELS_90D_DIR, MODEL_90D_FILE)
FEATURE_NAMES_PATH = os.path.join(MODELS_DIR, FEATURE_NAMES_FILE)  # Shared across horizons
FEATURE_SCALER_PATH = os.path.join(MODELS_DIR, FEATURE_SCALER_FILE)  # Shared across horizons

# ============================================================================
# REGION CONFIGURATION (Added Jan 2026)
# ============================================================================

# Available regions (detected from data)
# Available regions (detected from data)
AVAILABLE_REGIONS = ['SouthEast', 'West', 'NorthEast']


# Region ID Mapping (verified from data)
REGION_IDS = {
    'SouthEast': 'd19f7f33-63a5-41b1-85a8-67b618aa3a93',
    'West': '9375baf9-f596-455d-b845-b9125a8f8e01',
    'NorthEast': 'ca47fcbd-855a-4a0f-b49c-720b6f51cd97'
}

# Region-specific model directories
def get_region_model_dir(region_name, horizon):
    """Get model directory for specific region and horizon."""
    if region_name is None:
        # Default: use root models directory for all-regions combined
        if horizon == 30:
            return MODELS_30D_DIR
        elif horizon == 60:
            return MODELS_60D_DIR
        elif horizon == 90:
            return MODELS_90D_DIR
        else:
            return MODELS_DIR
    else:
        # Region-specific folder
        base_dir = os.path.join(MODELS_DIR, region_name, f'{horizon}d')
        os.makedirs(base_dir, exist_ok=True)
        return base_dir

def get_region_output_dir(region_name):
    """Get output directory for specific region."""
    if region_name is None:
        return OUTPUTS_PREDICTIONS_DIR
    else:
        base_dir = os.path.join(OUTPUTS_PREDICTIONS_DIR, region_name)
        os.makedirs(base_dir, exist_ok=True)
        return base_dir
        
def get_database_output_dir(region_name=None):
    """Get database output directory, optionally for a specific region."""
    if region_name:
        # Create a subfolder for the region
        base_dir = os.path.join(OUTPUTS_DATABASE_TABLES_DIR, region_name)
    else:
        # Default (root database_tables folder)
        base_dir = OUTPUTS_DATABASE_TABLES_DIR
        
    os.makedirs(base_dir, exist_ok=True)
    return base_dir

# ============================================================================
# PREDICTION CONFIGURATION
# ============================================================================

# Default driver computation settings
DEFAULT_DRIVER_THRESHOLD = 0.5  # Compute drivers for customers with prob >= this
DEFAULT_TOP_N_DRIVERS = 5  # Number of top drivers to include
DEFAULT_COMPUTE_FOR_ALL = False  # If True, compute for all customers (slower)

# Risk category thresholds
# Risk thresholds (Updated per user request)
AT_RISK_THRESHOLD = 0.50         # 50% - Medium + High risk
LOW_RISK_THRESHOLD = 0.50        # < 50% = Low
MEDIUM_RISK_THRESHOLD = 0.70     # < 70% = Medium (so 50-70 is Medium)
HIGH_RISK_THRESHOLD = 1.0        # >= 70% is High (check logic in scripts)

# ============================================================================
# SEGMENT ASSIGNMENT THRESHOLDS (Rule-Based)
# ============================================================================

# Segment assignment thresholds (for rule-based hierarchical assignment)
SEGMENT_ASSIGNMENT_THRESHOLDS = {
    'high_inactivity_days': 60,  # days_since_last_visit >= 60 for High Inactivity
    'visit_drop_ratio': 0.7,  # visit_trend_ratio < 0.7 for Strong Visit Drop
    'visit_drop_max_days': 60,  # days_since_last_visit < 60 for Strong Visit Drop
    'spend_drop_trend': -0.3,  # billing_amount_trend < -0.3 for Spend Drop
    'spend_drop_min_items': 1,  # items_last_30d >= 1 for Spend Drop
    'tenure_risk_days': 90,  # customer_tenure_days < 90 for Tenure Risk
    'billing_cycle_length': 30,  # Default billing cycle length (days) for payment risk check
}

# ============================================================================
# SEGMENT CONFIGURATION (Behavior & Value Based)
# ============================================================================

# New behavior-based segments (replacing old driver-based segments)
# These segments are mutually exclusive and assigned in priority order

# Segment IDs mapping
SEGMENT_IDS = {
    'High-Value Champions': 'SEG001',
    'High-Value At-Risk': 'SEG002',
    'Active Payment Issues': 'SEG003',
    'Medium-Value At-Risk': 'SEG004',
    'Declining Engagement': 'SEG005',
    'Active Declining': 'SEG006',
    'Low-Value At-Risk': 'SEG007',
    'New & Growing': 'SEG008',
    'Zombie Payers': 'SEG009'
}

# ============================================================================
# LEGACY 5-SEGMENT DRIVER SYSTEM (Feature-Based)
# ============================================================================

# Legacy 5-segment driver system IDs (used in prediction outputs)
# Updated Jan 2026 - More business-friendly naming
LEGACY_SEGMENT_IDS = {
    'Billing Issue Risk': 'SEG001',  # Was: Failed Payment Risk
    'Low Engagement': 'SEG002',  # Was: High Inactivity
    'Visit Decline Trend': 'SEG003',  # Was: Strong Visit Drop
    'Decreasing Wallet Share': 'SEG004',  # Was: Spend Drop
    'Early Usage Risk': 'SEG005'  # Was: Tenure Risk
}

# Reverse mapping: segment ID -> segment name
LEGACY_SEGMENT_ID_TO_NAME = {v: k for k, v in LEGACY_SEGMENT_IDS.items()}

# Segment descriptions
SEGMENT_DESCRIPTIONS = {
    'High-Value Champions': 'Top 25% value customers with low churn risk, active and stable behavior - retention/reward programs',
    'High-Value At-Risk': 'Top 25% value customers with high churn risk in actionable inactivity window (30-180 days) - premium save campaigns',
    'Active Payment Issues': 'Customers with recent payment failures/declines but still somewhat active (<90 days) - payment resolution',
    'Medium-Value At-Risk': 'Mid-value customers (50-75th percentile) with high/medium churn risk in 30-180 day inactivity window - re-engagement campaigns',
    'Declining Engagement': 'Medium value customers with declining visits/trends, 30-180 days inactive - win-back campaigns',
    'Active Declining': 'Recently active customers (<30 days) with declining trends - early intervention to prevent churn',
    'Low-Value At-Risk': 'Low-value customers (bottom 25%) with high churn risk in 30-180 day inactivity window - low-cost automated outreach',
    'New & Growing': 'New customers (tenure <90 days) showing good engagement - onboarding/nurture campaigns',
    'Zombie Payers': '180+ days inactive but still paying (active recurring plan) - low-cost win-back or exclude from campaigns'
}

# Segment assignment priority (order matters - applied top to bottom for mutual exclusivity)
SEGMENT_PRIORITY = [
    'Zombie Payers',           # Highest priority - special case
    'High-Value Champions',    # High value, low risk
    'Active Payment Issues',    # Payment problems, still active
    'High-Value At-Risk',      # High value, high risk
    'New & Growing',           # New customers, good engagement
    'Active Declining',        # Recently active, bad trends
    'Medium-Value At-Risk',    # Mid value, at risk
    'Declining Engagement',    # Declining patterns
    'Low-Value At-Risk'        # Low value, high risk - catch-all
]

# Segment assignment criteria and campaign metadata (for segment_attributes)
SEGMENT_ASSIGNMENT_CRITERIA = {
    'High-Value Champions': {
        'assignment_criteria': {
            'value_tier': 'High (top 25%)',
            'churn_threshold': '< 33%',
            'activity_requirement': 'Active (visits_last_90d > median)',
            'stability_requirement': 'Stable (visit_trend_ratio 0.8-1.2)',
            'value_threshold': '≥ 50th percentile total_purchase_amount'
        },
        'campaign_metadata': {
            'recommended_action': 'Retention/reward programs',
            'priority': 'MEDIUM',
            'communication_type': 'Email, SMS, Push',
            'campaign_focus': 'Loyalty rewards, exclusive offers'
        }
    },
    'High-Value At-Risk': {
        'assignment_criteria': {
            'value_tier': 'High (top 25%)',
            'churn_threshold': '≥ 66%',
            'inactivity_range': '30-180 days',
            'exclusions': ['zombie_payers']
        },
        'campaign_metadata': {
            'recommended_action': 'Premium save campaigns',
            'priority': 'HIGH',
            'communication_type': 'Personal calls, exclusive offers',
            'campaign_focus': 'High-touch intervention, win-back offers'
        }
    },
    'Active Payment Issues': {
        'assignment_criteria': {
            'payment_issues': 'Recent failures/declines (failed_payment_ratio > 0 OR recent_payment_failures_30d > 0 OR recent_declines_30d > 0 OR consecutive_failed_payments > 0)',
            'activity_requirement': 'Still active (<90 days since last visit)'
        },
        'campaign_metadata': {
            'recommended_action': 'Payment resolution',
            'priority': 'HIGH',
            'communication_type': 'Email, SMS, Phone',
            'campaign_focus': 'Update payment method, resolve billing issues'
        }
    },
    'Medium-Value At-Risk': {
        'assignment_criteria': {
            'value_tier': 'Medium (50-75th percentile)',
            'churn_threshold': '≥ 50%',
            'inactivity_range': '30-180 days'
        },
        'campaign_metadata': {
            'recommended_action': 'Re-engagement campaigns',
            'priority': 'MEDIUM',
            'communication_type': 'Email, SMS',
            'campaign_focus': 'Discount offers, re-engagement incentives'
        }
    },
    'Declining Engagement': {
        'assignment_criteria': {
            'value_tier': 'Medium (25-75th percentile)',
            'trend_requirement': 'Declining (visit_trend_ratio < 0.8 OR purchase_trend_ratio < 0.8)',
            'inactivity_range': '30-180 days'
        },
        'campaign_metadata': {
            'recommended_action': 'Win-back campaigns',
            'priority': 'MEDIUM',
            'communication_type': 'Email, SMS',
            'campaign_focus': 'Discounts, win-back offers, re-engagement'
        }
    },
    'Active Declining': {
        'assignment_criteria': {
            'activity_requirement': 'Recently active (<30 days since last visit)',
            'trend_requirement': 'Declining (visit_trend_ratio < 0.7 OR purchase_trend_ratio < 0.7)',
            'churn_threshold': '≥ 50%'
        },
        'campaign_metadata': {
            'recommended_action': 'Early intervention',
            'priority': 'MEDIUM',
            'communication_type': 'Email, SMS, Push',
            'campaign_focus': 'Prevent churn before inactivity, engagement boosters'
        }
    },
    'Low-Value At-Risk': {
        'assignment_criteria': {
            'value_tier': 'Low (bottom 25%)',
            'churn_threshold': '≥ 66%',
            'inactivity_range': '30-180 days'
        },
        'campaign_metadata': {
            'recommended_action': 'Low-cost automated outreach',
            'priority': 'LOW',
            'communication_type': 'Email, SMS (automated)',
            'campaign_focus': 'Automated win-back, low-cost offers'
        }
    },
    'New & Growing': {
        'assignment_criteria': {
            'tenure_requirement': '< 90 days',
            'engagement_requirement': 'Good engagement (visits_last_90d > 0, visit_trend_ratio ≥ 0.8)'
        },
        'campaign_metadata': {
            'recommended_action': 'Onboarding/nurture campaigns',
            'priority': 'MEDIUM',
            'communication_type': 'Email, SMS',
            'campaign_focus': 'Onboarding, education, engagement building'
        }
    },
    'Zombie Payers': {
        'assignment_criteria': {
            'inactivity_requirement': '180+ days inactive',
            'payment_status': 'Still paying (has_active_recurring_plan = 1)'
        },
        'campaign_metadata': {
            'recommended_action': 'Low-cost win-back OR exclude from campaigns',
            'priority': 'LOW',
            'communication_type': 'Email (low-cost) OR None',
            'campaign_focus': 'They are paying but not using service - low priority'
        }
    }
}

# ============================================================================
# BEHAVIOR SEGMENT MAPPING (New - Behavior & Value Based)
# ============================================================================

# ============================================================================
# TRAINING CONFIGURATION
# ============================================================================

RANDOM_STATE = 42

# Temporal split strategy (aligned with 2025 data availability)
TRAIN_SNAPSHOT = '2025-03-31'  # Train on data up to Mar 2025
VAL_SNAPSHOT = '2025-06-30'    # Validate on data up to Jun 2025
TEST_SNAPSHOT = '2025-09-12'   # Test on data up to Sep 12 2025

# ============================================================================
# DATA FILES (Updated Jan 2026)
# ============================================================================

# NEW DATA STRUCTURE:
# - customer_id is already composite key (e.g., "622:1001") - no parsing needed
# - All files have 'annual_plan' column for filtering
# - Visits derived from washbook_usage where washbook_redemption < 0
# - Focus: Active washbook + currently recurring customers only

# Raw data file names (Updated_raw folder - Jan 2026)
# Updated to Parquet format for space optimization
CUSTOMER_FILE_NAME = 'customer.parquet'
WASHBOOK_USAGE_FILE = 'washbook_usage.parquet'
BILLING_HISTORY_FILE = 'billing_history.parquet'
RECURRING_PLANS_FILE = 'recurring_plans.parquet'
WASHBOOK_ACCOUNTS_FILE = 'washbook_account.parquet'

# Data file paths (use Updated_raw directory)
WASHBOOK_USAGE_PATH = os.path.join(DATA_UPDATED_RAW_DIR, WASHBOOK_USAGE_FILE)
BILLING_HISTORY_PATH = os.path.join(DATA_UPDATED_RAW_DIR, BILLING_HISTORY_FILE)
RECURRING_PLANS_PATH = os.path.join(DATA_UPDATED_RAW_DIR, RECURRING_PLANS_FILE)
WASHBOOK_ACCOUNTS_PATH = os.path.join(DATA_UPDATED_RAW_DIR, WASHBOOK_ACCOUNTS_FILE)

# NOTE: No separate visits.csv or items.csv - visits derived from washbook_usage redemptions

# Monthly churn data
# Stored under outputs/monthly_churn_output/monthly_churn_rates.csv (see data_processing/monthly_churn.py)
MONTHLY_CHURN_RATES_FILE = 'monthly_churn_rates.csv'
MONTHLY_CHURN_RATES_DIR = os.path.join(OUTPUTS_DIR, 'monthly_churn_output')
MONTHLY_CHURN_RATES_PATH = os.path.join(MONTHLY_CHURN_RATES_DIR, MONTHLY_CHURN_RATES_FILE)

# ============================================================================
# FILTERING CONFIGURATION (New Data Structure)
# ============================================================================

# Customer eligibility filters
EXCLUDE_ANNUAL_PLANS = True  # Exclude customers with annual_plan != 0
ACTIVE_WASHBOOK_ONLY = True  # Only include customers with active washbook (is_active = 1)
ACTIVE_RECURRING_ONLY = True  # Only include customers with active recurring plan (washbook_recurring_status_id = 1)

# Visit definition: Washbook redemptions (washbook_redemption < 0)
# Redemptions are negative values indicating customer used their washbook balance
# Redemptions are negative values indicating customer used their washbook balance
VISIT_REDEMPTION_THRESHOLD = 0  # Include only redemptions (< 0)

# Activity History (Added Jan 2026 for snapshot reconstruction)
WASHBOOK_RECURRING_ACTIVITY_HISTORY_FILE = 'washbook_recurring_activity_history.parquet'
WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH = os.path.join(DATA_UPDATED_RAW_DIR, WASHBOOK_RECURRING_ACTIVITY_HISTORY_FILE)

