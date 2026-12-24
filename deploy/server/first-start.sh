#!/bin/bash
# EC2 runs this once, when the server is created. CloudFormation fills in the
# names inside dollar-brace marks; everything else is in release.sh.
set -euo pipefail
exec > >(tee -a /var/log/wayhall-first-start.log) 2>&1

dnf install -y aws-cfn-bootstrap docker git
# Always tell CloudFormation how it went, so a failure does not wait 30 minutes.
trap 'status=$?; /opt/aws/bin/cfn-signal -e "$status" --stack "${AWS::StackName}" --resource Server --region "${AWS::Region}"' EXIT

# 2 GB of disk as spare memory: building the image and research runs need it.
dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

systemctl enable --now docker
install -d -m 700 /etc/wayhall
install -d -m 700 -o 10001 -g 10001 /var/lib/wayhall
(umask 077; echo '${OriginSecret}' > /etc/wayhall/origin-secret)

git init -q /opt/wayhall
git -C /opt/wayhall remote add origin "${Repository}"
git -C /opt/wayhall fetch -q --depth 1 origin "${Commit}"
git -C /opt/wayhall checkout -q --detach "${Commit}"
bash /opt/wayhall/deploy/server/release.sh "${Commit}"
