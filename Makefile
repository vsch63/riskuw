# ─────────────────────────────────────────────────────────────────────────────
# RiskUW Platform — Makefile
# Usage:  make <target>
# ─────────────────────────────────────────────────────────────────────────────

PYTHON   := ./venv/bin/python
PIP      := ./venv/bin/pip
UVICORN  := ./venv/bin/uvicorn
PYTEST   := ./venv/bin/pytest
APP_DIR  := backend

.PHONY: help install dev test test-unit test-api lint fmt \
        migrate seed-demo create-tenant create-user \
        build-frontend deploy backup db-shell \
        vault-bootstrap vault-rotate audit-verify restore-drill

help:           ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ── Setup ─────────────────────────────────────────────────────────────────────

install:        ## Create venv and install all Python dependencies
	python3 -m venv venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@echo "✅  Backend venv ready. Run: source venv/bin/activate"

install-fe:     ## Install frontend npm dependencies
	cd frontend && npm install

# ── Development ───────────────────────────────────────────────────────────────

dev:            ## Start FastAPI with hot-reload (dev mode)
	cd $(APP_DIR) && $(UVICORN) main:app --host 127.0.0.1 --port 8000 --reload

dev-fe:         ## Start Vite dev server (frontend)
	cd frontend && npm run dev

dev-all:        ## Start both backend + frontend (requires two terminals or use tmux)
	@echo "Run in separate terminals:"
	@echo "  Terminal 1: make dev"
	@echo "  Terminal 2: make dev-fe"

# ── Testing ───────────────────────────────────────────────────────────────────

test:           ## Run all tests
	cd $(APP_DIR) && $(PYTEST) tests/ -v

test-unit:      ## Run unit tests only (no DB required)
	cd $(APP_DIR) && $(PYTEST) tests/test_evaluate.py tests/test_reinsurance.py \
	  -v -k "not api"

test-api:       ## Run API integration tests (requires running DB)
	cd $(APP_DIR) && $(PYTEST) tests/ -v -k "api or client"

test-auth:      ## Run auth tests only
	cd $(APP_DIR) && $(PYTEST) tests/test_auth.py -v

test-cov:       ## Run tests with coverage report
	cd $(APP_DIR) && $(PYTEST) tests/ --cov=. --cov-report=html --cov-report=term-missing
	@echo "Coverage report: $(APP_DIR)/htmlcov/index.html"

test-integration: ## Run Tier1 compliance integration tests
	cd $(APP_DIR) && $(PYTEST) tests/test_tier1_compliance_integration.py -v

test-tier1:     ## Run all Tier1 compliance tests (consent, erasure, retention, audit, rate-limit)
	cd $(APP_DIR) && $(PYTEST) tests/test_consent.py tests/test_erasure_engine.py tests/test_retention_engine.py tests/test_audit_integrity.py tests/test_audit_tenant_access.py tests/test_siem_export.py tests/test_rate_limit.py tests/test_tier1_compliance_integration.py -v

# ── Code quality ──────────────────────────────────────────────────────────────

lint:           ## Run ruff linter
	$(PYTHON) -m ruff check $(APP_DIR)/

fmt:            ## Auto-format with ruff
	$(PYTHON) -m ruff format $(APP_DIR)/

typecheck:      ## Run mypy type checks
	$(PYTHON) -m mypy $(APP_DIR)/ --ignore-missing-imports

# ── Database ──────────────────────────────────────────────────────────────────

# Edit Makefile, find the migrate target and replace it:
migrate:
	@for f in migrations/V*.sql; do \
	  echo "Applying $$f..."; \
	  psql "$$DATABASE_URL" -f "$$f"; \
	done
	@echo "✅  Migrations complete"

migrate-v002:   ## Apply only V002 (RI cession trigger)
	psql "$$DATABASE_URL" -f migrations/V002__ri_cession_trigger.sql

ci-test:        ## Fresh-DB CI run: migrate + seed + full suite (mirrors GitHub Actions)
	@docker exec riskuw_postgres psql -U uw_user -d postgres \
	  -c "DROP DATABASE IF EXISTS riskuw_ci;" >/dev/null
	@docker exec riskuw_postgres psql -U uw_user -d postgres \
	  -c "CREATE DATABASE riskuw_ci OWNER uw_user;" >/dev/null
	@for f in migrations/V*.sql; do \
	  echo "-- $$f"; \
	  docker exec -i riskuw_postgres psql -U uw_user -d riskuw_ci -v ON_ERROR_STOP=1 < "$$f" || exit 1; \
	done
	@DATABASE_URL="postgresql://uw_user:$${DB_PASSWORD:-uw_password_change_in_prod}@localhost:5433/riskuw_ci" \
	  $(shell [ -x venv/bin/python ] && echo venv/bin/python || echo python3) scripts/ci/seed_test_db.py
	@TEST_DATABASE_URL="postgresql://uw_user:$${DB_PASSWORD:-uw_password_change_in_prod}@localhost:5433/riskuw_ci" \
	  TEST_USERNAME=admin TEST_PASSWORD=TestPass123! \
	  JWT_SECRET=$${JWT_SECRET:-ci-test-secret-change-me} \
	  REDIS_URL=redis://localhost:6380/0 \
	  ENVIRONMENT=test \
	  PYTHONPATH=/opt/riskuw \
	  $(shell [ -x venv/bin/pytest ] && echo venv/bin/pytest || echo "python3 -m pytest") \
	  $(APP_DIR)/tests/ -q

schema-drift-audit:  ## Audit dev DB schema vs canonical (migrations) schema
	@$(shell [ -x venv/bin/python ] && echo venv/bin/python || echo python3) \
	  scripts/ci/audit_schema_drift.py

db-shell:       ## Open psql shell to the configured database
	psql "$$DATABASE_URL"

backup:         ## Backup database to backups/ directory
	./scripts/db/backup.sh

restore-drill:  ## DRY-RUN: newest backup → throwaway DB → verify → drop (no prod data touched)
	@echo "== Restore drill =="
	@rm -f /tmp/riskuw_drill.sql.gz
	@NEWEST=$$(ls -1t backups/riskuw_*.sql.gz 2>/dev/null | head -1); \
	if [ -n "$$NEWEST" ]; then \
	  cp "$$NEWEST" /tmp/riskuw_drill.sql.gz; \
	  echo "Using host backup: $$NEWEST"; \
	else \
	  echo "No host backups — pulling newest from riskuw_backups volume"; \
	  docker compose exec -T backup-cron sh -c 'ls -1t /backups/riskuw_*.sql.gz 2>/dev/null | head -1' > /tmp/riskuw_drill_name.txt; \
	  F=$$(cat /tmp/riskuw_drill_name.txt); \
	  [ -n "$$F" ] || (echo "No backups found in the volume either — run 'make backup' first."; exit 1); \
	  docker compose exec -T backup-cron sh -c "cat '$$F'" > /tmp/riskuw_drill.sql.gz; \
	  echo "Using volume backup: $$F"; \
	fi
	@gzip -t /tmp/riskuw_drill.sql.gz && echo "  (integrity check passed)"
	@echo "Creating throwaway database riskuw_restore_drill…"
	docker exec riskuw_postgres psql -U $${DB_USER:-uw_user} -d postgres -c "DROP DATABASE IF EXISTS riskuw_restore_drill;" >/dev/null
	docker exec riskuw_postgres psql -U $${DB_USER:-uw_user} -d postgres -c "CREATE DATABASE riskuw_restore_drill OWNER $${DB_USER:-uw_user};" >/dev/null
	@echo "Restoring into riskuw_restore_drill (single transaction…)"
	zcat /tmp/riskuw_drill.sql.gz | docker exec -i riskuw_postgres psql -U $${DB_USER:-uw_user} -d riskuw_restore_drill -v ON_ERROR_STOP=1 -q -1
	@echo "Verifying restored database…"
	@docker exec riskuw_postgres psql -U $${DB_USER:-uw_user} -d riskuw_restore_drill -t -c "SELECT count(*) AS public_tables FROM pg_tables WHERE schemaname='public';"
	@docker exec riskuw_postgres psql -U $${DB_USER:-uw_user} -d riskuw_restore_drill -t -c "SELECT pg_size_pretty(pg_database_size('riskuw_restore_drill'));"
	@docker exec riskuw_postgres psql -U $${DB_USER:-uw_user} -d postgres -c "DROP DATABASE IF EXISTS riskuw_restore_drill;" >/dev/null
	@rm -f /tmp/riskuw_drill.sql.gz /tmp/riskuw_drill_name.txt
	@echo "✅  Restore drill PASSED — newest backup restores cleanly."

vault-bootstrap: ## Provision Vault (KV v2 + AppRole) — run after `docker compose up -d vault`
	@echo "Booting Vault (first run auto-initializes + unseals)..."
	docker compose up -d vault
	@echo "Waiting for Vault healthcheck..."
	@until docker compose exec vault vault status >/dev/null 2>&1; do sleep 2; done
	@echo "Running one-shot provisioning..."
	docker compose run --rm vault-init
	@echo
	@echo "✅  Vault provisioned. Copy VAULT_ROLE_ID / VAULT_SECRET_ID from:"
	@echo "    docker compose exec vault cat /vault/file/approle.env"
	@echo "    into /opt/riskuw/.env, then restart the stack (make deploy or compose restart)."

vault-rotate:   ## Rotate the AppRole secret_id (run after bootstrap)
	@echo "Rotating AppRole secret for role riskuw-app..."
	docker compose exec -T vault /vault/scripts/rotate-approle.sh
	@echo
	@echo "✅  New secret written inside the vault container."
	@echo "    Fetch it:  docker compose exec vault cat /vault/file/approle.env"
	@echo "    Then update .env VAULT_SECRET_ID and restart (make deploy)."

audit-verify:   ## Verify audit_trail hash-chain integrity
	@echo "== Audit chain integrity check =="
	@DATABASE_URL="$${DATABASE_URL}" \
	  $(shell [ -x venv/bin/python ] && echo venv/bin/python || echo python3) \
	  scripts/admin/verify_audit_chain.py

# ── Bootstrap ─────────────────────────────────────────────────────────────────

create-tenant:  ## Create a new tenant (prompts for name/code/email)
	$(PYTHON) scripts/admin/create_tenant.py

create-tenant-demo: ## Create demo tenant with default values
	$(PYTHON) scripts/admin/create_tenant.py --demo

create-user:    ## Create a user (set TENANT_ID env var first)
	@test -n "$$TENANT_ID" || (echo "❌  Set TENANT_ID=<uuid> first"; exit 1)
	$(PYTHON) scripts/admin/create_user.py \
	  --username admin \
	  --email admin@riskuw.online \
	  --password "ChangeMe123!" \
	  --role admin \
	  --tenant-id "$$TENANT_ID" \
	  --mfa

seed-demo:      ## Seed demo products and decisions (set TENANT_ID env var first)
	@test -n "$$TENANT_ID" || (echo "❌  Set TENANT_ID=<uuid> first"; exit 1)
	$(PYTHON) scripts/db/seed_demo_data.py --tenant-id "$$TENANT_ID"

bootstrap:      ## Full bootstrap: create demo tenant + admin user + seed data
	@echo "Step 1/3: Creating demo tenant..."
	$(PYTHON) scripts/admin/create_tenant.py --demo 2>&1 | tee /tmp/riskuw_tenant.txt
	@TENANT_ID=$$(grep "DEFAULT_TENANT_ID=" /tmp/riskuw_tenant.txt | cut -d= -f2); \
	  echo "Step 2/3: Creating admin user (tenant=$$TENANT_ID)..."; \
	  $(PYTHON) scripts/admin/create_user.py \
	    --username admin --email admin@riskuw.online \
	    --password "ChangeMe123!" --role admin \
	    --tenant-id "$$TENANT_ID"; \
	  echo "Step 3/3: Seeding demo data..."; \
	  $(PYTHON) scripts/db/seed_demo_data.py --tenant-id "$$TENANT_ID"; \
	  echo "✅  Bootstrap complete. Visit http://localhost:8000/docs"

# ── Frontend ──────────────────────────────────────────────────────────────────

build-frontend: ## Build React frontend for production
	cd frontend && npm run build
	@echo "✅  Frontend built → frontend/dist/"

deploy-frontend: build-frontend ## Build and copy to nginx root
	sudo rsync -a --delete frontend/dist/ /var/www/riskuw/
	sudo nginx -t && sudo systemctl reload nginx
	@echo "✅  Frontend deployed"

# ── Production deploy ─────────────────────────────────────────────────────────

deploy:         ## Full production deploy (backend + frontend)
	./scripts/deploy/deploy.sh

deploy-be:      ## Backend only deploy
	./scripts/deploy/deploy.sh --skip-fe

deploy-fe:      ## Frontend only deploy
	./scripts/deploy/deploy.sh --skip-be

logs:           ## Tail FastAPI logs
	sudo journalctl -u riskuw-api -f

status:         ## Check service status
	sudo systemctl status riskuw-api
	@echo "---"
	curl -s http://127.0.0.1:8000/health | python3 -m json.tool
