"""Offline tests for the Wayhall portal: registry, hall, routes and launcher.

Apps are built but never launched, so no server starts and no network, AWS or
LLM call can happen.
"""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

import run
from portal import app as portal_app
from portal.hall import door_html, hall_html
from portal.registry import ROOMS, Room, open_rooms
from portal.theme import HALL_CSS, build_theme

CLEAN_ENV = {
    k: v for k, v in os.environ.items() if k not in ("STOCK_PICKER_NEWS_DAYS",)
}


class RegistryTest(unittest.TestCase):
    def test_open_and_closed_rooms(self):
        self.assertEqual(
            [room.name for room in open_rooms()], ["Stock Lens", "Digital Twin"]
        )
        self.assertEqual(
            {room.name for room in ROOMS if room.status == "coming_soon"},
            {"QueryQuest"},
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


class HallTest(unittest.TestCase):
    def test_open_door_is_a_plain_link(self):
        # A normal link keeps the browser Back button working.
        html = hall_html()
        self.assertIn('<a class="wh-door" href="/stock-picker">', html)
        self.assertIn("Pick a door.", html)
        self.assertIn("by Mahantai", html)

    def test_coming_soon_doors_are_not_links(self):
        for room in ROOMS:
            if room.status == "coming_soon":
                html = door_html(room)
                with self.subTest(room.name):
                    self.assertNotIn("<a ", html)
                    self.assertIn('aria-disabled="true"', html)
                    self.assertIn("Coming soon", html)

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
            },
        )

    def test_room_page_shows_the_exit_button(self):
        app, _ = self._build()
        html = " ".join(
            str(b.value) for b in app.blocks.values() if isinstance(b, gr.HTML)
        )
        self.assertIn('<a class="sp-exit" href="/">', html)
        self.assertIn('<a class="wh-exit" href="/">', html)

    def test_css_combines_hall_and_room_styles(self):
        _, css = self._build()
        self.assertIn(".wh-hall", css)
        self.assertIn(".sp-room", css)
        self.assertIn(".dt-room", css)

    def test_launch_is_local_only(self):
        with (
            patch.dict(os.environ, CLEAN_ENV, clear=True),
            patch.object(gr.Blocks, "launch") as launch,
        ):
            portal_app.main()
        options = launch.call_args.kwargs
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
