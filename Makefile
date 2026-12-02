.PHONY: all install run test test-db lint format demo demo-down etl load api docker clean help

DEMO_PG_PASS ?= demo_postgres_pass
DEMO_API_KEYS ?= demo-read:read_only,demo-analyst:analyst,demo-admin:admin
DEMO_DB_PORT ?= 5432
DEMO_API_PORT ?= 8000

all: run

install:
	python3 -m pip install --upgrade pip && python3 -m pip install -r requirements-dev.txt

run:
	bash run_all.sh

test:
	pytest -v

test-db:
	createdb ledgerflow_test_db 2>/dev/null || true
	psql -d ledgerflow_test_db -f sql/schema/create_tables.sql

lint:
	ruff check .

format:
	black .
	ruff check --fix .

etl:
	python3 scripts/run_pipeline.py

load:
	python3 scripts/load_postgres.py

api:
	uvicorn scripts.api:app --host 0.0.0.0 --port 8000 --reload

docker:
	docker compose up --build -d

demo:
	@mkdir -p data logs
	DB_PORT="$(DEMO_DB_PORT)" API_PORT="$(DEMO_API_PORT)" POSTGRES_PASSWORD="$(DEMO_PG_PASS)" API_KEYS="$(DEMO_API_KEYS)" docker compose up --build -d postgres api
	DB_PORT="$(DEMO_DB_PORT)" API_PORT="$(DEMO_API_PORT)" POSTGRES_PASSWORD="$(DEMO_PG_PASS)" API_KEYS="$(DEMO_API_KEYS)" docker compose --profile etl run --rm etl sh -c "\
		python3 scripts/generate_synthetic_data.py --scale 50000 --seed 42 && \
		python3 scripts/run_pipeline.py && \
		python3 scripts/load_postgres.py --analytics"
	@echo "Waiting for API /health/ready on port $(DEMO_API_PORT)..."
	@i=0; while [ $$i -lt 30 ]; do \
		if python3 -c "import json, urllib.request; d=json.loads(urllib.request.urlopen('http://127.0.0.1:$(DEMO_API_PORT)/health/ready', timeout=3).read()); assert d.get('status')=='ready' and d.get('database_connected'); print('API ready:', json.dumps(d))" 2>/dev/null; then \
			break; \
		fi; \
		i=$$((i + 1)); \
		if [ $$i -eq 30 ]; then echo "Timed out waiting for /health/ready"; exit 1; fi; \
		sleep 2; \
	done
	@echo ""
	@echo "LedgerFlow demo is live!"
	@echo "  Dashboard    : http://localhost:$(DEMO_API_PORT)/"
	@echo "  Audit Report : http://localhost:$(DEMO_API_PORT)/audit-report"
	@echo "  Swagger Docs : http://localhost:$(DEMO_API_PORT)/docs"
	@echo "  Health Check : http://localhost:$(DEMO_API_PORT)/health/ready"

demo-down:
	DB_PORT="$(DEMO_DB_PORT)" API_PORT="$(DEMO_API_PORT)" POSTGRES_PASSWORD="$(DEMO_PG_PASS)" API_KEYS="$(DEMO_API_KEYS)" docker compose --profile etl down -v

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

aws-upload:
	python3 cloud_aws/s3_uploader.py

aws-glue:
	python3 cloud_aws/glue_banking_etl.py

aws-flink:
	python3 cloud_aws/flink_transaction_processor.py

aws-pipeline:
	python3 cloud_aws/run_cloud_pipeline.py --flink

aws-secure:
	python3 cloud_aws/secure_ingest.py

help:
	@echo "LedgerFlow: Modern Banking Data Platform - Available Commands:"
	@echo "  make install      - Upgrade pip and install dev dependencies (requirements-dev.txt)"
	@echo "  make run          - Run unit tests and full 10-dataset ETL pipeline"
	@echo "  make test         - Run pytest test suite"
	@echo "  make test-db      - Initialize local PostgreSQL test database schema"
	@echo "  make lint         - Run ruff linter across codebase"
	@echo "  make format       - Format code with black and ruff"
	@echo "  make etl          - Run the master ETL pipeline across all 10 datasets"
	@echo "  make load         - Bulk load curated data into PostgreSQL data warehouse"
	@echo "  make aws-upload   - Ingest raw banking CSVs to AWS S3 Data Lake (Bronze)"
	@echo "  make aws-glue     - Run local pandas/boto3 S3 ETL reference simulation"
	@echo "  make aws-flink    - Run local Python stream-processing reference simulation"
	@echo "  make aws-pipeline - Run AWS S3 upload + local reference simulations"
	@echo "  make api          - Start FastAPI REST service on http://localhost:8000"
	@echo "  make docker       - Build and run PostgreSQL + API in Docker containers"
	@echo "  make demo         - Boot Postgres 16 + API, generate 50k rows, run ETL & load in Docker"
	@echo "  make demo-down    - Stop demo containers and remove demo volumes"
	@echo "  make clean        - Clean cache directories"
