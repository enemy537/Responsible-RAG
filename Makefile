.PHONY: test test-integration lint local-models local-up local-down local-models-down local-catalog build-lambdas cloud-init cloud-plan cloud-deploy cloud-ssm-secrets

# Lint, then the unit tests (fakes and moto: no services needed).
test: lint
	cd backend && uv run pytest -q --ignore=tests/integration

# Needs `make local-up`: DynamoDB Local, Qdrant (read only) and the backend. A missing service
# skips its tests with the reason. Then the frontend type-check and production build.
test-integration:
	cd backend && uv run pytest tests/integration -q -rs
	cd frontend && npm run build

lint:
	cd backend && uv run ruff check .

# Interpolation vars: root .env (VITE_GOOGLE_CLIENT_ID for the frontend build) and the model choice.
# Resolved when the recipe runs, so a .models.env written by `local-models` is picked up.
LOCAL_COMPOSE = docker compose -f local/docker-compose.yml $$([ -f .env ] && echo --env-file .env) $$([ -f local/.models.env ] && echo --env-file local/.models.env)

local-models:
	local/models.sh up

local-up: local-models
	$(LOCAL_COMPOSE) up --build -d

local-down:
	$(LOCAL_COMPOSE) down

local-models-down:
	local/models.sh down

# One-time, after the first local-up: list the existing Qdrant KB in the sources catalogue
# (reads Qdrant, writes DynamoDB Local; no embedding, no vector writes). Safe to re-run.
local-catalog:
	cd backend && APP_ENV=local DYNAMODB__ENDPOINT_URL=http://localhost:8001 \
	  AWS_ACCESS_KEY_ID=local AWS_SECRET_ACCESS_KEY=local AWS_DEFAULT_REGION=us-east-2 \
	  uv run python ../scripts/migrate/reembed_kb.py --catalog-only --target qdrant --embedder ollama \
	  --collections kb,profiles --qdrant-url http://127.0.0.1:6333 --checkpoint-dir "$$(mktemp -d)"

build-lambdas:
	bash backend/layers/build.sh

# AWS deploy from a laptop (docs/runbooks/deploy-aws.md). Logic lives in cloud/deploy.sh.
cloud-init:
	cloud/deploy.sh init

cloud-plan:
	cloud/deploy.sh plan

cloud-deploy:
	cloud/deploy.sh deploy

cloud-ssm-secrets:
	cloud/ssm-secrets.sh
