.PHONY: opa-test parity eval-gate
PY ?= .venv/bin/python
REGO := src/harness_core/kernel/policy/rego
# OPA 1.21.1 matches the live gateway; older pins cannot parse the aihub-policies rego.
OPA_IMAGE ?= openpolicyagent/opa:1.21.1

# Rego unit tests (needs docker).
opa-test:
	docker run --rm --platform linux/amd64 -v "$(CURDIR)/$(REGO):/p:ro" $(OPA_IMAGE) test /p -v

# Parity of decide() against a live OPA (needs docker): starts OPA on a random 127.0.0.1 port, removes it afterwards.
parity:
	@set -e; c=$$(docker run -d --platform linux/amd64 -p 127.0.0.1::8181 -v "$(CURDIR)/$(REGO):/p:ro" $(OPA_IMAGE) run --server --addr=0.0.0.0:8181 /p/decision.rego /p/lexical.rego /p/resolved.rego); \
	trap "docker rm -f $$c >/dev/null" EXIT; \
	port=$$(docker port $$c 8181/tcp | head -1 | sed 's/.*://'); \
	for i in $$(seq 1 60); do curl -sf "http://127.0.0.1:$$port/health" >/dev/null && break; sleep 1; done; \
	HARNESS_OPA_TEST_URL="http://127.0.0.1:$$port/v1/data/harness/policy/decision" PYTHONPATH=src $(PY) -m pytest tests/kernel/policy -q

# CI eval gate: conformance, mutation checks, budget/baseline tests, then the baseline compare.
# EVAL_RESULTS = results JSON (list of CaseResult dicts), EVAL_BASELINE = stored baseline JSON; see harness_core/kernel/evals/gate.py.
EVAL_RESULTS ?=
EVAL_BASELINE ?= evals/baselines/baseline.json
eval-gate:
	PYTHONPATH=src $(PY) -m pytest tests/kernel/conformance tests/kernel/evals -q
	PYTHONPATH=src $(PY) -m harness_core.kernel.evals.mutation
	PYTHONPATH=src $(PY) -m harness_core.kernel.evals.gate $(if $(EVAL_RESULTS),--results $(EVAL_RESULTS)) --baseline $(EVAL_BASELINE)
