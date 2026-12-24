"""QueryQuest colours and layout. The frame comes from portal/room.py."""

COLOR = "#0F766E"

CSS = f"""
.qq-room {{ --room-color: {COLOR}; --room-color-light: #BFF0E7; --room-background: #E9F7F4; }}
.qq-room .qq-layout {{ gap: 24px !important; align-items: stretch; flex-wrap: wrap; }}
.qq-room .qq-side {{ gap: 10px !important; }}
.qq-room .qq-email {{ gap: 6px !important; }}
.qq-room .wh-room-main {{ padding-bottom: 16px; }}
.qq-room .qq-side .block {{ border: 0; border-radius: 0; box-shadow: none; padding: 0; overflow: visible !important; }}
.qq-room .qq-side .form {{ border-radius: 0; overflow: visible; }}
.qq-room textarea:focus, .qq-room input:focus {{ border-color: {COLOR} !important; }}
.qq-room .qq-examples, .qq-room .qq-actions {{ gap: 8px !important; }}
.qq-room .qq-example {{ flex: 0 1 auto; min-width: 0; min-height: 36px; border-radius: 999px; font-weight: 500; }}
.qq-room .qq-example:hover {{ border-color: {COLOR}; }}
.qq-room .qq-actions button {{ white-space: nowrap; padding-inline: 10px; }}
.qq-room .qq-email input, .qq-room .qq-email textarea {{ border: 1px solid #7B86A3 !important; border-radius: 12px; }}
.qq-room .qq-start {{ background: {COLOR}; font-weight: 600; }}
.qq-room .qq-start:hover {{ background: #115E59; }}

/* The team of agents: the one at work is filled and its icon pulses. */
.qq-room .qq-status {{ margin: 0 0 8px; font-weight: 600; overflow-wrap: anywhere; }}
.qq-room .qq-agents {{ list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }}
.qq-room .qq-agents li {{
  margin: 0; padding: 5px 12px; border: 2px solid #DDE1EE; border-radius: 14px;
  display: grid; grid-template-columns: 36px 1fr auto; gap: 10px; align-items: center;
}}
.qq-room .qq-agents div {{ min-width: 0; line-height: 1.3; }}
.qq-room .qq-agents strong {{ display: block; font-size: 15px; }}
.qq-room .qq-agents small {{ font-size: 13px; color: #3F4A64; overflow-wrap: anywhere; }}
.qq-room .qq-agents em {{ font-style: normal; font-weight: 600; font-size: 13px; color: #515C76; }}
.qq-room .qq-avatar {{
  width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; background: #EEF1F7; color: #515C76;
}}
.qq-room .qq-avatar svg {{
  width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round;
}}
.qq-room .qq-agents .qq-done, .qq-room .qq-agents .qq-working {{ border-color: {COLOR}; }}
.qq-room .qq-agents .qq-working {{ background: #D5F3EC; }}
.qq-room .qq-done .qq-avatar, .qq-room .qq-working .qq-avatar {{ background: {COLOR}; color: #FFFFFF; }}
.qq-room .qq-done .qq-avatar path, .qq-room .qq-working .qq-avatar path {{ stroke: #FFFFFF; }}
.qq-room .qq-working .qq-avatar {{ animation: qq-pulse 1.6s ease-out infinite; }}
.qq-room .qq-agents .qq-done em, .qq-room .qq-agents .qq-working em {{ color: #115E59; }}
.qq-room .qq-agents .qq-failed {{ border-color: #B42318; background: #FEF3F2; }}
.qq-room .qq-agents .qq-failed em, .qq-room .qq-status.qq-error {{ color: #B42318; }}
@keyframes qq-pulse {{ from {{ box-shadow: 0 0 0 0 rgba(15, 118, 110, .5); }} to {{ box-shadow: 0 0 0 10px rgba(15, 118, 110, 0); }} }}
@media (prefers-reduced-motion: reduce) {{ .qq-room .qq-working .qq-avatar {{ animation: none; }} }}
.qq-room .qq-email-status p {{ margin: 0; font-size: 14px; }}

/* On a computer the report scrolls inside its card, so the page itself does not. */
.qq-room .qq-article {{ overflow-wrap: anywhere; }}
.qq-room .qq-article h2, .qq-room .qq-empty h2 {{
  margin: 0; font-family: Manrope, system-ui, sans-serif; font-weight: 700; font-size: 24px; line-height: 1.3;
}}
.qq-room .qq-article h3 {{ margin: 0 0 4px; font-size: 16px; font-weight: 600; }}
.qq-room .qq-article p {{ margin: 0 0 12px; line-height: 1.6; }}
.qq-room .qq-article .qq-coverage {{ margin: 6px 0 16px; font-size: 14px; color: #3F4A64; }}
.qq-room .qq-article a {{ color: {COLOR}; }}
.qq-room .qq-article .qq-answer {{ padding: 16px 18px 6px; border-radius: 14px; background: #E9F7F4; }}
.qq-room .qq-article details {{ border-bottom: 1px solid #DDE1EE; }}
.qq-room .qq-article summary {{ cursor: pointer; padding: 14px 0; font-weight: 600; }}
.qq-room .qq-article summary:focus-visible {{ outline: 3px solid #818CF8; outline-offset: 2px; }}
.qq-room .qq-article ol {{ margin: 0 0 12px; padding-left: 28px; list-style: decimal; }}
.qq-room .qq-article li {{ margin: 0 0 6px; }}
.qq-room .qq-article small {{ color: #515C76; }}
.qq-room .qq-empty {{ min-height: 240px; display: grid; place-content: center; text-align: center; }}
.qq-room .qq-empty p {{ margin: 8px 0 0; color: #3F4A64; }}
@media (min-width: 860px) {{
  .qq-room .qq-report {{ height: max(420px, calc(100vh - 232px)); overflow: hidden; }}
  .qq-room .qq-report > * {{ height: 100%; overflow-y: auto !important; scrollbar-width: thin; padding-right: 10px; }}
}}
"""
