"""The shared Wayhall look: one Gradio theme plus the hall's own CSS.

Gradio applies a theme to the whole app, so it lives here in the portal and
holds only shared basics: fonts, controls and the primary colour. Each room
brings its own CSS, scoped to its own container class.
"""

import gradio as gr

BLUE = "#2563EB"
INDIGO = "#4F46E5"
TEXT = "#0F172A"
SECONDARY_TEXT = "#3F4A64"
MUTED_TEXT = "#515C76"
FIELD_BORDER = "#7B86A3"
HALL_BACKGROUND = "#F5F6FC"


def build_theme() -> gr.themes.Base:
    """Fonts load from Google Fonts in the browser, with system fonts as fallback."""
    theme = gr.themes.Base(
        font=[
            gr.themes.GoogleFont("Inter", weights=(400, 500, 600)),
            gr.themes.GoogleFont("Manrope", weights=(700, 800)),
            "system-ui",
            "sans-serif",
        ],
    ).set(
        body_background_fill=HALL_BACKGROUND,
        body_text_color=TEXT,
        body_text_color_subdued=SECONDARY_TEXT,
        body_text_size="16px",
        block_background_fill="#FFFFFF",
        block_border_width="0px",
        block_shadow="none",
        block_radius="20px",
        block_label_text_color=TEXT,
        block_label_text_size="16px",
        block_label_text_weight="600",
        input_background_fill="#FFFFFF",
        input_border_color=FIELD_BORDER,
        input_border_width="1px",
        input_radius="12px",
        input_text_size="16px",
        button_large_radius="12px",
        button_medium_radius="12px",
        button_primary_background_fill=BLUE,
        button_primary_background_fill_hover="#1D4ED8",
        button_primary_text_color="#FFFFFF",
        button_secondary_background_fill="#FFFFFF",
        button_secondary_border_color=FIELD_BORDER,
        color_accent=BLUE,
        checkbox_label_background_fill="#FFFFFF",
        checkbox_label_background_fill_selected=BLUE,
        checkbox_label_text_color_selected="#FFFFFF",
        checkbox_label_border_color=FIELD_BORDER,
        checkbox_label_border_color_selected=BLUE,
    )
    # Light mode only for now: Gradio switches to its dark values when the
    # browser prefers dark, so make every dark value equal to the light one.
    for name in list(vars(theme)):
        if name.endswith("_dark") and hasattr(theme, name.removesuffix("_dark")):
            setattr(theme, name, getattr(theme, name.removesuffix("_dark")))
    return theme


# The Wayhall logo: three nested arches, reused by every room's header.
LOGO_SVG = (
    '<svg width="34" height="36" viewBox="0 0 34 36" fill="none" aria-hidden="true">'
    '<path d="M2 36V17a15 15 0 0 1 30 0v19" stroke="{outer}" stroke-width="4"></path>'
    '<path d="M9 36V18a8 8 0 0 1 16 0v18" stroke="{middle}" stroke-width="4"></path>'
    '<path d="M17 36V19" stroke="{inner}" stroke-width="4"></path></svg>'
)


def logo_svg(on_dark: bool = False) -> str:
    """Coloured arches on light backgrounds; white tones on blue headers."""
    if on_dark:
        return LOGO_SVG.format(outer="#FFFFFF", middle="#C7D2FE", inner="#99F6E4")
    return LOGO_SVG.format(outer=INDIGO, middle="#3B82F6", inner="#14B8A6")


# Every rule starts with .wh-hall, or body:has(.wh-hall) for the page and
# Gradio's own chrome, so the hall's styles never reach a room.
HALL_CSS = f"""
body:has(.wh-hall), body:has(.wh-hall) gradio-app {{ background: {HALL_BACKGROUND}; }}
body:has(.wh-hall) .gradio-container,
body:has(.wh-hall) .gradio-container > .main {{ padding: 0 !important; max-width: none !important; }}
/* Gradio draws its own page navbar for routes; rooms are reached through doors. */
body:has(.wh-hall) footer, body:has(.wh-hall) .nav-holder {{ display: none !important; }}
.wh-hall .html-container {{ padding: 0 !important; }}

.wh-hall .wh-page {{
  max-width: 1320px; margin: 0 auto; box-sizing: border-box;
  padding: 28px clamp(16px, 4vw, 56px) 64px; display: flex; flex-direction: column; gap: 40px;
  color: {TEXT}; font-size: 15px; line-height: 1.45;
}}
.wh-hall .wh-brand {{ display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; justify-content: space-between; }}
.wh-hall .wh-logo {{
  display: flex; align-items: center; gap: 12px; min-height: 44px;
  font-family: Manrope, system-ui, sans-serif; font-weight: 800; font-size: 24px; letter-spacing: -0.02em;
}}
.wh-hall .wh-by {{ color: {MUTED_TEXT}; }}
.wh-hall .wh-intro {{ display: flex; flex-wrap: wrap; gap: 24px 48px; align-items: flex-end; justify-content: space-between; }}
.wh-hall .wh-intro h1 {{
  margin: 0; font-family: Manrope, system-ui, sans-serif; font-weight: 800;
  font-size: clamp(40px, 5.4vw, 72px); line-height: 1.02; letter-spacing: -0.04em;
}}
.wh-hall .wh-intro p {{ margin: 0; flex: 0 1 380px; font-size: 18px; color: {SECONDARY_TEXT}; }}

/* Doors: a grid that wraps from three columns down to one. */
.wh-hall .wh-doors {{
  display: grid; grid-template-columns: repeat(auto-fill, minmax(min(220px, 100%), 260px));
  gap: 40px 28px; margin: 0; padding: 0; list-style: none;
}}
.wh-hall .wh-doors li {{ margin: 0; padding: 0; }}
.wh-hall .wh-door {{
  display: flex; flex-direction: column; gap: 14px; color: {TEXT} !important; text-decoration: none !important;
  border-radius: 18px; padding: 0 !important; text-align: left !important; /* undo Gradio's link styling */
}}
.wh-hall a.wh-door:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 6px; }}
.wh-hall .wh-frame {{
  display: block; position: relative; width: 100%; aspect-ratio: 5 / 6;
  border-radius: 999px 999px 10px 10px; overflow: hidden;
}}
.wh-hall .wh-leaf {{
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  border-radius: 999px 999px 10px 10px; transform-origin: left center; transition: transform .35s ease;
}}
.wh-hall .wh-knob {{ position: absolute; right: 16px; top: 62%; width: 9px; height: 9px; border-radius: 50%; }}
.wh-hall a.wh-door:hover .wh-leaf, .wh-hall a.wh-door:focus-visible .wh-leaf {{
  transform: perspective(700px) rotateY(42deg);
}}
.wh-hall .wh-label {{ display: flex; flex-direction: column; gap: 2px; }}
.wh-hall .wh-label strong {{ font-family: Manrope, system-ui, sans-serif; font-size: 18px; font-weight: 700; }}
.wh-hall .wh-label span {{ color: {MUTED_TEXT}; }}
.wh-hall .wh-enter {{ margin-top: 4px; font-weight: 600; color: {BLUE} !important; }}

/* Closed doors: greyed, no swing, not a link. */
.wh-hall .wh-door.wh-soon {{ cursor: not-allowed; }}
.wh-hall .wh-door.wh-soon .wh-leaf {{ filter: grayscale(0.55); opacity: 0.55; }}
.wh-hall .wh-badge {{
  align-self: flex-start; margin-top: 6px; padding: 3px 10px; border-radius: 999px;
  background: #E4E7F2; color: {SECONDARY_TEXT} !important; font-size: 13px; font-weight: 600;
}}

@media (prefers-reduced-motion: reduce) {{ .wh-hall .wh-leaf {{ transition: none; }} }}
"""
