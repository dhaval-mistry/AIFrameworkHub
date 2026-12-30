"""Offline checks of the deployment files. Nothing here contacts AWS."""

import json
import re

import httpx
import pytest
from botocore.credentials import Credentials

from deploy import manage
from deploy.aws_stack import FIRST_START, key_permissions, template
from portal.app import login
from projects.digital_twin import chat_service
from shared.environment import REPOSITORY_ROOT
from shared.providers.aws.signing import AwsSignature

SERVER = REPOSITORY_ROOT / "deploy" / "server"


def settings() -> dict[str, str]:
    lines = (SERVER / "app-settings").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line and line[0] != "#")


def test_server_settings_hold_no_secrets():
    values = settings()
    assert not [k for k in values if re.search("KEY|SECRET|TOKEN|PASSWORD|PROFILE", k)]


def test_only_cloudfront_can_reach_the_server():
    rules = template()["Resources"]["Firewall"]["Properties"]["SecurityGroupIngress"]
    assert [rule["FromPort"] for rule in rules] == [80]
    assert "CidrIp" not in json.dumps(rules)


def test_role_has_no_wildcard_actions():
    policy = template()["Resources"]["ServerRole"]["Properties"]["Policies"][0]
    for statement in policy["PolicyDocument"]["Statement"]:
        assert not [action for action in statement["Action"] if "*" in action]
        assert {"Fn::Sub": "*"} not in statement["Resource"]


def test_role_covers_the_models_in_the_settings():
    policy = json.dumps(template()["Resources"]["ServerRole"])
    values = settings()
    assert values["STOCK_PICKER_MODEL"].removeprefix("bedrock/") in policy
    assert values["QUERY_QUEST_MODEL"] in policy


def test_first_start_uses_only_names_the_template_defines():
    text = FIRST_START.read_text(encoding="utf-8")
    names = set(re.findall(r"\$\{([^}]+)\}", text))
    known = set(template()["Parameters"]) | {"AWS::StackName", "AWS::Region"}
    assert names <= known
    assert len(text) < 16_000  # AWS limit for a first-start script.


def test_server_scripts_have_linux_line_endings():
    for file in SERVER.iterdir():
        assert b"\r" not in file.read_bytes(), file.name


class FakeSession:
    def get_credentials(self):
        return Credentials("test-id", "test-key", "test-session")


def test_requests_are_signed_instead_of_using_the_placeholder_key():
    seen = []

    def answer(request):
        seen.append(request)
        return httpx.Response(200)

    client = httpx.Client(
        auth=AwsSignature("bedrock-mantle", "us-east-1", FakeSession()),
        transport=httpx.MockTransport(answer),
    )
    client.post(
        "https://example.test/v1/x",
        json={"a": 1},
        headers={"Authorization": "Bearer u"},
    )
    header = seen[0].headers["authorization"]
    assert header.startswith("AWS4-HMAC-SHA256 Credential=test-id/")
    assert "/us-east-1/bedrock-mantle/aws4_request" in header
    assert seen[0].headers["x-amz-security-token"] == "test-session"


@pytest.fixture
def fresh_client(monkeypatch):
    monkeypatch.delenv("DIGITAL_TWIN_CHAT_API_KEY", raising=False)
    chat_service.chat_client.cache_clear()
    yield monkeypatch
    chat_service.chat_client.cache_clear()


def test_twin_signs_with_aws_when_there_is_no_key(fresh_client):
    url = settings()["DIGITAL_TWIN_CHAT_BASE_URL"]
    fresh_client.setenv("DIGITAL_TWIN_CHAT_BASE_URL", url)
    client = chat_service.chat_client()
    assert client._client.auth.region == "us-east-1"


def test_twin_never_signs_for_another_address(fresh_client):
    fresh_client.setenv(
        "DIGITAL_TWIN_CHAT_BASE_URL",
        "https://bedrock-mantle.us-east-1.api.aws.evil.test/v1",
    )
    with pytest.raises(chat_service.ChatNotConfigured):
        chat_service.chat_client()


@pytest.mark.parametrize("state, branches", [(" M file", "x"), ("", "")])
def test_only_committed_and_pushed_work_can_go_live(monkeypatch, state, branches):
    replies = {"status": state, "rev-parse": "a" * 40, "branch": branches}
    monkeypatch.setattr(manage, "git", lambda *args: replies[args[0]])
    with pytest.raises(SystemExit):
        manage.pushed_commit()


class FakeCloud:
    """Stands in for the certificate service and CloudFormation."""

    def __init__(self, touched, status="ISSUED"):
        self.touched, self.status, self.calls = touched, status, []

    def client(self, *_, **__):
        return self

    def get_paginator(self, _):
        return self

    def get_waiter(self, _):
        return self

    def wait(self, **_):
        pass

    def paginate(self, **_):
        summary = {"DomainName": "way.example.com", "CertificateArn": "arn"}
        return [{"CertificateSummaryList": [summary]}]

    def describe_certificate(self, **_):
        return {
            "Certificate": {
                "Status": self.status,
                "CertificateArn": "arn",
                "CreatedAt": 1,
            }
        }

    def create_change_set(self, **values):
        self.parameters = values["Parameters"]

    def describe_change_set(self, **_):
        changes = [{"ResourceChange": {"LogicalResourceId": n}} for n in self.touched]
        return {"Changes": changes}

    def execute_change_set(self, **_):
        self.calls.append("execute")

    def delete_change_set(self, **_):
        self.calls.append("delete")


def test_domain_changes_only_the_public_address():
    cloud = FakeCloud(["Website"])
    manage.domain(cloud, "way.example.com")
    assert cloud.calls == ["execute"]
    kept = {p["ParameterKey"] for p in cloud.parameters if p.get("UsePreviousValue")}
    assert {"Commit", "ImageId", "OriginSecret"} <= kept


def test_domain_stops_if_the_server_would_change():
    cloud = FakeCloud(["Server", "Website"])
    with pytest.raises(SystemExit):
        manage.domain(cloud, "way.example.com")
    assert cloud.calls == ["delete"]


def test_domain_waits_for_the_certificate():
    cloud = FakeCloud(["Website"], status="PENDING_VALIDATION")
    with pytest.raises(SystemExit):
        manage.domain(cloud, "way.example.com")
    assert cloud.calls == []


def test_stored_key_can_do_only_what_the_role_does():
    rights = key_permissions("123456789012", "us-east-2")["Statement"]
    actions = {action for right in rights for action in right["Action"]}
    assert actions == {
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
        "bedrock-mantle:CreateInference",
        "bedrock-agentcore:InvokeWebSearch",
    }
    assert "${" not in json.dumps(rights)
    assert not [right for right in rights if "*" in right["Resource"]]


def test_login_is_off_by_default_and_never_half_set(monkeypatch):
    monkeypatch.delenv("WAYHALL_LOGIN", raising=False)
    assert login() is None
    monkeypatch.setenv("WAYHALL_LOGIN", "guest:a:b")
    assert login() == ("guest", "a:b")
    for wrong in ("guest", "guest:", ":secret"):
        monkeypatch.setenv("WAYHALL_LOGIN", wrong)
        with pytest.raises(SystemExit):
            login()


def test_server_reads_the_same_sites_as_a_local_setup():
    def sites(path):
        lines = path.read_text(encoding="utf-8").splitlines()
        return {line for line in lines if re.match(r"STOCK_PICKER_\w+_DOMAINS=.", line)}

    server = sites(SERVER / "app-settings")
    assert len([line for line in server if "_PREFERRED_" in line]) == 4
    assert server == sites(REPOSITORY_ROOT / ".env.example")
