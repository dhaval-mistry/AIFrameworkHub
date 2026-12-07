# Stock Picker roadmap

Status: proposed implementation plan for review, dated 2026-12-06. This assignment completes only Phase 0. Later phases require a subsequent implementation request; this document does not authorize installation, scaffolding, commits or pushes.

Requirements: [REQUIREMENTS.md](REQUIREMENTS.md). Design, compatibility findings and decision register: [DESIGN.md](DESIGN.md). Phases are small delivery gates, not calendar estimates. Resolve a blocking question before depending on its answer; do not implement other AI frameworks or applications.

## Phase 0 — Requirements and design (current assignment)

Deliverables: these three documents, stable requirement IDs, repository/environment findings, official-source links, CrewAI 1.15.50 source checks, and explicit approved/proposed/open distinctions.

Acceptance: all requested roles, tasks, report sections, scoring weights, security and observability topics are covered; relative links and requirement references are checked; only documentation changes exist. No application code, added dependencies, generated scaffolding, commits or pushes.

## Phase 1 — Resolve integration choices and prove compatibility

Coverage: SP-F06, SP-F11, SP-N09, SP-N10; decisions SP-D02 and SP-Q01–Q04.

Deliverables: intentional Python version choice; reviewed Bedrock extras/dependency change using UV; chosen model/profile and documented regional access; a minimal hierarchy/delegation experiment; common search-provider comparison; market-data provider decision and price-card sources. Keep experiments inside Stock Picker and avoid scaffolding unrelated applications.

Acceptance:

- Reproducible locked environment matches the agreed Python version. Missing Bedrock dependencies are resolved intentionally.
- Native Bedrock can call a harmless tool through the chosen model, with explicit Ohio region and no provider fallback. Check output validation and usage reporting.
- A custom manager outside `agents` delegates to the intended specialists; capture actual agent executions, manager review and one bounded follow-up. Verify unassigned task behavior and explicit context against 1.15.50.
- Tavily, Serper and AWS-native options are compared on the same small sample for relevance, dates, citations, cost and setup. Resolve AWS endpoint/model compatibility or record why it is deferred.
- Select market data based on listing verification, dated valuation inputs, license and quotas. Record any unsupported coverage before research implementation proceeds.

Any paid experiment uses explicit small call/spend limits and configured credentials. No spending amount is presumed approved by this design document.

## Phase 2 — Evidence adapters and deterministic scoring

Coverage: SP-F02–F05, SP-F08, SP-F10, SP-N06–N08; SP-D03, SP-Q05.

Deliverables: request/company/evidence/metric/assessment contracts; bounded search/fetch, SEC and market adapters; reviewed sector rubric; Python scoring and eligibility rules; sanitized fixtures for source and arithmetic checks.

Acceptance:

- Verify ticker/exchange identity, handle duplicates and exclude unresolved listings. Retain URLs, timestamps, reporting periods, units and derived-metric formulas.
- SEC requests identify the client, obey aggregate limits, handle throttling and distinguish amendments/periods. No live quotes are inferred from SEC facts.
- Financial, growth, competition and risk assessments cite evidence; news date filtering respects the requested lookback.
- Known scores produce 72.5/100 for (4, 3, 2, 3, 1); invalid scores fail validation. Missing valuation yields no total/rank under the proposed policy; ties and unavailable P/E behave as documented.
- Fixtures cover conflicting filings, negative earnings, incomparable periods, sparse evidence, unknown publication dates and specialized unsupported sectors.
- Unsafe URL/redirect and prompt-injection fixtures cannot expand tool authority or cause private-network requests.

## Phase 3 — Complete research crew, budgets and observability

Coverage: SP-F03–F08, SP-F11, SP-N02–N08; SP-D02, SP-D04, SP-Q06–Q07.

Deliverables: all six tasks, evidence validation gates, manager review/repair behavior, shared call/token/spend controller, error handling, run ledger and sanitized events; comparison of native tracing and Langfuse without adding unnecessary services.

Acceptance:

- All five specialists execute required work under the separate manager; risk review demonstrably challenges an unsupported bullish claim before ranking.
- Explicit contexts deliver upstream evidence; unsupported output receives at most the configured repair allowance. No uncapped delegation or repeated research loop.
- One execution ID correlates statuses, nested delegation, tools, durations, tokens, estimated LLM/search costs, retries, errors and sanitized intermediate summaries.
- Manager calls, specialist calls, search charges and internal retries reconcile without double counting; unavailable usage/cost remains marked unknown.
- Simulate authentication denial, throttling, malformed outputs, exhausted budget/deadline, cancellation and exporter failure. New calls stop at limits and partial results remain identifiable.
- Seeded secrets do not appear in local logs, UI errors or enabled trace exports. Decide external tracing and retention only after its sanitization behavior is demonstrated.
- Measure 5- and 10-company runs under proposed limits, then record accepted budgets and latency expectations. Do not promise ten complete results if evidence or budget is insufficient.

## Phase 4 — Gradio MVP and end-to-end review

Coverage: SP-F01–F11, SP-N01–N10.

Deliverables: a single-process Gradio screen with the five inputs, progress and bounded run/cancel behavior; complete report rendering with comparison, score explanations and sources; setup/configuration instructions and clear research-only positioning.

Acceptance:

- Defaults are 5 companies and 90 days; all risk/horizon values work; blank industry, noninteger counts, counts above 10 and invalid lookbacks make no paid calls.
- A normal run displays every required report section and zero to three justified research candidates, with risk/horizon reasoning and unmodified scoring weights.
- Missing data, fewer verified companies, stale sources and unavailable providers produce clear limitations rather than invented facts.
- Run every release acceptance scenario in REQUIREMENTS.md. Verify report factual samples against underlying sources, beyond schema checks.
- Validate session separation, repeated runs, queue limits, cancellation, sanitized rendering and no unintended public Gradio sharing.
- Record tested models/providers/versions and unresolved limitations. pytest checks meaningful behavior; ruff checks implementation code. Recheck official API/pricing details at release.

MVP release gate: all approved requirement IDs have evidence of acceptance; remaining proposals are accepted, revised or explicitly deferred with consequences. Provider decisions, scoring policy and cost controls cannot remain implicit.

## Phase 5 — Future single-container deployment

Deferred beyond MVP. Coverage: preserve SP-N01 and SP-N04–N08; no new AI framework/application scope.

Deliverables: one Docker image with locked dependencies, environment configuration, runtime AWS credentials, documented start/stop and local artifact handling. Hosting platform remains undecided.

Acceptance: build/run reproducibly; no credentials baked into layers; container shutdown stops admitting work; timeouts, usage accounting and research reports match the local MVP. No database, separate frontend/backend or extra infrastructure is introduced without a new requirement.
