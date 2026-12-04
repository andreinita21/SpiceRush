# Common tasks. Everything runs inside the uv-managed virtual environment (.venv).
.PHONY: help setup test test-integration lint format audit check-config smoke server simulate benchmark

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

setup: ## create the virtual environment from uv.lock and prepare .env
	./scripts/setup.sh

test: ## unit tests (no network)
	uv run pytest

test-integration: ## end-to-end tests against the organizers' server on SPICEBOT_TEST_URL (default localhost:8080)
	uv run pytest -m integration

lint: ## static checks
	uv run ruff check src tests
	uv run ruff format --check src tests

format: ## apply the code formatter
	uv run ruff format src tests

audit: ## list every number written in the bot's code and why it is there (docs/HARDCODING_AUDIT.md)
	uv run python -m spicebot.tools.literal_audit

check-config: ## validate and print the effective configuration (secrets masked)
	uv run spicebot check-config

smoke: ## read-only pre-flight check against the configured server
	uv run spicebot smoke

simulate: ## play one game in the local simulator and print the result sheet
	uv run spicebot simulate

benchmark: ## simulated tournament over every development scenario family in config/scenarios.toml
	uv run spicebot benchmark

server: ## start the organizers' game server locally (needs JDK >= 25 and Maven)
	mvn -f ../game-server/pom.xml spring-boot:run -Dspring-boot.run.profiles=local
