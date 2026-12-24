# Technical details

[Back to Digital Twin](../README.md)

## Who does what

```mermaid
flowchart TD
    UI[ui/page.py<br/>chat page] --> C[chat_service.py<br/>one question, one answer]
    C --> R[rag/<br/>search and prompt]
    C --> T[tools.py<br/>email the owner]
    R --> I[(knowledge/index)]
    F[refresh_knowledge.py] --> I
    T --> E[shared/providers/aws/email.py]
```

Read them in this order: `chat_service.py`, `rag/chat.py`, `rag/vectors.py`, `tools.py`.

The public "How it works" page takes its facts from `ui/how_it_works.py`. Update that file when the design changes.

## Built with

| Part | Choice |
|---|---|
| Page | Gradio, inside Wayhall |
| Embeddings | Amazon Titan Text Embeddings V2 |
| Search | NumPy cosine similarity |
| Chat model | `gpt-oss-20b` on Amazon Bedrock, through the OpenAI client |
| Email | Amazon SES |

There is no agent framework here. The tool loop is plain Python, so you can see each step.

## Settings

All settings are listed in the [configuration reference](../../../docs/GETTING_STARTED.md#digital-twin-settings).

**Email is off until you set it up.** Verify your address in Amazon SES, then set `DIGITAL_TWIN_EMAIL_FROM`.

## Tests

Offline and free:

```powershell
.venv\Scripts\python.exe -m pytest projects/digital_twin/tests
```

## If something goes wrong

| Message | What to do |
|---|---|
| "The chat is not set up yet" | Add the chat URL and key to `.env` |
| "My knowledge search is unavailable" | Run `aws login`, then try again |
| "My knowledge index is unavailable" | [Rebuild the index](KNOWLEDGE.md#refresh-it) |
| Old answers after a rebuild | Start a new chat. The new index loads with the next question |
