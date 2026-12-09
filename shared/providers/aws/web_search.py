
"""Framework-independent AWS AgentCore Web Search service."""

import json
import os
import subprocess


def search_web(
    query: str,
    max_results: int = 5,
) -> list[dict]:
    """Search the web using AWS AgentCore and return structured results.

    Uses AWS CLI temporarily because the current CrewAI version
    restricts the supported Boto3 version.
    """

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    region = os.getenv("AWS_DEFAULT_REGION", "us-east-2")

    # Pass arguments separately to avoid shell interpretation.
    command = [
        "aws",
        "bedrock-agentcore",
        "invoke-web-search",
        "--region", region,
        "--web-search-id", "web-search.v1",
        "--search-query", query,
        "--max-results", str(max_results),
        "--output", "json",
        "--no-cli-pager",
    ]

    # AWS CLI inherits authentication from the environment.
    # This avoids hardcoding the local queryquest profile.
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

    return response["results"]
