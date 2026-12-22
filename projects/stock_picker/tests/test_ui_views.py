"""Offline tests for the HTML views: escaping, honest scores and statuses.

Hand-made objects stand in for reports, so each rule can be checked in
isolation. test_ui_integration.py renders real reports from the service.
"""

import unittest
from types import SimpleNamespace

from projects.stock_picker.models.company import DiscoveryCompany
from projects.stock_picker.models.financial import FinancialCompanyContract
from projects.stock_picker.models.market import MarketCompanyContract
from projects.stock_picker.models.ranking import CoveredCompany
from projects.stock_picker.models.risk import RiskCompanyContract
from projects.stock_picker.ui import views
from projects.stock_picker.ui.progress import Activity, Progress
from projects.stock_picker.ui.runs import FAILURE_NOTE, Run
from projects.stock_picker.ui.workflow import DISCOVERY, MARKET

ATTACK = '<img src=x onerror="alert(1)">'
FULL = (
    "financial_strength|growth_potential|valuation|competitive_advantage|risk_profile"
)


def company(ticker, *, score=70.0, rank=1, group=FULL, scores=None, reasons=()):
    return CoveredCompany(
        company_name=f"{ticker} Inc",
        ticker=ticker,
        scores=scores
        or {
            "financial_strength": 60.0,
            "growth_potential": 50.0,
            "valuation": 40.0,
            "competitive_advantage": 80.0,
            "risk_profile": 70.0,
        },
        weighted_score=score,
        rank=rank,
        ranking_group=group,
        coverage=100.0,
        missing_categories=[],
        assessment_status="COMPLETE",
        limitations=[],
        reasons=list(reasons),
        score_explanations={},
    )


def ranking(*companies):
    return SimpleNamespace(company_assessments=list(companies))


def report(*, narrative=True, name="Chip Co", ticker="CHP", sources=(), limits=()):
    text = SimpleNamespace(
        executive_summary=f"Summary {ATTACK}",
        expert_conclusion="Conclusion.\n\nSecond paragraph.",
        industry_outlook="Outlook.",
        financial_analysis="Finances.",
        market_analysis="Market.",
        risk_analysis="Risks.",
    )
    empty = SimpleNamespace(companies=[])
    return SimpleNamespace(
        narrative=text if narrative else None,
        narrative_failure=None
        if narrative
        else "AI-generated commentary is unavailable.",
        ranking=ranking(company(ticker)),
        research=SimpleNamespace(
            discovery=SimpleNamespace(
                companies=[SimpleNamespace(ticker=ticker, company_name=name)]
            ),
            financial=empty,
            market=empty,
            risk=empty,
        ),
        sources=list(sources),
        research_limitations=list(limits),
    )


class EscapingTest(unittest.TestCase):
    def test_model_and_web_text_is_shown_as_text(self):
        html = views.report_html(
            report(
                name=ATTACK,
                ticker="<b>T</b>",
                limits=[f"Missing {ATTACK}"],
                sources=[
                    SimpleNamespace(
                        title=f"Title {ATTACK}",
                        url="https://example.com/a?x=1&y=<2>",
                        evidence_id="E001",
                        published_date="2026-12-01",
                    )
                ],
            )
        )
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>T</b>", html)
        self.assertIn("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;", html)
        self.assertIn('href="https://example.com/a?x=1&amp;y=&lt;2&gt;"', html)
        self.assertIn('rel="noopener noreferrer"', html)

    def test_only_http_and_https_sources_are_links(self):
        html = views.sources_html(
            [
                SimpleNamespace(
                    title="Bad",
                    url="javascript:alert(1)",
                    evidence_id=None,
                    published_date=None,
                ),
                SimpleNamespace(
                    title="Good",
                    url="http://example.com",
                    evidence_id="E2",
                    published_date=None,
                ),
            ]
        )
        self.assertNotIn("javascript:", html.split("Bad")[0])
        self.assertEqual(html.count("<a "), 1)

    def test_commentary_is_escaped_and_newest_first(self):
        progress = Progress(
            found=True,
            activity=[
                Activity(1, DISCOVERY, "first"),
                Activity(65, MARKET, f"Companies approved: {ATTACK}."),
            ],
        )
        html = views.commentary_html(progress, running=True)
        self.assertNotIn("<img", html)
        self.assertLess(html.index("Companies approved"), html.index("first"))
        self.assertIn("1:05", html)

    def test_failure_message_and_folder_are_escaped(self):
        run = Run(
            inputs={},
            folder=SimpleNamespace(name=ATTACK),
            finished=1.0,
            failure="error",
            failure_message=ATTACK,
        )
        html = views.failure_html(run, {"find_trending_companies": "done"})
        self.assertNotIn("<img", html)
        self.assertIn(FAILURE_NOTE, html)
        self.assertIn("Finished before it stopped: Find companies.", html)


class ScoresTest(unittest.TestCase):
    def test_missing_scores_are_unknown_never_zero(self):
        scores = {
            "financial_strength": 60.0,
            "growth_potential": None,
            "valuation": None,
            "competitive_advantage": 80.0,
            "risk_profile": 70.0,
        }
        html = views.scores_html(
            ranking(
                company(
                    "AAA",
                    score=None,
                    rank=None,
                    group=None,
                    scores=scores,
                    reasons=["Coverage 55% is below the minimum."],
                )
            )
        )
        self.assertEqual(html.count("<td>Unknown</td>"), 2)
        self.assertNotIn("<td>0</td>", html)
        self.assertIn("Not scored", html)
        self.assertIn("Coverage 55% is below the minimum.", html)

    def test_groups_are_ranked_separately_with_no_overall_order(self):
        partial = "financial_strength|competitive_advantage|risk_profile"
        html = views.scores_html(
            ranking(
                company("AAA", rank=1),
                company("BBB", rank=1, group=partial),
                company("CCC", rank=2),
            )
        )
        self.assertEqual(html.count("<table"), 2)
        self.assertIn("There is no overall order across groups.", html)
        self.assertIn("1. AAA Inc", html)
        self.assertIn("2. CCC Inc", html)
        self.assertIn("1. BBB Inc", html)
        self.assertIn("Ranked on: Financial strength, Advantage, Risk profile", html)

    def test_one_group_needs_no_group_heading(self):
        html = views.scores_html(ranking(company("AAA"), company("BBB", rank=2)))
        self.assertEqual(html.count("<table"), 1)
        self.assertNotIn("Ranked on", html)
        self.assertIn("A higher risk profile score means lower risk.", html)

    def test_unavailable_financial_value_is_unknown(self):
        unknown = SimpleNamespace(status="UNAVAILABLE", reason="Not reported.")
        self.assertEqual(views._financial_value(unknown), "Unknown. Not reported.")
        known = SimpleNamespace(
            status="AVAILABLE",
            value=1250.0,
            unit="millions",
            currency="USD",
            period_end="2026-09-30",
            period_type="quarter",
        )
        self.assertEqual(
            views._financial_value(known),
            "1,250 million USD (quarter ending 2026-09-30)",
        )

    def test_parameter_labels_cover_every_research_field(self):
        for labels, model, prefix in (
            (views.FINANCIAL_LABELS, FinancialCompanyContract, "F"),
            (views.MARKET_LABELS, MarketCompanyContract, "M"),
            (views.RISK_LABELS, RiskCompanyContract, "R"),
        ):
            with self.subTest(prefix):
                fields = [f for f in model.model_fields if f.startswith(prefix)]
                self.assertEqual(list(labels), fields)
        self.assertIn("D01", DiscoveryCompany.model_fields)


class PlainWordingTest(unittest.TestCase):
    def test_check_reasons_lose_their_codes(self):
        self.assertEqual(
            views.plain_reason(
                "Python validation: F01: Value error, "
                "Flow metrics need a reporting period start."
            ),
            "A value was found but set aside: the source gave no start date for "
            "its reporting period, so it could not be safely compared with other "
            "figures.",
        )
        self.assertIn(
            "did not pass the checks (Something new.)",
            views.plain_reason("Python validation: F02: Value error, Something new."),
        )
        # Reasons the researcher wrote stay as written.
        self.assertEqual(views.plain_reason("Not in the 10-Q."), "Not in the 10-Q.")
        self.assertEqual(views.plain_reason(None), "No reason was recorded.")

    def test_limitations_are_grouped_by_company_and_reason(self):
        check = "Python validation: F01: Value error, Flow metrics need a reporting period start."
        html = views.limitations_html(
            report(
                limits=[
                    f"CHP F01: UNVERIFIED: {check}",
                    f"CHP F03: UNVERIFIED: {check.replace('F01', 'F03')}",
                    "CHP R05: UNAVAILABLE: Nothing found.",
                    "Coverage 45% is below required 60%.",
                ]
            )
        )
        self.assertIn("<h3>Chip Co (CHP)</h3>", html)
        self.assertIn("Revenue, Net income: A value was found but set aside", html)
        self.assertIn("Operational risks: Nothing found.", html)
        self.assertIn("Scoring and coverage notes", html)
        self.assertNotIn("F01", html)
        self.assertIn("never counted as 0", html)

    def test_placeholder_source_titles_show_the_site(self):
        html = views.sources_html(
            [
                SimpleNamespace(
                    title="META_TITLE_QUOTE",
                    url="https://finance.yahoo.com/x",
                    evidence_id="E024",
                    published_date=None,
                )
            ]
        )
        self.assertIn(">Page on finance.yahoo.com</a>", html)

    def test_unknown_category_explains_itself(self):
        rich = report()
        rich.ranking.company_assessments[0].scores["financial_strength"] = None
        rich.ranking.company_assessments[0].score_explanations["financial_strength"] = (
            "; equal mean of available components."
        )
        html = views.findings_html(rich)
        self.assertIn("Financial strength: Unknown: not enough approved figures", html)

    def test_search_counts_use_the_stage_budget(self):
        progress = Progress(found=True, searches={"research_financials": 3})
        progress.search_limits = {"research_financials": 3, "analyze_market": 2}
        progress.statuses["research_financials"] = "done"
        board = views.board_html(progress.statuses, progress)
        self.assertIn("3 of 3 web searches", board)
        self.assertNotIn("of 2 web searches", board)  # Market hasn't started
        strip = views.run_strip_html(Run(inputs={"company_count": 1}), progress)
        self.assertIn("Web searches 3 of 5", strip)


class StatusTest(unittest.TestCase):
    def test_working_steps_become_stopped_when_a_run_fails(self):
        progress = Progress()
        progress.statuses["research_financials"] = "working"
        run = Run(inputs={}, finished=1.0, failure="budget")
        statuses = views.stage_statuses(run, progress)
        self.assertEqual(statuses["research_financials"], "stopped")
        self.assertIn("Stopped: Finances", views.board_summary(statuses))

    def test_factual_fallback_marks_the_report_step(self):
        progress = Progress()
        progress.statuses["generate_final_report"] = "failed"
        run = Run(
            inputs={},
            finished=1.0,
            result=SimpleNamespace(report_mode="factual_fallback"),
        )
        statuses = views.stage_statuses(run, progress)
        self.assertEqual(statuses["generate_final_report"], "factual")
        self.assertIn("Factual report", views.board_html(statuses, progress))

    def test_running_steps_stay_working(self):
        progress = Progress()
        for name in ("research_financials", "analyze_market", "evaluate_risks"):
            progress.statuses[name] = "working"
        statuses = views.stage_statuses(Run(inputs={}), progress)
        self.assertEqual(
            views.board_summary(statuses),
            "0 of 6 steps done · Working: Finances, Market, Risks",
        )

    def test_clock(self):
        self.assertEqual(views.clock(None), "")
        self.assertEqual(views.clock(5.9), "0:05")
        self.assertEqual(views.clock(3725), "1:02:05")

    def test_ai_report_and_factual_report_differ_only_in_commentary(self):
        ai = views.report_html(report())
        factual = views.report_html(report(narrative=False))
        self.assertIn("<h2>Summary</h2>", ai)
        self.assertNotIn("AI commentary is unavailable", ai)
        self.assertIn("AI commentary is unavailable", factual)
        self.assertNotIn("<h2>Summary</h2>", factual)
        for html in (ai, factual):
            self.assertIn("<h2>Scores</h2>", html)
            self.assertIn("Sources", html)


if __name__ == "__main__":
    unittest.main()
