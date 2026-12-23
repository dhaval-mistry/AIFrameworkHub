"""Closed parameters, unknown outcomes and evidence/period boundary checks."""

import unittest
from datetime import timedelta

from contract_fixtures import parameter, seed_contracts
from pydantic import ValidationError
from test_hybrid_scoring import create_research

from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import research_execution_scope
from projects.stock_picker.services.research_contracts import validate_research


class TestResearchContracts(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        seed_contracts(create_research())
        self.inputs = StockPickerInput.from_approved()

    def test_complete_contracts_have_exact_parameters_and_forbid_extras(self):
        for stage, prefix, count in [
            ("discovery", "D", 6),
            ("financial", "F", 11),
            ("market", "M", 7),
            ("risk", "R", 7),
        ]:
            model = getattr(self.inputs, stage)
            self.assertEqual(
                len(
                    [
                        k
                        for k in type(model.companies[0]).model_fields
                        if k.startswith(prefix)
                    ]
                ),
                count,
            )
            self.assertIs(validate_research(model, stage), model)
            raw = model.model_dump(mode="json")
            raw["companies"][0]["undefined_parameter"] = 123
            with self.assertRaises(ValidationError):
                type(model).model_validate(raw)
            raw = model.model_dump(mode="json")
            del raw["companies"][0][prefix + "01"]
            if stage == "discovery":
                with self.assertRaises(ValidationError):
                    type(model).model_validate(raw)
            else:
                recovered = type(model).model_validate(raw)
                self.assertEqual(
                    getattr(recovered.companies[0], prefix + "01").status, "UNVERIFIED"
                )

    def test_unrelated_collected_source_does_not_prove_identity(self):
        from projects.stock_picker.runtime_context import record_collected_evidence

        record = record_collected_evidence(
            [{"url": "https://example.com/unrelated", "text": "An unrelated listing"}],
            "discovery",
        )[0]
        model = self.inputs.discovery.model_copy(deep=True)
        model.companies[0].D02.evidence_ids = [record["evidence_id"]]
        with self.assertRaisesRegex(ValueError, "identity"):
            validate_research(model, "discovery")

    def test_discovery_confirms_only_the_requested_ticker_and_its_industry(self):
        approved = self.inputs.discovery
        # D05 (description) and D06 (relevance) are optional for a chosen ticker.
        model = approved.model_copy(deep=True)
        for company in model.companies:
            company.D05 = type(company.D05)(
                status="UNVERIFIED", value=None, evidence_ids=[], reason="OFFLINE"
            )
            company.D06 = type(company.D06)(
                status="UNVERIFIED", value=None, evidence_ids=[], reason="OFFLINE"
            )
        self.assertIs(validate_research(model, "discovery"), model)
        # D04 stays required: the run's industry comes from evidence.
        model = approved.model_copy(deep=True)
        model.companies[0].D04 = type(model.companies[0].D04)(
            status="UNVERIFIED", value=None, evidence_ids=[], reason="OFFLINE"
        )
        with self.assertRaisesRegex(ValueError, "missing for D04"):
            validate_research(model, "discovery")
        # Discovery never substitutes a company the user did not ask for.
        model = approved.model_copy(deep=True)
        model.companies[0].D02.value = "ZZZ"
        with self.assertRaisesRegex(ValueError, "Unrequested ticker"):
            validate_research(model, "discovery")
        # The envelope names the industry found in evidence, not a guess.
        model = approved.model_copy(deep=True)
        model.industry = "Something Else"
        with self.assertRaisesRegex(ValueError, "repeat .* D04"):
            validate_research(model, "discovery")
        # Later stages repeat the approved Discovery industry.
        model = self.inputs.market.model_copy(deep=True)
        model.industry = "Something Else"
        with self.assertRaisesRegex(ValueError, "approved Discovery"):
            validate_research(model, "market")

    def test_null_unknown_requires_reason_and_available_requires_evidence(self):
        cls = type(self.inputs.market.companies[0].M01)
        for status in ("UNAVAILABLE", "UNVERIFIED"):
            self.assertEqual(
                cls.model_validate(parameter(None, [], "Explicitly unknown")).value,
                None,
            )
            with self.assertRaises(ValidationError):
                cls.model_validate(
                    {
                        "status": status,
                        "value": "invented",
                        "reason": "Not known",
                        "evidence_ids": [],
                    }
                )
            with self.assertRaises(ValidationError):
                cls.model_validate(
                    {"status": status, "value": None, "reason": " ", "evidence_ids": []}
                )
        with self.assertRaises(ValidationError):
            cls.model_validate(parameter("Claim", []))

    def test_financial_publication_timestamp_reuses_research_timezone(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"RESEARCH_TIMEZONE": "America/Los_Angeles"}):
            raw = self.inputs.financial.model_dump()
            raw["companies"][0]["F01"]["publication_date"] = "2026-10-21T00:30:00+00:00"
            result = type(self.inputs.financial).model_validate(raw)
            self.assertEqual(
                result.companies[0].F01.publication_date.isoformat(), "2026-10-20"
            )
            raw["companies"][0]["F01"]["publication_date"] = "2026-10-21"
            result = type(self.inputs.financial).model_validate(raw)
            self.assertEqual(
                result.companies[0].F01.publication_date.isoformat(), "2026-10-21"
            )

    def test_older_latest_financial_report_remains_available(self):
        # No age limit applies to Financial evidence: a ~300-day-old latest
        # report stays AVAILABLE; only future-dated periods are rejected.
        model = self.inputs.financial.model_copy(deep=True)
        shift = timedelta(days=300)
        for company in model.companies:
            for i in range(1, 12):
                p = getattr(company, f"F{i:02}")
                if p.status == "AVAILABLE":
                    p.publication_date -= shift
                    p.period_end -= shift
                    if p.period_start:
                        p.period_start -= shift
        validate_research(model, "financial")
        self.assertEqual(
            model.companies[0].F01.publication_date,
            self.inputs.financial.companies[0].F01.publication_date - shift,
        )
        self.assertEqual(model.companies[0].F01.status, "AVAILABLE")

    def test_numeric_types_and_periods_are_strict(self):
        model = self.inputs.financial
        for value in (True, "123", float("nan"), float("inf")):
            raw = model.model_dump()
            raw["companies"][0]["F01"]["value"] = value
            recovered = type(model).model_validate(raw)
            self.assertIsNone(recovered.companies[0].F01.value)
            self.assertEqual(recovered.companies[0].F01.status, "UNVERIFIED")
        for field, value in [
            ("period_end", model.companies[0].F01.period_end - timedelta(days=1)),
            ("basis", "non-GAAP"),
            ("unit", "per_share"),
        ]:
            raw = model.model_dump()
            raw["companies"][0]["F03"][field] = value
            recovered = type(model).model_validate(raw)
            self.assertIsNone(recovered.companies[0].F03.value)
        raw = model.model_dump()
        raw["companies"][0]["F08"]["measure"] = "operating_cash_flow"
        recovered = type(model).model_validate(raw)
        self.assertIn("free cash flow", recovered.companies[0].F08.reason)

    def test_actuals_cannot_be_reclassified_as_forecasts(self):
        model = self.inputs.financial
        raw = model.model_dump()
        for field in ("F02", "F03", "F04", "F05", "F08", "F09"):
            raw["companies"][0][field].update(
                status="UNAVAILABLE", value=None, reason="No actuals", evidence_ids=[]
            )
        raw["companies"][0]["F01"]["period_type"] = "forecast"
        recovered = type(model).model_validate(raw)
        self.assertIn("Reported actuals", recovered.companies[0].F01.reason)

    def test_invented_and_other_stage_ids_cannot_bypass_visibility(self):
        for ids in (["E99999"], self.inputs.risk.companies[0].R01.evidence_ids):
            model = self.inputs.financial.model_copy(deep=True)
            model.companies[0].F01.evidence_ids = ids
            with self.assertRaises(ValueError):
                validate_research(model, "financial")

    def test_missing_or_unexpected_companies_date_and_industry(self):
        for change in ("missing", "duplicate", "unexpected", "date", "industry"):
            model = self.inputs.financial.model_copy(deep=True)
            if change == "missing":
                model.companies.pop()
            elif change == "duplicate":
                model.companies[1] = model.companies[0]
            elif change == "unexpected":
                model.companies[0].ticker = "FAKE"
            elif change == "date":
                model.research_date -= timedelta(days=1)
            else:
                model.industry = "Other"
            with self.assertRaises(ValueError):
                validate_research(model, "financial")

    def test_unknown_risk_is_distinct_from_completed_no_risks(self):
        model = self.inputs.risk.model_copy(deep=True)
        field = model.companies[0].R01
        field.value = []
        validate_research(model, "risk")
        raw = model.model_dump()
        raw["companies"][0]["R01"] = parameter(None, [], "No research available")
        unknown = type(model).model_validate(raw)
        self.assertEqual(unknown.companies[0].R01.status, "UNAVAILABLE")
        validate_research(unknown, "risk")

    def test_event_window_and_unknown_event_date(self):
        model = self.inputs.market.model_copy(deep=True)
        event = model.companies[0].M02.value[0]
        event.event_date = model.research_date - timedelta(days=model.news_days)
        validate_research(model, "market")
        for date in (
            model.research_date + timedelta(days=1),
            event.event_date - timedelta(days=1),
        ):
            event.event_date = date
            with self.assertRaises(ValueError):
                validate_research(model, "market")
        event.event_date = None
        event.date_reason = None
        with self.assertRaises(ValueError):
            validate_research(model, "market")
        event.date_reason = "Source does not state the actual event date"
        validate_research(model, "market")

    def test_unknown_parameters_do_not_make_research_invalid(self):
        model = self.inputs.financial.model_copy(deep=True)
        for company in model.companies:
            for key in (f"F{i:02}" for i in range(1, 12)):
                p = getattr(company, key)
                p.status = "UNAVAILABLE"
                p.value = None
                p.reason = "No reliable evidence"
                p.evidence_ids = []
        model = type(model).model_validate(model.model_dump())
        validate_research(model, "financial")
        from crewai.tasks.task_output import TaskOutput

        from projects.stock_picker.guardrails.financial_research import (
            financial_research_guardrail as contract_guardrail,
        )

        self.assertTrue(
            contract_guardrail(
                TaskOutput(
                    description="Unknown valid fixture",
                    agent="financial",
                    raw=model.model_dump_json(),
                )
            )[0]
        )
