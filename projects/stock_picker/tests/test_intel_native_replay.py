"""Replay saved Intel inputs through native mocked Bedrock and real approval guards."""

import hashlib
import inspect
import json
import tempfile
import traceback
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from crewai.events.event_bus import crewai_event_bus
from crewai.llms.providers.bedrock.completion import BedrockCompletion
from crewai.tasks.task_output import TaskOutput
from qualitative_native_fixtures import OriginalRankingAnalysis, native_response

from projects.stock_picker.guardrails.final_report import final_report_guardrail
from projects.stock_picker.guardrails.stock_ranking import stock_ranking_guardrail
from projects.stock_picker.models.company import DiscoveryContract
from projects.stock_picker.models.financial import FinancialContract
from projects.stock_picker.models.market import MarketContract
from projects.stock_picker.models.report import ReportNarrative
from projects.stock_picker.models.risk import RiskContract
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import (
    execution_activity,
    get_validated_result,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    save_validated_result,
    validated_result_persistence,
)
from projects.stock_picker.services.artifacts import EVENT_TYPES, RunArtifacts
from projects.stock_picker.services.research_contracts import validate_research
from shared.environment import REPOSITORY_ROOT

SAVED = (
    REPOSITORY_ROOT
    / "outputs/stock_picker/contract_live_validation/20261213T033004062790Z_40f27730ea4c"
)


def fingerprints():
    files = {
        p.relative_to(SAVED).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in SAVED.rglob("*")
        if p.is_file()
    }
    archive = SAVED.with_suffix(".zip")
    if archive.exists():
        files["original_source_zip"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    return files


def replay_intel(directory, both_unknown=False):
    """No agent research is executed. Only mocked native response processing runs."""
    original_hashes = fingerprints()
    sdk = Path(inspect.getfile(BedrockCompletion))
    sdk_hash = hashlib.sha256(sdk.read_bytes()).hexdigest()
    load = lambda n: json.loads((SAVED / n).read_text(encoding="utf-8"))
    original_financial = load("02_financial_research.json")
    inputs = load("execution_config.json")["research_inputs"]
    with (
        research_execution_scope(),
        patch.dict("os.environ", {"STOCK_PICKER_MINIMUM_SCORING_COVERAGE": "60"}),
    ):
        initialize_research_context(inputs)
        store = RunArtifacts(
            Path(directory),
            {
                "models": [
                    "OFFLINE mocked AWS Converse, installed DeepSeek Bedrock adapter"
                ],
                "execution": {"minimum_scoring_coverage": 60},
                "offline_fixture": True,
                "research_source": SAVED.name,
            },
            inputs,
        )
        clock = perf_counter()
        with (
            (store.path / "execution.log").open("a", encoding="utf-8") as log,
            redirect_stdout(log),
            redirect_stderr(log),
            validated_result_persistence(store.save),
            execution_activity(store.activity.notice),
        ):
            print(
                "OFFLINE FIXTURE: no AWS/LLM calls; no research repeated. Synthetic token usage in mocked AWS responses is not metered usage or cost."
            )
            store.activity.write(
                "OFFLINE native Bedrock replay; prior research loaded, no research agents run. Mocked judgments/narrative are fixtures, not investment advice."
            )
            records = load("collected_evidence.json")
            for r in sorted(records, key=lambda r: int(r["evidence_id"][1:])):
                assert (
                    record_collected_evidence([r], r["stage"])[0]["evidence_id"]
                    == r["evidence_id"]
                )
            research = []
            for stage, name, cls in [
                ("discovery", "01_discovery.json", DiscoveryContract),
                ("financial", "02_financial_research.json", FinancialContract),
                ("market", "03_market_intelligence.json", MarketContract),
                ("risk", "04_risk_analysis.json", RiskContract),
            ]:
                data = load(name)
                if stage == "financial":
                    for company in data["companies"]:
                        for key, reason in [
                            (
                                "F06",
                                "OFFLINE replay: cited $50.1 billion is 50,100 million, not the recorded 50,010 million; original value is not treated as verified.",
                            ),
                            (
                                "F07",
                                "OFFLINE replay: cited $54.0 billion includes short-term investments; cash and equivalents alone cannot be established.",
                            ),
                        ]:
                            company[key].update(
                                status="UNVERIFIED", value=None, reason=reason
                            )
                model = cls.model_validate(data)
                validate_research(model, stage)
                save_validated_result(
                    {
                        "discovery": "find_trending_companies",
                        "financial": "research_financials",
                        "market": "analyze_market",
                        "risk": "evaluate_risks",
                    }[stage],
                    model,
                )
                research.append(model)
            controlled = StockPickerInput.from_approved()
            risk_ids = next(
                p.evidence_ids
                for c in controlled.risk.companies
                for p in (c.R01, c.R07)
                if p.status == "AVAILABLE"
            )
            raw = {
                "companies": [
                    {
                        "ticker": "INTC",
                        "competitive_advantage": {
                            "status": "UNVERIFIED",
                            "value": 73.0,
                            "evidence_ids": [],
                            "reason": "OFFLINE fixture: competitive advantage is unverified in the approved Market parameters.",
                        },
                        "risk_profile": {
                            "status": "UNAVAILABLE" if both_unknown else "AVAILABLE",
                            "value": 88.0 if both_unknown else 45.0,
                            "evidence_ids": list(risk_ids),
                            "reason": "OFFLINE fixture: unavailable overall risk judgment."
                            if both_unknown
                            else "OFFLINE fixture: simulated risk judgment anchored to approved risk findings; not a live assessment.",
                        },
                    }
                ],
                "analysis": "OFFLINE fixture interpreting only the saved structured research; no new criteria or research.",
            }
            store.write_json(
                "qualitative_response_before.json",
                {
                    "fixture": True,
                    "note": "Simulates observed failure pattern; actual rejected native payload was not captured in full. Numerical fixture values are not original live values.",
                    "response": raw,
                },
            )
            store.write_json(
                "original_live_failure_context.json",
                {
                    "source_run": SAVED.name,
                    "failed_events": [
                        json.loads(line)
                        for line in (SAVED / "native_diagnostics.jsonl")
                        .read_text(encoding="utf-8")
                        .splitlines()
                        if json.loads(line)["type"] == "llm_call_failed"
                    ],
                    "original_schema": load("ranking_analysis_schema.json"),
                },
            )
            (store.path / "original_live_failure_traceback.log").write_text(
                (SAVED / "failure_traceback.log").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            store.write_json("collected_evidence.json", records)
            store.write_json(
                "original_financial_reference.json",
                {
                    "status": "Historical source, not replay scoring inputs",
                    "financial": original_financial,
                },
            )
            store.write_json(
                "financial_accuracy_observations.json",
                {
                    "original_preserved": True,
                    "F06": {
                        "original": 50010.0,
                        "source_equivalent_millions": 50100.0,
                        "replay_status": "UNVERIFIED",
                        "replay_value": None,
                    },
                    "F07": {
                        "original": 54000.0,
                        "issue": "Evidence includes short-term investments",
                        "replay_status": "UNVERIFIED",
                        "replay_value": None,
                    },
                },
            )
            for kind in EVENT_TYPES:
                crewai_event_bus.on(kind)(store.event)
            try:
                try:
                    native_response(
                        raw, OriginalRankingAnalysis, controlled.model_dump_json()
                    )
                except RuntimeError as exc:
                    original_error = str(exc)
                    store.write_json(
                        "original_failure_reproduction.json",
                        {
                            "fixture": True,
                            "native_method": "Installed BedrockCompletion.call -> _handle_converse -> response_model.model_validate",
                            "error": original_error,
                        },
                    )
                    (store.path / "original_failure_traceback.log").write_text(
                        traceback.format_exc(), encoding="utf-8"
                    )
                    print("Original failure reproduced:", original_error)
                else:
                    raise AssertionError(
                        "Control unexpectedly accepted the original inconsistency"
                    )
                parsed, request = native_response(
                    raw,
                    context="OFFLINE approved StockPickerInput: "
                    + controlled.model_dump_json(),
                )
                normalizations = []
                for old, new in zip(raw["companies"], parsed.companies):
                    for category in ("competitive_advantage", "risk_profile"):
                        before = old[category]
                        after = getattr(new, category)
                        if (
                            before["status"] != "AVAILABLE"
                            and before["value"] is not None
                        ):
                            assert (
                                after.value is None
                                and after.status == before["status"]
                                and after.reason == before["reason"]
                                and after.evidence_ids == before["evidence_ids"]
                            )
                            normalizations.append(
                                {
                                    "ticker": new.ticker,
                                    "category": category,
                                    "status": before["status"],
                                    "discarded_fixture_value": before["value"],
                                    "after": None,
                                    "metadata_preserved": True,
                                    "note": "Format cleanup; not research approval.",
                                }
                            )
                store.write_json("normalization_results.json", normalizations)
                store.write_json(
                    "qualitative_response_after.json", parsed.model_dump(mode="json")
                )
                store.write_json(
                    "mocked_bedrock_request.json", {"fixture": True, "request": request}
                )
                print(
                    "Native response accepted before the application guardrail; unknown score normalized to null."
                )
                passed, feedback = stock_ranking_guardrail(
                    TaskOutput(
                        description="OFFLINE native Intel replay",
                        agent="stock_picker",
                        raw=parsed.model_dump_json(),
                        pydantic=parsed,
                    )
                )
                assert passed, str(feedback)
                from projects.stock_picker.runtime_context import publish_task_result
                publish_task_result("rank_companies", feedback.pydantic)
                ranking = get_validated_result("rank_companies")
                narrative = ReportNarrative(
                    executive_summary="OFFLINE Intel replay, using saved research and simulated narrative.",
                    industry_outlook="Saved industry outlook remains unavailable; no new research.",
                    financial_analysis="Debt and cash were marked UNVERIFIED in a replay copy. Only the other available financial parameters may enter quantitative formulas.",
                    market_analysis="Saved market findings retained; competitive advantage remains UNVERIFIED with no score.",
                    risk_analysis="Risk assessment is an explicitly simulated offline fixture tied to approved evidence.",
                    expert_conclusion="This is a verification artifact, not a live investment recommendation. Report uncertainty and respect coverage groups; unscorable outcomes remain valid.",
                    evidence_ids=[],
                )
                parsed_narrative, _ = native_response(
                    narrative.model_dump(mode="json"),
                    ReportNarrative,
                    controlled.model_dump_json(),
                )
                passed, feedback = final_report_guardrail(
                    TaskOutput(
                        description="OFFLINE native narrative replay",
                        agent="stock_picker",
                        raw=parsed_narrative.model_dump_json(),
                        pydantic=parsed_narrative,
                    )
                )
                assert passed, str(feedback)
                from projects.stock_picker.runtime_context import publish_task_result
                publish_task_result("generate_final_report", feedback.pydantic)
                report = get_validated_result("generate_final_report")
                assert report.ranking.model_dump() == ranking.model_dump()
                assert (
                    report.research.financial.companies[0].F06.value is None
                    and report.research.financial.companies[0].F07.value is None
                )
                assert (
                    ranking.company_assessments[0].scores["competitive_advantage"]
                    is None
                )
                results = {
                    "offline_fixture": True,
                    "actual_aws_calls": 0,
                    "actual_llm_calls": 0,
                    "mocked_converse_calls": 3,
                    "research_repeated": False,
                    "original_failure_reproduced": True,
                    "native_pydantic_accepted_after_normalization": True,
                    "scoring_reached": True,
                    "ranking_approved": True,
                    "final_report_approved": True,
                    "unknown_qualitative_score": None,
                    "coverage": ranking.company_assessments[0].coverage,
                    "weighted_score": ranking.company_assessments[0].weighted_score,
                    "scorable_companies": len(ranking.companies),
                    "sdk_files_unchanged": hashlib.sha256(sdk.read_bytes()).hexdigest()
                    == sdk_hash,
                    "source_artifacts_unchanged": fingerprints() == original_hashes,
                }
                assert (
                    results["source_artifacts_unchanged"]
                    and results["sdk_files_unchanged"]
                )
                store.write_json("validation_results.json", results)
                store.write_json("source_fingerprints.json", original_hashes)
            finally:
                crewai_event_bus.flush()
                for kind in EVENT_TYPES:
                    crewai_event_bus.off(kind, store.event)
            store.outcome = "succeeded"
            store.summary(None)
            store.activity.finish("succeeded", store.approved, None)
            store.activity.write(
                f"OFFLINE replay completed in {perf_counter() - clock:.3f} seconds; no live research or metered token usage."
            )
        return store.path, results


class TestIntelNativeReplay(unittest.TestCase):
    @unittest.skipUnless(
        SAVED.exists(), "Owner saved live artifacts are intentionally not committed"
    )
    def test_native_replay_reaches_scoring_and_report_with_corrected_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            run, result = replay_intel(directory)
            self.assertTrue(result["source_artifacts_unchanged"])
            self.assertTrue(result["sdk_files_unchanged"])
            self.assertEqual(result["coverage"], 65)
            self.assertEqual(result["scorable_companies"], 1)
            self.assertIn(
                "DISCARDED numeric value 73.0",
                (run / "activity.log").read_text(encoding="utf-8"),
            )
            self.assertTrue((run / "06_final_report.md").exists())

    @unittest.skipUnless(
        SAVED.exists(), "Owner saved live artifacts are intentionally not committed"
    )
    def test_all_unscorable_still_produces_final_report(self):
        with tempfile.TemporaryDirectory() as directory:
            run, result = replay_intel(directory, both_unknown=True)
            self.assertEqual(result["coverage"], 55)
            self.assertEqual(result["scorable_companies"], 0)
            self.assertTrue(result["final_report_approved"])
            self.assertTrue((run / "06_final_report.md").exists())
