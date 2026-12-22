# Stock Picker

[Home](../../README.md) | [Architecture](../../docs/ARCHITECTURE.md) | [Setup](../../docs/GETTING_STARTED.md)

An educational equity research application using CrewAI1.15.50, AWS Bedrock DeepSeek V3.2, AgentCore Web Search, Pydantic contracts and Python hybrid scoring. A future Gradio portal is planned. These scores are heuristics, not scientifically validated investment ratings.

## Branch and status

`feature/stock-picker-sequential` replaces manager delegation with native sequential processing and three asynchronous research tasks. The hierarchical implementation remains in `main`; no merge is authorized. The five specialists and six tasks remain. Delegation, memory and planning are disabled.

**Implemented/offline-tested:** fixed contracts, parallel research, coverage-aware Python scoring/report assembly, and Phase 1 configurable source groups, query reuse, clear search outcomes and Market freshness. Discovery prioritizes Stock Analysis, Yahoo Finance and Finviz; candidates still require collected identity evidence. See [source configuration](../../docs/GETTING_STARTED.md#search-settings).

**Live evidence before Phase 1:** a targeted Intel run completed Ranking/Report and qualitative normalization. The subsequent full run approved zero Discovery companies; Financial/Risk failed and Stock Picker correctly stayed blocked. The new source policy has not been live-tested. Phase 2A now implements zero-company skipping/status reporting and typed company-scope enforcement (offline-tested). Phase 2B parameter quarantine and failure-safe publication are implemented/offline-tested. Phase 2C qualitative quarantine and factual report fallback are implemented/offline-tested; no new live success is claimed.

## Inputs and output

Inputs: industry,1-10 companies,positive news window,risk tolerance (Low/Moderate/High),investment horizon (Short/Medium/Long). Python supplies the current research date in the configured timezone. Multiple companies share fixed stage budgets; increase limits intentionally rather than multiplying automatically.

Output: a saved, guardrail-approved `AssembledReport` JSON and readable Markdown, or a Python-only `NoCompaniesFoundReport` when approved Discovery is empty. Python preserves research, sources, scores, comparison groups and missing-data details. Valid unavailable research continues; permanently invalid research blocks Stock Picker. A report is still assembled when every company is unscorable.

## Workflow and responsibilities

```mermaid
flowchart TD
    D[Discovery: approved company list] --> C{Any approved companies?}
    C -->|No| Z[Skip downstream; Python status report]
    C -->|Yes| F[Financial research]
    C -->|Yes| M[Market intelligence]
    C -->|Yes| R[Independent risk research]
    F --> B{All three complete and approved?}
    M --> B
    R --> B
    B -->|Yes| S[Stock Picker + Python scoring]
    B -->|No| X[Fail; drain siblings; retain partial files]
    S --> K[Ranking guardrail]
    K --> O[Final Report guardrail]
```

- Discovery verifies company identity,ticker,exchange and industry only.
- Financial collects comparable reporting periods,metrics,cash/debt/growth and valuation.
- Market researches recent developments,competition,advantages and opportunities.
- Risk independently researches material risks,severity,impact and mitigation. Missing data is not proof of company risk.
- Stock Picker interprets all approved research,handles conflicts,provides evidence-backed qualitative judgments and writes Ranking/Final Report. Python controls quantitative arithmetic and approved authority.

Approved zero-company Discovery skips all five downstream agent/task executions and writes `execution_status.json`/Markdown without further searches or model calls. A smaller approved set continues with a shortfall disclosure. Financial/Market/Risk receive the full authoritative Discovery in their descriptions for the lifetime of native execution/retries; their search tools accept approved ticker subsets and stage intents instead of free-form queries. Python constructs queries and rejects out-of-scope targets before cache/budget/provider access. Completed, skipped and failed tasks are distinct in summaries and readable logs.

Each research task receives only Discovery and its own evidence. No sibling task is its prerequisite. Ranking explicitly depends on all four research outputs; Report depends on Ranking. Native CrewAI joins futures before the next synchronous task. A small adapter checks saved approvals and the service drains all launched futures before cleanup on failure. See [framework boundaries](../../docs/ARCHITECTURE.md#native-parallel-research-and-synchronization).

## Evidence and missing information

Search uses configured domain/date filters and stage budgets. Python rejects unexpected provider domains,records original URL/title/content/publication metadata,and assigns unique E001-style IDs under a lock. Duplicate results within a stage reuse an ID. Research may cite its own IDs and approved Discovery citations,not unseen sibling evidence. The final report may cite evidence used in approved research.

Each required parameter contains `status` (AVAILABLE / UNAVAILABLE / UNVERIFIED), typed `value`, `evidence_ids` and `reason`. AVAILABLE requires a meaningful value and collected evidence; unknown values must be null with a reason. Undefined fields remain rejected. Omitted Financial/Market/Risk parameters become explicit UNVERIFIED/null entries with a Python validation reason; omitted Discovery fields remain errors. Discovery has D01-D06, Financial F01-F11, Market M01-M07 and Risk R01-R07; see the exact descriptions in [crew.jsonc](crew.jsonc). An evidence-backed empty risk list means completed research found no material risk; it is distinct from unavailable research.

Financial values carry period, publication date, currency, unit and GAAP basis. Incompatible periods/bases and explicitly mislabeled operating cash flow are quarantined from approved financial values. Ambiguous flow groups are excluded together rather than choosing a reporting period. Ambiguous metrics must be UNVERIFIED, not estimated. Evidence provenance and declared consistency do not independently prove every financial claim.

Python constructs [StockPickerInput](models/stock_picker_input.py) from the four approved snapshots. Stock Picker receives this closed structure, not concatenated raw agent outputs. It has no tools, searches or delegation. Its two qualitative judgments must cite AVAILABLE Market/Risk parameters. The report narrative cannot introduce new evidence IDs or URLs.

Historical v1 models remain internal quantitative projections/replay types. Their old guard fixtures live in tests; they are not the registered execution contracts.

## Shared state and scoring

One locked holder belongs to each execution. Parallel saves retain independent sibling research. Discovery invalidates all descendants; individual research changes invalidate scoring/Ranking/Report only. Snapshots are deep-copied. Atomic stage counters and evidence IDs survive native context copies without leaking into another run.

Hybrid weights remain financial strength 30%, growth 25%, valuation 20%, competitive advantage 15% and risk profile 10%. Existing quantitative formulas are reused. Unknown is neither zero nor high risk.

The default minimum is **60% original weight coverage plus two quantitative categories**. Set `STOCK_PICKER_MINIMUM_SCORING_COVERAGE` in the root environment to change the percentage (0-100); the two-category rule remains. Available weights are normalized for provisional scores. Companies below the policy remain in the research report as unscorable.

Only identical available-category sets share a ranking group, with ticker tie-breaking. There is no overall rank across unlike groups, even when their percentage coverage matches. Category weight coverage is not a measure of factual accuracy; unknown parameters can make an assessment provisional even at 100% category coverage.

Ranking's LLM returns only qualitative judgments/analysis; Final Report's LLM returns only analytical narrative. Python supplies identities, numbers, sources, coverage, exclusions and derived missing-data summaries. A completed native `TaskOutput` prevents a second LLM conversion. Protected saves still refuse scoring after Ranking approval. No verbatim limitation-copying task remains.

Qualitative numeric values marked UNAVAILABLE/UNVERIFIED are discarded to null before native Bedrock Pydantic validation. The global parameter contract stays strict; research output envelopes now apply the separately approved Phase 2B preparation described below. Status, reason and evidence IDs are preserved, and activity.log labels the discarded value as cleanup, not approval. Invalid individual scores are now quarantined as UNVERIFIED/null with diagnostic reasons, preserving valid categories. Original IDs and textual references remain subject to authorization, so a discarded score cannot conceal an unauthorized citation. Undefined fields, malformed statuses/IDs, nontext explanations and company-scope violations still block Ranking. Missing/blank explanations can be quarantined with a Python disclosure. This correction is offline-tested through the installed Bedrock parser and was observed in the targeted Intel live run; the Phase 1 source changes remain offline-only.

## Activity and artifacts

`activity.log` updates continuously beside technical diagnostics. It identifies agents/tasks/companies,parallel progress and the waiting barrier,allowed domains,full COLLECTED/CITED/REJECTED URLs,evidence IDs,blocked searches,scores/ranks,guardrails,provider-reported usage and estimated costs. Missing metrics stay unavailable; native event IDs/call IDs prevent duplicate aggregation. No raw prompts or complete JSON dumps belong in this readable stream.

Existing persistence synchronously saves approved snapshots,retains partial results and invalidation history,formats final Markdown without an LLM,and packages sanitized ZIPs with manifests. [Setup and storage](../../docs/GETTING_STARTED.md#local-execution-artifacts) explain flags and limits. No observability platform or new storage mechanism is introduced.

## Learning priorities and next step

Study [crew.jsonc](crew.jsonc),[ValidatedTask](workflow.py),[runtime state](runtime_context.py),[search policy](research_search.py),then [activity formatting](services/activity.py). Native CrewAI owns execution/retries/context copies. Python owns approval gates,worker draining,dependency invalidation,evidence provenance,scoring and persistence. File formatting and ZIP packaging are supporting code.

Study [research preparation](services/research_validation.py) next: before-model hooks run inside native Bedrock validation. Explicit unknown values are cleared while preserving status/reason/IDs. Invalid known parameters become UNVERIFIED/null with diagnostic reasons; valid parameters survive. Guards enforce company scope and collected evidence and quarantine unsupported parameters, never approving their discarded citations. `research_validation.jsonl` preserves original rejected values and diagnostics; `activity.log` explains each action. No dates, currency, units or facts are guessed.

Research guards return complete TaskOutput objects to avoid another conversion call. The native worker publishes only after its callbacks/export succeed, before resolving its Future. Permanent task/transport failures never become approved unavailable research: Ranking stays blocked, siblings finish safely and their successful results remain. Summaries distinguish research quality from technical task failure. One clear JSON object can lose its prose/fence wrapper; malformed or ambiguous answers remain native errors under existing retry limits.

Ranking and normal Final Report publication now follow successful native task completion, including callbacks/export. Candidate guard output is not approval. Scoring preflight checks every identity/reference before invoking the backend; reporting never repeats scoring. Complete TaskOutput returns preserve the existing no-conversion path.

If narrative generation exhausts native retries after successful approved Ranking, Python can return `report_mode=factual_fallback`, with `narrative=null` and `narrative_status=unavailable`. All approved facts, scores, comparison groups, sources and limitations remain. The report clearly discloses unavailable AI commentary. Overall status is `completed_with_factual_fallback`; the native narrative task remains failed. Research/Ranking failure, cancellation, callback/storage failure and unclassified code errors do not permit fallback.

**Phase 3 implemented/offline-tested:** [native search-to-report fixtures](tests/phase3_native_fixtures.py) use actual agents, tools, normal initialization, Bedrock processing, contracts, guards and Python scoring. Only AWS transport is mocked; no evidence or research approval is seeded. Multiple tool calls, preferred/fallback retrieval, empty/provider failures, scope retries and blocked searches are exercised. Native malformed-status tests corrected an unhashable-status normalization error; global contracts remain strict. Windows atomic file replacement now retries a transient sharing/access error at most three times, without rerunning a task or model call; persistent storage faults still stop execution.

Independent score calculations, financial quarantine boundaries, parallel barriers, partial/zero discovery and permanent failures are covered alongside the existing suites. Mock token accounting is checked per call; CrewAI aggregate counters remain explicitly non-billing metrics. No new live behavior or financial truth is claimed.

**Phase 4 readiness, offline-tested:** `STOCK_PICKER_MAX_LLM_CALLS` defaults to 24. A shared atomic allowance covers native Bedrock inference-handler admissions, including retries, conversion and parallel calls through the supported execution service. Exhaustion stops execution as `budget_exhausted`, drains research workers and preserves partial artifacts; it cannot trigger a factual fallback. Counters distinguish reserved, attempted, completed and failed handlers. SDK-internal HTTP retries, tokens and dollar charges are outside this ceiling. Unsupported configured LLM adapters fail preflight. See [setup and limits](../../docs/GETTING_STARTED.md#llm-call-allowance).

**Next, only with approval:** one-company Phase 4 live validation. AWS authentication, preferred-source retrieval and financial accuracy still require live/manual verification. No paid calls are authorized by offline tests.

## Requirement traceability

The following historical requirement IDs are preserved. References to hierarchy describe main's historical implementation; this branch intentionally changes orchestration as approved. They are not new proof of live functionality.

- **SP-F01, SP-F10:** runtime input validation is implemented; preference suitability beyond the fixed scoring methodology remains pending.
- **SP-F02-SP-F05:** four research guardrails, schemas and search adapters exist; source truth and complete research behavior are not verified.
- **SP-F06, SP-F07, SP-F11:** hierarchical configuration, six dependencies and environment-selected LLM references resolve offline.
- **SP-F08:** hybrid scoring and structured rank/report consistency checks tested; live execution remains unverified.
- **SP-F09:** report schema exists; end-to-end report acceptance pending.
- **SP-N01, SP-N05, SP-N10:** shared environment and credential-handling structure exist; no claim of a full security audit.
- **SP-N02, SP-N03:** use built-in output/usage metrics; a custom execution ledger is not implemented.
- **SP-N04, SP-N06-SP-N08:** global budgets, robust untrusted-content protections and complete failure/evidence handling remain work.
- **SP-N09:** AWS search implementation exists; financial-data selection remains open. Earlier provider comparisons are not the current implementation plan.
