"""Native Bedrock validation regressions; only the AWS transport is mocked."""

import unittest
from copy import deepcopy

from pydantic import StrictFloat, ValidationError
from qualitative_native_fixtures import OriginalRankingAnalysis, native_response

from projects.stock_picker.models.common import ResearchParameter
from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.runtime_context import execution_activity


def payload():
    return {
        "companies": [
            {
                "ticker": "INTC",
                "competitive_advantage": {
                    "status": "UNVERIFIED",
                    "value": 73.0,
                    "evidence_ids": [],
                    "reason": "OFFLINE fixture: advantage is not verified.",
                },
                "risk_profile": {
                    "status": "AVAILABLE",
                    "value": 45.0,
                    "evidence_ids": ["E001"],
                    "reason": "OFFLINE fixture: supported example judgment.",
                },
            }
        ],
        "analysis": "OFFLINE fixture, not an investment assessment.",
    }


class TestQualitativeNative(unittest.TestCase):
    def test_original_failure_occurs_in_installed_bedrock_processing(self):
        with self.assertRaisesRegex(
            RuntimeError, "UNAVAILABLE/UNVERIFIED needs null"
        ) as error:
            native_response(payload(), OriginalRankingAnalysis)
        # Full original stack is preserved by the physical replay helper.
        self.assertIn("structured_output", str(error.exception))

    def test_numeric_unknowns_are_null_before_native_validation_and_logged_once(self):
        for status in ("UNAVAILABLE", "UNVERIFIED"):
            for value in (73.0, 0, -25, 150):
                with self.subTest(status=status, value=value):
                    raw = payload()
                    raw["companies"][0]["competitive_advantage"].update(
                        status=status, value=value, evidence_ids=["E001"]
                    )
                    before = deepcopy(raw)
                    events = []
                    with execution_activity(
                        lambda kind, events=events, **data: events.append((kind, data))
                    ):
                        result, _ = native_response(raw)
                    p = result.companies[0].competitive_advantage
                    self.assertIsNone(p.value)
                    self.assertEqual(p.status, status)
                    self.assertEqual(
                        p.reason,
                        before["companies"][0]["competitive_advantage"]["reason"],
                    )
                    self.assertEqual(p.evidence_ids, ["E001"])
                    self.assertEqual(raw, before)
                    self.assertEqual(len(events), 1)
                    self.assertEqual(events[0][0], "qualitative_normalization")
                    self.assertEqual(events[0][1]["discarded"], value)

    def test_null_unknowns_and_valid_available_judgments_remain_unchanged(self):
        for status in ("UNAVAILABLE", "UNVERIFIED"):
            with self.subTest(status=status):
                raw = payload()
                raw["companies"][0]["competitive_advantage"].update(
                    status=status, value=None
                )
                events = []
                with execution_activity(
                    lambda kind, events=events, **data: events.append(kind)
                ):
                    result, _ = native_response(raw)
                self.assertEqual(result.model_dump(), raw)
                self.assertEqual(events, [])
        raw["companies"][0]["competitive_advantage"] = deepcopy(
            raw["companies"][0]["risk_profile"]
        )
        result, _ = native_response(raw)
        self.assertEqual(result.model_dump(), raw)

    def test_invalid_available_is_not_normalized(self):
        for value in (-1, 101, None, "45", True, float("nan"), float("inf")):
            with self.subTest(value=value):
                raw = payload()
                raw["companies"][0]["competitive_advantage"] = {
                    "status": "AVAILABLE",
                    "value": value,
                    "evidence_ids": ["E001"],
                    "reason": "OFFLINE fixture",
                }
                events = []
                with execution_activity(
                    lambda kind, events=events, **data: events.append(kind)
                ):
                    result, _ = native_response(raw)
                judgment = result.companies[0].competitive_advantage
                self.assertEqual(judgment.status, "UNVERIFIED")
                self.assertIsNone(judgment.value)
        raw = payload()
        raw["companies"][0]["risk_profile"]["evidence_ids"] = []
        result, _ = native_response(raw)
        self.assertIsNone(result.companies[0].risk_profile.value)

    def test_bad_shape_and_missing_reason_remain_rejected(self):
        for modification in (
            {"extra": 1},
            {"value": "73"},
            {"value": True},
            {"reason": None},
            {"reason": " "},
        ):
            with self.subTest(modification=modification):
                raw = payload()
                raw["companies"][0]["competitive_advantage"].update(modification)
                if "extra" in modification:
                    with self.assertRaises(RuntimeError):
                        native_response(raw)
                else:
                    result, _ = native_response(raw)
                    self.assertIsNone(result.companies[0].competitive_advantage.value)
        raw = payload()
        raw["scores"] = {}
        with self.assertRaises(RuntimeError):
            native_response(raw)

    def test_global_research_contract_is_unchanged(self):
        raw = payload()["companies"][0]["competitive_advantage"]
        with self.assertRaises(ValidationError):
            ResearchParameter[StrictFloat].model_validate(raw)

    def test_unauthorized_ids_are_preserved_and_rejected_by_approval_guard(self):
        from contract_fixtures import seed_contracts
        from crewai.tasks.task_output import TaskOutput
        from test_hybrid_scoring import create_research

        from projects.stock_picker.guardrails.stock_ranking import (
            stock_ranking_guardrail,
        )
        from projects.stock_picker.runtime_context import (
            get_validated_result,
            research_execution_scope,
        )

        for status in ("AVAILABLE", "UNVERIFIED"):
            with self.subTest(status=status), research_execution_scope():
                judgments = seed_contracts(create_research())
                data = RankingAnalysis(
                    companies=judgments, analysis="OFFLINE fixture"
                ).model_dump()
                field = data["companies"][0]["competitive_advantage"]
                field.update(status=status, value=73.0, evidence_ids=["E999999"])
                result, _ = native_response(data)
                self.assertEqual(
                    result.companies[0].competitive_advantage.evidence_ids, ["E999999"]
                )
                passed, feedback = stock_ranking_guardrail(
                    TaskOutput(
                        description="Offline unauthorized citation",
                        agent="offline",
                        raw=result.model_dump_json(),
                        pydantic=result,
                    )
                )
                self.assertFalse(passed)
                self.assertIn("unauthorized", feedback.lower())
                with self.assertRaises(RuntimeError):
                    get_validated_result("rank_companies")
