"""Digital Twin colours and chat styles. The frame comes from portal/room.py."""

COLOR = "#3730A3"

CSS = f"""
.dt-room {{ --room-color: {COLOR}; --room-color-light: #D5D8FF; --room-background: #EEF0FF; }}
.dt-room .dt-layout {{ gap: 24px !important; align-items: flex-start; flex-wrap: wrap; }}
.dt-room .dt-chat {{ gap: 14px !important; }}
.dt-room .dt-chat .block {{ border: 0; box-shadow: none; }}
.dt-room .message.user {{ background: {COLOR} !important; border: 0 !important; }}
.dt-room .message.user, .dt-room .message.user * {{ color: #FFFFFF !important; }}
.dt-room .message.bot {{ background: #F1F3FB !important; border: 0 !important; }}
.dt-room .dt-ask {{ gap: 10px !important; align-items: flex-end; }}
.dt-room .dt-send {{ background: {COLOR}; min-height: 50px; font-weight: 600; }}
.dt-room .dt-send:hover {{ background: #312E81; }}
.dt-room .dt-side {{ gap: 10px !important; }}
.dt-room .dt-side h2 {{ margin: 0; font-family: Manrope, system-ui, sans-serif; font-size: 20px; font-weight: 700; }}
.dt-room .dt-suggestion {{ justify-content: flex-start; min-height: 46px; text-align: left; font-weight: 500; }}
.dt-room .dt-suggestion:hover {{ border-color: {COLOR}; }}
.dt-room .dt-ask textarea {{ border: 1px solid #7B86A3 !important; border-radius: 20px; min-height: 50px; padding: 12px 14px; }}
.dt-room .dt-note {{ border-radius: 0 !important; overflow: visible !important; }}
.dt-room .dt-note p {{ margin: 0; font-size: 14px; color: #3F4A64; }}
"""
