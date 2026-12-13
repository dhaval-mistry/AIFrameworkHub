# Getting started

[Home](../README.md) | [Architecture](ARCHITECTURE.md) | [Stock Picker](../projects/stock_picker/README.md)

## Environment and credentials

Use the existing root UV environment and root `.env`; do not create a project-local environment. Copy safe names from [.env.example](../.env.example) when setting up a new checkout. Process environment values override root defaults. Do not print credentials or commit actual `.env` files.

CrewAI remains pinned to1.15.50. Existing Bedrock DeepSeek V3.2 and AgentCore CLI integration are preserved. Use an existing AWS profile/login session locally and future IAM roles in deployed environments. The application performs an STS authentication preflight before research; expired authentication is a failure, not an invitation to automatically log in.

`feature/stock-picker-sequential` does not load a Research Manager. Old manager variables in an existing local `.env` are ignored on this branch and may remain for the preserved main branch. Do not change providers/models to experiment without approval.

## Search settings

| Setting | DEV default | Suggested PROD value |
| --- | ---: | ---: |
| Discovery/Financial/Market/Risk searches | 2/3/2/2 | 3/5/4/4 |
| Default/maximum results | 5/10 | 5/10 |
| Text characters per result | 4000 | 4000 |
| Discovery/Financial/Market iterations | 5/7/6 | Owner-configured |
| Risk/Stock Picker iterations | 3/3 | Owner-configured |
| Discovery/Financial/Market/Final retries | 2 | Owner-configured |
| Risk/Ranking retries | 1 | Owner-configured |

DEV/PROD are documented values, not an automatic mode switch. Budgets apply to the whole stage/request and do not multiply by company count. All operational limits remain environment-configurable.

The four `STOCK_PICKER_*_DOMAINS` lists and optional `STOCK_PICKER_OFFICIAL_DOMAINS` accept explicit approved hostnames. Empty stage lists, URLs and wildcard domains are rejected. Approve company/IR domains independently before adding them. Missing trusted evidence must be disclosed instead of searching unapproved sites.

Market publication bounds use research date minus news days through the end of the research day in `RESEARCH_TIMEZONE` (default America/Los_Angeles), converted to UTC. Other stages have no lower date bound. Article publication and actual event dates remain separate. The provider sends native domain/date filters; returned domains are also checked locally.

Failed provider attempts consume budget; blocked/invalid requests do not. AWS CLI automatic retries are disabled for this operation to avoid hidden attempts. The manager and Stock Picker do not have web search tools.

## Run only with explicit paid-execution approval

From the repository root, this existing PowerShell5 syntax executes billable research:

```powershell
.venv/Scripts/python.exe --% -u run.py stock-picker --inputs "{\"industry\":\"Semiconductors\",\"company_count\":1,\"news_days\":30}"
```

No Gradio application exists. The scoped service is the supported CLI/future-portal boundary; native research futures require that execution scope. Do not use `crewai eval` as an offline check. Per-agent iteration limits are not total-runtime or cost deadlines, and local termination does not cancel AWS-accepted requests.

## Offline verification

Inspect tests/scripts before execution. Existing root/project suites and both validators use the shared environment:

```powershell
.venv/Scripts/python.exe -m pytest projects/stock_picker/tests tests
.venv/Scripts/python.exe -m projects.stock_picker.tests.validate_crew_configuration
.venv/Scripts/python.exe -m projects.stock_picker.tests.validate_guardrail_integration
```

Verification here blocks external network and AWS subprocess calls; Windows internal loopback is allowed. Workspace-local `CREWAI_STORAGE_DIR` and pytest temporary directories avoid sandbox restrictions on user storage. Tests use barriers/events to prove native research overlap and safe failure cleanup, not only elapsed sleeps. Native dependency deprecation warnings are reported, not suppressed through package upgrades.

## Local execution artifacts

Enable `STOCK_PICKER_VERBOSE=true`, `STOCK_PICKER_SAVE_OUTPUTS=true` and `STOCK_PICKER_OUTPUT_DIR=outputs/stock_picker` for future authorized live reviews. Output directories are unique UTC timestamp/UUID children; relative paths resolve at the repository root. Default outputs, actual `.env`, caches and environments are ignored by Git. Custom output directories need their own ignore rule.

Each run retains technical `execution.log`, native `events.jsonl`, safe configuration/summary, continuously flushed `activity.log`, approved research/scoring/ranking/report JSON and final deterministic Markdown when available. Rejected outputs remain diagnostics, not approved snapshots. Partial approvals survive later failures; superseded outputs move to history. Forced termination can bypass finalization; already-flushed files remain.

The readable activity stream covers task/agent progress, companies, allowed domains, full collected and cited URLs, evidence IDs, rejection reasons, search budgets/blocks, waiting/approval, scores/ranks/exclusions and usage. Token totals deduplicate native call IDs. Missing/in-flight usage is unavailable. Cost lines state assumptions and are not AWS billing totals. It deliberately omits raw prompts and JSON diagnostic dumps.

After inspection, `archive_run()` in the existing artifact module sanitizes text and creates a ZIP/MANIFEST without overwriting earlier archives. Known secret values, access IDs, bearer tokens and terminal controls are redacted; inspect before sharing. No extra model call generates Markdown or packages files.

Fixed-contract offline verification goes under `outputs/stock_picker/contract_offline_validation/<run_id>/`; older workflow evidence remains in hybrid_offline_validation. Reports explicitly identify fixtures; live timing/token/cost claims are not fabricated from mock execution.


## Scoring coverage

Root `.env` may set `STOCK_PICKER_MINIMUM_SCORING_COVERAGE=60` (percentage, 0-100). Default is 60%; at least two quantitative categories are always required. Missing values stay null, available weights are normalized, and different category sets have separate ranks. No scorable companies is a valid report outcome. The five base weights and existing formulas are unchanged.
