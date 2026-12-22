# Architecture

[Home](../README.md) | [Stock Picker](../projects/stock_picker/README.md) | [Configuration reference](GETTING_STARTED.md)

Design notes for `feature/stock-picker-sequential`, reviewed 2026-12-21 against CrewAI 1.15.50. `main` keeps the earlier hierarchical (manager-delegation) design. Behavior here is offline-tested; the full workflow was live-verified once (Live Test #3, one company).

## Who owns what

| Native CrewAI | Application code (Python) |
|---|---|
| Runs agents, tasks, tool calls and guardrail retries | Validates contracts, evidence and company scope in guardrails |
| Runs research tasks asynchronously and joins them before the next synchronous task | Checks that all three research approvals exist, and drains workers on failure |
| Calls Bedrock and parses structured output | Builds search queries, enforces budgets, scores, ranks and assembles the report |

Entry point: [run.py](../run.py) loads `.env` and calls [execute_stock_picker](../projects/stock_picker/services/execution.py). That function validates inputs, builds a fresh crew, runs the STS preflight and returns the saved, approved report. Each run has its own state.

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

- **Queries:** Discovery sends an industry query. Financial, Market and Risk must send approved `company_tickers` plus a fixed intent (for example `financial_results` or `filing_risks`). Python builds the query from approved identities in [research_search.py](../projects/stock_picker/research_search.py) and rejects free-form or out-of-scope requests before any budget is spent.
  - **2026-12-21 fix:** DeepSeek sends `company_tickers` as a JSON string (`'["NVDA"]'`). The tool schema decodes it ([web_search.py](../shared/frameworks/crewai/tools/web_search.py)).
- **Sources:** each stage has preferred and fallback domain lists from settings; the model can never add a domain. A lookup sends at most one AWS request against the stage budget. Identical completed queries are reused within a run, and failed ones are not cached.
- **Dates:** Market recent parameters (M01, M02, M06, M07) must cite evidence inside the news window. Background parameters (M03–M05) may use evidence up to 365 days old. Future-dated evidence is always rejected.
- **Evidence IDs:** Python assigns E001-style IDs under the lock and keeps the URL, title, text and publication date. A stage sees only its own results plus approved Discovery citations.

## Contracts, quarantine and failure

- **Contracts:** each research parameter has `status` (AVAILABLE, UNAVAILABLE or UNVERIFIED), a typed `value`, `evidence_ids` and a `reason`. AVAILABLE needs a value and collected evidence; unknown values must be null with a reason. Extra fields are rejected.
- **Quarantine:** [research_validation.py](../projects/stock_picker/services/research_validation.py) checks each parameter on its own before Bedrock's native parsing. An invalid or unsupported parameter becomes UNVERIFIED/null with a Python reason. The original value goes to `research_validation.jsonl`, and valid parameters survive. Typical causes are a missing period or currency, a mismatched reporting basis, a citation outside the date window, or an invented date.
- **Blocking errors:** company-scope violations, undefined fields and malformed output still fail the guardrail.
- **Research quality versus task failure:** a validated output with no usable parameters is a research-quality result, not a failed task. A permanent agent or transport failure is never turned into "unavailable" research. Ranking stays blocked, and successful siblings remain saved.
- **Zero companies:** if Discovery approves none, downstream tasks return skip receipts, and Python writes `execution_status.json` and Markdown instead of a report.

## Scoring, Ranking and Report

- **Input:** Ranking and the Report receive a closed [StockPickerInput](../projects/stock_picker/models/stock_picker_input.py) built from approved snapshots, never raw agent text. That input stays bound to the task across guardrail retries.
- **Weights:** financial strength 30%, growth 25%, valuation 20%, competitive advantage 15%, risk profile 10%.
- **Missing data:** unknown counts neither as zero nor as high risk. Available weights are normalized.
- **Coverage:** a company needs at least 60% weight coverage (configurable) and two quantitative categories. Companies are ranked only within the same set of available categories ([contract_scoring.py](../projects/stock_picker/services/contract_scoring.py)).
- **Ranking:** the LLM supplies only the competitive-advantage and risk-profile judgments, and each must cite AVAILABLE Market or Risk evidence.
- **Report:** the LLM supplies only the narrative. [report_assembly.py](../projects/stock_picker/services/report_assembly.py) inserts identities, numbers, sources and missing-data notes. Guardrails return a complete `TaskOutput`, so CrewAI never asks the LLM to copy authoritative fields.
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

## Requirement traceability

Historical IDs are preserved. Status is as of 2026-12-21.

- **SP-F01, SP-F10:** input validation is implemented; suitability beyond the fixed scoring method is pending.
- **SP-F02–SP-F05:** four research guardrails, contracts and search adapters are implemented and live-run once. Source accuracy is not verified.
- **SP-F06, SP-F07, SP-F11:** crew configuration, task dependencies and environment-selected LLMs resolve offline. This branch replaces hierarchy with sequential plus asynchronous research, as approved.
- **SP-F08:** hybrid scoring and ranking are tested offline and ran live for one company.
- **SP-F09:** the report contract is implemented; an approved AI report was produced in Live Test #3.
- **SP-N01, SP-N05, SP-N10:** shared environment and credential-handling structure exist; no full security audit has been done.
- **SP-N02, SP-N03:** built-in output and usage metrics are used; there is no custom execution ledger.
- **SP-N04, SP-N06–SP-N08:** model-call and search ceilings are implemented. Robust protection against untrusted content and complete failure handling remain work.
- **SP-N09:** the AWS search implementation exists; selecting a financial-data provider is still open.
