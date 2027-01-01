.PHONY: fmt fmt-check lint test test-race test-mcp-python test-uninstall test-stable-gate test-bwdev verify hooks \
	ci-format ci-yaml ci-shell ci-python ci-model ci-module ci-vet ci-race ci-build \
	ci-s1-common ci-s1-cgo ci-s1-smoke ci-s1-mcp ci-distribution-probes \
	mcp-catalog mcp-catalog-check

GO ?= go
PYTHON ?= python3

fmt:
	$(GO) fmt ./...

fmt-check: ci-format ci-yaml
	$(GO) mod tidy -diff

lint: fmt-check ci-vet
	$(GO) mod verify

test:
	$(GO) test -count=1 ./...

test-race:
	CGO_ENABLED=1 $(GO) test -race -count=1 ./...

test-mcp-python:
	$(PYTHON) -m unittest discover -s scripts -p 'test_mcp_testkit.py' -q

test-uninstall:
	$(PYTHON) -m unittest discover -s scripts -p 'test_uninstall_core.py' -q

test-stable-gate:
	$(PYTHON) -m unittest discover -s scripts -p 'test_v1_stable_gate.py' -q

test-bwdev:
	$(PYTHON) dev/harness/check_runner.py 'test_bwdev*.py'

verify: lint test-race test-mcp-python test-uninstall test-stable-gate test-bwdev
	$(PYTHON) -m unittest discover -s scripts -p 'test_s4_raw_operation_witness.py'
	$(PYTHON) -m unittest discover -s scripts -p 'test_pr177_installed_recovery.py' -q
	$(PYTHON) scripts/test_pr191_n2_evidence_identity.py
	$(PYTHON) scripts/test_pr191_s25_evidence_check.py
	$(PYTHON) scripts/test_pr191_s2_witness_map.py
	$(PYTHON) scripts/test_pr191_ci_apt_sources.py

# Canonical source check groups: also callable directly in a normal checkout.
# Optional diagnosis/build commands: docs/development/CI_DEVELOPER_TOOLS.md
# Scope classification, source binding and hosted dependencies stay in CI.
mcp-catalog:
	$(PYTHON) scripts/mcp_catalog_docs.py --go "$(GO)"

mcp-catalog-check:
	$(PYTHON) scripts/mcp_catalog_docs.py --check --go "$(GO)"

ci-format:
	$(PYTHON) scripts/check_format.py

ci-yaml:
	$(GO) run scripts/check_yaml.go

ci-shell:
	$(PYTHON) scripts/ci_source_checks.py shell
	$(PYTHON) scripts/generate_install_wrapper.py --check

ci-python:
	@command -v cc >/dev/null 2>&1 || { echo "ci-python: C compiler (cc) required by the private SQLite WAL regression; install gcc and C development headers." >&2; exit 1; }
	$(PYTHON) -m unittest discover -s scripts -p 'test_*.py' -q
	$(PYTHON) scripts/pr188_h3a_oauth.py

ci-model:
	BOXWEAVE_N4_PERF_FIXTURE=n4-1024-local-only $(GO) test -count=1 -v ./internal/state -run '^TestN4ProjectCapacityAndNetworkAudit1024LocalBudget$$'
	BOXWEAVE_N4_PERF_FIXTURE=n4-1024-local-only $(GO) test -count=1 -v ./internal/native -run '^Test(N3NativeProject1024ObjectsAnd1025FailureNoPartial|N3NativeSnapshotFullNetworkLeaseRaceIsFailClosed)$$'

ci-module:
	$(GO) mod verify
	$(GO) mod tidy -diff

ci-vet:
	$(GO) vet ./...

# Avoid the race runtime's default one-second exit delay per test binary.
# Keep instrumentation, fresh executions and the normal race exit code.
ci-race: export GORACE := $(GORACE) atexit_sleep_ms=0
ci-race: test-race
	CGO_ENABLED=1 $(GO) test -tags=s1lab -count=1 ./internal/install
	CGO_ENABLED=1 $(GO) test -tags=boxweave_lab -race -count=1 ./internal/state ./cmd/boxweave -run '^TestUnknownLab'

ci-build:
	CGO_ENABLED=1 $(GO) build ./...

# Standalone/changed-merge fallback: retain original S1 source assertions.
ci-s1-common:
	$(GO) mod verify
	$(GO) build ./...
	$(GO) test -race -count=1 ./...
	out=$$(gofmt -l cmd internal) && test -z "$$out"

ci-s1-cgo:
	GO="$(GO)" bash scripts/ci_s1_source.sh cgo

ci-s1-smoke:
	GO="$(GO)" bash scripts/ci_s1_source.sh smoke

ci-s1-mcp:
	$(GO) test -count=1 -v ./internal/control -run '^(TestHTTPAuthorizationHostOriginAndRevocation|TestOfficialMCPHandshakeAndS2ReadTools|TestBH019DottedMCPFieldsAndAgentHelp)$$'

ci-distribution-probes:
	GO="$(GO)" PYTHON="$(PYTHON)" bash scripts/ci_distribution_probes.sh

hooks:
	sh scripts/install-hooks.sh
