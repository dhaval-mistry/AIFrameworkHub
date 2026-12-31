# Knowledge

[Back to Digital Twin](../README.md)

The twin knows only what is in its index. Refresh it when you publish something new.

## Where it comes from

| Source | How it gets in |
|---|---|
| Career, skills, projects | Edit the files in `knowledge/manual/`. Start each topic with a `##` heading |
| Full resume | Edit `knowledge/manual/master_resume.md`. Leave out phone, email and address |
| Medium | Automatic, from the public feed |
| YouTube | Automatic: titles and descriptions only |
| GitHub | Automatic: every useful `.md` file in the public repos. Files to skip, such as AI tool instructions and plans, are listed in `knowledge/sources.json` |

For full video content, export captions from YouTube Studio. See [how to name the files](../knowledge/manual/youtube/README.md).

## Refresh it

```mermaid
flowchart LR
    A[1. Edit notes] --> B[2. Preview<br/>free] --> C[3. Rebuild<br/>small AWS cost] --> D[4. Ask a question<br/>new index loads by itself]
```

**Preview.** Read `knowledge/source_preview.json` before you continue:

```powershell
.venv\Scripts\python.exe run.py projects/digital_twin/refresh_knowledge.py --preview
```

**Rebuild.** Text that did not change is reused, so it costs nothing again:

```powershell
.venv\Scripts\python.exe run.py projects/digital_twin/refresh_knowledge.py
```

**Check.** Asks 9 test questions and shows which sources were found (small AWS cost):

```powershell
.venv\Scripts\python.exe run.py projects/digital_twin/evaluate_retrieval.py projects/digital_twin/evaluation/questions.json
```

GitHub allows 60 free requests an hour, and one refresh uses about 25. The files themselves do not count. If the limit is reached, the last complete copy is used.

## Keep it safe

- Emails and US-style phone numbers are removed automatically. Still read the preview.
- Do not add private or company-confidential text. The index is public on GitHub.
- Private repos are never read. Keep it that way, because anyone can chat with the twin.
- If you make a repo private, refresh the knowledge, then merge and deploy it. Until then the twin still knows its old text.
