"""Build and launch Wayhall: the hall at "/" and each open room at its route.

One Gradio app, one server and one address. Started by
``python run.py wayhall``, which loads the root ``.env`` first.
"""

import os

# Gradio reads this when it is imported; set it first so no usage data is sent.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import importlib
from pathlib import Path

import gradio as gr

from portal.blueprint import BLUEPRINT_CSS, build_blueprint
from portal.hall import build_hall
from portal.registry import ROOMS, open_rooms
from portal.room import ROOM_CSS
from portal.theme import HALL_CSS, build_theme

HALL_URL = "/"
# The door in the browser tab. Without it, every page shows the Gradio icon.
FAVICON = Path(__file__).with_name("favicon.png")


def build_portal() -> tuple[gr.Blocks, str]:
    """Return the app and the combined CSS (hall plus each room's own CSS)."""
    rooms = [(room, importlib.import_module(room.package)) for room in open_rooms()]
    with gr.Blocks(title="Wayhall", fill_width=True, analytics_enabled=False) as app:
        gr.Navbar(visible=False)  # Rooms are reached through doors, not tabs.
        build_hall()
    for room, package in rooms:
        with app.route(room.name, room.route, show_in_navbar=False):
            package.build_page(hall_url=HALL_URL)
    # An app outside Wayhall has no room here, but it can have this page.
    for room in ROOMS:
        if room.plan_url:
            plan = importlib.import_module(room.package).BLUEPRINT
            title = f"How {room.name} works"
            with app.route(title, room.plan_url, show_in_navbar=False):
                build_blueprint(plan, hall_url=HALL_URL)
    css = "\n".join(
        [HALL_CSS, ROOM_CSS, BLUEPRINT_CSS, *(package.CSS for _, package in rooms)]
    )
    return app, css


def login() -> tuple[str, str] | None:
    """Read WAYHALL_LOGIN, written as name:password. Empty means no login."""
    text = os.getenv("WAYHALL_LOGIN", "").strip()
    if not text:
        return None
    name, _, password = text.partition(":")
    if not name or not password:
        raise SystemExit("Write WAYHALL_LOGIN as name:password.")
    return name, password


def main() -> None:
    app, css = build_portal()
    access = login()
    print("Password:", "on" if access else "OFF, everyone can open Wayhall", flush=True)
    # Reachable from this machine only, unless GRADIO_SERVER_NAME opens it for the
    # front door. Without WAYHALL_LOGIN, anyone who gets in can spend AWS money.
    app.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME") or "127.0.0.1",
        auth=access,
        share=False,
        theme=build_theme(),
        css=css,
        favicon_path=FAVICON,
        footer_links=[],
    )
