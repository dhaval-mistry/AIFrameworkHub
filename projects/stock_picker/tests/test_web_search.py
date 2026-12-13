"""Synthetic AWS CLI responses exercise the real provider/tool boundary."""

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from shared.frameworks.crewai.tools.web_search import AWSWebSearchTool, WebSearchInput
from shared.providers.aws.web_search import search_web


class TestWebSearch(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "RESEARCH_TIMEZONE": "America/Los_Angeles",
                    "WEB_SEARCH_MAX_TEXT_CHARS": "2000",
                },
            )
        )
        self.run = self.enterContext(
            patch("shared.providers.aws.web_search.subprocess.run")
        )

    def respond(self, results):
        self.run.return_value = SimpleNamespace(stdout=json.dumps({"results": results}))

    def test_default_count_and_text_budget_preserve_metadata_through_tool(self):
        original = {
            "title": "Synthetic company listing",
            "url": "https://example.com/listing",
            "publishedAt": "2026-12-09T00:27:00+00:00",
            "text": "Evidence " * 400,
        }
        self.respond([original])
        result = json.loads(
            AWSWebSearchTool().run(query="Synthetic company ticker exchange")
        )[0]
        self.assertEqual(WebSearchInput(query="listing").max_results, 3)
        command = self.run.call_args.args[0]
        self.assertEqual(command[command.index("--max-results") + 1], "3")
        self.assertEqual(result["text"], original["text"][:2000])
        self.assertTrue(result["text_truncated"])
        for key in ("title", "url", "publishedAt"):
            self.assertEqual(result[key], original[key])
        self.assertEqual(result["published_date"], "2026-12-08")
        self.assertEqual(result["publication_timezone"], "America/Los_Angeles")

    def test_configured_limit_more_results_and_date_only_or_missing_dates(self):
        self.respond(
            [
                {"text": "1234567", "publishedAt": "2026-12-09"},
                {"text": "12345"},
                {"text": "1234"},
            ]
        )
        with patch.dict(os.environ, {"WEB_SEARCH_MAX_TEXT_CHARS": "5"}):
            results = json.loads(
                AWSWebSearchTool().run(query="targeted listing", max_results=7)
            )
        command = self.run.call_args.args[0]
        self.assertEqual(command[command.index("--max-results") + 1], "7")
        self.assertEqual([r["text"] for r in results], ["12345", "12345", "1234"])
        self.assertEqual([r["text_truncated"] for r in results], [True, False, False])
        self.assertEqual(results[0]["published_date"], "2026-12-09")
        self.assertIsNone(results[1]["published_date"])

    def test_bad_text_or_result_limit_fails_before_aws(self):
        for limit in ("0", "-1", "invalid"):
            with (
                self.subTest(limit=limit),
                patch.dict(os.environ, {"WEB_SEARCH_MAX_TEXT_CHARS": limit}),
                self.assertRaises(ValueError),
            ):
                search_web("Synthetic query")
        with (
            patch.dict(os.environ, {"WEB_SEARCH_MAX_RESULTS": "6"}),
            self.assertRaises(ValueError),
        ):
            search_web("Synthetic query", max_results=7)
        self.run.assert_not_called()
