# Wayhall on a shared server

```mermaid
flowchart LR
  V[Visitor] -->|HTTPS| F[Shared front door]
  F --> W[Wayhall in Docker]
  W -->|limited AWS key| B[Bedrock and web search]
```

The front door belongs to the other app on the server. It gets the HTTPS certificate by itself. GitHub builds the image after every merge to `main`.

## The limited AWS key

`deploy/aws_stack.py` has the rights in `key_permissions`: the same Bedrock models, chat and web search as the old server's role, and nothing else. Replace the key every 90 days.

## Start or update

On the server, `~/.wayhall/private.env` (mode 600) holds:

```text
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
WAYHALL_LOGIN=name:password
```

`WAYHALL_LOGIN` is only for testing on a temporary address. Without that line, everyone can open Wayhall. Then run:

```bash
cd ~/wayhall && git pull
export WAYHALL_VERSION=$(git rev-parse HEAD) WAYHALL_PRIVATE=~/.wayhall/private.env
docker compose -f deploy/shared/compose.yaml up -d --wait
```

Saved Stock Lens reports are in the Docker volume `wayhall_reports`.
