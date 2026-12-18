COMPOSE = docker compose -f infra/docker-compose.yml --env-file .env
ROSLYN_IMAGE ?= lma-roslyn:2

.PHONY: install up down logs lint fmt typecheck test test-int verify demo ui roslyn roslyn-fixture phpstan rector yarp-check opt-image ui-sidecar eval-week3 eval-gemini eval-heldout eval-heldout2 eval-heldout3 eval-weakened eval-weakened-smoke eval-paths eval-heldout4 eval-heldout5 eval-heldout6 eval-smoke eval-replay eval-gate

install:   ## Create .venv and install all deps
	uv sync

up:        ## Start Neo4j + Postgres
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:      ## Unit tests (no services needed)
	uv run pytest

test-int:  ## Integration tests (needs `make up`)
	uv run pytest -m integration

verify: lint typecheck test

demo:      ## Demo slice: ingest + the 4 demo questions via the LangGraph workflow (ARGS="--worker generic --model openai:gpt-5.1" for a model swap)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma demo $(ARGS)

ui:        ## Demo web page (live workflow runs, golden cases, cited source) on http://127.0.0.1:8420
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma ui $(ARGS)

eval-week3: ## Week 3 eval set, 62 cases (MODEL=claude-sonnet-5-5 MAX_COST=12; ARGS="--only demo" etc.)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/dev/week3.yaml --checkpointer memory --model $(or $(MODEL),claude-opus-5-5) --max-cost $(or $(MAX_COST),12) $(ARGS)

eval-gemini: ## Week 3 set on Gemini (generic worker, pinned gemini-4-neon; needs GEMINI_API_KEY, else skipped). REPEATS=2 MAX_COST=10 ARGS=...
	uv run lma eval --cases lma/evals/dev/week3.yaml --checkpointer memory --worker generic --model $(or $(MODEL),gemini) --repeats $(or $(REPEATS),1) --max-cost $(or $(MAX_COST),10) --out runs/eval-gemini.json $(ARGS)

eval-heldout: ## Held-out set, 25 cases, 3 passes (MODEL=claude-sonnet-5-5 WORKER=claude_sdk|generic REPEATS=3 MAX_COST=8)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(ARGS)

eval-heldout2: ## Second held-out set, 16 fresh cases, 3 passes (same variables as eval-heldout)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout2.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(ARGS)

eval-heldout3: ## Third held-out set, 16 fresh multi-part cases, 3 passes (same variables as eval-heldout)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout3.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(ARGS)

eval-heldout4: ## Fourth held-out set, 16 fresh cases on statement details, 3 passes (same variables as eval-heldout)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout4.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(ARGS)

eval-heldout5: ## Fifth held-out set, 12 fresh cases written before the retry-prompt change, 3 passes (same variables as eval-heldout)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout5.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(if $(OUT),--out $(OUT)) $(ARGS)

eval-heldout6: ## Sixth held-out set, 12 fresh cases: the final agent's RUN-ONCE result (already run on 18 Dec; do not run again to report a number, see lma/evals/heldout/README.md)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout6.yaml --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-sonnet-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),8) $(if $(OUT),--out $(OUT)) $(ARGS)

eval-weakened: ## Weakened agent: Haiku with retrieval tools taken away, fourth held-out set, 3 passes (WITHOUT="search_code read_cited_source" CASES=... OUT=...); scores must drop (EVALS.md)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases $(or $(CASES),lma/evals/heldout/heldout4.yaml) --checkpointer memory --worker $(or $(WORKER),claude_sdk) --model $(or $(MODEL),claude-haiku-5-5) --repeats $(or $(REPEATS),3) --max-cost $(or $(MAX_COST),4) $(foreach t,$(or $(WITHOUT),search_code read_cited_source),--without-tool $(t)) $(if $(OUT),--out $(OUT)) $(ARGS)

eval-weakened-smoke: ## Quick weakened-agent check: 6 sampled cases of the fourth held-out set on Haiku, once with all tools and once without search_code + read_cited_source; the second score must be clearly lower (SAMPLE=6 SEED=1)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout4.yaml --sample $(or $(SAMPLE),6) --seed $(or $(SEED),1) --checkpointer memory --model $(or $(MODEL),claude-haiku-5-5) --max-cost $(or $(MAX_COST),1) --out $(or $(OUTDIR),runs)/weakened-smoke-full.json
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout4.yaml --sample $(or $(SAMPLE),6) --seed $(or $(SEED),1) --checkpointer memory --model $(or $(MODEL),claude-haiku-5-5) --max-cost $(or $(MAX_COST),1) --without-tool search_code --without-tool read_cited_source --out $(or $(OUTDIR),runs)/weakened-smoke-weakened.json
	uv run lma eval-paths $(or $(OUTDIR),runs)/weakened-smoke-full.json $(or $(OUTDIR),runs)/weakened-smoke-weakened.json

eval-smoke: ## Live smoke eval: the 5 demo cases of the second held-out set on Haiku, about 2 minutes (needs `make up` + `lma ingest demo-targets`)
	env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma eval --cases lma/evals/heldout/heldout2.yaml --only demo --checkpointer memory --model $(or $(MODEL),claude-haiku-5-5) --max-cost $(or $(MAX_COST),0.5) $(ARGS)

eval-replay: ## Offline: score every committed held-out answer again with the checks as they are now (no model, no graph, no checkout)
	uv run lma eval-replay $(or $(RESULTS),$(wildcard docs/evidence/evals/week3-heldout/*3x25.json) $(wildcard docs/evidence/evals/week3-heldout2/*3x16.json) $(wildcard docs/evidence/evals/week3-heldout3/before-*3x16.json) $(wildcard docs/evidence/evals/week3-heldout4/*-5-5-3x16.json) $(wildcard docs/evidence/evals/week3-heldout5/*-5-5-3x12.json) $(wildcard docs/evidence/evals/week3-heldout6/*-5-5-3x12.json))

eval-paths: ## Offline: path checks on the tool calls saved with every committed held-out and weakened-agent trial (right tools, order, no repeats; rules in lma/evals/paths.py)
	uv run lma eval-paths $(or $(RESULTS),$(wildcard docs/evidence/evals/week3-heldout/*3x25.json) $(wildcard docs/evidence/evals/week3-heldout2/*3x16.json) $(wildcard docs/evidence/evals/week3-heldout3/before-*3x16.json) $(wildcard docs/evidence/evals/week3-heldout4/*-5-5-3x16.json) $(wildcard docs/evidence/evals/week3-heldout5/*-5-5-3x12.json) $(wildcard docs/evidence/evals/week3-heldout6/*-5-5-3x12.json) $(wildcard docs/evidence/evals/week3-weakened/*3x16.json)) $(ARGS)

eval-gate: ## Offline regression gate: floors in lma/evals/gate.yaml; exit 1 when one is broken
	uv run lma eval-gate

roslyn:    ## Build the .NET (Roslyn) parser sidecar image, $(ROSLYN_IMAGE) (Docker only; protocol 2 = one node per overload)
	docker build -t $(ROSLYN_IMAGE) infra/sidecars/roslyn

phpstan:   ## Build the PHPStan sidecar image (strict rules), lma-phpstan:2 (Docker only)
	docker build -t lma-phpstan:2 infra/sidecars/phpstan

rector:   ## Build the Rector sidecar image (dry-run upgrade review), lma-rector:2 (Docker only)
	docker build -t lma-rector:2 infra/sidecars/rector

yarp-check:  ## Build the YARP config check image (.NET 10 + YARP), lma-yarp-check:1
	docker build -t lma-yarp-check:1 infra/yarp-check

opt-image: ## Build the optimization serving sandbox image (redis + AES-GCM), lma-python-opt:3.12
	docker build -t lma-python-opt:3.12 infra/sidecars/optimize

ui-sidecar: ## Build the F1 sidecar image (node 22, React/TS/Vite, Playwright), lma-ui:1
	docker build -t lma-ui:1 infra/sidecars/ui

roslyn-fixture: roslyn  ## Re-record the sidecar output the .NET unit tests use
	docker run --rm --pull never --network none -v "$(CURDIR)/tests/fixtures/dotnet/legacy-orders:/src:ro" $(ROSLYN_IMAGE) /src | python3 -m json.tool --indent 1 > tests/fixtures/dotnet/legacy-orders.sidecar.json
	docker run --rm --pull never --network none -v "$(CURDIR)/tests/fixtures/dotnet/legacy-solution:/src:ro" $(ROSLYN_IMAGE) /src | python3 -m json.tool --indent 1 > tests/fixtures/dotnet/legacy-solution.sidecar.json
	docker run --rm --pull never --network none -v "$(CURDIR)/tests/fixtures/dotnet/core-api/orders-api:/src:ro" $(ROSLYN_IMAGE) /src | python3 -m json.tool --indent 1 > tests/fixtures/dotnet/core-api.sidecar.json
	LMA_ROSLYN_IMAGE=$(ROSLYN_IMAGE) uv run python tests/fixtures/dotnet/record_semantic.py
