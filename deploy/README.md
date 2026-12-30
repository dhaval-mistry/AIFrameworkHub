# Wayhall on its own AWS server

**Not in use since 2026-12-30.** Wayhall now runs on a [shared server](shared/README.md), and the server described here was deleted that day. This page and its code stay as a way to give Wayhall its own server again.

One small server runs the whole site. Everything is described in code, so it can be created, checked and deleted as one unit.

```mermaid
flowchart LR
  V[Visitor] -->|HTTPS| C[CloudFront]
  C -->|port 80, secret header| N[Nginx]
  subgraph S[EC2 server]
    N --> W[Wayhall in Docker]
  end
  W -->|server role, no keys| B[Bedrock and web search]
```

## If you know Azure

| AWS | Azure |
|---|---|
| CloudFormation stack | Bicep deployment in one resource group |
| Change set | What-if |
| EC2 | Virtual Machine |
| IAM role | Managed Identity |
| Security group | NSG |
| CloudFront | Front Door |
| Systems Manager | Bastion and Run Command |

## Files

| File | Purpose |
|---|---|
| [Dockerfile](../Dockerfile) | Packages the app |
| [aws_stack.py](aws_stack.py) | What AWS creates. **Study this one first** |
| [manage.py](manage.py) | The commands below |
| [server/first-start.sh](server/first-start.sh) | Runs once on a new server |
| [server/release.sh](server/release.sh) | Puts one Git commit live |
| [server/app-settings](server/app-settings) | Server settings, **also used by the shared server**; public, so never put a secret here |
| [server/nginx.conf](server/nginx.conf) | Accepts traffic from CloudFront only |

## First release

1. **Commit and push.** The server downloads the code from GitHub.
2. **Sign in** with `aws login`, then run each step and read its output:

```powershell
.venv\Scripts\python.exe run.py deploy/manage.py plan
.venv\Scripts\python.exe run.py deploy/manage.py prepare
.venv\Scripts\python.exe run.py deploy/manage.py create
.venv\Scripts\python.exe run.py deploy/manage.py status
```

`plan` changes nothing. `prepare` lists what AWS would create. **Costs start at `create`.**

## Your own web address

1. Run `manage.py certificate <name>`, for example with `wayhall.example.com`. It requests a free certificate and prints two DNS records.
2. Add both CNAME records where the domain is managed (for example GoDaddy). Keep them: AWS uses the first one to renew the certificate.
3. When the certificate is issued, run `manage.py domain <name>`. It stops if anything except the public address would change.

Certificate names are listed publicly, so treat the address as public.

## Later

- **New version:** commit, push, then run `manage.py update`. The site is down for under a minute.
- **Go back:** revert the change in Git, push, then run `update` again.
- **See messages:** run `sudo docker logs --tail 100 wayhall` on the server.
- **Remove everything:** delete the `wayhall` stack in CloudFormation. Saved Stock Lens reports are deleted with the server.

## Cost and limits

- About $21 a month: server $15, public IP address $4, disk $2. AI usage is extra. Stopping the server still leaves the IP address and disk costs.
- **There is no login and no usage limit** (owner's decision, 2026-12-23). Anyone with the link can spend credits. Check the balance often; to stop spending at once, stop the server in the EC2 console.
- The last step, from CloudFront to the server, uses HTTP inside the firewall rule above. Browsers always use HTTPS.
- 2 GB of memory is enough for one run at a time, with 2 GB of swap in reserve. Change `SERVER_TYPE` if several people use it at once.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest deploy/tests
```

They are offline and never contact AWS.
