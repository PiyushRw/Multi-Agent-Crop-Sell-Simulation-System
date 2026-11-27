# Crop Decisions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Return an explainable, evaluated selling plan ranked by modeled net returns.

**Architecture:** The existing farmer, market, and logistics agents produce inputs for bounded deterministic candidate enumeration and evaluation. A separately testable query adapter feeds the same engine in online or offline mode.

**Tech Stack:** Python, existing agents and Streamlit, `unittest`, existing LLM provider adapter.

**Spec:** `docs/superpowers/specs/2026-11-27-crop-decisions-design.md`

## Global Constraints

Preserve existing entry points and do not edit or stage `.env`. Do not invent quotes or routes. Avoid new runtime dependencies where possible.

## Review Focus

- Harvest across December–January uses modular elapsed months.
- An unavailable route cannot win or become an alternative.
- No votes in favor does not imply consensus; no feasible plan is an explicit error.
- Changing area or year while retaining crop/country invalidates the previous recommendation.
- Invalid or unavailable LLM output falls back; unsupported constraints do not silently disappear.

### Task 1: Candidate enumeration and trace

**Files:** `src/simulation/orchestrator.py`, `src/agents/models.py`, `src/agents/logistics.py`, `src/agents/farmer.py`, `tests/test_sell_plans.py`.

- [ ] Add failing scenario tests: higher gross price loses to lower cost; blocked routes and over-capacity dates never win; the emitted recommendation and vote trace identify the same candidate; rejected plans are clearly marked; calendar wrap counts February after January as one month.
- [ ] Run `.venv/Scripts/python.exe -B -m unittest discover -s tests -p test_sell_plans.py` and confirm expected failures.
- [ ] Rank feasible forecast-month and configured-market pairs by net return from one quoted route/storage calculation. Keep the three-round maximum for recorded deliberation, expose `consensus_reached` and the selected proposal's evaluated status, and provide ranked alternative plans. Raise a clear `ValueError` when no candidate is feasible.
- [ ] Run the unit tests and `scripts/validate_simulation.py`.

### Task 2: Structured extraction and session inputs

**Files:** `src/query_input.py`, `chatbot_ui.py`, `tests/test_query_input.py`.

- [ ] Add failing tests for area/year changes, malformed JSON, invalid supported fields, unavailable provider, and unsupported storage/partial-sale constraints.
- [ ] Run the focused unit tests to observe failure.
- [ ] Implement a testable input adapter that accepts an optional completion callable, validates supported values, preserves deterministic parser results when model output fails, and surfaces unsupported constraints. Compare complete effective inputs to the last successful recommendation.
- [ ] Run all tests and exercise offline Streamlit startup/session behavior.

### Task 3: Presentation and next-phase correctness

**Files:** `README.md`, `docs/VIVA.md`; follow-on `src/data/faostat_loader.py`, `src/agents/farmer.py`, `tests/test_yield_data.py`.

- [ ] Document the modeled objective, trace, no-key demo, price provenance, limits and examiner questions. Remove broken local-only report links.
- [ ] Add and run failing tests for chronological selection and supported/unknown yield units. Normalize explicitly, run the existing validation and rerun the demo without overwriting pre-existing results unless intended.
- [ ] Record the next roadmap items and their data or verification prerequisites; do not claim historical uplift without observed out-of-sample prices.
