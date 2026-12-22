"""The main hall: one door per project in the registry."""

from html import escape

import gradio as gr

from portal.registry import ROOMS, Room
from portal.theme import logo_svg


def _door_body(room: Room) -> str:
    icon = (
        '<svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f'<path d="{escape(room.icon, quote=True)}"></path></svg>'
    )
    return (
        f'<span class="wh-frame" style="background: {room.frame_color}">'
        f'<span class="wh-leaf" style="background: {room.color}">{icon}'
        f'<span class="wh-knob" style="background: {room.frame_color}"></span></span></span>'
    )


def door_html(room: Room) -> str:
    """An open room is a plain link, so the browser Back button just works."""
    name, tagline = escape(room.name), escape(room.tagline)
    if room.status == "open" and room.route:
        return (
            f'<li><a class="wh-door" href="{escape(room.route, quote=True)}">'
            f'{_door_body(room)}<span class="wh-label"><strong>{name}</strong>'
            f'<span>{tagline}</span><span class="wh-enter">Open the door →</span>'
            "</span></a></li>"
        )
    return (
        f'<li><div class="wh-door wh-soon" aria-disabled="true">'
        f'{_door_body(room)}<span class="wh-label"><strong>{name}</strong>'
        f'<span>{tagline}</span><span class="wh-badge">Coming soon</span>'
        "</span></div></li>"
    )


def hall_html(rooms=ROOMS) -> str:
    doors = "".join(door_html(room) for room in rooms)
    return (
        '<div class="wh-page">'
        '<header class="wh-brand">'
        f'<span class="wh-logo">{logo_svg()}Wayhall</span>'
        '<span class="wh-by">by Mahantai</span></header>'
        '<div class="wh-intro"><h1>Pick a door.</h1>'
        "<p>Behind each one is a small AI project you can try right away.</p></div>"
        f'<ul class="wh-doors" aria-label="Projects">{doors}</ul></div>'
    )


def build_hall() -> None:
    with gr.Column(elem_classes="wh-hall"):
        gr.HTML(hall_html(), padding=False)
