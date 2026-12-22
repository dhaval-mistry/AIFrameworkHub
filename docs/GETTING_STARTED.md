# Getting started

[Home](../README.md) | [Architecture](ARCHITECTURE.md) | [Stock Picker](../projects/stock_picker/README.md)

## Environment and credentials

Use the existing root UV environment and root `.env`; do not create a project-local environment. Copy safe names from [.env.example](../.env.example) when setting up a new checkout. Process environment values override root defaults. Do not print credentials or commit actual `.env` files.

CrewAI remains pinned to1.15.50. Existing Bedrock DeepSeek V3.2 and AgentCore CLI integration are preserved. Use an existing AWS profile/login session locally and future IAM roles in deployed environments. The application performs an STS authentication preflight before research; expired authentication is a failure, not an invitation to automatically log in.

`feature/stock-picker-sequential` does not load a Research Manager. Old manager variables in an existing local `.env` are ignored on this branch and may remain for the preserved main branch. Do not change providers/models to experiment without approval.

## Search settings

- Discovery/Financial/Market/Risk searches: **2/3/2/2** across the execution, including retries; company count does not multiply budgets.
- Default results: **3**, configurable with `WEB_SEARCH_DEFAULT_RESULTS`; maximum remains `WEB_SEARCH_MAX_RESULTS=10`. Text cap remains 4,000 characters per result. Truncated extracts may need a targeted follow-up within the same budget.
- Iterations remain 5/7/6/3/3; research/report guard retries remain 2, with Risk/Ranking at 1. These are not total model-call or runtime limits.

For each research stage, `STOCK_PICKER_<STAGE>_PREFERRED_DOMAINS` selects first-choice sources; the existing `STOCK_PICKER_<STAGE>_DOMAINS` selects fallback sources. Root `.env.example` shows directory-first Discovery (Stock Analysis, Yahoo Finance, Finviz), financial portals/official statements, recent news and filing-oriented risk sources. Domain order within a group does not rank AWS results. An empty preferred list retains the earlier combined allowlist for existing setups.

The tool accepts `source_group=preferred|fallback`; each lookup sends at most one AWS request. Fallback is explicit and uses the same remaining budget. `STOCK_PICKER_OFFICIAL_DOMAINS` remains owner-controlled: its approved hosts join non-Discovery preferred queries and fallback verification. Discovery's first preferred query stays directory-focused. URLs/wildcards, invalid groups and overlarge domain unions are rejected. LLM suggestions never add domains.

Market `purpose=recent` uses the request's news window (default 30 days); M01/M02/M06/M07 must cite evidence within it. `purpose=background` uses `STOCK_PICKER_MARKET_BACKGROUND_MAX_AGE_DAYS=365` for M03 positioning, M04 competitors and M05 advantages. Python validates each parameter's citations, so a background lookup cannot bypass recent-event rules. Future dates remain rejected; unknown publication dates cannot establish AVAILABLE Market freshness. Other stages have no lower publication bound. Dates use `RESEARCH_TIMEZONE` (default America/Los_Angeles) and preserve original timestamps and date-only values.

Research tool responses contain `search_status`, `results`, `reason` and `reused`. Empty, filtered, provider_error and budget_exhausted are distinct; nonempty retrieval is not research approval. Completed identical searches reuse their evidence IDs only within the same execution/stage/effective policy. Failed results are not cached. Native tool caching is disabled so it cannot bypass this scope. Similar paraphrases and simultaneous in-flight queries are not coalesced.

Failed outgoing requests consume budget; invalid, blocked and reused requests do not. AWS CLI retries remain disabled for search. No source subscriptions, API integration or scraping was added. Source preferences are offline-tested policy, **not proof of AWS portal retrievability**; paid validation requires separate approval. Stock Picker has no search tools.

## Company scope and no-companies status

Discovery uses an industry `query`. Financial/Market/Risk must omit free-form query text and supply `company_tickers` (a nonempty approved subset) plus an intent: Financial `financial_results`, `cash_debt_cash_flow`, `valuation`; Market `recent_news`, `competitive_background`; Risk `filing_risks`, `material_risk_news`. Existing source-group and count controls remain. Background intent selects the Market background policy; recent news cannot use background bounds. Out-of-scope/malformed selections fail before cache lookup or a search reservation. Oversized combined queries are rejected, not automatically split into extra requests.

Approved zero-company Discovery returns `NoCompaniesFoundReport` and writes deterministic `execution_status.json`/Markdown. The five downstream tasks are skipped without agents, searches or model calls. This is not a Final Report or a claim that no companies exist in the market. If fewer companies are approved than requested, research proceeds on that set and discloses the shortfall. Permanent Discovery/research failure still blocks Ranking; successful sibling workers finish and their snapshots remain. Phase 2B can quarantine bad individual parameters without replacing a technical agent failure with approved research. Only terminal narrative failure after successful approved Ranking permits a Python factual fallback; failed research/Ranking never does.

## Run only with explicit paid-execution approval

From the repository root, this existing PowerShell5 syntax executes billable research:

```powershell
.venv/Scripts/python.exe --% -u run.py stock-picker --inputs "{\"industry\":\"Semiconductors\",\"company_count\":1,\"news_days\":30}"
```

No Gradio application exists. The scoped service is the supported CLI/future-portal boundary; native research futures require that execution scope. Do not use `crewai eval` as an offline check. Per-agent iteration limits are not total-runtime or cost deadlines, and local termination does not cancel AWS-accepted requests.

## LLM-call allowance

`STOCK_PICKER_MAX_LLM_CALLS=24` is the default per-execution allowance. Set a positive integer in the root environment for a future authorized run. This change does not edit your existing `.env` or change search budgets, iterations, retries or model settings.

The supported `run.py stock-picker` entry point binds one locked allowance before loading the crew. All active LLM slots must use the existing compatible Bedrock adapter. Its four native sync/async/streaming handlers reserve before entering inference; recursive tool follow-ups and output conversion consume the same allowance. Copied native worker contexts share the holder. Stock Picker rejects inference without the application scope, including taskless conversion.

Reservations are never refunded. `attempted` means native handler entry, `completed` means handler return, and `failed` means handler exception; these are neither task approvals nor confirmed billable requests. Budget diagnostics are best effort. Write failures are counted in the final budget summary and do not change inference results. Reaching the exact limit is allowed; attempting another call latches a stop. Existing bounded native retry loops may continue locally, but further handlers are denied. New search reservations are also refused after that stop. Already admitted requests finish and research workers drain before artifacts close.

The console, `activity.log`, `events.jsonl` and execution summary report counts. Exhaustion is `budget_exhausted`, with no fallback investment report. Successful sibling outputs remain available. SDK HTTP retries inside one invocation are unchanged and not separately counted; tokens, AWS charges and elapsed time are not capped. External calls outside this service/adapter are outside the guarantee. Recheck native dispatch when upgrading CrewAI; verification currently targets installed 1.15.50.

## Offline verification

Inspect tests/scripts before execution. Existing root/project suites and both validators use the shared environment:

```powershell
.venv/Scripts/python.exe -m pytest projects/stock_picker/tests tests
.venv/Scripts/python.exe -m projects.stock_picker.tests.validate_crew_configuration
.venv/Scripts/python.exe -m projects.stock_picker.tests.validate_guardrail_integration
```

Verification here blocks external network and AWS subprocess calls; Windows internal loopback is allowed. Workspace-local `CREWAI_STORAGE_DIR` and pytest temporary directories avoid sandbox restrictions on user storage. Tests use barriers/events to prove native research overlap and safe failure cleanup, not only elapsed sleeps. Native dependency deprecation warnings are reported, not suppressed through package upgrades.

`tests/test_phase3.py` adds native search-to-report verification using mocked AWS Converse, CLI search and STS transport only. It blocks external sockets, uses a key-free fixture profile and starts with empty evidence/approval state through the real initialization callback. Keep the configured DeepSeek model; the harness refuses another provider instead of risking live requests. No root credentials or source settings are changed. Mocked token totals and independent scoring checks are not AWS billing or factual financial validation.

## Local execution artifacts

Enable `STOCK_PICKER_VERBOSE=true`, `STOCK_PICKER_SAVE_OUTPUTS=true` and `STOCK_PICKER_OUTPUT_DIR=outputs/stock_picker` for future authorized live reviews. Output directories are unique UTC timestamp/UUID children; relative paths resolve at the repository root. Default outputs, actual `.env`, caches and environments are ignored by Git. Custom output directories need their own ignore rule.

Each run retains technical `execution.log`, native `events.jsonl`, safe configuration/summary, continuously flushed `activity.log`, approved research/scoring/ranking/report JSON and final deterministic Markdown when available. Rejected outputs remain diagnostics, not approved snapshots. Phase 2B adds `research_validation.jsonl` with original rejected payloads and parameter-level normalization/quarantine reasons; activity.log summarizes actions without raw payload dumps. `research_quality` in the execution summary distinguishes quarantined/no-usable data from failed tasks. Partial approvals survive later failures; superseded outputs move to history. Summaries distinguish completed, skipped and failed tasks and include skip reasons/requested-versus-approved counts. Manifests list intentionally unproduced skipped outputs separately from missing failed outputs; no placeholder research/scoring/Final Report is generated for skipped work. Forced termination can bypass finalization; already-flushed files remain.

The readable activity stream covers task/agent progress, companies, allowed domains, full collected and cited URLs, evidence IDs, rejection reasons, search budgets/blocks, waiting/approval, scores/ranks/exclusions and usage. Token totals deduplicate native call IDs. Missing/in-flight usage is unavailable. Cost lines state assumptions and are not AWS billing totals. It deliberately omits raw prompts and JSON diagnostic dumps.

After inspection, `archive_run()` in the existing artifact module sanitizes text and creates a ZIP/MANIFEST without overwriting earlier archives. Known secret values, access IDs, bearer tokens and terminal controls are redacted; inspect before sharing. No extra model call generates Markdown or packages files.

Phase 2C fallback retains standard `06_final_report.json`/Markdown filenames. Check `report_mode`, `narrative_status` and the disclosure before interpreting commentary. `completed_with_factual_fallback` means facts were preserved but AI commentary is unavailable; the native narrative task remains failed and absent from successful approvals. Summary/manifest separately report final-file availability, AI narrative availability and fallback generation. Publication/storage errors remain technical failures. Existing retry/search settings are unchanged.

Fixed-contract offline verification goes under `outputs/stock_picker/contract_offline_validation/<run_id>/`; older workflow evidence remains in hybrid_offline_validation. Reports explicitly identify fixtures; live timing/token/cost claims are not fabricated from mock execution.


## Scoring coverage

Root `.env` may set `STOCK_PICKER_MINIMUM_SCORING_COVERAGE=60` (percentage, 0-100). Default is 60%; at least two quantitative categories are always required. Missing values stay null, available weights are normalized, and different category sets have separate ranks. No scorable companies is a valid report outcome. The five base weights and existing formulas are unchanged.
