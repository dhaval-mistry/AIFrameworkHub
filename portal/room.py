"""The shared room frame: top bar, exit door, title and page background.

A new room puts its content in a column with the class ``wh-room`` plus its own
class, then sets three colours on that class (see Digital Twin's theme.py).
Stock Lens was built before this file and still draws its own frame.
"""

from html import escape

from portal.theme import SECONDARY_TEXT, TEXT, logo_svg


def room_header_html(hall_url: str | None, plan_url: str | None = None) -> str:
    """Top bar. The links appear only when the room is part of Wayhall."""
    exit_link = (
        f'<a class="wh-exit" href="{escape(hall_url, quote=True)}">'
        '<span class="wh-exit-door" aria-hidden="true">'
        '<span class="wh-exit-leaf"></span></span>Exit to main hall</a>'
        if hall_url
        else ""
    )
    plan_link = (
        f'<a class="wh-bar-plan" href="{escape(plan_url, quote=True)}" '
        'target="_blank" rel="noopener">How it works ↗</a>'
        if hall_url and plan_url
        else ""
    )
    return (
        f'<header class="wh-bar"><div class="wh-bar-inner">{exit_link}{plan_link}'
        f'<span class="wh-bar-brand">{logo_svg(on_dark=True)}'
        "<strong>Wayhall</strong><span>by Mahantai</span></span></div></header>"
    )


def room_title_html(name: str, subtitle: str, icon: str) -> str:
    """The room's name beside a small copy of its door."""
    return (
        '<div class="wh-room-title"><span class="wh-room-door">'
        '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f'<path d="{escape(icon, quote=True)}"></path></svg></span>'
        f"<div><h1>{escape(name)}</h1><p>{escape(subtitle)}</p></div></div>"
    )


# Rooms set --room-color, --room-color-light and --room-background.
# Every rule starts with .wh-room or body:has(.wh-room), so nothing leaks out.
ROOM_CSS = f"""
body:has(.wh-room) .gradio-container,
body:has(.wh-room) .gradio-container > .main {{ padding: 0 !important; max-width: none !important; }}
body:has(.wh-room) footer, body:has(.wh-room) .nav-holder {{ display: none !important; }}
.wh-room {{ gap: 0 !important; color: {TEXT}; min-height: 100vh; background: var(--room-background); }}
.wh-room .html-container {{ padding: 0 !important; }}

.wh-room .wh-bar {{ background: var(--room-color); color: #FFFFFF; }}
.wh-room .wh-bar-inner {{
  max-width: 1320px; min-height: 76px; margin: 0 auto; padding: 12px clamp(16px, 4vw, 56px);
  box-sizing: border-box; display: flex; flex-wrap: wrap; gap: 12px 24px; align-items: center;
}}
.wh-room .wh-bar-brand {{ margin-left: auto; display: flex; align-items: center; gap: 10px; font-size: 14px; }}
.wh-room .wh-bar-brand > * {{ color: #FFFFFF !important; }}
.wh-room .wh-bar-brand svg {{ width: 26px; height: 28px; }}
.wh-room .wh-bar-brand strong {{ font-family: Manrope, system-ui, sans-serif; font-size: 20px; font-weight: 800; color: #FFFFFF; }}
.wh-room .wh-bar-plan {{ padding: 12px 4px; font-weight: 600; color: #FFFFFF !important; text-decoration: underline; text-underline-offset: 4px; }}
.wh-room .wh-bar-plan:focus-visible {{ outline: 3px solid #FFFFFF; outline-offset: 2px; }}
.wh-room .wh-exit {{
  min-height: 52px; box-sizing: border-box; padding: 0 22px 0 14px; display: flex; align-items: center; gap: 12px;
  border-radius: 14px; background: #FFFFFF; color: {TEXT} !important; font-weight: 600; text-decoration: none !important;
}}
.wh-room .wh-exit:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 3px; }}
.wh-room .wh-exit-door {{
  position: relative; width: 26px; height: 34px; border-radius: 13px 13px 2px 2px;
  background: var(--room-color-light); overflow: hidden;
}}
.wh-room .wh-exit-leaf {{
  position: absolute; inset: 0; border-radius: 13px 13px 2px 2px; background: var(--room-color);
  transform-origin: left center; transition: transform .35s ease;
}}
.wh-room .wh-exit:hover .wh-exit-leaf, .wh-room .wh-exit:focus-visible .wh-exit-leaf {{
  transform: perspective(200px) rotateY(48deg);
}}

.wh-room .wh-room-main {{
  width: 100%; max-width: 1320px; margin: 0 auto; box-sizing: border-box;
  padding: 32px clamp(16px, 4vw, 56px) 48px; gap: 24px !important;
}}
.wh-room .wh-room-title {{ display: flex; align-items: center; gap: 20px; }}
.wh-room .wh-room-door {{
  flex: none; width: 64px; height: 78px; display: flex; align-items: center; justify-content: center;
  border-radius: 32px 32px 6px 6px; background: var(--room-color);
}}
.wh-room .wh-room-title h1 {{
  margin: 0; font-family: Manrope, system-ui, sans-serif; font-weight: 800;
  font-size: clamp(32px, 4vw, 46px); line-height: 1.05; letter-spacing: -0.035em;
}}
.wh-room .wh-room-title p {{ margin: 6px 0 0; font-size: 18px; color: {SECONDARY_TEXT}; }}
.wh-room .wh-card {{ background: #FFFFFF; border-radius: 20px; padding: 20px !important; }}

@media (max-width: 640px) {{
  .wh-room .wh-bar-brand > span {{ display: none; }}
  .wh-room .wh-bar:has(.wh-bar-plan) .wh-bar-brand {{ display: none; }}
  .wh-room .wh-exit {{ min-height: 48px; padding: 0 16px 0 12px; }}
  .wh-room .wh-card {{ padding: 14px !important; }}
}}
@media (prefers-reduced-motion: reduce) {{ .wh-room .wh-exit-leaf {{ transition: none; }} }}
"""
