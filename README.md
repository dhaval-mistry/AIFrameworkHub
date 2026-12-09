# AIFrameworkHub

Learn agentic AI frameworks by building practical applications and understanding how they execute.

**Stock Picker** is the first application: company research using CrewAI, AWS Bedrock (including DeepSeek V3.2), and AWS AgentCore Web Search. A shared Gradio portal and further frameworks are future work.

## Current status

The repository contains a JSONC research crew, shared provider adapters, structured output models, hybrid Python/LLM scoring, runtime context, four research guardrails and two ranking/report consistency guardrails. These foundations have offline tests; they are not a completed research application.

There is no Gradio portal or application execution service yet. Live smoke-test scripts exist, but were not run in the documentation review.

```mermaid
flowchart LR
    L[Root launcher and environment] --> C[CrewAI Stock Picker]
    C --> B[AWS Bedrock]
    C --> W[AgentCore search via AWS CLI]
    C --> P[Python scoring and validation]
    G[Gradio portal: planned] -.-> L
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
