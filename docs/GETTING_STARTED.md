# Getting started

[Home](../README.md) · [Architecture](ARCHITECTURE.md)

## Start with the documents

1. Read the [Stock Picker overview](../projects/stock_picker/README.md).
2. Review its [requirements](../projects/stock_picker/docs/REQUIREMENTS.md) and [roadmap](../projects/stock_picker/docs/ROADMAP.md).
3. Resolve the environment and provider questions below before implementation.

There is no application entry point yet. This guide does not require installing dependencies or launching an app.

## Inspect the existing checkout

From PowerShell in `C:\code\AIFrameworkHub`:

```powershell
git status --short
Get-Content pyproject.toml
.venv\Scripts\python.exe --version
.venv\Scripts\python.exe -c "import importlib.metadata as m; print(m.version('crewai'))"
```

These commands inspect an existing environment. If `.venv` is missing, that checkout has not been prepared; do not assume the versions below are installed elsewhere.

## Recorded environment findings

Read-only review on **2026-12-06** found:

- Python **3.13.18**, although the original target was **3.12**. `requires-python >=3.12` permits either; choose intentionally before recreating the environment (SP-Q01).
- CrewAI and crewai-tools **1.15.50**; Gradio **6.33.0**.
- python-dotenv **1.2.4**, pytest **9.2.0**, ruff **0.17.6**.
- `boto3` and Langfuse were not importable. Native Bedrock dependencies must be addressed during implementation.
- `pyproject.toml` uses lower bounds; `uv.lock` records resolved dependencies. Future setup should use UV and the lock rather than silently upgrading packages.

No live Bedrock, search, SEC or tracing integration was validated. No credentials were inspected.

## Planned configuration

These are proposed settings, not an implemented configuration interface:

- `AWS_DEFAULT_REGION=us-east-2`.
- `STOCK_PICKER_MODEL`: an explicitly selected Claude Bedrock model/profile, passed to CrewAI as `bedrock/<model-or-inference-profile>`.
- `STOCK_PICKER_MANAGER_MODEL`: optional override; otherwise use the selected specialist model.
- `STOCK_PICKER_SEARCH_PROVIDER`, provider keys and `SEC_USER_AGENT`.
- Versioned price settings and execution budgets.

Use the AWS credential chain, such as a local profile/session or runtime role. Keep secrets out of Git, reports and logs. Missing settings should fail clearly rather than select another provider.

The installed native Bedrock adapter uses Converse and accepts `region_name`, `AWS_DEFAULT_REGION` and `AWS_REGION_NAME`. Its metadata declares `boto3` and `aiobotocore` in the Bedrock extra. These are CrewAI 1.15.50 source findings, also described in the [official LLM guide](https://docs.crewai.com/en/concepts/llms); installation and live Claude checks remain future work.

See [data sources](../projects/stock_picker/docs/DATA_SOURCES.md) for provider choices and [open decisions](../projects/stock_picker/docs/DESIGN.md#decisions-and-open-questions) for review gates.
