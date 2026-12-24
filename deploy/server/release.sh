#!/bin/bash
# Put one Git commit live. Runs on the server, for the first start and updates.
# Usage: release.sh <full commit id>
set -euo pipefail
commit="$1"
[[ "$commit" =~ ^[a-f0-9]{40}$ ]] || { echo "Give a full commit id."; exit 1; }
cd /opt/wayhall

git fetch --depth 1 origin "$commit"
git checkout --force --detach "$commit"

# Build before touching the running site, so a failed build changes nothing.
docker build -t wayhall:live .
docker pull -q nginx:1.28-alpine

install -m 600 deploy/server/app-settings /etc/wayhall/app-settings
install -m 600 deploy/server/nginx.conf /etc/wayhall/nginx.conf
secret="$(cat /etc/wayhall/origin-secret)"
sed -i "s|__ORIGIN_SECRET__|$secret|" /etc/wayhall/nginx.conf
install -m 644 deploy/server/*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable wayhall wayhall-proxy
systemctl restart wayhall wayhall-proxy

# Ready means the app answers through Nginx.
for _ in $(seq 1 90); do
  if curl -fs -o /dev/null -H "X-Wayhall-Origin: $secret" http://127.0.0.1/; then
    echo "Wayhall is ready: $commit"
    docker image prune -f > /dev/null
    exit 0
  fi
  sleep 2
done
echo "Wayhall did not start. Its last messages:"
docker logs --tail 40 wayhall
exit 1
