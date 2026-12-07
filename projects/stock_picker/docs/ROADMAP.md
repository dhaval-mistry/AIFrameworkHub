# Stock Picker roadmap

[Project overview](../README.md) - [Requirements](REQUIREMENTS.md) - [Design decisions](DESIGN.md#decisions-and-open-questions)

## Current progress

Documentation is drafted and reorganized. Application implementation and live integrations have not started. Later phases are proposed delivery gates, not calendar estimates.

## Phase 0: Documentation - drafted

**Deliverables:** overview/setup pages, requirements, design, agents/tasks, data sources and this roadmap.

**Accept when:** requirement IDs and meaningful findings are preserved; decision status is explicit; links work; only documentation changes are made. Project-owner review is pending.

## Phase 1: Environment and provider compatibility - not started

Coverage: SP-F06, SP-F11, SP-N09, SP-N10; SP-D02; SP-Q01 to SP-Q04.

**Deliverables:** agreed Python version and UV-locked environment; native Bedrock dependencies; selected Claude model/profile, search and market providers; bounded delegation experiment.

**Accept when:**

- Claude on Bedrock in Ohio supports a harmless tool call, validated output and usage reporting, without provider fallback.
- The separate manager delegates to the intended specialists; events show review, bounded follow-up and explicit task context behavior on CrewAI 1.15.50.
- Tavily, Serper and AWS-native search have a common coverage/date/citation/cost comparison; incompatible AWS endpoints are resolved or explicitly deferred.
- Market-data selection addresses listings, dated valuation, licensing, quotas and price sources. Experiments use explicit small budgets.

## Phase 2: Evidence and scoring - not started

Coverage: SP-F02 to SP-F05, SP-F08, SP-F10, SP-N06 to SP-N08; SP-D03; SP-Q05.

**Deliverables:** evidence records, bounded data adapters, reviewed sector rubric, Python scoring and source/arithmetic fixtures.

**Accept when:**

- Verify listings/exclusions; preserve dates, units, periods, sources and formulas. SEC requests identify the client and respect aggregate limits.
- Missing valuation yields no total under the proposed policy; scores (4, 3, 2, 3, 1) yield 72.5. Validate ties, score ranges and unavailable P/E.
- Fixtures cover amendments/conflicts, negative earnings, mismatched periods, sparse/stale evidence, unknown news dates and unsupported sectors.
- Unsafe redirects and injected instructions cannot expand authority or access private networks.

## Phase 3: Crew execution and run controls - not started

Coverage: SP-F03 to SP-F08, SP-F11, SP-N02 to SP-N08; SP-D02, SP-D04; SP-Q06 to SP-Q07.

**Deliverables:** six-task crew, evidence/review gates, shared budgets, sanitized events, provider accounting and an evaluated tracing choice.

**Accept when:**

- All specialists participate; independent risk review challenges unsupported bullish claims before scoring. Repairs and follow-up are bounded.
- One run ID correlates delegation, tools, status, duration, tokens, costs, errors and retries without double counting; unknown usage is explicit.
- Authentication errors, throttling, malformed output, exhausted budgets, deadlines, cancellation and exporter failures produce bounded outcomes with partial-result accounting.
- Seeded secrets never reach UI/logs/exports. Measure 5- and 10-company runs before accepting budgets, latency and retention.

## Phase 4: Gradio MVP - not started

Coverage: all SP-F01 to SP-F11 and SP-N01 to SP-N10.

**Deliverables:** one-process UI, inputs/progress/cancel, cited reports and accurate setup/run instructions.

**Accept when:**

- Defaults and input limits work; invalid requests cause no paid calls.
- Reports contain all required sections, justified zero-to-three shortlists and preference explanations without changing weights.
- All [release scenarios](REQUIREMENTS.md#release-scenarios) pass, including factual source checks beyond schema validation.
- Session separation, repeated runs, queue limits, cancellation and safe rendering work; no unintended public Gradio sharing.
- Meaningful pytest/ruff checks pass; tested versions/models/providers and limitations are recorded. Recheck official pricing/API details.

**Release gate:** every approved requirement has acceptance evidence. Proposals are accepted, revised or explicitly deferred with consequences; provider, scoring and cost decisions are never implicit.

## Phase 5: Single-container deployment - deferred

Preserve SP-N01 and SP-N04 to SP-N08. Hosting is undecided.

**Deliverables:** one Docker image, locked dependencies, environment configuration, runtime AWS credentials and start/stop/artifact instructions.

**Accept when:** reproducible build/run, no secrets in image layers, bounded shutdown and equivalent local/container reports and accounting. No extra database, service or AI framework without a new requirement.
