"""Authenticate through the same AWS profile/role chain as native Bedrock."""

import os

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


class AWSAuthenticationError(RuntimeError):
    """A sanitized, actionable preflight failure safe to show in the CLI."""


def check_aws_authentication() -> None:
    """Validate credentials with STS without printing identity or credentials.

    STS also detects expired static session credentials, unlike merely checking
    whether credentials exist. Runtime IAM roles need no local profile/login.
    """
    try:
        session = boto3.Session()
        session.client(
            "sts",
            config=Config(
                connect_timeout=5, read_timeout=10, retries={"max_attempts": 0}
            ),
        ).get_caller_identity()
    except (BotoCoreError, ClientError) as exc:
        profile = os.getenv("AWS_PROFILE") or os.getenv("AWS_DEFAULT_PROFILE")
        command = "aws login"
        if profile:
            # A PowerShell single-quoted argument cannot interpolate commands.
            profile = "".join(c for c in profile if c.isprintable()).replace("'", "''")
            command += f" --profile '{profile}'"
        raise AWSAuthenticationError(
            "AWS authentication preflight failed. For a local login session, run "
            f"{command}. For IAM roles, verify the runtime role credentials and STS connectivity."
        ) from exc
