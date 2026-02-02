
import pandas as pd
import unittest
from datetime import datetime
import sys
import os

# Add parent directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_processing.snapshot_utils import get_status_at_snapshot, get_eligible_customers_at_snapshot

class TestSnapshotUtils(unittest.TestCase):
    
    def setUp(self):
        # Create mock activity history
        # Customer 1: Created (Active) Jan 1, Cancelled Aug 1
        # Customer 2: Created (Active) July 1
        # Customer 3: Created (Active) Jan 1, Payment Issue (Status 2) Feb 1, Active again Mar 1
        self.activity_data = pd.DataFrame({
            'customer_id': [1, 1, 2, 3, 3, 3],
            'activity_timestamp': [
                '2025-01-01', '2025-08-01', 
                '2025-07-01',
                '2025-01-01', '2025-02-01', '2025-03-01'
            ],
            'new_washbook_recurring_status_id': [
                1, 0,  # Cust 1: Active -> Cancelled
                1,     # Cust 2: Active
                1, 2, 1 # Cust 3: Active -> Issue -> Active
            ]
        })
        
        # Mock washbook accounts (simple check)
        self.accounts_data = pd.DataFrame({
            'customer_id': [1, 2, 3],
            'is_active': [1, 1, 1],
            'created_date': ['2024-01-01', '2025-06-01', '2024-01-01']
        })

    def test_status_at_june_snapshot(self):
        # Snapshot: 2025-06-30
        snapshot_date = '2025-06-30'
        
        status_df = get_status_at_snapshot(self.activity_data, snapshot_date)
        
        # Cust 1: Should be Active (1) - Cancelled in Aug (future)
        c1 = status_df[status_df['customer_id'] == 1].iloc[0]
        self.assertEqual(c1['washbook_recurring_status_id'], 1, "Cust 1 should be Active in June")
        
        # Cust 2: Should NOT exist (created July 1)
        c2 = status_df[status_df['customer_id'] == 2]
        self.assertEqual(len(c2), 0, "Cust 2 came in July, should not be in June snapshot")
        
        # Cust 3: Should be Active (1) - was 2 in Feb but 1 in Mar
        c3 = status_df[status_df['customer_id'] == 3].iloc[0]
        self.assertEqual(c3['washbook_recurring_status_id'], 1, "Cust 3 should be Active in June")
        
    def test_status_at_sept_snapshot(self):
        # Snapshot: 2025-09-30
        snapshot_date = '2025-09-30'
        
        status_df = get_status_at_snapshot(self.activity_data, snapshot_date)
        
        # Cust 1: Should be Cancelled (0 or whatever status) - Cancelled in Aug
        c1 = status_df[status_df['customer_id'] == 1].iloc[0]
        self.assertEqual(c1['washbook_recurring_status_id'], 0, "Cust 1 should be Cancelled in Sept")
        
        # Cust 2: Should be Active (1) - Created July
        c2 = status_df[status_df['customer_id'] == 2].iloc[0]
        self.assertEqual(c2['washbook_recurring_status_id'], 1, "Cust 2 should be Active in Sept")

    def test_eligibility(self):
        # Eligibility for June 30
        # Cust 1: Active
        # Cust 2: Not created
        # Cust 3: Active
        eligible = get_eligible_customers_at_snapshot(self.activity_data, self.accounts_data, '2025-06-30', verbose=True)
        self.assertIn(1, eligible)
        self.assertNotIn(2, eligible)
        self.assertIn(3, eligible)
        
        # Eligibility for Sept 30
        # Cust 1: Cancelled (Not eligible)
        # Cust 2: Active (Eligible)
        # Cust 3: Active (Eligible)
        eligible_sept = get_eligible_customers_at_snapshot(self.activity_data, self.accounts_data, '2025-09-30', verbose=True)
        self.assertNotIn(1, eligible_sept) # Changed!
        self.assertIn(2, eligible_sept)    # New!
        self.assertIn(3, eligible_sept)

if __name__ == '__main__':
    unittest.main()
