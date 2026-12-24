"""Offline tests: the article list, the page and the refresh command."""

import io
import json
import os
import re

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
from PIL import Image

from projects.journal import articles, refresh
from projects.journal.ui import CSS, build_page
from projects.journal.ui.page import card_html, journal_html

CARD = {
    "title": "A <b>bold</b> title",
    "description": "About it",
    "category": "AI",
    "date": "2026-11-11",
    "minutes": 7,
    "article": "https://medium.com/@mahantai/one-abc",
    "video": "https://www.youtube.com/watch?v=abcdefghijk",
    "cover": "abc.jpg",
}


def medium_feed(link="https://medium.com/@mahantai/new-def?source=rss", body=""):
    return (
        '<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>'
        f"<title>New one</title><link>{link}</link>"
        "<pubDate>Wed, 11 Nov 2026 21:04:03 GMT</pubDate>"
        "<content:encoded><![CDATA[<h4>Short &amp; clear</h4>"
        f'<img src="https://cdn-images-1.medium.com/a.png">{body}]]></content:encoded>'
        "</item></channel></rss>"
    ).encode()


def youtube_feed(article="https://medium.com/@mahantai/new-def"):
    return (
        '<feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
        'xmlns:media="http://search.yahoo.com/mrss/"><entry>'
        "<yt:videoId>LINKED_0001</yt:videoId><media:group>"
        f"<media:description>Read {article}</media:description>"
        "</media:group></entry></feed>"
    ).encode()


def run_refresh(monkeypatch, tmp_path, medium, saved=()):
    picture = io.BytesIO()
    Image.new("RGB", (1600, 900)).save(picture, "PNG")
    pages = {
        refresh.MEDIUM_FEED: medium,
        refresh.YOUTUBE_FEED: youtube_feed(),
        "https://cdn-images-1.medium.com/a.png": picture.getvalue(),
    }
    file = tmp_path / "articles.json"
    file.write_text(json.dumps(list(saved)), encoding="utf-8")
    monkeypatch.setattr(refresh, "download", pages.__getitem__)
    for module in (articles, refresh):
        monkeypatch.setattr(module, "ARTICLES_FILE", file)
    monkeypatch.setattr(refresh, "COVERS", tmp_path / "covers")
    new = refresh.refresh()
    return new, json.loads(file.read_text(encoding="utf-8"))


def test_saved_cards_are_complete():
    cards = articles.published()
    assert cards
    for card in cards:
        assert card["title"] and card["description"] and card["minutes"] > 0
        assert card["article"].startswith("https://medium.com/@mahantai/")
        assert "?" not in card["article"]
        if card["video"]:
            assert card["video"].startswith("https://www.youtube.com/watch?v=")
        if card["cover"]:
            assert (articles.COVERS / card["cover"]).is_file()
    videos = [card["video"] for card in cards if card["video"]]
    assert len(videos) == len(set(videos))
    dates = [card["date"] for card in cards]
    assert dates == sorted(dates, reverse=True)


def test_card_is_escaped_and_opens_new_tabs():
    html = card_html(CARD)
    assert "<b>" not in html
    assert html.count('target="_blank" rel="noopener"') == 2
    assert "7 min read" in html and "Nov 2026" in html


def test_card_without_video_or_cover():
    html = card_html({**CARD, "video": None, "cover": None})
    assert "Watch video" not in html and "<img" not in html


def test_empty_list_has_a_message():
    assert "on their way" in journal_html([])


def test_refresh_saves_a_hidden_draft(monkeypatch, tmp_path):
    new, saved = run_refresh(monkeypatch, tmp_path, medium_feed())
    assert saved == new
    assert new[0]["article"] == "https://medium.com/@mahantai/new-def"
    assert new[0]["description"] == "Short & clear"
    assert new[0]["video"].endswith("LINKED_0001")
    assert Image.open(tmp_path / "covers" / "def.jpg").width == 800
    assert articles.published() == []  # Hidden until it has a category.


def test_video_inside_the_article_wins(monkeypatch, tmp_path):
    body = '<iframe src="https://x?src=https%3A%2F%2Fwww.youtube.com%2Fembed%2FEMBEDDED_01%3Fa"></iframe>'
    new, _ = run_refresh(monkeypatch, tmp_path, medium_feed(body=body))
    assert new[0]["video"].endswith("EMBEDDED_01")


def test_refresh_keeps_your_text_and_adds_a_late_video(monkeypatch, tmp_path):
    mine = {**CARD, "article": "https://medium.com/@mahantai/new-def", "video": None}
    new, saved = run_refresh(monkeypatch, tmp_path, medium_feed(), [mine])
    assert new == []
    assert saved[0]["title"] == mine["title"]
    assert saved[0]["video"].endswith("LINKED_0001")


def test_covers_come_only_from_medium():
    assert refresh.save_cover("https://example.com/a.png", "a") is None
    assert refresh.save_cover("http://cdn-images-1.medium.com/a.png", "a") is None


def test_page_builds_and_css_stays_in_the_room():
    with gr.Blocks(analytics_enabled=False) as app:
        build_page("/")
    html = " ".join(str(b.value) for b in app.blocks.values() if isinstance(b, gr.HTML))
    assert 'class="wh-exit" href="/"' in html
    assert html.count('class="mj-card"') == len(articles.published())
    for rule in re.findall(r"^([^\s}@][^{]*){", CSS, re.MULTILINE):
        assert rule.startswith(".mj-room"), rule
