-- ============================================================================
-- Master SQL Script: Create All Database Tables
-- ============================================================================
-- This script creates all tables for the churn prediction system.
-- Run this script to set up the complete database schema.
-- ============================================================================

-- Set timezone (optional - adjust as needed)
-- SET timezone = 'UTC';

-- ============================================================================
-- 1. Churn Predictions Table
-- ============================================================================
\i churn_predictions_schema.sql

-- ============================================================================
-- 2. Segments Table
-- ============================================================================
\i segments_table_schema.sql

-- ============================================================================
-- 3. Forecast Table
-- ============================================================================
\i forecast_table_schema.sql

-- ============================================================================
-- 4. Trend Table
-- ============================================================================
\i trend_table_schema.sql

-- ============================================================================
-- Summary
-- ============================================================================
-- All tables created successfully!
-- 
-- Tables:
--   1. churn_predictions_with_drivers
--   2. retainiq_suggested_segments
--   3. retainiq_metrics_snapshot
--   4. retainiq_monthly_trends
--
-- Next steps:
--   1. Generate CSV files: python scripts/generate_all_database_csvs.py
--   2. Import data using \COPY commands (see schema/README.md)
-- ============================================================================

