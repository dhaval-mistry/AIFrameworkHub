# Getting started and safe verification

[Home](../README.md) | [Architecture](ARCHITECTURE.md) | [Stock Picker](../projects/stock_picker/README.md)

## Shared setup

Use the root `.venv`, `pyproject.toml`, `uv.lock` and `.env`. Do not install a second project environment. The generated project manifest remains for CrewAI metadata; it does not define a second approved environment. Empty nested Git metadata was archived under ignored `.pytest_cache/` before the foundation commit.

For a fresh checkout, copy [.env.example](../.env.example) only if `.env` does not already exist, then set values privately. Existing settings must not be overwritten.

- Shared settings: `AWS_DEFAULT_REGION` (initial region `us-east-2`) and optional `AWS_PROFILE`.
- Project settings: `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`. Both are required by `llm_config.py`; no automatic manager fallback is implemented.
- The factory recognizes `bedrock/deepseek.v3.2` and selects the existing compatibility subclass. Other models follow native CrewAI initialization.

The root `.env.example` includes both required model variables with safe placeholders. Replace placeholders privately before initializing LLMs; copying the template alone is not sufficient.

Use existing AWS profiles/sessions locally and future runtime IAM roles. `.env` overrides matching process variables; absent variables stay available. Avoid static keys or forced local profiles in role-based deployments. Root and project ignore rules exclude actual environment files.

## Installed baseline: 2026-12-08

CrewAI **1.15.50** is pinned in the root manifest. Installed boto3/botocore are **1.43.46**, Gradio **6.33.0** and Pydantic **2.12.5**. The earlier missing-boto3/empty-manager blockers are resolved in the current code. Python is still **3.13.18**, permitted by the manifest but different from the original 3.12 target.

AWS CLI search needs a CLI version exposing the required AgentCore operation. No live AWS/API compatibility was checked in this assignment.

## Launcher behavior

```powershell
# Safe configuration-loader check only.
.venv/Scripts/python.exe run.py --check-env
```

The launcher can independently start Stock Picker from either directory, but the following commands execute research and require explicit approval before an assistant runs them:

```powershell
# From the repository root; illustrative only, not an offline check.
.venv/Scripts/python.exe run.py stock-picker --inputs '{"industry":"Semiconductors"}'

# From projects/stock_picker; same root environment.
.....venv/Scripts/python.exe ....
un.py stock-picker --inputs '{"industry":"Semiconductors"}'
```

`prepare_crew_args()` adds the host's current date. Bare root `crewai run` resolves the JSONC definition but bypasses this custom enrichment; supply `current_date` yourself if deliberately using native CLI. Bare CLI inside the generated project can create another environment and is not the shared route.

No Gradio application exists yet. The launcher supports an existing Python entry point, but that is not an implemented portal. A future execution service must integrate context scope, validation and result handling before UI wiring.

## Offline verification

Inspect scripts first; do not run broad smoke/evaluation commands. From the root:

```powershell
# Stock Picker regression suite only: 109 tests.
.venv/Scripts/python.exe -m unittest discover -s projects/stock_picker/tests -p "test_*.py"

# Both existing unit-test suites; no smoke scripts are collected.
.venv/Scripts/python.exe -m pytest projects/stock_picker/tests tests -q
```

Two additional modules load configuration or simulate callbacks/guardrails without calling kickoff:

- `projects.stock_picker.tests.validate_crew_configuration`
- `projects.stock_picker.tests.validate_guardrail_integration`

Run them with `python -m <module>` using the root environment. CrewAI may initialize local SQLite bookkeeping during construction. In this review, its default user-storage path was blocked by the sandbox; temporary `CREWAI_STORAGE_DIR` under ignored `.pytest_cache/` allowed validation. This was a process-only test setting, not a change to root configuration. Verification also blocked network connections and AWS subprocess calls.

**Latest ranking/report results:** all 115 offline unit tests pass (109 Stock Picker and six root tests), up from 103. Twelve new tests cover the final two guardrails. Configuration validation verifies all six guardrails and two retries per task; offline integration validation invokes registered discovery/ranking/report adapters with synthetic data. Network and AWS calls were blocked; no crew kickoff occurred.

**Never use as offline checks:** `smoke_web_search.py`, `smoke_structured_output.py`, `crewai run` or `crewai eval`. They can execute agents, contact AWS and incur costs. Existing smoke scripts are not evidence that live behavior was verified in this review.
