"""Send one plain-text email through Amazon SES.

Uses the same AWS profile or IAM role as the rest of the project, so there is
no mail password to store. SES only sends from an address it has verified.
"""

import os

import boto3
from botocore.config import Config


def send_text_email(sender: str, recipient: str, subject: str, body: str) -> None:
    """Raise a botocore error if SES does not accept the message."""
    client = boto3.client(
        "sesv2",
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-2"),
        config=Config(connect_timeout=5, read_timeout=15),
    )
    client.send_email(
        FromEmailAddress=sender,
        Destination={"ToAddresses": [recipient]},
        Content={
            "Simple": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": body, "Charset": "UTF-8"}},
            }
        },
    )
