"""
Data Loading Utilities (Updated Jan 2026)
==========================================

Functions to load data from Updated_raw folder with new structure:
- customer_id is already composite key (e.g., "622:1001") - no parsing needed
- Filter out annual plan customers
- Derive visits from washbook redemptions
- Focus on active washbook + currently recurring customers

🚨 CRITICAL DATA RULES (MANDATORY):
====================================
Rule 1: Recurring Member = (is_recurring_washbook=1) OR (in recurring_plans with status=1)
        → washbook_usage MUST be joined to washbook_account via washbook_account_unique_id
        
Rule 2: Active Washbook = is_active=1 in washbook_account
        → Get status from washbook_account table
        
Rule 3: Exclude Annual Plans = annual_plan=0 in ALL tables
        → Filter applied to all 5 data tables

See CRITICAL_DATA_RULES.md for full details.
"""

import pandas as pd
import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import (
    DATA_UPDATED_RAW_DIR, CUSTOMER_FILE,
    WASHBOOK_USAGE_PATH, BILLING_HISTORY_PATH, 
    RECURRING_PLANS_PATH, WASHBOOK_ACCOUNTS_PATH,
    WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH,  # Added Jan 2026
    EXCLUDE_ANNUAL_PLANS, ACTIVE_WASHBOOK_ONLY, ACTIVE_RECURRING_ONLY,
    VISIT_REDEMPTION_THRESHOLD
)



def load_data(verbose=True, apply_filters=True, region=None, optimize_memory=True, require_active=True):
    """
    Load all necessary data from Updated_raw folder (Jan 2026 data).
    
    Updated Jan 2026:
    - Loads washbook_recurring_activity_history for snapshot reconstruction
    - Supports 'require_active=False' to load all history (for training)
    - optimize_memory now handles the new activity file
    
    Args:
        verbose: Whether to print progress messages
        apply_filters: Whether to apply ANY filters (if False, overrides require_active)
        region: Optional region name to filter data
        optimize_memory: If True, loads only columns required for feature engineering
        require_active: If True (default), filters to currently active recurring + washbook (Rules 1 & 2).
                        Set to False for historical training to allow custom snapshot filtering.
    
    Returns:
        visits, washbook_usage, billing, recurring, washbook_accounts, customer, activity_history
    """
    if verbose:
        print("\n" + "=" * 80)
        print("LOADING DATA FILES (Updated Jan 2026 - Parquet Format)")
        print("=" * 80)
        if not require_active:
            print("MODE: Historical Data Load (require_active=False)")
            print("      Skipping 'Current Active' filters to allow snapshot reconstruction.")
    
    # REQUIRED COLUMNS FOR FEATURE ENGINEERING
    # These are the ONLY columns needed. All others can be dropped to save memory.
    REQUIRED_COLS = {
        'billing': [
            'customer_id', 'billing_timestamp', 'amount', 'annual_plan',
            'washbook_billing_history_status_id', 'washbook_billing_history_type_id',
            'washbook_billing_history_type'
        ],
        'visits': [ # Derived from washbook_usage, so this is just for reference or if loading raw visits
            'customer_id', 'visit_timestamp'
        ],
        'recurring': [
            'customer_id', 'washbook_recurring_status_id', 'amount', 
            'recurring_created_date', 'annual_plan', 'next_bill_date'
        ],
        'washbook_accounts': [
            'customer_id', 'is_active', 'created_date', 
            'washbook_account_unique_id', 'annual_plan', 'washbook_account_id',
            'is_recurring_washbook'
        ],
        'washbook_usage': [
            'washbook_account_unique_id', 'usage_timestamp', 'usage_site_id', 
            'washbook_redemption', 'annual_plan', 'washbook_usage_id',
            'customer_id' # Explicitly keep customer_id if present
        ],
        'customer': [
            'customer_id', 'created_date', 'annual_plan',
            'customer_site_id', 'site_name', 'region' # Needed for region filtering
        ],
        'activity_history': [
            'customer_id', 'activity_timestamp', 'new_washbook_recurring_status_id',
            'old_washbook_recurring_status_id', 'annual_plan'
        ]
    }
    
    # Validation logic ...
    if verbose:
        print("Note: customer_id is composite key (e.g., '622:1001') - no parsing needed")
        if region:
            print(f"🌍 Region filter: {region}")
        else:
            print(f"🌍 Loading all regions")
    
    # VALIDATION: Check for required annual_plan column if filtering is enabled
    # This must be done before loading data to fail fast
    if apply_filters and EXCLUDE_ANNUAL_PLANS:
        if verbose:
            print("\n  Validating annual_plan column exists in required tables...")
        
        # Required files MUST have annual_plan column
        required_tables = {
            'washbook_accounts': WASHBOOK_ACCOUNTS_PATH,
            'washbook_usage': WASHBOOK_USAGE_PATH,
            'billing': BILLING_HISTORY_PATH,
            'recurring': RECURRING_PLANS_PATH,
        }
        
        # Optional: Check activity history if it exists
        if os.path.exists(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH):
             pass # activity history checks happen on load
        
        # Optional files - just warn if missing annual_plan
        optional_tables = {}
        if CUSTOMER_FILE and os.path.exists(CUSTOMER_FILE):
            optional_tables['customer'] = CUSTOMER_FILE
        
        missing_required = []
        missing_optional = []
        
        # Check required tables
        for table_name, file_path in required_tables.items():
            if file_path and os.path.exists(file_path):
                # Try parquet first, fallback to CSV
                if file_path.endswith('.parquet'):
                    sample_df = pd.read_parquet(file_path)
                else:
                    sample_df = pd.read_csv(file_path, nrows=1)
                if 'annual_plan' not in sample_df.columns:
                    missing_required.append(table_name)
            else:
                missing_required.append(f"{table_name} (FILE_NOT_FOUND)")
        
        # Check optional tables (just warn)
        for table_name, file_path in optional_tables.items():
            if file_path and os.path.exists(file_path):
                # Try parquet first, fallback to CSV
                if file_path.endswith('.parquet'):
                    sample_df = pd.read_parquet(file_path)
                else:
                    sample_df = pd.read_csv(file_path, nrows=1)
                if 'annual_plan' not in sample_df.columns:
                    missing_optional.append(table_name)
        
        # Fail if required files missing annual_plan
        if missing_required:
            error_msg = (
                f"\n⚠️  ERROR: annual_plan column missing or file not found for REQUIRED tables: {missing_required}\n"
                f"Cannot apply Rule 3 (exclude annual plan members).\n"
                f"Either:\n"
                f"  1. Add annual_plan column to these tables, OR\n"
                f"  2. Ensure data files exist in {DATA_UPDATED_RAW_DIR}, OR\n"
                f"  3. Set EXCLUDE_ANNUAL_PLANS=False in config.py"
            )
            raise ValueError(error_msg)
        
        # Just warn if optional files missing annual_plan
        if missing_optional and verbose:
            print(f"    ⚠️  Warning: annual_plan column missing in optional tables: {missing_optional}")
            print(f"    These tables will be created from transactional data (filtering will be applied later)")
        
        if verbose:
            print(f"    ✓ annual_plan column validated in all required tables")
    
    # Load washbook accounts FIRST (needed for joining)
    if verbose:
        print("\n  Loading washbook accounts...")
    # Try parquet first, fallback to CSV
    if WASHBOOK_ACCOUNTS_PATH.endswith('.parquet'):
        washbook_accounts = pd.read_parquet(WASHBOOK_ACCOUNTS_PATH)
    else:
        washbook_accounts = pd.read_csv(WASHBOOK_ACCOUNTS_PATH, low_memory=False)
    
    # OPTIMIZATION: Filter columns immediately to save memory
    if optimize_memory and 'washbook_accounts' in REQUIRED_COLS:
        cols_to_keep = [c for c in REQUIRED_COLS['washbook_accounts'] if c in washbook_accounts.columns]
        if verbose:
            print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(washbook_accounts.columns)} cols in washbook_accounts")
        washbook_accounts = washbook_accounts[cols_to_keep]
    if 'washbook_created_date' in washbook_accounts.columns:
        washbook_accounts['washbook_created_date'] = pd.to_datetime(washbook_accounts['washbook_created_date'])
    
    # Filter annual plans from washbook accounts
    if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in washbook_accounts.columns:
        before_count = len(washbook_accounts)
        washbook_accounts = washbook_accounts[washbook_accounts['annual_plan'] == 0].copy()
    if verbose:
            print(f"    Filtered out annual plans: {before_count:,} → {len(washbook_accounts):,} records")
    
    if verbose:
        print(f"    ✓ Washbook accounts: {len(washbook_accounts):,} records")
        if 'is_active' in washbook_accounts.columns:
            active_count = (washbook_accounts['is_active'] == 1).sum()
            print(f"      Active washbook accounts: {active_count:,}")
        if 'is_recurring_washbook' in washbook_accounts.columns:
            recurring_wb_count = (washbook_accounts['is_recurring_washbook'] == 1).sum()
            print(f"      Recurring washbook accounts: {recurring_wb_count:,}")
    
    # Load washbook usage (contains both visits and washbook data)
    if verbose:
        print("\n  Loading washbook usage...")
    # Try parquet first, fallback to CSV
    if WASHBOOK_USAGE_PATH.endswith('.parquet'):
        washbook_usage = pd.read_parquet(WASHBOOK_USAGE_PATH)
    else:
        washbook_usage = pd.read_csv(WASHBOOK_USAGE_PATH, low_memory=False)

    # OPTIMIZATION: Filter columns immediately to save memory
    if optimize_memory and 'washbook_usage' in REQUIRED_COLS:
        cols_to_keep = [c for c in REQUIRED_COLS['washbook_usage'] if c in washbook_usage.columns]
        if verbose:
            print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(washbook_usage.columns)} cols in washbook_usage")
        washbook_usage = washbook_usage[cols_to_keep]
    washbook_usage['usage_timestamp'] = pd.to_datetime(washbook_usage['usage_timestamp'])
    
    # 🚨 CRITICAL: Join washbook_usage to washbook_account (Rule 1 requirement)
    if verbose:
        print("\n  🚨 JOINING washbook_usage to washbook_account (via washbook_account_unique_id)...")
    
    if 'washbook_account_unique_id' in washbook_usage.columns and 'washbook_account_unique_id' in washbook_accounts.columns:
        before_join = len(washbook_usage)
        # Join to get is_recurring_washbook and is_active status
        washbook_usage = washbook_usage.merge(
            washbook_accounts[['washbook_account_unique_id', 'is_recurring_washbook', 'is_active', 'customer_id']],
            on='washbook_account_unique_id',
            how='inner',
            suffixes=('', '_from_account')
        )
        after_join = len(washbook_usage)
        if verbose:
            print(f"    Joined: {before_join:,} → {after_join:,} records")
            if before_join != after_join:
                print(f"    ⚠️ Lost {before_join - after_join:,} records (orphan usage without matching account)")
    else:
        if verbose:
            print("    ⚠️ Warning: Could not join - washbook_account_unique_id not found in one or both tables")
    
    # Filter annual plans if enabled (washbook_usage has its own annual_plan column)
    if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in washbook_usage.columns:
        before_count = len(washbook_usage)
        washbook_usage = washbook_usage[washbook_usage['annual_plan'] == 0].copy()
        if verbose:
            print(f"    Filtered out annual plans: {before_count:,} → {len(washbook_usage):,} records")
    
    if verbose:
        print(f"    ✓ Washbook usage: {len(washbook_usage):,} records")
        print(f"      Date range: {washbook_usage['usage_timestamp'].min()} to {washbook_usage['usage_timestamp'].max()}")
    
    # Derive visits from washbook redemptions (washbook_redemption < 0)
    if verbose:
        print("\n  Deriving visits from washbook redemptions...")
    
    if 'washbook_redemption' in washbook_usage.columns:
        visits = washbook_usage[washbook_usage['washbook_redemption'] < VISIT_REDEMPTION_THRESHOLD].copy()
        visits = visits.rename(columns={'usage_timestamp': 'visit_timestamp'})
        if verbose:
            print(f"    ✓ Visits (redemptions): {len(visits):,} records")
            print(f"      Date range: {visits['visit_timestamp'].min()} to {visits['visit_timestamp'].max()}")
    else:
        if verbose:
            print("    ⚠ Warning: washbook_redemption column not found, using all washbook_usage as visits")
        visits = washbook_usage.copy()
        visits = visits.rename(columns={'usage_timestamp': 'visit_timestamp'})
    
    # Load billing history
    if verbose:
        print("\n  Loading billing history...")
    # Try parquet first, fallback to CSV
    if BILLING_HISTORY_PATH.endswith('.parquet'):
        billing = pd.read_parquet(BILLING_HISTORY_PATH)
    else:
        billing = pd.read_csv(BILLING_HISTORY_PATH, low_memory=False)

    # OPTIMIZATION: Filter columns immediately to save memory
    if optimize_memory and 'billing' in REQUIRED_COLS:
        cols_to_keep = [c for c in REQUIRED_COLS['billing'] if c in billing.columns]
        if verbose:
            print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(billing.columns)} cols in billing")
        billing = billing[cols_to_keep]
    billing['billing_timestamp'] = pd.to_datetime(billing['billing_timestamp'])
    billing['amount'] = pd.to_numeric(billing['amount'], errors='coerce')
    
    # Filter annual plans if enabled
    if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in billing.columns:
        before_count = len(billing)
        billing = billing[billing['annual_plan'] == 0].copy()
        if verbose:
            print(f"    Filtered out annual plans: {before_count:,} → {len(billing):,} records")
    
    if verbose:
        print(f"    ✓ Billing: {len(billing):,} records")
    
    # Load recurring plans
    if verbose:
        print("\n  Loading recurring plans...")
    # Try parquet first, fallback to CSV
    if RECURRING_PLANS_PATH.endswith('.parquet'):
        recurring = pd.read_parquet(RECURRING_PLANS_PATH)
    else:
        recurring = pd.read_csv(RECURRING_PLANS_PATH, low_memory=False)

    # OPTIMIZATION: Filter columns immediately to save memory
    if optimize_memory and 'recurring' in REQUIRED_COLS:
        cols_to_keep = [c for c in REQUIRED_COLS['recurring'] if c in recurring.columns]
        if verbose:
            print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(recurring.columns)} cols in recurring")
        recurring = recurring[cols_to_keep]
    if 'recurring_created_date' in recurring.columns:
        recurring['recurring_created_date'] = pd.to_datetime(recurring['recurring_created_date'])
    elif 'created_date' in recurring.columns:
        recurring['recurring_created_date'] = pd.to_datetime(recurring['created_date'])
    else:
        if verbose:
            print("    ⚠ Warning: Could not find recurring_created_date column")
        recurring['recurring_created_date'] = pd.NaT
    
    # Convert amount to numeric
    if 'amount' in recurring.columns:
        recurring['amount'] = pd.to_numeric(recurring['amount'], errors='coerce')
    
    # Filter annual plans if enabled
    if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in recurring.columns:
        before_count = len(recurring)
        recurring = recurring[recurring['annual_plan'] == 0].copy()
        if verbose:
            print(f"    Filtered out annual plans: {before_count:,} → {len(recurring):,} records")
    
    if verbose:
        print(f"    ✓ Recurring plans: {len(recurring):,} records")
        if 'washbook_recurring_status_id' in recurring.columns:
            active_count = (recurring['washbook_recurring_status_id'] == 1).sum()
            print(f"      Active recurring plans (status=1): {active_count:,}")
    
    # Load Activity History (New Jan 2026)
    if verbose:
        print("\n  Loading recurring activity history...")
    
    activity_history = pd.DataFrame() # Default empty
    if os.path.exists(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH):
        # Try parquet first, fallback to CSV
        if WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH.endswith('.parquet'):
            activity_history = pd.read_parquet(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH)
        else:
            activity_history = pd.read_csv(WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH, low_memory=False)
            
        # OPTIMIZATION: Filter columns immediately
        if optimize_memory and 'activity_history' in REQUIRED_COLS:
            cols_to_keep = [c for c in REQUIRED_COLS['activity_history'] if c in activity_history.columns]
            if verbose:
                print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(activity_history.columns)} cols in activity_history")
            activity_history = activity_history[cols_to_keep]
            
        if 'activity_timestamp' in activity_history.columns:
            activity_history['activity_timestamp'] = pd.to_datetime(activity_history['activity_timestamp'])
        
        # Filter annual plans if enabled
        if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in activity_history.columns:
             before_count = len(activity_history)
             activity_history = activity_history[activity_history['annual_plan'] == 0].copy()
             if verbose:
                 print(f"    Filtered out annual plans: {before_count:,} → {len(activity_history):,} records")
                 
        if verbose:
            print(f"    ✓ Activity history: {len(activity_history):,} records")
    else:
        if verbose:
            print(f"    ⚠ Warning: Activity history file not found at {WASHBOOK_RECURRING_ACTIVITY_HISTORY_PATH}")

    # Note: washbook_accounts already loaded above (before washbook_usage join)
    
    # Load customer master
    if verbose:
        print("\n  Loading customer master...")
    if CUSTOMER_FILE and os.path.exists(CUSTOMER_FILE):
        # Try parquet first, fallback to CSV
        if CUSTOMER_FILE.endswith('.parquet'):
            customer = pd.read_parquet(CUSTOMER_FILE)
        else:
            customer = pd.read_csv(CUSTOMER_FILE, low_memory=False)
        
        # OPTIMIZATION: Filter columns immediately to save memory
        if optimize_memory and 'customer' in REQUIRED_COLS:
            # Note: We need to keep 'customer_id' to parse it later, so we filter AFTER parsing
            pass
        
        # customer_id is already composite key - validate format
        if 'customer_id' in customer.columns:
            # Check if customer_id contains composite format (check all rows, not just first)
            has_composite = customer['customer_id'].astype(str).str.contains(':', na=False).any()
            
            if has_composite:
                if verbose:
                    print(f"    ✓ customer_id is in composite format (id:device_id)")
                # Just ensure we have the id column for compatibility if needed
                if 'id' not in customer.columns:
                    customer['id'] = customer['customer_id'].astype(str).apply(
                        lambda x: int(x.split(':')[0]) if ':' in str(x) else int(x)
                    )
                if 'sales_device_id' not in customer.columns:
                    customer['sales_device_id'] = customer['customer_id'].astype(str).apply(
                        lambda x: int(x.split(':')[1]) if ':' in str(x) and len(x.split(':')) > 1 else 0
                    )
            else:
                if verbose:
                    print(f"    ✓ customer_id is simple numeric format")
                # Simple format
                if 'id' not in customer.columns:
                    customer['id'] = customer['customer_id'].astype(int)
                customer['sales_device_id'] = customer.get('sales_device_id', 0)
        
        if 'created_date' in customer.columns:
            customer['created_date'] = pd.to_datetime(customer['created_date'])
        
        # Filter annual plans if enabled
        if apply_filters and EXCLUDE_ANNUAL_PLANS and 'annual_plan' in customer.columns:
            before_count = len(customer)
            customer = customer[customer['annual_plan'] == 0].copy()
            if verbose:
                print(f"    Filtered out annual plans: {before_count:,} → {len(customer):,} records")
        
        if verbose:
            print(f"    ✓ Customer master: {len(customer):,} records")
            
        # OPTIMIZATION: Filter columns immediately to save memory (delayed until AFTER parsing)
        if optimize_memory and 'customer' in REQUIRED_COLS:
            # Add derived columns to keep list
            cols_to_keep = [c for c in REQUIRED_COLS['customer'] if c in customer.columns]
            # Ensure we keep the parsed IDs
            if 'id' in customer.columns and 'id' not in cols_to_keep:
                cols_to_keep.append('id')
            if 'sales_device_id' in customer.columns and 'sales_device_id' not in cols_to_keep:
                cols_to_keep.append('sales_device_id')
                
            if verbose:
                print(f"    Optimization: Keeping {len(cols_to_keep)}/{len(customer.columns)} cols in customer")
            customer = customer[cols_to_keep]
    else:
        # Create customer dataframe from transactional tables
        if verbose:
            print(f"    ⚠ Customer file not found, creating from transactional tables...")
        
        all_customer_ids = set()
        for df_name, df in [('visits', visits), ('billing', billing), 
                           ('washbook_accounts', washbook_accounts), ('recurring', recurring)]:
            if 'customer_id' in df.columns:
                all_customer_ids.update(df['customer_id'].dropna().unique())
        
        customer = pd.DataFrame({'customer_id': list(all_customer_ids)})
        
        # Check if customer_id contains composite format (id:device_id)
        # Check all rows, not just first row
        has_composite = customer['customer_id'].astype(str).str.contains(':', na=False).any()
        
        if has_composite:
            if verbose:
                print(f"    ✓ customer_id is in composite format (id:device_id)")
            # Extract id and sales_device_id from customer_id
            # Handle rows that may not have ':' separator
            customer['id'] = customer['customer_id'].astype(str).apply(
                lambda x: int(x.split(':')[0]) if ':' in str(x) else int(x)
            )
            customer['sales_device_id'] = customer['customer_id'].astype(str).apply(
                lambda x: int(x.split(':')[1]) if ':' in str(x) and len(x.split(':')) > 1 else 0
            )
        else:
            if verbose:
                print(f"    ✓ customer_id is simple numeric format")
            # Simple numeric ID
            customer['id'] = customer['customer_id'].astype(int)
            customer['sales_device_id'] = 0  # Default device ID
        
        customer['created_date'] = pd.to_datetime('2020-01-01')  # Default date
        customer['active'] = 1  # Default active
        
        if verbose:
            print(f"    ✓ Created customer list: {len(customer):,} unique customer_ids")
    
    # Apply active customer filters if enabled (Rules 1 & 2)
    # Note: If require_active=False, we SKIP this. This is the key change for historical training.
    # We still applied "Rule 3: Annual Plan" earlier because that is a global exclusion.
    
    if apply_filters and require_active:
        if verbose:
            print("\n  Applying active customer filters (Current Status)...")
            print("\n  FILTERING RULES:")
            print("  Rule 1: Washbook must have is_active=1")
            print("  Rule 2: Customer must have currently active recurring plan (status=1)")
            print("  Rule 3: Exclude all annual_plan=1 customers (already applied)")
            print("\n  NOTE: Using LATEST data files. For snapshot-accurate training, use require_active=False.")
        
        # Rule 1: Get active washbook customers (is_active = 1)
        active_washbook_customers = set()
        if 'is_active' in washbook_accounts.columns:
            active_washbook_customers = set(
                washbook_accounts[washbook_accounts['is_active'] == 1]['customer_id'].unique()
            )
            if verbose:
                print(f"\n  Rule 1 - Active washbook customers (is_active=1): {len(active_washbook_customers):,}")
        else:
            # If not filtering, include all
            active_washbook_customers = set(washbook_accounts['customer_id'].unique())
            if verbose:
                print(f"\n  Rule 1 - No is_active column, using all washbook customers: {len(active_washbook_customers):,}")
        
        # Rule 2: Get customers with CURRENTLY ACTIVE recurring plans (status=1)
        # This is used for BOTH training and prediction for consistency
        recurring_customers = set()
        if 'washbook_recurring_status_id' in recurring.columns:
            # Get latest plan per customer (to get current status)
            if 'recurring_created_date' in recurring.columns:
                recurring_sorted = recurring.sort_values('recurring_created_date', ascending=False)
                latest_recurring = recurring_sorted.groupby('customer_id').first().reset_index()
            else:
                latest_recurring = recurring.groupby('customer_id').first().reset_index()
            
            # Filter to only currently active recurring plans (status=1)
            active_recurring_plans = latest_recurring[
                latest_recurring['washbook_recurring_status_id'] == 1
            ]
            recurring_customers = set(active_recurring_plans['customer_id'].unique())
            if verbose:
                print(f"  Rule 2 - Currently active recurring plans (status=1): {len(recurring_customers):,}")
        else:
            if verbose:
                print("  ⚠ Warning: washbook_recurring_status_id not found, falling back to all recurring plans")
            recurring_customers = set(recurring['customer_id'].unique())
        
        # Get eligible customers (intersection of Rule 1 AND Rule 2)
        # Must be: is_active=1 AND has currently active recurring plan (status=1)
        eligible_customers = active_washbook_customers & recurring_customers
        
        if verbose:
            print(f"\n  ✓ ELIGIBLE CUSTOMERS (Rule 1 AND Rule 2 AND Rule 3): {len(eligible_customers):,}")
        
        # Filter all datasets to only include eligible customers
        if len(eligible_customers) > 0:
            visits = visits[visits['customer_id'].isin(eligible_customers)].copy()
            washbook_usage = washbook_usage[washbook_usage['customer_id'].isin(eligible_customers)].copy()
            billing = billing[billing['customer_id'].isin(eligible_customers)].copy()
            recurring = recurring[recurring['customer_id'].isin(eligible_customers)].copy()
            washbook_accounts = washbook_accounts[washbook_accounts['customer_id'].isin(eligible_customers)].copy()
            customer = customer[customer['customer_id'].isin(eligible_customers)].copy()
            if len(activity_history) > 0:
                 activity_history = activity_history[activity_history['customer_id'].isin(eligible_customers)].copy()
            
            if verbose:
                print(f"\n    Filtered datasets:")
                print(f"      Visits: {len(visits):,}")
                print(f"      Washbook usage: {len(washbook_usage):,}")
                print(f"      Billing: {len(billing):,}")
                print(f"      Recurring: {len(recurring):,}")
                print(f"      Washbook accounts: {len(washbook_accounts):,}")
                print(f"      Customers: {len(customer):,}")
                if len(activity_history) > 0:
                    print(f"      Activity History: {len(activity_history):,}")

    elif not require_active and verbose:
        print("\n  SKIPPING active customer filtering (Rule 1 & 2)")
        print("  Full dataset loaded. You MUST filter by 'get_eligible_customers_at_snapshot' for proper training.")
    
    # Apply region filter if specified (AFTER all other filters)
    if region:
        if verbose:
            print(f"\n  Applying region filter: {region}...")
        
        # Get customers in this region
        if 'region' in customer.columns:
            region_customers = set(customer[customer['region'] == region]['customer_id'].unique())
            if verbose:
                print(f"    Found {len(region_customers):,} customers in region '{region}'")
            
            if len(region_customers) == 0:
                if verbose:
                    print(f"\n  ⚠️ WARNING: No customers found for region '{region}'")
                    print(f"    Available regions: {sorted(customer['region'].unique())}")
            else:
                # Filter all datasets to only this region
                visits = visits[visits['customer_id'].isin(region_customers)].copy()
                washbook_usage = washbook_usage[washbook_usage['customer_id'].isin(region_customers)].copy()
                billing = billing[billing['customer_id'].isin(region_customers)].copy()
                recurring = recurring[recurring['customer_id'].isin(region_customers)].copy()
                washbook_accounts = washbook_accounts[washbook_accounts['customer_id'].isin(region_customers)].copy()
                customer = customer[customer['customer_id'].isin(region_customers)].copy()
                if len(activity_history) > 0:
                     activity_history = activity_history[activity_history['customer_id'].isin(region_customers)].copy()
                
                if verbose:
                    print(f"\n    Filtered to region '{region}':")
                    print(f"      Visits: {len(visits):,}")
                    print(f"      Washbook usage: {len(washbook_usage):,}")
                    print(f"      Billing: {len(billing):,}")
                    print(f"      Recurring: {len(recurring):,}")
                    print(f"      Washbook accounts: {len(washbook_accounts):,}")
                    print(f"      Customers: {len(customer):,}")
        else:
            if verbose:
                print(f"\n  ⚠️ WARNING: 'region' column not found in customer data, skipping region filter")
    
    if verbose:
        print("\n✓ All data loaded successfully!")
        print(f"  customer_id format: composite key (e.g., '622:1001')")
        print(f"  Use customer_id directly as unique identifier")
        if region:
            print(f"  🌍 Region: {region}")
        print(f"\n  FILTERING STATUS:")
        if apply_filters and require_active:
             print(f"  ✓ Rule 1: is_active=1 in washbook_accounts (Applied)")
             print(f"  ✓ Rule 2: Currently active recurring plan (Applied)")
        elif not require_active:
             print(f"  ⚠ Rule 1 & 2: Active Filters SKIPPED (Historical Load)")
        print(f"  ✓ Rule 3: annual_plan=0 in all tables (Applied)")

    
    return visits, washbook_usage, billing, recurring, washbook_accounts, customer, activity_history

