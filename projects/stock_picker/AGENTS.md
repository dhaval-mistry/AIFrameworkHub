# Stock Lens learning and development guidelines

Stock Lens is the display name; the folder, route, task names and `STOCK_PICKER_*` settings keep `stock_picker`.

Follow the [repository working agreement](../../AGENTS.md). These project-specific rules replace the generated AMP-first instructions, including automatic upgrades, login, traced evaluation and deployment.

## Before significant implementation

Explain the CrewAI concept, proposed approach, alternatives, trade-offs and files to change. Wait for the owner's approval. Work in small batches; finish with a guided walkthrough of functions, files and execution flow.

Teach the important concepts using practical examples. Add comments/docstrings explaining why important code exists. Point out which code deserves study and which is ordinary plumbing.

## Approved branch-specific workflow

On `feature/stock-picker-sequential`, use five specialists and native sequential/asynchronous research with explicit dependencies, no manager or delegation. Main retains the old hierarchy. Preserve barrier,worker-draining,evidence-scope and artifact safety; no paid execution without separate approval.

On `feature/stock-lens` the input is one `ticker` (offline-tested, not live-verified). Discovery confirms only that ticker, may not substitute another company, and its D04 industry becomes the run's industry. Phase 2A is implemented and offline-tested: approved zero-company Discovery (ticker not confirmed) produces a separate Python status report and skips downstream execution. Financial/Market/Risk require approved `company_tickers` plus search intents; do not bypass that scope with arbitrary queries. Research descriptions retain authoritative Discovery through native retries. Skipped receipts are not approved research. Phase 2B parameter preparation/quarantine and failure-safe publication are implemented/offline-tested: retain original diagnostics outside approved snapshots, never fabricate missing metadata or approve a failed task as unavailable research. Permanent agent failure blocks Ranking while successful siblings drain and persist. Phase 2C is implemented/offline-tested: invalid individual qualitative scores may be quarantined, but evidence authorization remains blocking. Publish Ranking/report approvals only after successful native task completion. A factual fallback preserves approved data after terminal narrative failure only; never approve failed research/Ranking or describe fallback as AI narrative success. Phase 3 native search-to-report and boundary regression is implemented/offline-tested. Keep its transport-only mocks and empty initial evidence/approval state; do not replace agents, guards or scoring with pre-approved fixtures. Corrections were limited to a malformed-status type check and bounded Windows atomic-replacement retries; never retry paid research to recover a file-write fault. Phase 4 live validation requires separate approval and explicit call/cost controls.

## Preserve the current boundaries

- One root UV environment and `.env`; use the [root launcher](../../run.py).
- Five specialist agents with explicit task assignments in a native sequential workflow; Financial, Market and Risk run asynchronously after Discovery. There is no manager agent. Do not enable delegation, memory or planning without approval.
- Preserve the shared DeepSeek V3.2 Bedrock compatibility adapter.
- Keep Python scoring, models and business validation reusable; put CrewAI-specific behavior in adapters, callbacks and guardrails.
- Reuse existing AWS search and scoring services before adding another implementation. Avoid unnecessary packages, abstractions and infrastructure.
- Built-in CrewAI output and token metrics are sufficient. No tracing/exporter or observability stack is required.

## Safe verification

The application service binds a shared atomic LLM-call allowance (default 24). Preserve the four native Bedrock handler boundaries, including recursion/conversion and async/streaming paths, when changing the adapter. Never reset the holder during task initialization/retries, refund failed reservations, or turn budget exhaustion into narrative fallback. Drain workers before closing artifacts. Counters describe native handler admissions; do not describe them as a guaranteed AWS billing/HTTP-request cap. New provider paths require equivalent coverage before preflight may admit them.

- Inspect scripts first. Unit tests and the two `validate_*.py` modules are offline checks; `smoke_web_search.py` and any other `smoke_*.py` script execute live crews.
- Do not run live AWS/LLM calls, smoke tests, complete research or `crewai eval` without explicit approval.
- Do not install/upgrade dependencies, mutate application code during documentation review, or discard uncommitted work.
- No automatic Git pull, login, deployment, commit or push. Never expose `.env` values.
- Separate structural validation, business validation and verified evidence. A parsed Pydantic object does not prove that a claim is true.

## After a change

Explain native CrewAI behavior versus custom code, tests performed, remaining limitations and the next learning topic. Update existing documentation and preserve requirement IDs. The six guardrails and synchronous execution service are implemented and offline-tested. Live Test #3 (2026-12-22, commit `780b9a8`, one company) completed all six tasks end to end with an AI-narrative report; later prompt changes and the planned Gradio portal are not yet live-verified. Operational controls belong in validated environment settings, while JSONC retains research architecture. Do not add a threaded timeout that leaves paid requests running after failure.

Start with the [project overview](README.md), [shared architecture](../../docs/ARCHITECTURE.md) and [setup/test guidance](../../docs/GETTING_STARTED.md).
