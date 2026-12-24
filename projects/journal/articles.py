"""The list of articles. refresh.py adds to it and the page reads it."""

import json
from pathlib import Path

FOLDER = Path(__file__).parent
ARTICLES_FILE = FOLDER / "articles.json"
COVERS = FOLDER / "covers"


def read_all() -> list[dict]:
    if not ARTICLES_FILE.exists():
        return []
    return json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))


def published() -> list[dict]:
    """Newest first. A card without a category is a draft and stays hidden."""
    ready = [card for card in read_all() if card["category"]]
    return sorted(ready, key=lambda card: card["date"], reverse=True)
