# Digital Twin

[Home](../../README.md) | [Design](docs/DESIGN.md) | [Knowledge](docs/KNOWLEDGE.md) | [Technical details](docs/TECHNICAL.md)

Chat with an AI version of Dhaval. Ask about his work, projects, articles or videos.

This is a learning project, not a product. It shows how **RAG** works: find the right text first, then let the model answer from it.

```mermaid
flowchart LR
    Q[Your question] --> S[Find matching text]
    K[(Dhaval's notes,<br/>articles, videos, repos)] --> S
    S --> M[Chat model]
    M --> A[Answer]
    M -.->|wants to connect| E[Email to Dhaval]
```

## Try it

1. Add the `DIGITAL_TWIN_*` values to the root `.env`. Copy the names from [.env.example](../../.env.example).
2. Sign in to AWS: `aws login`
3. Start Wayhall:

```powershell
.venv\Scripts\python.exe run.py wayhall
```

4. Open the **Digital Twin** door.

Each question makes small paid AWS calls.

## What you can learn here

| Idea | Where to look |
|---|---|
| Turn text into numbers (embeddings) | [rag/embeddings.py](rag/embeddings.py) |
| Search by meaning | [rag/vectors.py](rag/vectors.py) |
| Answer only from evidence | [rag/chat.py](rag/chat.py) |
| Let a model use a tool | [tools.py](tools.py) |

## Status (2026-12-23)

- **Offline-tested:** chat flow, search, email tool and page.
- **Run live:** the index rebuild (315 passages). The 8 search checks ran on an earlier index, before the master resume was added.
- **Checked live by the owner:** the chat replies in Wayhall, and the certifications answer uses the newest index. Other answers have not been checked one by one.
- **Not run live yet:** email.
- See [Knowledge](docs/KNOWLEDGE.md) to refresh the index.
