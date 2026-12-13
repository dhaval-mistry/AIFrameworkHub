"""Stage-bound search policy; agents cannot supply domains or date overrides."""

import re
import subprocess
from datetime import UTC, datetime, time, timedelta

from projects.stock_picker.runtime_context import (
    emit_activity,
    get_research_context,
    record_collected_evidence,
    reserve_search,
    search_cache,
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


def research_search(
    stage: str,
    query: str,
    max_results: int | None = None,
    source_group: str = "preferred",
    purpose: str = "recent",
):
    """One policy-bound request, or reuse a completed identical lookup.

    Preferred/fallback are separate domain groups, not AWS ranking hints. The
    caller must explicitly spend another existing reservation to try fallback.
    A tool result is retrieval evidence, never an approved research conclusion.
    """
    from urllib.parse import urlparse

    from projects.stock_picker.config import StockPickerSettings
    from shared.settings import WebSearchSettings

    if stage not in {"discovery", "financial", "market", "risk"}:
        raise RuntimeError("Web search is not permitted for this research stage.")
    if source_group not in {"preferred", "fallback"}:
        raise ValueError("Unknown source group.")
    if purpose not in {"recent", "background"} or (
        stage != "market" and purpose != "recent"
    ):
        raise ValueError("Background searches are permitted only for Market.")
    settings = StockPickerSettings.from_environment()
    web = WebSearchSettings.from_environment()
    count = web.default_results if max_results is None else max_results
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("Search query must contain 1-200 characters.")
    if type(count) is not int or not 1 <= count <= web.max_results:
        raise ValueError("Requested search results exceed the configured range.")
    context = get_research_context()
    preferred = domains(getattr(settings, stage + "_preferred_domains"))
    fallback = domains(
        getattr(settings, stage + "_domains") + "," + settings.official_domains
    )
    if preferred and source_group == "preferred":
        # Directory-first Discovery must not be diluted by company newsrooms.
        allowed = domains(
            ",".join(preferred)
            + ("," + settings.official_domains if stage != "discovery" else "")
        )
    else:
        allowed = fallback
    zone = research_timezone()
    end = datetime.combine(context.current_date, time.max, zone).astimezone(UTC)
    dates = {"publishedBefore": end.isoformat()}
    if stage == "market":
        age = (
            settings.market_background_max_age_days
            if purpose == "background"
            else context.news_days
        )
        start = context.current_date - timedelta(days=age)
        dates["publishedAfter"] = (
            datetime.combine(start, time.min, zone).astimezone(UTC).isoformat()
        )
    key = (
        stage,
        " ".join(query.split()).casefold(),
        count,
        web.max_text_chars,
        source_group,
        purpose,
        tuple(allowed),
        tuple(sorted(dates.items())),
    )
    cached = search_cache(key)
    if cached is not None:
        cached["reused"] = True
        emit_activity(
            "search_outcome",
            stage=stage,
            outcome=cached["search_status"],
            count=len(cached["results"]),
            reused=True,
        )
        return cached
    emit_activity("search", stage=stage, query=query, domains=allowed)
    try:
        results = search_web(
            query,
            count,
            filters={
                "domainFilter": {"include": allowed},
                "publishedDateFilter": dates,
            },
            before_request=lambda: reserve_search(
                stage, getattr(settings, stage + "_max_searches")
            ),
        )
    except RuntimeError as exc:
        if not str(exc).startswith("Search budget exhausted"):
            raise
        return {
            "search_status": "budget_exhausted",
            "results": [],
            "reused": False,
            "reason": str(exc),
        }
    except (
        subprocess.SubprocessError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        # Do not echo CLI stderr, credentials, raw responses or treat an outage
        # as evidence that no relevant companies exist. No hidden retry here.
        emit_activity(
            "search_outcome",
            stage=stage,
            outcome="provider_error",
            count=0,
            reused=False,
        )
        return {
            "search_status": "provider_error",
            "results": [],
            "reused": False,
            "reason": f"AWS search provider failed ({type(exc).__name__}); disclose the gap. No automatic fallback request was sent.",
        }
    eligible = []
    for item in results:
        try:
            host = urlparse(item.get("url", "")).hostname or ""
        except (ValueError, AttributeError, TypeError):
            host = ""  # Malformed provider URLs cannot crash or enter evidence.
        if any(host == domain or host.endswith("." + domain) for domain in allowed):
            eligible.append(item)
        else:
            emit_activity(
                "rejected",
                stage=stage,
                url=item.get("url"),
                reason="Returned domain is not approved",
            )
    registered = record_collected_evidence(eligible, stage)
    status = "ok" if registered else "filtered" if results else "empty"
    response = {
        "search_status": status,
        "results": registered,
        "reused": False,
        "reason": "Collected records require relevance and research validation; retrieval is not approval."
        if registered
        else "No usable records; disclose gaps or explicitly try fallback within the remaining budget.",
    }
    search_cache(key, response)
    emit_activity(
        "search_outcome",
        stage=stage,
        outcome=status,
        count=len(registered),
        reused=False,
    )
    return response
