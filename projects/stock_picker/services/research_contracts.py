"""Closed research contracts and evidence checks, independent of CrewAI."""

import re
from collections import Counter
from datetime import timedelta

from pydantic import BaseModel

from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    resolve_evidence,
)
from shared.dates import publication_date

TASKS = {
    "discovery": "find_trending_companies",
    "financial": "research_financials",
    "market": "analyze_market",
    "risk": "evaluate_risks",
}


def validate_company_scope(expected, received, stage, *, subset=False):
    """Check company identities only; keep other business rules unchanged.

    A search can target a subset, whereas an approved research output must
    account for every company, including rows with unavailable parameters.
    """
    expected = {t.strip().upper() for t in expected}
    actual = [t.strip().upper() for t in received]
    missing = expected - set(actual)
    unexpected = set(actual) - expected
    duplicates = sorted(t for t, count in Counter(actual).items() if count > 1)
    if unexpected or duplicates or (not subset and missing) or (subset and not actual):
        raise ValueError(
            f"{stage} company scope mismatch: expected={sorted(expected)}; "
            f"received={sorted(actual)}; missing={sorted(missing) if not subset else []}; "
            f"unexpected={sorted(unexpected)}; duplicates={duplicates}."
        )


def evidence_ids(value, available_only=False):
    if isinstance(value, BaseModel):
        if available_only and hasattr(value, "status") and value.status != "AVAILABLE":
            return set()
        found = set(getattr(value, "evidence_ids", []))
        for name in type(value).model_fields:
            found.update(evidence_ids(getattr(value, name), available_only))
        return found
    if isinstance(value, (list, tuple)):
        return set().union(*(evidence_ids(x, available_only) for x in value))
    return set()


def parameters(company):
    return {
        name: getattr(company, name)
        for name in type(company).model_fields
        if name[:1] in "DFMR" and name[1:].isdigit()
    }


def missing_information(research):
    return [
        f"{c.ticker} {key}: {p.status}: {p.reason}"
        for c in research.companies
        for key, p in parameters(c).items()
        if p.status != "AVAILABLE"
    ]


def validate_research(result, stage):
    context = get_research_context()
    if (
        result.research_date != context.current_date
        or result.industry.casefold() != context.industry.casefold()
    ):
        raise ValueError("Incorrect research date or industry.")
    tickers = [c.ticker.upper() for c in result.companies]
    if stage == "discovery" and (
        len(tickers) != len(set(tickers)) or any(not t.strip() for t in tickers)
    ):
        raise ValueError("Duplicate or empty companies.")
    visible = set()
    if stage == "discovery":
        if len(tickers) > context.company_count:
            raise ValueError("Too many companies.")
        for c in result.companies:
            if any(
                getattr(c, k).status != "AVAILABLE"
                for k in ("D01", "D02", "D03", "D04", "D06")
            ):
                raise ValueError(
                    "Company identity and industry relevance require evidence; return fewer companies."
                )
            for key in ("D01", "D02", "D03"):
                p = getattr(c, key)

                # Identity needs literal support, not merely a collected but
                # unrelated URL. Conservative matching may return fewer firms.
                def normalize(text):
                    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))

                value = " " + normalize(p.value) + " "
                supported = any(
                    value
                    in " "
                    + normalize(
                        " ".join(
                            str(resolve_evidence(e).get(field) or "")
                            for field in ("title", "url", "text")
                        )
                    )
                    + " "
                    for e in p.evidence_ids
                )
                if not supported:
                    raise ValueError(
                        f"{key}: Company identity is not supported by collected evidence; return fewer companies."
                    )
            if c.D04.value.casefold() != context.industry.casefold():
                raise ValueError("Incorrect company industry.")
    else:
        discovery = get_validated_result("find_trending_companies")
        expected = {c.ticker.upper() for c in discovery.companies}
        validate_company_scope(expected, tickers, stage)
        visible = evidence_ids(discovery)
    if stage == "market" and result.news_days != context.news_days:
        raise ValueError("Incorrect news lookback period.")
    for key in evidence_ids(result):
        record = resolve_evidence(key)
        if record["stage"] != stage and key not in visible:
            raise ValueError(
                f"Rejected citation {key}: evidence is not visible to {stage}."
            )
        date = publication_date(
            record.get("publishedAt") or record.get("published_date")
        )
        if date and date > context.current_date:
            raise ValueError(f"Rejected citation {key}: future-dated source.")
    for c in result.companies:
        if stage == "market":
            from projects.stock_picker.config import StockPickerSettings

            background_age = (
                StockPickerSettings.from_environment().market_background_max_age_days
            )
            for name, parameter in parameters(c).items():
                age = (
                    background_age
                    if name in {"M03", "M04", "M05"}
                    else context.news_days
                )
                for key in evidence_ids(parameter):
                    record = resolve_evidence(key)
                    date = publication_date(
                        record.get("publishedAt") or record.get("published_date")
                    )
                    # Search purpose cannot authorize an older citation for a
                    # recent parameter, including evidence nested in M02 events.
                    if date and date < context.current_date - timedelta(days=age):
                        raise ValueError(
                            f"Rejected citation {key}: outside {'background' if name in {'M03', 'M04', 'M05'} else 'news'} window for {name}."
                        )
                    if date is None and parameter.status == "AVAILABLE":
                        raise ValueError(
                            f"{name}: AVAILABLE Market evidence needs a publication date to establish freshness."
                        )
        if stage == "financial":
            for key, p in parameters(c).items():
                if p.status == "AVAILABLE" and (
                    (
                        p.period_type != "forecast"
                        and p.period_end > context.current_date
                    )
                    or p.publication_date > context.current_date
                ):
                    raise ValueError(f"{key}: Future financial reporting date.")
        if stage == "market" and c.M02.status == "AVAILABLE":
            for event in c.M02.value:
                if event.event_date is None:
                    if not event.date_reason:
                        raise ValueError(
                            "Missing event date requires a disclosed reason."
                        )
                elif (
                    not context.current_date - timedelta(days=context.news_days)
                    <= event.event_date
                    <= context.current_date
                ):
                    raise ValueError("Event date outside requested lookback period.")
    return result
