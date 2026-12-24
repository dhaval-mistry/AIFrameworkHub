"""QueryQuest settings. Values come from the shared root .env."""

import os

DEFAULT_MODEL = "us.anthropic.claude-sonnet-4-6"


def model_id() -> str:
    """The Bedrock model used by the Planner and the Writer."""
    model = os.getenv("QUERY_QUEST_MODEL", "").strip() or DEFAULT_MODEL
    if model.startswith("openai."):
        # The agents need Bedrock's Converse API with a forced tool.
        raise ValueError(f"QUERY_QUEST_MODEL must be a model like {DEFAULT_MODEL}.")
    return model


def positive_int(name: str, default: int, maximum: int | None = None) -> int:
    value = int(os.getenv(name) or default)
    if value < 1 or (maximum is not None and value > maximum):
        limit = f"between 1 and {maximum}" if maximum else "at least 1"
        raise ValueError(f"{name} must be {limit}.")
    return value


def email_sender() -> str:
    """The verified SES address reports are sent from. Empty means email is off."""
    return os.getenv("QUERY_QUEST_EMAIL_FROM", "").strip()


def email_copy() -> str:
    """The owner's hidden copy (BCC) of every report. Defaults to the sender."""
    return os.getenv("QUERY_QUEST_EMAIL_BCC", "").strip() or email_sender()
