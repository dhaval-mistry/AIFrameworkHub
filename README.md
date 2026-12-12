# AIFrameworkHub

Learn agentic AI frameworks by building practical applications and understanding how they execute.

**Stock Picker** is the first application: company research using CrewAI, AWS Bedrock (including DeepSeek V3.2), and AWS AgentCore Web Search. A shared Gradio portal and further frameworks are future work.

## Current status

The repository contains a JSONC research crew, shared provider adapters, structured output models, hybrid Python/LLM scoring, runtime context, four research guardrails and two ranking/report consistency guardrails. These foundations have offline tests; they are not a completed research application.

The synchronous [execution service](projects/stock_picker/services/execution.py) connects the CLI to a fresh crew and returns only a guardrail-approved report. Its lifecycle is offline-tested.

The latest live validation on **2026-12-11** approved all four research tasks within nine searches, then stopped during Ranking. Scoring evidence mismatches and unavailable parent scoring authority prevented completion. Risk citation provenance and shared-state corrections are now offline-tested; no corrected live final report has been verified.

Operational settings now come from the environment, with validated DEV defaults, AWS authentication preflight and plain task progress. Publication dates share a configurable timezone, search evidence is bounded and task outputs require JSON. Approved stage outputs and local execution diagnostics can now be retained in unique ignored run directories for offline review. Trusted source filters and stage search budgets are implemented and offline-tested; see [configuration](docs/GETTING_STARTED.md#trusted-research-sources-and-budgets). Risk provenance, shared ranking state and protection against report-time rescoring have offline fixes; corrected live completion remains unverified. The Gradio portal is planned. No paid calls were made for the current corrections.

```mermaid
flowchart LR
    L[Root launcher and environment] --> S[Scoped execution service]
    S --> C[CrewAI Stock Picker]
    C --> B[AWS Bedrock]
    C --> W[AgentCore search via AWS CLI]
    C --> P[Python scoring and validation]
    G[Gradio portal: planned] -.-> S
```

## Project principles

- Learn before implementing; significant changes need the owner's approval.
- Use one root UV environment and one root `.env`.
- Keep business rules separate from framework adapters.
- Use built-in CrewAI output and usage metrics; no observability infrastructure.
- Run live AWS/LLM experiments only with explicit approval.

## Explore

- [Stock Picker](projects/stock_picker/README.md): workflow, implementation status and learning walkthrough.
- [Architecture](docs/ARCHITECTURE.md): shared components and framework boundaries.
- [Getting started](docs/GETTING_STARTED.md): configuration and safe verification.
- [Development guidelines](AGENTS.md): approval, learning and documentation conventions.
