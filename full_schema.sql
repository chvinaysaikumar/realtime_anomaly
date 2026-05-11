-- =============================================================================
-- Real-Time Network Traffic Anomaly Detection System
-- Full Database Schema
-- =============================================================================

BEGIN;

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Set timezone to UTC standard
SET timezone = 'UTC';

-- ---------------------------------------------------------------------
-- 1. Custom ENUM Types
-- ---------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE alert_severity AS ENUM ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE alert_status AS ENUM ('NEW', 'ACKNOWLEDGED', 'INVESTIGATING', 'RESOLVED', 'FALSE_POSITIVE');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE protocol_type AS ENUM ('TCP', 'UDP', 'HTTP', 'DNS', 'ICMP', 'OTHER');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- ---------------------------------------------------------------------
-- 2. Table: anomaly_detections
-- Stores every single event detected by ADE (high volume)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS anomaly_detections (
                                                  detection_id VARCHAR(100) PRIMARY KEY,
                                                  timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                  anomaly_type VARCHAR(100) NOT NULL,
                                                  severity alert_severity NOT NULL,
                                                  confidence_score DOUBLE PRECISION NOT NULL,
                                                  source_ip INET NOT NULL,
                                                  destination_ip INET NOT NULL,
                                                  source_port INTEGER,
                                                  destination_port INTEGER,
                                                  protocol protocol_type NOT NULL,
                                                  dfa_state VARCHAR(50),
                                                  dfa_violation BOOLEAN DEFAULT FALSE,
                                                  ml_predictions JSONB,
                                                  feature_vector JSONB,
                                                  model_name VARCHAR(255),
                                                  metadata JSONB,
                                                  created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 3. Table: alerts
-- Stores actionable alerts for the dashboard (lower volume)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
                                      alert_id VARCHAR(100) PRIMARY KEY,
                                      timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                      severity alert_severity NOT NULL,
                                      title VARCHAR(255) NOT NULL,
                                      description TEXT,
                                      source_ip INET,
                                      destination_ip INET,
                                      source_port INTEGER,
                                      destination_port INTEGER,
                                      protocol protocol_type,
                                      anomaly_type VARCHAR(100),
                                      confidence_score DOUBLE PRECISION,
                                      dfa_violation BOOLEAN DEFAULT FALSE,
                                      model_name VARCHAR(255),
                                      feature_importance JSONB,
                                      status alert_status DEFAULT 'NEW',
                                      acknowledged_at TIMESTAMPTZ,
                                      acknowledged_by VARCHAR(100),
                                      resolved_at TIMESTAMPTZ,
                                      resolved_by VARCHAR(100),
                                      resolution_notes TEXT,
                                      metadata JSONB,
                                      tags TEXT[],
                                      created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                                      updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 4. Table: packet_flows (Optional, but good for history)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS packet_flows (
                                            flow_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                                            start_time TIMESTAMPTZ NOT NULL,
                                            end_time TIMESTAMPTZ,
                                            source_ip INET NOT NULL,
                                            destination_ip INET NOT NULL,
                                            source_port INTEGER,
                                            destination_port INTEGER,
                                            protocol protocol_type NOT NULL,
                                            packet_count INTEGER DEFAULT 0,
                                            byte_count BIGINT DEFAULT 0,
                                            is_anomalous BOOLEAN DEFAULT FALSE,
                                            created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                                            updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 5. Table: system_metrics
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS system_metrics (
                                              timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                              service_name VARCHAR(100) NOT NULL,
                                              cpu_usage DOUBLE PRECISION,
                                              memory_usage_mb DOUBLE PRECISION,
                                              packets_processed INTEGER,
                                              avg_processing_time_ms DOUBLE PRECISION,
                                              custom_metrics JSONB,
                                              PRIMARY KEY (timestamp, service_name)
);

-- ---------------------------------------------------------------------
-- 6. Indexes for Performance
-- ---------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_anomaly_timestamp ON anomaly_detections (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_anomaly_severity ON anomaly_detections (severity);
CREATE INDEX IF NOT EXISTS idx_anomaly_source_ip ON anomaly_detections (source_ip);

CREATE INDEX IF NOT EXISTS idx_alerts_timestamp ON alerts (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts (severity);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts (status);

CREATE INDEX IF NOT EXISTS idx_flows_start_time ON packet_flows (start_time DESC);

-- ---------------------------------------------------------------------
-- 7. Automation Functions & Triggers
-- ---------------------------------------------------------------------

-- Function to automatically update 'updated_at' timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
    RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for alerts
DROP TRIGGER IF EXISTS update_alerts_updated_at ON alerts;
CREATE TRIGGER update_alerts_updated_at
    BEFORE UPDATE ON alerts
    FOR EACH ROW
EXECUTE FUNCTION update_updated_at_column();

-- ---------------------------------------------------------------------
-- 8. Dashboard Views
-- ---------------------------------------------------------------------

-- View: Recent Critical Alerts (Last 24 hours)
CREATE OR REPLACE VIEW recent_critical_alerts AS
SELECT alert_id, timestamp, severity, title, source_ip, anomaly_type, status
FROM alerts
WHERE severity IN ('CRITICAL', 'HIGH')
  AND timestamp > CURRENT_TIMESTAMP - INTERVAL '24 hours'
ORDER BY timestamp DESC;

-- View: Anomaly Statistics by Hour
CREATE OR REPLACE VIEW anomaly_statistics AS
SELECT
    DATE_TRUNC('hour', timestamp) as hour,
    anomaly_type,
    severity,
    COUNT(*) as count,
    AVG(confidence_score) as avg_confidence
FROM anomaly_detections
WHERE timestamp > CURRENT_TIMESTAMP - INTERVAL '7 days'
GROUP BY 1, 2, 3
ORDER BY 1 DESC;

COMMIT;