"""Offline tests for the setup-form checks; no Gradio, AWS or LLM involved."""

import os
import unittest
from unittest.mock import patch

from projects.stock_picker.ui.inputs import (
    InputError,
    form_defaults,
    prepare_inputs,
)

VALID = ("NVDA", 90, "Moderate", "Medium")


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
                "ticker": "NVDA",
                "news_days": 90,
                "risk_tolerance": "Moderate",
                "investment_horizon": "Medium",
            },
        )

    def test_current_date_is_never_sent(self):
        # The service always sets the research date itself.
        self.assertNotIn("current_date", prepare_inputs(*VALID))

    def test_ticker_is_tidied_not_changed(self):
        # Spaces and letter case are typing slips; the symbol itself is kept.
        for typed, expected in (
            (" nvda ", "NVDA"),
            ("brk.b", "BRK.B"),
            ("BF-B", "BF-B"),
        ):
            with self.subTest(typed):
                self.assertEqual(
                    prepare_inputs(typed, 90, "Low", "Short")["ticker"], expected
                )

    def test_whole_floats_from_gradio_become_strict_integers(self):
        inputs = prepare_inputs("JPM", 90.0, "High", "Long")
        self.assertEqual(inputs["news_days"], 90)
        self.assertIs(type(inputs["news_days"]), int)

    def test_problems_are_rejected_with_a_plain_message(self):
        cases = {
            "blank ticker": ("   ", 90, "Moderate", "Medium"),
            "missing ticker": (None, 90, "Moderate", "Medium"),
            "two tickers": ("NVDA, AMD", 90, "Moderate", "Medium"),
            "company name": ("Nvidia Corporation", 90, "Moderate", "Medium"),
            "too long": ("ABCDEF", 90, "Moderate", "Medium"),
            "digits": ("123", 90, "Moderate", "Medium"),
            "markup": ("<b>", 90, "Moderate", "Medium"),
            "zero news days": ("NVDA", 0, "Moderate", "Medium"),
            "negative news days": ("NVDA", -5, "Moderate", "Medium"),
            "fractional news days": ("NVDA", 30.5, "Moderate", "Medium"),
            "missing news days": ("NVDA", None, "Moderate", "Medium"),
            "unknown risk": ("NVDA", 90, "Extreme", "Medium"),
            "missing risk": ("NVDA", 90, None, "Medium"),
            "unknown horizon": ("NVDA", 90, "Moderate", "Forever"),
        }
        for name, values in cases.items():
            with self.subTest(name), self.assertRaises(InputError) as caught:
                prepare_inputs(*values)
            message = str(caught.exception)
            self.assertTrue(message.endswith("."), message)
            # Messages are for visitors: no Pydantic or field-path wording.
            self.assertNotIn("validation", message.lower())
            self.assertNotIn("tickers", message)

    def test_bad_ticker_message_shows_an_example(self):
        with self.assertRaisesRegex(InputError, "one ticker symbol, such as NVDA"):
            prepare_inputs("NVDA AMD", 90, "Moderate", "Medium")

    def test_fractions_are_reported_not_rounded(self):
        with self.assertRaisesRegex(InputError, "whole number"):
            prepare_inputs("NVDA", 89.9, "Moderate", "Medium")


class FormDefaultsTest(unittest.TestCase):
    def test_defaults_without_local_settings(self):
        with _without_env("STOCK_PICKER_NEWS_DAYS"):
            self.assertEqual(
                form_defaults(),
                {
                    "ticker": "",
                    "news_days": 90,
                    "risk_tolerance": "Moderate",
                    "investment_horizon": "Medium",
                },
            )

    def test_news_window_follows_settings(self):
        with patch.dict(os.environ, {"STOCK_PICKER_NEWS_DAYS": "14"}):
            self.assertEqual(form_defaults()["news_days"], 14)


if __name__ == "__main__":
    unittest.main()
