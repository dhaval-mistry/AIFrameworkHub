"""One question in, one answer out. No Gradio here, so any UI can call it.

Flow: find matching passages, ask the model, run any tool it requests, reply.
Every failure becomes a short, safe message; details stay in the console.
"""

import os
from functools import lru_cache

from openai import OpenAI, OpenAIError

from projects.digital_twin.context import TWIN_SYSTEM_PROMPT
from projects.digital_twin.rag.chat import (
    direct_profile_link,
    log_usage,
    prompt_messages,
)
from projects.digital_twin.rag.embeddings import EmbeddingError
from projects.digital_twin.rag.settings import MAX_TOOL_ROUNDS
from projects.digital_twin.rag.vectors import IndexError as SemanticIndexError
from projects.digital_twin.tools import available_tools, handle_tool_calls

DEFAULT_MODEL = "openai.gpt-oss-20b"


class ChatNotConfigured(RuntimeError):
    """The chat endpoint settings are missing from the root .env."""


@lru_cache(maxsize=1)
def chat_client() -> OpenAI:
    """Build the client once. Bedrock's endpoint speaks the OpenAI format."""
    key = os.getenv("DIGITAL_TWIN_CHAT_API_KEY")
    base_url = os.getenv("DIGITAL_TWIN_CHAT_BASE_URL")
    if not key or not base_url:
        raise ChatNotConfigured(
            "Set DIGITAL_TWIN_CHAT_API_KEY and DIGITAL_TWIN_CHAT_BASE_URL in .env."
        )
    return OpenAI(api_key=key, base_url=base_url, timeout=60, max_retries=2)


def _answer(message: str, history: list) -> str:
    client = chat_client()  # Check settings before paying for an embedding.
    messages, _ = prompt_messages(TWIN_SYSTEM_PROMPT, history, message)
    request = {
        "model": os.getenv("DIGITAL_TWIN_CHAT_MODEL") or DEFAULT_MODEL,
        "messages": messages,
    }
    if tools := available_tools():
        request["tools"] = tools
    # The limit stops a model that keeps asking for tools.
    for round_number in range(MAX_TOOL_ROUNDS + 1):
        response = client.chat.completions.create(**request)
        log_usage(response)
        if not response.choices:
            return "The answer service returned no response. Please try again."
        reply = response.choices[0].message
        if not reply.tool_calls:
            return (
                reply.content
                or "I do not have enough verified information to answer that."
            )
        if round_number < MAX_TOOL_ROUNDS:
            messages.append(reply.model_dump(exclude_none=True))
            messages.extend(handle_tool_calls(reply.tool_calls))
    return (
        "I could not complete the follow-up action. Please contact me through LinkedIn."
    )


def chat(message: str, history: list) -> str:
    """Answer one visitor question. Never raises."""
    if not isinstance(message, str) or not message.strip():
        return "Please enter a question about my professional experience."
    try:
        # "What is your LinkedIn?" needs no model call.
        return direct_profile_link(message) or _answer(message, history)
    except ChatNotConfigured as error:
        print(f"[chat] {error}")
        return "The chat is not set up yet. The owner needs to add its settings."
    except SemanticIndexError as error:
        print(f"[chat] {error}")
        return "My knowledge index is temporarily unavailable. Please try again later."
    except EmbeddingError as error:
        print(f"[chat] {error}")
        return (
            "My knowledge search is temporarily unavailable. Please try again shortly."
        )
    except OpenAIError as error:
        print(f"[chat] Chat provider failure: {type(error).__name__}")
        return (
            "The answer service is temporarily unavailable. Please try again shortly."
        )
    except ValueError as error:
        # Length limits raise a readable "Please ..." message.
        text = str(error)
        return (
            text if text.startswith("Please ") else "I could not process that request."
        )
    except Exception as error:  # noqa: BLE001 - a visitor never sees a traceback.
        print(f"[chat] Request failed: {type(error).__name__}")
        return "I could not complete that request. Please try again."
