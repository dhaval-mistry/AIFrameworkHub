"""The Stock Picker room: ``build_page()`` adds it to any ``gr.Blocks``.

This batch builds the setup screen and the paid-run confirmation. "Run it"
stays disabled until a later batch connects the research service, so nothing
on this page can start a paid AWS call yet.
"""

from html import escape

import gradio as gr

from portal.theme import logo_svg
from projects.stock_picker.ui.inputs import (
    COMPANY_CHOICES,
    HORIZON_CHOICES,
    INDUSTRIES,
    RISK_CHOICES,
    InputError,
    form_defaults,
    prepare_inputs,
)
from projects.stock_picker.ui.workflow import COLUMNS, Step

DISCLAIMER = "For learning only. Scores are rules of thumb, not investment advice."
CONFIRM_TEXT = (
    "**This run uses paid AWS calls.** "
    "Once it starts, requests already sent can't be cancelled."
)
RUN_PENDING_TEXT = (
    "Running research is not connected yet. It arrives in the next update."
)
# Wording depends on whether a main hall exists to return to.
LEAVE_TEXT_WITH_HALL = "You can leave the room while it works. It keeps going."
LEAVE_TEXT_STANDALONE = (
    "You can close this page while it works. "
    "It keeps going as long as the app is running."
)


def _icon(path: str, size: int = 22) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true"><path d="{path}"></path></svg>'
    )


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
        f'<span class="sp-step-icon">{_icon(step.icon)}</span>'
        f'<span class="sp-step-text"><strong>{escape(step.label)}</strong>'
        f"<span>{escape(step.agent)}</span></span></div>"
    )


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
    leave = LEAVE_TEXT_WITH_HALL if hall_url else LEAVE_TEXT_STANDALONE
    return (
        "<h2>How it works</h2>"
        f'<ol class="sp-flow">{"".join(stages)}</ol>'
        f'<p class="sp-leave">{leave}</p>'
    )


def show_confirmation(industry, company_count, news_days, risk, horizon):
    """Start research: check the inputs, then show the paid-run notice.

    Returns updates for (error message, Start button, confirmation group).
    The checked inputs are not used yet; a later batch passes them to the run.
    """
    try:
        prepare_inputs(industry, company_count, news_days, risk, horizon)
    except InputError as problem:
        return (
            gr.update(value=str(problem), visible=True),
            gr.update(visible=True),
            gr.update(visible=False),
        )
    return gr.update(visible=False), gr.update(visible=False), gr.update(visible=True)


def hide_confirmation():
    """Not now: hide the notice and keep the visitor's inputs as they are."""
    return gr.update(visible=False), gr.update(visible=True), gr.update(visible=False)


def build_page(hall_url: str | None = None) -> dict:
    """Add the Stock Picker room to the current ``gr.Blocks``.

    The Wayhall portal passes ``hall_url="/"`` to show the exit button.
    Returns the main components so tests can inspect them.
    """
    defaults = form_defaults()
    with gr.Column(elem_classes="sp-room"):
        gr.HTML(header_html(hall_url), padding=False)
        with gr.Column(elem_classes="sp-main"):
            gr.HTML(
                '<div class="sp-title"><span class="sp-title-door">'
                '<svg width="38" height="38" viewBox="0 0 24 24" fill="none" '
                'stroke="#FFFFFF" stroke-width="1.7" stroke-linecap="round" '
                'stroke-linejoin="round" aria-hidden="true">'
                '<path d="M4 20V13M10 20V9M16 20v-6M22 20H2M4 8l6-4 5 3 6-5"></path>'
                "</svg></span><div><h1>Stock Picker</h1><p>Researches companies in "
                "one industry and scores them on evidence</p></div></div>",
                padding=False,
            )
            with gr.Row(elem_classes="sp-cards"):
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
                        with gr.Row(elem_classes="sp-confirm-actions"):
                            # Disabled on purpose until the run is connected.
                            run_it = gr.Button(
                                "Run it", variant="primary", interactive=False
                            )
                            not_now = gr.Button("Not now", variant="secondary")
                        gr.Markdown(RUN_PENDING_TEXT, elem_classes="sp-pending")
                with gr.Column(scale=2, min_width=280, elem_classes="sp-aside"):
                    gr.HTML(workflow_html(hall_url), padding=False)
            gr.Markdown(DISCLAIMER, elem_classes="sp-disclaimer")

    form = [industry, company_count, news_days, risk, horizon]
    start.click(show_confirmation, inputs=form, outputs=[error, start, confirm])
    not_now.click(hide_confirmation, outputs=[error, start, confirm])
    return {
        "industry": industry,
        "company_count": company_count,
        "news_days": news_days,
        "risk": risk,
        "horizon": horizon,
        "error": error,
        "start": start,
        "confirm": confirm,
        "run_it": run_it,
        "not_now": not_now,
    }
