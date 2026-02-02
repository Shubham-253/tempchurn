-- ============================================================================
-- PostgreSQL Schema for retainiq_monthly_trends table
-- ============================================================================
-- This schema maps all columns from trend_table.csv to PostgreSQL
-- data types with appropriate precision and constraints.
-- ============================================================================

CREATE TABLE retainiq_monthly_trends (
    -- Primary Key
    id UUID PRIMARY KEY,
    
    -- Region
    region_id VARCHAR(100) NULL,
    
    -- Time Dimension
    snapshot_timestamp TIMESTAMP NOT NULL,
    month INTEGER NOT NULL CHECK (month >= 1 AND month <= 12),
    year INTEGER NOT NULL CHECK (year >= 2000 AND year <= 2100),
    
    -- Trend Metrics
    monthly_churn_rate NUMERIC(5,2) NULL,
    reduction_in_churn NUMERIC(5,2) NULL,
    avg_membership_len_impact NUMERIC(10,2) NULL,
    
    -- Timestamp
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Unique constraint to prevent duplicate month/year entries
    UNIQUE(year, month)
);

-- ============================================================================
-- INDEXES for Performance
-- ============================================================================

-- Primary lookup indexes
CREATE INDEX idx_trend_snapshot 
    ON retainiq_monthly_trends(snapshot_timestamp);

CREATE INDEX idx_trend_year_month 
    ON retainiq_monthly_trends(year, month);

CREATE INDEX idx_trend_year 
    ON retainiq_monthly_trends(year);

CREATE INDEX idx_trend_month 
    ON retainiq_monthly_trends(month);

-- Composite index for time-series queries
CREATE INDEX idx_trend_year_month_churn 
    ON retainiq_monthly_trends(year, month, monthly_churn_rate);

-- ============================================================================
-- COMMENTS for Documentation
-- ============================================================================

COMMENT ON TABLE retainiq_monthly_trends IS 
    'Monthly churn rate trends over time';

COMMENT ON COLUMN retainiq_monthly_trends.id IS 
    'UUID primary key';

COMMENT ON COLUMN retainiq_monthly_trends.snapshot_timestamp IS 
    'Timestamp when the trend data was generated';

COMMENT ON COLUMN retainiq_monthly_trends.month IS 
    'Month number (1-12)';

COMMENT ON COLUMN retainiq_monthly_trends.year IS 
    'Year (YYYY)';

COMMENT ON COLUMN retainiq_monthly_trends.monthly_churn_rate IS 
    'Monthly churn rate for this month/year (as percentage)';

COMMENT ON COLUMN retainiq_monthly_trends.reduction_in_churn IS 
    'Reduction in churn rate due to interventions (as percentage)';

COMMENT ON COLUMN retainiq_monthly_trends.avg_membership_len_impact IS 
    'Average membership length impact on churn (in days)';

