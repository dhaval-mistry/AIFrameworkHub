# Architecture

[Home](../README.md) | [Setup](GETTING_STARTED.md) | [Stock Picker](../projects/stock_picker/README.md)

Reviewed 2026-12-21 for `feature/stock-picker-sequential`. Main retains the previous hierarchy. Implemented and offline-tested behavior below is not a claim of live success.

## Application boundary

The [root launcher](../run.py) loads the shared `.env`, then calls [execute_stock_picker](../projects/stock_picker/services/execution.py). The service validates inputs/settings, constructs a fresh crew, performs AWS authentication preflight and returns the saved guardrail-approved report or an explicit Python no-companies status. Separate executions own separate state.

The existing DeepSeek stop-sequence behavior, native Bedrock integration and AWS CLI search provider are preserved. The compatibility adapter now adds the inference allowance described below. CrewAI 1.15.50's Bedrock extra constrains the installed boto3 integration; CLI search avoids upgrading it. AWS credential profiles locally and future IAM roles are preferred over hardcoded keys. No live API compatibility claim is inferred from offline tests.

## Native parallel research and synchronization

```mermaid
sequenceDiagram
    participant C as Native CrewAI
    participant D as Discovery
    participant F as Financial
    participant M as Market
    participant R as Risk
    participant S as Stock Picker
    C->>D: Execute and validate
    D-->>C: Approved company list
    par Independent research
        C->>F: Discovery context only
    and
        C->>M: Discovery context only
    and
        C->>R: Discovery context only
    end
    F-->>C: Approved output or exception
    M-->>C: Approved output or exception
    R-->>C: Approved output or exception
    C->>C: Join all futures before synchronous task
    C->>S: Require all three saved approvals
    S->>S: Python scoring, then Ranking guard
    S->>S: Final Report guard; no rescoring
```

Installed native `Task.execute_async()` copies ContextVars into a worker thread. Sequential CrewAI processing collects futures before its next synchronous task. Each research task explicitly names Discovery as its sole context; Ranking names all four research outputs.

The small [ValidatedTask adapter](../projects/stock_picker/workflow.py) uses those native methods. It registers native futures and checks approvals before Ranking/Report execution. Native future processing can raise on the first failed future while siblings remain active. [drain_research_tasks](../projects/stock_picker/runtime_context.py) therefore waits for every registered worker before artifact/event cleanup. This is not a new orchestrator, timeout thread or hard cancellation mechanism. A hung provider can still delay completion; existing provider timeouts remain relevant.

No Research Manager is constructed. All five specialists retain explicit assignments and delegation is disabled. Memory/planning remain disabled. The unused historical manager definition is not loaded.

## Phase 2A: company scope and expected no-results

After approved Discovery with zero companies, the existing task adapter returns raw skip receipts for five downstream tasks. Research returns already-completed standard Futures, without starting workers; synchronous Stock Picker tasks do not enter their agent or approval/scoring paths. These receipts are not research approvals. The real Discovery output lets native Crew finalize; the service returns a separate `NoCompaniesFoundReport` and saves `execution_status.json`/Markdown. It does not fabricate investment-report or research files. Invalid Discovery remains a failed execution.

For nonempty Discovery, each research description binds the same full approved snapshot through native agent/guard retries. An asynchronous call's description is restored by a done callback only after the worker and guards finish; restoring on execute_async return would remove authority too early. Ordinary native parallel scheduling, dependencies, context copying and future draining remain intact.

Research tool targets are typed approved ticker subsets plus a stage-specific intent. Python constructs queries from approved names/tickers/exchanges and fixed intent templates; free-form research queries are rejected. Discovery keeps its industry-query interface. Output scope errors list expected, received, missing, unexpected and duplicate companies. Market competitor facts remain allowed within an approved company's analysis; they do not authorize another company row or search target.

A partial approved set proceeds normally. Python adds the requested/approved shortfall to report limitations and artifacts. Existing task events and explicit skip notices distinguish completed, skipped and failed outcomes. After failure, never-started tasks are marked skipped only after active siblings drain. Manifests separate intentional skipped outputs from unavailable failed outputs. There is no failed-agent acceptance, native conversion redesign or report fallback in Phase 2A.

## State and dependency invalidation

The execution-local holder contains snapshots, collected evidence and an RLock. Copied contexts share the holder rather than rebinding independent result dictionaries. Saves and reads retain deep-copy protection.

Discovery changes invalidate every dependent result. Financial, Market and Risk changes invalidate scoring, Ranking and Report, **not sibling research**. Scoring changes invalidate Ranking/Report; Ranking changes invalidate Report. Completed siblings therefore survive every completion order.

The scoring-specific protected save refuses replacement after Ranking approval under the same lock. The early tool check avoids unnecessary calculation; the locked check protects late completion. Upstream changes still legitimately reopen scoring after prerequisites are restored.

## Evidence ID lifecycle

The [search policy](../projects/stock_picker/research_search.py) applies configured domains, dynamic publication bounds and atomic stage budgets. Unexpected provider domains are rejected before evidence registration. Official domains require owner approval; LLM suggestions never extend the allowlist.

Python allocates E001-style IDs under the existing state lock and retains full URL, title, content and original publication metadata. Duplicate URLs within one stage reuse an ID; separate stages get independently scoped records. Research sees its own results and citations in approved Discovery, not unseen sibling searches. Reporting may cite collected sources present in approved research.

Active research schemas require fixed typed parameters and forbid extra fields. Each parameter references Python-managed evidence IDs; no LLM-authored URL mapping is accepted. Source visibility and publication-date checks precede snapshot approval. Historical v1 models support pure-formula regression and saved-artifact replay, not current execution.

Before Ranking and Report, ValidatedTask replaces raw aggregated context with a [StockPickerInput](../projects/stock_picker/models/stock_picker_input.py) built from approved snapshots. The input is bound to the task description for the duration of execution because native guard retries replace context with feedback. Every retry retains the same approved input; the description is restored afterward. The three native workers and synchronization barrier are unchanged. The analyst has no tools; only fixed competitive-advantage and risk judgments enter Python scoring.

The [coverage scoring service](../projects/stock_picker/services/contract_scoring.py) reuses existing quantitative formulas and weights. It normalizes available weights and ranks identical category sets separately. Default minimum coverage is 60% with two quantitative categories; the percentage is configurable. Unscorable companies retain their research.

The [report assembler](../projects/stock_picker/services/report_assembly.py) combines approved research/ranking with a closed narrative. Python derives missing-data summaries and source metadata. The guard returns a fully populated native TaskOutput so CrewAI does not invoke an LLM to re-export authoritative fields. Before that guard is reached, Bedrock itself validates RankingAnalysis. Field-level qualitative validators discard numeric unknowns before the shared availability invariant; they never rewrite status, reason or evidence IDs. Existing approval guards remain responsible for evidence authorization. The native parser, rather than only mocked Agent output, is covered by offline transport tests. Valid incomplete research, including no scorable companies, can produce JSON and Markdown without verbatim caveat copying.

## Phase 2B: parameter validation and task failure

Implemented and offline-tested December 13, 2026 (CrewAI 1.15.50; no new live verification). [Research preparation](../projects/stock_picker/services/research_validation.py) runs from research-envelope before validators, including native Bedrock `response_model.model_validate`. The global leaf contract remains strict. Known Financial/Market/Risk parameters are validated independently; bad or omitted parameters become explicit UNVERIFIED/null projections with Python reasons, no inferred metadata and no approved evidence IDs. Financial compatibility rules have one shared implementation. Ambiguous statement groups are quarantined rather than selecting a winner.

Explicit UNAVAILABLE/UNVERIFIED non-null values are discarded while retaining status, reason and evidence IDs. Discovery receives only this cleanup, with no identity recovery. Undefined fields, company-scope errors and malformed envelopes remain blocking errors. Contextual guards enforce collected evidence, visibility and publication/reporting dates; offending parameters are quarantined and the complete candidate is strictly revalidated. Original data and parameter diagnostics are retained separately in `research_validation.jsonl` and summarized in the readable activity log.

The existing Bedrock adapter accepts a single unambiguous JSON object with an optional formatting wrapper. Invalid final research JSON is recorded and raised into native error handling; no separate conversion repair or new retry loop is added. Research guards return full TaskOutput objects. [ValidatedTask](../projects/stock_picker/workflow.py) publishes only after native core execution and callbacks succeed, before its worker Future resolves. Persistence errors revoke that stage's approval. Native joins, approval gates and worker draining remain authoritative.

A successfully validated output can contain no usable parameters; that is research quality, not a failed task. A permanent technical agent failure is never replaced by approved all-null research. Ranking stays blocked, successful siblings remain saved, and no Phase 2C report fallback is introduced. Existing budgets/retry limits and scoring formulas are unchanged. Combined queries over 200 characters fail before reservation and advise selecting fewer approved tickers; no automatic splitting or extra search occurs.

## Phase 2C: qualitative recovery and factual fallback

Implemented and offline-tested December 13, 2026 against CrewAI 1.15.50; no new live verification. A before validator prepares the two qualitative categories before native Bedrock parsing. Invalid scores/explanations become explicit UNVERIFIED/null candidates, with originals retained in existing validation diagnostics. Valid categories and existing unknown-numeric normalization remain unchanged. Submitted IDs and original textual references remain visible to authorization; malformed statuses/IDs, extra fields, wrong companies and unauthorized evidence still block approval.

Python preflights all company/evidence references before scoring. Scoring formulas, weights, coverage and groups are unchanged. Ranking and normal report guards return complete candidate TaskOutput objects; the existing task adapter now publishes them only after native core execution/callbacks/export succeed. Approved Ranking stays frozen during reporting.

The final task uses a scoped failure record to identify typed Bedrock provider/schema failures or exhausted narrative-guard rejection. Native CrewAI 1.15.50 raises plain Exception for guard exhaustion; the adapter recognizes its actual synchronous raise boundary, not message text or queued event timing. This version-sensitive boundary is tested through native execution. Unknown application/configuration errors, callbacks, cancellation, assembly and storage errors remain failures; retries are not increased.

After a classified narrative failure, the service re-reads current approved research/Ranking and uses the existing report assembler with `narrative=null`. Report mode/status/disclosure identify Python factual fallback. No new scores, research or AI conclusions are generated. Existing JSON/Markdown persistence saves the factual report without adding a successful native report approval. The narrative task remains failed while the overall outcome is `completed_with_factual_fallback`; normal completion, no-companies status and technical failure remain distinct. Console/CLI, summary and manifest use the same distinction, including when output saving is disabled.

Phase 3 now verifies native search-tool calls followed by JSON extraction, complete mocked search-to-report without seeded evidence/approvals, malformed status types, financial quarantine boundaries and previous zero/permanent-failure cases. One Phase 3 application correction requires a string status before set membership in research normalization; lists/dicts now reach existing strict validation and recorded quarantine/rejection rather than raising TypeError. No status is coerced into AVAILABLE. A second narrow correction retries Windows sharing/access errors on atomic JSON replacement up to three attempts (50 ms between attempts). It repeats filesystem I/O only; persistent faults still fail closed without new model calls.

The integration fixture replaces only SDK/CLI/STS transport; normal crew loading, agents, tools, initialization, parallelism, validation and scoring execute. A fixture-only AWS profile with no keys prevents dependence on owner credentials, and external sockets are blocked. It checks model-visible tool results, exact outgoing budgets and independent score arithmetic. This is offline behavior verification, not real retrieval/model-quality validation. Phase 4 live approval is still required; no total LLM-call ceiling is currently enforced.

## Phase 1 source policy

The existing search tool accepts constrained preferred/fallback source groups. Python selects configured domains, never arbitrary model-provided hosts; Discovery starts with directory sources. Company-specific templates use collected/approved identities, without a built-in candidate list. One lookup makes at most one outgoing request against the unchanged stage budget. A fallback is another explicit lookup, not a hidden retry.

Market lookups distinguish recent news from background competitive research. Active validation owns the citation age by parameter: M03/M04/M05 may use the configurable 365-day background bound; M01/M02/M06/M07 retain the requested recent window. Every source still undergoes future-date and visibility checks. AVAILABLE Market evidence needs a publication date; dates are never fabricated from retrieval time. The research wire contracts and global availability invariant remain unchanged.

A small completed-query record shares the existing execution-local search-state lock. Keys include stage, normalized query, source group, purpose, domains, dates, count and text limit. Success/empty/filtered responses can be reused with their original IDs; provider errors are not retained. Native tool caching is disabled so it cannot retain an error or bypass policy. No persistent cache, cross-stage sharing or in-flight query coalescing exists.

The research adapter returns explicit retrieval outcomes and the existing activity log reports outcome/reuse. Retrieval success does not prove relevance or numerical truth. All Phase 1 behavior is offline-tested; AWS retrieval of the preferred screeners is not verified. Phase 1 itself added no company-scope gate or failure handling; the separate Phase 2A scope layer is described above. No retry-framework redesign, failed-agent acceptance or report fallback was added. [Setup](GETTING_STARTED.md#search-settings) lists operational settings.

## Logs and artifacts

The execution service also binds one [atomic inference allowance](../shared/execution_budget.py). Native parallel workers inherit the same holder; native retries and converters re-enter the existing [Bedrock adapter](../shared/frameworks/crewai/bedrock_compat.py). Four handler overrides cover synchronous, asynchronous and streaming inference without replacing CrewAI orchestration. Configuration rejects uncovered active LLM adapters. Exhaustion is a technical stop, with worker draining and partial artifacts. The allowance bounds native handler admissions, not SDK-internal HTTP retries, tokens or billing; see [setup](GETTING_STARTED.md#llm-call-allowance). This control is offline-tested, not live-verified.

The existing [artifact observer](../projects/stock_picker/services/artifacts.py) synchronously saves approved snapshots. Native events supply diagnostics without reading ContextVars on event-handler threads. Parallel attribution uses task IDs rather than the most recently started task.

The readable [activity formatter](../projects/stock_picker/services/activity.py) shares the run lock, flushes each line and uses the existing sanitizer. It distinguishes COLLECTED, CITED, REJECTED and BLOCKED URLs; logs evidence IDs, companies, task activity, approval, waiting/barrier state, scores, exclusions and provider-reported token usage. Call IDs prevent duplicate aggregation. Missing usage stays unavailable; costs are explicitly estimates using stated DeepSeek/search rates before credits, not AWS billing.

`activity.log` is included by existing sanitized ZIP packaging. No external logging, tracing/exporter, database or additional dependency is used. Stream redirection remains CLI-oriented and does not support simultaneous crews sharing process stdout/stderr. Independent executions have isolated snapshots/evidence/budgets; concurrent requests in a future portal still require deliberate stream-capture design.
