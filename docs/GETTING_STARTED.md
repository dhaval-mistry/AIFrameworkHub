# Configuration reference

[Home](../README.md) | [Stock Lens](../projects/stock_picker/README.md) | [Architecture](ARCHITECTURE.md)

Installation, running and offline testing are covered once, in the [Stock Lens README](../projects/stock_picker/README.md#5-prerequisites-and-configuration). This page lists every setting and operational rule.

## Environment rules

- **One environment:** one root UV environment and one root `.env`; don't create a per-project environment. Copy names from [.env.example](../.env.example).
- **Precedence:** process environment variables override `.env` values (`load_dotenv(override=False)`). That is how a single run can redirect output without editing `.env`.
- **Credentials:** never print or commit them. Use an AWS profile or `aws login` session locally and IAM roles elsewhere.
- **Expired sessions:** the STS preflight fails rather than logging in automatically.
- **Manager settings:** old Research Manager variables in an existing `.env` are ignored on this branch.

## Settings

| Variable | Default | Purpose |
|---|---|---|
| `AWS_DEFAULT_REGION` | `us-east-2` | Bedrock and AgentCore region |
| `AWS_PROFILE` | unset | Optional local profile |
| `RESEARCH_TIMEZONE` | `America/Los_Angeles` | Calendar for the research date and source dates |
| `STOCK_PICKER_MODEL` | required | `bedrock/deepseek.v3.2` (the only model with the call-ceiling adapter) |
| `STOCK_PICKER_MAX_LLM_CALLS` | `24` | Model-call admissions per run (not a billing cap) |
| `STOCK_PICKER_NEWS_DAYS` | `90` | Default when `--inputs` omits `news_days` |
| `STOCK_PICKER_{DISCOVERY,FINANCIAL,MARKET,RISK,ANALYST}_MAX_ITER` | `5/7/6/3/3` | Agent iteration limits (not time or cost limits) |
| `STOCK_PICKER_GUARDRAIL_MAX_RETRIES` | `2` | Guardrail retries for Discovery, Financial, Market and the Report |
| `STOCK_PICKER_RISK_GUARDRAIL_MAX_RETRIES` / `..._RANKING_...` | `1` / `1` | Guardrail retries for Risk and Ranking |
| `STOCK_PICKER_{DISCOVERY,FINANCIAL,MARKET,RISK}_MAX_SEARCHES` | `5/3/2/2` | Outgoing searches per stage per run, including retries |
| `STOCK_PICKER_<STAGE>_PREFERRED_DOMAINS` | see `.env.example` | First-choice sources (`source_group=preferred`) |
| `STOCK_PICKER_<STAGE>_DOMAINS` | see `.env.example` | Fallback sources (`source_group=fallback`) |
| `STOCK_PICKER_OFFICIAL_DOMAINS` | empty | Owner-approved company sites added to every stage's fallback lookup, Discovery included, and to non-Discovery preferred lookups. Keep it empty unless every ticker you research belongs to these sites |
| `STOCK_PICKER_MARKET_BACKGROUND_MAX_AGE_DAYS` | `365` | Age limit for competitive-background evidence (M03–M05) |
| `STOCK_PICKER_MINIMUM_SCORING_COVERAGE` | `60` | Minimum % of category weight needed to score (two quantitative categories are also required) |
| `WEB_SEARCH_DEFAULT_RESULTS` / `WEB_SEARCH_MAX_RESULTS` / `WEB_SEARCH_MAX_TEXT_CHARS` | `3` / `10` / `4000` | Results per search and text kept per result |
| `STOCK_PICKER_VERBOSE` / `STOCK_PICKER_SAVE_OUTPUTS` | `true` / `true` | Console detail and artifact saving |
| `STOCK_PICKER_OUTPUT_DIR` | `outputs/stock_picker` | Run folders, relative to the repository root (gitignored) |

Settings are validated at startup; for example, URLs, wildcards or overlarge domain lists are rejected. Don't change the model or provider to experiment without approval.

## QueryQuest settings

All `QUERY_QUEST_*` settings are optional. See [QueryQuest technical details](../projects/query_quest/docs/TECHNICAL.md#settings).

`AWS_SES_REGION` is shared: set it when your email sender is verified in a different region from the models.

## Digital Twin settings

| Variable | Default | Purpose |
|---|---|---|
| `DIGITAL_TWIN_CHAT_BASE_URL` | required | Bedrock's OpenAI-compatible address |
| `DIGITAL_TWIN_CHAT_API_KEY` | empty | Bedrock API key for the chat model. Empty means requests are signed with your AWS profile or server role (offline-tested only) |
| `DIGITAL_TWIN_CHAT_MODEL` | `openai.gpt-oss-20b` | Chat model |
| `DIGITAL_TWIN_EMAIL_FROM` | empty (email off) | Sender, verified in Amazon SES |
| `DIGITAL_TWIN_EMAIL_TO` | same as sender | Who receives the emails |
| `DIGITAL_TWIN_EMBEDDING_REGION` | `AWS_DEFAULT_REGION` | Region for Titan embeddings |
| `DIGITAL_TWIN_EMBEDDING_DIMENSIONS` | `1024` | Rebuild the index after changing it |
| `DIGITAL_TWIN_MIN_SIMILARITY` | `0.0` | Ignore passages that score below this |

## Wayhall portal

`run.py wayhall` takes no arguments and reads the same root `.env` as the command line.

- **Address:** `127.0.0.1` only, with no public share link. Gradio picks port 7860, or the next free one; set `GRADIO_SERVER_PORT` to choose another.
- **No login or usage limit:** anyone who can open the page can start a paid run. This is the owner's choice for the public site too; see [Wayhall on AWS](../deploy/README.md#cost-and-limits).
- **Analytics:** the portal sets `GRADIO_ANALYTICS_ENABLED=False` before importing Gradio.
- **Downloads:** the Markdown report is copied to `<system temp>/wayhall_stock_picker/<run>/` and served from there; the run folder itself is never exposed.
- **Runs:** one at a time per server process; screen state is kept in memory and is lost when the server restarts.

## Search rules

- **Budgets:** budgets are per run and shared across retries. Failed outgoing requests consume budget. Invalid, blocked and reused requests do not. AWS CLI retries are disabled.
- **Tool response:** each search returns `search_status`: `ok`, `empty`, `filtered`, `provider_error` or `budget_exhausted`. A successful retrieval is not research approval.
- **Query length:** combined queries over 200 characters are rejected; this only happens with several tickers, which the app no longer sends.
- **Source preferences:** these are policy, not a guarantee that AWS can retrieve a given site.

## Model-call ceiling

`STOCK_PICKER_MAX_LLM_CALLS` counts native Bedrock handler admissions, including retries and conversions, across the parallel workers.

- **Counters:** `reserved`, `attempted`, `completed` and `failed` are shown in the console, `activity.log`, `events.jsonl` and `execution_summary.json`.
- **When the ceiling is reached:** the next call latches a stop, and the run ends as `budget_exhausted` with no fallback report.
- **Calls already admitted:** they finish, and workers drain.
- **What it doesn't cap:** tokens, SDK HTTP retries, AWS charges and time. Recheck the adapter when upgrading CrewAI.

## Artifacts and packaging

Each run writes a unique `<UTC timestamp>_<id>` folder. The files are described in the [README](../projects/stock_picker/README.md#9-output-files-and-how-to-read-them).

- Superseded approvals move to history.
- Skipped work is recorded as skipped, with no placeholder files.
- A forced kill skips final bookkeeping, so the summary may stay `running`. Files already saved remain.

To package a finished run, call `archive_run(<run folder>)` from [artifacts.py](../projects/stock_picker/services/artifacts.py), after `load_environment()`. It:

- redacts known secret values, AWS access key IDs, bearer tokens and terminal control codes **in place**;
- writes `MANIFEST.json` and `<run folder>.zip`;
- refuses to overwrite an existing ZIP.

Inspect the ZIP before sharing it. The owner's local Live Test #3 runbook, in the gitignored `outputs/stock_picker/runbooks/live_test_3/`, wraps this step: it keeps a protected copy of the unredacted originals first and scans the ZIP afterwards.

## Offline verification

- **Network guard:** [conftest.py](../conftest.py) blocks non-local connections, botocore API calls and `aws` CLI processes for every pytest run. A blocked attempt fails its test even if the code under test catches the error.
- **Phase 3 tests:** `test_phase3.py` replaces only the Bedrock, STS and CLI transport, and uses a credential-free fixture profile.
- **Not offline checks:** never use `crewai eval` or `smoke_web_search.py` as offline checks. They make live calls.
- **Warnings:** CrewAI deprecation warnings are expected and are not fixed by upgrading packages.
