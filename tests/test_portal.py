"""Offline tests for the Wayhall portal: registry, hall, routes and launcher.

Apps are built but never launched, so no server starts and no network, AWS or
LLM call can happen.
"""

import os
import re
import unittest
from dataclasses import replace
from importlib import import_module
from unittest.mock import patch

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

import run
from portal import app as portal_app
from portal.blueprint import BLUEPRINT_CSS, Blueprint, Step, blueprint_html
from portal.hall import door_html, hall_html
from portal.registry import ROOMS, Room, open_rooms
from portal.theme import HALL_CSS, build_theme

CLEAN_ENV = {
    k: v for k, v in os.environ.items() if k not in ("STOCK_PICKER_NEWS_DAYS",)
}


class RegistryTest(unittest.TestCase):
    def test_open_rooms(self):
        self.assertEqual(
            [room.name for room in open_rooms()],
            ["Stock Lens", "Digital Twin", "QueryQuest", "Mahantai Journal"],
        )

    def test_open_rooms_have_a_route_and_package(self):
        routes = [room.route for room in open_rooms()]
        self.assertEqual(len(routes), len(set(routes)))
        for room in open_rooms():
            with self.subTest(room.name):
                self.assertTrue(room.route.startswith("/"))
                self.assertTrue(room.package)

    def test_closed_rooms_have_no_route(self):
        for room in ROOMS:
            if room.status != "open":
                self.assertIsNone(room.route)

    def test_every_open_door_leads_to_one_place(self):
        for room in ROOMS:
            if room.status == "open":
                with self.subTest(room.name):
                    self.assertNotEqual(bool(room.route), bool(room.url))


class HallTest(unittest.TestCase):
    def test_open_door_is_a_plain_link(self):
        # A normal link keeps the browser Back button working.
        html = hall_html()
        self.assertIn('<a class="wh-door" href="/stock-picker">', html)
        self.assertIn("Pick a door.", html)
        self.assertIn("by Mahantai", html)

    def test_coming_soon_doors_are_not_links(self):
        # Every room is open today, so use a made-up one.
        html = door_html(replace(ROOMS[0], status="coming_soon", route=None))
        self.assertNotIn("<a ", html)
        self.assertIn('aria-disabled="true"', html)
        self.assertIn("Coming soon", html)

    def test_door_to_another_app_opens_a_new_tab(self):
        html = door_html(next(room for room in ROOMS if room.name == "UNShaken"))
        self.assertIn('href="https://unshaken.mahantai.com" target="_blank"', html)
        self.assertIn(
            'Plan and log your workouts. Open the door (opens a new tab)"', html
        )
        # Its "How it works" page is here, in Wayhall.
        self.assertIn('href="/unshaken-how-it-works"', html)
        # Doors to our own rooms stay in the same tab.
        self.assertNotIn("_blank", door_html(replace(ROOMS[0], has_plan=False)))

    def test_door_text_is_escaped(self):
        room = Room(
            name="<b>X</b>",
            tagline='"&"',
            color="#000",
            frame_color="#fff",
            icon="M0 0",
            status="coming_soon",
        )
        html = door_html(room)
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", html)
        self.assertNotIn("<b>X</b>", html)


class PortalTest(unittest.TestCase):
    def _build(self):
        with patch.dict(os.environ, CLEAN_ENV, clear=True):
            return portal_app.build_portal()

    def test_one_app_with_the_hall_and_a_room_route(self):
        app, _ = self._build()
        self.assertIsInstance(app, gr.Blocks)
        paths = {path: name for path, name, _ in app.pages}
        self.assertEqual(
            paths,
            {
                "": "Home",
                "stock-picker": "Stock Lens",
                "digital-twin": "Digital Twin",
                "query-quest": "QueryQuest",
                "journal": "Mahantai Journal",
                "stock-picker-how-it-works": "How Stock Lens works",
                "digital-twin-how-it-works": "How Digital Twin works",
                "query-quest-how-it-works": "How QueryQuest works",
                "unshaken-how-it-works": "How UNShaken works",
            },
        )

    def test_room_page_shows_the_exit_button(self):
        app, _ = self._build()
        html = " ".join(
            str(b.value) for b in app.blocks.values() if isinstance(b, gr.HTML)
        )
        self.assertIn('<a class="sp-exit" href="/">', html)
        self.assertIn('<a class="wh-exit" href="/">', html)

    def test_plan_links_open_a_page_that_exists(self):
        app, _ = self._build()
        paths = {"/" + path for path, _, _ in app.pages}
        html = " ".join(
            str(b.value) for b in app.blocks.values() if isinstance(b, gr.HTML)
        )
        for room in ROOMS:
            if room.plan_url:
                with self.subTest(room.name):
                    self.assertIn(room.plan_url, paths)
                    # Under the door, and in the top bar when it has a room here.
                    links = 2 if room.route else 1
                    self.assertEqual(html.count(f'href="{room.plan_url}"'), links)

    def test_css_combines_hall_and_room_styles(self):
        _, css = self._build()
        self.assertIn(".wh-hall", css)
        self.assertIn(".sp-room", css)
        self.assertIn(".dt-room", css)
        self.assertIn(".qq-room", css)
        self.assertIn(".mj-room", css)

    def test_launch_is_local_only(self):
        with (
            patch.dict(os.environ, CLEAN_ENV, clear=True),
            patch.object(gr.Blocks, "launch") as launch,
        ):
            portal_app.main()
        options = launch.call_args.kwargs
        self.assertTrue(options["favicon_path"].is_file())
        self.assertEqual(options["server_name"], "127.0.0.1")
        self.assertIs(options["share"], False)


class ThemeTest(unittest.TestCase):
    def test_light_mode_only(self):
        theme = build_theme()
        self.assertEqual(theme.body_background_fill_dark, theme.body_background_fill)
        self.assertEqual(theme.body_text_color_dark, theme.body_text_color)

    def test_hall_css_is_scoped(self):
        for line in HALL_CSS.splitlines():
            if "{" not in line or line.lstrip().startswith(("@media", "/*")):
                continue
            for selector in line.split("{")[0].split(","):
                selector = selector.strip()
                if selector:
                    with self.subTest(selector):
                        self.assertTrue(
                            selector.startswith((".wh-hall", "body:has(.wh-hall)")),
                            selector,
                        )


class BlueprintTest(unittest.TestCase):
    def test_text_is_escaped_and_services_sit_beside_their_step(self):
        plan = Blueprint(
            project="<b>X</b>",
            room_url="/x",
            summary="S",
            pattern="P",
            parts_title="Parts",
            teamwork="T",
            steps=(
                Step("First", "agent", "Thinks", service="Model", role="Thinks hard."),
                Step("Second", "code", "Checks"),
            ),
            result="Answer",
            result_note="Done",
            note="N",
            materials=(("Python", "Runs it"),),
            decisions=(("Simple", "Easy to read"),),
            code_url="https://example.com",
            sheet="X-01",
            date="2026",
        )
        html = blueprint_html(plan)
        self.assertNotIn("<b>X</b>", html)
        # Steps start on row 4, and a service shares the row of its step.
        self.assertEqual(html.count('style="--row: 4"'), 2)
        self.assertEqual(html.count('style="--row: 5"'), 1)
        # Rooms hide every <footer>, so the title block must not be one.
        self.assertNotIn("<footer", html)
        # The model an agent calls is a service, never drawn as an agent.
        self.assertIn('wh-map-service wh-plan-aws" style="--row: 4"', html)
        self.assertIn("Thinks hard.", html)
        # One agent is not a team.
        self.assertNotIn("wh-map-team", html)
        self.assertIn("</i>AWS service", html)
        # The server Wayhall runs on today.
        self.assertIn("Shared front door", html)
        self.assertIn("Docker on a shared AWS server", html)
        self.assertIn("Access by a limited AWS key", html)

    def test_agents_working_together_share_one_row_and_one_team(self):
        html = blueprint_html(import_module("projects.stock_picker.ui").BLUEPRINT)
        self.assertEqual(html.count('class="wh-map-team"'), 1)
        self.assertIn("wh-map-wide", html)
        for agent in ("Finance", "Market", "Risk"):
            self.assertRegex(html, rf"\d\. {agent}</strong>")
        self.assertIn("not investment advice", html)

    def test_separate_app_names_its_own_parts(self):
        room = next(room for room in ROOMS if room.name == "UNShaken")
        plan = import_module(room.package).BLUEPRINT
        html = blueprint_html(plan)
        self.assertEqual(plan.room_url, room.url)
        for text in ("UNShaken<span>", "Outside services<span>", "Each one has"):
            self.assertIn(text, html)
        self.assertIn("</i>Part of UNShaken", html)
        self.assertIn("</i>Outside service<", html)
        # Words that are true only for the rooms inside Wayhall.
        for text in ("Wayhall server", "AWS AI services", "AWS key", "Python code"):
            self.assertNotIn(text, html)

    def test_css_is_scoped(self):
        for selector in re.findall(r"^([^\s@/}][^{]*)\{", BLUEPRINT_CSS, re.MULTILINE):
            for part in selector.split(","):
                with self.subTest(part):
                    self.assertTrue(part.strip().startswith(".wh-plan"))


class LauncherTest(unittest.TestCase):
    def test_wayhall_target_launches_the_portal(self):
        with (
            patch.object(run, "load_environment"),
            patch.object(run.os, "chdir"),
            patch("portal.app.main") as launch,
        ):
            run.main(["wayhall"])
        launch.assert_called_once_with()

    def test_wayhall_target_rejects_arguments(self):
        with (
            patch.object(run, "load_environment"),
            patch.object(run.os, "chdir"),
            self.assertRaises(SystemExit),
        ):
            run.main(["wayhall", "--share"])


if __name__ == "__main__":
    unittest.main()
