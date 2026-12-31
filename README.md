# AIFrameworkHub

Learn agentic AI by building small, practical applications and studying how they execute.

## Stock Lens

A CrewAI crew that researches one company, given by its ticker symbol, with AWS Bedrock (DeepSeek V3.2) and AgentCore Web Search. Python validates the evidence, scores the company and assembles the report. Its code lives in `projects/stock_picker`.

- **Branch:** `main` holds everything and matches the live site. The earlier hierarchical version is in Git history at commit `bf2ffcf`.
- **Status (2026-12-22):** completed end to end live from the command line (Live Test #3) and once from the browser (Live Test #5), one company each, before the switch to one ticker. A one-ticker run also succeeded on the AWS server on 2026-12-23.
- **Not investment advice:** research output is experimental.

## Digital Twin

A chatbot that answers questions about Dhaval's work, projects, articles and videos. It finds matching text in a local index (RAG) and answers from it. Its code lives in `projects/digital_twin`. Start with its [README](projects/digital_twin/README.md).

## QueryQuest

Ask a question and get a short report with sources. Three small agents plan, search and write, in plain Python with Claude on AWS Bedrock. Its code lives in `projects/query_quest`. Start with its [README](projects/query_quest/README.md).

## Mahantai Journal

Cards that link to Dhaval's Medium articles and YouTube videos. It uses no AI. Its code lives in `projects/journal`. Start with its [README](projects/journal/README.md).

## Wayhall

Wayhall is the one Gradio portal for every app in this repository: a main hall with a door per app. Stock Lens, Digital Twin, QueryQuest and Mahantai Journal are open. A fifth door leads to UNShaken, a separate app. Start it with `.venv\Scripts\python.exe run.py wayhall`. It listens on this computer only. See the [Wayhall plan](docs/WAYHALL_PLAN.md) and [how it runs on the server](deploy/shared/README.md).

## Read in this order (about 15–20 minutes)

1. [Stock Lens README](projects/stock_picker/README.md): what it does, setup, running, tests and reading the results (about 10 minutes).
2. [Architecture](docs/ARCHITECTURE.md): design decisions and who owns what between CrewAI and Python.
3. [Configuration reference](docs/GETTING_STARTED.md): every setting, search rule and artifact detail.
4. [AGENTS.md](AGENTS.md): working agreement and safety rules for contributors and AI assistants.

One shared UV environment and root `.env` serve the repository and the portal.
