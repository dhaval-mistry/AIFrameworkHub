"""Add new Medium articles to the Journal. Run it by hand; it costs nothing.

It reads the public Medium and YouTube feeds, then saves a draft card and a
small cover image for each new article. A draft has no category, and the page
hides it until you give it one in articles.json. That is your chance to check
the text and the video. Cards you already have keep their text.
"""

import html
import io
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests
from PIL import Image

from projects.journal.articles import ARTICLES_FILE, COVERS, read_all

MEDIUM_FEED = "https://medium.com/feed/@mahantai"
YOUTUBE_FEED = (
    "https://www.youtube.com/feeds/videos.xml?channel_id=UC5AVopbspv_F_XF3FwJLAIg"
)
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
WORDS_PER_MINUTE = 240
COVER_WIDTH = 800
VIDEO_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:embed/|shorts/|watch\?v=))([\w-]{11})"
)


def download(url: str) -> bytes:
    response = requests.get(url, timeout=20, headers={"User-Agent": "feed-reader"})
    response.raise_for_status()
    return response.content


def plain_text(raw: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def clean_url(url: str) -> str:
    """Drop the tracking part that the feed adds after the question mark."""
    return url.strip().split("?")[0]


def videos_by_article(feed: bytes) -> dict[str, str]:
    """Match a video to the article its description links to."""
    matches = {}
    for entry in ET.fromstring(feed).iter("{http://www.w3.org/2005/Atom}entry"):
        video = entry.findtext("{http://www.youtube.com/xml/schemas/2015}videoId")
        text = entry.findtext(".//{http://search.yahoo.com/mrss/}description") or ""
        link = re.search(r"https://medium\.com/@mahantai/[\w-]+", text)
        if video and link:
            matches[link[0]] = video
    return matches


def draft(item: ET.Element, videos: dict[str, str]) -> tuple[dict, str | None]:
    """Turn one feed item into a card without a category, plus its image address."""
    body = item.findtext(CONTENT) or item.findtext("description") or ""
    url = clean_url(item.findtext("link") or "")
    # A video inside the article is a surer match than a link under a video.
    found = VIDEO_ID.search(requests.utils.unquote(body))
    video = found[1] if found else videos.get(url)
    image = re.search(r'<img[^>]+src="([^"]+)"', body)
    first = re.search(r"<(h[1-6]|p)[^>]*>(.*?)</\1>", body, re.DOTALL)
    card = {
        "title": plain_text(item.findtext("title") or ""),
        "description": plain_text(first[2]) if first else "",
        "category": "",
        "date": parsedate_to_datetime(item.findtext("pubDate")).date().isoformat(),
        "minutes": max(1, round(len(plain_text(body).split()) / WORDS_PER_MINUTE)),
        "article": url,
        "video": f"https://www.youtube.com/watch?v={video}" if video else None,
        "cover": None,
    }
    return card, html.unescape(image[1]) if image else None


def save_cover(image_url: str, name: str) -> str | None:
    """Save a small JPEG copy. Only Medium's own image servers are allowed."""
    address = urlparse(image_url)
    if address.scheme != "https" or not (address.hostname or "").endswith(
        ".medium.com"
    ):
        return None
    picture = Image.open(io.BytesIO(download(image_url))).convert("RGB")
    picture.thumbnail((COVER_WIDTH, COVER_WIDTH))
    COVERS.mkdir(exist_ok=True)
    picture.save(COVERS / f"{name}.jpg", quality=82, optimize=True)
    return f"{name}.jpg"


def refresh() -> list[dict]:
    """Return the new drafts after saving them."""
    cards = read_all()
    known = {card["article"]: card for card in cards}
    videos = videos_by_article(download(YOUTUBE_FEED))
    new = []
    for item in ET.fromstring(download(MEDIUM_FEED)).iter("item"):
        card, image_url = draft(item, videos)
        existing = known.get(card["article"])
        if existing:
            # A video is often published after its article.
            existing["video"] = existing["video"] or card["video"]
            continue
        if image_url:
            card["cover"] = save_cover(image_url, card["article"].rsplit("-", 1)[-1])
        new.append(card)
    cards = sorted(cards + new, key=lambda card: card["date"], reverse=True)
    ARTICLES_FILE.write_text(
        json.dumps(cards, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return new


if __name__ == "__main__":
    drafts = refresh()
    for card in drafts:
        print(f"New draft: {card['title']} | video: {card['video'] or 'none found'}")
    print(f"{len(drafts)} new article(s).")
    if drafts:
        print("Check them in projects/journal/articles.json and add a category.")
