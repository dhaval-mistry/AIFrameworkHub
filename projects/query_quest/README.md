# QueryQuest

[Home](../../README.md) | [Design](docs/DESIGN.md) | [Technical details](docs/TECHNICAL.md)

Ask a question and get a short report with links to its sources.

This is a learning project. It shows how small **agents** can share one job without any agent framework.

```mermaid
flowchart LR
    Q[Your question] --> P[Planner<br/>chooses searches]
    P --> S[Search<br/>collects evidence]
    S --> W[Writer<br/>writes the report]
    W --> R[Report with sources]
    R -.->|if you press Send| E[Email]
```

## Try it

1. Sign in to AWS: `aws login`
2. Start Wayhall:

```powershell
.venv\Scripts\python.exe run.py wayhall
```

3. Open the **QueryQuest** door, pick an example or type a question, and press **Research**.

Each report makes paid AWS calls: usually 2 model calls and 2 web searches.

## What you can learn here

| Idea | Where to look |
|---|---|
| Run agents in a fixed order | [workflow.py](workflow.py) |
| Get structured data from a model | [agents/bedrock_agent.py](agents/bedrock_agent.py) |
| Write a focused prompt | [agents/planner.py](agents/planner.py), [agents/writer.py](agents/writer.py) |
| Check a model's sources | `check_citations` in [workflow.py](workflow.py) |

## Status (2026-12-23)

- **Offline-tested:** agents, workflow, report, email and page.
- **Run live:** one complete report (10 sources, 41 seconds). Its claims were not checked against the sources.
- **Email does not work live yet:** the first test was refused because the server's AWS rights lack `ses:SendEmail`. It is switched off for now.
- The older QueryQuest website was deleted after Wayhall replaced it.
