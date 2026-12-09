"""Framework-independent AWS AgentCore Web Search service."""

import json
import os
import subprocess

from shared.dates import publication_date, research_timezone


def search_web(
    query: str,
    max_results: int = 3,
) -> list[dict]:
    """Search the web using AWS AgentCore and return structured results.

    Uses AWS CLI temporarily because the current CrewAI version
    restricts the supported Boto3 version.
    """

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    # Limit model-visible evidence, not identity or publication metadata.
    text_limit = int(os.getenv("WEB_SEARCH_MAX_TEXT_CHARS", "2000"))
    if text_limit < 1:
        raise ValueError("WEB_SEARCH_MAX_TEXT_CHARS must be a positive integer.")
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

    # AWS CLI inherits authentication from the environment.
    # Prefer existing profiles or IAM roles over embedded credentials.
    # Force AWS CLI to return UTF-8 encoded output,
    # regardless of the operating system's default encoding.
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["AWS_CLI_OUTPUT_ENCODING"] = "utf-8"

    result = subprocess.run(
        command,
        capture_output=True,
        encoding="utf-8",
        env=env,
        timeout=60,
        check=True,
    )

    response = json.loads(result.stdout)

    results = []
    for item in response["results"]:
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
