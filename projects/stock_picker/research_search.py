"""Stage-bound search policy; agents cannot supply domains or date overrides."""

import re
from datetime import UTC, datetime, time, timedelta

from projects.stock_picker.runtime_context import (
    get_research_context,
    record_collected_evidence,
    reserve_search,
)
from shared.dates import research_timezone
from shared.providers.aws.web_search import search_web


def domains(value: str) -> list[str]:
    """Accept explicit owner-approved hostnames, never URLs or wildcards."""
    items = [item.strip().lower() for item in value.split(",") if item.strip()]
    if any(
        not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}", item
        )
        for item in items
    ):
        raise ValueError(
            "Trusted domains must be comma-separated hostnames without schemes, paths or wildcards."
        )
    if len(items) > 100:
        raise ValueError("AWS supports at most 100 included domains.")
    return list(dict.fromkeys(items))


def research_search(stage: str, query: str, max_results: int | None = None):
    """Apply a fixed stage allowlist and reserve the shared run budget at dispatch."""
    from projects.stock_picker.config import StockPickerSettings

    if stage not in {"discovery", "financial", "market", "risk"}:
        raise RuntimeError("Web search is not permitted for this research stage.")
    settings = StockPickerSettings.from_environment()
    context = get_research_context()
    allowed = domains(
        getattr(settings, stage + "_domains") + "," + settings.official_domains
    )
    zone = research_timezone()
    # Calendar-day bounds become UTC instants; DST can change the day's length.
    end = datetime.combine(context.current_date, time.max, zone).astimezone(UTC)
    dates = {"publishedBefore": end.isoformat()}
    if stage == "market":
        start = context.current_date - timedelta(days=context.news_days)
        dates["publishedAfter"] = (
            datetime.combine(start, time.min, zone).astimezone(UTC).isoformat()
        )
    # Financial periods and ongoing risks deliberately have no lower date bound.
    results = search_web(
        query,
        max_results,
        filters={"domainFilter": {"include": allowed}, "publishedDateFilter": dates},
        before_request=lambda: reserve_search(
            stage, getattr(settings, stage + "_max_searches")
        ),
    )

    record_collected_evidence(results)
    return results
