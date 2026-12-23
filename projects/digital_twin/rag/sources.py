"""Collect public/owner-supplied knowledge. Called by refresh_knowledge.py, NEVER per chat."""

from __future__ import annotations

import base64
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import requests

from projects.digital_twin.rag.settings import MANUAL_DIR

AGENT = "DigitalTwinKnowledgeRefresh/1.0 (personal research index)"
TIMEOUT = 15


# Extract readable text from feed HTML while discarding executable/style data.
class _Text(HTMLParser):
    # Accumulate visible text and track whether parsing is inside a skipped tag.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    # Preserve useful block boundaries and begin skipping scripts/styles.
    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1
        elif tag in ("p", "br", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    # End skipped regions and preserve closing block boundaries.
    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("p", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    # Collect only text that is outside script and style elements.
    def handle_data(self, text):
        if not self.skip:
            self.parts.append(text)


# Normalize HTML or plain text into compact, index-ready content.
def clean_text(raw: str) -> str:
    if "<" in raw and ">" in raw:
        parser = _Text()
        parser.feed(raw)
        raw = " ".join(parser.parts)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


# This repository is public and the twin answers strangers, so contact details
# are removed from every source before it is saved or embedded.
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(
    r"(?<![\w/-])(?:\+?1[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?![\w-])"
)


def remove_contact_details(text: str) -> str:
    return _PHONE.sub("[phone removed]", _EMAIL.sub("[email removed]", text))


# Create the common document shape used by every local and public collector.
def document(source: str, title: str, text: str, url: str = "") -> dict:
    return {
        "source": source,
        "title": " ".join(title.split())[:180],
        "url": url,
        "text": remove_contact_details(clean_text(text))[:200000],
    }


# Read the owner's notes in knowledge/manual. Each "## " section becomes its own
# document, so one passage never mixes two topics and search can match it better.
def local_documents() -> list[dict]:
    docs = []
    for file in sorted(MANUAL_DIR.rglob("*")):
        if (
            file.suffix.lower() not in (".md", ".txt")
            or file.name.lower() == "readme.md"
            or "youtube" in file.relative_to(MANUAL_DIR).parts
        ):
            continue
        text = file.read_text(encoding="utf-8")
        source = "linkedin" if file.stem == "linkedin_profile" else "local"
        title = file.stem.replace("_", " ")
        for section in re.split(r"^(?=## )", text, flags=re.MULTILINE):
            if section.strip():
                docs.append(document(source, title, section))
    return docs


# Collect recent article content exposed by the configured Medium RSS feed.
def fetch_medium(feed_url: str, max_items: int = 20) -> list[dict]:
    if not feed_url:
        return []
    response = requests.get(feed_url, timeout=TIMEOUT, headers={"User-Agent": AGENT})
    response.raise_for_status()
    root = ET.fromstring(response.content)
    items = root.findall("./channel/item")
    docs = []
    for item in items[:max_items]:
        title = item.findtext("title") or "Medium article"
        link = (item.findtext("link") or "").strip()
        content = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        if not content:
            content = item.findtext("description") or ""
        if content.strip():
            docs.append(document("medium", title, content, link))
    return docs


# Call one public GitHub API path with optional authentication for rate limits.
def _github_get(path: str, raw: bool = False):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": AGENT}
    token = os.getenv("GITHUB_TOKEN")  # Optional for API rate limits; never commit it.
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.get(
        "https://api.github.com" + path, headers=headers, timeout=TIMEOUT
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


# Collect public repository metadata and README text as project evidence.
def fetch_github(username: str, max_repos: int = 12) -> list[dict]:
    if not username:
        return []
    repos = _github_get(f"/users/{username}/repos?per_page=100&sort=updated") or []
    if not isinstance(repos, list):
        raise TypeError("Unexpected GitHub API response")
    docs = []
    for repo in repos:
        if repo.get("fork") or repo.get("private") or repo.get("archived"):
            continue
        full_name = repo.get("full_name", "")
        if not full_name.startswith(username + "/"):
            continue
        parts = [
            f"Project: {repo.get('name', '')}",
            f"Description: {repo.get('description') or 'Not provided'}",
            f"Main language: {repo.get('language') or 'Not specified'}",
            f"Topics: {', '.join(repo.get('topics') or [])}",
        ]
        # A failed request (often GitHub's 60-per-hour limit) must stop here. The
        # caller then keeps the last complete copy instead of saving a partial one.
        readme = _github_get(f"/repos/{full_name}/readme")
        if readme and readme.get("content") and readme.get("encoding") == "base64":
            raw = base64.b64decode(readme["content"]).decode("utf-8", errors="replace")
            parts.append("README:\n" + raw[:35000])
        if len(parts) == 4 and not repo.get("description"):
            continue  # No README and no description: nothing to learn from.
        docs.append(
            document(
                "github",
                f"GitHub: {full_name}",
                "\n".join(parts),
                repo.get("html_url", ""),
            )
        )
        if len(docs) >= max_repos:
            break
    return docs


# Collect titles and descriptions from a public YouTube channel feed.
def fetch_youtube(channel_id: str, max_items: int = 20) -> list[dict]:
    if not channel_id:
        return []
    url = "https://www.youtube.com/feeds/videos.xml"
    response = requests.get(
        url,
        params={"channel_id": channel_id},
        headers={"User-Agent": AGENT},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    root = ET.fromstring(response.content)
    atom = "{http://www.w3.org/2005/Atom}"
    yt = "{http://www.youtube.com/xml/schemas/2015}"
    media = "{http://search.yahoo.com/mrss/}"
    docs = []
    for entry in root.findall(atom + "entry")[:max_items]:
        video_id = entry.findtext(yt + "videoId") or ""
        title = entry.findtext(atom + "title") or "YouTube video"
        description = entry.findtext(f"{media}group/{media}description") or ""
        if not video_id:
            continue
        docs.append(
            document(
                "youtube",
                title,
                f"Video title: {title}. Description: {description}",
                f"https://www.youtube.com/watch?v={video_id}",
            )
        )
    return docs


# Remove timing, markup, and repeated caption lines from VTT/SRT text.
def _subtitle_text(text: str) -> str:
    result = []
    for line in text.splitlines():
        line = line.strip().lstrip("\ufeff")
        if not line or line == "WEBVTT" or line.isdecimal() or "-->" in line:
            continue
        if re.fullmatch(r"\d\d:\d\d(?::\d\d)?[.,]\d+", line):
            continue
        if line.startswith(("NOTE ", "STYLE", "Kind:")):
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line and (not result or result[-1] != line):
            result.append(line)
    return " ".join(result)


# Convert owner-supplied caption files into documents with verified video URLs.
def transcript_documents() -> list[dict]:
    directory = MANUAL_DIR / "youtube"
    if not directory.exists():
        return []
    docs = []
    manifest_file = directory / "videos.json"
    titles = {}
    if manifest_file.exists():
        for video in json.loads(manifest_file.read_text(encoding="utf-8")):
            titles[video["id"]] = video.get("title", "")
    for file in sorted(directory.iterdir()):
        if file.name.lower() in ("readme.md", "videos.json"):
            continue
        if file.suffix.lower() not in (".txt", ".md", ".vtt", ".srt"):
            continue
        video_id = file.stem
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            print(
                f"[youtube] Skipped {file.name}: filename must equal 11-char video ID"
            )
            continue
        text = (
            _subtitle_text(file.read_text(encoding="utf-8"))
            if file.suffix.lower() in (".vtt", ".srt")
            else file.read_text(encoding="utf-8")
        )
        title = titles.get(video_id) or f"Video transcript {video_id}"
        docs.append(
            document(
                "youtube_transcript",
                title,
                text,
                f"https://www.youtube.com/watch?v={video_id}",
            )
        )
    return docs
