# Architecture

[Home](../README.md) | [Stock Lens](../projects/stock_picker/README.md) | [Configuration reference](GETTING_STARTED.md)

Digital Twin and QueryQuest have their own design pages: [Digital Twin](../projects/digital_twin/docs/DESIGN.md) and [QueryQuest](../projects/query_quest/docs/DESIGN.md).

Design notes for Stock Lens (code in `projects/stock_picker`): the sequential design, the browser UI and the one-ticker input, reviewed 2026-12-22 against CrewAI 1.15.50 and Gradio 6.33.0. The earlier hierarchical (manager-delegation) design is in Git history at commit `bf2ffcf`. Behavior here is offline-tested; the full workflow was live-verified with one company from the command line (Live Test #3) and from the browser (Live Test #5), both before the one-ticker change. A one-ticker run succeeded on the AWS server on 2026-12-23.

## Who owns what

| Native CrewAI | Application code (Python) |
|---|---|
| Runs agents, tasks, tool calls and guardrail retries | Validates contracts, evidence and company scope in guardrails |
| Runs research tasks asynchronously and joins them before the next synchronous task | Checks that all three research approvals exist, and drains workers on failure |
| Calls Bedrock and parses structured output | Builds search queries, enforces budgets, scores, ranks and assembles the report |

Entry point: [run.py](../run.py) loads `.env`. The command line calls [execute_stock_picker](../projects/stock_picker/services/execution.py) directly, and the [browser UI](#wayhall-and-the-browser-ui) calls the same function from a background thread. That function validates inputs (one `ticker`, turned into `tickers=[ticker]`), builds a fresh crew, runs the STS preflight and returns the saved, approved report. Each run has its own state.

## Parallel research and the barrier

The three research tasks set `async_execution: true` and name Discovery as their only context. CrewAI's `Task.execute_async()` runs each one in a worker thread with a copy of the context variables. The sequential process waits for those futures before Ranking.

[ValidatedTask](../projects/stock_picker/workflow.py) is a thin subclass of the native task. It:

- registers each research future;
- refuses to start Ranking or the Report unless all three research results were approved and saved;
- publishes a result only after the native task, its callbacks and its export have all succeeded.

CrewAI stops waiting at the first failed future, so [drain_research_tasks](../projects/stock_picker/runtime_context.py) waits for every remaining worker before artifacts close. There is no custom orchestrator or timeout thread. A hung provider can delay the run, and a hard kill skips final bookkeeping.

## State and invalidation

One locked holder per run stores approved snapshots (deep-copied on save and read), collected evidence and stage counters. Copied thread contexts share that holder.

When a result changes, everything that depends on it is invalidated:

- A Discovery change invalidates everything after it.
- A Financial, Market or Risk change invalidates scoring, Ranking and the Report, but not the sibling research.
- Approved Ranking is frozen while the report is written.

## Search policy and evidence

- **Queries:** every stage sends `company_tickers` plus a fixed intent; free-text queries are refused. Discovery may name only the requested ticker and uses `company_profile` or `exchange_listing`. Financial, Market and Risk use approved tickers with intents such as `financial_results` or `filing_risks`. Python builds the query in [research_search.py](../projects/stock_picker/research_search.py) and rejects free-form or out-of-scope requests before any budget is spent.
  - **2026-12-21 fix:** DeepSeek sends `company_tickers` as a JSON string (`'["NVDA"]'`). The tool schema decodes it ([web_search.py](../shared/frameworks/crewai/tools/web_search.py)).
- **Sources:** each stage has preferred and fallback domain lists from settings; the model can never add a domain. A lookup sends at most one AWS request against the stage budget. Identical completed queries are reused within a run, and failed ones are not cached.
- **Dates:** Market recent parameters (M01, M02, M06, M07) must cite evidence inside the news window. Background parameters (M03–M05) may use evidence up to 365 days old. Future-dated evidence is always rejected.
- **Evidence IDs:** Python assigns E001-style IDs under the lock and keeps the URL, title, text and publication date. A stage sees only its own results plus approved Discovery citations.

## Contracts, quarantine and failure

- **Contracts:** each research parameter has `status` (AVAILABLE, UNAVAILABLE or UNVERIFIED), a typed `value`, `evidence_ids` and a `reason`. AVAILABLE needs a value and collected evidence; unknown values must be null with a reason. Extra fields are rejected.
- **Quarantine:** [research_validation.py](../projects/stock_picker/services/research_validation.py) checks each parameter on its own before Bedrock's native parsing. An invalid or unsupported parameter becomes UNVERIFIED/null with a Python reason. The original value goes to `research_validation.jsonl`, and valid parameters survive. Typical causes are a missing period end, period type or currency, a mismatched reporting basis, a citation outside the date window, or an invented date.
- **Reporting periods:** quarter, annual and TTM figures need a period type and end date. A start date is optional, because companies usually state only "quarter ended October 25". Python never derives a missing start. All statement figures (F01–F05, F08, F09) must still share one start, end, type, basis and currency, so a figure with a start date and one without are treated as different periods and set aside. This rule changed on 2026-12-22 (commit `054f97e`) after Live Test #5 lost five NVIDIA figures to it; it is verified by an offline replay of that run, not yet live.
- **Discovery confirms, never chooses:** it may return only the requested ticker. Name, ticker and exchange (D01–D03) must appear word for word in a cited source. Industry (D04) needs collected evidence but not exact wording, since sources word industries differently; it is not scored. D05 and D06 are optional. The envelope industry must equal D04, and later stages must repeat it, so no industry is ever hardcoded or chosen by the user.
- **Blocking errors:** company-scope violations, undefined fields and malformed output still fail the guardrail.
- **Research quality versus task failure:** a validated output with no usable parameters is a research-quality result, not a failed task. A permanent agent or transport failure is never turned into "unavailable" research. Ranking stays blocked, and successful siblings remain saved.
- **Ticker not confirmed:** if Discovery approves no company, downstream tasks return skip receipts, and Python writes `execution_status.json` and Markdown instead of a report.

## Scoring, Ranking and Report

- **Input:** Ranking and the Report receive a closed [StockPickerInput](../projects/stock_picker/models/stock_picker_input.py) built from approved snapshots, never raw agent text. That input stays bound to the task across guardrail retries.
- **Weights:** financial strength 30%, growth 25%, valuation 20%, competitive advantage 15%, risk profile 10%.
- **Missing data:** unknown counts neither as zero nor as high risk. Available weights are normalized.
- **Coverage:** a company needs at least 60% weight coverage (configurable) and two quantitative categories. Companies are ranked only within the same set of available categories ([contract_scoring.py](../projects/stock_picker/services/contract_scoring.py)).
- **Ranking:** the LLM supplies only the competitive-advantage and risk-profile judgments, and each must cite AVAILABLE Market or Risk evidence.
- **Report:** the LLM supplies only the narrative. [report_assembly.py](../projects/stock_picker/services/report_assembly.py) inserts identities, numbers, sources and missing-data notes. Numbers written inside the narrative text are not checked against approved values; Live Test #5's narrative swapped debt and cash. Guardrails return a complete `TaskOutput`, so CrewAI never asks the LLM to copy authoritative fields.
- **Fallback:** if the narrative fails after Ranking was approved, Python returns `report_mode=factual_fallback` with all approved facts. A failure in research or Ranking never produces a fallback.

## Model-call ceiling

[execution_budget.py](../shared/execution_budget.py) holds one atomic allowance per run (default 24). The [Bedrock adapter](../shared/frameworks/crewai/bedrock_compat.py) reserves a slot in each of the four native inference handlers (synchronous, asynchronous and streaming). That covers retries, tool follow-ups and output conversion.

- **Not refunded:** a reserved slot is never returned.
- **On exhaustion:** the run stops as `budget_exhausted` and keeps partial artifacts.
- **Limits:** the ceiling counts admissions only. It does not cap SDK HTTP retries, tokens, cost or time.
- **Unsupported models:** an LLM adapter without these hooks fails preflight.

## Logs and artifacts

[artifacts.py](../projects/stock_picker/services/artifacts.py) saves approved snapshots synchronously, keeps partial results and an invalidation history, and checkpoints `execution_summary.json`. [activity.py](../projects/stock_picker/services/activity.py) writes the readable `activity.log`: collected, cited, rejected and blocked URLs, evidence IDs, quarantines, guardrail results, provider token counts and estimated costs.

`archive_run()` redacts known secrets in place and writes `MANIFEST.json` and a ZIP; it refuses to overwrite an existing ZIP. There is no external logging, tracing or database.

## Wayhall and the browser UI

[run.py](../run.py) `wayhall` starts [portal/app.py](../portal/app.py): one Gradio app that serves the hall at `/` and each open room at its own route, by default bound to `127.0.0.1` with no share link and no login. On the server, the shared front door passes on the traffic; see [Wayhall on a shared server](../deploy/shared/README.md). [portal/registry.py](../portal/registry.py) lists the rooms; the portal imports a room's `build_page(hall_url)` and CSS and holds no project logic.

```mermaid
flowchart LR
    B[Browser] -->|Run it| P[ui/page.py]
    P -->|start| R[ui/runs.py<br/>RunManager]
    R -->|worker thread| E[execute_stock_picker]
    E -->|on_started| R
    E --> F[(Run folder)]
    P -->|timer, every second| G[ui/progress.py]
    G -->|reads| F
    R -->|result or error| V[ui/views.py]
```

- **Background run:** `execute_stock_picker()` blocks until the run ends, so [RunManager](../projects/stock_picker/ui/runs.py) calls it in a daemon thread. The run lives in server memory, not in the page, so leaving or reloading the page does not lose it.
- **One run at a time:** the service redirects process output and registers handlers on the global CrewAI event bus, so two runs would mix their logs. A lock refuses a second start; it never queues or retries.
- **`on_started(run_folder)`:** an optional argument of `execute_stock_picker()`, called once the run folder exists and before AWS sign-in. The command line doesn't pass it and behaves as before.
- **Progress without extra calls:** [progress.py](../projects/stock_picker/ui/progress.py) reads the run folder: task and model-call events from `events.jsonl`, sent and blocked searches from `activity.log`, limits from `execution_config.json`, and skipped tasks from `execution_summary.json`. It tolerates half-written lines. It shows nothing it can't read from these files.
- **Results:** [views.py](../projects/stock_picker/ui/views.py) turns the returned report into escaped HTML. Unknown values stay "Unknown", never 0; each ranking group gets its own table; only `http(s)` sources become links. Python validation reasons are reworded into plain English.
- **Failures:** budget exhaustion, AWS sign-in failure, invalid inputs and other errors each get a short message with no traceback or settings. The full traceback goes to the server console.
- **Known limit:** the run state is in memory, so restarting the server forgets the screen state (the run folder remains). There is no safe cancel, so there is no Stop button.

## Requirement traceability

Historical IDs are preserved. Status is as of 2026-12-22.

- **SP-F01, SP-F10:** input validation is implemented (one ticker); suitability beyond the fixed scoring method is pending.
- **SP-F02–SP-F05:** four research guardrails, contracts and search adapters are implemented and live-run once. Source accuracy is not verified.
- **SP-F06, SP-F07, SP-F11:** crew configuration, task dependencies and environment-selected LLMs resolve offline. The current design replaces hierarchy with sequential plus asynchronous research, as approved.
- **SP-F08:** hybrid scoring and ranking are tested offline and ran live for one company.
- **SP-F09:** the report contract is implemented; approved AI reports were produced in Live Tests #3 and #5. The browser UI displays and downloads the report.
- **SP-N01, SP-N05, SP-N10:** shared environment and credential-handling structure exist; no full security audit has been done.
- **SP-N02, SP-N03:** built-in output and usage metrics are used; there is no custom execution ledger.
- **SP-N04, SP-N06–SP-N08:** model-call and search ceilings are implemented. Robust protection against untrusted content and complete failure handling remain work.
- **SP-N09:** the AWS search implementation exists; selecting a financial-data provider is still open.
