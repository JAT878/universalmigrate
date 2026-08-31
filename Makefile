.PHONY: setup dev down migrate migrate-create test lint typecheck build clean help

COMPOSE = docker compose
API_DIR = apps/api
WEB_DIR = apps/web

# ────────────────────────────────────────────────────────────────────────────
help: ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ── First-time setup ─────────────────────────────────────────────────────────
setup: ## One-time setup: copy .env, install Python deps, install Node deps
	@test -f .env || (cp .env.example .env && echo "✓ .env created — edit it before running make dev")
	@echo "Installing Python dependencies..."
	@cd $(API_DIR) && pip install -r requirements.txt -q
	@echo "Installing Node dependencies..."
	@cd $(WEB_DIR) && npm install --silent
	@echo ""
	@echo "✅ Setup complete. Run 'make dev' to start all services."

# ── Development ──────────────────────────────────────────────────────────────
dev: ## Start all services (Postgres, MySQL, SQL Server, API, Web) via docker-compose
	$(COMPOSE) up --build

dev-api: ## Start only the API in hot-reload mode (requires local Postgres)
	cd $(API_DIR) && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

dev-web: ## Start only the Next.js dev server
	cd $(WEB_DIR) && npm run dev

down: ## Stop and remove all containers
	$(COMPOSE) down

down-volumes: ## Stop containers and delete all volumes (⚠ destroys data)
	$(COMPOSE) down -v

# ── Database migrations (Alembic) ────────────────────────────────────────────
migrate: ## Apply all pending Alembic migrations
	cd $(API_DIR) && alembic upgrade head

migrate-create: ## Create a new migration: make migrate-create MSG="describe the change"
	cd $(API_DIR) && alembic revision --autogenerate -m "$(MSG)"

migrate-history: ## Show migration history
	cd $(API_DIR) && alembic history --verbose

migrate-downgrade: ## Roll back one migration
	cd $(API_DIR) && alembic downgrade -1

# ── Testing ──────────────────────────────────────────────────────────────────
test: ## Run all backend tests
	cd $(API_DIR) && python -m pytest -v

test-watch: ## Run backend tests in watch mode
	cd $(API_DIR) && python -m pytest -v --tb=short -f

# ── Quality ──────────────────────────────────────────────────────────────────
lint: ## Lint Python (ruff) and TypeScript (eslint)
	@echo "── Python lint ──────────────────────────────────────"
	cd $(API_DIR) && python -m ruff check .
	@echo "── TypeScript lint ──────────────────────────────────"
	cd $(WEB_DIR) && npm run lint

typecheck: ## Type-check TypeScript
	cd $(WEB_DIR) && npm run typecheck

format: ## Auto-format Python with ruff
	cd $(API_DIR) && python -m ruff format .

# ── Build ────────────────────────────────────────────────────────────────────
build: ## Build production Docker images
	$(COMPOSE) build

# ── Utilities ────────────────────────────────────────────────────────────────
logs: ## Tail logs from all services
	$(COMPOSE) logs -f

logs-api: ## Tail API logs
	$(COMPOSE) logs -f api

logs-web: ## Tail web logs
	$(COMPOSE) logs -f web

ps: ## Show running containers
	$(COMPOSE) ps

clean: ## Remove Python cache files
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
