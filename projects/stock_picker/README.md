# Stock Picker

[AIFrameworkHub](../../README.md) | [Shared architecture](../../docs/ARCHITECTURE.md) | [Setup and verification](../../docs/GETTING_STARTED.md)

Learn CrewAI by building a research assistant that discovers, compares and ranks US-listed companies in a chosen industry. Its outputs are research candidates, not personalized advice or trading instructions.

## Implementation status

Reviewed **2026-12-08**. The JSONC crew, shared Bedrock/DeepSeek and AgentCore search adapters, six Pydantic outputs, Python scoring, runtime context, kickoff callback and discovery guardrail exist.

**Offline tested:** 32 Stock Picker unit tests pass. Both configuration validators pass with temporary workspace-local CrewAI storage. Combined with root tests: all 38 pass after correcting the stale assertion for the existing date-injection behavior. This review did not execute live smoke tests or the research crew.

**Planned:** downstream/cross-task guardrails, a scoped execution service and Gradio portal. A configured crew is not proof of a complete validated research run.

## Inputs and expected outputs

Inputs: industry; company count (default 5); news days (90); risk tolerance (Moderate); investment horizon (Long). The launcher injects `current_date` from the host date and replaces any caller-supplied date. Native CLI execution bypasses that custom enrichment.

Example request: **Semiconductors / 5 companies / 90 days / Moderate / Long**. No sample here represents live research.

The intended report includes company profiles/tickers, dated financials, market analysis, bull/bear cases, risks, comparison, scores, up to three research candidates, sources and limitations. The current final Pydantic model caps the shortlist at three, but does not explicitly model every promised Markdown section.

Input gaps: `ResearchContext` checks positive counts/news days, but not the requested maximum of 10, allowed preference choices or whitespace-only industry. These remain validation work.

## Team and controlled workflow

- **`research_manager`:** separate manager, delegation enabled, no direct tools, `max_iter=20`.
- **`trending_company_finder`:** discovers companies and listing evidence.
- **`financial_researcher`:** researches comparable financials and missing values.
- **`market_intelligence_analyst`:** researches news, competition and growth.
- **`risk_analyst`:** independently challenges positive claims.
- **`stock_picker`:** compares completed research, calls Python scoring and drafts the report; it has no search tool.

The first four specialists have `AWSWebSearchTool`. The stock picker has `StockScoringTool`. All specialists disable delegation; crew memory and planning are false. These settings do not disable task context or the manager's delegation.

```mermaid
flowchart TD
    I[Inputs and current date] --> K[Before-kickoff context initialization]
    K --> D[find_trending_companies: finder]
    D --> G[Discovery guardrail: validate and save]
    G --> F[research_financials: financial researcher]
    F --> M[analyze_market: market analyst]
    M --> R[evaluate_risks: risk analyst]
    R --> S[rank_companies: stock picker]
    S --> O[generate_final_report: stock picker]
    S -. scoring tool when called .-> P[Python scoring service]
```

[crew.jsonc](crew.jsonc) defines full dependencies: financials use discovery; market uses discovery/financials; risk uses all three; ranking uses all four; final reporting uses all five earlier outputs. The diagram shows main execution order.

Installed CrewAI 1.15.50 routes hierarchical tasks through the manager. Explicit assignments restrict delegation to each task's named specialist; manager backstory alone cannot guarantee arbitrary cross-specialist follow-up. Preserve these assignments. Full execution/delegation behavior is not live-verified in this review.

## Guided code walkthrough

1. [Root launcher](../../run.py): `load_environment()` then `prepare_crew_args()` and native CLI dispatch. Date enrichment is custom application behavior.
2. [LLM configuration](llm_config.py): JSONC Python references resolve `specialist_llm` and `manager_llm` through the [shared factory](../../shared/frameworks/crewai/llm_factory.py). Environment variables are `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`; the DeepSeek V3.2 compatibility route is preserved.
3. [Models](models/company.py): six task outputs cover discovery, financials, market, risks, ranking and final reporting. Pydantic enforces structure/types/ranges, not factual accuracy. Financial metrics can be null when unavailable.
4. [Lifecycle callback](lifecycle.py): re-exports `initialize_research_context`, registered through `before_kickoff_callbacks`. The callback validates runtime inputs, initializes ContextVar state and clears accepted results.
5. [Discovery guardrail](guardrails/company_discovery.py): accepts a Pydantic result or raw JSON, checks schema and business rules, then returns `(True, result)` or `(False, feedback)`. JSONC allows two guardrail retries. It checks requested date/industry/count, duplicate/empty tickers, source evidence, future dates and explained empty results; it does not independently verify listings or sources.
6. [Runtime context](runtime_context.py): stores trusted inputs separately from model output. Accepted discovery is saved under `find_trending_companies`; save/read return deep copies. This is in-memory, execution-context-local storage, not a persistent database. `research_execution_scope()` restores previous state on exit, including errors. Unit tests cover nested and independent threaded scopes; the launcher does not yet wrap a real run in that scope, and framework thread propagation is not established by those tests.
7. [Business validation](services/validation.py) and [scoring](services/scoring.py): reusable Python with no CrewAI dependency. [Scoring tool](tools/scoring_tool.py) adapts these rules to CrewAI. Discovery currently supplies the only function guardrail and saved task result.

Example: duplicate tickers `AAA` and `aaa` fail discovery validation; CrewAI receives corrective feedback. Schema-valid financial output can still refer to the wrong company until cross-task checks are added.

## Scoring: current code, not the earlier proposal

Components are required numbers from **0 to 100**, with weights: financial strength 30%, growth 25%, valuation 20%, competitive advantage 15%, risk profile 10%. Higher risk-profile scores mean lower risk.

Python calculates `sum(component * weight)` using Decimal, rounds half-up to two decimals, then sorts by score descending and normalized ticker. Ranks are sequential even for tied scores. Inputs are copied rather than mutated; duplicate tickers are rejected.

Example: **80, 90, 60, 85, 70 -> 78.25**. This replaces the earlier proposed 0-4 scale/shared-rank approach in the description of current behavior. Evidence thresholds and incomplete-score eligibility are not yet enforced: `ScoreBreakdown` requires every component, while the tool merely instructs agents not to invent scores. Final rankings/reports are not yet independently checked against the tool's result.

## Next milestone and learning focus

1. Explain and agree cross-task rules: same company set, research dates, news window, missing-data handling and score/report consistency.
2. Add downstream guards using existing services and accepted-result snapshots, in approved small batches.
3. Explain and build a small execution service that merges/validates inputs, wraps the full run in `research_execution_scope()`, returns structured results/errors and exposes native usage metrics.
4. Request separate approval for a bounded live experiment; add the Gradio interface after the execution boundary is understood.

Study delegation/context, guardrails versus schemas, ContextVar cleanup and deterministic scoring first. CLI argument handling and JSON serialization are supporting code. Financial providers, cost limits, cancellation and production-grade input/evidence protections remain incomplete; no observability stack is planned.

## Requirements and missing documentation

The five former files under `docs/` are deleted in the working tree: **REQUIREMENTS.md, DESIGN.md, AGENTS_AND_TASKS.md, DATA_SOURCES.md and ROADMAP.md**. They were not recreated because that would undo user deletions. Recommend restoring them from Git and revising their responsibilities after owner agreement, rather than duplicating this overview.

Existing requirement IDs remain useful tracking references:

- **SP-F01, SP-F10:** inputs/preferences exist; complete validation/suitability rules remain pending.
- **SP-F02-SP-F05:** discovery validation, schemas and search adapters exist; source truth and complete research behavior are not verified.
- **SP-F06, SP-F07, SP-F11:** hierarchical configuration, six dependencies and environment-selected LLM references resolve offline.
- **SP-F08:** Python scoring/tool tested; final-output consistency checks pending.
- **SP-F09:** report schema exists; end-to-end report acceptance pending.
- **SP-N01, SP-N05, SP-N10:** shared environment and credential-handling structure exist; no claim of a full security audit.
- **SP-N02, SP-N03:** use built-in output/usage metrics; a custom execution ledger is not implemented.
- **SP-N04, SP-N06-SP-N08:** global budgets, robust untrusted-content protections and complete failure/evidence handling remain work.
- **SP-N09:** AWS search implementation exists; financial-data selection remains open. Earlier provider comparisons are not the current implementation plan.

The latest owner direction excludes observability infrastructure; earlier external tracing/stack proposals are superseded.
