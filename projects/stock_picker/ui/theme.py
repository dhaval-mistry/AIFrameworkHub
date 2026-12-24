"""Stock Lens look: CSS scoped to the room.

The shared Gradio theme (fonts, controls) belongs to the Wayhall portal, in
``portal/theme.py``. Everything specific to this room lives here under
``.sp-room``, so it cannot leak into the hall or other rooms.
"""

BLUE = "#2563EB"
INDIGO = "#4F46E5"
ROOM_BACKGROUND = "#EAF1FF"
TEXT = "#0F172A"
SECONDARY_TEXT = "#3F4A64"
FIELD_BORDER = "#7B86A3"
TABLE_LINE = "#DDE1EF"
NOTICE_BACKGROUND = "#FFF4D6"
ERROR_BACKGROUND = "#FDE7E4"

# Every rule starts with .sp-room, or with body:has(.sp-room) for the page
# background and Gradio's own chrome, so it only applies where this room is shown.
CSS = f"""
/* The shared theme paints the hall colour; this room overrides that variable. */
body:has(.sp-room) {{ --body-background-fill: {ROOM_BACKGROUND}; }}
body:has(.sp-room), body:has(.sp-room) gradio-app {{ background: {ROOM_BACKGROUND} !important; }}
body:has(.sp-room) .gradio-container,
body:has(.sp-room) .gradio-container > .main {{ padding: 0 !important; max-width: none !important; }}
body:has(.sp-room) footer, body:has(.sp-room) .nav-holder {{ display: none !important; }}

.sp-room {{ gap: 0 !important; color: {TEXT}; }}
/* Gradio wraps gr.HTML in a padded container; the room draws its own spacing. */
.sp-room .html-container {{ padding: 0 !important; }}
.sp-room h1, .sp-room h2, .sp-room .sp-wordmark {{ font-family: Manrope, system-ui, sans-serif; }}

/* Header: a subtle blue-to-indigo gradient with the Wayhall brand. */
.sp-room .sp-bar {{ background: linear-gradient(90deg, {BLUE} 0%, {INDIGO} 100%); color: #FFFFFF; }}
.sp-room .sp-bar-inner {{
  max-width: 1320px; margin: 0 auto; box-sizing: border-box;
  padding: 12px clamp(16px, 4vw, 56px); min-height: 76px;
  display: flex; flex-wrap: wrap; gap: 12px 24px; align-items: center; justify-content: space-between;
}}
.sp-room .sp-brand {{ margin-left: auto; display: flex; align-items: center; gap: 10px; }}
.sp-room .sp-brand svg {{ width: 26px; height: 28px; }}
.sp-room .sp-wordmark {{ color: #FFFFFF; font-weight: 800; font-size: 20px; letter-spacing: -0.02em; }}
.sp-room .sp-by {{ color: #DBE4FF; font-size: 14px; padding-top: 3px; }}
.sp-room .sp-exit {{
  min-height: 52px; box-sizing: border-box; padding: 0 22px 0 14px;
  display: flex; align-items: center; gap: 12px; border-radius: 14px;
  background: #FFFFFF; color: {TEXT} !important; font-weight: 600; text-decoration: none !important;
}}
.sp-room .sp-exit-door {{
  position: relative; width: 26px; height: 34px; border-radius: 13px 13px 2px 2px;
  background: #CFE0FF; overflow: hidden;
}}
.sp-room .sp-exit-leaf {{
  position: absolute; inset: 0; border-radius: 13px 13px 2px 2px; background: {BLUE};
  transform-origin: left center; transition: transform .35s ease;
}}
.sp-room .sp-exit:hover .sp-exit-leaf, .sp-room .sp-exit:focus-visible .sp-exit-leaf {{
  transform: perspective(200px) rotateY(48deg);
}}
.sp-room .sp-plan {{ padding: 12px 4px; font-weight: 600; color: #FFFFFF !important; text-decoration: underline; text-underline-offset: 4px; }}
.sp-room .sp-plan:focus-visible {{ outline: 3px solid #FFFFFF; outline-offset: 2px; }}
.sp-room .sp-exit:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 3px; }}

/* Content column, centred like the reference screens. */
.sp-room .sp-main {{
  width: 100%; max-width: 1320px; margin: 0 auto; box-sizing: border-box;
  padding: 40px clamp(16px, 4vw, 56px) 56px; gap: 28px !important;
}}
.sp-room .sp-title {{ display: flex; align-items: center; gap: 22px; }}
.sp-room .sp-title-door {{
  flex: none; width: 72px; height: 88px; display: flex; align-items: center; justify-content: center;
  border-radius: 36px 36px 6px 6px; background: {BLUE};
}}
.sp-room .sp-title h1 {{
  margin: 0; font-weight: 800; font-size: clamp(34px, 4vw, 50px); line-height: 1.05; letter-spacing: -0.035em;
}}
.sp-room .sp-title p {{ margin: 6px 0 0; font-size: 18px; color: {SECONDARY_TEXT}; }}

/* Form card and side panel; the row wraps on narrow screens. */
.sp-room .sp-cards {{ gap: 24px !important; align-items: flex-start; flex-wrap: wrap; }}
.sp-room .sp-card {{
  background: #FFFFFF; border-radius: 20px; padding: 30px !important; gap: 26px !important;
}}
.sp-room .sp-card .block, .sp-room .sp-card .form {{
  background: transparent; border: 0; box-shadow: none; padding: 0; overflow: visible !important;
}}
.sp-room .sp-card .form {{ gap: 26px; }}
/* Field labels: Gradio renders them as block-info spans. */
.sp-room .sp-card [data-testid=block-info] {{ font-size: 16px; font-weight: 600; color: {TEXT}; margin-bottom: 8px; }}
.sp-room .sp-card input[type=number] {{ height: 50px; padding: 0 14px; }}
.sp-room .sp-card .wrap:has(.wrap-inner) {{ border: 1px solid {FIELD_BORDER}; border-radius: 12px; }}
.sp-room .sp-card .wrap-inner {{ min-height: 50px; padding: 0 6px; }}
.sp-room .sp-card .wrap-inner input {{ font-size: 16px; }}

/* Radio groups drawn as segmented pills, as in the reference screens. */
.sp-room .sp-seg .wrap {{ gap: 8px; }}
.sp-room .sp-seg label {{
  min-height: 46px; min-width: 56px; box-sizing: border-box; padding: 10px 20px; border-radius: 12px;
  font-weight: 500; justify-content: center;
}}
.sp-room .sp-seg input[type=radio] {{ position: absolute; opacity: 0; pointer-events: none; }}
.sp-room .sp-seg label span {{ margin: 0; }}
.sp-room .sp-seg label:focus-within {{ outline: 3px solid #818CF8; outline-offset: 2px; }}

.sp-room .sp-start, .sp-room .sp-start button {{ min-height: 52px; font-weight: 600; }}
.sp-room .sp-error {{ padding: 14px 18px !important; border-radius: 14px; background: {ERROR_BACKGROUND}; }}
.sp-room .sp-error p {{ margin: 0; font-size: 16px; }}

/* Inline paid-run confirmation inside the form card. */
.sp-room .sp-confirm {{
  padding: 18px !important; border-radius: 14px !important; background: {NOTICE_BACKGROUND} !important;
  gap: 14px !important; border: 0 !important;
}}
.sp-room .sp-confirm .block {{ background: transparent !important; }}
.sp-room .sp-confirm p {{ margin: 0; font-size: 16px; }}
.sp-room .sp-confirm-inputs p {{ font-size: 15px; color: {SECONDARY_TEXT}; }}
.sp-room .sp-confirm-actions {{ gap: 10px !important; flex-wrap: wrap; }}
.sp-room .sp-confirm-actions button {{ min-height: 48px; padding: 0 20px; font-weight: 600; flex: none !important; min-width: 0 !important; }}

/* "How it works": the four stages, joined by a thin line. */
.sp-room .sp-aside {{ padding: 30px 6px !important; }}
.sp-room .sp-aside h2 {{ margin: 0 0 18px; font-weight: 700; font-size: 21px; }}
.sp-room .sp-flow {{ margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 14px; }}
.sp-room .sp-stage {{ position: relative; margin: 0; padding: 0; }}
.sp-room .sp-stage + .sp-stage::before {{
  content: ""; position: absolute; left: 21px; top: -14px; height: 14px; width: 2px; background: #C7D2FE;
}}
.sp-room .sp-step {{ display: flex; align-items: center; gap: 12px; min-width: 0; }}
.sp-room .sp-step-icon {{
  flex: none; width: 44px; height: 44px; display: flex; align-items: center; justify-content: center;
  border-radius: 14px; background: var(--accent); color: #FFFFFF;
}}
.sp-room .sp-step-text {{ display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }}
.sp-room .sp-step-text strong {{ font-size: 16px; }}
.sp-room .sp-step-text span {{ font-size: 14px; color: {SECONDARY_TEXT}; }}
.sp-room .sp-parallel {{
  padding: 12px !important; border-radius: 16px; background: #FFFFFF; border: 1px dashed #C7D2FE;
}}
.sp-room .sp-together {{
  display: block; margin-bottom: 10px; font-size: 13px; font-weight: 600; color: {INDIGO};
  text-transform: uppercase; letter-spacing: 0.04em;
}}
.sp-room .sp-parallel-steps {{ display: flex; flex-direction: column; gap: 10px; }}
.sp-room .sp-parallel .sp-step-icon {{ width: 38px; height: 38px; border-radius: 12px; }}
.sp-room .sp-leave {{ margin: 20px 0 0; font-size: 16px; line-height: 1.5; color: {SECONDARY_TEXT}; }}

.sp-room .sp-disclaimer, .sp-room .sp-error {{ overflow: visible !important; }}
.sp-room .sp-disclaimer p {{ margin: 0; font-size: 15px; color: {SECONDARY_TEXT}; }}

/* Run view: inputs strip, two collapsible sections, then results. */
.sp-room .sp-run {{ gap: 20px !important; }}
.sp-room .sp-strip {{
  display: flex; flex-wrap: wrap; gap: 12px 20px; align-items: center; justify-content: space-between;
}}
.sp-room .sp-chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; }}
.sp-room .sp-chips li {{
  margin: 0; padding: 6px 12px; border-radius: 999px; background: #FFFFFF; font-size: 14px; font-weight: 500;
}}
.sp-room .sp-counts {{
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; margin: 0;
  font-size: 14px; color: {SECONDARY_TEXT}; font-variant-numeric: tabular-nums;
}}
/* Gradio accordions: white cards whose label carries the collapsed summary. */
.sp-room .sp-section {{
  background: #FFFFFF !important; border: 0 !important; border-radius: 20px !important;
  padding: 8px 24px !important; box-shadow: none !important;
}}
.sp-room .sp-section > button.label-wrap {{
  min-height: 52px; width: 100%; align-items: center; justify-content: space-between; gap: 12px;
  font-weight: 600; font-size: 16px; color: {TEXT}; text-align: left;
}}
.sp-room .sp-section > button.label-wrap:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 2px; }}
.sp-room .sp-section > button.label-wrap span:first-child {{ overflow-wrap: anywhere; }}

/* The workflow board: four columns, the middle one in a dashed frame. */
.sp-room .sp-board {{
  margin: 4px 0 16px; padding: 0; list-style: none;
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; align-items: center;
}}
.sp-room .sp-col {{ margin: 0; padding: 0; min-width: 0; }}
.sp-room .sp-board .sp-parallel-steps {{ gap: 10px; }}
.sp-room .sp-node {{
  display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 12px; align-items: center;
  padding: 14px; border-radius: 16px; border: 1.5px solid {TABLE_LINE}; background: #FFFFFF;
}}
.sp-room .sp-node .sp-pill {{ grid-column: 2; justify-self: start; }}
.sp-room .sp-node-text {{ display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }}
.sp-room .sp-node-text strong {{ font-size: 16px; }}
.sp-room .sp-node-text > span {{ font-size: 14px; color: {SECONDARY_TEXT}; }}
.sp-room .sp-node-text .sp-node-meta {{ font-size: 13px; }}
.sp-room .sp-node.is-waiting .sp-step-icon {{ background: #A3ADC2; }}
.sp-room .sp-node.is-working {{ border-color: var(--accent); background: #F3F6FF; }}
.sp-room .sp-node.is-done {{ border-color: var(--accent); }}
.sp-room .sp-node.is-failed, .sp-room .sp-node.is-stopped {{ border-color: #B42318; background: {ERROR_BACKGROUND}; }}
.sp-room .sp-node.is-factual {{ border-color: #B54708; background: {NOTICE_BACKGROUND}; }}
.sp-room .sp-node.is-skipped {{ border-style: dashed; opacity: .7; }}
.sp-room .sp-pill {{
  display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px;
  font-size: 13px; font-weight: 600; background: #EEF1F7; color: {SECONDARY_TEXT}; white-space: nowrap;
}}
.sp-room .sp-pill.is-working {{ background: #DBE6FF; color: #1D4ED8; }}
.sp-room .sp-pill.is-working::before {{
  content: ""; width: 8px; height: 8px; border-radius: 50%; background: currentColor;
  animation: sp-pulse 1.2s ease-in-out infinite;
}}
.sp-room .sp-pill.is-done {{ background: #DCFCE7; color: #166534; }}
.sp-room .sp-pill.is-failed, .sp-room .sp-pill.is-stopped {{ background: #FECDCA; color: #912018; }}
.sp-room .sp-pill.is-factual {{ background: #FEF0C7; color: #93370D; }}
@keyframes sp-pulse {{ 50% {{ opacity: .3; }} }}

/* Commentary: newest first, a coloured dot per agent. */
.sp-room .sp-feed {{
  margin: 4px 0 16px; padding: 0; list-style: none; max-height: 340px; overflow-y: auto;
}}
.sp-room .sp-feed li {{
  display: grid; grid-template-columns: 10px 48px minmax(0, 170px) minmax(0, 1fr); gap: 10px; align-items: baseline;
  padding: 8px 0; border-bottom: 1px solid {TABLE_LINE}; font-size: 15px; line-height: 1.45;
}}
.sp-room .sp-feed li:last-child {{ border-bottom: 0; }}
.sp-room .sp-dot {{ width: 10px; height: 10px; border-radius: 50%; background: var(--accent); align-self: center; }}
.sp-room .sp-feed time {{ color: {SECONDARY_TEXT}; font-variant-numeric: tabular-nums; }}
.sp-room .sp-who {{ font-weight: 600; color: var(--accent); }}
.sp-room .sp-muted {{ color: {SECONDARY_TEXT}; font-size: 15px; }}

/* Results: white cards, a notice card for the factual report, an error card. */
.sp-room .sp-result {{ display: block; margin: 0 0 20px; line-height: 1.55; font-size: 16px; }}
.sp-room .sp-result h2 {{ margin: 0 0 10px; font-size: 22px; font-weight: 700; }}
.sp-room .sp-result h3 {{ margin: 18px 0 8px; font-size: 17px; }}
.sp-room .sp-result h4 {{ margin: 14px 0 6px; font-size: 15px; color: {SECONDARY_TEXT}; }}
.sp-room .sp-result p {{ margin: 0 0 10px; }}
.sp-room .sp-notice {{ background: {NOTICE_BACKGROUND}; }}
.sp-room .sp-failed {{ background: {ERROR_BACKGROUND}; }}
.sp-room .sp-result-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }}
.sp-room .sp-result-head span {{ color: {SECONDARY_TEXT}; font-size: 15px; }}
/* Wide tables scroll inside their card, never the whole page. */
.sp-room .sp-table-wrap {{ overflow-x: auto; margin: 8px 0 12px; }}
.sp-room .sp-scores {{ width: 100%; min-width: 720px; border-collapse: collapse; font-size: 15px; }}
/* Gradio's prose styles draw a grid on every table; these use row lines only. */
.sp-room .sp-scores, .sp-room .sp-facts, .sp-room .sp-scores tr, .sp-room .sp-facts tr,
.sp-room .sp-scores th, .sp-room .sp-scores td,
.sp-room .sp-facts th, .sp-room .sp-facts td {{ border: 0 !important; background: transparent !important; }}
.sp-room .sp-scores th, .sp-room .sp-scores td {{
  padding: 12px; border-bottom: 1px solid {TABLE_LINE} !important; text-align: right; font-variant-numeric: tabular-nums;
}}
.sp-room .sp-scores th:first-child {{ text-align: left; min-width: 200px; }}
.sp-room .sp-scores thead th {{ font-weight: 600; color: {SECONDARY_TEXT}; }}
.sp-room .sp-score {{ font-weight: 700; color: {BLUE}; font-size: 18px; }}
.sp-room .sp-unscored {{ font-weight: 600; }}
.sp-room .sp-more details {{ border-bottom: 1px solid {TABLE_LINE}; }}
.sp-room .sp-more details:last-child {{ border-bottom: 0; }}
.sp-room .sp-more summary {{ cursor: pointer; padding: 16px 0; font-weight: 600; min-height: 24px; }}
.sp-room .sp-more summary:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 2px; }}
.sp-room .sp-more details > div {{ padding: 0 0 16px; overflow-wrap: anywhere; }}
.sp-room .sp-facts {{ width: 100%; border-collapse: collapse; font-size: 15px; }}
.sp-room .sp-facts th, .sp-room .sp-facts td {{ padding: 8px 10px 8px 0; border-bottom: 1px solid {TABLE_LINE} !important; text-align: left; vertical-align: top; }}
.sp-room .sp-facts th {{ width: 34%; font-weight: 600; }}
.sp-room .sp-facts ul, .sp-room .sp-result ul {{ margin: 0; padding-left: 20px; }}
.sp-room .sp-sources {{ padding-left: 22px; }}
.sp-room .sp-sources li {{ margin-bottom: 6px; overflow-wrap: anywhere; }}
.sp-room .sp-actions {{ gap: 12px !important; flex-wrap: wrap; }}
.sp-room .sp-actions button, .sp-room .sp-actions a {{ min-height: 48px; font-weight: 600; flex: none !important; min-width: 0 !important; padding: 0 22px; }}
.sp-room .sp-run .sp-leave p {{ margin: 0; }}

@media (max-width: 900px) {{
  .sp-room .sp-board {{ grid-template-columns: minmax(0, 1fr); }}
}}
@media (max-width: 640px) {{
  .sp-room .sp-section {{ padding: 4px 16px !important; }}
  .sp-room .sp-feed li {{ grid-template-columns: 10px 44px minmax(0, 1fr); }}
  .sp-room .sp-feed .sp-said {{ grid-column: 2 / -1; }}
  .sp-room .sp-actions button, .sp-room .sp-actions a {{ flex: 1 1 100% !important; }}
  .sp-room .sp-facts th {{ width: 40%; }}
  .sp-room .sp-title-door {{ width: 56px; height: 68px; }}
  .sp-room .sp-card {{ padding: 22px !important; }}
  .sp-room .sp-by, .sp-room .sp-bar:has(.sp-plan) .sp-brand {{ display: none; }}
  .sp-room .sp-exit {{ min-height: 48px; padding: 0 16px 0 12px; }}
}}
@media (prefers-reduced-motion: reduce) {{
  .sp-room .sp-exit-leaf {{ transition: none; }}
  .sp-room .sp-pill.is-working::before {{ animation: none; }}
}}
"""
