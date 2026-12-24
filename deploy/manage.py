"""Create, check and update Wayhall on AWS, one step at a time.

    python run.py deploy/manage.py plan      show what would be used; changes nothing
    python run.py deploy/manage.py prepare   ask AWS to list what it would create
    python run.py deploy/manage.py create    create it; costs start here
    python run.py deploy/manage.py status    show progress and the web address
    python run.py deploy/manage.py update    put the latest pushed commit live

Uses the AWS profile from the root .env. Deleting is left to the AWS console, so
it can never happen by mistyping a command here.
"""

import argparse
import json
import re
import secrets
import subprocess
import time

import boto3
from botocore.exceptions import ClientError

from deploy.aws_stack import DISK_GB, SERVER_TYPE, template
from shared.environment import REPOSITORY_ROOT

STACK = "wayhall"
CHANGE_SET = "first-release"
REGION = "us-east-2"


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=REPOSITORY_ROOT, text=True
    ).strip()


def pushed_commit() -> tuple[str, str]:
    """The server downloads from GitHub, so only pushed work can go live."""
    if git("status", "--porcelain"):
        raise SystemExit("Commit your changes first; the server would not get them.")
    commit = git("rev-parse", "HEAD")
    if not git("branch", "--remotes", "--contains", commit):
        raise SystemExit("Push this commit to GitHub first.")
    url = git("remote", "get-url", "origin")
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", url):
        raise SystemExit(
            "The origin remote must be a plain https://github.com address."
        )
    return url, commit


def network(aws) -> dict[str, str]:
    """Use the account's default network and the newest Amazon Linux image."""
    ec2 = aws.client("ec2")
    vpcs = ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])
    if not vpcs["Vpcs"]:
        raise SystemExit(f"This account has no default network (VPC) in {REGION}.")
    vpc = vpcs["Vpcs"][0]["VpcId"]
    # Not every zone offers every server type.
    offers = ec2.describe_instance_type_offerings(
        LocationType="availability-zone",
        Filters=[{"Name": "instance-type", "Values": [SERVER_TYPE]}],
    )["InstanceTypeOfferings"]
    zones = {offer["Location"] for offer in offers}
    subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}])
    subnet = next(
        item["SubnetId"]
        for item in subnets["Subnets"]
        if item["MapPublicIpOnLaunch"] and item["AvailabilityZone"] in zones
    )
    image = aws.client("ssm").get_parameter(
        Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
    )["Parameter"]["Value"]
    prefixes = ec2.describe_managed_prefix_lists(
        Filters=[
            {
                "Name": "prefix-list-name",
                "Values": ["com.amazonaws.global.cloudfront.origin-facing"],
            }
        ]
    )["PrefixLists"]
    return {
        "VpcId": vpc,
        "SubnetId": subnet,
        "ImageId": image,
        "CloudFrontPrefixList": prefixes[0]["PrefixListId"],
    }


def plan(aws) -> dict[str, str]:
    repository, commit = pushed_commit()
    values = network(aws) | {"Repository": repository, "Commit": commit}
    body = json.dumps(template())
    aws.client("cloudformation").validate_template(TemplateBody=body)
    print(f"Server: {SERVER_TYPE}, {DISK_GB} GB disk, about $21 a month plus AI usage")
    for name, value in values.items():
        print(f"{name}: {value}")
    return values


def prepare(aws) -> None:
    values = plan(aws)
    cloud = aws.client("cloudformation")
    values["OriginSecret"] = secrets.token_urlsafe(32)
    cloud.create_change_set(
        StackName=STACK,
        ChangeSetName=CHANGE_SET,
        ChangeSetType="CREATE",  # AWS refuses this if the stack already exists.
        TemplateBody=json.dumps(template()),
        Capabilities=["CAPABILITY_IAM"],
        Parameters=[
            {"ParameterKey": name, "ParameterValue": value}
            for name, value in values.items()
        ],
        Tags=[{"Key": "Project", "Value": "Wayhall"}],
    )
    cloud.get_waiter("change_set_create_complete").wait(
        StackName=STACK, ChangeSetName=CHANGE_SET, WaiterConfig={"Delay": 3}
    )
    print("\nAWS would create:")
    changes = cloud.describe_change_set(StackName=STACK, ChangeSetName=CHANGE_SET)
    for change in changes["Changes"]:
        item = change["ResourceChange"]
        print(
            f"  {item['Action']} {item['LogicalResourceId']} ({item['ResourceType']})"
        )
    print("\nNothing is running yet. 'create' starts it.")


def create(aws) -> None:
    aws.client("cloudformation").execute_change_set(
        StackName=STACK, ChangeSetName=CHANGE_SET
    )
    print("Creation started. It takes about 15 minutes; check with 'status'.")


def outputs(aws) -> tuple[str, dict[str, str]]:
    stack = aws.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]
    return stack["StackStatus"], {
        item["OutputKey"]: item["OutputValue"] for item in stack.get("Outputs", [])
    }


def status(aws) -> None:
    state, values = outputs(aws)
    print(f"Stack: {state}")
    for name, value in values.items():
        print(f"{name}: {value}")
    events = aws.client("cloudformation").describe_stack_events(StackName=STACK)
    for event in reversed(events["StackEvents"][:12]):
        reason = event.get("ResourceStatusReason", "")
        print(f"  {event['LogicalResourceId']} {event['ResourceStatus']} {reason}")


def update(aws) -> None:
    """Run release.sh on the server through Systems Manager; no SSH needed."""
    _, commit = pushed_commit()
    server = outputs(aws)[1]["ServerId"]
    systems = aws.client("ssm")
    # Fetch first, so the new commit's own release script does the work.
    script = [
        "set -e",
        "cd /opt/wayhall",
        f"git fetch -q --depth 1 origin {commit}",
        f"git checkout -q --force --detach {commit}",
        f"bash deploy/server/release.sh {commit}",
    ]
    command = systems.send_command(
        InstanceIds=[server],
        DocumentName="AWS-RunShellScript",
        Parameters={"commands": script, "executionTimeout": ["1800"]},
    )["Command"]["CommandId"]
    print(f"Updating to {commit}. This takes a few minutes.")
    while True:
        time.sleep(10)
        result = systems.get_command_invocation(CommandId=command, InstanceId=server)
        if result["Status"] not in ("Pending", "InProgress", "Delayed"):
            break
    print(result["StandardOutputContent"][-1500:])
    if result["Status"] != "Success":
        raise SystemExit(f"Update ended as {result['Status']}. See the lines above.")


STEPS = {
    "plan": plan,
    "prepare": prepare,
    "create": create,
    "status": status,
    "update": update,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Wayhall on AWS.")
    parser.add_argument("step", choices=STEPS)
    step = parser.parse_args().step
    aws = boto3.Session(region_name=REGION)
    try:
        account = aws.client("sts").get_caller_identity()["Account"]
        print(f"AWS account ending {account[-4:]}, region {REGION}")
        STEPS[step](aws)
    except ClientError as error:
        detail = error.response["Error"]
        raise SystemExit(
            f"AWS refused: {detail['Code']}. {detail['Message']}"
        ) from None


if __name__ == "__main__":
    main()
