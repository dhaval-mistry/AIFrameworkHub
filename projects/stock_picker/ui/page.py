"""The Stock Picker room: ``build_page()`` adds it to any ``gr.Blocks``.

Flow: the visitor fills in the form, presses Start research, reads the paid-run
notice and presses Run it. Only then are the inputs checked again and handed to
the run manager, which runs the real service in a worker thread.

The page never holds the run itself. A one-second ``gr.Timer`` and the page
load both read the manager's current run and redraw from it, so leaving the
room, reloading or opening a second tab shows the same run and never starts,
repeats or stops one.
"""

import shutil
import tempfile
from html import escape
from pathlib import Path

import gradio as gr

from portal.theme import logo_svg
from projects.stock_picker.ui import views
from projects.stock_picker.ui.inputs import (
    COMPANY_CHOICES,
    HORIZON_CHOICES,
    INDUSTRIES,
    RISK_CHOICES,
    InputError,
    form_defaults,
    prepare_inputs,
)
from projects.stock_picker.ui.progress import read_progress
from projects.stock_picker.ui.runs import Run, RunInProgress, RunManager
from projects.stock_picker.ui.runs import manager as shared_manager
from projects.stock_picker.ui.workflow import COLUMNS, Step

DISCLAIMER = "For learning only. Scores are rules of thumb, not investment advice."
CONFIRM_TEXT = (
    "**This run uses paid AWS calls.** "
    "Once it starts, requests already sent can't be cancelled."
)
BUSY_TEXT = "A research run is already in progress, so a new one was not started."
# Wording depends on whether a main hall exists to return to.
LEAVE_TEXT_WITH_HALL = "You can leave the room while it works. It keeps going."
LEAVE_TEXT_STANDALONE = (
    "You can close this page while it works. "
    "It keeps going as long as the app is running."
)
WORKFLOW_LABEL = "Agent workflow"
COMMENTARY_LABEL = "Live agent commentary"


def header_html(hall_url: str | None) -> str:
    """Gradient bar; the exit button appears only when there is a hall to go to."""
    exit_link = (
        f'<a class="sp-exit" href="{escape(hall_url, quote=True)}">'
        '<span class="sp-exit-door" aria-hidden="true"><span class="sp-exit-leaf">'
        "</span></span>Exit to main hall</a>"
        if hall_url
        else ""
    )
    return (
        '<header class="sp-bar"><div class="sp-bar-inner">'
        f"{exit_link}"
        f'<span class="sp-brand">{logo_svg(on_dark=True)}'
        '<span class="sp-wordmark">Wayhall</span>'
        '<span class="sp-by">by Mahantai</span></span></div></header>'
    )


def _step_html(step: Step) -> str:
    return (
        f'<div class="sp-step" style="--accent: {step.color}">'
        f'<span class="sp-step-icon">{views.icon(step.icon)}</span>'
        f'<span class="sp-step-text"><strong>{escape(step.label)}</strong>'
        f"<span>{escape(step.agent)}</span></span></div>"
    )


def _leave_text(hall_url: str | None) -> str:
    return LEAVE_TEXT_WITH_HALL if hall_url else LEAVE_TEXT_STANDALONE


def workflow_html(hall_url: str | None) -> str:
    """A compact picture of the four stages; the middle one runs in parallel."""
    stages = []
    for column in COLUMNS:
        if len(column) == 1:
            stages.append(f'<li class="sp-stage">{_step_html(column[0])}</li>')
        else:
            steps = "".join(_step_html(step) for step in column)
            stages.append(
                '<li class="sp-stage sp-parallel">'
                '<span class="sp-together">At the same time</span>'
                f'<div class="sp-parallel-steps">{steps}</div></li>'
            )
    return (
        "<h2>How it works</h2>"
        f'<ol class="sp-flow">{"".join(stages)}</ol>'
        f'<p class="sp-leave">{_leave_text(hall_url)}</p>'
    )


def _inputs_line(inputs: dict) -> str:
    count = inputs["company_count"]
    return (
        f"{inputs['industry']} · {count} compan{'y' if count == 1 else 'ies'} · "
        f"news from the last {inputs['news_days']} days · "
        f"{inputs['risk_tolerance']} risk · {inputs['investment_horizon']} horizon"
    )


def show_confirmation(industry, company_count, news_days, risk, horizon):
    """Start research: check the inputs, then show the paid-run notice.

    Returns updates for (error message, Start button, confirmation, summary).
    """
    try:
        inputs = prepare_inputs(industry, company_count, news_days, risk, horizon)
    except InputError as problem:
        return (
            gr.update(value=str(problem), visible=True),
            gr.update(visible=True),
            gr.update(visible=False),
            gr.update(),
        )
    return (
        gr.update(visible=False),
        gr.update(visible=False),
        gr.update(visible=True),
        gr.update(value=escape(_inputs_line(inputs))),
    )


def hide_confirmation():
    """Not now, or an input changed: hide the notice and keep the inputs."""
    return gr.update(visible=False), gr.update(visible=True), gr.update(visible=False)


def download_path(run: Run) -> str | None:
    """A copy of the saved Markdown report in the temp folder, for download.

    Gradio serves files from the temp folder, and the copy keeps the run
    folder itself out of the browser's reach.
    """
    if run.folder is None or run.running or run.outcome == "failed":
        return None
    name = (
        "execution_status.md" if run.outcome == "no_companies" else "06_final_report.md"
    )
    source = run.folder / name
    if not source.is_file():
        return None
    target = (
        Path(tempfile.gettempdir())
        / "wayhall_stock_picker"
        / run.folder.name
        / f"stock_picker_{run.folder.name}.md"
    )
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return str(target)


def render(run: Run | None, hall_url: str | None, settle: bool) -> tuple:
    """Updates for every part of the page that depends on the run.

    ``settle`` sets whether the two sections are open: on page load, and once
    when a run ends. Ordinary ticks leave them as the visitor set them.
    """
    if run is None:
        return (
            views.title_html(),
            gr.update(visible=True),  # setup
            gr.update(visible=False),  # run view
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(value="", visible=False),
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(visible=False),
            gr.Timer(active=False),
        )
    progress = read_progress(run.folder, run.started_at)
    statuses = views.stage_statuses(run, progress)
    path = download_path(run)
    workflow = {"label": f"{WORKFLOW_LABEL} · {views.board_summary(statuses)}"}
    commentary = {"label": f"{COMMENTARY_LABEL} · {views.commentary_summary(progress)}"}
    if settle:
        workflow["open"] = commentary["open"] = run.running
    return (
        views.title_html(views.SUBTITLES[run.outcome]),
        gr.update(visible=False),
        gr.update(visible=True),
        views.run_strip_html(run, progress),
        gr.update(**workflow),
        views.board_html(statuses, progress),
        gr.update(**commentary),
        views.commentary_html(progress, run.running),
        # Hidden while working, so an empty block adds no gap.
        gr.update(value=views.result_html(run, statuses), visible=not run.running),
        gr.update(value=path, visible=path is not None),
        gr.update(
            value="Change the inputs" if run.outcome == "failed" else "New research",
            visible=not run.running,
        ),
        gr.update(value=_leave_text(hall_url), visible=run.running),
        gr.Timer(active=run.running),
    )


def build_page(hall_url: str | None = None, manager: RunManager | None = None) -> dict:
    """Add the Stock Picker room to the current ``gr.Blocks``.

    The Wayhall portal passes ``hall_url="/"`` to show the exit button. Tests
    pass their own ``manager`` with a fake service. Returns the main
    components and handlers so tests can inspect and call them.
    """
    manager = manager or shared_manager
    defaults = form_defaults()
    with gr.Column(elem_classes="sp-room"):
        gr.HTML(header_html(hall_url), padding=False)
        with gr.Column(elem_classes="sp-main"):
            title = gr.HTML(views.title_html(), padding=False)
            with gr.Row(elem_classes="sp-cards") as setup:
                with gr.Column(scale=3, min_width=320, elem_classes="sp-card"):
                    # Searchable, but only the listed industries can be chosen.
                    industry = gr.Dropdown(
                        list(INDUSTRIES),
                        value=defaults["industry"],
                        label="Industry",
                        filterable=True,
                        allow_custom_value=False,
                    )
                    company_count = gr.Radio(
                        list(COMPANY_CHOICES),
                        value=defaults["company_count"],
                        label="Companies to research",
                        elem_classes="sp-seg",
                    )
                    # precision=None keeps fractions, so 30.5 is rejected by
                    # prepare_inputs instead of being silently rounded.
                    news_days = gr.Number(
                        label="News from the last (days)",
                        value=defaults["news_days"],
                        minimum=1,
                        step=1,
                        precision=None,
                    )
                    risk = gr.Radio(
                        list(RISK_CHOICES),
                        value=defaults["risk_tolerance"],
                        label="Risk tolerance",
                        elem_classes="sp-seg",
                    )
                    horizon = gr.Radio(
                        list(HORIZON_CHOICES),
                        value=defaults["investment_horizon"],
                        label="Investment horizon",
                        elem_classes="sp-seg",
                    )
                    error = gr.Markdown(visible=False, elem_classes="sp-error")
                    start = gr.Button(
                        "Start research", variant="primary", elem_classes="sp-start"
                    )
                    # A plain Column: gr.Group would add its own joined-block styling.
                    with gr.Column(visible=False, elem_classes="sp-confirm") as confirm:
                        gr.Markdown(CONFIRM_TEXT)
                        confirm_inputs = gr.Markdown(elem_classes="sp-confirm-inputs")
                        with gr.Row(elem_classes="sp-confirm-actions"):
                            run_it = gr.Button("Run it", variant="primary")
                            not_now = gr.Button("Not now", variant="secondary")
                with gr.Column(scale=2, min_width=280, elem_classes="sp-aside"):
                    gr.HTML(workflow_html(hall_url), padding=False)

            with gr.Column(visible=False, elem_classes="sp-run") as run_view:
                strip = gr.HTML(padding=False)
                with gr.Accordion(
                    WORKFLOW_LABEL, open=True, elem_classes="sp-section"
                ) as workflow_section:
                    board = gr.HTML(padding=False)
                with gr.Accordion(
                    COMMENTARY_LABEL, open=True, elem_classes="sp-section"
                ) as commentary_section:
                    feed = gr.HTML(padding=False)
                leave = gr.Markdown(elem_classes="sp-leave")
                results = gr.HTML(padding=False, visible=False)
                with gr.Row(elem_classes="sp-actions"):
                    download = gr.DownloadButton(
                        "Download report", variant="primary", visible=False
                    )
                    new_research = gr.Button(
                        "New research", variant="secondary", visible=False
                    )
            gr.Markdown(DISCLAIMER, elem_classes="sp-disclaimer")
            timer = gr.Timer(1.0, active=False)

    form = [industry, company_count, news_days, risk, horizon]
    confirm_parts = [error, start, confirm]
    view = [
        title,
        setup,
        run_view,
        strip,
        workflow_section,
        board,
        commentary_section,
        feed,
        results,
        download,
        new_research,
        leave,
        timer,
    ]

    def run_clicked(*values):
        """Run it: check the inputs again, then start one run (or show the current)."""
        try:
            inputs = prepare_inputs(*values)
        except InputError as problem:
            return (
                gr.update(value=str(problem), visible=True),
                gr.update(visible=True),
                gr.update(visible=False),
                *([gr.skip()] * len(view)),
            )
        try:
            manager.start(inputs)
        except RunInProgress:
            gr.Warning(BUSY_TEXT)
        return (*hide_confirmation(), *render(manager.visible_run(), hall_url, True))

    def refresh(settle: bool):
        def handler():
            run = manager.visible_run()
            # Ticks settle the sections once: on the tick that sees the run end.
            ended = run is not None and not run.running
            return render(run, hall_url, settle or ended)

        return handler

    def new_clicked():
        manager.dismiss()
        return render(manager.visible_run(), hall_url, True)

    start.click(
        show_confirmation, inputs=form, outputs=[*confirm_parts, confirm_inputs]
    )
    not_now.click(hide_confirmation, outputs=confirm_parts)
    # A changed input cancels the notice, so Run it always matches what was shown.
    for control in form:
        control.change(hide_confirmation, outputs=confirm_parts, show_progress="hidden")
    run_it.click(run_clicked, inputs=form, outputs=[*confirm_parts, *view])
    new_research.click(new_clicked, outputs=view)
    timer.tick(refresh(False), outputs=view, show_progress="hidden")
    # No triggers and no inputs: runs once each time this page loads.
    gr.on(None, refresh(True), outputs=view, show_progress="hidden")
    return {
        "industry": industry,
        "company_count": company_count,
        "news_days": news_days,
        "risk": risk,
        "horizon": horizon,
        "error": error,
        "start": start,
        "confirm": confirm,
        "confirm_inputs": confirm_inputs,
        "run_it": run_it,
        "not_now": not_now,
        "setup": setup,
        "run_view": run_view,
        "workflow_section": workflow_section,
        "commentary_section": commentary_section,
        "results": results,
        "download": download,
        "new_research": new_research,
        "timer": timer,
        "title": title,
        "handlers": {
            "run": run_clicked,
            "tick": refresh(False),
            "load": refresh(True),
            "new": new_clicked,
        },
    }
