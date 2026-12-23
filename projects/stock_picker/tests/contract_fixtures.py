"""Explicit migration of synthetic v1 fixtures; never used by application code."""

import json
from datetime import timedelta
from pathlib import Path

from pydantic import BaseModel

from projects.stock_picker.models.company import DiscoveryContract
from projects.stock_picker.models.financial import FinancialContract
from projects.stock_picker.models.market import MarketContract
from projects.stock_picker.models.ranking import QualitativeJudgment
from projects.stock_picker.models.risk import RiskContract
from projects.stock_picker.runtime_context import (
    record_collected_evidence,
)
from projects.stock_picker.services.research_contracts import evidence_ids


def saved_inputs(folder: Path) -> dict:
    """Read a saved run's inputs in today's one-ticker form.

    Fixtures saved before Stock Lens asked for an industry and a company count.
    The committed files stay untouched; the requested tickers are taken from
    the run's own approved Discovery instead.
    """
    inputs = json.loads((folder / "research_inputs.json").read_text(encoding="utf-8"))
    if "tickers" not in inputs:
        discovery = json.loads(
            (folder / "01_discovery.json").read_text(encoding="utf-8")
        )
        inputs.pop("industry", None)
        inputs.pop("company_count", None)
        inputs["tickers"] = [
            row.get("ticker") or row["D02"]["value"] for row in discovery["companies"]
        ]
    return inputs


def parameter(value, ids, reason="OFFLINE fixture: information unavailable"):
    return {
        "status": "AVAILABLE" if value is not None else "UNAVAILABLE",
        "value": value,
        "evidence_ids": list(ids) if value is not None else [],
        "reason": None if value is not None else reason,
    }


def migrate(stage, result, ids=None, unverified=False):
    data = result.model_dump(mode="json") if isinstance(result, BaseModel) else result
    if ids is None:
        records = []

        def visit(v):
            if isinstance(v, dict):
                if v.get("url") and "evidence" in v:
                    records.append(
                        {
                            "url": v["url"],
                            "text": v["evidence"],
                            "title": v.get("title", "OFFLINE"),
                            "publishedAt": v.get("published_timestamp")
                            or v.get("published_date"),
                        }
                    )
                for x in v.values():
                    visit(x)
            elif isinstance(v, list):
                for x in v:
                    visit(x)

        visit(data)
        if stage == "discovery":
            identity = " ".join(
                " ".join(c[k] for k in ("company_name", "ticker", "exchange"))
                for c in data["companies"]
            )
            for record in records:
                record["text"] += " OFFLINE synthetic listing: " + identity
        ids = {
            r["url"]: r["evidence_id"]
            for r in record_collected_evidence(records, stage)
        }

    def refs(c):
        found = []

        def visit(v):
            if isinstance(v, dict):
                if v.get("url") in ids:
                    found.append(ids[v["url"]])
                for x in v.values():
                    visit(x)
            elif isinstance(v, list):
                for x in v:
                    visit(x)

        visit(c)
        return list(dict.fromkeys(found))

    companies = []
    for c in data["companies"]:
        evidence = refs(c)
        if stage == "discovery":
            values = [
                c["company_name"],
                c["ticker"],
                c["exchange"],
                c["industry"],
                c["business_summary"],
                c["discovery_reason"],
            ]
            companies.append(
                {f"D{i + 1:02}": parameter(v, evidence) for i, v in enumerate(values)}
            )
        elif stage == "financial":
            from datetime import date

            end = (
                date.fromisoformat(c["period_end_date"])
                if c.get("period_end_date")
                else result.research_date
            )
            keys = [
                "revenue_millions",
                "revenue_growth_yoy_pct",
                "net_income_millions",
                "gross_margin_pct",
                "operating_margin_pct",
                "total_debt_millions",
                "cash_and_equivalents_millions",
                "free_cash_flow_millions",
                "earnings_per_share",
                "pe_ratio",
                "forward_pe_ratio",
            ]
            company = {"ticker": c["ticker"]}
            for i, key in enumerate(keys, 1):
                p = parameter(None if unverified else c.get(key), evidence)
                if unverified:
                    p.update(
                        status="UNVERIFIED",
                        evidence_ids=evidence,
                        reason="Historical financial claims have mixed reporting periods/unsupported derivations; not treated as reliable metrics.",
                    )
                instant = i in (6, 7)
                ratio = i in (10, 11)
                p.update(
                    period_start=None
                    if instant or i == 11
                    else (end - timedelta(days=89)).isoformat(),
                    period_end=end.isoformat(),
                    period_type="instant"
                    if instant
                    else ("forecast" if i == 11 else "quarter"),
                    publication_date=c.get("publication_date") or end.isoformat(),
                    currency=c["currency"],
                    unit="percent"
                    if i in (2, 4, 5)
                    else (
                        "per_share" if i == 9 else ("ratio" if ratio else "millions")
                    ),
                    basis="GAAP",
                    measure="free_cash_flow" if i == 8 else "reported",
                )
                if ratio:
                    p.update(
                        period_start=None,
                        period_type="forecast" if i == 11 else "instant",
                        period_end=c.get("valuation_date") or end.isoformat(),
                        publication_date=c.get("valuation_date")
                        or c.get("publication_date")
                        or end.isoformat(),
                    )
                if unverified:
                    for metadata in (
                        "period_start",
                        "period_end",
                        "period_type",
                        "publication_date",
                        "currency",
                        "unit",
                        "basis",
                        "measure",
                    ):
                        p[metadata] = None
                company[f"F{i:02}"] = p
            companies.append(company)
        elif stage == "market":
            devs = [
                {
                    "title": d["title"],
                    "event_date": d["event_date"],
                    "summary": d["summary"],
                    "evidence_ids": refs(d),
                    "date_reason": "OFFLINE date unavailable"
                    if not d["event_date"]
                    else None,
                }
                for d in c["developments"]
            ]
            values = [
                data["industry_outlook"],
                devs,
                c["competitive_position"],
                c["competitors"],
                c["competitive_advantages"],
                c["growth_opportunities"],
                c["market_sentiment"],
            ]
            companies.append(
                dict(
                    ticker=c["ticker"],
                    **{
                        f"M{i + 1:02}": parameter(v, evidence)
                        for i, v in enumerate(values)
                    },
                )
            )
        else:
            keys = [
                "financial",
                "competitive",
                "regulatory",
                "geopolitical",
                "operational",
                "valuation",
                "technology",
            ]
            fields = {}
            for i, category in enumerate(keys, 1):
                findings = [
                    {
                        "description": r["description"],
                        "severity": r["severity"]
                        if r["severity"] != "unknown"
                        else "moderate",
                        "potential_impact": r["potential_impact"],
                        "evidence_ids": refs(r),
                    }
                    for r in c["risks"]
                    if r["category"] == category
                ]
                fields[f"R{i:02}"] = parameter(findings, evidence)
            companies.append(dict(ticker=c["ticker"], **fields))
    cls = {
        "discovery": DiscoveryContract,
        "financial": FinancialContract,
        "market": MarketContract,
        "risk": RiskContract,
    }[stage]
    return cls.model_validate(
        dict(
            research_date=data["research_date"],
            industry=data["industry"],
            companies=companies,
            **({"news_days": data["news_days"]} if stage == "market" else {}),
        )
    )


def judgments(legacy, market, risk):
    markets = {c.ticker: c for c in market.companies}
    risks = {c.ticker: c for c in risk.companies}
    output = []
    for a in legacy:
        advantage = parameter(
            a.competitive_advantage.score, evidence_ids(markets[a.ticker])
        )
        advantage["reason"] = a.competitive_advantage.explanation
        risk = parameter(a.risk_profile.score, evidence_ids(risks[a.ticker]))
        risk["reason"] = a.risk_profile.explanation
        output.append(
            QualitativeJudgment(
                ticker=a.ticker, competitive_advantage=advantage, risk_profile=risk
            )
        )
    return output


def seed_contracts(research):
    from fixture_builders import RESEARCH_DATE, create_company, create_result

    from projects.stock_picker.runtime_context import (
        initialize_research_context,
        save_validated_result,
    )

    initialize_research_context(
        {
            "tickers": [c.ticker for c in research[0].companies],
            "current_date": RESEARCH_DATE,
            "news_days": 90,
            "risk_tolerance": "Moderate",
            "investment_horizon": "Long",
        }
    )
    discovery = migrate(
        "discovery",
        create_result([create_company(c.ticker) for c in research[0].companies]),
    )
    converted = [
        migrate(stage, result)
        for stage, result in zip(("financial", "market", "risk"), research[:3])
    ]
    for name, result in zip(
        (
            "find_trending_companies",
            "research_financials",
            "analyze_market",
            "evaluate_risks",
        ),
        [discovery, *converted],
    ):
        save_validated_result(name, result)
    return judgments(research[-1], converted[1], converted[2])
