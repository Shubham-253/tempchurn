-- ============================================================================
-- PostgreSQL Schema for retainiq_suggested_segments table
-- ============================================================================
-- This schema maps all columns from segments_table.csv to PostgreSQL
-- data types with appropriate precision and constraints.
-- ============================================================================

CREATE TABLE retainiq_suggested_segments (
    -- Primary Key
    id BIGSERIAL PRIMARY KEY,
    
    -- Region
    region_id VARCHAR(100) NULL,
    
    -- Time Dimension
    snapshot_timestamp TIMESTAMP NOT NULL,
    forecast_window VARCHAR(10) NOT NULL CHECK (forecast_window IN ('30d', '60d', '90d')),
    
    -- Segment Details
    segment_name VARCHAR(100) NOT NULL,
    segment_id VARCHAR(20) NULL,
    segment_description TEXT NULL,
    
    -- Audience Metrics
    target_customer_count INTEGER NOT NULL DEFAULT 0,
    avg_churn_probability NUMERIC(5,2) NOT NULL DEFAULT 0.0,
    risk_level VARCHAR(20) NOT NULL CHECK (risk_level IN ('Low', 'Medium', 'High')),
    
    -- Segment Criteria (JSONB)
    segment_attributes JSONB NULL,
    top_churn_drivers JSONB NULL,
    
    -- Why Suggested
    why_suggested TEXT NULL,
    
    -- Audience Segment Attributes (JSONB)
    audience_segment_attributes JSONB NULL,
    
    -- Campaign Suggestions
    suggested_campaign_name VARCHAR(200) NULL,
    communication_type VARCHAR(50) NULL,
    
    -- Status Tracking
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'DISMISSED', 'ACTIVE')),
    dismissed_reason TEXT NULL,
    dismissed_at TIMESTAMP NULL,
    
    -- Links to Created Entities
    created_segment_id VARCHAR(100) NULL,
    created_campaign_id VARCHAR(100) NULL,
    
    -- Priority/Ranking
    priority_score NUMERIC(10,2) NOT NULL DEFAULT 0.0,
    rank INTEGER NOT NULL DEFAULT 0,
    
    -- Sync Metadata
    sync_batch_id VARCHAR(100) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES for Performance
-- ============================================================================

-- Primary lookup indexes
CREATE INDEX idx_segments_snapshot 
    ON retainiq_suggested_segments(snapshot_timestamp);

CREATE INDEX idx_segments_forecast_window 
    ON retainiq_suggested_segments(forecast_window);

CREATE INDEX idx_segments_segment_name 
    ON retainiq_suggested_segments(segment_name);

CREATE INDEX idx_segments_segment_id 
    ON retainiq_suggested_segments(segment_id);

CREATE INDEX idx_segments_risk_level 
    ON retainiq_suggested_segments(risk_level);

CREATE INDEX idx_segments_status 
    ON retainiq_suggested_segments(status);

-- Composite indexes for common queries
CREATE INDEX idx_segments_snapshot_forecast 
    ON retainiq_suggested_segments(snapshot_timestamp, forecast_window);

CREATE INDEX idx_segments_snapshot_segment 
    ON retainiq_suggested_segments(snapshot_timestamp, segment_name);

CREATE INDEX idx_segments_priority_score 
    ON retainiq_suggested_segments(priority_score DESC);

-- ============================================================================
-- COMMENTS for Documentation
-- ============================================================================

COMMENT ON TABLE retainiq_suggested_segments IS 
    'Suggested customer segments for churn prevention campaigns. Uses legacy 5-segment driver system: Failed Payment Risk (SEG001), High Inactivity (SEG002), Strong Visit Drop (SEG003), Spend Drop (SEG004), Tenure Risk (SEG005)';

COMMENT ON COLUMN retainiq_suggested_segments.id IS 
    'Auto-incrementing sequential ID (bigserial)';

COMMENT ON COLUMN retainiq_suggested_segments.snapshot_timestamp IS 
    'Timestamp when the prediction snapshot was taken';

COMMENT ON COLUMN retainiq_suggested_segments.forecast_window IS 
    'Forecast horizon: 30d, 60d, or 90d';

COMMENT ON COLUMN retainiq_suggested_segments.segment_name IS 
    'Name of the segment from legacy 5-segment driver system: Failed Payment Risk, High Inactivity, Strong Visit Drop, Spend Drop, or Tenure Risk';

COMMENT ON COLUMN retainiq_suggested_segments.segment_id IS 
    'Segment identifier: SEG001 (Failed Payment Risk), SEG002 (High Inactivity), SEG003 (Strong Visit Drop), SEG004 (Spend Drop), SEG005 (Tenure Risk)';

COMMENT ON COLUMN retainiq_suggested_segments.target_customer_count IS 
    'Number of AT-RISK customers in this segment (Medium + High risk only, probability >= 50%). Excludes low-risk customers for campaign targeting efficiency';

COMMENT ON COLUMN retainiq_suggested_segments.avg_churn_probability IS 
    'Average churn probability for customers in this segment (as percentage)';

COMMENT ON COLUMN retainiq_suggested_segments.risk_level IS 
    'Risk category based on average churn probability: Low (<50%), Medium (50-70%), or High (>=70%)';

COMMENT ON COLUMN retainiq_suggested_segments.segment_attributes IS 
    'JSONB object containing segment criteria and features';

COMMENT ON COLUMN retainiq_suggested_segments.top_churn_drivers IS 
    'JSONB array of top churn drivers for this segment';

COMMENT ON COLUMN retainiq_suggested_segments.priority_score IS 
    'Calculated priority score: avg_churn_probability * target_customer_count';

COMMENT ON COLUMN retainiq_suggested_segments.rank IS 
    'Rank within forecast_window, ordered by priority_score descending';

COMMENT ON COLUMN retainiq_suggested_segments.status IS 
    'Status: PENDING, APPROVED, DISMISSED, or ACTIVE';

