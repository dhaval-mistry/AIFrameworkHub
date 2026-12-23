"""Gradio UI for Stock Lens (code folder stock_picker): one room in the Wayhall portal.

The portal needs only these two names: ``build_page(hall_url)`` and ``CSS``.
"""

from projects.stock_picker.ui.page import build_page
from projects.stock_picker.ui.theme import CSS

__all__ = ["CSS", "build_page"]
