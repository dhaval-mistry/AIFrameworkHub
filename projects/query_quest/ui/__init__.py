"""The QueryQuest room: its page, its styles and its "How it works" facts."""

from projects.query_quest.ui.how_it_works import BLUEPRINT
from projects.query_quest.ui.page import build_page
from projects.query_quest.ui.theme import CSS

__all__ = ["BLUEPRINT", "CSS", "build_page"]
