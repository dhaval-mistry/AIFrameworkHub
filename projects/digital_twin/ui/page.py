"""The Digital Twin room: a chat, suggested questions and a New chat button."""

from pathlib import Path

import gradio as gr

from portal.registry import PEOPLE_ICON
from portal.room import room_header_html, room_title_html
from projects.digital_twin.chat_service import chat
from projects.digital_twin.rag.chat import text_content
from projects.digital_twin.rag.settings import MAX_QUESTION_CHARS

AVATAR = Path(__file__).with_name("avatar.svg")

# (button label, question that is sent)
SUGGESTIONS = (
    ("About Dhaval", "Tell me about your background and experience."),
    ("AI projects", "Which AI projects have you built recently?"),
    ("Banking projects", "Tell me about your banking and payments projects."),
    ("Architecture", "How do you approach cloud architecture?"),
    (
        "Leadership",
        "What is your leadership style and how do you build engineering teams?",
    ),
    ("Beyond work", "What do you enjoy outside of work?"),
)
WELCOME = "**Hi, I'm Dhaval's AI twin.**\n\nAsk me about his work, projects, articles or videos."
NOTE = (
    "This is an AI, not Dhaval in person, and it can make mistakes. "
    "Please don't share confidential information."
)


def build_page(hall_url: str | None = None, answer=chat) -> dict:
    """Add the room to the current ``gr.Blocks``.

    ``answer(message, history)`` can be replaced in tests, so no test calls AWS.
    """
    with gr.Column(elem_classes=["wh-room", "dt-room"]):
        gr.HTML(room_header_html(hall_url, "/digital-twin-how-it-works"), padding=False)
        with gr.Column(elem_classes="wh-room-main"):
            gr.HTML(
                room_title_html(
                    "Digital Twin", "Chat with Dhaval's AI self", PEOPLE_ICON
                ),
                padding=False,
            )
            with gr.Row(elem_classes="dt-layout"):
                with gr.Column(
                    scale=3, min_width=320, elem_classes=["wh-card", "dt-chat"]
                ):
                    chatbot = gr.Chatbot(
                        show_label=False,
                        height="clamp(300px, calc(100vh - 460px), 620px)",
                        # Leaves out Share, which would post a chat to a public site.
                        buttons=["copy"],
                        placeholder=WELCOME,
                        avatar_images=(None, AVATAR),
                    )
                    with gr.Row(elem_classes="dt-ask"):
                        question = gr.Textbox(
                            show_label=False,
                            label="Your question",
                            container=False,
                            placeholder="Ask a question...",
                            max_length=MAX_QUESTION_CHARS,
                            scale=5,
                        )
                        send = gr.Button(
                            "Send",
                            variant="primary",
                            scale=1,
                            min_width=96,
                            elem_classes="dt-send",
                        )
                    gr.Markdown(NOTE, elem_classes="dt-note")
                with gr.Column(scale=1, min_width=240, elem_classes="dt-side"):
                    gr.HTML("<h2>Try asking</h2>", padding=False)
                    suggestions = [
                        gr.Button(label, elem_classes="dt-suggestion")
                        for label, _ in SUGGESTIONS
                    ]
                    new_chat = gr.Button("New chat", variant="secondary")

    controls = [question, send, *suggestions]

    def set_controls(enabled: bool) -> list:
        return [gr.update(interactive=enabled) for _ in controls]

    def add_question(text: str, history: list):
        """Show the question at once and lock the inputs until the answer."""
        if not text or not text.strip():
            return history, *[gr.skip() for _ in controls]
        locked = set_controls(False)
        locked[0] = gr.update(value="", interactive=False)
        return [*history, {"role": "user", "content": text.strip()}], *locked

    def add_answer(history: list):
        if history and history[-1]["role"] == "user":
            message = text_content(history[-1]["content"])
            reply = answer(message, history[:-1])
            history = [*history, {"role": "assistant", "content": reply}]
        return history, *set_controls(True)

    def add_suggestion(prompt: str):
        return lambda history: add_question(prompt, history)

    asked = [
        gr.on(
            [send.click, question.submit],
            add_question,
            inputs=[question, chatbot],
            outputs=[chatbot, *controls],
            show_progress="hidden",
        )
    ]
    for button, (_, prompt) in zip(suggestions, SUGGESTIONS, strict=True):
        asked.append(
            button.click(
                add_suggestion(prompt),
                inputs=chatbot,
                outputs=[chatbot, *controls],
                show_progress="hidden",
            )
        )
    answering = [
        event.then(
            add_answer,
            inputs=chatbot,
            outputs=[chatbot, *controls],
            concurrency_limit=4,
            concurrency_id="digital_twin",
        )
        for event in asked
    ]
    # New chat also drops an answer that is still on its way.
    new_chat.click(
        lambda: ([], *set_controls(True)),
        outputs=[chatbot, *controls],
        cancels=answering,
        show_progress="hidden",
    )
    return {
        "add_question": add_question,
        "add_answer": add_answer,
        "controls": controls,
    }
