-- ============================================================================
-- PostgreSQL Schema for retainiq_metrics_snapshot table
-- ============================================================================
-- This schema maps all columns from forecast_table.csv to PostgreSQL
-- data types with appropriate precision and constraints.
-- ============================================================================

CREATE TABLE retainiq_metrics_snapshot (
    -- Primary Key
    id UUID PRIMARY KEY,
    
    -- Region
    region_id VARCHAR(100) NULL,
    
    -- Time Dimension
    snapshot_timestamp TIMESTAMP NOT NULL,
    forecast_window VARCHAR(10) NOT NULL CHECK (forecast_window IN ('30d', '60d', '90d')),
    
    -- KPI Metrics (Current Period)
    active_customers INTEGER NOT NULL DEFAULT 0,
    at_risk_customers INTEGER NOT NULL DEFAULT 0,          -- Medium + High risk (probability >= 50%)
    revenue_at_risk NUMERIC(15,2) NOT NULL DEFAULT 0.0,
    monthly_churn_rate NUMERIC(5,2) NULL,
    
    -- Prediction Metrics
    projected_churn_rate NUMERIC(5,2) NOT NULL DEFAULT 0.0,          -- Based on Medium + High risk (>= 50%)
    projected_churn_mom_change NUMERIC(5,2) NULL,
    projected_retention_gain NUMERIC(15,2) NULL,
    
    -- Risk Distribution
    low_risk_count INTEGER NOT NULL DEFAULT 0,
    medium_risk_count INTEGER NOT NULL DEFAULT 0,
    high_risk_count INTEGER NOT NULL DEFAULT 0,
    
    -- Top Churn Drivers (JSONB)
    top_churn_drivers JSONB NULL,
    
    -- Top Sites (JSONB) - site-level churn data
    top_sites JSONB NULL,
    
    -- Sync Metadata
    sync_batch_id VARCHAR(100) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES for Performance
-- ============================================================================

-- Primary lookup indexes
CREATE INDEX idx_forecast_snapshot 
    ON retainiq_metrics_snapshot(snapshot_timestamp);

CREATE INDEX idx_forecast_forecast_window 
    ON retainiq_metrics_snapshot(forecast_window);

-- Composite index for common queries
CREATE INDEX idx_forecast_snapshot_window 
    ON retainiq_metrics_snapshot(snapshot_timestamp, forecast_window);

-- Indexes for filtering
CREATE INDEX idx_forecast_at_risk_customers 
    ON retainiq_metrics_snapshot(at_risk_customers);

CREATE INDEX idx_forecast_revenue_at_risk 
    ON retainiq_metrics_snapshot(revenue_at_risk DESC);

-- ============================================================================
-- COMMENTS for Documentation
-- ============================================================================

COMMENT ON TABLE retainiq_metrics_snapshot IS 
    'Forecast metrics snapshot for churn prediction horizons';

COMMENT ON COLUMN retainiq_metrics_snapshot.id IS 
    'UUID primary key';

COMMENT ON COLUMN retainiq_metrics_snapshot.snapshot_timestamp IS 
    'Timestamp when the prediction snapshot was taken';

COMMENT ON COLUMN retainiq_metrics_snapshot.forecast_window IS 
    'Forecast horizon: 30d, 60d, or 90d';

COMMENT ON COLUMN retainiq_metrics_snapshot.active_customers IS 
    'Number of active customers at snapshot time';

COMMENT ON COLUMN retainiq_metrics_snapshot.at_risk_customers IS 
    'Number of customers with Medium or High risk category (probability >= 50%). Medium: 50-70%, High: >=70%';

COMMENT ON COLUMN retainiq_metrics_snapshot.revenue_at_risk IS 
    'Total revenue at risk from at-risk customers';

COMMENT ON COLUMN retainiq_metrics_snapshot.monthly_churn_rate IS 
    'Historical monthly churn rate for active recurring customers (as percentage)';

COMMENT ON COLUMN retainiq_metrics_snapshot.projected_churn_rate IS 
    'Projected churn rate: % of customers in Medium or High risk category (probability >= 50%) - intervention target group';

COMMENT ON COLUMN retainiq_metrics_snapshot.projected_churn_mom_change IS 
    'Month-over-month change in projected churn rate (as percentage)';

COMMENT ON COLUMN retainiq_metrics_snapshot.projected_retention_gain IS 
    'Projected revenue gain from retention interventions';

COMMENT ON COLUMN retainiq_metrics_snapshot.low_risk_count IS 
    'Number of customers in low risk category (probability < 50%)';

COMMENT ON COLUMN retainiq_metrics_snapshot.medium_risk_count IS 
    'Number of customers in medium risk category (50% <= probability < 70%)';

COMMENT ON COLUMN retainiq_metrics_snapshot.high_risk_count IS 
    'Number of customers in high risk category (probability >= 70%)';

COMMENT ON COLUMN retainiq_metrics_snapshot.top_churn_drivers IS 
    'JSONB array of top churn drivers across all customers';

COMMENT ON COLUMN retainiq_metrics_snapshot.top_sites IS 
    'JSONB array of top sites with customer counts and at-risk customers';
