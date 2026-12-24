# Mahantai Journal

[Home](../../README.md)

The fourth door in Wayhall. It shows a card for each Medium article, with a link to its YouTube video. It uses no AI and no AWS calls.

```mermaid
flowchart LR
    F[Medium and<br/>YouTube feeds] --> R[refresh.py<br/>run by hand]
    R --> A[articles.json<br/>and covers]
    A --> Y[You check it and<br/>add a category]
    Y --> P[Journal page]
```

## Add a new article

1. Run the refresh command. It is free and only reads public feeds.

```powershell
.venv\Scripts\python.exe run.py projects/journal/refresh.py
```

2. Open [articles.json](articles.json). Check the description and the video, then fill in `category`. A card without a category stays hidden.
3. Start Wayhall again and look at the card.
4. Publish Wayhall as described in [Wayhall on AWS](../../deploy/README.md).

The command never changes the text of cards you already have. It only adds a video if one was missing.

Digital Twin has its own refresh, so run that too if it should know about the article.

## Files

| File | What it does |
|---|---|
| [refresh.py](refresh.py) | Reads the feeds and writes drafts. Study this one. |
| [articles.py](articles.py) | Reads the list and hides drafts |
| [ui/page.py](ui/page.py) | Draws the cards |

## Good to know

- Covers are saved here as small copies, so the page does not depend on Medium.
- The reading time is an estimate: 240 words a minute.
- Medium's feed lists only recent articles. Older cards stay in the list.

## Status (2026-12-24)

Offline-tested, and the refresh command has read the real feeds. Not on AWS yet.
