# Stock Picker

[Home](../../README.md) | [Architecture](../../docs/ARCHITECTURE.md) | [Setup](../../docs/GETTING_STARTED.md)

An educational equity research application using CrewAI1.15.50, AWS Bedrock DeepSeek V3.2, AgentCore Web Search, Pydantic contracts and Python hybrid scoring. A future Gradio portal is planned. These scores are heuristics, not scientifically validated investment ratings.

## Branch and status

`feature/stock-picker-sequential` replaces manager delegation with native sequential processing and three asynchronous research tasks. The hierarchical implementation remains in `main`; no merge is authorized. The five specialists and six tasks remain. Delegation, memory and planning are disabled.

**Implemented/offline-tested:** native parallel research and synchronization, evidence IDs and scope checks, dependency-based invalidation, protected scoring, all six guards, readable activity logging and existing artifact/ZIP persistence. A complete native crew executes with mocked agent/search responses. **Not live-verified:** successful end-to-end execution of this new branch or research accuracy. Earlier live runs failed at unsupported citations or report-time rescoring; they are historical evidence, not this workflow's results.

## Inputs and output

Inputs: industry,1-10 companies,positive news window,risk tolerance (Low/Moderate/High),investment horizon (Short/Medium/Long). Python supplies the current research date in the configured timezone. Multiple companies share fixed stage budgets; increase limits intentionally rather than multiplying automatically.

Output: only a saved,guardrail-approved InvestmentResearchReport. It preserves sources,limitations,eligibility exclusions,category scores and ranks. Valid missing information may continue with nulls/limitations. Failed research validation prevents scoring. An explained empty shortlist is valid.

## Workflow and responsibilities

```mermaid
flowchart TD
    D[Discovery: approved company list] --> F[Financial research]
    D --> M[Market intelligence]
    D --> R[Independent risk research]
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

Each research task receives only Discovery and its own evidence. No sibling task is its prerequisite. Ranking explicitly depends on all four research outputs; Report depends on Ranking. Native CrewAI joins futures before the next synchronous task. A small adapter checks saved approvals and the service drains all launched futures before cleanup on failure. See [framework boundaries](../../docs/ARCHITECTURE.md#native-parallel-research-and-synchronization).

## Evidence and missing information

Search uses configured domain/date filters and stage budgets. Python rejects unexpected provider domains,records original URL/title/content/publication metadata,and assigns unique E001-style IDs under a lock. Duplicate results within a stage reuse an ID. Research may cite its own IDs and approved Discovery citations,not unseen sibling evidence. The final report may cite evidence used in approved research.

Agents provide evidence_id in source objects. Python resolves canonical URLs and rejects unknown IDs,ID/URL mismatches,out-of-scope records and uncollected URLs in every research/Final Report guard. Legacy URL-only output is accepted only when it matches visible collected evidence. The previous ON uncollected financial URL is now rejected before Financial approval,not deferred to Risk.

Do not invent evidence to satisfy a schema. Use null metrics,limitations,omitted unsupported findings or an explained empty shortlist. Provenance does not prove that the collected article supports every generated sentence; that remains a research-quality limitation.

## Shared state and scoring

One locked holder belongs to each execution. Parallel saves retain independent sibling research. Discovery invalidates all descendants; individual research changes invalidate scoring/Ranking/Report only. Snapshots are deep-copied. Atomic stage counters and evidence IDs survive native context copies without leaking into another run.

Hybrid weights remain financial strength30%,growth25%,valuation20%,competitive advantage15%,risk profile10%. Python calculates the first three categories,eligibility,weighted score and deterministic rank. The LLM supplies only evidence-bound competitive/risk judgments. Missing essential categories exclude a company with reasons;higher risk-profile score means lower assessed risk. Risk tolerance/horizon affect suitability narrative,not weights.

Synthetic historical example:63.75 becomes65.25 after a legitimate pre-approval judgment change. After Ranking approval,the tool returns the existing reuse message and a locked save refuses late replacement. Upstream research changes still legitimately invalidate approval. Final Report must preserve accepted scores,order,exclusions and limitations.

## Activity and artifacts

`activity.log` updates continuously beside technical diagnostics. It identifies agents/tasks/companies,parallel progress and the waiting barrier,allowed domains,full COLLECTED/CITED/REJECTED URLs,evidence IDs,blocked searches,scores/ranks,guardrails,provider-reported usage and estimated costs. Missing metrics stay unavailable; native event IDs/call IDs prevent duplicate aggregation. No raw prompts or complete JSON dumps belong in this readable stream.

Existing persistence synchronously saves approved snapshots,retains partial results and invalidation history,formats final Markdown without an LLM,and packages sanitized ZIPs with manifests. [Setup and storage](../../docs/GETTING_STARTED.md#local-execution-artifacts) explain flags and limits. No observability platform or new storage mechanism is introduced.

## Learning priorities and next step

Study [crew.jsonc](crew.jsonc),[ValidatedTask](workflow.py),[runtime state](runtime_context.py),[search policy](research_search.py),then [activity formatting](services/activity.py). Native CrewAI owns execution/retries/context copies. Python owns approval gates,worker draining,dependency invalidation,evidence provenance,scoring and persistence. File formatting and ZIP packaging are supporting code.

**Next,only with approval:** live validation of this branch. No paid execution occurred during implementation. Global hard deadlines,portal concurrency,financial-provider changes and deployment remain outside scope.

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
