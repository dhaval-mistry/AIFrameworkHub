# Stock Picker

[AIFrameworkHub](../../README.md) | [Shared architecture](../../docs/ARCHITECTURE.md) | [Setup and verification](../../docs/GETTING_STARTED.md)

Learn CrewAI by building a research assistant that discovers, compares and ranks US-listed companies in a chosen industry. Its outputs are research candidates, not personalized advice or trading instructions.

## Implementation status

Reviewed **2026-12-11**. The JSONC crew, shared Bedrock/DeepSeek and AgentCore search adapters, structured outputs, hybrid scoring, runtime context, kickoff callback, four research guardrails, and ranking/final-report consistency guardrails exist.

**Offline tested:** 155 Stock Picker tests and seven root tests pass (162 total). Both validators check the configured crew. Operational settings, effective native objects, authentication failures and console cleanup have offline coverage; offline verification blocks external network and AWS subprocess calls.

**Latest live integration, 2026-12-11:** Four research tasks passed within nine searches. The scoring tool returned evidence-mismatch exclusions, but Ranking could not retrieve its saved authority; the run stopped without a final report. Risk accepted invented internal citations. The focused corrections below passed offline validation; no corrected live execution has occurred.

**Implemented:** a scoped synchronous execution service and CLI integration. **Planned:** Gradio portal. Configured tools and passing unit tests do not establish end-to-end research quality.

## Inputs and expected outputs

Inputs: industry; company count (DEV default 1); news days (30); risk tolerance (Moderate); investment horizon (Long). The execution service injects `current_date` from the configured research timezone (default `America/Los_Angeles`) and replaces any caller-supplied date. Native CLI execution bypasses this service. Every task explicitly uses `{current_date}` as its as-of date; financial research must verify the latest reporting period published on or before that date and disclose when it cannot be verified.

Example request: **Semiconductors / 1 company / 30 days / Moderate / Long**. No sample here represents live research.

The intended report includes company profiles/tickers, dated financials, market analysis, bull/bear cases, risks, comparison, scores, up to three research candidates, sources and limitations. The current final Pydantic model caps the shortlist at three, but does not explicitly model every promised Markdown section.

`ResearchContext` rejects blank industry, unknown keys, non-integer counts, company counts outside 1-10 and nonpositive news days. Choices are `Low/Moderate/High` risk and `Short/Medium/Long` horizon. The service merges configured company/news defaults and JSONC preferences with caller inputs and validates before kickoff; the existing kickoff callback validates again when initializing task context.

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
    G --> F[research_financials: validate and save]
    F --> M[analyze_market: validate and save]
    M --> R[evaluate_risks: validate and save]
    R --> S[rank_companies: stock picker]
    S --> O[generate_final_report: stock picker]
    S -. scoring tool when called .-> P[Python scoring service]
```

[crew.jsonc](crew.jsonc) defines full dependencies: financials use discovery; market uses discovery/financials; risk uses all three; ranking uses all four; final reporting uses all five earlier outputs. The diagram shows main execution order.

Installed CrewAI 1.15.50 routes hierarchical tasks through the manager. Explicit assignments restrict delegation to each task's named specialist; manager backstory alone cannot guarantee arbitrary cross-specialist follow-up. Preserve these assignments. Live runs verified delegation through Market; scoring delegation remains unverified. The runtime overlay clears inherited parent task tools so the manager coordinates while workers retain their research/scoring tools.

## Guided code walkthrough

1. [Root launcher](../../run.py): loads settings, parses `--inputs` JSON and calls [execute_stock_picker()](services/execution.py). The service enters an isolated scope, loads a fresh crew using native JSONC loading, applies validated operational settings, merges research defaults, forces the date and validates inputs before synchronous kickoff.
2. [LLM configuration](llm_config.py): JSONC Python references resolve `specialist_llm` and `manager_llm` through the [shared factory](../../shared/frameworks/crewai/llm_factory.py). Environment variables are `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`; the DeepSeek V3.2 compatibility route is preserved.
3. [Models](models/company.py): six task outputs cover discovery, financials, market, risks, ranking and final reporting. Pydantic enforces structure/types/ranges, not factual accuracy. Financial metrics can be null when unavailable.
4. [Lifecycle callback](lifecycle.py): re-exports `initialize_research_context`, registered through `before_kickoff_callbacks`. The callback validates runtime inputs, initializes ContextVar state and clears accepted results.
5. [Discovery guardrail](guardrails/company_discovery.py): accepts a Pydantic result or raw JSON, checks schema and business rules, then returns `(True, result)` or `(False, feedback)`. JSONC allows two guardrail retries. It checks requested date/industry/count, duplicate/empty tickers, source evidence, future dates and explained empty results; it does not independently verify listings or sources.
6. [Runtime context](runtime_context.py): stores trusted inputs separately from model output. Accepted discovery is saved under `find_trending_companies`; save/read return deep copies. This is in-memory, execution-context-local storage, not a persistent database. `research_execution_scope()` restores previous state on exit, including errors. Unit tests cover nested and independent threaded scopes; the service now wraps loading, validation, kickoff and approved-result retrieval in that scope. A native synchronous lifecycle test confirms same-context access; framework worker-thread propagation remains unverified.
7. [Business validation](services/validation.py) and [scoring](services/scoring.py): reusable Python with no CrewAI dependency. [Scoring tool](tools/scoring_tool.py) adapts these rules to CrewAI. Discovery, financial, market and risk guardrails validate and save accepted research. Financial/market/risk stages enforce consistency with discovery; both company and industry risk findings are checked. The [ranking](guardrails/stock_ranking.py) and [report](guardrails/final_report.py) adapters separately preserve authoritative numerical results.

Example: duplicate tickers `AAA` and `aaa` fail discovery validation; downstream financial/market/risk checks reject unexpected or missing companies. Schema validation alone still cannot prove a cited claim is true.

## Hybrid scoring design

These are **educational heuristics**, not scientifically validated investment ratings. Python owns financial strength (30%), growth (25%) and valuation (20%). The existing Stock Picker agent owns competitive advantage (15%) and risk profile (10%). Every category is 0-100; a higher risk score means lower assessed risk.

```mermaid
flowchart LR
    V[Four validated research snapshots] --> L[Existing agent: two qualitative judgments]
    L --> T[Stock Scoring Tool]
    V --> T
    T --> Q[Python quantitative scores]
    Q --> W[Existing weighted calculator and ranking]
    W --> R[Rankings, explanations and exclusions]
    R --> S[Execution-local hybrid_scoring snapshot]
```

### Quantitative rules

[QuantitativeRules](services/hybrid_scoring.py) holds configurable anchors; no new configuration framework or dependency is needed. Scores use a straight line between anchors, capped at 0 and 100. Missing/non-finite values are unavailable, never imputed as zero.

- **Financial strength:** equal mean of available profitability, cash flow, balance and margin components. Profitability uses net income/revenue: net margin 0%=0, 20%=100. FCF/revenue uses the same anchors. Balance uses `(cash - debt)/revenue`: -50%=0, +50%=100, requiring non-negative cash/debt. The margin component averages available operating margin (0%=0, 25%=100) and gross margin (0%=0, 60%=100).
- **Growth:** reported revenue YoY, -10%=0 and +30%=100. Existing research has no earnings-growth time series, so none is invented. A single margin level is not a growth rate.
- **Valuation:** mean inverse-linear score for available meaningful trailing/forward P/E: positive multiples <=10 score 100, >=40 score 0. Negative, zero and non-finite multiples are unavailable. Trailing P/E also needs supported positive earnings; known zero/negative net income or EPS makes it unusable. Positive forward P/E may still be used for a loss-making company, explicitly as forecast evidence.

Each category is rounded half-up to two decimals. The unchanged [weighted service](services/scoring.py) calculates the final total, sorts rounded totals descending and uses normalized ticker order for ties with sequential ranks. Available components can change the financial-strength denominator; their identities and missing-data limitations are disclosed.

Peer median trailing P/E is **descriptive only**: require matching fiscal-period labels, period-end dates, currencies and valuation dates, supported positive earnings and valid statement/quote chronology. No annual/quarterly amount mixing, currency conversion or peer-relative score adjustment is performed. Peer cohort changes do not change a company's quantitative scores.

### Eligibility and exclusions

Ranking requires positive finite revenue, at least two of the four strength components, reported finite revenue growth and at least one usable valuation multiple. Statements need an identified fiscal period/currency and period end <= publication <= valuation date <= research date.

Both qualitative assessments need nonblank explanations and evidence URLs that exist in accepted research: competitive URLs must belong to that company's market findings; risk URLs must belong to its company or industry risks. Unsupported/omitted assessments exclude the company rather than creating a neutral score. Every financial-research candidate is considered even when the LLM omits it. All-ineligible results have an empty ranking plus explicit reasons.

### Agent rubric and protected inputs

Use the same rubric within the existing ranking task; no new agent or scoring-only model call:

- **Competitive advantage:** 0-24 weak/eroding position; 25-49 limited differentiation; 50-74 supported strengths with credible competition; 75-100 durable evidence-backed advantages.
- **Risk profile:** 0-24 severe unresolved exposure; 25-49 substantial exposure; 50-74 manageable risks/mitigations; 75-100 limited identified exposure supported by evidence.

Every judgment includes `score`, `explanation`, `evidence_urls` and `limitations`. Reference matching verifies provenance, not whether an explanation logically follows from a source. Human review remains important.

The tool accepts only ticker and the two qualitative assessments. Its schema rejects financial metrics, quantitative scores, totals, ranks and other extra fields. It reads discovery/financial/market/risk snapshots from trusted ContextVars, checks execution identity, and derives company names and numeric facts from those snapshots. Python supplies `score_explanations`, retains qualitative judgments and saves authoritative results under `hybrid_scoring`.

The ranking and final-report guardrails now verify structured results against saved authority. Preference suitability is discussed separately without changing weights. Free-text summaries still require human review: these checks do not prove narrative truth or extract/check every number embedded in prose.

### Worked synthetic example

For AAA: revenue 1,000m, net income 100m, FCF 100m, cash 500m, debt 300m, operating margin 25%, gross margin 60%, revenue YoY 10%, P/E 25 and forward P/E 16. Assume valid matching dates and source-backed qualitative scores of 80 (competition) and 60 (risk).

- Strength components: net margin 10% -> 50; FCF margin 10% -> 50; net cash/revenue 20% -> 70; margin component -> 100. Mean = **67.5**.
- Growth: **50**. Valuation: mean of trailing score 50 and forward score 80 = **65**.
- Total: `67.5*0.30 + 50*0.25 + 65*0.20 + 80*0.15 + 60*0.10 = 63.75`.

This example is synthetic, not investment guidance. Equal weights inside strength, broad P/E anchors and forecast comparability are MVP assumptions, not sector-normalized or independently calibrated models.

## Ranking and final-report consistency design

Research guards check evidence structure and business rules. The final two guards answer a different question: **did the agent preserve the already accepted result?** They never recalculate financial or weighted scores.

- [validate_stock_ranking()](services/validation.py) compares request metadata and the complete company list against `hybrid_scoring`: eligibility, unique tickers, scores, totals, ranks/order, company names, qualitative assessments, score explanations and limitations. The scoring methodology must be copied too.
- [validate_final_report()](services/validation.py) compares report metadata and an ordered subset of zero to three companies against accepted `rank_companies`. All original score/rank/qualitative fields remain unchanged; excluded companies cannot reappear.
- Both ranking and report use `excluded_companies` as a **ticker-to-reason-list map**, matching tool output. This intentionally replaces the ranking model's earlier free-form string list; producers must update their JSON shape. Reasons may reorder and presentation whitespace/case may differ, but invented or missing reasons fail.
- Company limitations must retain every original caveat. Report `research_limitations` must also contain overall ranking limitations and every ranked company's limitations, even for companies omitted from the shortlist. Copy these structured strings rather than paraphrasing; extra limitations are allowed.
- An empty authoritative ranking remains empty and must carry an explanation. The report preserves exclusions and explains its empty shortlist; it cannot invent a structured recommendation. Nonblank executive summary and conclusion are required.

### Authority, retries and repeated calls

[Runtime state](runtime_context.py) still saves and returns deep copies. The latest **successful** tool save under `hybrid_scoring` is authoritative; a failed call leaves the previous successful result intact. Scoring caching is disabled because identical arguments can refer to different stored research.

Successful saves invalidate the complete downstream suffix of discovery -> financials -> market -> risks -> hybrid_scoring -> ranking -> report. Discovery replacement therefore clears financial/market/risk snapshots too, preventing stale intermediate research from being reused. Earlier stages and unrelated snapshots remain available; equivalent successful resaves are conservatively treated as replacements. The final task must not call scoring again, since that requires ranking to pass again first. This conservative invalidation prevents downstream consumers from reusing stale research.

Thin adapters retrieve canonical models, accept raw JSON or `TaskOutput.pydantic`, call pure validation and return `(False, feedback)` or `(True, validated_model)`. Missing authority produces actionable feedback: run Stock Scoring Tool, or complete `rank_companies` first. Only passing results are saved under `rank_companies` and `generate_final_report`.

Native CrewAI invokes the configured guardrail and handles feedback/retries; our code supplies comparisons and state rules. All six tasks use the validated `STOCK_PICKER_GUARDRAIL_MAX_RETRIES` setting, default two. Offline checks exercise adapter calls and registration. A small native sequential crew additionally verifies callback/task execution and one real guardrail retry with mocked agent responses. An additional native hierarchical test uses mocked responses and real delegation to verify that the manager receives only collaboration tools while the worker retains search. Live research delegation is verified through Market; scoring worker-context propagation remains unverified.

```mermaid
sequenceDiagram
    participant A as Stock Picker Agent
    participant T as Stock Scoring Tool
    participant C as Runtime Context
    participant G as Ranking Guardrail
    participant F as Final Report Task
    participant H as Final Report Guardrail
    A->>T: Qualitative assessments
    T->>C: Save authoritative hybrid_scoring
    A->>G: Ranking output
    G->>C: Retrieve latest successful scoring
    alt Changed scores or missing evidence
        G-->>A: False and correction feedback
        Note over A,G: CrewAI retries within configured limit
        A->>G: Corrected ranking
    else Ranking already matches
        G-->>A: Consistency checks pass
    end
    G->>C: Save accepted rank_companies
    G-->>F: Accepted structured ranking
    F->>H: Report with ordered shortlist
    H->>C: Retrieve accepted ranking
    alt Changed scores, caveats or shortlist
        H-->>F: False and correction feedback
        Note over F,H: CrewAI retries within configured limit
        F->>H: Corrected report
    else Report already matches
        H-->>F: Consistency checks pass
    end
    H->>C: Save generate_final_report
```

Synthetic example, exercised with simulated TaskOutput: Python saves AAA at **63.75**; ranking output changes it to **75.00**; the guard returns `weighted_score must remain 63.75`. A corrected ranking is accepted and its report retains **63.75**. This is offline adapter validation, not a live hierarchical agent run. Retry exhaustion stops task completion; neither new guard adds its own LLM calls.

## Development roadmap and next learning milestone

- **Implemented/tested:** six task guardrails and accepted-result storage; hybrid methodology; deterministic quantitative engine; evidence-bound qualitative input schema; existing weighted/ranking integration. Ten new tests cover rules, missing data, invalid valuation, boundaries/configuration, determinism, peer compatibility, eligibility, evidence identity, override rejection and stored-input integration. Existing adapter tests were updated for its intentional qualitative-only API. Twelve new tests cover rank/report consistency, successful and rejected storage, invalid JSON, exclusions, metadata, shortlist rules and repeated scoring calls.
- **Implemented/offline-tested:** `execute_stock_picker()` wraps the full request, returns only the saved approved final report and resets state on success/failure. CLI JSON parsing and readable approved-report output use the same service.
- **Next, with approval:** address repeated Market research using retained evidence, then validate a complete hierarchical report including scoring context propagation. Gradio remains planned.
- **Deferred:** successful full live validation, financial-provider evaluation, global execution/cost limits and stronger source verification. No observability infrastructure.

Study `calculate_quantitative_scores()` and `rank_hybrid_companies()` in [hybrid_scoring.py](services/hybrid_scoring.py), the narrow [_run adapter](tools/scoring_tool.py), [qualitative/output models](models/ranking.py) and the [10 synthetic tests](tests/test_hybrid_scoring.py). Python computes repeatable arithmetic; the LLM interprets competitive and risk evidence. Context snapshots connect those responsibilities without accepting generated financial facts.

## Requirements and missing documentation

The five former files under `docs/` are absent (their earlier deletion is preserved): **REQUIREMENTS.md, DESIGN.md, AGENTS_AND_TASKS.md, DATA_SOURCES.md and ROADMAP.md**. They were not recreated; this existing overview contains the current project design and roadmap. Recommend restoring them from Git and revising their responsibilities after owner agreement, rather than duplicating this overview.

Existing requirement IDs remain useful tracking references:

- **SP-F01, SP-F10:** runtime input validation is implemented; preference suitability beyond the fixed scoring methodology remains pending.
- **SP-F02-SP-F05:** four research guardrails, schemas and search adapters exist; source truth and complete research behavior are not verified.
- **SP-F06, SP-F07, SP-F11:** hierarchical configuration, six dependencies and environment-selected LLM references resolve offline.
- **SP-F08:** hybrid scoring and structured rank/report consistency checks tested; live execution remains unverified.
- **SP-F09:** report schema exists; end-to-end report acceptance pending.
- **SP-N01, SP-N05, SP-N10:** shared environment and credential-handling structure exist; no claim of a full security audit.
- **SP-N02, SP-N03:** use built-in output/usage metrics; a custom execution ledger is not implemented.
- **SP-N04, SP-N06-SP-N08:** global budgets, robust untrusted-content protections and complete failure/evidence handling remain work.
- **SP-N09:** AWS search implementation exists; financial-data selection remains open. Earlier provider comparisons are not the current implementation plan.

The latest owner direction excludes observability infrastructure; earlier external tracing/stack proposals are superseded.

## Execution service and CLI

Use the [PowerShell examples](../../docs/GETTING_STARTED.md#launcher-behavior). Only `--inputs` and `--help` are accepted for `stock-picker`; native CrewAI CLI flags are no longer forwarded. The service returns an `InvestmentResearchReport`, not raw `CrewOutput`. It fails if the final guardrail has not saved approval. The CLI prints the complete approved model as indented JSON and gives concise errors without echoing input values or provider exceptions. Native CrewAI verbose task output can still appear before the final report.

A future Gradio handler can call `execute_stock_picker({"industry": "Semiconductors"})` directly. It does not need CLI parsing or a working-directory change. The service loads root settings before provider construction. Scope cleanup restores both context tokens even when loading, validation or kickoff fails. This is synchronous execution; no application worker queue or async API is introduced. See the [lifecycle diagram and native/custom boundary](../../docs/ARCHITECTURE.md#application-execution-lifecycle).

## First live execution improvements

### Strict JSON and native retries

The manager and all six tasks now explicitly require one JSON object matching the configured `output_pydantic` schema: no introduction, Markdown fences or closing commentary. Discovery focuses on identity, ticker, exchange and industry evidence; later specialists own financial, market/news and risk analysis.

Installed CrewAI **1.15.50** source explains the format failure:

- `Task._execute_core()` sends a string directly to registered guardrails before task-level conversion. A configured `output_pydantic` alone does not guarantee that the first guardrail sees a model.
- `AgentExecutor._structured_final_answer()` can make an extra schema-constrained call over the same conversation, without research/delegation tools, when schema fitting fails. This can repair formatting without new research, but still costs an LLM call.
- Its `_fit_response_model()` helper recognizes JSON embedded in prose. The finalizer then returns the original prose unchanged, so our strict raw-JSON guardrail can still reject it. An offline regression pins this observed behavior.
- On guardrail failure, `Task._invoke_guardrail_function()` re-executes the agent with the prior output and feedback. In a hierarchy the manager may delegate again. Native post-output converters can extract/refit JSON, but the initial guardrail path runs first; setting a converter alone does not change that order.

**Simplest approach:** retain native handling and strict validation, require JSON in task/delegation instructions, and tell the manager to reuse existing evidence for format-only corrections. Missing or invalid evidence still warrants research. These are behavioral instructions, not a guarantee against repeated searches. No custom parsing or retry framework was added; all six guardrails default to two retries.

### One publication calendar

`RESEARCH_TIMEZONE` defaults to `America/Los_Angeles`. [Shared helpers](../../shared/dates.py) use `ZoneInfo` for the runtime date and timezone-aware publication instants. For the December 8 research date, both `2026-12-09T00:00:00Z` and `2026-12-09T00:27:00Z` normalize to December 8; `2026-12-09T08:00:00Z` normalizes to December 9 and is rejected as future-dated.

The AWS adapter keeps original `publishedAt`, adding `published_date` and `publication_timezone`. `ResearchSource` retains an aware `published_timestamp` and derives its date from that timestamp when supplied. It also accepts an aware timestamp through the older `published_date` field and preserves it. Financial publication dates use the same conversion; fiscal period-end and valuation calendar dates are unchanged. Sources shared by market/risk research receive the same normalization.

Date-only values are never shifted. Naive timestamps without offsets are rejected rather than guessed. Future-date checks still compare against the research calendar date, with no tolerance day; they do not enforce a same-day intraday cutoff. Losing a timestamp upstream cannot be repaired from a date-only value.

### Smaller, targeted searches

The service and tool now default to **three** results; agents can request up to the configured maximum (initially ten) through the generated tool schema. `WEB_SEARCH_MAX_TEXT_CHARS` defaults to **2,000 characters per result**. The adapter caps only `text`, retaining title, URL and publication metadata, and adds `text_truncated`.

Truncated evidence may omit relevant details: make a more targeted follow-up query before relying on an incomplete extract. This reduces model-visible context, not the amount AWS returns or guaranteed search cost. The field mapping follows the [AWS response contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/web-search-api-reference.html).

## Environment-driven execution and research efficiency

Before this change, the manager used 20 iterations, specialists inherited native 25-iteration defaults, and company/news defaults were 5/90 in JSONC. Verbosity and two guardrail retries were also literal settings. Now [config.py](config.py) is the operational overlay, with all recommended [DEV/PROD environment values](../../docs/GETTING_STARTED.md#environment-driven-execution) in one setup guide. Roles, tools, task assignments, dependencies, schemas and controlled hierarchy remain JSONC-defined.

The manager preserves the approved discovery candidates, prefers one delegation per task when sufficient and reuses completed validated work. Competitors are context, never new investment candidates. Follow-up is reserved for materially missing or contradictory evidence.

- **Discovery:** aim for approximately two targeted searches per company when sufficient; empty `recent_developments` is allowed. Avoid detailed earnings/valuation/market research.
- **Financial:** find the latest available period first through official releases/filings, then target missing metrics. Distinguish GAAP/non-GAAP and quarterly/annual/TTM measures, check arithmetic and avoid incompatible comparisons. Unavailable data remains unavailable.
- **Market:** stay within approved candidates/news window, use relevant competitor context and reuse financial evidence.
- **Risk:** independently challenge material issues using validated financial/market evidence; search for gaps or contradictions rather than repeating upstream work.
- **Stock Picker:** keep hybrid scoring, use upstream authority and preserve Python scores/ranks; no independent web search.

These are **prompt-based guidance**, not new mathematical validation or enforced query budgets. Iteration and guardrail limits are enforced native loop controls; search-result ceilings and text limits are enforced by the tool/provider. They do not impose a total request-cost or time budget. Existing schema/business guardrails are unchanged.

The service validates settings and research inputs, checks AWS authentication, runs the native crew and returns only the accepted report. Console task events are temporary and filtered to the main tasks. See [readable log commands](../../docs/GETTING_STARTED.md#readable-local-execution-logs), [AWS preflight](../../docs/GETTING_STARTED.md#aws-authentication-preflight) and [why the 600-second deadline is deferred](../../docs/GETTING_STARTED.md#timeout-limitations). Native usage aggregation can duplicate shared LLM counters and is not a billing total.

**Study next:** settings `from_environment()` -> `configure_crew()` ? service input precedence/preflight -> temporary task events -> unchanged scoring and guardrails. Restart after settings changes. The two observed runs are diagnostic samples, not a controlled performance benchmark.

## Execution evidence

[Configurable local artifact storage](../../docs/GETTING_STARTED.md#local-execution-artifacts) retains each approved research stage, actual Python scoring, ranking and final report in a unique ignored run directory. Storage is synchronous at the validated-save point. Native callbacks provide fail-fast storage checkpoints; native events provide diagnostics without reading request snapshots from event threads.

The final approved model is formatted into Markdown by Python, without another model call. Earlier approvals remain available after a later failure; superseded snapshots are history, not current authority. A sanitized ZIP manifest makes completed and unavailable artifacts explicit. Artifact persistence is offline-tested and retained the two approved research stages from each interrupted live run. Complete end-to-end execution remains unverified.

### Live troubleshooting lessons (2026-12-11)

CrewAI 1.15.50 inherits a specialist agent's tools into `Task.tools` during construction, then offers parent task tools to the hierarchical manager. In attempt 1 the manager performed six direct searches in addition to worker research. `configure_crew()` now assigns a new empty parent task tool list; native delegation still creates worker tasks with the original specialist tools. Attempt 2 recorded no direct manager searches. Do not clear the aliased list in place: that would remove worker tools too.

Native retries re-execute the manager task and can delegate research again. One invalid November 1 event caused a Market retry, followed by more searches and a question back to the same specialist. A native iteration-limit message was also observed; iteration limits do not bound all nested collaborations or total execution time. No retry framework or guardrail relaxation was added.

The authorized two-attempt budget is exhausted. Risk, real scoring-tool ContextVar propagation, ranking approval, final report and successful live cleanup still require a separately approved future run. Existing logs and offline tests should guide the next small correction before further paid execution.


## Trusted sources and efficient research

**Implemented/offline-tested, 2026-12-11:** stage-bound trusted domain filters and fixed per-request search budgets now constrain research across delegations, questions and retries. [Root configuration and trade-offs](../../docs/GETTING_STARTED.md#trusted-research-sources-and-budgets) describe DEV/PROD values and owner-verified official company domains. No paid retest was performed; the previous two live attempts remain the latest live evidence.

Illustrative single-company flow (not a live result): Discovery uses one listing search and at most one verification; Financial searches the latest official report, missing balance-sheet/cash-flow data and valuation; Market uses up to two targeted in-window searches; Risk reviews existing research and uses at most two gap-filling searches. A repeated Market delegation after its second search receives the exhaustion message and must use collected evidence and disclose gaps. Six native tasks, all guardrails and hybrid scoring retain their existing responsibilities and validation.

The manager is instructed to prefer one delegation and repair format/date/metadata errors from collected evidence. Financial instructions consolidate metrics from official statements and check mathematical comparisons. These prompts encourage reuse; they do not guarantee model compliance or factual accuracy. Native task context supplies prior outputs. No research cache, agent, task or custom retry framework was added.

**Next:** inspect offline evidence and obtain separate approval before any further live validation. Gradio and deployment remain planned.


## Risk provenance and shared ranking authority

**Offline correction, 2026-12-11:** the prior live Risk output's invented internal citation URLs are now rejected against actual collected search evidence. Runtime results use a locked execution-local holder so scoring writes in copied/delegated contexts remain visible to the parent ranking guard. No global mutable result dictionary or external communication store is used.

Valid empty scoring results retain exclusions and can complete explained empty rankings/reports. Existing numeric, evidence-identity and report consistency validation remains unchanged. Risk and Stock Picker iteration defaults are now three; Risk/Ranking retries default to one, while Final Report keeps the shared retry setting. See [settings and limitations](../../docs/GETTING_STARTED.md#risk-and-ranking-corrections).

Study `record_collected_evidence()`, `save_validated_result()` and `get_validated_result()` in [runtime_context.py](runtime_context.py), then `validate_risk_citations()` in [validation.py](services/validation.py). ContextVar bindings are copied by native contexts, but the contained execution-owned holder is shared. Deep copies protect model contents from caller mutation.

**Next, with approval:** one live validation of the corrected workflow. Offline delegation, saved-artifact replay and artifact tests passed; no new live completion, latency or cost claim is established. Gradio remains planned.


### Approved ranking becomes read-only

**Implemented/offline-tested, 2026-12-12:** the scoring tool now returns a reuse message before calculation when a ranking is approved. `save_scoring_result()` in [runtime_context.py](runtime_context.py) repeats the approval check and saves under the same execution-local lock, protecting against a ranking approved while scoring was in flight. Pre-approval retries remain possible. Legitimate upstream changes still invalidate dependent approvals and reopen scoring after prerequisites are restored.

No guardrail, model, scoring rule, task assignment or storage behavior changed. Both empty and nonempty approvals are protected. The historical ON score **63.9** survived three attempted report-time scoring calls in offline replay; a labelled synthetic Final Report passed and produced JSON/Markdown through existing storage. This is not a new live report. Native invalid tool arguments can still be rejected before the early check; they do not change accepted results. Live completion remains unverified.
