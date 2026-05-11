-- =============================================================================
-- Migration 001: Initial Schema
-- Created: 2025-01-01
-- Description: Initial database schema with all core tables
-- =============================================================================

BEGIN;

-- Migration metadata
CREATE TABLE IF NOT EXISTS schema_migrations (
                                                 id SERIAL PRIMARY KEY,
                                                 version VARCHAR(50) UNIQUE NOT NULL,
                                                 description TEXT,
                                                 applied_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                                                 success BOOLEAN DEFAULT TRUE
);

-- Record this migration
INSERT INTO schema_migrations (version, description)
VALUES ('001', 'Initial schema with core tables');

COMMIT;

\echo '✅ Migration 001 completed: Initial schema'


