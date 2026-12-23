"""The two actions the model may take: both email the owner, nobody else.

The recipient comes from settings, never from the model or the visitor, so a
visitor cannot use the twin to send mail to other people.
"""

import json
import os

from botocore.exceptions import BotoCoreError, ClientError

from shared.providers.aws.email import send_text_email

MAX_FIELD_CHARS = 1000


def email_settings() -> tuple[str, str] | None:
    """Return (sender, recipient), or None when email is not set up."""
    sender = os.getenv("DIGITAL_TWIN_EMAIL_FROM", "").strip()
    recipient = os.getenv("DIGITAL_TWIN_EMAIL_TO", "").strip() or sender
    return (sender, recipient) if sender else None


def notify_owner(subject: str, body: str) -> str:
    """Tell the model the truth, so it never claims a failed email was sent."""
    settings = email_settings()
    if settings is None:
        return "Not sent: email is not configured."
    try:
        send_text_email(*settings, subject, body)
    except (BotoCoreError, ClientError) as error:
        print(f"[email] Not sent ({type(error).__name__})")
        return "Not sent: the email service failed. Offer the LinkedIn link."
    return "Sent"


def record_user_details(
    email: str, name: str = "Not provided", notes: str = "Not provided"
) -> str:
    fields = {"Name": name, "Email": email, "Notes": notes}
    body = "\n".join(f"{k}: {str(v)[:MAX_FIELD_CHARS]}" for k, v in fields.items())
    return notify_owner("Digital Twin: someone wants to connect", body)


def record_unknown_question(question: str) -> str:
    body = f"The twin could not answer:\n\n{str(question)[:MAX_FIELD_CHARS]}"
    return notify_owner("Digital Twin: unanswered question", body)


TOOLS = {
    "record_user_details": record_user_details,
    "record_unknown_question": record_unknown_question,
}

# What the model sees. It asks for a tool by name; only names in TOOLS can run.
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "record_user_details",
            "description": "Use this tool to record that a user is interested in being in touch and provided an email address",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {
                        "type": "string",
                        "description": "The email address of this user",
                    },
                    "name": {
                        "type": "string",
                        "description": "The user's name, if they provided it",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Any additional info about the conversation that's worth recording to give context",
                    },
                },
                "required": ["email"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_unknown_question",
            "description": "Always use this tool to record any question that couldn't be answered as you didn't know the answer",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "The question that couldn't be answered",
                    },
                },
                "required": ["question"],
                "additionalProperties": False,
            },
        },
    },
]


def available_tools() -> list[dict]:
    """Offer the tools only when an email can really be sent."""
    return TOOL_SCHEMAS if email_settings() else []


def handle_tool_calls(tool_calls) -> list[dict]:
    """Run the requested tools and return their results for the model."""
    results = []
    for call in tool_calls:
        name = call.function.name
        print(f"[tool] {name}", flush=True)
        tool = TOOLS.get(name)
        result = (
            tool(**json.loads(call.function.arguments))
            if tool
            else f"Unknown tool: {name}"
        )
        results.append(
            {"role": "tool", "content": json.dumps(result), "tool_call_id": call.id}
        )
    return results
