# Architecture and learning map

[Home](../README.md) | [Setup](GETTING_STARTED.md) | [Stock Picker](../projects/stock_picker/README.md)

Reviewed against the working tree on **2026-12-09**. **Implemented** means code exists; **tested** means the stated offline check passed; **planned** means not connected or not implemented. Offline checks do not establish live provider behavior.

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

- [Root loader](../shared/environment.py) anchors `.env` to the repository, overriding matching process settings and preserving variables absent from the file.
- [Launcher](../run.py) loads settings before importing CrewAI, sets the root working directory, parses JSON inputs and calls the execution service.
- [Execution service](../projects/stock_picker/services/execution.py) loads settings for independent callers too, builds a fresh crew with native `load_crew()`, overlays user inputs on JSONC defaults, forces the current date in `RESEARCH_TIMEZONE` (default `America/Los_Angeles`) and validates with `ResearchContext` before kickoff.
- [Project model configuration](../projects/stock_picker/llm_config.py) constructs separate specialist and manager objects from `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`.
- [Shared factory](../shared/frameworks/crewai/llm_factory.py) uses native `LLM(...)` for other models and a narrow subclass for `bedrock/deepseek.v3.2`.

The [compatibility subclass](../shared/frameworks/crewai/bedrock_compat.py) disables stop words for DeepSeek V3.2 because the integration expects this model to reject stop sequences. It retains native CrewAI behavior otherwise. It is an application patch on a framework provider; do not describe it as universal Bedrock behavior or remove it during unrelated changes. Current validation checks construction, not live inference.

Use AWS profiles/sessions locally and IAM roles in a future deployment. Never put actual credentials or local profile identities in documentation.

## Search boundary

[The AWS service](../shared/providers/aws/web_search.py) accepts a query and returns the `results` list from `aws bedrock-agentcore invoke-web-search`. It uses an argument list without a shell, inherited authentication, explicit UTF-8 output and a 60-second timeout.

Why CLI temporarily? CrewAI 1.15.50's Bedrock extra constrains boto3 to `~=1.43.46`. The adapter avoids upgrading the shared SDK merely to access a newer AgentCore operation. This is the rationale recorded in code; the review did not compare SDK service models or verify live operation availability.

[The CrewAI tool](../shared/frameworks/crewai/tools/web_search.py) validates 1-10 results (default three), calls the service and returns JSON. The provider service has no CrewAI dependency, so another framework can reuse it. Requires a compatible AWS CLI, permissions and credentials; search is not financial fact verification.

## Native framework versus application behavior

**CrewAI supplies:** JSONC loading, Python references, task context, manager delegation tools, output conversion, guardrail retries, lifecycle callback invocation and usage metrics.

**This application supplies:** model compatibility, search/scoring adapters, Pydantic contracts, validation rules, date injection, scoped execution and accepted-result retrieval.

Installed 1.15.50 source shows hierarchical tasks execute through the manager. Explicit `task.agent` assignments restrict the manager's delegation choices for each task. Preserve this controlled design; manager instructions requesting arbitrary cross-specialist follow-up do not override that restriction. Offline configuration checks confirm references resolve, not that agents delegate successfully in a live run.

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

The existing input model is the single validation source: nonblank industry, integer company count 1-10, positive integer news days, explicit preference choices and no unknown keys. No new configuration framework or dependency is required. Fresh crews still use Python's cached `llm_config` model objects; restart after changing model settings.

The focused native test uses a small **sequential** crew with mocked `Agent.execute_task` responses. It exercises synchronous kickoff, the registered initialization callback, task processing, the final-report guardrail, one rejection/retry and cleanup. It establishes same-call-context access on that path. It does not establish hierarchical delegation, worker/timeout context propagation, live provider behavior or concurrent Gradio execution. Other service tests mock kickoff and verify the application boundary only.

## Publication dates and bounded evidence

[Shared date helpers](../shared/dates.py) use standard-library `ZoneInfo`. Runtime dates, search publication dates, source models and financial publication dates use the same configured calendar. Aware timestamps are converted before deriving dates; date-only values remain unchanged. Source models retain the original instant. Guardrails continue comparing calendar dates without a one-day tolerance.

The AWS adapter preserves metadata, normalizes `publishedAt` and caps each result's `text` at `WEB_SEARCH_MAX_TEXT_CHARS` (default 2,000). This bounds model-visible text, not AWS response size or search cost. Truncation is explicit and may require a targeted follow-up. See [format handling and retry findings](../projects/stock_picker/README.md#first-live-execution-improvements) for the installed CrewAI behavior and its limits.

## Learning priorities

1. **Framework concepts:** trace JSONC references into the manager, task context, tools, callbacks and guardrail return values.
2. **Reusable business logic:** study [scoring](../projects/stock_picker/services/scoring.py) and [discovery validation](../projects/stock_picker/services/validation.py) independently of CrewAI.
3. **State:** study [runtime context](../projects/stock_picker/runtime_context.py), especially cleanup and copy-on-save/read.
4. **Supporting code:** dotenv loading, CLI arguments and JSON serialization support the lesson; avoid turning them into a configuration framework.

Four research guardrails now store approved snapshots. The hybrid scorer combines Python-derived financial/growth/valuation scores with two evidence-bound agent judgments, then reuses the weighted ranking service. See the [hybrid design and worked example](../projects/stock_picker/README.md#hybrid-scoring-design). Ranking/report consistency guards now compare structured outputs to saved authority without recalculation. Successful research/scoring/ranking updates invalidate stale downstream approvals. The execution service is implemented. The owner reports successful delegation, search, guardrails and retries in the first live attempt; full end-to-end completion and worker-context behavior remain unverified. The [project walkthrough](../projects/stock_picker/README.md#guided-code-walkthrough) covers the flow in detail.
