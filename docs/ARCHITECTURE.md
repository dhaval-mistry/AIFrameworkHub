# Architecture and learning map

[Home](../README.md) | [Setup](GETTING_STARTED.md) | [Stock Picker](../projects/stock_picker/README.md)

Reviewed against the working tree on **2026-12-08**. **Implemented** means code exists; **tested** means the stated offline check passed; **planned** means not connected or not implemented. Offline checks do not establish live provider behavior.

## Shared architecture

```mermaid
flowchart TD
    UI[Gradio portal: planned] -.-> ES[Execution service: planned]
    ES -.-> SP[Stock Picker crew]
    L[run.py and root .env] --> SP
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
- [Launcher](../run.py) loads settings before importing CrewAI, sets the root working directory and injects the host's current date. It preserves other caller inputs; this is custom behavior, not CrewAI's default.
- [Project model configuration](../projects/stock_picker/llm_config.py) constructs separate specialist and manager objects from `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`.
- [Shared factory](../shared/frameworks/crewai/llm_factory.py) uses native `LLM(...)` for other models and a narrow subclass for `bedrock/deepseek.v3.2`.

The [compatibility subclass](../shared/frameworks/crewai/bedrock_compat.py) disables stop words for DeepSeek V3.2 because the integration expects this model to reject stop sequences. It retains native CrewAI behavior otherwise. It is an application patch on a framework provider; do not describe it as universal Bedrock behavior or remove it during unrelated changes. Current validation checks construction, not live inference.

Use AWS profiles/sessions locally and IAM roles in a future deployment. Never put actual credentials or local profile identities in documentation.

## Search boundary

[The AWS service](../shared/providers/aws/web_search.py) accepts a query and returns the `results` list from `aws bedrock-agentcore invoke-web-search`. It uses an argument list without a shell, inherited authentication, explicit UTF-8 output and a 60-second timeout.

Why CLI temporarily? CrewAI 1.15.50's Bedrock extra constrains boto3 to `~=1.43.46`. The adapter avoids upgrading the shared SDK merely to access a newer AgentCore operation. This is the rationale recorded in code; the review did not compare SDK service models or verify live operation availability.

[The CrewAI tool](../shared/frameworks/crewai/tools/web_search.py) validates 1-10 results, calls the service and returns JSON. The provider service has no CrewAI dependency, so another framework can reuse it. Requires a compatible AWS CLI, permissions and credentials; search is not financial fact verification.

## Native framework versus application behavior

**CrewAI supplies:** JSONC loading, Python references, task context, manager delegation tools, output conversion, guardrail retries, lifecycle callback invocation and usage metrics.

**This application supplies:** model compatibility, search/scoring adapters, Pydantic contracts, validation rules, date injection, ContextVar state and accepted-result snapshots.

Installed 1.15.50 source shows hierarchical tasks execute through the manager. Explicit `task.agent` assignments restrict the manager's delegation choices for each task. Preserve this controlled design; manager instructions requesting arbitrary cross-specialist follow-up do not override that restriction. Offline configuration checks confirm references resolve, not that agents delegate successfully in a live run.

## Learning priorities

1. **Framework concepts:** trace JSONC references into the manager, task context, tools, callbacks and guardrail return values.
2. **Reusable business logic:** study [scoring](../projects/stock_picker/services/scoring.py) and [discovery validation](../projects/stock_picker/services/validation.py) independently of CrewAI.
3. **State:** study [runtime context](../projects/stock_picker/runtime_context.py), especially cleanup and copy-on-save/read.
4. **Supporting code:** dotenv loading, CLI arguments and JSON serialization support the lesson; avoid turning them into a configuration framework.

Four research guardrails now store approved snapshots. The hybrid scorer combines Python-derived financial/growth/valuation scores with two evidence-bound agent judgments, then reuses the weighted ranking service. See the [hybrid design and worked example](../projects/stock_picker/README.md#hybrid-scoring-design). Ranking/report consistency guards now compare structured outputs to saved authority without recalculation. Successful research/scoring/ranking updates invalidate stale downstream approvals. The execution service remains planned; actual hierarchical retry and ContextVar propagation behavior still need approved live testing. The [project walkthrough](../projects/stock_picker/README.md#guided-code-walkthrough) covers the flow in detail.
