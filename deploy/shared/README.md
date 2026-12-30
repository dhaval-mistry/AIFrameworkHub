# Wayhall on a shared server

**Live here since 2026-12-30.**

```mermaid
flowchart LR
  V[Visitor] -->|HTTPS| F[Shared front door]
  F --> W[Wayhall in Docker]
  W -->|limited AWS key| B[Bedrock and web search]
```

The front door belongs to the other app on the server, so that app must run first. The front door gets the HTTPS certificate by itself.

## 1. The limited AWS key

It gets only the rights Wayhall needs: the Bedrock models, the chat and web search. This prints them:

```powershell
.venv\Scripts\python.exe deploy/aws_stack.py key ACCOUNT_ID
```

In the AWS console, open **IAM > Users** and create `wayhall-server` without console access. Add the rights as an inline policy. Then choose **Security credentials > Create access key**. Replace the key every 90 days.

## 2. The web address

Where the domain is managed, add a record of type **A** that points to the server.

## 3. On the server

Wait until the GitHub run on `main` is green. The first time:

```bash
git clone https://github.com/dhaval-mistry/AIFrameworkHub.git ~/wayhall
bash ~/wayhall/deploy/shared/setup.sh
```

It asks for the address and the key, and makes a password for testing. Open the address in a private window and check that it asks for the password.

| To | Run on the server |
|---|---|
| Update | `cd ~/wayhall && git checkout main && git pull && bash deploy/shared/setup.sh` |
| Go back | `cd ~/wayhall && git checkout OLD_COMMIT && bash deploy/shared/setup.sh` |
| Change the address | Remove the `WAYHALL_ADDRESS` line with `nano ~/unshaken/deploy/front-door/.env`, then run the script |
| Replace the key | Remove the two `AWS_` lines with `nano ~/.wayhall/private.env`, then run the script |
| Remove the password | `bash ~/wayhall/deploy/shared/setup.sh open`. **Then everyone can use it and spend Bedrock money** |

Saved Stock Lens reports are in the Docker volume `wayhall_reports`.
