-- fix_db.sql
BEGIN;

-- 1. Ensure extensions exist
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 2. Create Types (These EXACT names are required by your Python code)
DO $$ BEGIN
    CREATE TYPE alert_severity AS ENUM ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE alert_status AS ENUM ('NEW', 'ACKNOWLEDGED', 'RESOLVED', 'FALSE_POSITIVE');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE protocol_type AS ENUM ('TCP', 'UDP', 'HTTP', 'DNS', 'ICMP', 'OTHER');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- 3. Create Tables matches APS service insert statements
CREATE TABLE IF NOT EXISTS anomaly_detections (
                                                  detection_id VARCHAR(255) PRIMARY KEY,
                                                  timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
                                                  anomaly_type VARCHAR(100),
                                                  severity alert_severity,
                                                  confidence_score DOUBLE PRECISION,
                                                  source_ip INET,
                                                  destination_ip INET,
                                                  source_port INTEGER,
                                                  destination_port INTEGER,
                                                  protocol protocol_type,
                                                  dfa_state VARCHAR(50),
                                                  dfa_violation BOOLEAN,
                                                  ml_predictions JSONB,
                                                  feature_vector JSONB,
                                                  model_name VARCHAR(255),
                                                  metadata JSONB,
                                                  created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS alerts (
                                      alert_id VARCHAR(255) PRIMARY KEY,
                                      timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
                                      severity alert_severity,
                                      title VARCHAR(255),
                                      description TEXT,
                                      source_ip INET,
                                      destination_ip INET,
                                      source_port INTEGER,
                                      destination_port INTEGER,
                                      protocol protocol_type,
                                      anomaly_type VARCHAR(100),
                                      confidence_score DOUBLE PRECISION,
                                      dfa_violation BOOLEAN,
                                      model_name VARCHAR(255),
                                      feature_importance JSONB,
                                      status alert_status DEFAULT 'NEW',
                                      metadata JSONB,
                                      tags TEXT[],
                                      acknowledged_at TIMESTAMP WITHOUT TIME ZONE,
                                      acknowledged_by VARCHAR(255),
                                      resolved_at TIMESTAMP WITHOUT TIME ZONE,
                                      resolved_by VARCHAR(255),
                                      created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                                      updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
);

COMMIT;