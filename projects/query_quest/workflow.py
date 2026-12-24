"""The research workflow: Planner, then Search, then Writer.

Plain Python runs the steps in a fixed order. ``research_steps`` is a generator:
it hands an Update to the page before each step, so progress is real.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass

from projects.query_quest.agents.planner import create_planner
from projects.query_quest.agents.search import search
from projects.query_quest.agents.writer import ResearchArticle, create_writer
from projects.query_quest.config import model_id, positive_int
from shared.providers.aws.auth import check_aws_authentication


@dataclass(frozen=True)
class Report:
    article: ResearchArticle
    sources: list[dict]  # {"id", "title", "url", "finding"}; the id is the citation.
    completed: int  # Searches that ran.
    planned: int  # Searches the Planner suggested.


@dataclass(frozen=True)
class Update:
    stage: str  # planner, search, writer or complete
    detail: str
    report: Report | None = None


def check_citations(article: ResearchArticle, sources: list[dict]) -> None:
    """Reject an article that cites a source we never gave to the Writer."""
    known = {source["id"] for source in sources}
    for section in article.sections:
        for paragraph in section.paragraphs:
            if not paragraph.source_ids or not set(paragraph.source_ids) <= known:
                raise ValueError("The Writer cited an unknown source.")


def research_steps(question: str) -> Iterator[Update]:
    # Check settings and sign-in first, so a setup problem costs nothing.
    limit = positive_int("QUERY_QUEST_MAX_SEARCHES", 2)
    model_id()
    check_aws_authentication()

    yield Update("planner", "Planning what to search for")
    plan = create_planner().run(question)
    selected = plan.searches[:limit]
    if not selected:
        raise ValueError("The Planner returned no searches.")

    findings: list[str] = []
    sources: dict[str, dict] = {}  # Keyed by URL, so no page is listed twice.
    for number, item in enumerate(selected, start=1):
        yield Update("search", f"Search {number} of {len(selected)}: {item.query}")
        for source in search(item.query):
            findings.append(source.finding)
            sources.setdefault(
                source.url, {"id": len(sources) + 1, **source.model_dump()}
            )
    if not sources:
        raise ValueError("The search returned no usable sources.")

    yield Update("writer", f"Writing the report from {len(sources)} sources")
    evidence = {
        "research_question": question,
        "findings": findings,
        "sources": list(sources.values()),
        "research_scope_note": (
            f"Only {len(selected)} of {len(plan.searches)} planned queries were "
            "executed. Acknowledge limited coverage if relevant."
        ),
    }
    article = create_writer().run(json.dumps(evidence, indent=2))
    report = Report(article, list(sources.values()), len(selected), len(plan.searches))
    check_citations(report.article, report.sources)
    yield Update("complete", "Your report is ready", report)
