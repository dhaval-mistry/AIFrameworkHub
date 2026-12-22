"""Publication/calendar boundary checks using synthetic evidence only."""

import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

from contract_fixtures import migrate
from crewai.tasks.task_output import TaskOutput
from fixture_builders import create_company, create_financials, create_result
from pydantic import ValidationError

from projects.stock_picker.guardrails.company_discovery import (
    company_discovery_guardrail,
)
from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.financial import CompanyFinancials
from projects.stock_picker.runtime_context import (
    initialize_research_context,
    research_execution_scope,
)
from shared.dates import publication_date, research_timezone, research_today


class TestResearchDates(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"RESEARCH_TIMEZONE": "America/Los_Angeles"})
        )

    def test_publication_boundaries_offsets_and_dst(self):
        for value, expected in (
            ("2026-12-09T00:27:00+00:00", date(2026, 12, 8)),
            ("2026-12-09T00:00:00+00:00", date(2026, 12, 8)),
            ("2026-12-09T07:59:59Z", date(2026, 12, 8)),
            ("2026-12-09T08:00:00Z", date(2026, 12, 9)),
            ("2026-07-09T06:59:59Z", date(2026, 7, 8)),
            ("2026-07-09T07:00:00Z", date(2026, 7, 9)),
            ("2026-12-09T09:00:00+09:00", date(2026, 12, 8)),
            ("2026-12-09", date(2026, 12, 9)),
            (date(2026, 12, 9), date(2026, 12, 9)),
        ):
            with self.subTest(value=value):
                self.assertEqual(publication_date(value), expected)
        with patch.dict(os.environ, {"RESEARCH_TIMEZONE": "Asia/Tokyo"}):
            self.assertEqual(
                publication_date("2026-12-08T16:00:00Z"), date(2026, 12, 9)
            )

    def test_runtime_clock_uses_configured_zone_and_bad_configuration_fails(self):
        instant = datetime.fromisoformat("2026-12-09T00:27:00+00:00")
        with patch("shared.dates.datetime", wraps=datetime) as clock:
            clock.now.side_effect = lambda zone: instant.astimezone(zone)
            self.assertEqual(research_today(), date(2026, 12, 8))
            self.assertEqual(clock.now.call_args.args[0].key, "America/Los_Angeles")
            with patch.dict(os.environ, {"RESEARCH_TIMEZONE": "UTC"}):
                self.assertEqual(research_today(), date(2026, 12, 9))
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(research_timezone().key, "America/Los_Angeles")
        with (
            patch.dict(os.environ, {"RESEARCH_TIMEZONE": "Invalid/Zone"}),
            self.assertRaisesRegex(ValueError, "IANA timezone"),
        ):
            research_today()

    def test_source_timestamp_is_preserved_and_ambiguous_values_rejected(self):
        payload = create_company().sources[0].model_dump(mode="json")
        payload.update(
            published_timestamp="2026-12-09T00:27:00+00:00", published_date="2026-12-09"
        )
        source = ResearchSource.model_validate(payload)
        self.assertEqual(source.published_date, date(2026, 12, 8))
        self.assertEqual(
            source.published_timestamp.isoformat(), payload["published_timestamp"]
        )
        self.assertEqual(
            ResearchSource.model_validate_json(source.model_dump_json()), source
        )
        payload.pop("published_timestamp")
        payload["published_date"] = "2026-12-09T00:00:00Z"
        self.assertIsNotNone(ResearchSource.model_validate(payload).published_timestamp)
        for value in ("2026-12-09T00:00:00", "invalid", 123):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ResearchSource.model_validate({**payload, "published_date": value})

    def test_discovery_guardrail_accepts_local_day_but_rejects_true_future(self):
        with research_execution_scope():
            initialize_research_context(
                {
                    "industry": "Technology",
                    "current_date": "2026-12-08",
                    "company_count": 2,
                    "news_days": 90,
                    "risk_tolerance": "Moderate",
                    "investment_horizon": "Long",
                }
            )
            for n, (value, expected) in enumerate((
                ("2026-12-09T00:27:00+00:00", True),
                ("2026-12-09T00:00:00+00:00", True),
                ("2026-12-09T08:00:00Z", False),
                ("2026-12-09", False),
            )):
                payload = create_result([create_company()]).model_dump(mode="json")
                payload["research_date"] = "2026-12-08"
                source = payload["companies"][0]["sources"][0]
                source["published_date"] = value
                # Evidence records are de-duplicated by URL, so isolate cases.
                source["url"] = f"https://example.com/company/{n}"
                # The collected record keeps the provider's instant; the
                # guardrail converts it to the research-timezone calendar day.
                contract = migrate("discovery", payload)
                output = TaskOutput(
                    description="Synthetic discovery",
                    agent="finder",
                    raw=contract.model_dump_json(),
                )
                with self.subTest(value=value):
                    passed, feedback = company_discovery_guardrail(output)
                    self.assertEqual(passed, expected, feedback)
                    if not expected:
                        self.assertIn("future-dated source", feedback)

    def test_financial_publication_instant_uses_same_calendar(self):
        payload = create_financials("AAA").model_dump(mode="json")
        payload["publication_date"] = "2026-12-09T00:27:00Z"
        financials = CompanyFinancials.model_validate(payload)
        self.assertEqual(financials.publication_date, date(2026, 12, 8))
        self.assertEqual(
            financials.period_end_date, date.fromisoformat(payload["period_end_date"])
        )
