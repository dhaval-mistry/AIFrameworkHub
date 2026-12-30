"""Closed research contracts and evidence checks, independent of CrewAI."""

import json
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
    """Collect every evidence ID cited anywhere inside a contract model."""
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
    """Map fixed parameter names (D01, F01, M01, R01...) to their values."""
    return {
        name: getattr(company, name)
        for name in type(company).model_fields
        if name[:1] in "DFMR" and name[1:].isdigit()
    }


def missing_information(research):
    """Describe every parameter that is not AVAILABLE, for report limitations."""
    return [
        f"{c.ticker} {key}: {p.status}: {p.reason}"
        for c in research.companies
        for key, p in parameters(c).items()
        if p.status != "AVAILABLE"
    ]


def validate_research(result, stage, *, recover=False):
    """Apply business rules that a parsed Pydantic contract cannot prove.

    Checks the research date and company scope: Discovery may confirm only the
    requested tickers, and every stage repeats the industry Discovery found in
    evidence (one industry per run, which suits one ticker). Then each
    parameter's evidence: the ID must have been collected by this stage (or be
    visible through approved Discovery) and must not be future-dated.

    With ``recover=True`` an invalid non-Discovery parameter is quarantined:
    it becomes an unknown value with a reason, and the original is kept only
    in diagnostics. Unknown is never treated as zero or as approved evidence.
    """
    context = get_research_context()
    if result.research_date != context.current_date:
        raise ValueError("Incorrect research date.")
    requested = ", ".join(context.tickers)
    omit_incomplete = (
        "Omit a ticker whose identity remains unconfirmed by collected evidence. "
        'If none can be confirmed, return the required JSON envelope with "companies": [].'
    )
    if stage == "discovery" and any(
        not isinstance(c.ticker, str) or not c.ticker.strip() for c in result.companies
    ):
        raise ValueError(
            "D02: Company identity requires collected evidence. " + omit_incomplete
        )
    tickers = [c.ticker.upper() for c in result.companies]
    if stage == "discovery" and (
        len(tickers) != len(set(tickers)) or any(not t.strip() for t in tickers)
    ):
        raise ValueError("Duplicate or empty companies.")
    visible = set()
    if stage == "discovery":
        # Discovery confirms the companies the user named; it never chooses.
        unexpected = [t for t in tickers if t not in context.tickers]
        if unexpected:
            raise ValueError(
                f"Unrequested ticker(s) {', '.join(unexpected)}. Return only the "
                f"requested ticker(s) {requested}, at most one row each; never "
                "substitute another company. " + omit_incomplete
            )
        for c in result.companies:
            # D05 (description) and D06 (industry relevance) are optional:
            # the user chose the company, so relevance needs no proof.
            missing = [
                k
                for k in ("D01", "D02", "D03", "D04")
                if getattr(c, k).status != "AVAILABLE"
            ]
            if missing:
                raise ValueError(
                    f"{c.ticker}: Required Discovery evidence missing for {', '.join(missing)} "
                    "(D01 name, D02 ticker, D03 exchange, D04 industry). "
                    "Keep every fact already supported; only fill the gap. "
                    "If a search remains, use intent exchange_listing with source_group=fallback for D03, "
                    "or intent company_profile with the source_group not used yet for D04. "
                    + omit_incomplete
                )
            # Identity (name, ticker, exchange) must be quoted from a source.
            # D04 is a label that is not scored; it needs collected evidence
            # like any parameter, but sources word industries differently.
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
                        f"{c.ticker} {key}: the value must appear word for word in a "
                        "cited collected source; copy the label exactly as that source "
                        "shows it. " + omit_incomplete
                    )
            # The envelope repeats the industry found in evidence, so later
            # stages and the report name the same industry as Discovery.
            if result.industry.casefold() != c.D04.value.casefold():
                raise ValueError(
                    f"Envelope industry must repeat {c.ticker} D04 exactly: {c.D04.value!r}."
                )
    else:
        discovery = get_validated_result("find_trending_companies")
        if result.industry.casefold() != discovery.industry.casefold():
            raise ValueError(
                f"Envelope industry must repeat approved Discovery: {discovery.industry!r}."
            )
        expected = {c.ticker.upper() for c in discovery.companies}
        validate_company_scope(expected, tickers, stage)
        visible = evidence_ids(discovery)
    if stage == "market" and result.news_days != context.news_days:
        raise ValueError("Incorrect news lookback period.")
    for c in result.companies:
        for name, parameter in parameters(c).items():
            try:
                validate_parameter(parameter, stage, name, visible, context)
            except ValueError as exc:
                if not recover or stage == "discovery":
                    raise ValueError(f"{c.ticker}.{name}: {exc}") from exc
                from projects.stock_picker.runtime_context import (
                    record_research_validation,
                )
                from projects.stock_picker.services.research_validation import (
                    unknown_parameter,
                )

                # Invalid evidence is not promoted into a limitation citation.
                # Retain its original IDs/value only in non-approved diagnostics.
                reason = str(exc)
                raw = parameter.model_dump(mode="json")
                record_research_validation(
                    stage,
                    raw,
                    [
                        {
                            "action": "quarantined",
                            "path": f"{c.ticker}.{name}",
                            "reason": reason,
                            "original_json": json.dumps(raw),
                        }
                    ],
                )
                setattr(
                    c,
                    name,
                    type(parameter).model_validate(
                        unknown_parameter(type(parameter), reason)
                    ),
                )
    return result


def validate_parameter(parameter, stage, name, visible, context):
    """One contextual policy for strict validation and parameter quarantine."""
    for key in evidence_ids(parameter):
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
        if stage == "market":
            from projects.stock_picker.config import StockPickerSettings

            background = name in {"M03", "M04", "M05"}
            age = (
                StockPickerSettings.from_environment().market_background_max_age_days
                if background
                else context.news_days
            )
            if date and date < context.current_date - timedelta(days=age):
                raise ValueError(
                    f"Rejected citation {key}: outside {'background' if background else 'news'} window for {name}."
                )
            if date is None and parameter.status == "AVAILABLE":
                raise ValueError(
                    f"{name}: AVAILABLE Market evidence needs a publication date to establish freshness."
                )
    if (
        stage == "financial"
        and parameter.status == "AVAILABLE"
        and (
            (
                parameter.period_type != "forecast"
                and parameter.period_end > context.current_date
            )
            or parameter.publication_date > context.current_date
        )
    ):
        raise ValueError(f"{name}: Future financial reporting date.")
    if stage == "market" and name == "M02" and parameter.status == "AVAILABLE":
        for event in parameter.value:
            if event.event_date is None:
                if not event.date_reason:
                    raise ValueError("Missing event date requires a disclosed reason.")
            elif (
                not context.current_date - timedelta(days=context.news_days)
                <= event.event_date
                <= context.current_date
            ):
                raise ValueError("Event date outside requested lookback period.")


def validate_research_output(output, stage, model):
    """Return a complete TaskOutput: native CrewAI need not re-export with an LLM.

    Validation does not publish approval. The native task worker publishes only
    after its remaining callbacks and exports have succeeded.
    """
    from projects.stock_picker.services.research_validation import research_json_text

    try:
        if output.pydantic is not None:
            result = model.model_validate(output.pydantic.model_dump())
        else:
            result = model.model_validate_json(research_json_text(output.raw))
        validate_research(result, stage, recover=True)
        result = model.model_validate(result.model_dump())
        validate_research(result, stage)
        return True, output.model_copy(
            update={
                "raw": result.model_dump_json(),
                "pydantic": result,
                "json_dict": None,
            }
        )
    except (ValueError, RuntimeError) as exc:
        from projects.stock_picker.runtime_context import record_research_validation

        record_research_validation(
            stage,
            output.raw,
            [
                {
                    "action": "rejected",
                    "path": "output",
                    "reason": str(exc),
                    "original_json": output.raw,
                }
            ],
        )
        return False, str(exc)
