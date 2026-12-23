"""Exercise the actual native sequential/async lifecycle with offline responses."""

import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier, Event, Lock
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from crewai import Agent
from crewai.events.event_bus import crewai_event_bus
from crewai.events.types.agent_events import (
    AgentExecutionCompletedEvent,
    AgentExecutionErrorEvent,
    AgentExecutionStartedEvent,
)
from crewai.events.types.tool_usage_events import (
    ToolUsageFinishedEvent,
    ToolUsageStartedEvent,
)
from crewai.project.crew_loader import load_crew
from fixture_builders import RESEARCH_DATE, create_company, create_result
from test_execution import NeverCalledLLM
from test_hybrid_scoring import create_research

from projects.stock_picker.runtime_context import get_validated_result
from projects.stock_picker.services.execution import execute_stock_picker
from projects.stock_picker.tools.scoring_tool import (
    APPROVED_RANKING_MESSAGE,
    StockScoringTool,
)
from shared.environment import REPOSITORY_ROOT

STAGES = ("research_financials", "analyze_market", "evaluate_risks")


def mocked_run(
    directory,
    order=STAGES,
    failure=None,
    empty=False,
    retry=False,
    validation_failure=False,
    missing=False,
    excluded=False,
    exercise_policy=False,
    unscorable=False,
    analyst_retry=False,
    provisional=False,
):
    """A barrier proves overlapping research; events control completion, not sleeps.

    Optional caller-held failure gates prove the service drains sibling workers
    before closing its artifact context. All model/provider work is mocked.
    """
    financial, market, risk, assessments = create_research()
    market.news_days = 30
    if missing:
        financial.companies[0].free_cash_flow_millions = None
        financial.companies[0].limitations.append(
            "OFFLINE: free cash flow unavailable; not evidence of financial distress."
        )
        risk.companies[
            0
        ].assessment_reason = "Independent cautious assessment conflicts with optimistic market outlook; synthetic evidence only."
    if excluded:
        financial.companies[0].pe_ratio = None
        financial.companies[0].forward_pe_ratio = None
        for field in (
            "revenue_millions",
            "revenue_growth_yoy_pct",
            "net_income_millions",
            "free_cash_flow_millions",
            "cash_and_equivalents_millions",
            "total_debt_millions",
        ):
            setattr(financial.companies[0], field, None)
        financial.companies[0].limitations.append(
            "OFFLINE: no reliable valuation multiples available."
        )
    if unscorable:
        for company in financial.companies:
            for field in (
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
            ):
                setattr(company, field, None)
    if provisional:
        for company in financial.companies:
            company.earnings_per_share = 1.0
        financial.companies[0].pe_ratio = None
        financial.companies[0].forward_pe_ratio = None
    discovery = create_result([create_company("AAA"), create_company("BBB")])
    if empty:
        discovery.companies = []
        discovery.limitations = ["OFFLINE fixture: no evidence-backed candidates."]
        financial.companies = []
        market.companies = []
        risk.companies = []
        assessments = []
    models = {
        "find_trending_companies": discovery,
        "research_financials": financial,
        "analyze_market": market,
        "evaluate_risks": risk,
    }
    barrier = Barrier(3)
    search_barrier = Barrier(3)
    searched = set()
    approved = {stage: Event() for stage in STAGES}
    trace = []
    lock = Lock()
    attempts = {}
    failed_signal = Event()
    release = Event()
    module = ModuleType("llm_config")
    module.specialist_llm = NeverCalledLLM(model="offline-never-called")

    def note(name, activity):
        with lock:
            trace.append(
                {
                    "task": name,
                    "activity": activity,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )

    def source_records(value):
        if isinstance(value, dict):
            if "url" in value and "evidence" in value:
                yield {
                    "url": value["url"],
                    "title": value.get("title", "OFFLINE source"),
                    "text": value["evidence"],
                    "publishedAt": value.get("published_timestamp")
                    or value.get("published_date"),
                }
            for item in value.values():
                yield from source_records(item)
        elif isinstance(value, list):
            for item in value:
                yield from source_records(item)

    def provider(command, **kwargs):
        query = command[command.index("--search-query") + 1]
        name = (
            "research_financials"
            if "earnings results" in query
            else "analyze_market"
            if "recent company news" in query
            else "evaluate_risks"
            if "filing risk factors" in query
            else "find_trending_companies"
            if "company profile" in query
            else query
        )
        with lock:
            first = name not in searched
            searched.add(name)
        if name in STAGES and first and not failure:
            note(name, "mock_search_started")
            search_barrier.wait(timeout=10)
            note(name, "mock_search_released")
        items = list(source_records(models[name].model_dump(mode="json")))
        if name == "find_trending_companies":
            identity = " ".join(
                f"{c.company_name} {c.ticker} {c.exchange} {c.industry}"
                for c in models[name].companies
            )
            for item in items:
                item["text"] += " OFFLINE synthetic listing: " + identity
        if exercise_policy and name == "analyze_market":
            items.append(
                {
                    "url": "https://unapproved.example/rejected",
                    "title": "OFFLINE denied domain",
                    "text": "Must not enter evidence registry",
                }
            )
        return SimpleNamespace(stdout=json.dumps({"results": items}))

    def run_tool(agent, task, tool, **arguments):
        # The mocked agent replaces AgentExecutor; emit labelled mock-tool
        # notifications through the existing bus so full evidence is retained.
        if task.name == "find_trending_companies":
            # Discovery confirms a requested ticker; Python builds the query.
            arguments.pop("query", None)
            arguments.update(company_tickers=["AAA"], intent="company_profile")
        if task.name in STAGES:
            arguments.pop("query", None)
            arguments.update(
                company_tickers=[c.ticker for c in discovery.companies],
                intent={
                    "research_financials": "financial_results",
                    "analyze_market": "recent_news",
                    "evaluate_risks": "filing_risks",
                }[task.name],
            )
        metadata = {
            "tool_name": tool.name,
            "tool_args": arguments,
            "from_task": task,
            "from_agent": agent,
        }
        started = datetime.now(UTC)
        crewai_event_bus.emit(agent, ToolUsageStartedEvent(**metadata))
        output = tool.run(**arguments)
        crewai_event_bus.emit(
            agent,
            ToolUsageFinishedEvent(
                **metadata,
                output=output,
                started_at=started,
                finished_at=datetime.now(UTC),
            ),
        )
        return output

    def respond(agent, task, context=None, tools=None):
        name = task.name
        attempts[name] = attempts.get(name, 0) + 1
        note(name, "agent_started")
        assert agent is task.agent and not agent.allow_delegation
        assert all("coworker" not in tool.name.lower() for tool in (tools or []))
        if name in STAGES:
            assert [t.name for t in task.context] == ["find_trending_companies"]
            assert [
                c.ticker
                for c in get_validated_result("find_trending_companies").companies
            ] == [c.ticker for c in discovery.companies]
            if attempts[name] == 1:
                barrier.wait(timeout=10)
            if failure:
                if name == "research_financials":
                    failed_signal.set()
                    if validation_failure:
                        return "invalid structured output"
                    raise RuntimeError("OFFLINE permanent Financial failure")
                release.wait(timeout=10)
            if retry and name == order[0] and attempts[name] == 1:
                return "invalid JSON once"
        if name in models:
            results = json.loads(run_tool(agent, task, agent.tools[0], query=name))[
                "results"
            ]
            if (
                exercise_policy
                and name == "research_financials"
                and attempts[name] == 1
            ):
                # Exercise the configured cap with duplicate mocked responses;
                # the final attempt is blocked and performs no provider call.
                for count in (1, 2, 4):
                    run_tool(agent, task, agent.tools[0], query=name, max_results=count)
            ids = {item["url"]: item["evidence_id"] for item in results}
            data = models[name].model_dump(mode="json")

            def use_ids(value):
                if isinstance(value, dict):
                    if "url" in value and "evidence" in value:
                        value["evidence_id"] = ids[value.pop("url")]
                    for item in value.values():
                        use_ids(item)
                elif isinstance(value, list):
                    for item in value:
                        use_ids(item)

            from contract_fixtures import migrate

            stage = {
                "find_trending_companies": "discovery",
                "research_financials": "financial",
                "analyze_market": "market",
                "evaluate_risks": "risk",
            }[name]
            data = migrate(stage, models[name], ids).model_dump(mode="json")
            if name in STAGES and not failure:
                previous = order.index(name) - 1
                if previous >= 0:
                    assert approved[order[previous]].wait(timeout=10)
            note(name, "agent_returned")
            return json.dumps(data)
        if name == "rank_companies":
            assert all(approved[s].is_set() for s in STAGES)
            for s in STAGES:
                get_validated_result(s)
            from contract_fixtures import judgments

            from projects.stock_picker.models.ranking import RankingAnalysis

            approved_market = get_validated_result("analyze_market")
            approved_risk = get_validated_result("evaluate_risks")
            converted = judgments(assessments, approved_market, approved_risk)
            assert not agent.tools and not task.tools
            assert (
                '"discovery"' in task.description and '"financial"' in task.description
            )
            if analyst_retry and attempts[name] == 1:
                return "invalid analyst JSON once"
            note(name, "agent_returned")
            return RankingAnalysis(
                companies=converted,
                analysis="OFFLINE fixture: supported interpretation only.",
            ).model_dump_json()
        ranking = get_validated_result("rank_companies")
        ranking_before = ranking.model_dump(mode="json")
        scoring_before = get_validated_result("hybrid_scoring").model_dump(mode="json")
        assert StockScoringTool()._run([]) == APPROVED_RANKING_MESSAGE
        assert (
            get_validated_result("rank_companies").model_dump(mode="json")
            == ranking_before
        )
        assert (
            get_validated_result("hybrid_scoring").model_dump(mode="json")
            == scoring_before
        )
        from projects.stock_picker.models.report import ReportNarrative

        report = ReportNarrative(
            executive_summary="OFFLINE fixture, not live research.",
            industry_outlook="Synthetic context.",
            financial_analysis="Available synthetic financials; unknown remains unknown.",
            market_analysis="Synthetic market.",
            risk_analysis="Synthetic risks.",
            expert_conclusion="Research report even if no company is scorable.",
            evidence_ids=[],
        )
        note(name, "agent_returned")
        assert (
            '"discovery"' in task.description
            and "Approved ranking:" in task.description
        )
        if analyst_retry and attempts[name] == 1:
            return "invalid narrative JSON once"
        return report.model_dump_json()

    def agent_response(agent, task, context=None, tools=None):
        crewai_event_bus.emit(
            agent,
            AgentExecutionStartedEvent(
                agent=agent,
                task=task,
                tools=tools,
                task_prompt="OFFLINE mocked response; no model call",
            ),
        )
        try:
            value = respond(agent, task, context, tools)
        except (RuntimeError, AssertionError, ValueError) as exc:
            crewai_event_bus.emit(
                agent, AgentExecutionErrorEvent(agent=agent, task=task, error=str(exc))
            )
            raise
        crewai_event_bus.emit(
            agent, AgentExecutionCompletedEvent(agent=agent, task=task, output=value)
        )
        return value

    with ExitStack() as stack:
        stack.enter_context(patch.dict(sys.modules, {"llm_config": module}))
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "STOCK_PICKER_SAVE_OUTPUTS": "true",
                    "STOCK_PICKER_OUTPUT_DIR": str(directory),
                    "STOCK_PICKER_VERBOSE": "false",
                    # Match the synthetic Market output (news_days = 30) so the
                    # test never depends on the developer's local .env value.
                    "STOCK_PICKER_NEWS_DAYS": "30",
                    "STOCK_PICKER_DISCOVERY_DOMAINS": "example.com",
                    "STOCK_PICKER_FINANCIAL_DOMAINS": "example.com",
                    "STOCK_PICKER_MARKET_DOMAINS": "example.com",
                    "STOCK_PICKER_RISK_DOMAINS": "example.com",
                    "STOCK_PICKER_OFFICIAL_DOMAINS": "",
                    **{
                        f"STOCK_PICKER_{stage}_PREFERRED_DOMAINS": ""
                        for stage in ("DISCOVERY", "FINANCIAL", "MARKET", "RISK")
                    },
                },
            )
        )
        crew, defaults = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
        crew.tracing = False
        # CrewAI's JSON loader evicts non-project modules (including the fake
        # llm_config above) and imports the real one, so the agents would hold
        # a live Bedrock model. Install the stub after loading: guardrail-driven
        # output conversion calls agent.llm even though execute_task is mocked.
        for agent in crew.agents:
            agent.llm = module.specialist_llm
        assert all(
            isinstance(t.agent.llm, NeverCalledLLM)
            and vars(t.agent).get("function_calling_llm") is None
            for t in crew.tasks
        )
        for task in crew.tasks[1:4]:

            def complete(output, name=task.name):
                assert output.pydantic is not None  # Validation precedes task publication.
                note(name, "guard_approved")
                approved[name].set()

            task.callback = complete
        stack.enter_context(
            patch("crewai.project.crew_loader.load_crew", return_value=(crew, defaults))
        )
        stack.enter_context(
            patch("projects.stock_picker.services.execution.load_environment")
        )
        stack.enter_context(
            patch(
                "projects.stock_picker.services.execution.research_today",
                return_value=RESEARCH_DATE,
            )
        )
        stack.enter_context(
            patch("projects.stock_picker.services.execution.check_aws_authentication")
        )
        stack.enter_context(
            patch(
                "shared.providers.aws.web_search.subprocess.run", side_effect=provider
            )
        )
        stack.enter_context(
            patch.object(
                Agent, "execute_task", autospec=True, side_effect=agent_response
            )
        )
        # The service accepts one ticker; widen only its input adapter so the
        # two-company research and ranking paths stay covered.
        stack.enter_context(
            patch(
                "projects.stock_picker.services.execution.one_ticker",
                lambda inputs: {"tickers": ["AAA", "BBB"]},
            )
        )
        if failure:
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(
                    execute_stock_picker, {"ticker": "AAA"}
                )
                assert failed_signal.wait(timeout=10)
                try:
                    future.result(timeout=0.05)
                    raise AssertionError(
                        "Execution closed while sibling workers were waiting"
                    )
                except TimeoutError:
                    pass
                finally:
                    release.set()
                with unittest.TestCase().assertRaises(Exception) as caught:
                    future.result(timeout=15)
                error = str(caught.exception)
            result = None
        else:
            result = execute_stock_picker({"ticker": "AAA"})
            error = None
    run = max(
        Path(directory).glob("*/execution_summary.json"),
        key=lambda p: p.stat().st_mtime,
    ).parent
    (run / "validation_results.json").write_text(
        json.dumps(
            {
                "offline_fixture": True,
                "trace": trace,
                "attempts": attempts,
                "failure": error,
                "no_paid_calls": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return result, trace, run


class TestHybridWorkflow(unittest.TestCase):
    def test_each_completion_order_and_native_retry(self):
        for first in STAGES:
            order = (first, *(s for s in STAGES if s != first))
            with self.subTest(first=first), tempfile.TemporaryDirectory() as directory:
                result, trace, run = mocked_run(
                    directory, order=order, retry=True, analyst_retry=first == STAGES[0]
                )
                self.assertEqual(len(result.ranking.companies), 2)
                search_starts = [
                    x["timestamp"]
                    for x in trace
                    if x["activity"] == "mock_search_started"
                ]
                search_released = [
                    x["timestamp"]
                    for x in trace
                    if x["activity"] == "mock_search_released"
                ]
                self.assertEqual(len(search_starts), 3)
                self.assertLess(max(search_starts), min(search_released))
                self.assertEqual(
                    [x["task"] for x in trace if x["activity"] == "guard_approved"],
                    list(order),
                )
                picker = next(
                    i for i, x in enumerate(trace) if x["task"] == "rank_companies"
                )
                self.assertTrue(
                    all(
                        any(
                            x["task"] == s and x["activity"] == "guard_approved"
                            for x in trace[:picker]
                        )
                        for s in STAGES
                    )
                )
                self.assertTrue((run / "06_final_report.md").exists())

    def test_failure_exception_and_validation_drain_siblings(self):
        for validation in (False, True):
            with (
                self.subTest(validation=validation),
                tempfile.TemporaryDirectory() as directory,
            ):
                _, trace, run = mocked_run(
                    directory, failure=True, validation_failure=validation
                )
                self.assertFalse(any(x["task"] == "rank_companies" for x in trace))
                self.assertTrue((run / "03_market_intelligence.json").exists())
                self.assertTrue((run / "04_risk_analysis.json").exists())
                self.assertEqual(
                    json.loads((run / "execution_summary.json").read_text())["outcome"],
                    "failed",
                )
                self.assertTrue((run / "activity.log").exists())
                states = {
                    t["name"]: t["status"]
                    for t in json.loads((run / "execution_summary.json").read_text())[
                        "tasks"
                    ]
                }
                self.assertEqual(states["research_financials"], "failed")
                self.assertEqual(states["analyze_market"], "completed")
                self.assertEqual(states["evaluate_risks"], "completed")
                self.assertEqual(states["rank_companies"], "skipped")
                self.assertEqual(states["generate_final_report"], "skipped")

    def test_empty_discovery_all_excluded_can_finish(self):
        with tempfile.TemporaryDirectory() as directory:
            result, _, run = mocked_run(directory, empty=True)
            self.assertEqual(result.status, "no_companies_found")
            self.assertEqual(result.approved_company_count, 0)
            self.assertTrue((run / "execution_status.md").exists())
            self.assertFalse((run / "06_final_report.json").exists())
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertEqual(len(summary["skipped_tasks"]), 5)

    def test_nonempty_all_unscorable_still_completes_native_report(self):
        with tempfile.TemporaryDirectory() as directory:
            result, _trace, run = mocked_run(directory, unscorable=True)
            self.assertEqual(len(result.research.discovery.companies), 2)
            self.assertEqual(result.ranking.companies, [])
            self.assertEqual(len(result.ranking.excluded_companies), 2)
            self.assertTrue((run / "06_final_report.md").exists())
            self.assertIn(
                "UNSCORABLE", (run / "activity.log").read_text(encoding="utf-8")
            )

    def test_missing_and_conflicting_research_and_partial_exclusion(self):
        with tempfile.TemporaryDirectory() as directory:
            result, _, _ = mocked_run(directory, missing=True, excluded=True)
            self.assertEqual(len(result.ranking.companies), 1)
            self.assertIn("AAA", result.ranking.excluded_companies)
