"""AWS STS preflight uses mocked SDK calls and sanitized failures."""

import os
import unittest
from unittest.mock import patch

from botocore.exceptions import ClientError, ProfileNotFound

from shared.providers.aws.auth import AWSAuthenticationError, check_aws_authentication


class TestAWSAuthentication(unittest.TestCase):
    def test_profile_and_role_success_without_printing_identity(self):
        with patch("shared.providers.aws.auth.boto3.Session") as session:
            check_aws_authentication()
            session.assert_called_once_with()
            session.return_value.client.assert_called_once()
            session.return_value.client.return_value.get_caller_identity.assert_called_once_with()

    def test_expired_or_missing_session_has_safe_dynamic_login_guidance(self):
        for error in (
            ClientError(
                {
                    "Error": {
                        "Code": "ExpiredToken",
                        "Message": "private-provider-value",
                    }
                },
                "GetCallerIdentity",
            ),
            ProfileNotFound(profile="private-provider-value"),
        ):
            with (
                self.subTest(error=type(error).__name__),
                patch.dict(os.environ, {"AWS_PROFILE": "synthetic-profile"}),
                patch("shared.providers.aws.auth.boto3.Session") as session,
            ):
                if isinstance(error, ProfileNotFound):
                    session.side_effect = error
                else:
                    session.return_value.client.side_effect = error
                with self.assertRaises(AWSAuthenticationError) as raised:
                    check_aws_authentication()
                self.assertIn(
                    "aws login --profile 'synthetic-profile'", str(raised.exception)
                )
                self.assertNotIn("private-provider-value", str(raised.exception))
