.PHONY: help install install-dev test test-unit test-integration test-cov serve simulate clean lint format

help: ## Show this help message
	@echo "AI Receptionist — Available Commands"
	@echo "====================================="
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install the package
	pip install -e .

install-dev: ## Install with development dependencies
	pip install -e ".[dev]"

test: ## Run all tests
	pytest tests/ -v

test-unit: ## Run unit tests only
	pytest tests/unit/ -v

test-integration: ## Run integration tests only
	pytest tests/integration/ -v

test-cov: ## Run tests with coverage report
	pytest tests/ --cov=ai_receptionist --cov-report=html --cov-report=term-missing

serve: ## Start the development server with auto-reload
	ai-receptionist serve --reload

serve-prod: ## Start the production server
	ai-receptionist serve

simulate: ## Run a local text-only call simulation
	ai-receptionist simulate

config-check: ## Check all integrations are configured
	ai-receptionist config check

config-show: ## Show current configuration
	ai-receptionist config show

init: ## Run the interactive setup wizard
	ai-receptionist init

ngrok: ## Start ngrok tunnel
	ai-receptionist ngrok

clean: ## Remove build artifacts and cache
	rm -rf __pycache__ .pytest_cache htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -f receptionist.db

lint: ## Run linting (ruff if available, else basic check)
	@if command -v ruff >/dev/null 2>&1; then \
		ruff check src/ tests/; \
	else \
		python -m py_compile src/ai_receptionist/*.py src/ai_receptionist/**/*.py && echo "Syntax OK"; \
	fi

format: ## Format code with ruff or black
	@if command -v ruff >/dev/null 2>&1; then \
		ruff format src/ tests/; \
	elif command -v black >/dev/null 2>&1; then \
		black src/ tests/; \
	else \
		echo "Install ruff or black for formatting"; \
	fi

db-reset: ## Reset the SQLite database (WARNING: deletes all data)
	rm -f receptionist.db
	@echo "Database reset. Will be recreated on next server start."

docker-build: ## Build Docker image
	docker build -t ai-receptionist .

docker-run: ## Run in Docker (requires .env file)
	docker run --env-file .env -p 8000:8000 ai-receptionist
