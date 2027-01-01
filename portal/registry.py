"""The list of rooms in Wayhall. Adding a project means adding one entry here.

The portal holds no project logic. An open room names the Python package that
provides ``build_page(hall_url)`` and ``CSS``; the portal imports it lazily.
A door to an app that runs somewhere else has a ``url`` and no room. It may still
have a "How it works" page here.
"""

from dataclasses import dataclass
from typing import Literal

# Simple line icons (24x24 SVG paths), drawn white on each door.
CHART_ICON = "M4 20V13M10 20V9M16 20v-6M22 20H2M4 8l6-4 5 3 6-5"
PEOPLE_ICON = (
    "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M2 21a7 7 0 0 1 14 0"
    "M16 3.5a4 4 0 0 1 0 7M18 14.5a7 7 0 0 1 4 6.5"
)
SEARCH_ICON = "M10.5 18a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15M16 16l5 5"
DUMBBELL_ICON = "M2 10v4M5.5 6v12M18.5 6v12M22 10v4M5.5 12h13"
BOOK_ICON = "M12 6v14M12 6C9 4 5.5 4 2 5v14c3.5-1 7-1 10 1M12 6c3-2 6.5-2 10-1v14c-3.5-1-7-1-10 1"


@dataclass(frozen=True)
class Room:
    name: str
    tagline: str
    color: str  # Door colour.
    frame_color: str  # Lighter colour seen behind the door when it opens.
    icon: str
    status: Literal["open", "coming_soon"]
    route: str | None = None  # Address of the room, for open rooms only.
    # Exports build_page and CSS. For an outside app, only BLUEPRINT.
    package: str | None = None
    url: str | None = None  # Web address of an app outside Wayhall.
    has_plan: bool = False  # True when the package also exports BLUEPRINT.

    @property
    def plan_url(self) -> str | None:
        """Address of the "How it works" page. Gradio allows no slash inside it."""
        if not self.has_plan:
            return None
        start = self.route or "/" + self.name.lower().replace(" ", "-")
        return f"{start}-how-it-works"


ROOMS = (
    Room(
        # Display name only; the folder, route and task names stay stock_picker.
        name="Stock Lens",
        tagline="Research one stock on evidence",
        color="#2563EB",
        frame_color="#CFE0FF",
        icon=CHART_ICON,
        status="open",
        route="/stock-picker",
        package="projects.stock_picker.ui",
        has_plan=True,
    ),
    Room(
        name="Digital Twin",
        tagline="Chat with my AI self",
        color="#3730A3",
        frame_color="#D5D8FF",
        icon=PEOPLE_ICON,
        status="open",
        route="/digital-twin",
        package="projects.digital_twin.ui",
        has_plan=True,
    ),
    Room(
        name="QueryQuest",
        tagline="Search with sources",
        color="#0F766E",
        frame_color="#BFF0E7",
        icon=SEARCH_ICON,
        status="open",
        route="/query-quest",
        package="projects.query_quest.ui",
        has_plan=True,
    ),
    Room(
        name="Mahantai Journal",
        tagline="Read or watch my stories",
        color="#B45309",
        frame_color="#FDE3C4",
        icon=BOOK_ICON,
        status="open",
        route="/journal",
        package="projects.journal.ui",
    ),
    Room(
        name="UNShaken",
        tagline="Plan and log your workouts",
        color="#BE185D",
        frame_color="#FBCFE8",
        icon=DUMBBELL_ICON,
        status="open",
        url="https://unshaken.mahantai.com",
        package="projects.unshaken.how_it_works",
        has_plan=True,
    ),
)


def open_rooms() -> list[Room]:
    """The open rooms inside Wayhall. A door to another app has no room here."""
    return [room for room in ROOMS if room.status == "open" and room.route]
