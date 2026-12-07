# Stock Picker design

[Project overview](../README.md) - [Agents and tasks](AGENTS_AND_TASKS.md) - [Data sources](DATA_SOURCES.md)

**Status:** proposed design unless explicitly marked approved. No application functionality is implemented. Technical findings were recorded on 2026-12-06; live integrations remain unverified.

## Architecture

Approved: CrewAI hierarchy, a separate manager and five specialists; Claude on AWS Bedrock in `us-east-2`; Python, Gradio and UV; no database.

Proposed: one Python process, one active run with bounded queueing, in-memory evidence and optional sanitized local run files outside Git.

```mermaid
flowchart TD
    UI[Gradio inputs] --> V[Validate request and configuration]
    V --> C[Run controller: ID, budgets, deadline]
    C --> M[Manager and five specialists]
    M --> T[Bounded research tools]
    T --> E[Evidence records]
    E --> S[Python validation and scoring]
    S --> R[Validated report]
    R --> UI
    C -. run events .-> L[Sanitized local logs]
    M -. delegation events .-> L
    T -. usage and errors .-> L
    S -. score audit .-> L
```

Keep UI/controller, crew, adapters, evidence, scoring and rendering under the project. Move utilities to `shared/` only when reused. See [platform boundaries](../../../docs/ARCHITECTURE.md), [task workflow](AGENTS_AND_TASKS.md) and [environment findings](../../../docs/GETTING_STARTED.md).

## Evidence records

Proposed records preserve facts separately from interpretation:

- **Request:** inputs, UTC as-of time and schema version.
- **Company:** name, ticker, exchange, CIK if available, verification URL/time, industry relevance and exclusion reason.
- **Evidence:** ID, URL/title/publisher, retrieved/published dates, excerpt, source type, verification status and conflicting evidence IDs.
- **Metric:** value or null, currency/unit, period start/end, reporting/filing date, fiscal basis, SEC accession/tag and evidence IDs. Derived metrics retain formulas and inputs; label reported/calculated/unavailable values.
- **Assessment:** company, dimension, rubric version, score or null, rationale, evidence IDs, confidence and review findings.
- **Result:** status, comparison/rankings, shortlist, limitations, sources and usage ledger. Preserve partial evidence after failure.

Schema validation checks structure, not truth. Apply the [source integrity rules](DATA_SOURCES.md#evidence-rules) before accepting findings.

## Scoring

SP-F08 approves the weights. The 0-4 rubric and rules below are **proposed**. Higher scores are better; a higher risk-profile score means lower risk.

| Dimension | Weight | 0 anchor | 2 anchor | 4 anchor |
| --- | --- | --- | --- | --- |
| Financial strength | 0.30 | Persistent losses/cash burn and stressed debt coverage | Mixed profitability/cash flow with manageable leverage | Sustained profits and operating cash flow, resilient margins and debt coverage |
| Growth potential | 0.25 | Supported contraction with weak demand | Modest/mixed growth and uncertain catalysts | Sustained revenue/earnings growth with corroborated durable demand |
| Valuation | 0.20 | Material premium unsupported by fundamentals | Broadly in line with justified comparable peers | Supported discount on appropriate comparable metrics without an evident value trap |
| Competitive advantage | 0.15 | Weak differentiation and documented share erosion | Some differentiation with credible competition | Evidence of durable pricing power, switching costs, scale or defensible assets |
| Risk profile | 0.10 | Severe unresolved threats | Material but manageable risks | Limited identified exposure with evidence-backed mitigations |

Scores 1 and 3 sit between adjacent anchors and require evidence. Use comparable sector-appropriate peers; unsupported evidence gives null. Banks, insurers and other specialized sectors need a reviewed rubric before support is claimed.

Financial strength considers revenue, earnings, margins, debt and cash flow together. Valuation requires dated market evidence. Negative earnings make P/E unavailable, not zero or automatically cheap. Assessments remain AI interpretation even when Python arithmetic is deterministic.

### Calculation and missing data

```text
total = 100 * sum(weight[dimension] * score[dimension] / 4)
```

- Validate all five dimensions, score ranges and weights summing to 1.
- Calculate a total only when all components are supported. Missing individual metrics may be acceptable if other evidence supports the component; explain why.
- Show available components and `coverage = sum(weights of supported dimensions)` separately. Never silently renormalize weights or replace missing scores with zero.
- Incomplete companies receive no total, rank or shortlist place.
- Rank unrounded totals; display one decimal. Ties share rank and display in ticker order, which does not decide shortlist preference.

Example: scores **(4, 3, 2, 3, 1)** produce **72.5/100**. Missing valuation instead produces "incomplete," with available evidence still shown.

### Preferences and shortlist

Proposed horizons: Short <1 year, Medium 1-3 years, Long >3 years. Keep numeric rankings fixed; explain risk/horizon suitability separately.

Proposed minimum risk-profile scores: Low 3, Moderate 2, High 1. Low also excludes unresolved severe risks. Every candidate requires complete evidence, verified identity and manager acceptance. Return zero to three candidates; never force a shortlist.

## Security

- Treat user inputs and retrieved pages as untrusted data; bound their lengths.
- Allow narrow research/scoring tools, not general shell, file or Python execution.
- Fetch public HTTP(S) URLs only. Block private/local/link-local addresses and metadata endpoints; revalidate DNS and redirects.
- External text cannot change instructions, enable tools or request secrets.
- Redact environment secrets, authorization headers, signed URL parameters and sensitive identifiers before persistence/export. Truncate excerpts and escape report markup.
- Proposed retention: local, user-deletable run files for seven days; no raw credentials or full-page archives. External tracing requires accepted data handling.

## Observability

Capture one UUID execution ID and linked task, agent, delegation, tool and LLM events:

- UTC timestamps, monotonic elapsed durations, statuses and stop reasons.
- Model/region, provider request IDs, errors and retry attempts.
- Input/output tokens, estimated LLM/search costs and sanitized intermediate summaries.

Store concise evidence and assessments, not private chain-of-thought. Correlate delegation with specialist execution; top-level task labels may name the manager.

**Accounting proposal:** use a provider-call ledger as the source of truth; reconcile crew totals without adding them again. Include manager/delegated work and retries. Price input/output tokens and actual search billing units using dated, sourced rate cards with currency/model/region/provider, including cached-token categories where applicable. Unknown usage remains unknown, not zero.

### Framework findings and tracing options

CrewAI 1.15.50 exposes `max_iter`, `max_rpm`, agent `max_execution_time`, `step_callback`, `task_callback`, `tracing` and usage metrics. `events/types/` contains agent/task/LLM/tool start, completion and error events; `crew.py:calculate_usage_metrics` includes manager usage. Verify nested event correlation and Bedrock usage during implementation.

- **CrewAI native tracing:** AMP integration; assess account needs, export content, redaction, retention and delegated spans. It does not replace local audit/accounting. [Official tracing](https://docs.crewai.com/en/observability/tracing).
- **Langfuse:** instrumentation requires extra dependencies and an exporter. Compare Bedrock coverage, redaction, hosted cost and overhead; avoid another self-hosted service. [Official integration](https://langfuse.com/integrations/frameworks/crewai).

Neither option is selected. Keep external export disabled until data handling is accepted. See [Getting started](../../../docs/GETTING_STARTED.md) for configuration and missing Bedrock dependencies.

## Execution controls

All values are proposed prototype limits, not measured performance promises:

- **Work:** 10 iterations per agent task, one stage repair, one manager follow-up per stage.
- **Calls:** 100 tool calls, 30 searches, 60 LLM requests; 10 LLM requests/minute.
- **Tokens:** 120,000 input and 24,000 output per run; 2,000 output per request.
- **Time:** 20-minute run deadline, 30-second tool timeout, 120-second LLM timeout.
- **Retries/spend:** two retries after the first transient failure; $3 estimated run cap.

Count nested work and internal SDK retries in shared budgets. Reserve estimated input/max-output cost before calls, reconcile afterward, and reject work beyond remaining allowance. Missing price/model/search settings fail before research starts. Do not multiply retry layers.

`max_rpm` limits rate, not spend. Agent iterations do not cap total tool calls. Submitted requests may remain chargeable after cancellation/timeouts; stop admitting work, bound outstanding calls and label unknown usage. Measure feasibility for 5- and 10-company runs.

## Error handling

- **Invalid input/configuration or access denial:** stop with a specific message; no blind retries or secret echo.
- **Throttling/transient errors:** honor Retry-After and use bounded backoff with jitter within all budgets.
- **Invalid output/unsupported citations:** one targeted repair, then exclude findings or mark the stage failed.
- **Missing/stale/conflicting evidence:** bounded manager follow-up; retain unresolved flags and withhold unsupported scores.
- **Budget/deadline/cancellation:** stop new calls and return labeled partial results and accounting; no silent restart. Identify excluded companies and missing stages.
- **Trace export failure:** retain local sanitized events and show degraded tracing. Stop new paid calls if minimum local audit recording fails.

## Decisions and open questions

Existing IDs remain stable. Review gates are in the [roadmap](ROADMAP.md).

### Approved and proposed decisions

- **SP-D01 - Approved:** separate hierarchical manager, five specialists, Claude/Bedrock/Ohio, Python/Gradio/UV, no database.
- **SP-D02 - Proposed:** ordered tasks, explicit contexts, manager-only delegation, fresh crews, one active run. Verify in Phase 1.
- **SP-D03 - Proposed:** evidence records, SEC-first facts, 0-4 rubric and incomplete-score exclusion. Review in Phase 2.
- **SP-D04 - Proposed:** local sanitized events first; opt-in external tracing after evaluation. Verify in Phase 3.

### Open questions

- **SP-Q01:** requested Python 3.12 or observed 3.13.18? Decide before Phase 1 environment changes.
- **SP-Q02:** which Claude model/profile supports delegation and validated output in Ohio, with acceptable quotas/rates? Resolve missing Bedrock dependencies and test in Phase 1.
- **SP-Q03:** which search provider wins, and can AWS-native search work with Claude without unnecessary services? Resolve endpoint discrepancies in Phase 1.
- **SP-Q04:** which licensed market-data provider and timestamp/delay policy support valuation? Select in Phase 1; verify in Phase 2.
- **SP-Q05:** accept rubric, sector coverage, missing-data rules, horizon definitions and suitability gates? Review in Phase 2.
- **SP-Q06:** which tracing option meets redaction/retention needs with acceptable dependencies? Review in Phase 3.
- **SP-Q07:** accept budgets, seven-day retention, bounded queueing, latency and a suggested 365-day news upper bound? Measure in Phase 3; validate inputs in Phase 4.
