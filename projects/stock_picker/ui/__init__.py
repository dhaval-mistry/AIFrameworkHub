"""Gradio UI for Stock Lens (code folder stock_picker): one room in the Wayhall portal.

The portal needs only these names: ``build_page(hall_url)``, ``CSS`` and ``BLUEPRINT``
(the facts on the "How it works" page).
"""

from projects.stock_picker.ui.how_it_works import BLUEPRINT
from projects.stock_picker.ui.page import build_page
from projects.stock_picker.ui.theme import CSS

__all__ = ["BLUEPRINT", "CSS", "build_page"]
