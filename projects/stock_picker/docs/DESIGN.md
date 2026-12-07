# Stock Picker design

Status: design proposal, except requirements explicitly marked approved in [REQUIREMENTS.md](REQUIREMENTS.md). Reviewed 2026-12-06. [ROADMAP.md](ROADMAP.md) defines implementation gates. No application code or external API research runs were executed for this design.

## Repository and environment findings

Repository review found three tracked files: `.gitignore`, `pyproject.toml`, `uv.lock`. Existing `docs/`, `projects/`, `shared/` and `tests/` directories contained no files at inspection. The working tree was initially clean. There is no application to extend yet; retain these directories and dependencies until an implementation change requires otherwise.

Read-only checks using `.venv/Scripts/python.exe` found:

| Item | Observed | Implication |
| --- | --- | --- |
| Python | 3.13.18 | Brief requests 3.12; `requires-python = ">=3.12"` allows this mismatch. Resolve intentionally before implementation. |
| CrewAI / crewai-tools | Both 1.15.50 | Installed source is the compatibility baseline. |
| Gradio / python-dotenv | 6.33.0 / 1.2.4 | Already present; no installation needed for design. |
| pytest / ruff | 9.2.0 / 0.17.6 | Available for future checks. |
| boto3 / Langfuse | Neither importable | Native Bedrock execution is not ready; Langfuse adoption would add dependencies. |
| Dependency declarations | Lower bounds, resolved `uv.lock` | Use the lock during implementation; do not assume future upgrades retain these behaviors. |

## Architecture and data flow (proposed; SP-F01–F11, SP-N01–N08)

One Python process hosts Gradio, validates inputs, starts one crew per run and renders a report. Start with one active run at a time and bounded queueing to control spend. Use in-memory research records and optional sanitized local run files outside source control; no database, separate API service, knowledge base or additional framework.

```mermaid
flowchart TD
    U[Gradio inputs] --> V[Validate request and provider configuration]
    V --> R[Run controller: ID, budgets, deadline]
    R --> M[Research manager: hierarchical CrewAI]
    M --> S[Five specialist agents]
    S --> T[Bounded tool adapters]
    T --> X[Search, SEC, selected market data]
    X --> E[Evidence records: facts and provenance]
    E --> M
    M --> C[Python validation and scoring]
    C --> P[Report validation and rendering]
    P --> U
    R -. sanitized events .-> O[Local execution log and optional tracing]
    M -. delegation and status .-> O
    T -. usage and failures .-> O
    C -. score audit .-> O
```

Proposed future boundaries: project-local UI/controller, crew definitions, provider adapters, evidence models, scoring, report rendering and observability. Place code under `projects/stock_picker/` when implementation is authorized; move a utility to `shared/` only when actually reused. No plugin architecture is needed yet.

### Evidence contracts

- Request: industry, risk tolerance, horizon, requested count, news days, UTC as-of timestamp, request schema version.
- Company identity: name, ticker, exchange, CIK when available, verification URL/time, industry relevance, inclusion/exclusion reason. Verify current listing independently of merely finding an old filing.
- Evidence: evidence ID, URL/title/publisher, retrieved time, published date when known, excerpt, source type, verification status and conflicting evidence IDs. Search snippets identify leads; they do not alone verify financial figures.
- Metric: company ID, name, numeric value or null, currency/unit, period start/end, filed/reported date, fiscal basis, SEC accession/tag when applicable, evidence IDs, and reported/calculated/unavailable status. Derived metrics also retain formula and input references. Do not label a model interpretation as verified data.
- Assessment: company, dimension, rubric version, score or null, rationale, evidence IDs, confidence and reviewer findings. Schema validation cannot prove factual truth: source checks remain necessary.
- Result: run status, validated comparison/rankings, shortlist, limitations, source index and usage/cost ledger. Partial evidence and exclusions survive failure.

Financial periods must be comparable: do not mix annual, quarterly and trailing-twelve-month values without labeling and valid conversion. Preserve amendments and resolve conflicting values against the relevant filing rather than selecting the most favorable value. News lookback does not limit financial statement history. Quote timestamps and market-data delay are explicit.

## CrewAI 1.15.50 compatibility findings

Official references: [hierarchical process](https://docs.crewai.com/en/learn/hierarchical-process), [custom manager](https://docs.crewai.com/en/learn/custom-manager-agent), [LLMs](https://docs.crewai.com/en/concepts/llms), [tracing](https://docs.crewai.com/en/observability/tracing). The documentation redirected to version 1.15.50 during review. Local paths below are relative to `.venv/Lib/site-packages/crewai/` and describe inspected source, not a successful live integration.

| Decision | Evidence and consequence |
| --- | --- |
| Approved hierarchical process with a custom manager | `crew.py:validate_process` requires `manager_agent` or `manager_llm` and rejects a manager in `agents`. Supply `process=Process.hierarchical`, the five specialists in `agents`, and a separate `manager_agent` with an explicit Bedrock LLM. No separate `manager_llm` is needed for this custom manager. |
| Manager tools | `crew.py:_create_manager_agent` enables delegation and rejects custom non-delegation tools. Initialize manager without search, finance or scoring tools; CrewAI supplies delegation tools. Specialists own research tools. |
| Task ownership is not specialist execution | `crew.py:_get_agent_to_use` returns the manager in hierarchical mode. `_update_manager_tools` limits delegation to `task.agent` when set, otherwise offers the crew's agents. Proposed baseline: leave task agents unassigned, describe the required lead and review in each task, and validate actual delegation. Do not infer specialist participation from task completion alone. |
| Context and ordering | `crew.py:_get_context` consumes explicit task contexts. Use the ordered six-task list and explicit upstream context. Bounded manager follow-up occurs within a stage; hierarchy does not automatically provide a dependency scheduler or unrestricted task creation. |
| Runtime controls | Installed Agent/Crew fields include `max_iter`, `max_rpm`, agent `max_execution_time`, `step_callback`, `task_callback`, `tracing` and usage metrics. These are useful controls, not a global tool-call/spend/token ceiling; add controller/provider admission checks. |
| Native Bedrock | `llms/providers/bedrock/completion.py` uses Converse and supports region selection via `region_name`, `AWS_DEFAULT_REGION`, `AWS_REGION_NAME`. Prefer explicit `region_name` from configuration and `bedrock/<model-or-inference-profile>` model strings. Package metadata declares `boto3` and `aiobotocore` under the Bedrock extra; boto3 is absent. Installing that extra is a future task. |
| Event and usage coverage | `events/types/` has agent, task, LLM and tool start/completion/error events; `crew.py:calculate_usage_metrics` includes manager usage. Build a sanitized adapter and verify nested delegation correlation and provider usage in a later spike. Avoid adding crew totals to their constituent LLM events. |

The official LLM guide documents native Bedrock through Converse; actual model access, tool calling, region support and structured-output behavior still need a live compatibility check. No model was selected and no AWS credentials were inspected.

## Roles and task dependencies (approved roles; proposed operating rules)

| Agent | Responsibility and boundaries |
| --- | --- |
| `trending_company_finder` | Discover industry-relevant companies; resolve identity and listing evidence. Popularity alone cannot justify selection. Search and identity lookup tools only. |
| `financial_researcher` | Retrieve statements and dated valuation inputs; calculate/validate comparable metrics with source references. SEC and selected market-data adapters; no invented figures. |
| `market_intelligence_analyst` | Analyze dated news, industry changes, competitors and opportunities. Search/fetch tools with date filtering and provenance. |
| `risk_analyst` | Independently challenge the preceding evidence; inspect original sources and disconfirming information, not only optimistic summaries. Flag unresolved contradictions. |
| `stock_picker` | Compare validated evidence, propose rubric assessments, invoke deterministic scoring, and draft ranked research findings and final report. No authority to execute trades. |
| `research_manager` | Delegate, enforce evidence requirements, review risk findings, request bounded follow-up and reject unsupported conclusions. Separate manager; no direct research tools. |

Specialists have `allow_delegation=False` as a proposed default; only the manager coordinates. Each run gets fresh agent/crew instances to prevent state and budget leakage. Disable code execution, persistent memory and unnecessary planning by default. Python arithmetic is a narrow application tool, not arbitrary code execution.

| Task | Intended lead | Explicit upstream context | Validated output |
| --- | --- | --- | --- |
| `find_trending_companies` | finder | request | Verified identities and excluded candidates |
| `research_financials` | financial researcher | discovery | Dated financial facts and missing-data register |
| `analyze_market` | market analyst | discovery, financials | Dated market evidence and growth/competition assessment |
| `evaluate_risks` | risk analyst | discovery, financials, market | Independent challenges, risk register and evidence gaps |
| `rank_companies` | stock picker | all four prior outputs | Validated component assessments and Python score table |
| `generate_final_report` | stock picker | all five prior outputs | Required report sections, citations and shortlist |

```mermaid
flowchart LR
    F[find_trending_companies] --> A[research_financials]
    F --> B[analyze_market]
    A --> B
    A --> C[evaluate_risks]
    B --> C
    F --> C
    C --> D[rank_companies]
    D --> E[generate_final_report]
```

The table defines the full context; the diagram shows the main paths. Start with ordered synchronous tasks to simplify budgets and evidence review. Manager instructions require delegation to the named lead and additional review where needed. The controller rejects a stage that lacks required evidence or specialist participation; this is an application validation gate, not a guarantee supplied by a manager prompt. A failed validation permits one bounded repair, then marks that stage partial/failed. Research gaps consume the original run budget.

## Tools and provider evaluation (SP-N09)

All choices here remain proposed/open. No providers were called or accounts created. Prices and service availability require rechecking when implemented.

| Candidate | Assessment | Proposed next step |
| --- | --- | --- |
| Tavily | Research-oriented search/extraction; published free tier is 1,000 credits/month and pay-as-you-go is $0.008/credit at review. Endpoint/depth determines credits; a credit is not necessarily one research call. [Official pricing](https://www.tavily.com/pricing). | Trial dated news, source quality and per-run credit accounting; candidate default for a small prototype. |
| Serper | Search/news results and a published 2,500-query free offer; do not treat the offer as a recurring allowance. Often requires separate page retrieval/validation. [Official site](https://serper.dev/). | Compare the same sample industries against Tavily, including extraction overhead and current paid plans. |
| AWS-native | Bedrock Web Search is model/API specific; inspected docs describe a Responses route, whereas installed CrewAI native Bedrock uses Converse. AWS also documents an AgentCore search connector, which adds service setup. Neither is automatically available as a CrewAI search tool. [Bedrock search](https://docs.aws.amazon.com/bedrock/latest/userguide/web-search.html), [AgentCore connector](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-target-connector-web-search-tool.html). | Verify exact endpoint, model, Ohio availability, IAM, pricing and bounded usage. Retrieved AWS pages differed on endpoint support, so require a direct compatibility experiment. Defer AgentCore if it adds unnecessary infrastructure. |
| SEC EDGAR | Official submissions and extracted XBRL APIs require no API key. Good primary financial evidence, not a live quote feed; company-specific tags and period normalization need care. [SEC APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). | Recommended financial source subject to prototype mapping. Identify the client with a configured contact User-Agent; throttle and cache under SEC fair access (currently no more than 10 requests/second in aggregate). [SEC developer guidance](https://www.sec.gov/about/developer-resources). |
| Market data | Unselected. Needed for dated prices, market cap and comparable valuation ratios not supplied by SEC alone. | Compare a small licensed API shortlist for US listings, timestamps, fundamentals, split handling, usage/redistribution terms and cost. Without it, disclose unavailable valuation and withhold complete rankings under the proposed scoring policy. |
| CrewAI tracing | Built-in AMP integration and event visibility; not equivalent to a local sanitized audit log. [Official tracing](https://docs.crewai.com/en/observability/tracing). | Assess export content, account needs, retention, redaction and delegated spans. Disable external tracing until data handling is accepted. |
| Langfuse | CrewAI integration documented via instrumentation; extra dependencies and an exporter are required. [Official integration](https://langfuse.com/integrations/frameworks/crewai). | Compare trace coverage, Bedrock usage, redaction, hosted cost and overhead. Do not add a self-hosted service to the MVP. |

Select one search provider for the MVP after a small common benchmark. Require citations, publication dates, useful coverage, controllable requests and an acceptable per-run cost. Do not silently switch to a paid fallback. SEC adapter and chosen search/fetch tools return structured evidence, enforce timeouts, cap result sizes and record usage before returning to an agent.

## Scoring proposal (SP-F08–F10)

Approved weights remain fixed. Proposed rubric v1 uses integers 0–4 per dimension. Apply documented sector-appropriate comparisons; unsupported or noncomparable evidence gives null, not an invented middle score.

| Dimension | Weight | 0 anchor | 2 anchor | 4 anchor |
| --- | --- | --- | --- | --- |
| Financial strength | 0.30 | Persistent losses/cash burn and stressed debt coverage | Mixed profitability/cash flow with manageable leverage | Sustained profits and operating cash flow, resilient margins and debt coverage |
| Growth potential | 0.25 | Supported contraction with weak demand | Modest/mixed growth and uncertain catalysts | Sustained revenue/earnings growth with corroborated durable demand |
| Valuation | 0.20 | Material premium unsupported by fundamentals | Broadly in line with justified comparable peers | Supported discount on appropriate comparable metrics without an evident value trap |
| Competitive advantage | 0.15 | Weak differentiation and documented share erosion | Some differentiation with credible competition | Evidence of durable pricing power, switching costs, scale or defensible assets |
| Risk profile | 0.10 | Severe unresolved threats | Material but manageable risks | Limited identified exposure with evidence-backed mitigations |

Scores 1 and 3 require evidence between adjacent anchors. Financial assessment covers revenue, earnings, margins, debt and cash flow together; valuation uses dated market inputs and appropriate peers. Negative earnings make P/E unavailable, not zero or automatically cheap. Banks/insurers and other specialized sectors may need a reviewed sector rubric; flag them unsupported until one exists. Scoring judgments remain AI-generated interpretation even when arithmetic is deterministic; retain rationale and risk-review challenges.

Python computes `total = 100 * sum(weight[d] * score[d] / 4)` only when all five dimensions are supported. Validate exact dimensions, range and weights summing to 1. Rank unrounded totals descending and display one decimal; ties share rank and display in ticker order, without letting ticker determine shortlist preference. Example scores (4, 3, 2, 3, 1) yield 72.5/100.

Proposed conservative missing-data policy: show available components and `coverage = sum(weights of supported dimensions)` separately; a null component produces no total or ordinal rank, and excludes the company from the shortlist. Never renormalize silently or treat missing as zero. A complete component may still acknowledge missing individual metrics if the rubric can be supported by other appropriate evidence; explain that decision. If fewer than three qualify, shortlist fewer; if none qualify, provide research findings without a shortlist.

Proposed horizon definitions: Short <1 year, Medium 1–3 years, Long >3 years. Preserve numeric rankings across user preferences; use risk/horizon for a separate suitability explanation. Suggested Low-risk shortlist excludes unresolved severe risks and requires risk-profile >=3; Moderate requires >=2; High permits >=1. All require complete evidence, verified identity and manager acceptance; no risk setting overrides missing evidence. Resolve these proposed gates and sector criteria before implementation.

## Observability, limits and error handling

Use one UUID execution ID and child span IDs for tasks, delegated agent work, tools and LLM calls. Correlate delegation tool events to actual specialist execution; top-level task labels alone may name the manager. Capture UTC timestamps and monotonic elapsed times, status transitions, retry attempt, model/region, provider request IDs where available, sanitized excerpts, token counts, cost estimates and stop reason. Store final assessments and concise evidence summaries, not private chain-of-thought.

Maintain a provider-call ledger as the accounting source; crew usage summaries are reconciliation data. Token cost is input/output tokens times configured per-million-token rates; search cost uses actual billed units, not merely HTTP calls. Rate cards include currency, model/region/provider, effective date and source. Record cached-token or other billed categories when applicable. Unknown usage remains unknown; conservative reservations still constrain execution. Framework traces do not replace the cost ledger.

Proposed environment settings: `AWS_DEFAULT_REGION=us-east-2`, `STOCK_PICKER_MODEL`, optional `STOCK_PICKER_MANAGER_MODEL` (defaults to the explicitly selected specialist model), `STOCK_PICKER_SEARCH_PROVIDER`, provider keys, `SEC_USER_AGENT`, and a versioned price configuration. Resolve credentials through the standard AWS chain (local profile/session or runtime role); never print or persist credentials. Reject absent model/search/price settings rather than accidentally using a framework default provider.

Initial proposed run limits, all configurable: 10 iterations per agent task, one repair per invalid stage, one manager follow-up per stage, 100 tool calls, 30 search calls, 60 LLM requests, 120,000 input tokens, 24,000 output tokens, 2,000 output tokens per LLM request, 20-minute overall deadline, 30-second tool timeout, 120-second LLM timeout, two retries after the first transient failure, 10 LLM requests/minute and a $3 estimated spend cap. These are prototype starting points, not measured performance promises; assess whether ten-company runs are feasible within them.

Count manager/delegation activity and retries in shared counters. Reserve estimated input and maximum output cost before each request; reconcile returned usage afterward. Reject another call if allowance or deadline would be exceeded. Account for internal SDK/LLM retries as well as controller retries; do not multiply retry layers. `max_rpm` throttles requests and does not cap spend. Agent iteration limits are not per-run tool limits. Timeout/cancellation can leave an already submitted provider request chargeable: stop admitting calls, bound outstanding work, record unknown final usage and test cancellation behavior rather than promising instantaneous termination.

| Failure | Proposed response |
| --- | --- |
| Invalid inputs/configuration or authentication/access denial | Stop with a specific configuration message; no blind retry or secret echo. |
| Throttling, transient network/service error | Respect Retry-After; bounded exponential backoff with jitter within global deadline/call/spend budgets. |
| Invalid agent schema or unsupported citation | One repair with precise validation errors; then exclude affected findings or fail the stage. |
| Missing/stale/conflicting evidence | Manager requests bounded targeted research; retain unresolved flags and withhold unsupported totals/shortlist. |
| Deadline, budget or user cancellation | Stop new work; render a clearly partial result and final accounting/status. No silent restart. |
| Trace exporter failure | Continue using local sanitized events if healthy; expose observability degradation. If minimum local audit recording fails, stop new paid calls. |

Treat input text and web pages as data, with bounded lengths. Fetch only public HTTP(S) destinations; block local/private/link-local addresses, metadata endpoints and unsafe redirects, and revalidate DNS/redirect targets. Never expose general file, shell or arbitrary Python tools. Redact environment secrets, authorization headers, signed URL parameters and sensitive identifiers before logging/export; truncate excerpts and escape rendered content. Proposed retention is local-only, user-deletable run files for seven days, with no raw credentials or full page archives; retention and optional cloud tracing remain review decisions.

## Decision register and open questions

| ID | Status | Decision or question | Resolution gate |
| --- | --- | --- | --- |
| SP-D01 | Approved | CrewAI hierarchy, separate custom manager, five specialists; Bedrock/Ohio; Python/Gradio/UV; no database. | Preserve throughout implementation. |
| SP-D02 | Proposed | Ordered tasks, explicit contexts, manager-only delegation, fresh crew per run, one active run. | Demonstrate required specialist execution in Phase 1. |
| SP-D03 | Proposed | Evidence contracts, SEC-first facts, fixed-weight 0–4 rubric and incomplete-score exclusion. | Review rubric and fixture results in Phase 2. |
| SP-D04 | Proposed | Local sanitized events first; opt-in external tracing after evaluation. | Demonstrate full event/accounting coverage in Phase 3. |
| SP-Q01 | Open | Use requested Python 3.12 or accept observed 3.13.18? | Decide before environment changes in Phase 1. |
| SP-Q02 | Open | Which Bedrock model/profile supports delegation tools and output validation in us-east-2, at what rate/quota? Missing Bedrock extras must be addressed. | Phase 1 native-provider compatibility check; no installation in this assignment. |
| SP-Q03 | Open | Which search provider wins coverage/date/cost comparison? Can AWS-native search be integrated without unnecessary services or changing the approved LLM provider? | Phase 1 provider decision, including endpoint discrepancy. |
| SP-Q04 | Open | Which licensed market-data provider and timestamp/delay policy support valuation? | Phase 1 selection; Phase 2 evidence validation. |
| SP-Q05 | Open | Accept rubric, sector support, strict missing-data policy, horizon meanings and risk suitability gates? | Phase 2 review before ranking is accepted. |
| SP-Q06 | Open | Which tracing option meets redaction/retention needs and what additional dependencies are acceptable? | Phase 3 evaluation; local events mandatory either way. |
| SP-Q07 | Open | Are proposed budgets, seven-day local retention, news upper bound (suggest 365 days), queueing and latency acceptable? | Phase 3 measured tuning; validate inputs in Phase 4. |

Primary technical concerns are environment mismatch, unavailable native Bedrock dependencies, model/API compatibility, real specialist delegation, financial comparability, incomplete valuation data, and ensuring nested/internal calls cannot bypass accounting. No live Bedrock, search, SEC or tracing integration has been validated yet.
