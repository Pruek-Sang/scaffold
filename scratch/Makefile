# =============================================================================
# Makefile — Unified Command Interface (Industry Standard)
# =============================================================================

.PHONY: help dev build test lint clean deploy

# === Development ===
dev: ## Start all services in development mode
	docker-compose up --build

dev-backend: ## Start backend only
	cd src/backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8080

dev-frontend: ## Start frontend only
	cd src/frontend && npm run dev

# === Build ===
build: ## Build all Docker images
	docker-compose build

build-backend: ## Build backend image
	docker build -t scaffold-backend -f src/deploy/docker/Dockerfile.backend .

build-frontend: ## Build frontend image
	docker build -t scaffold-frontend -f src/deploy/docker/Dockerfile.frontend .

# === Test ===
test: ## Run all tests
	cd src/backend && pytest tests/ -v
	cd src/frontend && npm test

test-backend: ## Run backend tests only
	cd src/backend && pytest tests/ -v --cov=app --cov-report=term

test-frontend: ## Run frontend tests only
	cd src/frontend && npm test -- --coverage

# === Lint & Format ===
lint: ## Lint all code
	cd src/backend && ruff check app/ && mypy app/
	cd src/frontend && npx eslint src/ && npx prettier --check src/

format: ## Format all code
	cd src/backend && ruff format app/
	cd src/frontend && npx prettier --write src/

# === Database ===
db-migrate: ## Run database migrations
	cd src/database && alembic upgrade head

db-rollback: ## Rollback last migration
	cd src/database && alembic downgrade -1

db-seed: ## Seed database with sample data
	cd src/database && python scripts/seed.py

# === Deploy ===
deploy: ## Deploy to production (Kubernetes)
	kubectl apply -f src/deploy/kubernetes/

# === Utility ===
clean: ## Clean build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
	find . -type f -name '*.pyc' -delete 2>/dev/null; true
	rm -rf src/frontend/dist/ src/frontend/.next/ 2>/dev/null; true

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
