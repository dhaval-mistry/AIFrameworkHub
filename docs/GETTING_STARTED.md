# Getting started and safe verification

[Home](../README.md) | [Architecture](ARCHITECTURE.md) | [Stock Picker](../projects/stock_picker/README.md)

## Shared setup

Use the root `.venv`, `pyproject.toml`, `uv.lock` and `.env`. Do not install a second project environment. The generated project manifest remains for CrewAI metadata; it does not define a second approved environment. Empty nested Git metadata was archived under ignored `.pytest_cache/` before the foundation commit.

For a fresh checkout, copy [.env.example](../.env.example) only if `.env` does not already exist, then set values privately. Existing settings must not be overwritten.

- Shared settings: `AWS_DEFAULT_REGION` (initial region `us-east-2`) and optional `AWS_PROFILE`.
- `RESEARCH_TIMEZONE`: IANA timezone, default `America/Los_Angeles`. Used for runtime dates and aware publication timestamps. Invalid/unavailable zones fail rather than silently falling back; Python needs system IANA data or its existing `tzdata` package. The installed environment resolves this zone.
- `WEB_SEARCH_MAX_TEXT_CHARS`: positive integer, default `2000`, limiting evidence text per search result. Titles, URLs and original publication timestamps are preserved.
- Project settings: `STOCK_PICKER_MODEL` and `STOCK_PICKER_MANAGER_MODEL`. Both are required by `llm_config.py`; no automatic manager fallback is implemented.
- The factory recognizes `bedrock/deepseek.v3.2` and selects the existing compatibility subclass. Other models follow native CrewAI initialization.

The root `.env.example` includes both required model variables with safe placeholders. Replace placeholders privately before initializing LLMs; copying the template alone is not sufficient.

Use existing AWS profiles/sessions locally and future runtime IAM roles. Explicit process/deployment variables override root `.env` values; missing values use documented application defaults. Avoid static keys or forced local profiles in role-based deployments. Root and project ignore rules exclude actual environment files.

## Installed baseline: 2026-12-08

CrewAI **1.15.50** is pinned in the root manifest. Installed boto3/botocore are **1.43.46**, Gradio **6.33.0** and Pydantic **2.12.5**. The earlier missing-boto3/empty-manager blockers are resolved in the current code. Python is still **3.13.18**, permitted by the manifest but different from the original 3.12 target.

AWS CLI search needs a CLI version exposing the required AgentCore operation. The authorized 2026-12-11 runs verified the configured CLI operation; this does not establish compatibility for other CLI versions.

## Launcher behavior

```powershell
# Safe configuration-loader check only.
.venv/Scripts/python.exe run.py --check-env
```

The launcher can start Stock Picker from either directory. These examples execute research and can incur AWS/LLM charges; they were not run for this offline change:

```powershell
# From the repository root. --% stops Windows PowerShell rewriting quotes.
.venv/Scripts/python.exe --% run.py stock-picker --inputs "{\"industry\":\"Semiconductors\"}"

# Optional overrides; omitted settings use configured research defaults.
.venv/Scripts/python.exe --% run.py stock-picker --inputs "{\"industry\":\"Semiconductors\",\"company_count\":3,\"news_days\":30,\"risk_tolerance\":\"Moderate\",\"investment_horizon\":\"Long\"}"

# From projects/stock_picker, using the same root environment.
../../.venv/Scripts/python.exe --% ../../run.py stock-picker --inputs "{\"industry\":\"Semiconductors\"}"
```

These commands use Windows PowerShell stop-parsing (`--%`) and escaped native quotes; the JSON argument was verified without executing research. Keep each command on one line.

`run.py stock-picker` now calls the application execution service rather than forwarding to `crewai run`. Only `--inputs` and `--help` are supported; other native CLI flags are not forwarded. Unknown options fail before execution. Bare native CLI use bypasses the service's date injection, input preflight, approved-report return and scope cleanup and is not the supported application entry point.

The service overlays caller inputs on configured research defaults: one company and 30 news days for DEV, plus Moderate risk and Long horizon from JSONC. Industry is required. It forces the current date in the configured research timezone, rejects unknown keys and invalid values, and synchronously returns only the final guardrail-approved model. The CLI displays the complete model as indented JSON; CrewAI's configured verbose output may appear first. Validation and execution failures produce concise messages rather than raw provider exceptions.

No Gradio application exists yet. Future handlers can import `execute_stock_picker()` directly; environment loading, validation and state cleanup are independent of CLI behavior. Existing Python validation/smoke script entry points still work through `run.py <script.py> [args]`; smoke scripts remain live operations.

## Offline verification

Inspect scripts first; do not run broad smoke/evaluation commands. From the root:

```powershell
# Stock Picker regression suite only: 153 tests.
.venv/Scripts/python.exe -m unittest discover -s projects/stock_picker/tests -p "test_*.py"

# Both existing unit-test suites; no smoke scripts are collected.
.venv/Scripts/python.exe -m pytest projects/stock_picker/tests tests -q
```

Two additional modules load configuration or simulate callbacks/guardrails without calling kickoff:

- `projects.stock_picker.tests.validate_crew_configuration`
- `projects.stock_picker.tests.validate_guardrail_integration`

Run them with `python -m <module>` using the root environment. CrewAI may initialize local SQLite bookkeeping during construction. In this review, its default user-storage path was blocked by the sandbox; temporary `CREWAI_STORAGE_DIR` under ignored `.pytest_cache/` allowed validation. This was a process-only test setting, not a change to root configuration. Verification blocked external connections and AWS subprocess calls; Windows event-loop loopback sockets were allowed.

**Latest results:** 160 offline tests pass (153 Stock Picker and seven root), up from the 144-test baseline. Six artifact tests cover unique directories, immediate guardrail-approved storage, disabled storage, partial failure, invalidation/history, Markdown/ZIP sanitation and write failures. The existing native lifecycle test now also verifies real synchronous artifact capture. Both validators now apply operational settings before checking the crew. Discovery, Financial, Market and Final Report default to two retries; Risk and Ranking default to one retry; no dependency was added.

Most execution tests mock kickoff. One focused sequential crew runs native synchronous kickoff with mocked agent responses, the registered initialization callback and actual final-report guardrail. It verifies one rejection/retry and same-context access. A separate native hierarchical test uses real delegation with mocked responses to check manager/worker tool separation. Scoring worker/timeout context propagation remains unverified. A separate native-helper test verifies tool-free structured finalization and the embedded-JSON shortcut using mocked model responses. The latest live run approved four research tasks; corrected full completion remains unverified. External network and AWS subprocess calls were blocked during verification. Windows' internal event-loop loopback sockets were allowed. CrewAI emits dependency deprecation warnings; offline checks made no live provider requests.

**Never use as offline checks:** `smoke_web_search.py`, `smoke_structured_output.py`, `crewai run` or `crewai eval`. They can execute agents, contact AWS and incur costs. Existing smoke scripts are not evidence that live behavior was verified in this review.

## Environment-driven execution

The same Python/JSONC files run in DEV and PROD. [Stock Picker settings](../projects/stock_picker/config.py) and [shared search settings](../shared/settings.py) validate environment values with existing Pydantic. Configure production with AWS runtime environment variables; no physical `.env` file is required.

Precedence is **process/deployment environment > root `.env` > application defaults**. Explicit CLI/UI research inputs override configured company/news defaults. Execution controls such as iterations, retries, verbosity and search ceilings are not research inputs and cannot be overridden there. The application always supplies the current research date.

Restart Python after configuration changes. Each CLI invocation is a new process. In a long-running process, dotenv values already loaded into `os.environ` remain there, and model configuration modules are cached; editing the file alone does not reload them. Existing shell overrides must be changed or removed in that shell.

These are recommended starting values, not measured optimal settings:

| Environment variable | DEV | PROD |
|---|---:|---:|
| `STOCK_PICKER_MANAGER_MAX_ITER` | 8 | 20 |
| `STOCK_PICKER_DISCOVERY_MAX_ITER` | 5 | 10 |
| `STOCK_PICKER_FINANCIAL_MAX_ITER` | 7 | 20 |
| `STOCK_PICKER_MARKET_MAX_ITER` | 6 | 15 |
| `STOCK_PICKER_RISK_MAX_ITER` | 6 | 15 |
| `STOCK_PICKER_ANALYST_MAX_ITER` | 5 | 10 |
| `STOCK_PICKER_GUARDRAIL_MAX_RETRIES` | 2 | 2 |
| `STOCK_PICKER_COMPANY_COUNT` | 1 | 5 |
| `STOCK_PICKER_NEWS_DAYS` | 30 | 90 |
| `WEB_SEARCH_DEFAULT_RESULTS` | 3 | 5 |
| `WEB_SEARCH_MAX_RESULTS` | 10 | 10 |
| `WEB_SEARCH_MAX_TEXT_CHARS` | 2000 | 4000 |
| `STOCK_PICKER_VERBOSE` | true | false |

Validation accepts iterations 1-100, guardrail retries 0-10, company defaults 1-10, positive news days/text length, Boolean `true`/`false`, and search counts 1-25 (the AWS operation ceiling). Search default must not exceed maximum. Invalid operational configuration fails before crew loading, authentication or kickoff. Runtime research inputs are validated before authentication/kickoff.

Root `.env.example` contains DEV defaults; missing settings were appended to the local ignored root `.env` without changing existing credentials, model selections or timezone. Production can set the PROD column directly in its process environment. Never copy local credentials into a deployment.

## AWS authentication preflight

Stock Picker always uses AWS Web Search, so the service checks AWS authentication before kickoff even if a non-AWS LLM is selected. The existing boto3 credential chain supports configured profiles and runtime IAM roles. STS `GetCallerIdentity` verifies the session without printing identity or credentials; it does not prove Bedrock/search permissions or model availability. See the [AWS STS operation](https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html).

An expired/missing session produces a sanitized error and a login command using the configured profile. The implementation never hardcodes a profile. For local sessions, use `aws login --profile <your-profile>`; for IAM roles, verify runtime role credentials and STS connectivity. This follows the [AWS local login workflow](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html). SDK/profile refresh failures and STS network errors are reported before paid research starts. Offline tests mock STS; no authentication request was executed for this change.

## Readable local execution logs

The service prints non-sensitive effective settings, AWS preflight status, main-task start/completion/failure lines, duration and success/failure outcome. Native task-event handlers are filtered to the current crew and unregistered on exit. Research context cleanup remains independent of output handling.

For durable logs, set verbose false. This keeps append-only application progress while suppressing agent reasoning/tool chatter. With verbose true, native agent output may still contain ANSI/Rich formatting. Removing JSONC verbosity uses CrewAI's quiet constructor default; applying the public verbosity fields later controls agent detail without altering global formatter internals.

The summary displays native CrewAI usage when available; failure/interrupt totals can be unavailable. Native Bedrock counters come from provider response usage, rather than our own token estimate. **CrewAI's aggregate is not a billing total:** the installed method sums agent/manager counters, while this project shares LLM objects across specialists. Shared/cached objects can cause duplicate or cumulative counts. No custom accounting correction was added.

The following Windows PowerShell 5 syntax was used for the authorized integration runs. The final command executes billable live research and requires separate approval for future runs:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$env:STOCK_PICKER_VERBOSE = 'false'
.venv/Scripts/python.exe 2>&1 --% -u run.py stock-picker --inputs "{\"industry\":\"Semiconductors\",\"company_count\":1,\"news_days\":30}" | Tee-Object -FilePath stock_picker_run.log
```

Keep the native command on one line. Put `2>&1` **before** `--%`; otherwise Windows PowerShell passes it as a literal application argument. `-u` flushes Python output promptly. Windows PowerShell 5 `Tee-Object` writes valid UTF-16, which editors can read; Python and the console must agree on UTF-8 before the shell captures text. Existing corrupted text cannot be repaired just by changing its file encoding. All `.log` files remain ignored; verbose research logs may contain sensitive research/provider details and should be reviewed privately.

## Timeout limitations

Installed CrewAI 1.15.50 has agent `max_execution_time`, but no crew-wide execution-deadline field. Its synchronous timeout uses `copy_context()` and a thread-pool future. The context is copied into the worker; its changes are not automatically copied back. A scoring snapshot saved in that worker can therefore be missing from the parent context used by the ranking guardrail. `future.cancel()` cannot stop an already running worker, and shutdown uses `wait=False`. The caller can receive a timeout while that worker continues making paid requests.

The async path uses `asyncio.wait_for`, which cannot guarantee cancellation of remote requests or synchronous provider work either. It is not a safe shortcut for the current synchronous service or future Gradio.

Therefore a 600-second development deadline is **deferred**. No timeout thread, background execution or deadline variable was added. Safe hard cancellation would require a separate process and a deliberate cleanup/accounting design; that redesign is outside this task. Iteration limits are per agent execution, not a wall-clock deadline or a total token/search-call budget. Native retries and final-answer requests can add work. Small DEV limits may exhaust before sufficient evidence is available; guardrails still reject incomplete results. Manual interruption/in-flight request cancellation is also not a guaranteed immediate stop.

## Local execution artifacts

`STOCK_PICKER_SAVE_OUTPUTS=true` and `STOCK_PICKER_OUTPUT_DIR=outputs/stock_picker` enable unique UTC-timestamp/UUID run directories. Relative paths are anchored to the repository root. Set save outputs false to disable all artifact I/O. Custom directories must be outside Git or explicitly ignored; the default `outputs/` tree is ignored.

The service captures UTF-8 `execution.log`, safe `execution_config.json`, native diagnostic `events.jsonl`, seven approved JSON snapshots (including Python hybrid scoring), deterministic final-report Markdown and `execution_summary.json`. Task and tool responses in the log/events are diagnostics, not approved research. Only snapshot JSON files come from the trusted successful-save path.

Native CrewAI `output_file` saves completed task output but does not cover the scoring tool's separate authority snapshot. Native task callbacks run synchronously after guardrails; they are used for storage-error checkpoints. The application therefore adds an optional execution-local persistence observer to `save_validated_result()`, which writes in the exact caller context immediately after acceptance. Event handlers never retrieve ContextVar snapshots.

A later upstream replacement archives superseded downstream JSON under `history/` and removes it from current approvals. A rejected output is never saved as approved. A storage error is reported and checked outside the guardrail retry path, so it does not cause paid research to repeat automatically. Partial approved outputs survive later exceptions and handled interruptions.

Final summaries distinguish native outputs from guardrail approvals and include available measured durations and observed native counters. Zero observed events does not establish zero AWS requests; caches, unattributed events or missing provider usage can limit interpretation. Native token totals are not billing totals. Forced termination can bypass finalization and leave the last summary marked running; already flushed files and events remain available. Errors before artifact initialization cannot produce a run directory.

After inspection, `archive_run()` in [artifacts.py](../projects/stock_picker/services/artifacts.py) sanitizes generated text and creates a ZIP with `MANIFEST.json`. The manifest distinguishes current approvals, superseded history, failed/interrupted execution and unavailable outputs. Known environment secrets, AWS access IDs and bearer tokens are redacted; always inspect the files before sharing. No environment dump, credentials, external storage, database or additional model call is used. Concurrent crews sharing redirected process streams are not supported by this CLI-oriented capture.


## Trusted research sources and budgets

The root `.env` configures four comma-separated hostname allowlists: `STOCK_PICKER_DISCOVERY_DOMAINS`, `STOCK_PICKER_FINANCIAL_DOMAINS`, `STOCK_PICKER_MARKET_DOMAINS` and `STOCK_PICKER_RISK_DOMAINS`. Empty lists, URLs and wildcards are rejected. Default lists cover the approved exchange, regulatory, finance and news sources. Owner-verified company/IR/press-release domains go in `STOCK_PICKER_OFFICIAL_DOMAINS`; it is empty by default. Verify ownership independently before adding a hostname. Agents cannot register websites or override filters. Add relevant regulator domains explicitly when needed; `.gov` as a whole is not trusted automatically. Missing trusted evidence must be disclosed.

| Root setting | Previous | DEV default | Suggested PROD |
| --- | --- | --- | --- |
| WEB_SEARCH_DEFAULT_RESULTS | 3 | 5 | 5 |
| WEB_SEARCH_MAX_RESULTS | 10 | 10 | 10 |
| WEB_SEARCH_MAX_TEXT_CHARS | 2000 | 4000 | 4000 |
| STOCK_PICKER_DISCOVERY_MAX_SEARCHES | Unbounded | 2 | 3 |
| STOCK_PICKER_FINANCIAL_MAX_SEARCHES | Unbounded | 3 | 5 |
| STOCK_PICKER_MARKET_MAX_SEARCHES | Unbounded | 2 | 4 |
| STOCK_PICKER_RISK_MAX_SEARCHES | Unbounded | 2 | 4 |

DEV/PROD are documented values, not an automatic mode selector. Set the same variables explicitly; process environment takes precedence over root `.env`. Budgets are fixed per stage for the entire request, including multiple companies. They do not multiply by candidate count. Larger requests may need an intentional owner adjustment. Manager and Stock Picker retain no search tools.

AWS receives native `--filters` JSON with `domainFilter.include` and inclusive `publishedDateFilter.publishedAfter/publishedBefore`. Market begins at research date minus news days, midnight in the configured timezone. Every stage ends at the last instant of the research day. Other stages have no lower bound, preserving older financial reports and ongoing risks. Publication filters do not establish event dates; existing guardrails still validate those separately. UTC bounds account for daylight-saving changes.

A stage-bound tool shares an execution-local, locked counter across copied native contexts, fresh delegations, coworker questions and guardrail retries. The provider reserves immediately before dispatch. Failed AWS calls consume a reservation; invalid/blocked calls do not. AWS CLI automatic retries are disabled for this operation (`AWS_MAX_ATTEMPTS=1`) so hidden provider retries cannot exceed the cap. Exhaustion returns: `Search budget exhausted. Use existing evidence and disclose missing information; do not search again.` It never relaxes domain restrictions.

Offline coverage verifies actual mocked CLI arguments, shared counters, failures, zero budgets and execution isolation. Full regression: **160 tests plus 128 subtests pass**, both validators pass. No paid execution was performed. Fewer outgoing searches are expected; better latency, cost or accuracy has not been measured. Five longer results can increase tokens per call. Tight allowlists/budgets can reduce coverage and cause honest incomplete research or guardrail failures.

Study [research_search.py](../projects/stock_picker/research_search.py) for policy and UTC boundaries, [reserve_search](../projects/stock_picker/runtime_context.py) for locked execution state, and [the provider](../shared/providers/aws/web_search.py) for the exact dispatch boundary. AWS supplies filters; CrewAI supplies delegation/retries; our Python supplies stage identity, allowlists and counters. See [AWS request syntax](https://docs.aws.amazon.com/bedrock-agentcore/latest/APIReference/API_InvokeWebSearch.html) and [inclusive date semantics](https://docs.aws.amazon.com/bedrock-agentcore/latest/APIReference/API_PublishedDateFilter.html), verified against the installed CLI skeleton on 2026-12-11.

Use `run.py stock-picker` for policy-bound execution. A direct native loader without the runtime overlay fails closed once a research context exists; it is not an alternative unrestricted research entry point.


## Risk and ranking corrections

**Implemented/offline-tested, 2026-12-11:** `STOCK_PICKER_RISK_MAX_ITER=3`, `STOCK_PICKER_ANALYST_MAX_ITER=3`, `STOCK_PICKER_RISK_MAX_SEARCHES=2`, `STOCK_PICKER_RISK_GUARDRAIL_MAX_RETRIES=1` and `STOCK_PICKER_RANKING_GUARDRAIL_MAX_RETRIES=1`. The shared retry setting still applies to the other four tasks, including Final Report (default two). These remain root `.env` settings with process overrides. No other iteration/search defaults changed.

Risk citations must match a nonempty actual search result URL collected in this execution. Prior research citations can be reused when they refer to that evidence; a generated upstream citation alone does not establish verification. URL provenance is necessary but does not prove the cited text supports the claim. Use existing limitations and omit unsupported findings rather than inventing sources or a new unverified flag.

The result ContextVar now holds one execution-local dictionary, evidence URL set and lock. Native copied contexts share that holder; writes update the same authority instead of rebinding only a worker. Models remain deep-copied on save/read, updates still invalidate downstream snapshots, and new executions get separate holders. Native CrewAI memory remains disabled; this is existing application request state, not a memory framework.

Risk/Ranking prompt guidance reuses prior evidence and exact approved URLs. A valid empty scoring result already passes existing ranking/report rules when exclusions and explanations are retained. No scoring-method change or deterministic scoring-call cap was added; prompt compliance remains a live limitation.

The previous execution was replayed offline: original fabricated citations were rejected; an explicitly labelled fixture with unsupported findings removed passed; saved empty scoring written in a copied context was accepted by parent ranking/report guards. Existing artifact code retained snapshots, final Markdown and ZIP. This is offline evidence, not a successful new live run. Future paid execution requires separate approval and verbose/save-output settings enabled with the existing output directory. No new storage/statistics system was added.

Ruff checks cover changed Python modules; formatting checks cover complete changed modules except the legacy validation service, where only the added citation-validation function is formatted to avoid unrelated cleanup.
