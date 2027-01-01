"""The "How it works" pages, drawn like an architect's blueprint.

This file knows how to draw. Each project supplies its own facts as a
``Blueprint`` (see projects/query_quest/ui/how_it_works.py), so every project
gets the same look and only the content differs.
"""

from dataclasses import dataclass
from html import escape
from typing import Literal
from urllib.parse import quote

import gradio as gr

from portal.room import room_header_html


@dataclass(frozen=True)
class Step:
    """One box inside the server, and the outside service it calls, if any.

    An agent is the part that has a job. The model or search it calls is a
    service, so the two are always drawn as separate boxes.
    """

    name: str
    kind: Literal["agent", "assistant", "code"]
    does: str = ""  # A few words inside the box.
    service: str = ""  # Drawn beside the step, or attached below it on a phone.
    service_note: str = ""
    role: str = ""  # Its responsibility, listed below the map.
    together: tuple["Step", ...] = ()  # Agents that work at the same time.


@dataclass(frozen=True)
class Blueprint:
    project: str
    room_url: str
    summary: str
    pattern: str  # The kind of solution, such as "Multi-agent system".
    parts_title: str  # Heading above the list of responsibilities.
    teamwork: str  # How the parts work together.
    steps: tuple[Step, ...]  # In the order they run.
    result: str  # What the visitor gets back.
    result_note: str
    note: str  # Written on the dimension line under the map.
    materials: tuple[tuple[str, str], ...]  # (library or service, what it does here)
    decisions: tuple[tuple[str, str], ...]  # (choice, reason)
    code_url: str
    sheet: str
    date: str
    team: str = "Agent team"  # Label on the frame around several agents.
    # The defaults fit a room in Wayhall. A separate app names its own parts.
    server: str = "Wayhall server"
    services: str = "AWS AI services"
    services_note: str = "Access by a limited AWS key"
    code_label: str = "Python code"  # In the legend.
    service_label: str = "AWS service"  # In the legend.


def _box(name: str, note: str, classes: str, row: int) -> str:
    small = f"<span>{escape(note)}</span>" if note else ""
    return (
        f'<div class="wh-map-box {classes}" style="--row: {row}">'
        f"<strong>{escape(name)}</strong>{small}</div>"
    )


def _map(plan: Blueprint) -> str:
    """The architecture map: visitor, server and the services it calls.

    It is HTML, not a picture, so the text stays readable on a phone. ``--row``
    lines a service up with its step on a wide screen; phones ignore it.
    """
    # Rows 1 to 3 are the same for every project: browser, front door, server name.
    title_row, last_row = 3, 3 + len(plan.steps)
    boxes, agent_rows = [], []
    for row, step in enumerate(plan.steps, start=title_row + 1):
        arrow = "" if row == title_row + 1 else " wh-map-next"
        classes = f"wh-map-step wh-plan-{step.kind}{arrow}"
        if step.together:
            members = "".join(
                _box(each.name, each.does, f"wh-plan-{each.kind}", row)
                for each in step.together
            )
            box = (
                f'<div class="wh-map-box wh-map-together {classes}" style="--row: {row}">'
                f"<span>{escape(step.name)}</span><div>{members}</div></div>"
            )
        else:
            box = _box(step.name, step.does, classes, row)
        if step.service:
            box += _box(
                step.service, step.service_note, "wh-map-service wh-plan-aws", row
            )
        boxes.append(box)
        if step.kind == "agent":
            agent_rows.append(row)
    team_panel = ""
    if len(agent_rows) > 1:
        # One frame from the first agent to the last, with any code between them.
        first, last = agent_rows[0], agent_rows[-1]
        start, end = first - title_row - 1, last - title_row
        team = "".join(boxes[start:end])
        label = escape(plan.team, quote=True)
        boxes[start:end] = [
            f'<div class="wh-map-team" data-label="{label}">{team}</div>'
        ]
        team_panel = (
            f'<div class="wh-map-panel wh-map-team-panel" data-label="{label}" '
            f'style="--row: {first} / {last + 1}"></div>'
        )
    inside = "".join(boxes)
    browser = _box("Your browser", "", "wh-map-person", 1)
    front_door = _box(
        "Shared front door", "Secure web address", "wh-map-person wh-map-next", row=2
    )
    panel_rows = f"--row: {title_row} / {last_row + 1}"
    wide = " wh-map-wide" if any(step.together for step in plan.steps) else ""
    used = {step.kind for step in plan.steps} | {"aws"}
    kinds = {
        "agent": "Agent",
        "assistant": "AI assistant",
        "code": plan.code_label,
        "aws": plan.service_label,
    }
    legend = "".join(
        f'<li><i class="wh-plan-{kind}"></i>{escape(label)}</li>'
        for kind, label in kinds.items()
        if kind in used
    )
    return (
        f'<div class="wh-map{wide}">{browser}{front_door}'
        f'<div class="wh-map-panel" style="{panel_rows}"></div>'
        f'<div class="wh-map-panel wh-map-aws" style="{panel_rows}"></div>{team_panel}'
        '<div class="wh-map-server">'
        f'<p class="wh-map-title wh-map-next">{escape(plan.server)}'
        "<span>Docker on a shared AWS server</span></p>"
        f'<p class="wh-map-title wh-map-aws">{escape(plan.services)}'
        f"<span>{escape(plan.services_note)}</span></p>{inside}</div>"
        f'<div class="wh-map-return" style="--row: 1 / {last_row + 1}">'
        f"{_box(plan.result, plan.result_note, 'wh-map-person', 1)}</div></div>"
        f'<p class="wh-plan-measure"><span>{escape(plan.note)}</span></p>'
        f'<ul class="wh-plan-legend" aria-label="Legend">{legend}</ul>'
    )


def blueprint_html(plan: Blueprint) -> str:
    materials = "".join(
        f"<div><dt>{escape(name)}</dt><dd>{escape(job)}</dd></div>"
        for name, job in plan.materials
    )
    decisions = "".join(
        f"<li><strong>{escape(choice)}</strong> {escape(reason)}</li>"
        for choice, reason in plan.decisions
    )
    agents = "".join(
        f"<li><strong>{escape(step.name)}</strong> {escape(step.role)}</li>"
        for group in plan.steps
        for step in (group.together or (group,))
        if step.role
    )
    project = escape(plan.project)
    code_url = escape(plan.code_url, quote=True)
    return (
        '<article class="wh-plan-sheet">'
        f'<p class="wh-plan-label">How it works</p><h1>{project}</h1>'
        f'<p class="wh-plan-summary">{escape(plan.summary)}</p>'
        f'<p class="wh-plan-pattern">{escape(plan.pattern)}</p>'
        f"<section><h2>Architecture</h2>{_map(plan)}</section>"
        f"<section><h2>{escape(plan.parts_title)}</h2>"
        f'<ul class="wh-plan-why wh-plan-agents">{agents}</ul>'
        f'<p class="wh-plan-teamwork">{escape(plan.teamwork)}</p></section>'
        f'<section><h2>Materials</h2><dl class="wh-plan-materials">{materials}</dl></section>'
        f'<section><h2>Why it is built this way</h2><ul class="wh-plan-why">{decisions}</ul></section>'
        # Not a <footer>: rooms hide that element to remove Gradio's own.
        '<div class="wh-plan-footer"><p class="wh-plan-links">'
        f'<a href="{escape(plan.room_url, quote=True)}">Open {project}</a>'
        f'<a href="{code_url}" target="_blank" rel="noopener">See the code on GitHub ↗</a></p>'
        '<dl class="wh-plan-stamp">'
        f"<div><dt>Project</dt><dd>{project}</dd></div>"
        "<div><dt>Drawn by</dt><dd>Mahantai</dd></div>"
        f"<div><dt>Sheet</dt><dd>{escape(plan.sheet)}</dd></div>"
        f"<div><dt>Date</dt><dd>{escape(plan.date)}</dd></div></dl></div></article>"
    )


def build_blueprint(plan: Blueprint, hall_url: str | None = None) -> None:
    with gr.Column(elem_classes=["wh-room", "wh-plan"]):
        gr.HTML(room_header_html(hall_url), padding=False)
        gr.HTML(blueprint_html(plan), padding=False)


INK = "#1E3A8A"  # Blueprint blue, used for lines and headings.
LINE = "#7FA3E6"
MONO = "ui-monospace, 'Cascadia Mono', Consolas, Menlo, monospace"


def _tools_url(width: int, height: int, shapes: str) -> str:
    """Faint drawing tools as an SVG that CSS can use, with no image files."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" fill="none" '
        'stroke="#A9C2EF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f"{shapes}</svg>"
    )
    return f'url("data:image/svg+xml,{quote(svg)}")'


COMPASS = (
    '<circle cx="46" cy="20" r="9"/><circle cx="46" cy="20" r="2"/>'
    '<path d="M46 11V2M41 28L12 122l-2 12 9-8L48 34M51 28l29 94 2 12-9-8L44 34M26 82q20 12 40 0"/>'
)
SET_SQUARE = (
    '<path d="M0 0V130H130ZM26 62V104H68ZM0 22h7M0 42h7M0 62h7M0 82h7M0 102h7"/>'
)
PENCIL = '<path d="M0 0H120L146 10 120 20H0ZM16 0V20M120 0V20M16 10H120M138 7v6"/>'
# The marks along the ruler; every fourth one is longer.
RULER_MARKS = "".join(f"M{12 * i} 0v{9 if i % 4 else 16}" for i in range(1, 25))
RULER = f'<rect width="300" height="38" rx="3"/><path d="{RULER_MARKS}"/>'

DESK_TOOLS = _tools_url(
    360,
    150,
    f'<g transform="translate(6 10)">{SET_SQUARE}</g>'
    f'<g transform="translate(110 78) rotate(-24)">{PENCIL}</g>'
    f'<g transform="translate(262 6)">{COMPASS}</g>',
)
PHONE_TOOLS = _tools_url(92, 140, COMPASS)
RULER_TOOL = _tools_url(
    320, 80, f'<g transform="translate(8 36) rotate(-5)">{RULER}</g>'
)

# Uses the shared room frame, so every rule starts with .wh-plan.
BLUEPRINT_CSS = f"""
.wh-plan {{
  --room-color: {INK}; --room-color-light: #CFE0FF;
  background-color: #F1F6FF !important;
  background-image:
    linear-gradient(#D3E1FA 1px, transparent 1px), linear-gradient(90deg, #D3E1FA 1px, transparent 1px),
    linear-gradient(#E4EDFC 1px, transparent 1px), linear-gradient(90deg, #E4EDFC 1px, transparent 1px) !important;
  background-size: 80px 80px, 80px 80px, 16px 16px, 16px 16px !important;
}}
.wh-plan .wh-plan-sheet {{
  position: relative; max-width: 1160px; margin: 32px auto; padding: 32px; box-sizing: border-box;
  width: calc(100% - 32px); border: 1px solid {LINE}; outline: 1px solid {LINE}; outline-offset: 5px;
  display: flex; flex-direction: column; gap: 32px; font-size: 16px; line-height: 1.5;
}}
.wh-plan h1 {{
  margin: -28px 0 0; font-family: Manrope, system-ui, sans-serif; font-weight: 800; color: {INK};
  font-size: clamp(32px, 4vw, 46px); line-height: 1.05; letter-spacing: -0.035em;
}}
.wh-plan h2 {{
  margin: 0 0 20px; padding-bottom: 6px; border-bottom: 1px solid {LINE};
  font-family: Manrope, system-ui, sans-serif; font-size: 20px; font-weight: 700; color: {INK};
}}
.wh-plan p, .wh-plan dl, .wh-plan dd, .wh-plan ul {{ margin: 0; padding: 0; }}
.wh-plan li {{ margin: 0; }}
.wh-plan .wh-plan-label, .wh-plan .wh-plan-measure, .wh-plan .wh-plan-legend, .wh-plan dt {{ font-family: {MONO}; }}
.wh-plan .wh-plan-label {{ color: #2F55A8; font-size: 14px; }}
.wh-plan .wh-plan-summary {{ margin-top: -20px; max-width: 600px; font-size: 18px; }}
.wh-plan .wh-plan-pattern {{
  align-self: flex-start; margin-top: -16px; padding: 6px 14px; border: 1.5px solid {INK}; background: #CFE0FF;
  font-weight: 600; font-size: 15px; color: {INK};
}}

/* Drawing tools lie on the paper, only where there is no text. */
.wh-plan .wh-plan-sheet::before {{
  content: ""; position: absolute; top: 14px; right: 16px; width: 46px; height: 70px; pointer-events: none;
  background: {PHONE_TOOLS} center / contain no-repeat;
}}

/* The map on a phone: one column, with each service attached under its step. */
.wh-plan .wh-map {{ --gap: 30px; display: grid; gap: var(--gap); max-width: 440px; margin: 0 auto; }}
.wh-plan .wh-map-box {{
  position: relative; box-sizing: border-box; min-width: 0; padding: 10px 12px; border: 1.5px solid {INK};
  background-color: #FFFFFF; text-align: center; display: flex; flex-direction: column; justify-content: center;
}}
.wh-plan .wh-map-box strong, .wh-plan .wh-map-title {{
  font-family: Manrope, system-ui, sans-serif; font-weight: 700; font-size: 16px; line-height: 1.3;
}}
.wh-plan .wh-map-box span, .wh-plan .wh-map-title span {{
  display: block; font: 400 14px/1.4 Inter, system-ui, sans-serif; color: #2B4A8F;
}}
.wh-plan .wh-map-person {{ border-style: dashed; }}
.wh-plan .wh-plan-code {{ background-color: #FFFFFF; }}
.wh-plan .wh-plan-agent, .wh-plan .wh-plan-assistant {{ background-color: #CFE0FF; }}
.wh-plan .wh-plan-aws {{ background-color: #FFE9C7; }}
.wh-plan .wh-map-title {{ position: relative; text-align: center; color: {INK}; }}
.wh-plan .wh-map-panel, .wh-plan .wh-map-title.wh-map-aws {{ display: none; }}
.wh-plan .wh-map-server {{
  display: grid; gap: var(--gap); padding: 14px; border: 1.5px solid {INK}; background: rgba(255, 255, 255, .6);
}}
.wh-plan .wh-map-title.wh-map-aws + .wh-map-step {{ margin-top: -16px; }}
.wh-plan .wh-map-service {{ margin: calc(-1.5px - var(--gap)) 14px 0; padding: 7px 10px; border-style: dashed; border-top-style: solid; }}
.wh-plan .wh-map-service strong {{ font-size: 14px; }}/* Agents that work at the same time stand side by side, on phones too. */
.wh-plan .wh-map-together {{ background-color: #FFFFFF; padding: 8px !important; }}
.wh-plan .wh-map-together > div {{ display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 8px; margin-top: 6px; }}
.wh-plan .wh-map-together .wh-map-box {{ padding: 8px 2px; }}
.wh-plan .wh-map-together .wh-map-box strong {{ font-size: 13px; }}

/* The dashed frame around the agents. It is drawn around them, so nothing moves. */
.wh-plan .wh-map-team {{ position: relative; display: grid; gap: var(--gap); }}
.wh-plan .wh-map-team::before {{ content: ""; position: absolute; inset: -11px -8px; border: 1.5px dashed #2F55A8; }}
.wh-plan .wh-map-team::after, .wh-plan .wh-map-team-panel::after {{
  content: attr(data-label); position: absolute; left: 2px; top: -20px; padding: 0 5px;
  background: #F8FAFF; font: 600 12px/18px {MONO}; color: #2F55A8;
}}

/* Every arrow is drawn upwards from the box it points to. */
.wh-plan .wh-map-next::before, .wh-plan .wh-map-return::before {{
  content: ""; position: absolute; left: calc(50% - .75px); bottom: calc(100% + 3px); width: 1.5px; height: calc(var(--gap) - 3px); background: {INK};
}}
.wh-plan .wh-map-next::after, .wh-plan .wh-map-return::after {{
  content: ""; position: absolute; left: calc(50% - 5px); bottom: calc(100% + 1.5px); border: 5px solid transparent;
  border-top: 9px solid {INK}; border-bottom: 0;
}}
.wh-plan .wh-map-title.wh-map-next::before, .wh-plan .wh-map-title.wh-map-next::after {{ margin-bottom: 14px; }}
.wh-plan .wh-map-return {{ position: relative; }}

/* The note sits on a dimension line, like a measurement on a plan. */
.wh-plan .wh-plan-measure {{
  margin-top: 36px; display: flex; align-items: center; justify-content: center; gap: 12px; font-size: 13px; color: {INK}; text-align: center;
}}
.wh-plan .wh-plan-legend {{ list-style: none; margin-top: 16px; display: flex; flex-wrap: wrap; justify-content: center; gap: 8px 20px; font-size: 13px; }}
.wh-plan .wh-plan-legend li {{ display: flex; align-items: center; gap: 8px; }}
.wh-plan .wh-plan-legend i {{ width: 18px; height: 12px; box-sizing: border-box; border: 1.5px solid {INK}; }}

.wh-plan .wh-plan-materials {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); column-gap: 32px; }}
.wh-plan .wh-plan-materials div {{ padding: 8px 0; border-bottom: 1px dashed {LINE}; }}
.wh-plan .wh-plan-materials dt {{ font-size: 14px; font-weight: 600; color: {INK}; }}
.wh-plan .wh-plan-why {{ list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: 16px 32px; }}
.wh-plan .wh-plan-why strong {{ display: block; }}
.wh-plan .wh-plan-agents li {{ padding-left: 14px; border-left: 4px solid #CFE0FF; }}
.wh-plan .wh-plan-teamwork {{ margin-top: 20px; }}

.wh-plan .wh-plan-footer {{ display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-end; justify-content: space-between; }}
.wh-plan .wh-plan-links {{ display: flex; flex-wrap: wrap; gap: 0 24px; }}
.wh-plan .wh-plan-links a {{ padding: 10px 0; font-weight: 600; color: {INK} !important; text-decoration: underline; text-underline-offset: 4px; }}
.wh-plan a:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 3px; }}
.wh-plan .wh-plan-stamp {{ display: grid; grid-template-columns: repeat(2, auto); border: 1.5px solid {INK}; background: #FFFFFF; }}
.wh-plan .wh-plan-stamp div {{ padding: 6px 16px; border: 0.5px solid {LINE}; }}
.wh-plan .wh-plan-stamp dt {{ font-size: 12px; color: #2F55A8; }}
.wh-plan .wh-plan-stamp dd {{ font-size: 14px; font-weight: 600; }}

@media (max-width: 640px) {{ .wh-plan .wh-plan-sheet {{ margin: 20px auto; padding: 22px 16px; }} }}

/* The map on a tablet or computer: result, server and AWS side by side. */
@media (min-width: 740px) {{
  .wh-plan .wh-map {{
    --side: 40px; max-width: 900px; column-gap: var(--side);
    grid-template-columns: minmax(124px, 1fr) minmax(0, 1.8fr) minmax(0, 1.6fr);
  }}
  .wh-plan .wh-map-wide {{ grid-template-columns: minmax(110px, 1fr) minmax(0, 2.8fr) minmax(0, 1.6fr); }}
  .wh-plan .wh-map-server, .wh-plan .wh-map-team {{ display: contents; }}
  .wh-plan .wh-map-team::before, .wh-plan .wh-map-team::after {{ display: none; }}
  .wh-plan .wh-map > *, .wh-plan .wh-map-server > *, .wh-plan .wh-map-team > * {{ grid-row: var(--row); grid-column: 2; }}
  .wh-plan .wh-map-panel {{ display: block; margin-bottom: -16px; border: 1.5px solid {INK}; background: rgba(255, 255, 255, .6); }}
  .wh-plan .wh-map-title {{ --row: 3; padding-top: 12px; }}
  .wh-plan .wh-map-title.wh-map-next::before, .wh-plan .wh-map-title.wh-map-next::after {{ margin-bottom: 0; }}
  .wh-plan .wh-map-title.wh-map-aws {{ display: block; }}
  .wh-plan .wh-map > .wh-map-aws, .wh-plan .wh-map-server > .wh-map-aws, .wh-plan .wh-map-server .wh-map-service {{ grid-column: 3; }}
  .wh-plan .wh-map-team-panel {{ position: relative; margin: -11px 7px; border: 1.5px dashed #2F55A8; background: none; }}
  .wh-plan .wh-map-team-panel::after {{ left: 6px; top: -10px; }}
  .wh-plan .wh-map-step, .wh-plan .wh-map-service {{ margin: 0 16px; padding: 10px 8px; min-height: 66px; border-style: solid; }}
  .wh-plan .wh-map-service strong {{ font-size: 16px; }}
  /* A two-way arrow: the step asks and the service answers. */
  .wh-plan .wh-map-service::before {{
    content: ""; position: absolute; right: calc(100% + 2px); top: calc(50% - 5px); height: 10px; width: calc(var(--side) + 28px); background: {INK};
    clip-path: polygon(0 50%, 9px 0, 9px 42%, calc(100% - 9px) 42%, calc(100% - 9px) 0, 100% 50%, calc(100% - 9px) 100%, calc(100% - 9px) 58%, 9px 58%, 9px 100%);
  }}
  /* The way back: from the last step, through the result, up to the browser. */
  .wh-plan .wh-map > .wh-map-return {{ grid-column: 1; margin-top: 22px; height: calc(100% - 55px); display: flex; flex-direction: column; justify-content: center; }}
  .wh-plan .wh-map-return::before {{
    left: 50%; right: calc(-1 * var(--side) - 16px); top: 0; bottom: 0; width: auto; height: auto; background: none; border: 1.5px solid {INK}; border-right: 0;
    clip-path: polygon(0 0, calc(100% - 18px) 0, calc(100% - 18px) 50%, 100% 50%, 100% 100%, 0 100%);
  }}
  .wh-plan .wh-map-return::after {{
    left: auto; bottom: auto; top: -4.25px; right: calc(-1 * var(--side) + 1px); border: 5px solid transparent; border-left: 9px solid {INK}; border-right: 0;
  }}
  .wh-plan .wh-plan-measure::before, .wh-plan .wh-plan-measure::after {{
    content: ""; flex: 1; height: 10px; border: 0 solid {LINE};
    background: linear-gradient({LINE}, {LINE}) center / 100% 1px no-repeat;
  }}
  .wh-plan .wh-plan-measure::before {{ border-left-width: 1px; }}
  .wh-plan .wh-plan-measure::after {{ border-right-width: 1px; }}
}}

/* A computer has room for the full set of tools. */
@media (min-width: 1040px) {{
  .wh-plan .wh-plan-sheet::before {{ top: 24px; right: 28px; width: 360px; height: 150px; background-image: {DESK_TOOLS}; }}
  .wh-plan .wh-plan-footer::before {{
    content: ""; order: 1; width: 300px; height: 76px; pointer-events: none; background: {RULER_TOOL} center / contain no-repeat;
  }}
  .wh-plan .wh-plan-stamp {{ order: 2; }}
}}
"""
