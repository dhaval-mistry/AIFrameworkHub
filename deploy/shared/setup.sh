#!/bin/bash
# Starts or updates Wayhall on the shared server. Safe to run again.
#   setup.sh          asks only for what is missing
#   setup.sh open     removes the password, so everyone can open Wayhall
set -euo pipefail
umask 077
cd "$(dirname "$0")"
door=${FRONT_DOOR:-$HOME/unshaken/deploy/front-door}
export WAYHALL_PRIVATE=$HOME/.wayhall/private.env
WAYHALL_VERSION=${WAYHALL_VERSION:-$(git rev-parse HEAD)}
export WAYHALL_VERSION

stop() { echo "$*" >&2; exit 1; }
# ask FILE NAME QUESTION [hidden] asks until there is an answer, only when it is missing.
ask() {
  if grep -q "^$2=." "$1"; then return; fi
  answer=
  while [ -z "$answer" ]; do
    if [ "${4:-}" = hidden ]; then read -rsp "$3 (hidden): " answer; echo; else read -rp "$3: " answer; fi
  done
  sed -i "/^$2=/d" "$1"
  # Never write onto the end of another line.
  if [ -n "$(tail -c 1 "$1")" ]; then echo >>"$1"; fi
  printf '%s=%s\n' "$2" "$answer" >>"$1"
}

[ -f "$door/.env" ] || stop "Start the front door first. It belongs to the other app on this server."
mkdir -p "$(dirname "$WAYHALL_PRIVATE")"
touch "$WAYHALL_PRIVATE"
ask "$door/.env" WAYHALL_ADDRESS "Web address for Wayhall, such as wayhall.example.com"
address=$(sed -n 's/^WAYHALL_ADDRESS=//p' "$door/.env")
if [[ ! $address =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]]; then
  sed -i '/^WAYHALL_ADDRESS=/d' "$door/.env"
  stop "Type only the name, in small letters, without https:// or a / sign. Run this script again."
fi
# The front door can't start with one address for two apps.
other=$(sed -n 's/^UNSHAKEN_ADDRESS=//p' "$door/.env" | tr -d "\"'")
if [ "${other,,}" = "$address" ]; then
  sed -i '/^WAYHALL_ADDRESS=/d' "$door/.env"
  stop "That address belongs to the other app. Run this script again with Wayhall's own address."
fi
ask "$WAYHALL_PRIVATE" AWS_ACCESS_KEY_ID "AWS key for Wayhall: access key ID"
ask "$WAYHALL_PRIVATE" AWS_SECRET_ACCESS_KEY "AWS key for Wayhall: secret access key" hidden

if [ "${1:-}" = open ]; then
  sed -i '/^WAYHALL_LOGIN=/d' "$WAYHALL_PRIVATE"
  echo "WAYHALL_LOGIN=" >>"$WAYHALL_PRIVATE"
elif ! grep -q '^WAYHALL_LOGIN=' "$WAYHALL_PRIVATE"; then
  password=$(od -An -tx1 -N12 /dev/urandom | tr -d ' \n')
  echo "WAYHALL_LOGIN=guest:$password" >>"$WAYHALL_PRIVATE"
fi

docker compose pull -q || stop "This version is not ready. Is its GitHub run green, and is the image public? The running apps were not changed."
docker compose up -d --wait
(cd "$door" && docker compose up -d)

echo
login=$(sed -n 's/^WAYHALL_LOGIN=//p' "$WAYHALL_PRIVATE")
echo "Wayhall runs at https://$address"
if [ -n "$login" ]; then echo "Name: ${login%%:*}   Password: ${login#*:}"; else echo "It has no password. Everyone can open it."; fi
