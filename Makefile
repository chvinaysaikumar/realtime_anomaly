# --- Load .env file ---
# This will load variables like DB_USER, DB_NAME, DB_PASSWORD
include .env.development
export
# --- End new block ---

.PHONY: help install-py install-js install run-infra stop-infra create-topics init-db run-backend run-frontend

help:
	@echo "Makefile for RealTime_Anomaly_Detection"
	@echo ""
	@echo "Usage:"
	@echo "  make install         Install all Python and Node.js dependencies"
	@echo "  make run-infra       Start Docker containers (Postgres, Kafka, Redis)"
	@echo "  make stop-infra      Stop all Docker containers"
	@echo "  make create-topics   Create all required Kafka topics"
	@echo "  make init-db         Run the simplified schema.sql on the Docker database"
	@echo "  make run-backend     Run all local Python services and API (use after 'run-infra')"
	@echo "  make run-frontend    Run the local frontend Vite dev server"

# --- UPDATED install-py: Assumes venv is already active ---
install-py:
	@echo "--- Installing Python dependencies (assuming venv is active) ---"
	@pip install -r requirements.txt
	@pip install honcho

install-js:
	@echo "--- Installing Node.js dependencies ---"
	@cd dashboard/frontend && npm install

install: install-py install-js

run-infra:
	@echo "--- Starting Docker infrastructure (Postgres, Kafka, ZK, Redis) ---"
	@docker compose up -d

stop-infra:
	@echo "--- Stopping all Docker infrastructure ---"
	@docker compose down

create-topics:
	@echo "--- Creating Kafka Topics ---"
	@docker compose exec kafka kafka-topics --create --topic raw_packets --bootstrap-server localhost:9092 --partitions 6
	@docker compose exec kafka kafka-topics --create --topic validated_packets --bootstrap-server localhost:9092 --partitions 6
	@docker compose exec kafka kafka-topics --create --topic feature_vectors --bootstrap-server localhost:9092 --partitions 4
	@docker compose exec kafka kafka-topics --create --topic anomaly_detections --bootstrap-server localhost:9092 --partitions 4
	@docker compose exec kafka kafka-topics --create --topic alerts --bootstrap-server localhost:9092 --partitions 2
	@docker compose exec kafka kafka-topics --create --topic system_metrics --bootstrap-server localhost:9092 --partitions 2
	@docker compose exec kafka kafka-topics --create --topic model_predictions --bootstrap-server localhost:9092 --partitions 3
	@echo "--- Kafka Topics Created ---"

# --- CORRECTED init-db: Robustly copy and execute schema file ---
init-db:
	@echo "--- Initializing database (copying and applying schema) ---"
	@echo "Using credentials from .env.development"
	@docker cp apply_tables.sql postgres_db:/tmp/apply_tables.sql
	@docker compose exec -T -e PGPASSWORD=${DB_PASSWORD} postgres_db psql -U ${DB_USER} -d ${DB_NAME} -f /tmp/apply_tables.sql
	@echo "Database schema applied."

# --- UPDATED run-backend: Assumes venv is already active ---
run-backend:
	@echo "--- Starting all local Python services and API with honcho ---"
	@echo "Make sure your Procfile is created. Press Ctrl+C to stop."
	@honcho start

run-frontend:
	@echo "--- Starting frontend Vite dev server ---"
	@echo "Open http://localhost:3001 in your browser. Press Ctrl+C to stop."
	@cd dashboard/frontend && npm run dev