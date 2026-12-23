"""Stage-bound search policy; agents cannot supply domains or date overrides."""

import re
import subprocess
from datetime import UTC, datetime, time, timedelta

from projects.stock_picker.runtime_context import (
    emit_activity,
    get_research_context,
    get_validated_result,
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
    query: str | None = None,
    max_results: int | None = None,
    source_group: str = "preferred",
    purpose: str = "recent",
    company_tickers: list[str] | None = None,
    intent: str | None = None,
):
    """One policy-bound request, or reuse a completed identical lookup.

    Preferred/fallback are separate domain groups, not AWS ranking hints. The
    caller must explicitly spend another existing reservation to try fallback.
    A tool result is retrieval evidence, never an approved research conclusion.
    Python builds the query from approved tickers and the stage intent, and
    each request first spends one of the stage's fixed searches
    (``reserve_search``), so an agent cannot search beyond its budget.
    """
    from urllib.parse import urlparse

    from projects.stock_picker.config import StockPickerSettings
    from shared.settings import WebSearchSettings

    if stage not in {"discovery", "financial", "market", "risk"}:
        raise RuntimeError("Web search is not permitted for this research stage.")
    if stage != "discovery":
        from projects.stock_picker.services.research_contracts import (
            validate_company_scope,
        )

        discovery = get_validated_result("find_trending_companies")
        approved = {c.ticker.strip().upper(): c for c in discovery.companies}
        if query:
            raise ValueError(
                f"{stage}: free-form queries are not allowed; use company_tickers and intent. Approved companies={sorted(approved)}."
            )
        if not isinstance(company_tickers, list) or any(
            not isinstance(t, str) for t in company_tickers
        ):
            raise ValueError(
                f"{stage}: company_tickers is required; expected={sorted(approved)}; missing={sorted(approved)}; unexpected=[]."
            )
        validate_company_scope(
            approved, company_tickers, stage + " search", subset=True
        )
        # Only approved identity fields enter a query. An allowed ticker next
        # to unrelated free text would not provide genuine scope enforcement.
        templates = {
            "financial": {
                "financial_results": "latest quarterly earnings results revenue net income balance sheet",
                "cash_debt_cash_flow": "latest quarterly cash total debt free cash flow",
                "valuation": "valuation trailing P/E forward P/E approved listing currency",
            },
            "market": {
                "recent_news": "recent company news earnings product partnership",
                "competitive_background": "competitors competitive positioning advantages",
            },
            "risk": {
                "filing_risks": "latest annual quarterly filing risk factors",
                "material_risk_news": "material financial regulatory technology risks",
            },
        }
        if intent not in templates[stage]:
            raise ValueError(
                f"{stage}: intent must be one of {sorted(templates[stage])}."
            )
        if stage == "market":
            if intent == "recent_news" and purpose == "background":
                raise ValueError("Recent news cannot use background date bounds.")
            purpose = "background" if intent == "competitive_background" else "recent"
        selected = [approved[t.strip().upper()] for t in company_tickers]
        query = (
            "; ".join(f'"{c.company_name}" {c.ticker} {c.D03.value}' for c in selected)
            + " "
            + templates[stage][intent]
        )
    else:
        # Discovery confirms the requested tickers; like the other stages it
        # never writes free text, so a query cannot drift to other companies.
        requested = get_research_context().tickers
        templates = {
            "company_profile": "stock quote company profile exchange industry",
            "exchange_listing": "stock exchange listing",
        }
        if query:
            raise ValueError(
                f"discovery: free-form queries are not allowed; use company_tickers and intent. Requested tickers={requested}."
            )
        if (
            not isinstance(company_tickers, list)
            or len(company_tickers) != 1
            or not isinstance(company_tickers[0], str)
            or company_tickers[0].strip().upper() not in requested
        ):
            raise ValueError(
                f"discovery: company_tickers must be exactly one requested ticker from {requested}."
            )
        if intent not in templates:
            raise ValueError(f"discovery: intent must be one of {sorted(templates)}.")
        query = f"{company_tickers[0].strip().upper()} {templates[intent]}"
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
        raise ValueError(f"Search query must contain 1-200 characters; received {len(query) if isinstance(query, str) else 0}. Select fewer approved company_tickers or a shorter targeted query; no request or budget reservation was made.")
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
