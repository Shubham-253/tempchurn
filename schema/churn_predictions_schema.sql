-- ============================================================================
-- PostgreSQL Schema for churn_predictions_with_drivers.csv
-- ============================================================================
-- This schema maps all 78 columns from the predictions CSV to PostgreSQL
-- data types with appropriate precision and constraints.
-- ============================================================================

CREATE TABLE churn_predictions_with_drivers (
    -- Primary Key
    id BIGSERIAL PRIMARY KEY,
    
    -- Basic Columns
    customer_id VARCHAR(100) NOT NULL,
    snapshot_timestamp TIMESTAMP NOT NULL,
    month INTEGER NOT NULL,
    year INTEGER NOT NULL,
    is_active SMALLINT NOT NULL,
    
    -- Probability Columns (0.0000 to 1.0000)
    churn_30d_probability NUMERIC(5,4) NOT NULL,
    churn_60d_probability NUMERIC(5,4) NOT NULL,
    churn_90d_probability NUMERIC(5,4) NOT NULL,
    
    -- Risk Category Columns
    churn_30d_risk_category VARCHAR(20) NOT NULL,
    churn_60d_risk_category VARCHAR(20) NOT NULL,
    churn_90d_risk_category VARCHAR(20) NOT NULL,
    
    -- Legacy 5-Segment Columns (driver-based; IDs and confidence per horizon)
    -- Segment mapping: SEG001=Failed Payment Risk, SEG002=High Inactivity, SEG003=Strong Visit Drop, SEG004=Spend Drop, SEG005=Tenure Risk
    top_segment_id_30d VARCHAR(100) NULL,
    seg1_id_30d VARCHAR(100) NULL,
    seg1_conf_30d NUMERIC(5,4) NULL,
    seg2_id_30d VARCHAR(100) NULL,
    seg2_conf_30d NUMERIC(5,4) NULL,
    seg3_id_30d VARCHAR(100) NULL,
    seg3_conf_30d NUMERIC(5,4) NULL,
    seg4_id_30d VARCHAR(100) NULL,
    seg4_conf_30d NUMERIC(5,4) NULL,
    seg5_id_30d VARCHAR(100) NULL,
    seg5_conf_30d NUMERIC(5,4) NULL,
    top_segment_id_60d VARCHAR(100) NULL,
    seg1_id_60d VARCHAR(100) NULL,
    seg1_conf_60d NUMERIC(5,4) NULL,
    seg2_id_60d VARCHAR(100) NULL,
    seg2_conf_60d NUMERIC(5,4) NULL,
    seg3_id_60d VARCHAR(100) NULL,
    seg3_conf_60d NUMERIC(5,4) NULL,
    seg4_id_60d VARCHAR(100) NULL,
    seg4_conf_60d NUMERIC(5,4) NULL,
    seg5_id_60d VARCHAR(100) NULL,
    seg5_conf_60d NUMERIC(5,4) NULL,
    top_segment_id_90d VARCHAR(100) NULL,
    seg1_id_90d VARCHAR(100) NULL,
    seg1_conf_90d NUMERIC(5,4) NULL,
    seg2_id_90d VARCHAR(100) NULL,
    seg2_conf_90d NUMERIC(5,4) NULL,
    seg3_id_90d VARCHAR(100) NULL,
    seg3_conf_90d NUMERIC(5,4) NULL,
    seg4_id_90d VARCHAR(100) NULL,
    seg4_conf_90d NUMERIC(5,4) NULL,
    seg5_id_90d VARCHAR(100) NULL,
    seg5_conf_90d NUMERIC(5,4) NULL,
    
    -- Revenue Column
    revenue_at_risk NUMERIC(15,2) NOT NULL,
    
    -- Driver Explanation Columns (can be empty for low-risk customers)
    driver_30d_explanation TEXT NULL,
    driver_60d_explanation TEXT NULL,
    driver_90d_explanation TEXT NULL,
    
    -- Driver Feature Columns (30d)
    driver_30d_top_1_feature VARCHAR(100) NULL,
    driver_30d_top_2_feature VARCHAR(100) NULL,
    driver_30d_top_3_feature VARCHAR(100) NULL,
    driver_30d_top_4_feature VARCHAR(100) NULL,
    driver_30d_top_5_feature VARCHAR(100) NULL,
    
    -- Driver Value Columns (30d)
    driver_30d_top_1_value NUMERIC(15,4) NULL,
    driver_30d_top_2_value NUMERIC(15,4) NULL,
    driver_30d_top_3_value NUMERIC(15,4) NULL,
    driver_30d_top_4_value NUMERIC(15,4) NULL,
    driver_30d_top_5_value NUMERIC(15,4) NULL,
    
    -- Driver SHAP Columns (30d)
    driver_30d_top_1_shap NUMERIC(10,6) NULL,
    driver_30d_top_2_shap NUMERIC(10,6) NULL,
    driver_30d_top_3_shap NUMERIC(10,6) NULL,
    driver_30d_top_4_shap NUMERIC(10,6) NULL,
    driver_30d_top_5_shap NUMERIC(10,6) NULL,
    
    -- Driver Impact Columns (30d)
    driver_30d_top_1_impact NUMERIC(10,6) NULL,
    driver_30d_top_2_impact NUMERIC(10,6) NULL,
    driver_30d_top_3_impact NUMERIC(10,6) NULL,
    driver_30d_top_4_impact NUMERIC(10,6) NULL,
    driver_30d_top_5_impact NUMERIC(10,6) NULL,
    
    -- Driver Feature Columns (60d)
    driver_60d_top_1_feature VARCHAR(100) NULL,
    driver_60d_top_2_feature VARCHAR(100) NULL,
    driver_60d_top_3_feature VARCHAR(100) NULL,
    driver_60d_top_4_feature VARCHAR(100) NULL,
    driver_60d_top_5_feature VARCHAR(100) NULL,
    
    -- Driver Value Columns (60d)
    driver_60d_top_1_value NUMERIC(15,4) NULL,
    driver_60d_top_2_value NUMERIC(15,4) NULL,
    driver_60d_top_3_value NUMERIC(15,4) NULL,
    driver_60d_top_4_value NUMERIC(15,4) NULL,
    driver_60d_top_5_value NUMERIC(15,4) NULL,
    
    -- Driver SHAP Columns (60d)
    driver_60d_top_1_shap NUMERIC(10,6) NULL,
    driver_60d_top_2_shap NUMERIC(10,6) NULL,
    driver_60d_top_3_shap NUMERIC(10,6) NULL,
    driver_60d_top_4_shap NUMERIC(10,6) NULL,
    driver_60d_top_5_shap NUMERIC(10,6) NULL,
    
    -- Driver Impact Columns (60d)
    driver_60d_top_1_impact NUMERIC(10,6) NULL,
    driver_60d_top_2_impact NUMERIC(10,6) NULL,
    driver_60d_top_3_impact NUMERIC(10,6) NULL,
    driver_60d_top_4_impact NUMERIC(10,6) NULL,
    driver_60d_top_5_impact NUMERIC(10,6) NULL,
    
    -- Driver Feature Columns (90d)
    driver_90d_top_1_feature VARCHAR(100) NULL,
    driver_90d_top_2_feature VARCHAR(100) NULL,
    driver_90d_top_3_feature VARCHAR(100) NULL,
    driver_90d_top_4_feature VARCHAR(100) NULL,
    driver_90d_top_5_feature VARCHAR(100) NULL,
    
    -- Driver Value Columns (90d)
    driver_90d_top_1_value NUMERIC(15,4) NULL,
    driver_90d_top_2_value NUMERIC(15,4) NULL,
    driver_90d_top_3_value NUMERIC(15,4) NULL,
    driver_90d_top_4_value NUMERIC(15,4) NULL,
    driver_90d_top_5_value NUMERIC(15,4) NULL,
    
    -- Driver SHAP Columns (90d)
    driver_90d_top_1_shap NUMERIC(10,6) NULL,
    driver_90d_top_2_shap NUMERIC(10,6) NULL,
    driver_90d_top_3_shap NUMERIC(10,6) NULL,
    driver_90d_top_4_shap NUMERIC(10,6) NULL,
    driver_90d_top_5_shap NUMERIC(10,6) NULL,
    
    -- Driver Impact Columns (90d)
    driver_90d_top_1_impact NUMERIC(10,6) NULL,
    driver_90d_top_2_impact NUMERIC(10,6) NULL,
    driver_90d_top_3_impact NUMERIC(10,6) NULL,
    driver_90d_top_4_impact NUMERIC(10,6) NULL,
    driver_90d_top_5_impact NUMERIC(10,6) NULL
);

-- ============================================================================
-- INDEXES for Performance
-- ============================================================================

-- Primary lookup indexes
CREATE INDEX idx_churn_predictions_customer_id 
    ON churn_predictions_with_drivers(customer_id);

CREATE INDEX idx_churn_predictions_snapshot 
    ON churn_predictions_with_drivers(snapshot_timestamp);

-- Composite index for common queries
CREATE INDEX idx_churn_predictions_customer_snapshot 
    ON churn_predictions_with_drivers(customer_id, snapshot_timestamp);

-- Risk category indexes for filtering
CREATE INDEX idx_churn_predictions_risk_30d 
    ON churn_predictions_with_drivers(churn_30d_risk_category);

CREATE INDEX idx_churn_predictions_risk_60d 
    ON churn_predictions_with_drivers(churn_60d_risk_category);

CREATE INDEX idx_churn_predictions_risk_90d 
    ON churn_predictions_with_drivers(churn_90d_risk_category);

-- Probability indexes for range queries
CREATE INDEX idx_churn_predictions_prob_30d 
    ON churn_predictions_with_drivers(churn_30d_probability);

CREATE INDEX idx_churn_predictions_prob_60d 
    ON churn_predictions_with_drivers(churn_60d_probability);

CREATE INDEX idx_churn_predictions_prob_90d 
    ON churn_predictions_with_drivers(churn_90d_probability);

    -- Driver Segment indexes (by legacy top segment ID/name)
    CREATE INDEX idx_churn_predictions_segment_30d 
        ON churn_predictions_with_drivers(top_segment_id_30d);
    
    CREATE INDEX idx_churn_predictions_segment_60d 
        ON churn_predictions_with_drivers(top_segment_id_60d);
    
    CREATE INDEX idx_churn_predictions_segment_90d 
        ON churn_predictions_with_drivers(top_segment_id_90d);

-- ============================================================================
-- COMMENTS for Documentation
-- ============================================================================

COMMENT ON TABLE churn_predictions_with_drivers IS 
    'Churn predictions with driver explanations for 30d, 60d, and 90d horizons';

COMMENT ON COLUMN churn_predictions_with_drivers.churn_30d_probability IS 
    'Probability of churn within 30 days (0.0000 to 1.0000)';

COMMENT ON COLUMN churn_predictions_with_drivers.churn_60d_probability IS 
    'Probability of churn within 60 days (0.0000 to 1.0000)';

COMMENT ON COLUMN churn_predictions_with_drivers.churn_90d_probability IS 
    'Probability of churn within 90 days (0.0000 to 1.0000)';

COMMENT ON COLUMN churn_predictions_with_drivers.churn_30d_risk_category IS 
    'Risk category: Low, Medium, or High';


COMMENT ON COLUMN churn_predictions_with_drivers.top_segment_id_30d IS 
    'Legacy 5-driver segment ID for 30d horizon (SEG001=Failed Payment Risk, SEG002=High Inactivity, SEG003=Strong Visit Drop, SEG004=Spend Drop, SEG005=Tenure Risk)';

COMMENT ON COLUMN churn_predictions_with_drivers.driver_30d_explanation IS 
    'Human-readable explanation of top churn drivers for 30d horizon';


