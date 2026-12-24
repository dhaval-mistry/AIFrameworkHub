"""The list of rooms in Wayhall. Adding a project means adding one entry here.

The portal holds no project logic. An open room names the Python package that
provides ``build_page(hall_url)`` and ``CSS``; the portal imports it lazily.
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


@dataclass(frozen=True)
class Room:
    name: str
    tagline: str
    color: str  # Door colour.
    frame_color: str  # Lighter colour seen behind the door when it opens.
    icon: str
    status: Literal["open", "coming_soon"]
    route: str | None = None  # Address of the room, for open rooms only.
    package: str | None = None  # Package exporting build_page and CSS.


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
    ),
)


def open_rooms() -> list[Room]:
    return [room for room in ROOMS if room.status == "open"]
