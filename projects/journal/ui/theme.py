"""Styles for the Journal. Every rule starts with .mj-room."""

from portal.theme import SECONDARY_TEXT, TEXT

AMBER = "#B45309"

CSS = f"""
.mj-room {{ --room-color: {AMBER}; --room-color-light: #FDE3C4; --room-background: #FFF9F0; }}
.mj-room .mj-cards {{
  display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
  gap: 24px; margin: 0; padding: 0; list-style: none;
}}
.mj-room .mj-card {{
  display: flex; flex-direction: column; margin: 0; overflow: hidden;
  background: #FFFFFF; border: 1px solid #F3E3CC; border-radius: 20px;
}}
.mj-room .mj-cover {{ position: relative; aspect-ratio: 16 / 9; background: #0B1628; }}
.mj-room .mj-cover img {{ position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; object-fit: cover; object-position: left center; }}
.mj-room .mj-body {{ display: flex; flex: 1; flex-direction: column; gap: 10px; padding: 18px 20px 20px; }}
.mj-room .mj-body p {{ margin: 0; font-size: 15px; line-height: 1.5; color: {SECONDARY_TEXT}; }}
.mj-room .mj-body h2 {{
  margin: 0; font-family: Manrope, system-ui, sans-serif; font-size: 19px; font-weight: 800;
  line-height: 1.3; letter-spacing: -0.01em; color: {TEXT};
}}
.mj-room .mj-body .mj-meta {{ display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 13px; }}
.mj-room .mj-meta strong {{ color: {AMBER}; }}
.mj-room .mj-links {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: auto !important; padding-top: 8px; }}
.mj-room .mj-links a {{
  flex: 1 1 120px; min-height: 44px; box-sizing: border-box; display: flex; align-items: center; justify-content: center;
  border: 1px solid {AMBER}; border-radius: 12px; font-size: 15px; font-weight: 600; text-decoration: none !important;
}}
.mj-room .mj-read {{ background: {AMBER}; color: #FFFFFF !important; }}
.mj-room .mj-watch {{ background: #FFFFFF; color: {AMBER} !important; }}
.mj-room .mj-links a:hover {{ box-shadow: 0 2px 10px rgba(180, 83, 9, .25); }}
.mj-room .mj-links a:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 2px; }}
"""
