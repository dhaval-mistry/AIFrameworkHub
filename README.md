# AIFrameworkHub

Learn agentic AI by building practical applications and understanding their execution.

**Stock Picker** uses CrewAI 1.15.50, AWS Bedrock DeepSeek V3.2, AgentCore Web Search and hybrid Python/LLM scoring. One shared root UV environment and `.env` serve the repository. A shared Gradio portal remains planned.

## Current branch

`feature/stock-picker-sequential` implements the approved simplified workflow. `main` preserves the earlier hierarchical implementation; this branch is not merged into it.

```mermaid
flowchart LR
    D[Company Discovery] --> F[Financial]
    D --> M[Market]
    D --> R[Risk]
    F --> B[All three approved]
    M --> B
    R --> B
    B --> S[Stock Picker and Python scoring]
    S --> O[Approved Final Report]
```

Research runs concurrently through native CrewAI asynchronous tasks. Python validates fixed research contracts and collected evidence, quarantines invalid parameters with retained diagnostics, calculates coverage-aware rankings, assembles the report and retains local JSON, technical logs and a readable `activity.log`. A Python factual report can preserve approved results when final AI commentary fails, with an explicit fallback status. Native mocked search-to-report execution verifies tools, contracts, guards and scoring from empty evidence/approval state; **no new live success or research accuracy is claimed**.

## Explore

- [Stock Picker overview](projects/stock_picker/README.md): workflow, responsibilities and learning priorities.
- [Architecture](docs/ARCHITECTURE.md): native framework behavior and application boundaries.
- [Getting started](docs/GETTING_STARTED.md): environment, launcher, tests and artifacts.
- [Development agreement](AGENTS.md): approval and learning conventions.

Use offline checks routinely. Paid AWS/LLM execution requires separate approval. No observability infrastructure, database service, Gradio implementation or deployment is introduced.
