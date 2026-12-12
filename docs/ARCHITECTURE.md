# Architecture and learning map

[Home](../README.md) | [Setup](GETTING_STARTED.md) | [Stock Picker](../projects/stock_picker/README.md)

Reviewed against the working tree on **2026-12-11**. **Implemented** means code exists; **tested** means the stated offline check passed; **planned** means not connected or not implemented. Offline checks do not establish live provider behavior.

## Shared architecture

```mermaid
flowchart TD
    UI[Gradio portal: planned] -.-> ES[Synchronous execution service]
    ES --> SP[Fresh Stock Picker crew]
    L[run.py and root .env] --> ES
    SP --> CF[CrewAI LLM factory]
    CF --> BR[AWS Bedrock Converse]
    CF --> DS[DeepSeek compatibility subclass]
    DS --> BR
    SP --> CT[CrewAI tools]
    CT --> AWS[Framework-independent AWS search service]
    AWS --> CLI[Temporary AWS CLI adapter]
    CLI --> AC[AgentCore Web Search]
    CT --> BL[Framework-independent scoring and validation]
```

One root UV environment and configuration serve the current project. There is no database service, separate backend/frontend or observability stack. CrewAI may still initialize its own local SQLite task-output storage, even with memory disabled; this is framework bookkeeping, not an application database design.

## Environment and model selection

- [Root loader](../shared/environment.py) anchors `.env` to the repository, supplying defaults while preserving higher-priority process/deployment settings.
- [Launcher](../run.py) loads settings before importing CrewAI, sets the root working directory, parses JSON inputs and calls the execution service.
- [Execution service](../projects/stock_picker/services/execution.py) loads settings for independent callers too, builds a fresh crew with native `load_crew()`, validates operational settings, applies them to public CrewAI fields, overlays user research inputs on configured defaults, forces the current date in `RESEARCH_TIMEZONE` (default `America/Los_Angeles`) and validates with `ResearchContext` before kickoff.
- [Project model configuration](../projects/stock_picker/llm_config.py) constructs separate specialist and manager objects from `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`.
- [Shared factory](../shared/frameworks/crewai/llm_factory.py) uses native `LLM(...)` for other models and a narrow subclass for `bedrock/deepseek.v3.2`.

The [compatibility subclass](../shared/frameworks/crewai/bedrock_compat.py) disables stop words for DeepSeek V3.2 because the integration expects this model to reject stop sequences. It retains native CrewAI behavior otherwise. It is an application patch on a framework provider; do not describe it as universal Bedrock behavior or remove it during unrelated changes. Current validation checks construction, not live inference.

Use AWS profiles/sessions locally and IAM roles in a future deployment. Never put actual credentials or local profile identities in documentation.

## Search boundary

[The AWS service](../shared/providers/aws/web_search.py) accepts a query and returns the `results` list from `aws bedrock-agentcore invoke-web-search`. It uses an argument list without a shell, inherited authentication, explicit UTF-8 output and a 60-second timeout.

Why CLI temporarily? CrewAI 1.15.50's Bedrock extra constrains boto3 to `~=1.43.46`. The adapter avoids upgrading the shared SDK merely to access a newer AgentCore operation. This is the rationale recorded in code; the review did not compare SDK service models or verify live operation availability.

[The CrewAI tool](../shared/frameworks/crewai/tools/web_search.py) exposes the configured result default and maximum (initially 3 and 10) in its generated input schema, calls the service and returns JSON. The provider service has no CrewAI dependency, so another framework can reuse it. Requires a compatible AWS CLI, permissions and credentials; search is not financial fact verification.

## Native framework versus application behavior

**CrewAI supplies:** JSONC loading, Python references, task context, manager delegation tools, output conversion, guardrail retries, lifecycle callback invocation and usage metrics.

**This application supplies:** model compatibility, search/scoring adapters, Pydantic contracts, validation rules, date injection, scoped execution and accepted-result retrieval.

Installed 1.15.50 source shows hierarchical tasks execute through the manager. Explicit `task.agent` assignments restrict the manager's delegation choices for each task. Preserve this controlled design; manager instructions requesting arbitrary cross-specialist follow-up do not override that restriction. Live integration verified this delegation through Market. The runtime overlay clears parent task tool lists inherited from specialists, preserving worker tools and keeping the manager on native collaboration tools.

## Application execution lifecycle

[`execute_stock_picker(inputs)`](../projects/stock_picker/services/execution.py) is the reusable boundary for the CLI and future Gradio handlers. Native `load_crew()` builds agents/tasks and resolves JSONC references. Native `crew.kickoff(inputs=...)` invokes the registered before-kickoff callback, interpolates inputs, executes tasks and runs guardrails/retries. We preserve these mechanisms.

Our scope starts before loading and ends after result retrieval. The existing callback initializes ContextVar inputs and clears accepted snapshots. Guardrails save passing results. The service ignores raw `CrewOutput` and reads `generate_final_report`, converting its data to the canonical `InvestmentResearchReport`. Missing approval raises an error. `finally` resets both context tokens on success or failure, restoring an enclosing scope if present.

```mermaid
sequenceDiagram
    participant CLI
    participant S as Execution service
    participant C as Native crew loader/kickoff
    participant X as Execution scope
    participant A as Callback, agents and tasks
    participant G as Guardrails
    CLI->>S: Parsed JSON inputs
    S->>X: Enter isolated scope
    S->>C: Load fresh JSONC crew
    S->>S: Merge defaults, force date, validate
    S->>C: kickoff(inputs)
    C->>A: Initialize context, execute tasks
    A->>G: Structured results
    alt All tasks succeed
        G->>X: Save approved final report
        C-->>S: CrewOutput (not used as authority)
        S->>X: Read approved report
        S->>X: Reset context tokens
        S-->>CLI: Canonical report
    else Loading, validation or execution fails
        S->>X: Reset context tokens in finally
        S-->>CLI: Exception; readable failure message
    end
```

The existing research input model is the single validation source for research inputs: nonblank industry, integer company count 1-10, positive integer news days, explicit preference choices and no unknown keys. No new configuration framework or dependency is required. Fresh crews still use Python's cached `llm_config` model objects; restart after configuration changes.

The focused native test uses a small **sequential** crew with mocked `Agent.execute_task` responses. It exercises synchronous kickoff, the registered initialization callback, task processing, the final-report guardrail, one rejection/retry and cleanup. It establishes same-call-context access on that path. A separate mocked native hierarchical test verifies manager/worker tool separation and delegation. Neither test establishes real scoring worker/timeout context propagation or concurrent Gradio execution. Other service tests mock kickoff and verify the application boundary only.

## Publication dates and bounded evidence

[Shared date helpers](../shared/dates.py) use standard-library `ZoneInfo`. Runtime dates, search publication dates, source models and financial publication dates use the same configured calendar. Aware timestamps are converted before deriving dates; date-only values remain unchanged. Source models retain the original instant. Guardrails continue comparing calendar dates without a one-day tolerance.

The AWS adapter preserves metadata, normalizes `publishedAt` and caps each result's `text` at `WEB_SEARCH_MAX_TEXT_CHARS` (default 4,000). This bounds model-visible text, not AWS response size or search cost. Truncation is explicit and may require a targeted follow-up. See [format handling and retry findings](../projects/stock_picker/README.md#first-live-execution-improvements) for the installed CrewAI behavior and its limits.

## Operational configuration boundary

CrewAI 1.15.50's JSONC loader resolves Python references and literal settings, but does not interpolate environment references for these numeric/Boolean fields. [Stock Picker configuration](../projects/stock_picker/config.py) applies validated public fields after native loading: manager/specialist iteration limits, verbosity and task retries. Those duplicate literals and company/news defaults have been removed from JSONC. Architecture, tools, task IDs, dependencies, output contracts, memory/planning and hierarchy stay in JSONC. Bare native CLI use bypasses this application overlay and is not the supported entry point.

[Shared search settings](../shared/settings.py) control the tool schema and provider limits. [AWS preflight](../shared/providers/aws/auth.py) checks the SDK credential chain with STS before kickoff. [Execution output](../projects/stock_picker/services/execution_output.py) uses public native task events for temporary, append-only console handlers; it does not export traces or create logging infrastructure.

```mermaid
flowchart LR
    E[Process environment] --> C[Validated settings]
    F[Root dotenv defaults] --> C
    J[Native JSONC crew loader] --> O[Public settings overlay]
    C --> O
    O --> V[Research input validation]
    V --> A[AWS authentication preflight]
    A --> K[Synchronous native kickoff]
```

See [DEV/PROD values, logs and timeout findings](GETTING_STARTED.md#environment-driven-execution). The unsafe native synchronous agent timeout remains disabled; no 600-second deadline is claimed. New efficiency instructions and lower DEV limits are offline-tested controls, not measured speed or quality improvements.

## Learning priorities

1. **Framework concepts:** trace JSONC references into the manager, task context, tools, callbacks and guardrail return values.
2. **Reusable business logic:** study [scoring](../projects/stock_picker/services/scoring.py) and [discovery validation](../projects/stock_picker/services/validation.py) independently of CrewAI.
3. **State:** study [runtime context](../projects/stock_picker/runtime_context.py), especially cleanup and copy-on-save/read.
4. **Supporting code:** dotenv loading, CLI arguments and JSON serialization support the lesson; avoid turning them into a configuration framework.

Four research guardrails now store approved snapshots. The hybrid scorer combines Python-derived financial/growth/valuation scores with two evidence-bound agent judgments, then reuses the weighted ranking service. See the [hybrid design and worked example](../projects/stock_picker/README.md#hybrid-scoring-design). Ranking/report consistency guards now compare structured outputs to saved authority without recalculation. Successful research/scoring/ranking updates invalidate stale downstream approvals. The execution service is implemented. Two authorized integration attempts on 2026-12-11 verified delegation, search and two approved research stages. Market retry repeated research; both attempts were interrupted. Full completion and scoring worker-context behavior remain unverified. The [project walkthrough](../projects/stock_picker/README.md#guided-code-walkthrough) covers the flow in detail.

## Local evidence boundary

The optional [artifact adapter](../projects/stock_picker/services/artifacts.py) observes successful [runtime snapshot saves](../projects/stock_picker/runtime_context.py) synchronously. It does not change guardrails or scoring. Its execution-local writer binding is restored alongside the research scope. Native task callbacks stop at a task boundary on storage failure; native diagnostic event handlers never read ContextVars.

Each run has separate JSON authority snapshots, UTF-8 diagnostics, a safe configuration/summary and deterministic report Markdown. Files and ZIPs remain under ignored output storage. Superseded approvals are archived separately. This is local evidence retention, not an observability platform or execution queue. See [storage and termination limitations](GETTING_STARTED.md#local-execution-artifacts).


## Research policy boundary

The runtime settings bind each research tool to its stage. The project policy creates trusted-domain/publication filters; the shared AWS provider dispatches them unchanged and invokes a reservation callback immediately before its single CLI attempt. A locked counter holder belongs to each initialized research execution; copied native contexts share that holder without sharing budgets across runs. No mutable global counter or event-thread budget inference is used. [Configuration and limitations](GETTING_STARTED.md#trusted-research-sources-and-budgets) cover coverage trade-offs. Scoring and research validation are unchanged.


Risk citation provenance uses the execution-local collected URL set at the research search boundary. The pure validation service compares proposed citations to that set. Validated snapshots and this evidence set share an execution-owned locked holder across copied native contexts; the ContextVar binding is restored at scope exit. The existing synchronous artifact observer runs after authoritative saves and preserves its invalidation/history behavior. See [offline correction limits](GETTING_STARTED.md#risk-and-ranking-corrections).


The scoring-specific `save_scoring_result()` checks for accepted ranking and saves under the same execution-local lock. The tool also checks before calculation. This keeps report-time tool calls from replacing ranking authority, without changing general snapshot saves or legitimate upstream invalidation. No task-tracking layer was added.
