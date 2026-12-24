"""Offline tests: fake model, fake search, no AWS and no real email."""

import json
import os

# Set before Gradio is imported, so it sends no usage data.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
import pytest
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from projects.query_quest import config, workflow
from projects.query_quest.agents import bedrock_agent, planner, search, writer
from projects.query_quest.report_html import email_html, report_html, report_text
from projects.query_quest.ui import CSS, build_page
from projects.query_quest.ui.page import email_report, progress_html
from shared.providers.aws import email as ses
from shared.providers.aws.auth import AWSAuthenticationError

PLAN = {"searches": [{"query": f"query {n}", "reason": "why"} for n in range(1, 6)]}
ARTICLE = {
    "title": "Safe <b>agents</b>",
    "summary": "A summary.",
    "sections": [
        {
            "heading": "Evidence",
            "paragraphs": [
                {"text": "A <script>bad()</script> finding.", "source_ids": [1, 2]}
            ],
        }
    ],
    "conclusion": "A conclusion.",
}
SOURCES = [
    {"id": 1, "title": "Docs", "url": "https://example.com/a", "finding": "f1"},
    {"id": 2, "title": "Bad", "url": "javascript:alert(1)", "finding": "f2"},
]


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch):
    for name in list(os.environ):
        if name.startswith("QUERY_QUEST_"):
            monkeypatch.delenv(name)


class FakeBedrock:
    """Returns prepared results in order and remembers each request."""

    def __init__(self, *results, stop="tool_use"):
        self.results, self.stop, self.requests = list(results), stop, []

    def converse(self, **request):
        self.requests.append(request)
        call = {"toolUse": {"name": "submit_result", "input": self.results.pop(0)}}
        return {"output": {"message": {"content": [call]}}, "stopReason": self.stop}


@pytest.fixture
def bedrock(monkeypatch):
    def use(*results, **options):
        fake = FakeBedrock(*results, **options)
        monkeypatch.setattr(bedrock_agent, "bedrock_client", lambda: fake)
        return fake

    return use


@pytest.fixture
def report():
    article = writer.ResearchArticle.model_validate(ARTICLE)
    return workflow.Report(article, SOURCES, completed=2, planned=5)


# Settings


def test_model_setting(monkeypatch):
    assert config.model_id() == config.DEFAULT_MODEL
    monkeypatch.setenv("QUERY_QUEST_MODEL", "openai.gpt-oss-20b")
    with pytest.raises(ValueError, match="QUERY_QUEST_MODEL"):
        config.model_id()


def test_number_settings_are_checked(monkeypatch):
    monkeypatch.setenv("QUERY_QUEST_SEARCH_RESULTS", "11")
    with pytest.raises(ValueError, match="between 1 and 10"):
        config.positive_int("QUERY_QUEST_SEARCH_RESULTS", 5, maximum=10)


# Agents


def test_planner_forces_structured_output(bedrock):
    fake = bedrock(PLAN)
    plan = planner.create_planner().run("Question")
    assert len(plan.searches) == 5
    request = fake.requests[0]
    assert request["modelId"] == config.DEFAULT_MODEL
    assert "exactly 5 web search queries" in request["system"][0]["text"]
    assert request["toolConfig"]["toolChoice"] == {"tool": {"name": "submit_result"}}


def test_schema_has_no_references_and_keeps_the_title_field():
    schema = bedrock_agent.tool_schema(writer.ResearchArticle)
    assert "$ref" not in json.dumps(schema) and "$defs" not in json.dumps(schema)
    assert "title" in schema["properties"]


def test_lists_sent_as_json_text_are_repaired_without_another_call(bedrock):
    fake = bedrock({**ARTICLE, "sections": json.dumps(ARTICLE["sections"])})
    article = writer.create_writer().run("Evidence")
    assert article.sections[0].paragraphs[0].source_ids == [1, 2]
    assert len(fake.requests) == 1


def test_invalid_result_is_retried_only_once(bedrock):
    fake = bedrock({**ARTICLE, "sections": "no"}, ARTICLE)
    assert writer.create_writer().run("Evidence").summary == "A summary."
    assert "failed schema validation" in str(fake.requests[1]["messages"])

    fake = bedrock({}, {})
    with pytest.raises(ValidationError):
        writer.create_writer().run("Evidence")
    assert len(fake.requests) == 2


def test_cut_off_answer_is_rejected(bedrock):
    bedrock(ARTICLE, stop="max_tokens")
    with pytest.raises(ValueError, match="max_tokens"):
        writer.create_writer().run("Evidence")


def test_search_keeps_usable_pages_only(monkeypatch):
    page = {"title": "Doesn&#39;t", "url": "https://example.com/a", "text": "Evidence"}
    results = [
        page,
        {**page, "text": "Same page again"},
        {**page, "url": "javascript:alert(1)"},
        {**page, "url": "https://example.com/b", "text": " "},
        {"text": "No link"},
    ]
    calls = []
    monkeypatch.setattr(
        search, "search_web", lambda *args: calls.append(args) or results
    )
    found = search.search(" agents ")
    assert [(s.url, s.finding) for s in found] == [
        ("https://example.com/a", "Evidence")
    ]
    assert found[0].title == "Doesn't"
    assert calls == [("agents", 5)]


# Workflow


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(workflow, "check_aws_authentication", lambda: None)


def fake_search(query):
    shared = search.Source(title="Shared", url="https://example.com/s", finding="x")
    own = search.Source(
        title=query, url=f"https://example.com/{query[-1]}", finding=query
    )
    return [shared, own]


def test_full_workflow_limits_searches_and_numbers_sources(
    monkeypatch, bedrock, signed_in
):
    fake = bedrock(PLAN, ARTICLE)
    monkeypatch.setattr(workflow, "search", fake_search)
    updates = list(workflow.research_steps("Question"))
    assert [u.stage for u in updates] == [
        "planner",
        "search",
        "search",
        "writer",
        "complete",
    ]
    report = updates[-1].report
    assert (report.completed, report.planned) == (2, 5)
    assert [s["id"] for s in report.sources] == [1, 2, 3]
    evidence = json.loads(fake.requests[1]["messages"][0]["content"][0]["text"])
    assert evidence["research_question"] == "Question"
    assert len(evidence["sources"]) == 3


def test_unknown_citation_is_rejected(report):
    report.article.sections[0].paragraphs[0].source_ids = [99]
    with pytest.raises(ValueError, match="unknown source"):
        workflow.check_citations(report.article, report.sources)


def test_no_sources_means_no_writing(monkeypatch, bedrock, signed_in):
    fake = bedrock(PLAN)
    monkeypatch.setattr(workflow, "search", lambda query: [])
    with pytest.raises(ValueError, match="no usable sources"):
        list(workflow.research_steps("Question"))
    assert len(fake.requests) == 1


def test_sign_in_is_checked_before_any_paid_call(monkeypatch, bedrock):
    def signed_out():
        raise AWSAuthenticationError("Run aws login")

    fake = bedrock(PLAN)
    monkeypatch.setattr(workflow, "check_aws_authentication", signed_out)
    with pytest.raises(AWSAuthenticationError):
        list(workflow.research_steps("Question"))
    assert fake.requests == []


# Report


@pytest.mark.parametrize("draw", [report_html, email_html])
def test_html_escapes_text_and_links_only_web_pages(report, draw):
    html = draw(report)
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "Safe &lt;b&gt;" in html
    assert 'href="https://example.com/a"' in html
    assert "javascript:" not in html
    assert "2 of 5 planned searches" in html


def test_page_report_shows_the_answer_first_and_folds_sources(report):
    html = report_html(report)
    assert html.index("A conclusion.") < html.index("<details open>")
    assert "<details><summary>Sources (2)" in html


# Email


def test_email_goes_to_one_valid_address(report, monkeypatch):
    monkeypatch.setenv("QUERY_QUEST_EMAIL_FROM", "owner@example.com")
    sent = []
    send = lambda *args, **options: sent.append((*args, options))
    assert "Create a report" in email_report("a@example.com", None, send)
    for bad in (
        "",
        "a@b",
        "a@example.com, b@example.com",
        "a@example.com\nBcc: b@x.com",
    ):
        assert "valid email" in email_report(bad, report, send)
    assert not sent
    assert email_report(" a@example.com ", report, send).startswith("Sent")
    sender, recipient, subject, text, options = sent[0]
    assert (sender, recipient) == ("owner@example.com", "a@example.com")
    assert subject.startswith("QueryQuest: ")
    assert text == report_text(report)
    assert options == {"html": email_html(report), "bcc": "owner@example.com"}


def test_failed_email_is_reported(report, capsys):
    denied = {"Error": {"Code": "AccessDeniedException", "Message": "a@example.com"}}
    for error in (BotoCoreError(), ClientError(denied, "SendEmail")):

        def fail(*args, error=error, **options):
            raise error

        assert "not sent" in email_report("a@example.com", report, fail)
    log = capsys.readouterr().out
    assert "AccessDeniedException" in log and "a@example.com" not in log


def test_shared_email_helper_html_copy_and_region(monkeypatch):
    class FakeSES:
        def __init__(self):
            self.bodies, self.people = [], []

        def send_email(self, **request):
            self.bodies.append(request["Content"]["Simple"]["Body"])
            self.people.append(request["Destination"])

    fake = FakeSES()
    regions = []
    monkeypatch.setattr(
        ses.boto3,
        "client",
        lambda *args, region_name, **kwargs: regions.append(region_name) or fake,
    )
    monkeypatch.setenv("AWS_SES_REGION", "us-east-1")
    ses.send_email("a@example.com", "b@example.com", "S", "text")
    ses.send_email("a@example.com", "b@example.com", "S", "text", "<p>html</p>")
    assert set(fake.bodies[0]) == {"Text"}
    assert set(fake.bodies[1]) == {"Text", "Html"}
    assert fake.people[0] == {"ToAddresses": ["b@example.com"]}
    assert regions == ["us-east-1", "us-east-1"]

    ses.send_email("a@example.com", "b@example.com", "S", "text", bcc="a@example.com")
    assert fake.people[2]["BccAddresses"] == ["a@example.com"]
    # The owner emailing themselves gets one email, not two.
    ses.send_email("a@example.com", "A@example.com", "S", "text", bcc="a@example.com")
    assert "BccAddresses" not in fake.people[3]


# Page


def build(steps=None):
    with gr.Blocks() as app:
        page = build_page("/", steps=steps or (lambda question: iter(())))
    return app, page


def test_page_streams_progress_then_the_report(report):
    def steps(question):
        yield workflow.Update("planner", "Planning")
        yield workflow.Update("complete", "Ready", report)

    _, page = build(steps)
    screens = list(page["research"]("Question"))
    assert "qq-working" in screens[1][0]
    assert "A conclusion." in screens[-1][1]
    assert screens[-1][2] is report


def test_page_shows_a_safe_error():
    def steps(question):
        yield workflow.Update("search", "Searching")
        raise RuntimeError("secret detail")

    _, page = build(steps)
    last = list(page["research"]("Question"))[-1]
    assert "during the web search" in last[0] and "secret detail" not in last[0]
    assert "qq-failed" in last[0]


def test_empty_question_starts_nothing():
    _, page = build(lambda question: pytest.fail("must not run"))
    screens = list(page["research"]("  "))
    assert len(screens) == 1 and "Enter a question" in screens[0][0]


@pytest.mark.parametrize("sender", ["", "owner@example.com"])
def test_email_box_needs_a_report_and_a_sender(report, monkeypatch, sender):
    monkeypatch.setenv("QUERY_QUEST_EMAIL_FROM", sender)

    def steps(question):
        yield workflow.Update("planner", "Planning")
        yield workflow.Update("complete", "Ready", report)

    _, page = build(steps)
    shown = [screen[3]["visible"] for screen in page["research"]("Question")]
    assert shown == [False, False, bool(sender)]


def test_page_names_the_agent_at_work():
    html = progress_html("search", "Search 1 of 2: agents")
    assert "Search agent is working on your request" in html
    assert html.count("agent</strong>") == 3


def test_progress_text_is_escaped():
    assert "<b>" not in progress_html("search", "<b>query</b>")


def test_css_stays_inside_the_room():
    for block in CSS.split("}"):
        selector = block.split("{")[0].split("*/")[-1].strip()
        if selector and not selector.startswith(("@", "from", "to")):
            for part in selector.split(","):
                assert part.strip().startswith(".qq-room"), part
