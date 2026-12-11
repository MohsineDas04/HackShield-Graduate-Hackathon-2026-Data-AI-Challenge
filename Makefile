.PHONY: help install backend frontend dev build lint run test-p1 test-p2 test-p3 test-p4 test-all graph clean

DOSSIER ?= VeriClaim_ressources/Project_data/testing_dossiers/phase_4/covered_settlement_letters/p4_01_standard_payout_settlement_en
CONTRACT ?= VeriClaim_ressources/Project_data/testing_dossiers/phase_4/contracts/auto-policy-extended.md

help:
	@echo "VeriClaim — Full-Stack & Pipeline Commands"
	@echo "------------------------------------------"
	@echo "  make install      Install Python (uv) & Next.js (npm) dependencies"
	@echo "  make dev          Run FastAPI backend (:8000) + Next.js frontend (:3000) together"
	@echo "  make backend      Start FastAPI backend server on http://localhost:8000"
	@echo "  make frontend     Start Next.js frontend dev server on http://localhost:3000"
	@echo "  make build        Build Next.js production bundle"
	@echo "  make lint         Run ESLint on Next.js frontend"
	@echo "  make run          Run CLI pipeline on DOSSIER=<path> (writes results/<claim_id>/)"
	@echo "  make test-p1      Run full Phase 1 ingestion & classification suite (19/19)"
	@echo "  make test-p2      Run Phase 2 multimodal analyzer test script"
	@echo "  make test-p3      Run full Phase 3 contract/fraud/consistency suite (15/15)"
	@echo "  make test-p4      Run full Phase 4 arbitration/letter/bundle suite (16/16)"
	@echo "  make test-all     Run Phase 1, Phase 3 & Phase 4 suites sequentially"
	@echo "  make graph        Refresh Graphify knowledge graph (graphify-out/)"
	@echo "  make clean        Remove temporary frontend/python caches & runtime uploads"

install:
	uv sync
	cd VeriClaim/frontend && npm install

backend:
	uv run python -m VeriClaim.backend.run_server

frontend:
	cd VeriClaim/frontend && npm run dev

dev:
	@echo "Starting VeriClaim FastAPI (:8000) and Next.js (:3000)..."
	@bash -c 'trap "kill 0" EXIT INT TERM; \
		uv run python -m VeriClaim.backend.run_server & \
		(cd VeriClaim/frontend && npm run dev) & \
		wait'

build:
	cd VeriClaim/frontend && npm run build

lint:
	cd VeriClaim/frontend && npm run lint

run:
	uv run python -m VeriClaim.engine.ENGINE_runner "$(DOSSIER)" "$(CONTRACT)"

test-p1:
	uv run python VeriClaim_implementation/TESTS/phaseingestionClassification_TEST.py

test-p2:
	uv run python VeriClaim_implementation/TESTS/filesAnalyses_TEST.py

test-p3:
	uv run python VeriClaim_implementation/TESTS/thirdphaseEvidence_TEST.py

test-p4:
	uv run python VeriClaim_implementation/TESTS/fourthphaseDecision_TEST.py

test-all: test-p1 test-p3 test-p4

graph:
	uv run graphify update .

clean:
	rm -rf VeriClaim/frontend/.next results/_uploads results/_index.json
	find VeriClaim -type d -name "__pycache__" -exec rm -rf {} +
