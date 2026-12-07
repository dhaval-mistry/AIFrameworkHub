# Stock Picker requirements

[Project overview](../README.md) - [Design](DESIGN.md) - [Roadmap](ROADMAP.md)

## Status and objective

**Approved** means requested in the brief or later instructions. **Proposed** means a design awaiting review; **open** means a decision or experiment is needed. **Implemented** means working code has been verified. No application functionality is implemented yet.

Help users discover, research and compare US publicly traded companies using cited evidence. Use CrewAI, Claude on AWS Bedrock, Python and Gradio; manage dependencies with UV.

## Scope

The MVP includes five research specialists, a separate hierarchical manager, Python scoring and a research report. It needs no database or separate frontend/backend service.

Excluded: trading, brokerage integrations, portfolio management, backtesting, other frameworks/applications and complex infrastructure. Single-container deployment is a later phase.

Requirement IDs are stable and must not be reused.

## Features and acceptance criteria

### SP-F01: Research inputs

- Industry is nonblank.
- Risk is Low, Moderate or High; horizon is Short, Medium or Long.
- Company count defaults to 5 and accepts integers 1-10.
- News period defaults to 90 days and accepts positive integers.
- Invalid inputs cause no external calls.
- Any extra upper bound is documented as a proposal.

### SP-F02: Company and ticker verification

- Each included company has legal/display name, ticker, exchange, verification source and retrieval time; duplicates and unresolved identities are excluded with reasons.
- If fewer companies qualify, disclose the shortfall instead of inventing entries.

### SP-F03: Financial research

- Revenue, earnings, margins, debt, cash flow and valuation are present or explicitly unavailable, with units, period, reporting date and supporting sources.
- Distinguish reported facts, calculated metrics and model interpretation.

### SP-F04: News and market research

- Material claims have source links and publication dates; qualifying recent news falls within the requested lookback from the run's as-of date.
- Older context is labeled separately; unknown publication dates are not silently treated as recent.

### SP-F05: Independent risk review

- Each company receives a bear case and assessment of financial, business, regulatory and valuation risks, including contradictory evidence or explicit gaps.
- Risk review can invalidate positive claims.

### SP-F06: Hierarchical research team

- Five specialists are regular crew agents; `research_manager` is passed separately as `manager_agent`.
- Evidence shows delegation, review and bounded requests for additional research.

### SP-F07: Task dependencies

- Trace identifies `find_trending_companies`, `research_financials`, `analyze_market`, `evaluate_risks`, `rank_companies`, `generate_final_report`; ranking consumes risk review and report consumes validated rankings.

### SP-F08: Python scoring

- Financial strength 30%, growth potential 25%, valuation 20%, competitive advantage 15%, risk profile 10%.
- Same validated inputs give identical arithmetic and ranking.
- Higher risk-profile scores mean lower risk.
- Rubric, missing-data policy, component scores and tie policy are visible.

### SP-F09: Complete research report

- Report contains executive summary; verified company profiles; financial metrics/reporting dates; comparison; scores/rankings; bull/bear cases; key risks; zero to three shortlisted research candidates; source links; and research limitations.
- Never force a shortlist when evidence is inadequate.

### SP-F10: Risk and horizon preferences

- Report explains how both inputs affect suitability commentary and shortlist.
- Fixed approved scoring weights are not silently changed; proposed horizon definitions and eligibility rules are in [Design](DESIGN.md).

### SP-F11: Claude and Bedrock configuration

- Manager and specialist Claude model/profile settings and effective region are recorded without secrets; unsupported/missing configuration gives an actionable error before research starts.
- No silent fallback to a different LLM provider.

## Quality and operational acceptance criteria

### SP-N01: Lightweight application

- One application process serves the UI and coordinates research; no database or additional AI framework is required.
- Existing files are preserved unless a later implementation requires a reviewed change.

### SP-N02: Execution tracking

- Each run has a unique ID; sanitized events correlate agent/task status, manager delegation, tool calls, duration, errors and retries, including failed or interrupted runs.

### SP-N03: Usage and cost accounting

- Record available input/output token usage and LLM/search estimates, rate source/date and unknown usage.
- Missing measurements are marked unknown rather than zero.
- Include manager, delegated work and retries without double counting.

### SP-N04: Execution limits

- Configurable limits cover iterations, tool/search/LLM calls, tokens, retries, elapsed time and estimated spend.
- Admission checks reject calls beyond the remaining allowance.
- Exhaustion stops new work and yields a labeled partial/failed result.
- In-flight charges and estimation uncertainty are disclosed.

### SP-N05: Credential protection

- Credentials come from environment/AWS credential resolution, never source control.
- Logs, traces, tool arguments and intermediate outputs are redacted before persistence/export; credential-seeded verification finds no leaks.

### SP-N06: Untrusted content

- Retrieved text cannot change system instructions, enable tools or request secrets.
- Tool permissions are narrow; content and URLs are validated; reports escape untrusted markup.
- Prompt-injection and unsafe-URL fixtures cannot trigger arbitrary code or private-network fetches.

### SP-N07: Evidence integrity

- Material factual claims map to evidence with retrieval/publication/reporting dates as applicable.
- Missing, stale, inconsistent or incomparable data are labeled; no fabricated financial metrics or implied real-time quotes.

### SP-N08: Failure handling

- Authentication, throttling, timeout, malformed output, insufficient evidence and budget failure have distinct outcomes and bounded handling.
- Partial results clearly identify excluded companies, missing stages and limitations.

### SP-N09: Provider evaluation

- Record comparisons for Tavily, Serper, AWS-native search, SEC EDGAR, market data, CrewAI tracing and Langfuse.
- Selection considers cost, coverage, dates/citations, licensing, limits, compatibility and data handling; evaluation does not imply approval or installation.

### SP-N10: Reproducible environment

- Implementation records runtime and resolved dependencies; CrewAI configuration is checked against 1.15.50 and official references.
- Resolve the observed Python mismatch and missing Bedrock extras before integration acceptance.

## Release scenarios

1. Normal 5- and 10-company requests produce every SP-F09 section with cited facts and Python scores.
2. Invalid inputs cause no paid calls; insufficient verified companies produce a disclosed shortfall.
3. Missing valuation, conflicting filings, stale news and negative earnings never produce invented metrics.
4. Events show delegation, independent risk challenges and follow-up within the original budget.
5. Throttling, invalid credentials, exhausted budgets and cancellation produce bounded outcomes with accounting.
6. Hostile pages and seeded credentials cause no unauthorized actions or secret leaks.

Validate these during implementation. Resolve or explicitly accept the [open decisions](DESIGN.md#decisions-and-open-questions) before release.
