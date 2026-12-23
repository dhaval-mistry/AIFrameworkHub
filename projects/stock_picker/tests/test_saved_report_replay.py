"""Replay the saved NVIDIA failure without trusting its inconsistent financials.

The 2026-12-12 live report dropped required limitations. The fixture is a
trimmed, sanitized copy of that run (see ``fixtures/nvidia_report_limitations``).
"""

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from contract_fixtures import judgments, migrate, saved_inputs

from projects.stock_picker.models.ranking import (
    CompanyQualitativeAssessment,
    RankingAnalysis,
)
from projects.stock_picker.models.report import ReportNarrative
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import (
    emit_activity,
    execution_activity,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    save_validated_result,
    validated_result_persistence,
)
from projects.stock_picker.services.artifacts import RunArtifacts
from projects.stock_picker.services.contract_scoring import score_research
from projects.stock_picker.services.research_contracts import validate_research

SAVED = Path(__file__).parent / "fixtures" / "nvidia_report_limitations"
SOURCE_RUN = "20261212T181122059266Z_a9e37f978e12"


def missing_limitations(actual, expected):
    """Required caveats absent from ``actual``, ignoring case and whitespace."""

    def text(value):
        return " ".join(value.split()).casefold()

    return sorted(
        {text(x) for x in expected if x.strip()} - {text(x) for x in actual if x.strip()}
    )


def replay_saved(directory):
    load = lambda name: json.loads((SAVED / name).read_text(encoding="utf-8"))
    original = load("05_ranking.json")
    caveats = list(
        dict.fromkeys(
            [
                *original["limitations"],
                *[v for c in original["companies"] for v in c["limitations"]],
            ]
        )
    )
    last = load("rejected_final_report.json")
    before = json.loads(last["output"])
    # The historical LLM report really did omit required caveats.
    assert missing_limitations(before["research_limitations"], caveats)
    inputs = saved_inputs(SAVED)
    with research_execution_scope():
        initialize_research_context(inputs)
        store = RunArtifacts(
            Path(directory),
            {
                "models": ["OFFLINE historical replay; no LLM"],
                "execution": {},
                "fixture": True,
            },
            inputs,
        )
        with (
            (store.path / "execution.log").open("a", encoding="utf-8") as stream,
            redirect_stdout(stream),
            redirect_stderr(stream),
            validated_result_persistence(store.save),
            execution_activity(store.activity.notice),
        ):
            print(
                "OFFLINE saved NVIDIA replay. No AWS/LLM calls. Unsupported financial claims become UNVERIFIED."
            )
            records = load("collected_evidence.json")
            ids = {stage: {} for stage in ("discovery", "financial", "market", "risk")}
            for record in sorted(records, key=lambda x: int(x["evidence_id"][1:])):
                registered = record_collected_evidence([record], record["stage"])[0]
                ids[record["stage"]][record["url"]] = registered["evidence_id"]
            research = []
            for stage, name in [
                ("discovery", "01_discovery.json"),
                ("financial", "02_financial_research.json"),
                ("market", "03_market_intelligence.json"),
                ("risk", "04_risk_analysis.json"),
            ]:
                result = migrate(
                    stage,
                    load(name),
                    {**ids["discovery"], **ids[stage]},
                    unverified=stage == "financial",
                )
                validate_research(result, stage)
                save_validated_result(
                    {
                        "discovery": "find_trending_companies",
                        "financial": "research_financials",
                        "market": "analyze_market",
                        "risk": "evaluate_risks",
                    }[stage],
                    result,
                )
                research.append(result)
            controlled = StockPickerInput.from_approved()
            old = [
                CompanyQualitativeAssessment.model_validate(c["qualitative_assessment"])
                for c in original["companies"]
            ]
            analysis = RankingAnalysis(
                companies=judgments(old, research[2], research[3]),
                analysis="OFFLINE: historical qualitative assessments retained; financial reliability insufficient.",
            )
            emit_activity("scoring")
            ranking = score_research(controlled, analysis)
            # Retain historical approved caveats in the current Python-owned
            # company details; this migration never copies historical numbers.
            ranking.company_assessments[0].limitations.extend(caveats)
            save_validated_result("hybrid_scoring", ranking)
            save_validated_result("rank_companies", ranking)
            narrative = ReportNarrative(
                executive_summary="OFFLINE NVIDIA historical replay: no reliable financial score.",
                industry_outlook="Historical approved market research retained; no new facts collected.",
                financial_analysis="All eleven financial fields are UNVERIFIED because the original research mixes periods, derives unsupported values and mislabels operating cash flow.",
                market_analysis="Historical market findings retained in approved structured research.",
                risk_analysis="Historical risk findings retained; unknown financials are not proof of high risk.",
                expert_conclusion="No company is reliably scorable. This research report preserves uncertainty without inventing financial values.",
                evidence_ids=[],
            )
            from crewai.tasks.task_output import TaskOutput

            from projects.stock_picker.guardrails.final_report import (
                final_report_guardrail,
            )
            from projects.stock_picker.runtime_context import get_validated_result

            passed, feedback = final_report_guardrail(
                TaskOutput(
                    description="OFFLINE saved failure replay",
                    agent="offline narrative",
                    raw=narrative.model_dump_json(),
                )
            )
            assert passed, str(feedback)
            from projects.stock_picker.runtime_context import publish_task_result
            publish_task_result("generate_final_report", feedback.pydantic)
            report = get_validated_result("generate_final_report")
            # The Python-assembled report now preserves every caveat.
            assert not missing_limitations(report.research_limitations, caveats)
            assert all(
                getattr(research[1].companies[0], f"F{i:02}").value is None
                for i in range(1, 12)
            )
            result = {
                "offline_fixture": True,
                "model_calls": 0,
                "aws_calls": 0,
                "original_required_unique_limitations": len(
                    {" ".join(x.split()).casefold() for x in caveats}
                ),
                "historical_failure_reproduced": True,
                "python_report_preserves_all_required_limitations": True,
                "unsupported_financial_values_used": False,
                "scorable_companies": len(ranking.companies),
            }
            store.write_json(
                "historical_report_failure.json",
                {
                    "source_run": SOURCE_RUN,
                    "status": "HISTORICAL REJECTED OUTPUT; not current approved research",
                    "required_limitations": caveats,
                    "unapproved_report": before,
                    "original_guardrail_error": last["guardrail_error"],
                    "reproduced_missing_limitations": missing_limitations(
                        before["research_limitations"], caveats
                    ),
                },
            )
            store.write_json("replay_results.json", result)
            store.outcome = "succeeded"
            store.summary(None)
            store.activity.finish("succeeded", store.approved, None)
        return store.path, result


class TestSavedReportReplay(unittest.TestCase):
    def test_saved_45_limitations_failure_fixed_without_model_call(self):
        with tempfile.TemporaryDirectory() as directory:
            run, result = replay_saved(directory)
            self.assertEqual(result["original_required_unique_limitations"], 45)
            self.assertEqual(result["scorable_companies"], 0)
            self.assertTrue((run / "06_final_report.md").exists())
