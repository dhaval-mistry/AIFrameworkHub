"""Draw one report three ways: for the page, for an HTML email and as plain text.

The Writer returns data, not HTML, so no model is needed for the layout.
Everything the model or a website wrote is escaped before it reaches the page,
and only normal web links become clickable.
"""

from html import escape
from urllib.parse import urlsplit

from projects.query_quest.workflow import Report

SIGNATURE = "Powered by Dhaval Mistry | Mahantai"
WARNING = "Written by AI. Check important claims against the sources."


def safe_url(url: str) -> str | None:
    """Allow http and https only, never javascript: or data: links."""
    try:
        link = urlsplit(url.strip())
    except ValueError:
        return None
    return url.strip() if link.scheme in {"http", "https"} and link.hostname else None


def coverage(report: Report) -> str:
    return f"{report.completed} of {report.planned} planned searches, {len(report.sources)} sources"


def _citations(ids: list[int], sources: dict[int, dict], style: str = "") -> str:
    """[1] [2] as links to the pages they came from."""
    links = []
    for number in dict.fromkeys(ids):
        url = safe_url(sources[number]["url"])
        if url:
            links.append(
                f'<a href="{escape(url)}" title="{escape(sources[number]["title"])}" '
                f'target="_blank" rel="noopener noreferrer"{style}>[{number}]</a>'
            )
    return " ".join(links)


def _source_items(report: Report, style: str = "") -> str:
    items = []
    for source in report.sources:
        url = safe_url(source["url"])
        title = escape(source["title"])
        if url:
            title = (
                f'<a href="{escape(url)}" target="_blank" '
                f'rel="noopener noreferrer"{style}>{title}</a>'
            )
        host = escape(urlsplit(url).hostname or "") if url else ""
        items.append(f'<li value="{source["id"]}">{title} <small>{host}</small></li>')
    return "".join(items)


def report_html(report: Report) -> str:
    """The page version: answer first, details folded to keep the page short."""
    article = report.article
    sources = {source["id"]: source for source in report.sources}
    sections = "".join(
        f"<details{' open' if index == 0 else ''}><summary>{escape(section.heading)}</summary><div>"
        + "".join(
            f"<p>{escape(p.text)} {_citations(p.source_ids, sources)}</p>"
            for p in section.paragraphs
        )
        + "</div></details>"
        for index, section in enumerate(article.sections)
    )
    return (
        f'<article class="qq-article"><h2>{escape(article.title)}</h2>'
        f'<p class="qq-coverage">{coverage(report)}</p>'
        f'<div class="qq-answer"><h3>Summary</h3><p>{escape(article.summary)}</p>'
        f"<h3>Conclusion</h3><p>{escape(article.conclusion)}</p></div>"
        f"{sections}<details><summary>Sources ({len(report.sources)})</summary>"
        f"<div><ol>{_source_items(report)}</ol></div></details>"
        f'<p class="qq-coverage">{WARNING}</p></article>'
    )


def email_html(report: Report) -> str:
    """The email version. Styles are inline because mail apps drop style sheets."""
    article = report.article
    sources = {source["id"]: source for source in report.sources}
    link = ' style="color:#0F766E;"'
    heading = '<h2 style="font-size:19px;margin:26px 0 8px;">{}</h2>'
    sections = "".join(
        heading.format(escape(section.heading))
        + "".join(
            f"<p>{escape(p.text)} {_citations(p.source_ids, sources, link)}</p>"
            for p in section.paragraphs
        )
        for section in article.sections
    )
    return (
        '<!DOCTYPE html><html lang="en"><body style="margin:0;padding:24px 12px;background:#E9F7F4;">'
        '<div style="max-width:680px;margin:0 auto;padding:28px;background:#FFFFFF;color:#0F172A;'
        'border-top:6px solid #0F766E;font:16px/1.6 Arial,Helvetica,sans-serif;">'
        f'<h1 style="font-size:26px;line-height:1.3;margin:0 0 8px;">{escape(article.title)}</h1>'
        f'<p style="color:#3F4A64;font-size:14px;">{coverage(report)}</p>'
        + heading.format("Summary")
        + f"<p>{escape(article.summary)}</p>{sections}"
        + heading.format("Conclusion")
        + f"<p>{escape(article.conclusion)}</p>"
        + heading.format("Sources")
        + f"<ol>{_source_items(report, link)}</ol>"
        f'<p style="color:#3F4A64;font-size:13px;">{WARNING}<br>{SIGNATURE}</p></div></body></html>'
    )


def report_text(report: Report) -> str:
    """The plain-text version, for mail apps that do not show HTML."""
    article = report.article
    lines = [article.title, coverage(report), "", "SUMMARY", article.summary, ""]
    for section in article.sections:
        lines.append(section.heading.upper())
        for paragraph in section.paragraphs:
            cited = " ".join(f"[{number}]" for number in paragraph.source_ids)
            lines += [f"{paragraph.text} {cited}", ""]
    lines += ["CONCLUSION", article.conclusion, "", "SOURCES"]
    lines += [f"[{s['id']}] {s['title']}\n{s['url']}" for s in report.sources]
    return "\n".join([*lines, "", WARNING, SIGNATURE])
