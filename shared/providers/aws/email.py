"""Send one email through Amazon SES: plain text, with an optional HTML version.

Uses the same AWS profile or IAM role as the rest of the project, so there is
no mail password to store. SES only sends from an address it has verified.
"""

import os

import boto3
from botocore.config import Config


def send_email(
    sender: str,
    recipient: str,
    subject: str,
    body: str,
    html: str | None = None,
    bcc: str = "",
) -> None:
    """Raise a botocore error if SES does not accept the message."""
    destination = {"ToAddresses": [recipient]}
    if bcc and bcc.lower() != recipient.lower():  # Never send the same person two.
        destination["BccAddresses"] = [bcc]
    content = {"Text": {"Data": body, "Charset": "UTF-8"}}
    if html:  # Mail apps show the HTML version when they can.
        content["Html"] = {"Data": html, "Charset": "UTF-8"}
    client = boto3.client(
        "sesv2",
        # SES verifies a sender per region, which may differ from the models' region.
        region_name=os.getenv("AWS_SES_REGION")
        or os.getenv("AWS_DEFAULT_REGION", "us-east-2"),
        config=Config(connect_timeout=5, read_timeout=15),
    )
    client.send_email(
        FromEmailAddress=sender,
        Destination=destination,
        Content={
            "Simple": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": content,
            }
        },
    )
