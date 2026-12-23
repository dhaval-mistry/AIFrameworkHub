# Stock Lens

[Home](../../README.md) | [Architecture](../../docs/ARCHITECTURE.md) | [Configuration reference](../../docs/GETTING_STARTED.md)

A learning project that shows how a team of CrewAI agents can research one company, chosen by its ticker symbol, with live web search, while plain Python keeps control of evidence, validation and scoring.

**Name:** the app is shown as **Stock Lens**. The code folder (`projects/stock_picker`), the route `/stock-picker`, the task names and the `STOCK_PICKER_*` settings keep the old name.

> **Not investment advice.** Research output is experimental. Scores are simple heuristics, and an approved report can still contain wrong or outdated facts.

**Status (2026-12-22):** the full workflow has completed live with one company (NVIDIA): Live Test #3 from the command line (about 4 minutes, an estimated $0.20 of AWS usage) and Live Test #5 from the browser (2 minutes 40 seconds). Live Test #4 stopped when it reached its model-call limit. Everything else is verified by offline tests, including the reporting-period fix made after Live Test #5 and the one-ticker input (branch `feature/stock-lens`, 2026-12-22), which has not run live yet. Branch `feature/stock-picker-sequential` holds this sequential design and `feature/stock-picker-ui` adds the browser UI; `main` keeps the earlier hierarchical (manager-delegation) version and is not merged.

## 1. What it demonstrates

- **CrewAI orchestration:** agents, tasks, tools, guardrails, and asynchronous tasks running in parallel inside a sequential crew.
- **Structured output:** every agent must return a fixed Pydantic contract instead of free text.
- **Evidence handling:** each fact cites an evidence ID (E001, E002…) that points to a search result Python actually collected. Unsupported or out-of-date facts are *quarantined*: kept for diagnosis, but never approved.
- **A Python/LLM split:** the LLM researches and judges; Python validates, scores, ranks and assembles the report deterministically.
- **Cost controls:** fixed search budgets per stage and a shared ceiling on model calls.

## 2. Architecture and workflow

```mermaid
flowchart LR
    D[Discovery<br/>confirm ticker] --> F[Financial research]
    D --> M[Market research]
    D --> R[Risk research]
    F --> B{All three<br/>approved?}
    M --> B
    R --> B
    B --> S[Python scoring]
    S --> K[Ranking<br/>LLM judgments]
    K --> P[Final report<br/>LLM narrative + Python facts]
```

1. **Discovery** confirms the ticker you entered. It proves the company's name, ticker, exchange and industry (D01–D04) from search results. It never picks or substitutes another company, and the run's industry is the one the sources show.
2. **Financial, Market and Risk** run **in parallel**. Each sees only the approved Discovery result, never its siblings' work.
3. A **barrier** waits until all three are approved. If any fails permanently, the run stops safely; the siblings finish, and their results are saved.
4. **Python scoring** calculates category scores from the approved numbers.
5. **Ranking:** the Stock Picker agent adds two judgments (competitive advantage, risk profile), and Python produces the ranking.
6. **Final report:** the agent writes the narrative, and Python inserts every number, source and missing-data note.

If Discovery can't confirm the ticker, the remaining tasks are skipped and Python writes a short "ticker not confirmed" status report instead. That does not prove the ticker is invalid; the sources or search budget may have fallen short.

Every task output passes a **guardrail** (a Python check) before it is approved. A failed guardrail sends feedback to the agent for a limited number of retries. The design rationale is in [Architecture](../../docs/ARCHITECTURE.md).

## 3. Agents

| Agent (task) | Role | Tools |
|---|---|---|
| Trending Company Finder (`find_trending_companies`) | Confirm the requested ticker's identity (D01–D04 required; D05–D06 optional) | Web search (ticker + intent) |
| Financial Researcher (`research_financials`) | Revenue, growth, margins, debt, cash, EPS, P/E (F01–F11) | Web search (ticker + intent) |
| Market Intelligence Analyst (`analyze_market`) | Outlook, news, competitors, advantages, sentiment (M01–M07) | Web search (ticker + intent) |
| Risk Analyst (`evaluate_risks`) | Financial, competitive, regulatory, geopolitical, operational, valuation, technology risks (R01–R07) | Web search (ticker + intent) |
| Stock Picker (`rank_companies`, `generate_final_report`) | Qualitative judgments and the report narrative | None |

Agents live in [agents/](agents) and tasks in [crew.jsonc](crew.jsonc), which holds the exact instructions for each parameter. Delegation, memory and planning are disabled; the `main` branch keeps the older manager-led design.

## 4. AWS services and model

- **Amazon Bedrock:** DeepSeek V3.2 (`bedrock/deepseek.v3.2`), called through CrewAI's native Bedrock integration plus a small compatibility adapter ([bedrock_compat.py](../../shared/frameworks/crewai/bedrock_compat.py)).
- **Amazon Bedrock AgentCore Web Search:** called through the AWS CLI (`aws bedrock-agentcore invoke-web-search`) by [web_search.py](../../shared/providers/aws/web_search.py).
- **AWS STS:** a free `GetCallerIdentity` check runs before any paid call.
- **Region:** `us-east-2`.

## 5. Prerequisites and configuration

- Windows PowerShell 5.1 or 7, Python 3.12+, [uv](https://docs.astral.sh/uv/) and AWS CLI v2.
- An AWS identity (a profile or `aws login` session locally; IAM roles elsewhere) with access to Bedrock DeepSeek V3.2 and AgentCore Web Search in `us-east-2`.
- One shared `.env` at the repository root. Copy names from [.env.example](../../.env.example); never commit `.env` or print its values. Process environment variables override `.env`.

The key settings and their defaults:

| Setting | Default | Meaning |
|---|---|---|
| `AWS_DEFAULT_REGION` | `us-east-2` | Bedrock and search region |
| `AWS_PROFILE` | unset | Optional local profile |
| `STOCK_PICKER_MODEL` | required; use `bedrock/deepseek.v3.2` | Model for all agents |
| `STOCK_PICKER_MAX_LLM_CALLS` | `24` | Ceiling on model-call admissions per run |
| `STOCK_PICKER_{DISCOVERY,FINANCIAL,MARKET,RISK}_MAX_SEARCHES` | `5/3/2/2` | Outgoing searches per stage per run |
| `STOCK_PICKER_MINIMUM_SCORING_COVERAGE` | `60` | Minimum % of scoring weight needed to rank |
| `STOCK_PICKER_OUTPUT_DIR` | `outputs/stock_picker` | Where run folders are written |

The full list, including source domains, is in the [configuration reference](../../docs/GETTING_STARTED.md).

## 6. Installation

From the repository root:

```powershell
uv sync
Copy-Item .env.example .env   # first time only; then edit .env
.venv\Scripts\python.exe run.py --check-env
```

`--check-env` only loads the environment; it starts no crew and makes no AWS call.

## 7. Running the application (paid AWS usage)

Confirm your AWS session first, for example with `aws sts get-caller-identity` using your configured profile. Both ways below call the same service, `execute_stock_picker()`, and write the same run folder.

### From the browser (Wayhall)

```powershell
.venv\Scripts\python.exe run.py wayhall
```

Open the address Gradio prints (by default `http://127.0.0.1:7860`) and choose the Stock Lens door, or go straight to `/stock-picker`. The portal listens on this computer only (`127.0.0.1`, no public share link) and has no login yet, so do not expose it to a network.

1. **Set up:** type one ticker symbol (for example `NVDA` or `BRK.B`), adjust news days, risk and horizon, and select **Start research**. Lower-case and spaces are tidied; anything else that isn't one ticker is refused before any call.
2. **Confirm:** a summary of the inputs and a paid-run warning appear. Nothing is sent until you select **Run it**.
3. **Running:** the six steps show Waiting, Working, Done, Skipped, Failed or Stopped, with elapsed time, model calls and web searches against their limits. The workflow and the commentary are separate sections you can collapse.
4. **Result:** one of four endings: the AI report, a factual report (AI commentary unavailable), "ticker not confirmed" or "this run didn't finish". Reports and the ticker-not-confirmed status can be downloaded as Markdown.

- **One run at a time:** a second **Run it** while a run is working shows a warning and starts nothing.
- **Leaving the page:** the run keeps going on the server. Returning to the room or reloading the page shows the same run.
- **No automatic retry:** a failed run is never started again by itself. **Change the inputs** returns to the form.
- **No Stop button:** requests already sent can't be cancelled, so stopping the process is the only way to end a run early.

### From the command line

```powershell
.venv\Scripts\python.exe --% -u run.py stock-picker --inputs "{\"ticker\":\"NVDA\",\"news_days\":90,\"risk_tolerance\":\"Moderate\",\"investment_horizon\":\"Medium\"}"
```

- **Inputs:**
  - `ticker` (required): one symbol, 1–5 letters with an optional share class such as `BRK.B`
  - `news_days` (default 90)
  - `risk_tolerance` (`Low`, `Moderate` or `High`)
  - `investment_horizon` (`Short`, `Medium` or `Long`)
- **Research date:** Python sets it from `RESEARCH_TIMEZONE` (default America/Los_Angeles).
- **Quoting:** `--%` stops PowerShell from re-quoting the JSON. It works in PowerShell 5.1 and 7.
- **What to expect:** a one-company run took about 4 minutes and used 22 of 24 model-call admissions.
- **Stopping it:** Ctrl+C stops the process, but requests AWS has already accepted may still be billed. The call ceiling does not cap tokens, SDK retries, cost or time.
- **Run from a standalone terminal:** running from an editor or AI-assistant terminal risks the process being killed mid-run, which happened in Live Test #2.

## 8. Offline tests (no AWS charges)

```powershell
.venv\Scripts\python.exe -m pytest projects/stock_picker/tests tests
.venv\Scripts\python.exe -m projects.stock_picker.tests.validate_crew_configuration
.venv\Scripts\python.exe -m projects.stock_picker.tests.validate_guardrail_integration
.venv\Scripts\python.exe -m ruff check .
```

- **Network guard:** [conftest.py](../../conftest.py) blocks non-local network connections, real AWS API calls and `aws` CLI processes during every pytest run. Any attempt fails the test that made it.
- **What the mocks replace:** only the Bedrock, STS and AWS CLI transport. The real agents, tools, guardrails and scoring still run.
- **Live script:** `tests/smoke_web_search.py` makes **live** calls. Do not run it as an offline check.
- **Saved runs:** three replay tests use small sanitized copies of earlier live runs in [tests/fixtures/](tests/fixtures), so they also run on a fresh clone.

## 9. Output files and how to read them

Each run creates `outputs/stock_picker/<UTC timestamp>_<id>/` (or a folder under your `STOCK_PICKER_OUTPUT_DIR`). The browser shows the same results in plain English; the files hold the full detail. Read them in this order:

| File | What it tells you |
|---|---|
| `execution_summary.json` | `outcome` (`succeeded`, `failed`, `budget_exhausted`, `interrupted`), per-task status, `research_quality` counts, `llm_call_budget` |
| `activity.log` | Readable timeline: searches, collected/cited/rejected URLs, quarantines, guardrail results, token usage and **estimated** cost |
| `06_final_report.md` | Readable report: narrative, every parameter with its status, scores, missing data and sources |
| `01_discovery.json` … `04_risk_analysis.json` | Approved research; each parameter has `status`, `value`, `evidence_ids` and `reason` |
| `05_hybrid_scoring.json`, `05_ranking.json`, `06_final_report.json` | Scores, ranking and the assembled report |
| `research_validation.jsonl` | Original values that were rejected or quarantined, with the reason |
| `execution.log`, `events.jsonl` | Full technical diagnostics |

**Reading the results:**

- **Parameter status:**
  - `AVAILABLE` means supported by cited evidence.
  - `UNVERIFIED` means not established, or quarantined by Python.
  - `UNAVAILABLE` means not found in the collected results. It is not proof that the risk or fact does not exist.
- **PROVISIONAL:** some scoring categories are missing, so the score uses the categories that are available. Companies are ranked only against others with the same available categories.
- **Fallback report:** `report_mode: factual_fallback` means the AI narrative failed and Python kept the approved facts.
- **Cost:** the figures in `activity.log` are estimates before credits. Check AWS billing for actual charges.
- **Tokens:** use the per-call token counts in `activity.log`. CrewAI's `native_token_usage` total counts the model shared by the five agents five times.

## 10. Known limitations and learning opportunities

**Why one ticker (two Banking runs, 2026-12-22):** with an industry as input, Discovery had to choose companies itself. One run ended with no company approved; the other returned two companies, renamed the industry and then dropped an exchange it had found. Choosing "the best" company is hard and costly to check, so the user now names the ticker and Discovery only confirms it.

**Observed in Live Test #5 (2026-12-22, NVIDIA, from the browser):**

- **Reporting periods:** the company stated only "third quarter ended October 25, 2026". A Python rule then required a period start date, so revenue, growth, net income, gross margin and EPS were set aside, coverage fell to 45% and NVIDIA was not scored. Commit `054f97e` drops that requirement: a figure needs its period type and end date, Python never fills in a start date, and all statement figures must still share one period. An offline replay of this run now keeps those five figures, reaches 100% coverage and scores NVIDIA. This is not yet live-verified.
- **Narrative numbers:** the AI narrative swapped total debt and cash and quoted an older debt figure. Every figure in the tables comes from an approved parameter that cites collected evidence, but nothing checks numbers written inside the narrative. Treat the tables as the authority.
- **Cash definition:** "cash and equivalents" was taken from Yahoo's "Total Cash", which likely also includes short-term investments.

**Observed in Live Test #3:**

- One company only. Stock Lens now always researches one ticker, so ranking across companies is no longer a goal.
- **Valuation:** P/E was quarantined for missing metadata, so valuation was unavailable and the score was PROVISIONAL.
- **Recovery cost:** a draft with a raw newline inside a JSON date was rejected and cost extra calls.
- **Risks:** some were filed under the wrong category, and some relied on older filings.
- **Market:** some "competitive advantages" were weak, such as premium valuation or investor interest.
- **Discovery:** its first tool call often uses the wrong arguments and is rejected (no search is sent).

**Good places to study:**

1. [crew.jsonc](crew.jsonc): how agents, tasks, context and guardrails are declared.
2. [workflow.py](workflow.py): `ValidatedTask`, the small adapter that enforces the research barrier.
3. [research_search.py](research_search.py): how Python, not the LLM, builds search queries from approved tickers.
4. [services/research_contracts.py](services/research_contracts.py) and [models/](models): structured contracts and evidence checks.
5. [services/contract_scoring.py](services/contract_scoring.py): deterministic, coverage-aware scoring.
6. [shared/execution_budget.py](../../shared/execution_budget.py): the shared model-call ceiling.
7. [ui/runs.py](ui/runs.py): how a blocking service call runs in a background thread, one run at a time.
8. [ui/progress.py](ui/progress.py): how the progress screen is built only from the run's saved events and logs, with no extra model calls.

Supporting plumbing you can skim: `services/artifacts.py`, `services/activity.py` and `services/execution_output.py` handle files and logs; `ui/page.py`, `ui/views.py` and `ui/theme.py` handle Gradio layout, escaped HTML and styling.
