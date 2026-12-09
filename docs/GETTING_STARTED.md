# Getting started and safe verification

[Home](../README.md) | [Architecture](ARCHITECTURE.md) | [Stock Picker](../projects/stock_picker/README.md)

## Shared setup

Use the root `.venv`, `pyproject.toml`, `uv.lock` and `.env`. Do not install a second project environment. The generated project manifest remains for CrewAI metadata; it does not define a second approved environment. Empty nested Git metadata was archived under ignored `.pytest_cache/` before the foundation commit.

For a fresh checkout, copy [.env.example](../.env.example) only if `.env` does not already exist, then set values privately. Existing settings must not be overwritten.

- Shared settings: `AWS_DEFAULT_REGION` (initial region `us-east-2`) and optional `AWS_PROFILE`.
- `RESEARCH_TIMEZONE`: IANA timezone, default `America/Los_Angeles`. Used for runtime dates and aware publication timestamps. Invalid/unavailable zones fail rather than silently falling back; Python needs system IANA data or its existing `tzdata` package. The installed environment resolves this zone.
- `WEB_SEARCH_MAX_TEXT_CHARS`: positive integer, default `2000`, limiting evidence text per search result. Titles, URLs and original publication timestamps are preserved.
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

The launcher can start Stock Picker from either directory. These examples execute research and can incur AWS/LLM charges; they were not run for this offline change:

```powershell
# From the repository root. --% stops Windows PowerShell rewriting quotes.
.venv/Scripts/python.exe --% run.py stock-picker --inputs "{\"industry\":\"Semiconductors\"}"

# Optional overrides; omitted settings use the JSONC defaults.
.venv/Scripts/python.exe --% run.py stock-picker --inputs "{\"industry\":\"Semiconductors\",\"company_count\":3,\"news_days\":30,\"risk_tolerance\":\"Moderate\",\"investment_horizon\":\"Long\"}"

# From projects/stock_picker, using the same root environment.
../../.venv/Scripts/python.exe --% ../../run.py stock-picker --inputs "{\"industry\":\"Semiconductors\"}"
```

These commands use Windows PowerShell stop-parsing (`--%`) and escaped native quotes; the JSON argument was verified without executing research. Keep each command on one line.

`run.py stock-picker` now calls the application execution service rather than forwarding to `crewai run`. Only `--inputs` and `--help` are supported; other native CLI flags are not forwarded. Unknown options fail before execution. Bare native CLI use bypasses the service's date injection, input preflight, approved-report return and scope cleanup and is not the supported application entry point.

The service overlays caller inputs on JSONC defaults: 5 companies, 90 news days, Moderate risk and Long horizon. Industry is required. It forces the current date in the configured research timezone, rejects unknown keys and invalid values, and synchronously returns only the final guardrail-approved model. The CLI displays the complete model as indented JSON; CrewAI's configured verbose output may appear first. Validation and execution failures produce concise messages rather than raw provider exceptions.

No Gradio application exists yet. Future handlers can import `execute_stock_picker()` directly; environment loading, validation and state cleanup are independent of CLI behavior. Existing Python validation/smoke script entry points still work through `run.py <script.py> [args]`; smoke scripts remain live operations.

## Offline verification

Inspect scripts first; do not run broad smoke/evaluation commands. From the root:

```powershell
# Stock Picker regression suite only: 130 tests.
.venv/Scripts/python.exe -m unittest discover -s projects/stock_picker/tests -p "test_*.py"

# Both existing unit-test suites; no smoke scripts are collected.
.venv/Scripts/python.exe -m pytest projects/stock_picker/tests tests -q
```

Two additional modules load configuration or simulate callbacks/guardrails without calling kickoff:

- `projects.stock_picker.tests.validate_crew_configuration`
- `projects.stock_picker.tests.validate_guardrail_integration`

Run them with `python -m <module>` using the root environment. CrewAI may initialize local SQLite bookkeeping during construction. In this review, its default user-storage path was blocked by the sandbox; temporary `CREWAI_STORAGE_DIR` under ignored `.pytest_cache/` allowed validation. This was a process-only test setting, not a change to root configuration. Verification blocked external connections and AWS subprocess calls; Windows event-loop loopback sockets were allowed.

**Latest results:** 137 offline tests pass (130 Stock Picker and seven root), up from 127. Ten essential regressions cover timezone/date boundaries, original timestamps, ambiguous input, runtime timezone configuration, search limits/metadata, structured instructions and native finalization behavior. Both validators pass; all six guardrails retain two retries. No dependency was added.

Most execution tests mock kickoff. One focused sequential crew runs native synchronous kickoff with mocked agent responses, the registered initialization callback and actual final-report guardrail. It verifies one rejection/retry and same-context access; it does not test hierarchical manager delegation or worker/timeout context propagation. A separate native-helper test verifies tool-free structured finalization and the embedded-JSON shortcut using mocked model responses. These improvements have not been live-tested. External network and AWS subprocess calls were blocked during verification. Windows' internal event-loop loopback sockets were allowed. CrewAI emits dependency deprecation warnings; no live provider request was made.

**Never use as offline checks:** `smoke_web_search.py`, `smoke_structured_output.py`, `crewai run` or `crewai eval`. They can execute agents, contact AWS and incur costs. Existing smoke scripts are not evidence that live behavior was verified in this review.
