"""AWS wire fixtures only: native agents, tools and approvals remain real."""

import json
import os
import re
import socket
import subprocess
import sys
import traceback
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import Mock, patch

from crewai.events.event_bus import crewai_event_bus
from crewai.llms.providers.bedrock.completion import BedrockCompletion
from qualitative_native_fixtures import aws_response

from projects.stock_picker.services.execution import execute_stock_picker


def parameter(value, ids):
    return {
        "status": "AVAILABLE",
        "value": value,
        "evidence_ids": list(ids),
        "reason": "OFFLINE transport fixture; supported by returned extract.",
    }


def financial_row(ticker, ids, today):
    end = today - timedelta(days=90)
    row = {"ticker": ticker}
    values = [1000.0, 10.0, 100.0, 30.0, 15.0, 100.0, 200.0, 100.0, 1.0, 20.0, 20.0]
    for i, value in enumerate(values, 1):
        instant = i in (6, 7, 10, 11)
        row[f"F{i:02}"] = {
            **parameter(value, ids),
            "period_start": None if instant else str(end - timedelta(days=89)),
            "period_end": str(today if i >= 10 else end),
            "period_type": "instant" if instant else "quarter",
            "publication_date": str(today if i >= 10 else end + timedelta(days=1)),
            "currency": "USD",
            "unit": "percent"
            if i in (2, 4, 5)
            else "per_share"
            if i == 9
            else "ratio"
            if i >= 10
            else "millions",
            "basis": "GAAP",
            "measure": "free_cash_flow" if i == 8 else "reported",
        }
    return row


def texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from texts(v)


def embedded(request, marker):
    for text in texts(request.get("messages", [])):
        if marker in text:
            tail = text.split(marker, 1)[1].lstrip()
            return json.JSONDecoder().raw_decode(tail)[0]
    raise AssertionError("Native request omitted authoritative input: " + marker)


def tool_records(request):
    """Read only evidence visible on the real model wire, never runtime state."""
    records = {}
    for text in texts(request.get("messages", [])):
        for match in re.finditer(r"\{", text):
            try:
                value, _ = json.JSONDecoder().raw_decode(text, match.start())
            except ValueError:
                continue
            if isinstance(value, dict) and isinstance(value.get("results"), list):
                for record in value["results"]:
                    if isinstance(record, dict) and record.get("evidence_id"):
                        records[record["evidence_id"]] = record
    return list(records.values())


def native_search_run(directory, *, count=2, scenario="normal", requested=2):
    """No crew/agent/clock/auth-function mocks and no evidence/result seeding.

    Only Bedrock Converse, AWS CLI subprocess and STS client transport are
    replaced. Environment patch selects artifact location, never raises limits.

    The service accepts one ``ticker``. With ``requested=2`` the input adapter
    alone is widened to AAA and BBB, so the multi-company research, barrier
    and ranking paths that the backend still supports stay covered natively.
    ``count`` is how many of the requested tickers the mocked model confirms.
    """
    requested_tickers = ["AAA", "BBB"][:requested]
    from shared.environment import load_environment
    from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM

    load_environment()
    assert os.getenv("STOCK_PICKER_MODEL") == "bedrock/deepseek.v3.2", (
        "Offline transport fixture requires configured DeepSeek; no requests permitted."
    )
    cached = sys.modules.get("llm_config")
    if cached is not None:
        assert isinstance(cached.specialist_llm, CompatibleBedrockLLM), (
            "Unexpected cached provider; do not contact it."
        )
    calls, searches, auth = [], [], []
    rounds = Counter()
    lock = Lock()
    gate = Barrier(3)
    remembered = {}

    def converse(**request):
        wire = json.dumps(request)
        stage = next(
            name
            for marker, name in [
                ("Return ReportNarrative", "report"),
                ("Return RankingAnalysis", "ranking"),
                ("F01 revenue", "financial"),
                ("M01 industry outlook", "market"),
                ("R01 financial", "risk"),
                ("D01 company name", "discovery"),
            ]
            if marker in wire
        )
        with lock:
            rounds[stage] += 1
            number = rounds[stage]
            record = {"stage": stage, "round": number, "request": deepcopy(request)}
            calls.append(record)
        today = date.fromisoformat(
            re.search(r"Research date (\d{4}-\d{2}-\d{2})", wire)[1]
        )
        if stage in {"financial", "market", "risk"} and number == 1:
            gate.wait(timeout=30)
        records = [r for r in tool_records(request) if r["stage"] == stage]
        if records:
            remembered[stage] = records
        elif number > 1 and stage in remembered:
            # Native retry context may retain the rejected output instead of
            # tool transcripts. Require every reused ID on the current wire.
            visible = " ".join(texts(request.get("messages", [])))
            records = [r for r in remembered[stage] if r["evidence_id"] in visible]
        if scenario == "cancellation" and stage == "report":
            raise KeyboardInterrupt("OFFLINE cancellation")
        if stage in {"discovery", "financial", "market", "risk"} and number == 1:
            tools = request.get("toolConfig", {}).get("tools", [])
            name = next(
                t["toolSpec"]["name"]
                for t in tools
                if "search" in t["toolSpec"]["name"].lower()
            )
            if stage == "discovery":
                arguments = [
                    {"company_tickers": ["AAA"], "intent": "company_profile"},
                    {
                        "company_tickers": ["AAA"],
                        "intent": "exchange_listing",
                        "source_group": "fallback",
                    },
                ]
            else:
                discovery = embedded(
                    request,
                    "Authoritative approved Discovery (only company scope, also on retries):",
                )
                tickers = [c["D02"]["value"] for c in discovery["companies"]]
                intents = {
                    "financial": [
                        "financial_results",
                        "valuation",
                        "cash_debt_cash_flow",
                    ],
                    "market": ["recent_news", "competitive_background"],
                    "risk": ["filing_risks", "material_risk_news"],
                }[stage]
                arguments = [
                    {
                        "company_tickers": json.dumps(tickers, separators=(",", ":"))
                        if scenario == "encoded_tickers"
                        else tickers,
                        "intent": intent,
                        "source_group": "preferred" if i == 0 else "fallback",
                    }
                    for i, intent in enumerate(intents)
                ]
            if scenario == "retrieval_gaps" and stage in {"discovery", "financial"}:
                arguments = arguments[:1]
            response = {
                "output": {
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"text": "OFFLINE fixture: use actual returned evidence."}
                        ]
                        + [
                            {
                                "toolUse": {
                                    "toolUseId": f"{stage}-{i}",
                                    "name": name,
                                    "input": args,
                                }
                            }
                            for i, args in enumerate(arguments)
                        ],
                    }
                },
                "stopReason": "tool_use",
                "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
            }
        elif (
            scenario == "retrieval_gaps"
            and stage in {"discovery", "financial"}
            and number == 2
        ):
            wanted = "empty" if stage == "discovery" else "provider_error"
            visible = " ".join(texts(request.get("messages", [])))
            assert re.search(r'"search_status"\s*:\s*"' + wanted + '"', visible), (
                "Fallback requires actual tool feedback on the model wire"
            )
            name = next(
                t["toolSpec"]["name"]
                for t in request["toolConfig"]["tools"]
                if "search" in t["toolSpec"]["name"].lower()
            )
            if stage == "discovery":
                arguments = [
                    {
                        "company_tickers": ["AAA"],
                        "intent": "exchange_listing",
                        "source_group": "fallback",
                    }
                ]
            else:
                discovery = embedded(
                    request,
                    "Authoritative approved Discovery (only company scope, also on retries):",
                )
                tickers = [c["D02"]["value"] for c in discovery["companies"]]
                arguments = [
                    {
                        "company_tickers": tickers,
                        "intent": intent,
                        "source_group": "fallback",
                    }
                    for intent in ("valuation", "cash_debt_cash_flow")
                ]
            response = {
                "output": {
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "toolUse": {
                                    "toolUseId": f"{stage}-recovery-{i}",
                                    "name": name,
                                    "input": args,
                                }
                            }
                            for i, args in enumerate(arguments)
                        ],
                    }
                },
                "stopReason": "tool_use",
                "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
            }
        elif scenario == "budget" and stage == "financial" and number == 2:
            discovery = embedded(
                request,
                "Authoritative approved Discovery (only company scope, also on retries):",
            )
            name = next(
                t["toolSpec"]["name"]
                for t in request["toolConfig"]["tools"]
                if "search" in t["toolSpec"]["name"].lower()
            )
            response = {
                "output": {
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "toolUse": {
                                    "toolUseId": "financial-blocked",
                                    "name": name,
                                    "input": {
                                        "company_tickers": [
                                            c["D02"]["value"]
                                            for c in discovery["companies"]
                                        ],
                                        "intent": "financial_results",
                                        "source_group": "fallback",
                                    },
                                }
                            }
                        ],
                    }
                },
                "stopReason": "tool_use",
                "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
            }
        else:
            ids = [r["evidence_id"] for r in records]
            root = {
                "research_date": str(today),
                "industry": "Semiconductors",
                "companies": [],
            }
            if stage == "discovery":
                assert records or count == 0, (
                    "No collected tool records reached native final answer"
                )
                for ticker in requested_tickers[:count]:
                    root["companies"].append(
                        {
                            f"D{i + 1:02}": parameter(v, ids)
                            for i, v in enumerate(
                                [
                                    f"OFFLINE {ticker} Semiconductor",
                                    ticker,
                                    "NASDAQ",
                                    "Semiconductors",
                                    "OFFLINE chip business",
                                    "Semiconductors industry relevance",
                                ]
                            )
                        }
                    )
            elif stage in {"financial", "market", "risk"}:
                discovery = embedded(
                    request,
                    "Authoritative approved Discovery (only company scope, also on retries):",
                )
                tickers = [c["D02"]["value"] for c in discovery["companies"]]
                if stage == "market":
                    root["news_days"] = 30
                assert ids, "Research must consume tool evidence before final JSON"
                recent = [
                    r["evidence_id"]
                    for r in records
                    if (today - date.fromisoformat(r["published_date"])).days < 30
                ]
                background = [
                    r["evidence_id"] for r in records if r["evidence_id"] not in recent
                ] or recent
                for ticker in tickers:
                    if stage == "financial":
                        row = financial_row(ticker, ids, today)
                    elif stage == "market":
                        vals = [
                            "OFFLINE industry outlook",
                            [
                                {
                                    "title": "OFFLINE product event",
                                    "event_date": str(today - timedelta(days=1)),
                                    "summary": "OFFLINE verified event",
                                    "evidence_ids": recent,
                                    "date_reason": None,
                                }
                            ],
                            "OFFLINE competitive position",
                            ["OFFLINE peer"],
                            ["OFFLINE differentiation"],
                            ["OFFLINE opportunity"],
                            "neutral",
                        ]
                        row = {
                            "ticker": ticker,
                            **{
                                f"M{i + 1:02}": parameter(
                                    v, background if i in (2, 3, 4) else recent
                                )
                                for i, v in enumerate(vals)
                            },
                        }
                    else:
                        row = {
                            "ticker": ticker,
                            **{
                                f"R{i:02}": parameter(
                                    [
                                        {
                                            "description": "OFFLINE documented risk",
                                            "severity": "moderate",
                                            "potential_impact": "OFFLINE operating impact",
                                            "evidence_ids": ids,
                                        }
                                    ],
                                    ids,
                                )
                                for i in range(1, 8)
                            },
                        }
                    if stage == "financial":
                        if scenario == "financial_metadata":
                            row["F01"]["publication_date"] = None
                            row["F02"]["value"] = "10"
                            row["F03"]["unit"] = "dollars"
                            row["F04"]["currency"] = None
                            row["F05"]["period_start"] = str(today)
                            row["F06"]["period_type"] = "quarter"
                            row["F07"]["period_end"] = str(today)
                            row["F10"]["unit"] = "percent"
                            row["F11"]["currency"] = ""
                        if scenario == "financial_group":
                            row["F03"]["currency"] = "EUR"
                        if scenario == "financial_future":
                            row["F10"]["publication_date"] = str(
                                today + timedelta(days=1)
                            )
                        if scenario == "financial_evidence":
                            row["F01"]["evidence_ids"] = ["E999999"]
                        if scenario == "financial_fcf":
                            row["F08"]["measure"] = "operating_cash_flow"
                        if scenario in {"coverage", "unscorable"} and ticker == "AAA":
                            for k in (
                                ["F02"]
                                if scenario == "coverage"
                                else ["F02", "F10", "F11"]
                            ):
                                row[k].update(
                                    status="UNAVAILABLE",
                                    value=None,
                                    reason="OFFLINE information unavailable",
                                    evidence_ids=[],
                                )
                    root["companies"].append(row)
                if scenario == "research_failure" and stage == "financial":
                    root["companies"][0]["ticker"] = "UNEXPECTED"
                if scenario == "scope_retry" and stage == "financial" and number == 2:
                    root["companies"][0]["ticker"] = "UNEXPECTED"
            elif stage == "ranking":
                controlled = embedded(
                    request, "Authoritative StockPickerInput (only research input):"
                )
                root = {
                    "companies": [],
                    "analysis": "OFFLINE simulated analysis from approved structured research only.",
                }
                for c in controlled["discovery"]["companies"]:
                    ticker = c["D02"]["value"]
                    mid = next(
                        c
                        for c in controlled["market"]["companies"]
                        if c["ticker"] == ticker
                    )["M05"]["evidence_ids"]
                    rid = next(
                        c
                        for c in controlled["risk"]["companies"]
                        if c["ticker"] == ticker
                    )["R01"]["evidence_ids"]
                    root["companies"].append(
                        {
                            "ticker": ticker,
                            "competitive_advantage": parameter(80.0, mid),
                            "risk_profile": parameter(60.0, rid),
                        }
                    )
            else:
                root = {
                    **{
                        k: "OFFLINE fixture commentary using approved facts only."
                        for k in (
                            "executive_summary",
                            "industry_outlook",
                            "financial_analysis",
                            "market_analysis",
                            "risk_analysis",
                            "expert_conclusion",
                        )
                    },
                    "evidence_ids": [],
                }
            if scenario == "ranking_failure" and stage == "ranking":
                root["companies"] = []
            if scenario == "narrative_failure" and stage == "report":
                root["evidence_ids"] = ["E999999"]
            if stage in {"ranking", "report"}:
                response = aws_response(root)
            else:
                response = {
                    "output": {
                        "message": {
                            "role": "assistant",
                            "content": [
                                {
                                    "text": "OFFLINE structured result:\n```json\n"
                                    + json.dumps(root)
                                    + "\n```"
                                }
                            ],
                        }
                    },
                    "stopReason": "end_turn",
                    "usage": {
                        "inputTokens": 100,
                        "outputTokens": 20,
                        "totalTokens": 120,
                    },
                }
        record["response"] = deepcopy(response)
        return response

    def cli(args, **kwargs):
        assert args[:3] == ["aws", "bedrock-agentcore", "invoke-web-search"], (
            "Unexpected subprocess"
        )
        query = args[args.index("--search-query") + 1]
        filters = json.loads(args[args.index("--filters") + 1])
        domain = filters["domainFilter"]["include"][0]
        stage = (
            "financial"
            if "cash total debt" in query
            or "valuation trailing" in query
            or "balance sheet" in query
            else "market"
            if "competitive positioning" in query or "recent company news" in query
            else "risk"
            if "risk factors" in query or "regulatory technology" in query
            else "discovery"
        )
        from shared.dates import research_timezone

        bound = (
            datetime.fromisoformat(filters["publishedDateFilter"]["publishedBefore"])
            .astimezone(research_timezone())
            .date()
        )
        published = bound - timedelta(
            days=200 if "competitive positioning" in query else 1
        )
        with lock:
            index = len(searches)
            entry = {
                "stage": stage,
                "query": query,
                "filters": filters,
                "request": args,
            }
            searches.append(entry)
        identity = "OFFLINE AAA Semiconductor AAA NASDAQ Semiconductors; OFFLINE BBB Semiconductor BBB NASDAQ Semiconductors. OFFLINE chip business; industry relevance. "
        end = bound - timedelta(days=90)
        details = {
            "discovery": "Current OFFLINE industry directory; collected listing identities only.",
            "financial": f"Revenue 1000, revenue growth 10%, net income 100, gross margin 30%, operating margin 15%, total debt 100, cash excluding investments 200, free cash flow 100, EPS 1, trailing/forward PE 20. USD millions, percentages, EPS per share and P/E ratios; GAAP quarter {end - timedelta(days=89)} to {end}, originally published {end + timedelta(days=1)}; debt/cash instant {end}; valuation instant {bound}. No operating cash flow substitution.",
            "market": "OFFLINE competitive position, OFFLINE peer, OFFLINE differentiation."
            if "competitive positioning" in query
            else f"OFFLINE industry outlook; OFFLINE product event on {bound - timedelta(days=1)}: OFFLINE verified event. OFFLINE opportunity; neutral sentiment.",
            "risk": "OFFLINE documented risk; moderate severity; OFFLINE operating impact. This synthetic extract covers the seven predefined risk categories.",
        }
        text = identity + details[stage]

        payload = {
            "results": [
                {
                    "url": f"https://{domain}/offline-{stage}-{index}",
                    "title": "OFFLINE " + stage + " extract",
                    "text": text,
                    "publishedAt": str(published),
                }
            ]
        }
        if (
            count == 0
            and stage == "discovery"
            or scenario == "retrieval_gaps"
            and index == 0
        ):
            payload = {"results": []}
        elif (
            scenario == "retrieval_gaps"
            and stage == "financial"
            and "balance sheet" in query
        ):
            entry["error"] = "OFFLINE provider failure"
            raise subprocess.CalledProcessError(
                1, args, stderr="OFFLINE provider unavailable"
            )
        entry["response"] = deepcopy(payload)
        return SimpleNamespace(stdout=json.dumps(payload), returncode=0)

    Path(directory).mkdir(parents=True, exist_ok=True)
    config = Path(directory) / "offline_aws_config"
    config.write_text(
        "[profile phase3-offline]\nregion = us-east-2\n", encoding="utf-8"
    )

    def caller_identity():
        auth.append("mocked STS transport")
        return {
            "Account": "000000000000",
            "Arn": "arn:aws:iam::000000000000:role/OFFLINE",
            "UserId": "OFFLINE",
        }

    sts = SimpleNamespace(get_caller_identity=caller_identity)
    original_connect = socket.socket.connect

    def offline_connect(sock, address):
        if isinstance(address, tuple) and address[0] not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise AssertionError("Unmocked external transport prohibited")
        return original_connect(sock, address)

    with ExitStack() as stack:
        stack.enter_context(patch.object(socket.socket, "connect", offline_connect))
        # A shared LLM can retain its SDK client across fresh crews. Replace
        # that transport accessor too, without mocking the model call path.
        stack.enter_context(
            patch.object(
                BedrockCompletion,
                "_get_sync_client",
                return_value=SimpleNamespace(converse=Mock(side_effect=converse)),
            )
        )
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "STOCK_PICKER_SAVE_OUTPUTS": "true",
                    "STOCK_PICKER_OUTPUT_DIR": str(directory),
                    "STOCK_PICKER_VERBOSE": "false",
                    "AWS_PROFILE": "phase3-offline",
                    "AWS_DEFAULT_PROFILE": "phase3-offline",
                    "AWS_CONFIG_FILE": str(config),
                    "AWS_SHARED_CREDENTIALS_FILE": str(config),
                },
            )
        )
        stack.enter_context(
            patch.object(
                BedrockCompletion,
                "_build_sync_client",
                return_value=SimpleNamespace(converse=Mock(side_effect=converse)),
            )
        )
        stack.enter_context(
            patch(
                "boto3.session.Session.client",
                side_effect=lambda _self_name, *a, **k: (
                    sts
                    if _self_name == "sts"
                    else (_ for _ in ()).throw(AssertionError("Unexpected AWS client"))
                ),
            )
        )
        stack.enter_context(
            patch("shared.providers.aws.web_search.subprocess.run", side_effect=cli)
        )
        if requested > 1:
            stack.enter_context(
                patch(
                    "projects.stock_picker.services.execution.one_ticker",
                    lambda inputs: {
                        **{k: v for k, v in inputs.items() if k != "ticker"},
                        "tickers": requested_tickers,
                    },
                )
            )
        try:
            result = execute_stock_picker({"ticker": "AAA", "news_days": 30})
            error = None
        except (Exception, KeyboardInterrupt):  # noqa: BLE001 - native failures retained as evidence
            result = None
            error = traceback.format_exc()
        crewai_event_bus.flush()
    folder = max(
        Path(directory).glob("*/execution_summary.json"),
        key=lambda p: p.stat().st_mtime,
    ).parent
    (folder / "mocked_aws_transport.json").write_text(
        json.dumps(
            {
                "offline_fixture": True,
                "seeded_evidence": False,
                "preapproved_research": False,
                "auth": auth,
                "calls": calls,
                "searches": searches,
                "error": error,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return result, folder, calls, searches, error
