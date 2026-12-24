"""The Mahantai Journal room: one card per article. No AI and no AWS calls."""

from datetime import date
from html import escape

import gradio as gr

from portal.registry import BOOK_ICON
from portal.room import room_header_html, room_title_html
from projects.journal.articles import COVERS, published


def _link(url: str, text: str, title: str, style: str) -> str:
    label = escape(f"{text}: {title} (opens a new tab)", quote=True)
    return (
        f'<a class="{style}" href="{escape(url, quote=True)}" target="_blank" '
        f'rel="noopener" aria-label="{label}">{text} ↗</a>'
    )


def card_html(card: dict) -> str:
    title = card["title"]
    # Gradio serves the covers folder at this address; see build_page below.
    cover = (
        '<img loading="lazy" alt="" src="/gradio_api/file=projects/journal/covers/'
        f'{escape(card["cover"], quote=True)}">'
        if card["cover"]
        else ""
    )
    links = _link(card["article"], "Read article", title, "mj-read")
    if card["video"]:
        links += _link(card["video"], "Watch video", title, "mj-watch")
    published_on = f"{date.fromisoformat(card['date']):%b %Y}"
    return (
        f'<li class="mj-card"><div class="mj-cover">{cover}</div>'
        '<div class="mj-body">'
        f'<p class="mj-meta"><strong>{escape(card["category"])}</strong>'
        f"<span>{card['minutes']} min read</span><span>{published_on}</span></p>"
        f"<h2>{escape(title)}</h2><p>{escape(card['description'])}</p>"
        f'<div class="mj-links">{links}</div></div></li>'
    )


def journal_html(cards: list[dict]) -> str:
    if not cards:
        return '<p class="mj-empty">New articles are on their way.</p>'
    return f'<ul class="mj-cards">{"".join(map(card_html, cards))}</ul>'


def build_page(hall_url: str | None = None) -> None:
    """Add the room to the current ``gr.Blocks``."""
    gr.set_static_paths([COVERS])  # Allows this folder only.
    with gr.Column(elem_classes=["wh-room", "mj-room"]):
        gr.HTML(room_header_html(hall_url), padding=False)
        with gr.Column(elem_classes="wh-room-main"):
            gr.HTML(
                room_title_html(
                    "Mahantai Journal", "Stories behind the projects", BOOK_ICON
                ),
                padding=False,
            )
            gr.HTML(journal_html(published()), padding=False)
