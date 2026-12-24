"""The QueryQuest room: ask on the left, read the report on the right."""

import re
from dataclasses import dataclass
from html import escape

import gradio as gr
from botocore.exceptions import BotoCoreError, ClientError

from portal.registry import SEARCH_ICON
from portal.room import room_header_html, room_title_html
from projects.query_quest.config import email_copy, email_sender
from projects.query_quest.report_html import email_html, report_html, report_text
from projects.query_quest.workflow import Report, research_steps
from shared.providers.aws.auth import AWSAuthenticationError
from shared.providers.aws.email import send_email

MAX_QUESTION_CHARS = 2000
EXAMPLES = (
    ("Agent security", "What are best practices for securing AI agents?"),
    (
        "AI careers",
        "How are AI engineering careers changing in 2027?",
    ),
    (
        "Banking",
        "How will AI change digital banking in the next five years?",
    ),
)


@dataclass(frozen=True)
class Agent:
    stage: str  # The name workflow.py uses for this step.
    name: str
    job: str
    icon: str  # SVG path on a 24 by 24 grid.


AGENTS = (
    Agent(
        "planner",
        "Planner agent",
        "Decides what to search for",
        "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
    ),
    Agent("search", "Search agent", "Collects evidence from the web", SEARCH_ICON),
    Agent(
        "writer",
        "Writer agent",
        "Writes the report",
        "M4 20h4L19 9l-4-4L4 16v4M13 7l4 4",
    ),
)
EMPTY_REPORT = (
    '<div class="qq-empty"><h2>Your report will appear here</h2>'
    "<p>You get a short summary first, then the details and every source.</p></div>"
)
READY = "Three AI agents are ready to help"
EMAIL_NOTE = "Dhaval also gets a copy of each email."


def progress_html(stage: str = "", detail: str = READY, failed: bool = False) -> str:
    """The team of agents. ``stage`` is the working agent, or "complete"."""
    names = [agent.stage for agent in AGENTS]
    current = names.index(stage) if stage in names else -1
    headline = detail
    if current >= 0 and not failed:
        headline = f"{AGENTS[current].name} is working on your request"
    cards = []
    for index, agent in enumerate(AGENTS):
        state, word, text = "waiting", "Waiting", agent.job
        if stage == "complete" or index < current:
            state, word = "done", "Done"
        elif index == current:
            state, word = ("failed", "Stopped") if failed else ("working", "Working")
            text = agent.job if failed else detail
        cards.append(
            f'<li class="qq-{state}"><span class="qq-avatar" aria-hidden="true">'
            f'<svg viewBox="0 0 24 24"><path d="{agent.icon}"/></svg></span>'
            f"<div><strong>{agent.name}</strong><small>{escape(text)}</small></div>"
            f"<em>{word}</em></li>"
        )
    tone = "qq-status qq-error" if failed else "qq-status"
    return (
        f'<p class="{tone}" role="status" aria-live="polite">{escape(headline)}</p>'
        f'<ol class="qq-agents">{"".join(cards)}</ol>'
    )


def error_message(error: Exception, stage: str) -> str:
    """Safe words for the page. The terminal gets the type of error only."""
    if isinstance(error, AWSAuthenticationError):
        return str(error)
    step = {"planner": "planning", "search": "the web search", "writer": "writing"}
    return (
        f"Research stopped during {step.get(stage, 'setup')}. Please try again. "
        f"({type(error).__name__})"
    )


def email_report(address: str, report: Report | None, send=send_email) -> str:
    """Send the report on screen. Runs only when the visitor presses Send."""
    if report is None:
        return "Create a report first."
    address = (address or "").strip()
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", address):
        return "Enter one valid email address."
    subject = f"QueryQuest: {' '.join(report.article.title.split())}"
    try:
        send(
            email_sender(),
            address,
            subject,
            report_text(report),
            html=email_html(report),
            bcc=email_copy(),
        )
    except (BotoCoreError, ClientError) as error:
        # The AWS code, such as AccessDeniedException, says what to fix. The full
        # message is left out because it contains the email address.
        details = getattr(error, "response", {}).get("Error", {})
        print(
            f"[query quest] Email not sent ({details.get('Code', type(error).__name__)})"
        )
        return "The email was not sent. Please try again later."
    return "Sent. It can take a minute to arrive."


def build_page(hall_url: str | None = None, steps=research_steps) -> dict:
    """Add the room to the current ``gr.Blocks``.

    ``steps(question)`` can be replaced in tests, so no test calls AWS.
    """
    can_email = bool(email_sender())
    with gr.Column(elem_classes=["wh-room", "qq-room"]):
        gr.HTML(room_header_html(hall_url, "/query-quest-how-it-works"), padding=False)
        with gr.Column(elem_classes="wh-room-main"):
            gr.HTML(
                room_title_html(
                    "QueryQuest", "Three AI agents research your question", SEARCH_ICON
                ),
                padding=False,
            )
            report_state = gr.State(None)
            with gr.Row(elem_classes="qq-layout"):
                with gr.Column(
                    scale=2, min_width=320, elem_classes=["wh-card", "qq-side"]
                ):
                    question = gr.Textbox(
                        label="Your question",
                        placeholder="What would you like to research?",
                        lines=2,
                        max_lines=4,
                        max_length=MAX_QUESTION_CHARS,
                        elem_classes="qq-question",
                    )
                    with gr.Row(elem_classes="qq-examples"):
                        examples = [
                            gr.Button(label, size="sm", elem_classes="qq-example")
                            for label, _ in EXAMPLES
                        ]
                    with gr.Row(elem_classes="qq-actions"):
                        start = gr.Button(
                            "Research",
                            variant="primary",
                            min_width=100,
                            elem_classes="qq-start",
                        )
                        clear = gr.Button(
                            "New question", variant="secondary", min_width=100
                        )
                    progress = gr.HTML(progress_html(), padding=False)
                    with gr.Column(visible=False, elem_classes="qq-email") as email_box:
                        with gr.Row(elem_classes="qq-actions"):
                            address = gr.Textbox(
                                show_label=False,
                                label="Email this report to",
                                container=False,
                                placeholder="Email this report to...",
                                scale=3,
                            )
                            send = gr.Button("Send", min_width=80)
                        email_status = gr.Markdown(
                            EMAIL_NOTE, elem_classes="qq-email-status"
                        )
                with gr.Column(
                    scale=5, min_width=320, elem_classes=["wh-card", "qq-report"]
                ):
                    report_view = gr.HTML(EMPTY_REPORT, padding=False)

    controls = [question, start, *examples]
    outputs = [
        progress,
        report_view,
        report_state,
        email_box,
        email_status,
        *controls,
    ]

    def screen(progress_view, view=None, report=None, busy=False) -> tuple:
        """One update for the whole page. No view means keep the report as is."""
        return (
            progress_view,
            gr.skip() if view is None else view,
            report,
            gr.update(visible=can_email and report is not None),
            EMAIL_NOTE,
            *[gr.update(interactive=not busy) for _ in controls],
        )

    def research(text: str):
        text = (text or "").strip()
        if not text:
            yield (progress_html(detail="Enter a question first.", failed=True),) + (
                gr.skip(),
            ) * (len(outputs) - 1)
            return
        stage = ""
        yield screen(
            progress_html(detail="Checking the setup"), EMPTY_REPORT, busy=True
        )
        try:
            for update in steps(text):
                stage = update.stage
                view = progress_html(stage, update.detail)
                if update.report is None:
                    yield screen(view, busy=True)
                else:
                    yield screen(view, report_html(update.report), update.report)
        except Exception as error:  # noqa: BLE001 - the page must never crash
            print(
                f"[query quest] Failed during {stage or 'setup'}: {type(error).__name__}"
            )
            yield screen(progress_html(stage, error_message(error, stage), failed=True))

    running = gr.on(
        [start.click, question.submit],
        research,
        inputs=question,
        outputs=outputs,
        concurrency_limit=2,
        concurrency_id="query_quest",
        trigger_mode="once",
        show_progress="hidden",
    )
    for button, (_, text) in zip(examples, EXAMPLES, strict=True):
        # Fills the box only; the visitor still decides to spend a run.
        button.click(lambda value=text: value, outputs=question, show_progress="hidden")

    def reset() -> tuple:
        values = list(screen(progress_html(), EMPTY_REPORT))
        values[outputs.index(question)] = gr.update(value="", interactive=True)
        return tuple(values)

    # Also stops a run after its current step.
    clear.click(reset, outputs=outputs, cancels=running, show_progress="hidden")
    send.click(email_report, inputs=[address, report_state], outputs=email_status)
    return {"research": research, "reset": reset}
