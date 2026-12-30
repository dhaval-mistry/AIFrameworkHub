"""Everything Wayhall needs in AWS, as one CloudFormation template.

Like a Bicep file: it describes the result, and AWS works out the steps.
Read it from top to bottom: permissions, firewall, server, public address.
"""

import json
import sys
from pathlib import Path

SERVER_TYPE = "t3.small"  # 2 GB memory, about $15 a month.
DISK_GB = 25
FIRST_START = Path(__file__).parent / "server" / "first-start.sh"
TAGS = [{"Key": "Project", "Value": "Wayhall"}, {"Key": "Name", "Value": "Wayhall"}]
ANY_VIEWER_HEADER = "216adef6-5c7f-47e4-b989-5492eafa07d3"  # AWS policy: AllViewer
NO_CACHE = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"  # AWS policy: CachingDisabled


def ref(name: str) -> dict:
    return {"Ref": name}


def sub(text: str) -> dict:
    """Let AWS fill in ${...} names such as the region and account."""
    return {"Fn::Sub": text}


def attribute(resource: str, name: str) -> dict:
    return {"Fn::GetAtt": [resource, name]}


def when_named(yes, no) -> dict:
    """Choose a value by whether the site has its own domain name."""
    return {"Fn::If": ["HasSiteName", yes, no]}


def allow(actions: list[str], resources: list[str]) -> dict:
    return {
        "Effect": "Allow",
        "Action": actions,
        "Resource": [sub(resource) for resource in resources],
    }


def permissions() -> list[dict]:
    """What the server may do. Anything missing here is refused by AWS."""
    models = "arn:${AWS::Partition}:bedrock:%s::foundation-model/%s"
    claude = "anthropic.claude-sonnet-4-6"
    return [
        # Stock Lens, the Digital Twin's search, and QueryQuest. The "us."
        # Claude profile may run in any of three regions.
        allow(
            ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            [
                models % ("${AWS::Region}", "deepseek.v3.2"),
                models % ("${AWS::Region}", "amazon.titan-embed-text-v2:0"),
                (
                    "arn:${AWS::Partition}:bedrock:${AWS::Region}:${AWS::AccountId}"
                    f":inference-profile/us.{claude}"
                ),
                *(
                    models % (r, claude)
                    for r in ("us-east-1", "us-east-2", "us-west-2")
                ),
            ],
        ),
        # The Digital Twin's chat model.
        allow(
            ["bedrock-mantle:CreateInference"],
            [
                (
                    "arn:${AWS::Partition}:bedrock-mantle:us-east-1:"
                    "${AWS::AccountId}:project/*"
                )
            ],
        ),
        allow(
            ["bedrock-agentcore:InvokeWebSearch"],
            [
                (
                    "arn:${AWS::Partition}:bedrock-agentcore:${AWS::Region}"
                    ":aws:tool/web-search.v1"
                )
            ],
        ),
        # Lets the first start report "ready" or "failed".
        allow(
            ["cloudformation:SignalResource"],
            [
                (
                    "arn:${AWS::Partition}:cloudformation:${AWS::Region}"
                    ":${AWS::AccountId}:stack/${AWS::StackName}/*"
                )
            ],
        ),
    ]


def key_permissions(account: str, region: str) -> dict:
    """The same rights for a stored key, for a server outside this stack."""
    text = json.dumps([p for p in permissions() if "cloudformation" not in str(p)])
    for name, value in {
        "Partition": "aws",
        "Region": region,
        "AccountId": account,
    }.items():
        text = text.replace("${AWS::" + name + "}", value)
    rights = [
        {**p, "Resource": [r["Fn::Sub"] for r in p["Resource"]]}
        for p in json.loads(text)
    ]
    return {"Version": "2012-10-17", "Statement": rights}


def role() -> dict:
    """The server's identity, like a Managed Identity in Azure."""
    return {
        "Type": "AWS::IAM::Role",
        "Properties": {
            "AssumeRolePolicyDocument": {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"Service": "ec2.amazonaws.com"},
                        "Action": "sts:AssumeRole",
                    }
                ],
            },
            # Opens a terminal through the AWS console, so no SSH port is needed.
            "ManagedPolicyArns": [
                sub(
                    "arn:${AWS::Partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
                )
            ],
            "Policies": [
                {
                    "PolicyName": "Wayhall",
                    "PolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": permissions(),
                    },
                }
            ],
            "Tags": TAGS,
        },
    }


def firewall() -> dict:
    """Like an NSG: only CloudFront may connect, and only to port 80."""
    return {
        "Type": "AWS::EC2::SecurityGroup",
        "Properties": {
            "GroupDescription": "Wayhall: web traffic from CloudFront only",
            "VpcId": ref("VpcId"),
            "SecurityGroupIngress": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 80,
                    "ToPort": 80,
                    "SourcePrefixListId": ref("CloudFrontPrefixList"),
                }
            ],
            "Tags": TAGS,
        },
    }


def server() -> dict:
    return {
        "Type": "AWS::EC2::Instance",
        # The stack counts as created only after Wayhall itself answers.
        "CreationPolicy": {"ResourceSignal": {"Timeout": "PT30M"}},
        "Properties": {
            "ImageId": ref("ImageId"),
            "InstanceType": SERVER_TYPE,
            "CreditSpecification": {"CPUCredits": "standard"},  # No extra CPU cost.
            "IamInstanceProfile": ref("ServerProfile"),
            "SubnetId": ref("SubnetId"),
            "SecurityGroupIds": [ref("Firewall")],
            "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled"},
            "BlockDeviceMappings": [
                {
                    "DeviceName": "/dev/xvda",
                    "Ebs": {
                        "VolumeSize": DISK_GB,
                        "VolumeType": "gp3",
                        "Encrypted": True,
                        "DeleteOnTermination": True,
                    },
                }
            ],
            "UserData": {"Fn::Base64": sub(FIRST_START.read_text(encoding="utf-8"))},
            "Tags": TAGS,
        },
    }


def website() -> dict:
    """CloudFront gives a free HTTPS address, like Azure Front Door."""
    ip_with_dashes = {"Fn::Join": ["-", {"Fn::Split": [".", ref("PublicIp")]}]}
    server_address = {
        "Fn::Join": [
            "",
            ["ec2-", ip_with_dashes, ".", ref("AWS::Region"), ".compute.amazonaws.com"],
        ]
    }
    return {
        "Type": "AWS::CloudFront::Distribution",
        "DependsOn": "PublicIpLink",
        "Properties": {
            "DistributionConfig": {
                "Enabled": True,
                "Comment": "Wayhall",
                "PriceClass": "PriceClass_100",
                "HttpVersion": "http2",
                "IPV6Enabled": True,
                "Origins": [
                    {
                        "Id": "WayhallServer",
                        "DomainName": server_address,
                        # Proves to Nginx that a request came through this address.
                        "OriginCustomHeaders": [
                            {
                                "HeaderName": "X-Wayhall-Origin",
                                "HeaderValue": ref("OriginSecret"),
                            }
                        ],
                        "CustomOriginConfig": {
                            "HTTPPort": 80,
                            "OriginProtocolPolicy": "http-only",
                            "OriginReadTimeout": 60,
                        },
                    }
                ],
                "DefaultCacheBehavior": {
                    "TargetOriginId": "WayhallServer",
                    "ViewerProtocolPolicy": "redirect-to-https",
                    "AllowedMethods": [
                        "GET",
                        "HEAD",
                        "OPTIONS",
                        "PUT",
                        "PATCH",
                        "POST",
                        "DELETE",
                    ],
                    "Compress": True,
                    "CachePolicyId": NO_CACHE,
                    "OriginRequestPolicyId": ANY_VIEWER_HEADER,
                },
                # Our own name when we have one, otherwise only the AWS address.
                "Aliases": when_named([ref("SiteName")], ref("AWS::NoValue")),
                "ViewerCertificate": when_named(
                    {
                        "AcmCertificateArn": ref("CertificateArn"),
                        "SslSupportMethod": "sni-only",
                        "MinimumProtocolVersion": "TLSv1.2_2021",
                    },
                    {"CloudFrontDefaultCertificate": True},
                ),
                # Show the site again right after a restart, not a saved error.
                "CustomErrorResponses": [
                    {"ErrorCode": code, "ErrorCachingMinTTL": 0}
                    for code in (403, 404, 500, 502, 503, 504)
                ],
            },
            "Tags": TAGS,
        },
    }


def template() -> dict:
    secret = {"Type": "String", "NoEcho": True, "AllowedPattern": "[A-Za-z0-9_-]{32,}"}
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Wayhall: one server, its role, a firewall and an HTTPS address",
        "Parameters": {
            "VpcId": {"Type": "AWS::EC2::VPC::Id"},
            "SubnetId": {"Type": "AWS::EC2::Subnet::Id"},
            "ImageId": {"Type": "AWS::EC2::Image::Id"},
            "CloudFrontPrefixList": {"Type": "String"},
            "Repository": {
                "Type": "String",
                "AllowedPattern": r"https://github\.com/\S+",
            },
            "Commit": {"Type": "String", "AllowedPattern": "[a-f0-9]{40}"},
            "OriginSecret": secret,
            "SiteName": {"Type": "String", "Default": ""},
            "CertificateArn": {"Type": "String", "Default": ""},
        },
        "Conditions": {
            "HasSiteName": {"Fn::Not": [{"Fn::Equals": [ref("SiteName"), ""]}]}
        },
        "Resources": {
            "ServerRole": role(),
            "ServerProfile": {
                "Type": "AWS::IAM::InstanceProfile",
                "Properties": {"Roles": [ref("ServerRole")]},
            },
            "Firewall": firewall(),
            "Server": server(),
            "PublicIp": {
                "Type": "AWS::EC2::EIP",
                "Properties": {"Domain": "vpc", "Tags": TAGS},
            },
            "PublicIpLink": {
                "Type": "AWS::EC2::EIPAssociation",
                "Properties": {
                    "AllocationId": attribute("PublicIp", "AllocationId"),
                    "InstanceId": ref("Server"),
                },
            },
            "Website": website(),
        },
        "Outputs": {
            "WebsiteUrl": {"Value": sub("https://${Website.DomainName}")},
            "ServerId": {"Value": ref("Server")},
        },
    }


if __name__ == "__main__":
    if sys.argv[1:2] == ["key"]:  # key ACCOUNT_ID
        print(json.dumps(key_permissions(sys.argv[2], "us-east-2"), indent=2))
    else:
        print(json.dumps(template(), indent=2))
