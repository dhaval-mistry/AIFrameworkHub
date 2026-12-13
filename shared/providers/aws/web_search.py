"""Framework-independent AWS AgentCore Web Search service."""

import json
import os
import subprocess

from shared.dates import publication_date, research_timezone
from shared.settings import WebSearchSettings


def search_web(
    query: str,
    max_results: int | None = None,
    *,
    filters: dict | None = None,
    before_request=None,
) -> list[dict]:
    """Search the web using AWS AgentCore and return structured results.

    Uses AWS CLI temporarily because the current CrewAI version
    restricts the supported Boto3 version.
    """

    if not query.strip():
        raise ValueError("Search query cannot be empty.")
    if len(query) > 200:
        raise ValueError("AWS search queries cannot exceed 200 characters.")

    # Limit model-visible evidence, not identity or publication metadata.
    settings = WebSearchSettings.from_environment()
    max_results = settings.default_results if max_results is None else max_results
    if type(max_results) is not int or not 1 <= max_results <= settings.max_results:
        raise ValueError("Requested search results exceed the configured range.")
    text_limit = settings.max_text_chars
    timezone = research_timezone()

    region = os.getenv("AWS_DEFAULT_REGION", "us-east-2")

    # Pass arguments separately to avoid shell interpretation.
    command = [
        "aws",
        "bedrock-agentcore",
        "invoke-web-search",
        "--region",
        region,
        "--web-search-id",
        "web-search.v1",
        "--search-query",
        query,
        "--max-results",
        str(max_results),
        "--output",
        "json",
        "--no-cli-pager",
    ]

    if filters is not None:
        command.extend(["--filters", json.dumps(filters)])

    # AWS CLI inherits authentication from the environment.
    # Prefer existing profiles or IAM roles over embedded credentials.
    # Force AWS CLI to return UTF-8 encoded output,
    # regardless of the operating system's default encoding.
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["AWS_CLI_OUTPUT_ENCODING"] = "utf-8"
    # One reservation permits one outgoing attempt, including failed requests.
    # Prevent hidden AWS CLI retries from exceeding the application budget.
    env["AWS_MAX_ATTEMPTS"] = "1"

    if before_request is not None:
        before_request()
    result = subprocess.run(
        command,
        capture_output=True,
        encoding="utf-8",
        env=env,
        timeout=60,
        check=True,
    )

    response = json.loads(result.stdout)
    if not isinstance(response, dict) or not isinstance(response.get("results"), list):
        raise TypeError("AWS search response requires a results array.")

    results = []
    for item in response["results"]:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise TypeError("AWS search result requires a text extract.")
        item = dict(item)
        # Keep AWS's original publishedAt timestamp for provenance. Do not
        # truncate it to its UTC date before converting to the research zone.
        normalized = publication_date(item.get("publishedAt"))
        item["published_date"] = normalized.isoformat() if normalized else None
        item["publication_timezone"] = timezone.key
        text = item.get("text", "")
        item["text_truncated"] = len(text) > text_limit
        item["text"] = text[:text_limit]
        results.append(item)
    return results
