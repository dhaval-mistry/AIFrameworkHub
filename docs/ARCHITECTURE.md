# Architecture

[Home](../README.md) | [Setup](GETTING_STARTED.md) | [Stock Picker](../projects/stock_picker/README.md)

Reviewed 2026-12-12 for `feature/stock-picker-sequential`. Main retains the previous hierarchy. Implemented and offline-tested behavior below is not a claim of live success.

## Application boundary

The [root launcher](../run.py) loads the shared `.env`, then calls [execute_stock_picker](../projects/stock_picker/services/execution.py). The service validates inputs/settings, constructs a fresh crew, performs AWS authentication preflight and returns only the saved guardrail-approved report. Separate executions own separate state.

The existing DeepSeek stop-sequence compatibility adapter, native Bedrock integration and AWS CLI search provider remain unchanged. CrewAI 1.15.50's Bedrock extra constrains the installed boto3 integration; CLI search avoids upgrading it. AWS credential profiles locally and future IAM roles are preferred over hardcoded keys. No live API compatibility claim is inferred from offline tests.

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

## Logs and artifacts

The existing [artifact observer](../projects/stock_picker/services/artifacts.py) synchronously saves approved snapshots. Native events supply diagnostics without reading ContextVars on event-handler threads. Parallel attribution uses task IDs rather than the most recently started task.

The readable [activity formatter](../projects/stock_picker/services/activity.py) shares the run lock, flushes each line and uses the existing sanitizer. It distinguishes COLLECTED, CITED, REJECTED and BLOCKED URLs; logs evidence IDs, companies, task activity, approval, waiting/barrier state, scores, exclusions and provider-reported token usage. Call IDs prevent duplicate aggregation. Missing usage stays unavailable; costs are explicitly estimates using stated DeepSeek/search rates before credits, not AWS billing.

`activity.log` is included by existing sanitized ZIP packaging. No external logging, tracing/exporter, database or additional dependency is used. Stream redirection remains CLI-oriented and does not support simultaneous crews sharing process stdout/stderr. Independent executions have isolated snapshots/evidence/budgets; concurrent requests in a future portal still require deliberate stream-capture design.
