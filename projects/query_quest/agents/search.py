"""Search: runs one web search through Wayhall's shared AWS search helper.

No model is involved. The page text is kept as evidence exactly as returned.
"""

from html import unescape
from urllib.parse import urlsplit

from pydantic import BaseModel

from projects.query_quest.config import positive_int
from shared.providers.aws.web_search import search_web


class Source(BaseModel):
    title: str
    url: str
    finding: str


def search(query: str) -> list[Source]:
    """Return usable pages only: a web link, some text, and no repeats."""
    results = search_web(
        query.strip(), positive_int("QUERY_QUEST_SEARCH_RESULTS", 5, maximum=10)
    )
    sources: dict[str, Source] = {}
    for item in results:
        url = (item.get("url") or "").strip()
        text = (item.get("text") or "").strip()
        link = urlsplit(url)
        if link.scheme in {"http", "https"} and link.netloc and text:
            # Some titles arrive as "doesn&#39;t"; the page escapes them again later.
            title = unescape(item.get("title") or url)
            sources.setdefault(url, Source(title=title, url=url, finding=text))
    return list(sources.values())
