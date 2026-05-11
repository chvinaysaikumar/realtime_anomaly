-- =============================================================================
-- Database Schema
-- Real-Time Network Traffic Anomaly Detection System
-- Version: 1.0.0
-- =============================================================================

-- This file is automatically loaded by PostgreSQL on first startup
-- It contains the complete database schema for the anomaly detection system

\echo 'Loading database schema...'

-- Import initialization script
\i /docker-entrypoint-initdb.d/02_init_postgres.sql

\echo 'Schema loaded successfully!'

