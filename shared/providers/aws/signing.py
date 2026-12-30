"""Sign HTTP requests with AWS credentials, so no API key has to be stored.

On the server the credentials come from its limited key, or from a server role.
Signing works for any AWS address; the caller decides which one is safe to use.
"""

import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.session import Session


class AwsSignature(httpx.Auth):
    """Add an AWS signature to each request, including retries."""

    requires_request_body = True  # The signature covers the body.

    def __init__(self, service: str, region: str, session: Session | None = None):
        self.service = service
        self.region = region
        self.session = session or Session()

    def auth_flow(self, request: httpx.Request):
        # Ask every time: role credentials expire and are replaced.
        credentials = self.session.get_credentials()
        if credentials is None:
            raise httpx.RequestError("No AWS credentials found.", request=request)
        signed = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers={"Content-Type": request.headers.get("Content-Type", "")},
        )
        SigV4Auth(
            credentials.get_frozen_credentials(), self.service, self.region
        ).add_auth(signed)
        # Replaces the client's own Authorization header.
        request.headers.update(dict(signed.headers.items()))
        yield request
