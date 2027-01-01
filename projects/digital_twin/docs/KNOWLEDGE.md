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

## Update it

Double-click `update_digital_twin.bat` in the main folder. It asks before it pays and before it publishes.

```mermaid
flowchart LR
    A[1. Collect<br/>free] --> B[2. Show<br/>what is new] --> C[3. Learn<br/>under one cent] --> D[4. Test<br/>9 questions] --> E[5. Publish<br/>pull request]
```

Then merge the pull request and update Wayhall on the server. The live twin never visits GitHub, Medium or YouTube. It answers only from the saved index.

- **Before you start:** sign in with `aws login --profile` and the `AWS_PROFILE` name from your `.env`, and with `gh auth login`, and be on the `main` branch.
- **It publishes only knowledge files,** and lists them before it asks.
- **At step 2:** read `knowledge/source_preview.json`. It is exactly what the twin will learn.
- **Text that did not change** is reused, so it costs nothing again.

To run one step by hand:

```powershell
.venv\Scripts\python.exe run.py projects/digital_twin/refresh_knowledge.py --preview
```

GitHub allows 60 free requests an hour, and one refresh uses about 25. The files themselves do not count. If the limit is reached, the last complete copy is used.

## Keep it safe

- Emails and US-style phone numbers are removed automatically. Still read the preview.
- Do not add private or company-confidential text. The index is public on GitHub.
- Private repos are never read. For private work, write a short summary in `knowledge/manual/projects.md` with no code, names or links.
- The twin shares only the GitHub profile link. Code replaces links to your repos in its answers.
- If you make a repo private, refresh the knowledge, then merge and deploy it. Until then the twin still knows its old text.
