# AIFrameworkHub

Learn agentic AI frameworks by building practical applications and understanding how they execute.

**Stock Picker** is the first application: company research using CrewAI, AWS Bedrock (including DeepSeek V3.2), and AWS AgentCore Web Search. A shared Gradio portal and further frameworks are future work.

## Current status

The repository contains a JSONC research crew, shared provider adapters, structured output models, hybrid Python/LLM scoring, runtime context, four research guardrails and two ranking/report consistency guardrails. These foundations have offline tests; they are not a completed research application.

The synchronous [execution service](projects/stock_picker/services/execution.py) connects the CLI to a fresh crew and returns only a guardrail-approved report. Its lifecycle is offline-tested.

Live integration on **2026-12-11** used two authorized attempts. Both approved Discovery and Financial Research; Market Intelligence was interrupted after repeated research. The second run rejected an out-of-window event. No approved final report was produced; live scoring and downstream context propagation remain unverified.

Operational settings now come from the environment, with validated DEV defaults, AWS authentication preflight and plain task progress. Publication dates share a configurable timezone, search evidence is bounded and task outputs require JSON. Approved stage outputs and local execution diagnostics can now be retained in unique ignored run directories for offline review. Trusted source filters and stage search budgets are implemented and offline-tested; see [configuration](docs/GETTING_STARTED.md#trusted-research-sources-and-budgets). The Gradio portal is planned. Paid requests were limited to the two authorized integration attempts.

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
