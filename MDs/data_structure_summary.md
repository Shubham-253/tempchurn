# Parquet Data Structure Summary

## Overview

All data files have been converted from CSV to **Parquet format** to save space. New columns `region` (region name) and `region_id` (UUID) have been added to all tables.

## Available Regions

| Region Name | Region ID | Customers | % of Total |
|------------|-----------|-----------|-----------|
| **SouthEast** | `9375baf9-f596-455d-b845-b9125a8f8e01` | 624,753 | 49.4% |
| **West** | `ca47fcbd-855a-4a0f-b49c-720b6f51cd97` | 548,572 | 43.4% |
| **NorthEast** | `d19f7f33-63a5-41b1-85a8-67b618aa3a93` | 91,331 | 7.2% |
| **Total** | - | 1,264,656 | 100% |

## File Details

### 1. customer.parquet
- **Shape**: 1,264,656 rows × 35 columns
- **Key columns**: `customer_id`, `customer_site_id`, `region`, `region_id`, `site_name`
- **Sample regions**: SouthEast (624,753), West (548,572), NorthEast (91,331)

**Columns:**
```
['customer_id', 'customer_site_id', 'cust_id', 'cust_sales_device_id', 
 'created_date', 'modified_date', 'customer_no', 'loyalty_number', 
 'company_name', 'first_name', 'last_name', 'addr1', 'addr2', 'addr3', 
 'city', 'state', 'zip_code', 'country', 'phone', 'fax', 'email', 
 'birthdate', 'tax_exempt', 'note', 'active', 'latitude', 'longitude', 
 'allow_sms', 'loyalty_sms_signup_date', 'recurring_sms_signup_date', 
 'enable_email_receipt', 'enabled_email_receipt_timestamp_for_recurring_billing', 
 'site_name', 'region_id', 'region']
```

### 2. billing_history.parquet
- **Shape**: 7,969,302 rows × 14 columns
- **Key columns**: `billing_unique_id`, `customer_id`, `billing_timestamp`, `amount`, `region`, `region_id`
- **Sample regions**: SouthEast (3,982,472), West (3,529,440), NorthEast (457,390)

**Columns:**
```
['billing_unique_id', 'recurring_unique_id', 'customer_id', 'billing_site_id', 
 'billing_timestamp', 'amount', 'washbook_billing_history_status_id', 
 'washbook_billing_history_status', 'washbook_billing_history_type_id', 
 'washbook_billing_history_type', 'annual_plan', 'site_name', 
 'region_id', 'region']
```

### 3. recurring_plans.parquet
- **Shape**: 921,083 rows × 19 columns
- **Key columns**: `recurring_unique_id`, `customer_id`, `washbook_recurring_status_id`, `amount`, `region`, `region_id`
- **Sample regions**: SouthEast (459,920), West (388,297), NorthEast (72,866)

**Columns:**
```
['recurring_unique_id', 'washbook_account_unique_id', 'customer_id', 
 'recurring_id', 'sales_device_id', 'recurring_created_date', 'billing_site_id', 
 'last_bill_date', 'next_bill_date', 'amount', 'failed_attempts', 
 'declined_attempts', 'cc_expiration_date', 'washbook_recurring_status_id', 
 'recurring_status_name', 'annual_plan', 'site_name', 'region_id', 'region']
```

### 4. washbook_account.parquet
- **Shape**: 921,592 rows × 13 columns
- **Key columns**: `washbook_account_unique_id`, `customer_id`, `is_active`, `is_recurring_washbook`, `region`, `region_id`
- **Sample regions**: SouthEast (456,775), West (391,979), NorthEast (72,838)

**Columns:**
```
['washbook_account_unique_id', 'washbook_account_id', 
 'washbook_account_sales_device_id', 'customer_id', 'washbook_account_site_id', 
 'washbook_created_date', 'washbook_expiration_date', 'is_active', 
 'is_recurring_washbook', 'annual_plan', 'site_name', 'region_id', 'region']
```

### 5. washbook_usage.parquet
- **Shape**: 14,227,713 rows × 16 columns
- **Key columns**: `usage_unique_id`, `customer_id`, `usage_timestamp`, `washbook_redemption_amount`, `region`, `region_id`
- **Sample regions**: West (dominant in early records)

**Columns:**
```
['usage_unique_id', 'recurring_unique_id', 'washbook_account_unique_id', 
 'customer_id', 'usage_site_id', 'billing_site_id', 'usage_timestamp', 
 'recurring_created_date', 'washbook_redemption_amount', 'recurring_amount', 
 'washbook_recurring_status_id', 'recurring_status_name', 'annual_plan', 
 'site_name', 'region_id', 'region']
```

## Region Column Details

### region (string)
- Human-readable region name
- Values: `'SouthEast'`, `'West'`, `'NorthEast'`
- Case-sensitive

### region_id (string - UUID)
- Unique identifier for each region
- Format: UUID v4 (e.g., '9375baf9-f596-455d-b845-b9125a8f8e01')
- **Mapping:**
  - SouthEast: `9375baf9-f596-455d-b845-b9125a8f8e01`
  - West: `ca47fcbd-855a-4a0f-b49c-720b6f51cd97`
  - NorthEast: `d19f7f33-63a5-41b1-85a8-67b618aa3a93`

## Code Changes Summary

### Before (CSV):
```python
customer = pd.read_csv('data/raw/customer.csv', low_memory=False)
billing = pd.read_csv('data/raw/billing_history.csv', low_memory=False)
```

### After (Parquet):
```python
customer = pd.read_parquet('data/raw/customer.parquet')
billing = pd.read_parquet('data/raw/billing_history.parquet')
```

### With Region Filtering:
```python
# Read parquet file
customer = pd.read_parquet('data/raw/customer.parquet')

# Filter by region
if region:
    customer = customer[customer['region'] == region].copy()
    print(f"Filtered to region '{region}': {len(customer):,} customers")
```

## Benefits of Parquet Format

1. **Space Savings**: 50-80% smaller file sizes compared to CSV
2. **Faster Reading**: Columnar format optimized for analytics
3. **Type Preservation**: Maintains data types (no need to parse dates/numbers)
4. **Compression**: Built-in efficient compression
5. **Schema**: Self-describing format with metadata

## Testing

To verify the data is loaded correctly:

```python
import pandas as pd

# Test loading each file
files = {
    'customer': 'data/raw/customer.parquet',
    'billing': 'data/raw/billing_history.parquet',
    'recurring': 'data/raw/recurring_plans.parquet',
    'washbook_account': 'data/raw/washbook_account.parquet',
    'washbook_usage': 'data/raw/washbook_usage.parquet'
}

for name, path in files.items():
    df = pd.read_parquet(path)
    print(f"\n{name}:")
    print(f"  Shape: {df.shape}")
    print(f"  Has region: {'region' in df.columns}")
    print(f"  Has region_id: {'region_id' in df.columns}")
    if 'region' in df.columns:
        print(f"  Regions: {df['region'].unique()}")
```

Expected output:
```
customer:
  Shape: (1264656, 35)
  Has region: True
  Has region_id: True
  Regions: ['West' 'SouthEast' 'NorthEast']

billing:
  Shape: (7969302, 14)
  Has region: True
  Has region_id: True
  Regions: ['West' 'SouthEast' 'NorthEast']

recurring:
  Shape: (921083, 19)
  Has region: True
  Has region_id: True
  Regions: ['SouthEast' 'West' 'NorthEast']
...
```

## Migration Checklist

- [x] Data converted from CSV to Parquet
- [x] Region columns (`region`, `region_id`) added to all tables
- [ ] Update `load_data.py` to use `pd.read_parquet()`
- [ ] Add region filtering to `load_data.py`
- [ ] Update config paths to `.parquet` extension
- [ ] Test loading data for each region
- [ ] Verify all existing features still work
- [ ] Update training script for region-wise training
- [ ] Update prediction script for region-wise prediction
