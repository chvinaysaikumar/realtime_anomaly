-- =============================================================================
-- Migration 002: Additional Performance Indexes
-- Created: 2025-01-02
-- Description: Add composite and GIN indexes for improved query performance
-- =============================================================================

BEGIN;

\echo 'Applying migration 002: Additional performance indexes...'

-- =============================================================================
-- Composite Indexes for Common Query Patterns
-- =============================================================================

-- Alerts: timestamp + severity (for dashboard queries)
CREATE INDEX IF NOT EXISTS idx_alerts_timestamp_severity
    ON alerts(timestamp DESC, severity);

-- Alerts: status + timestamp (for active alerts)
CREATE INDEX IF NOT EXISTS idx_alerts_status_timestamp
    ON alerts(status, timestamp DESC)
    WHERE status IN ('NEW', 'ACKNOWLEDGED', 'INVESTIGATING');

-- Anomaly detections: source_ip + timestamp (for IP-based queries)
CREATE INDEX IF NOT EXISTS idx_anomaly_source_timestamp
    ON anomaly_detections(source_ip, timestamp DESC);

-- Anomaly detections: protocol + severity (for protocol analysis)
CREATE INDEX IF NOT EXISTS idx_anomaly_protocol_severity
    ON anomaly_detections(protocol, severity, timestamp DESC);

-- Packet flows: source + destination (for flow lookup)
CREATE INDEX IF NOT EXISTS idx_flows_src_dst
    ON packet_flows(source_ip, destination_ip, protocol);

\echo '✅ Composite indexes created'

-- =============================================================================
-- GIN Indexes for JSONB Columns
-- =============================================================================

-- Alerts metadata search
CREATE INDEX IF NOT EXISTS idx_alerts_metadata_gin
    ON alerts USING GIN (metadata);

-- Alerts tags search
CREATE INDEX IF NOT EXISTS idx_alerts_tags_gin
    ON alerts USING GIN (tags);

-- Anomaly detections ML predictions search
CREATE INDEX IF NOT EXISTS idx_anomaly_predictions_gin
    ON anomaly_detections USING GIN (ml_predictions);

-- Anomaly detections feature vector search
CREATE INDEX IF NOT EXISTS idx_anomaly_features_gin
    ON anomaly_detections USING GIN (feature_vector);

-- Packet flows state history search
CREATE INDEX IF NOT EXISTS idx_flows_state_history_gin
    ON packet_flows USING GIN (state_history);

-- System metrics custom metrics search
CREATE INDEX IF NOT EXISTS idx_metrics_custom_gin
    ON system_metrics USING GIN (custom_metrics);

\echo '✅ GIN indexes created'

-- =============================================================================
-- Partial Indexes for Specific Queries
-- =============================================================================

-- Active anomalous flows only
CREATE INDEX IF NOT EXISTS idx_flows_anomalous
    ON packet_flows(start_time DESC)
    WHERE is_anomalous = TRUE;

-- Recent high severity anomalies
CREATE INDEX IF NOT EXISTS idx_anomaly_recent_high
    ON anomaly_detections(timestamp DESC)
    WHERE severity IN ('HIGH', 'CRITICAL')
    AND timestamp > CURRENT_TIMESTAMP - INTERVAL '7 days';

-- Unresolved alerts
CREATE INDEX IF NOT EXISTS idx_alerts_unresolved
    ON alerts(timestamp DESC)
    WHERE status NOT IN ('RESOLVED', 'FALSE_POSITIVE');

\echo '✅ Partial indexes created'

-- =============================================================================
-- Expression Indexes for Common Calculations
-- =============================================================================

-- Date-based queries (hourly aggregation)
CREATE INDEX IF NOT EXISTS idx_anomaly_hour
    ON anomaly_detections(DATE_TRUNC('hour', timestamp));

-- Date-based queries (daily aggregation)
CREATE INDEX IF NOT EXISTS idx_alerts_date
    ON alerts(DATE_TRUNC('day', timestamp));

\echo '✅ Expression indexes created'

-- =============================================================================
-- Text Search Indexes
-- =============================================================================

-- Full-text search on alert titles and descriptions
CREATE INDEX IF NOT EXISTS idx_alerts_title_trgm
    ON alerts USING GIN (title gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_alerts_description_trgm
    ON alerts USING GIN (description gin_trgm_ops);

\echo '✅ Text search indexes created'

-- Record migration
INSERT INTO schema_migrations (version, description)
VALUES ('002', 'Additional performance indexes (composite, GIN, partial, expression, text)');

-- Analyze tables to update statistics
ANALYZE alerts;
ANALYZE anomaly_detections;
ANALYZE packet_flows;
ANALYZE system_metrics;
ANALYZE audit_log;

\echo '✅ Table statistics updated'

COMMIT;

\echo ''
\echo '============================================================================='
\echo '✅ Migration 002 completed: Additional performance indexes'
\echo '============================================================================='
\echo ''
\echo 'Summary:'
\echo '  - Composite indexes: 5'
\echo '  - GIN indexes: 6'
\echo '  - Partial indexes: 3'
\echo '  - Expression indexes: 2'
\echo '  - Text search indexes: 2'
\echo '  Total new indexes: 18'
\echo '============================================================================='


