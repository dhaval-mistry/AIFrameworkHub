"""Offline guard applied to every pytest run in this repository.

Routine verification must never reach AWS. Mocks can be bypassed silently (for
example, CrewAI's JSON loader replaces a test's fake ``llm_config`` module with
the real one), and application code may swallow the resulting provider error,
so a passing test alone does not prove that nothing left the machine.

This guard therefore blocks, at the lowest shared layers:

* non-loopback socket connections (Bedrock, STS, sign-in refresh, IMDS);
* real botocore API calls, before request signing can refresh credentials;
* AWS CLI subprocesses (the AgentCore Web Search transport).

Every blocked attempt is recorded and fails the test that made it, even when
the code under test catches the exception. Tests that mock transport above
these layers (subprocess.run patches, fake Bedrock clients) are unaffected.
"""

import os
import socket
import subprocess
from pathlib import Path

import pytest

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_AWS_CLI = {"aws", "aws.exe", "aws.cmd"}
_attempts: list[str] = []


def _blocked(kind: str, detail: str) -> Exception:
    _attempts.append(f"{kind}: {detail}")
    return ConnectionRefusedError(f"Offline test guard blocked {kind}: {detail}")


def _external(address) -> bool:
    # AF_UNIX paths and other non-tuple addresses are local by definition.
    return isinstance(address, tuple) and str(address[0]) not in _LOOPBACK


def _install() -> None:
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def connect(sock, address):
        if _external(address):
            raise _blocked("network connection", repr(address[:2]))
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if _external(address):
            raise _blocked("network connection", repr(address[:2]))
        return original_connect_ex(sock, address)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex

    original_popen = subprocess.Popen.__init__

    def popen(self, args, *rest, **kwargs):
        if isinstance(args, (str, bytes)):
            words = os.fsdecode(args).split()
            first = words[0] if words else ""
        elif isinstance(args, os.PathLike):
            first = os.fsdecode(args)
        else:
            first = os.fsdecode(next(iter(args), ""))
        name = Path(first.strip('"')).name
        if name.lower() in _AWS_CLI:
            raise _blocked("AWS CLI subprocess", name)
        return original_popen(self, args, *rest, **kwargs)

    subprocess.Popen.__init__ = popen

    from botocore.client import BaseClient

    def make_api_call(self, operation_name, api_params):
        raise _blocked(
            "AWS API call", f"{self.meta.service_model.service_name}.{operation_name}"
        )

    BaseClient._make_api_call = make_api_call
    # No instance-metadata credential lookups from a developer machine.
    os.environ["AWS_EC2_METADATA_DISABLED"] = "true"


def pytest_configure(config):
    _install()


@pytest.fixture(autouse=True)
def _fail_on_blocked_external_access():
    _attempts.clear()
    yield
    if _attempts:
        found = sorted(set(_attempts))
        _attempts.clear()
        pytest.fail(
            "Offline test attempted external access (blocked): " + "; ".join(found),
            pytrace=False,
        )
