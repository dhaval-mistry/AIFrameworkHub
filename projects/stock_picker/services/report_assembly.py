"""Deterministic report assembly; the model never copies authoritative fields."""

import re

from ..models.common import ResearchSource
from ..models.report import AssembledReport
from .research_contracts import evidence_ids, missing_information

COMMENTARY_UNAVAILABLE = "AI-generated expert commentary is unavailable. This factual report preserves approved research and Python-calculated results."


def validate_text_references(text, allowed):
    from pydantic import HttpUrl, TypeAdapter

    from ..runtime_context import resolve_evidence

    urls = {resolve_evidence(k)["url"] for k in allowed}
    for key in re.findall(r"\bE\d+\b", text, flags=re.IGNORECASE):
        if key.upper() not in allowed:
            raise ValueError(f"Unauthorized narrative evidence {key}.")
    for url in re.findall(r"https?://[^\s<>]+", text, flags=re.IGNORECASE):
        if str(TypeAdapter(HttpUrl).validate_python(url.rstrip(".,;)"))) not in urls:
            raise ValueError("Unauthorized narrative URL.")


def validate_narrative(narrative, inputs):
    allowed = evidence_ids(inputs)
    if not evidence_ids(narrative) <= allowed:
        raise ValueError("Narrative contains unauthorized evidence IDs.")

    def visit(value):
        if isinstance(value, str):
            validate_text_references(value, allowed)
        elif isinstance(value, dict):
            for key, child in value.items():
                if key not in {"ticker", "status", "evidence_ids"}:
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(narrative.model_dump())


def assemble_report(
    inputs, ranking, narrative, requested_company_count=None, *, narrative_failure=None
):
    from ..runtime_context import resolve_evidence

    if narrative is not None:
        validate_narrative(narrative, inputs)
    sources = []
    for key in sorted(evidence_ids(inputs)):
        record = resolve_evidence(key)
        sources.append(
            ResearchSource(
                evidence_id=key,
                title=record.get("title") or "Collected source",
                evidence=record["text"],
            )
        )
    missing = [
        item
        for research in (inputs.discovery, inputs.financial, inputs.market, inputs.risk)
        for item in missing_information(research)
    ]
    if not inputs.discovery.companies:
        missing.append(
            "No evidence-supported companies were identified; company scores and rankings are unavailable."
        )
    if (
        requested_company_count is not None
        and len(inputs.discovery.companies) < requested_company_count
    ):
        missing.append(
            f"Requested {requested_company_count} companies; approved {len(inputs.discovery.companies)}. Research covers only the approved companies; no substitutes were added."
        )
    # Python preserves status-derived and scoring caveats without asking the
    # model to reproduce their union.
    limitations = list(
        dict.fromkeys(
            [
                *missing,
                *[item for c in ranking.company_assessments for item in c.limitations],
                *[reason for c in ranking.company_assessments for reason in c.reasons],
            ]
        )
    )
    return AssembledReport(
        research_date=inputs.research_date,
        industry=inputs.discovery.industry,
        research=inputs,
        narrative=narrative,
        report_mode="factual_fallback" if narrative is None else "ai_narrative",
        narrative_status="unavailable" if narrative is None else "generated",
        narrative_failure=narrative_failure,
        ranking=ranking,
        sources=sources,
        research_limitations=limitations,
    )


def report_markdown(report):
    n = report.narrative
    parts = [
        "# Stock Picker investment research",
        f"Research date: {report.research_date}; {report.industry}",
    ]
    if n is None:
        parts.extend(
            [
                "## Factual report: AI commentary unavailable",
                COMMENTARY_UNAVAILABLE,
            ]
        )
    for title, text in (
        (
            "Executive summary",
            n.executive_summary
            if n is not None
            else "AI commentary unavailable; see approved structured research below.",
        ),
        (
            "Industry outlook",
            n.industry_outlook
            if n is not None
            else "AI commentary unavailable; see approved structured research below.",
        ),
        (
            "Company financial analysis",
            n.financial_analysis
            if n is not None
            else "AI commentary unavailable; see approved structured research below.",
        ),
        (
            "Market analysis",
            n.market_analysis
            if n is not None
            else "AI commentary unavailable; see approved structured research below.",
        ),
        (
            "Risk analysis",
            n.risk_analysis
            if n is not None
            else "AI commentary unavailable; see approved structured research below.",
        ),
    ):
        parts.extend(["## " + title, text])
        if title == "Company financial analysis":
            from .contract_scoring import METRICS

            names = {
                c.ticker.upper(): c.company_name
                for c in report.research.discovery.companies
            }
            for company in report.research.financial.companies:
                parts.append(
                    f"### {names[company.ticker.upper()]} ({company.ticker}) - approved financial parameters"
                )
                for key, label in METRICS.items():
                    p = getattr(company, key)
                    parts.append(
                        f"- {key} {label.replace('_', ' ')}: {p.value if p.status == 'AVAILABLE' else p.status}; unit {p.unit or 'unknown'}; period {p.period_start or 'unknown'} to {p.period_end or 'unknown'}; {p.basis or 'unknown basis'}."
                    )
        if title in {"Company financial analysis", "Market analysis", "Risk analysis"}:
            filename = {
                "Company financial analysis": "02_financial_research.json",
                "Market analysis": "03_market_intelligence.json",
                "Risk analysis": "04_risk_analysis.json",
            }[title]
            parts.append(f"[Approved structured research]({filename})")
    parts.append("## Scoring and ranking")
    for c in report.ranking.company_assessments:
        parts.append(f"### {c.company_name} ({c.ticker})")
        parts.append(
            f"{c.assessment_status}; original weight coverage {c.coverage:g}%; weighted score {c.weighted_score}; rank {c.rank} within {c.ranking_group or 'no comparable group'}."
        )
        parts.extend(
            f"- {key}: {value if value is not None else 'unavailable'}"
            for key, value in c.scores.items()
        )
    parts.extend(
        [
            "## Missing information and scoring coverage",
            "Different category sets are separate comparison groups; no overall cross-group rank.",
            *["- " + x for x in report.research_limitations],
            "## Expert conclusion" if n is not None else "## AI commentary status",
            n.expert_conclusion
            if n is not None
            else "AI-generated expert commentary is unavailable; no expert conclusion was generated.",
            "## Supporting sources and detailed research limitations",
        ]
    )
    parts.extend(
        f"- {s.evidence_id}: {s.title}; {s.url}; publication {s.published_date}"
        for s in report.sources
    )
    if not report.research_limitations:
        parts.append(
            "No unavailable parameters reported. Evidence quality still requires review."
        )
    return "\n\n".join(parts) + "\n"
