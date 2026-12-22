# AIFrameworkHub

Learn agentic AI by building small, practical applications and studying how they execute.

## Stock Picker

A CrewAI crew that researches companies with AWS Bedrock (DeepSeek V3.2) and AgentCore Web Search. Python validates the evidence, scores the companies and assembles the report.

- **Branch:** `feature/stock-picker-sequential` holds the sequential design with parallel research; `main` keeps the earlier hierarchical version.
- **Status (2026-12-21):** completed end to end live once (one company); everything else is offline-tested.
- **Not investment advice:** research output is experimental.

## Read in this order (about 15–20 minutes)

1. [Stock Picker README](projects/stock_picker/README.md): what it does, setup, running, tests and reading the results (about 10 minutes).
2. [Architecture](docs/ARCHITECTURE.md): design decisions and who owns what between CrewAI and Python.
3. [Configuration reference](docs/GETTING_STARTED.md): every setting, search rule and artifact detail.
4. [AGENTS.md](AGENTS.md): working agreement and safety rules for contributors and AI assistants.

One shared UV environment and root `.env` serve the repository. A shared Gradio portal is planned but not implemented.
