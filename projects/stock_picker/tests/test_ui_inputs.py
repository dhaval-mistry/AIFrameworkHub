"""Offline tests for the setup-form checks; no Gradio, AWS or LLM involved."""

import os
import unittest
from unittest.mock import patch

from projects.stock_picker.ui.inputs import (
    INDUSTRIES,
    InputError,
    form_defaults,
    prepare_inputs,
)

VALID = ("Semiconductors", 1, 90, "Moderate", "Medium")


def _without_env(*names):
    """Remove settings from the environment so the local .env cannot leak in."""
    return patch.dict(
        os.environ, {k: v for k, v in os.environ.items() if k not in names}, clear=True
    )


class PrepareInputsTest(unittest.TestCase):
    def test_valid_inputs_match_the_service_contract(self):
        self.assertEqual(
            prepare_inputs(*VALID),
            {
                "industry": "Semiconductors",
                "company_count": 1,
                "news_days": 90,
                "risk_tolerance": "Moderate",
                "investment_horizon": "Medium",
            },
        )

    def test_current_date_is_never_sent(self):
        # The service always sets the research date itself.
        self.assertNotIn("current_date", prepare_inputs(*VALID))

    def test_whole_floats_from_gradio_become_strict_integers(self):
        inputs = prepare_inputs("Semiconductors", 2.0, 90.0, "High", "Long")
        self.assertEqual((inputs["company_count"], inputs["news_days"]), (2, 90))
        self.assertIs(type(inputs["company_count"]), int)
        self.assertIs(type(inputs["news_days"]), int)

    def test_every_listed_industry_is_accepted(self):
        for industry in INDUSTRIES:
            with self.subTest(industry):
                self.assertEqual(
                    prepare_inputs(industry, 1, 90, "Low", "Short")["industry"],
                    industry,
                )

    def test_unlisted_industries_are_rejected(self):
        # The backend would accept any name; the form keeps to its own list.
        for industry in ("Crypto", "semiconductors", " Semiconductors", ""):
            with (
                self.subTest(industry),
                self.assertRaisesRegex(InputError, "from the list"),
            ):
                prepare_inputs(industry, 1, 90, "Moderate", "Medium")

    def test_problems_are_rejected_with_a_plain_message(self):
        cases = {
            "blank industry": ("   ", 1, 90, "Moderate", "Medium"),
            "missing industry": (None, 1, 90, "Moderate", "Medium"),
            "zero companies": ("Semiconductors", 0, 90, "Moderate", "Medium"),
            "three companies (UI limit)": (
                "Semiconductors",
                3,
                90,
                "Moderate",
                "Medium",
            ),
            "fractional companies": ("Semiconductors", 1.5, 90, "Moderate", "Medium"),
            "missing companies": ("Semiconductors", None, 90, "Moderate", "Medium"),
            "boolean companies": ("Semiconductors", True, 90, "Moderate", "Medium"),
            "zero news days": ("Semiconductors", 1, 0, "Moderate", "Medium"),
            "negative news days": ("Semiconductors", 1, -5, "Moderate", "Medium"),
            "fractional news days": ("Semiconductors", 1, 30.5, "Moderate", "Medium"),
            "missing news days": ("Semiconductors", 1, None, "Moderate", "Medium"),
            "unknown risk": ("Semiconductors", 1, 90, "Extreme", "Medium"),
            "missing risk": ("Semiconductors", 1, 90, None, "Medium"),
            "unknown horizon": ("Semiconductors", 1, 90, "Moderate", "Forever"),
        }
        for name, values in cases.items():
            with self.subTest(name), self.assertRaises(InputError) as caught:
                prepare_inputs(*values)
            message = str(caught.exception)
            self.assertTrue(message.endswith("."), message)
            # Messages are for visitors: no Pydantic or field-path wording.
            self.assertNotIn("validation", message.lower())
            self.assertNotIn("company_count", message)

    def test_fractions_are_reported_not_rounded(self):
        with self.assertRaisesRegex(InputError, "whole number"):
            prepare_inputs("Semiconductors", 1.5, 90, "Moderate", "Medium")
        with self.assertRaisesRegex(InputError, "whole number"):
            prepare_inputs("Semiconductors", 1, 89.9, "Moderate", "Medium")


class FormDefaultsTest(unittest.TestCase):
    def test_defaults_without_local_settings(self):
        with _without_env("STOCK_PICKER_COMPANY_COUNT", "STOCK_PICKER_NEWS_DAYS"):
            self.assertEqual(
                form_defaults(),
                {
                    "industry": "Semiconductors",
                    "company_count": 1,
                    "news_days": 90,
                    "risk_tolerance": "Moderate",
                    "investment_horizon": "Medium",
                },
            )

    def test_counts_follow_settings_but_respect_the_ui_limit(self):
        with patch.dict(
            os.environ,
            {"STOCK_PICKER_COMPANY_COUNT": "5", "STOCK_PICKER_NEWS_DAYS": "14"},
        ):
            defaults = form_defaults()
        self.assertEqual((defaults["company_count"], defaults["news_days"]), (2, 14))


if __name__ == "__main__":
    unittest.main()
