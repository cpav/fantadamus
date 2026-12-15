# Fantadamus: every gate is a make target (quality.md). Run `make help` for the list.
# `make check` is the same locally and in CI (R1.2); the weekly audit workflow runs `make check-audit`.

SHELL := /bin/bash
.DEFAULT_GOAL := help
UV := uv run --frozen
# Cache compiled bytecode (git-ignored) even where the environment turns it off, as agent shells do: without
# it, every run recompiles the tests and their libraries, about 3 seconds of each pytest start.
unexport PYTHONDONTWRITEBYTECODE

.PHONY: help setup check check-quick check-shard check-coverage check-audit check-thorough test-fast task-check mutate shard-times

help: ## List the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

setup: ## Install the locked environment, the pinned tools and the git hooks (R1.5)
	uv sync --locked
	UV_PROJECT_ENVIRONMENT=$(CURDIR)/bin/checkov uv sync --locked --project scripts/tools/checkov
	$(UV) python -m scripts.tools.install
	$(UV) pre-commit install

check: ## Run every gate, as CI does, then print one line per check (R1.1 to R1.3, R1.6)
	@$(UV) python -m scripts.checks.run_all all

check-quick: ## The static checks and the audit: CI's `static` job (mvp-split-ci C3)
	@$(UV) python -m scripts.checks.run_all quick

check-shard: ## One part of the tests with its coverage, SHARD=<i>: CI's `tests` jobs (mvp-split-ci C3)
	@$(UV) python -m scripts.checks.run_all shard-$(SHARD)

check-coverage: ## The parts' coverage added up and gated: CI's `check` job (mvp-split-ci C4)
	@$(UV) python -m scripts.checks.run_all coverage

bootstrap: ## Apply the bootstrap once, as the admin profile: the owner only, after seeing the plan (mvp-online R2.4)
	@$(UV) python -m scripts.tools.apply bootstrap

upload-home: ## Copy data/local to the home on S3, once, as the deploy profile: the owner only (mvp-online R3.5)
	@$(UV) python -m scripts.tools.upload_home

package: ## Build the Lambdas' zip into dist/ (mvp-online C7)
	@$(UV) python -m scripts.tools.package

deploy: ## Deploy the stack as fantadamus-deploy: the owner only, after seeing the plan; then the smoke test (mvp-online R7.1)
	@$(UV) python -m scripts.tools.apply deploy

key: ## Make USER's key and store its hash in SSM, as the deploy profile: the owner only (ADR-0009)
	@$(UV) python -m scripts.tools.keys $(USER) --ssm

probe: ## Read each approved page once from AWS, storing nothing: the owner only, after ADR-0010 (mvp-online C9)
	@$(UV) python -m scripts.tools.apply probe

check-infra: ## The infrastructure's offline checks: fmt, validate, terraform test, tflint, checkov (mvp-online R7.2)
	@$(UV) python -m scripts.checks.run_all infra

check-audit: ## Dependency vulnerability audit against the allowlist
	@$(UV) python -m scripts.checks.run_all audit

check-thorough: ## Every property test with 500 examples, and Phase 0's tool tests: weekly and at phase gates (mvp-gate)
	@$(UV) python -m scripts.checks.run_all thorough

test-fast: ## Format, lint, and the unit and pure property tests with the fast profile (R1.4; mvp-gate R3.5)
	$(UV) ruff format --check .
	$(UV) ruff check .
	HYPOTHESIS_PROFILE=dev $(UV) pytest -m "(unit or property) and not disk" -p no:cacheprovider -n 4 --dist worksteal

# The mutation set in two parts, each under its own 10 minutes: the whole set outgrew them (mvp-gate R1.5).
MUTATE_PARTS := engine rest
MUTATE_engine := 'fantadamus.engine.*'
MUTATE_rest := 'fantadamus.domains.*' 'fantadamus.lake.*' 'fantadamus.web.*'
# `or die`: a run that can't start fails, where `exec` alone let perl exit 0 (mvp-gate R1.4).
MUTATE_RUN := HYPOTHESIS_PROFILE=dev perl -e 'alarm shift; exec @ARGV or die "make mutate: cannot start $$ARGV[0]: $$!\n"' \
	600 uv run --frozen --group mutation mutmut run --max-children 6

mutate: ## Break the core modules on purpose, on fast tests; each part stops after 10 minutes (PART=engine|rest, ONLY=<names>)
ifneq ($(ONLY),)
	$(MUTATE_RUN) $(ONLY)
else ifneq ($(PART),)
	@$(if $(MUTATE_$(PART)),true,echo "make mutate: no part '$(PART)'; the parts are: $(MUTATE_PARTS)" >&2; exit 2)
	$(MUTATE_RUN) $(MUTATE_$(PART))
else
	$(MUTATE_RUN) $(MUTATE_engine)
	$(MUTATE_RUN) $(MUTATE_rest)
endif

shard-times: ## Time each test file as make check does and write tests/shard_times.json, which CI's halves share out (mvp-split-ci C2)
	@$(UV) python -m scripts.checks.shards measure

task-check: ## Before a task: dependencies done, requirements and tests named, ADRs Accepted (TASK=<id> [SPEC=<spec>], R17.4)
	@$(UV) python -m scripts.checks.task_check $(if $(SPEC),--spec $(SPEC)) $(TASK)
