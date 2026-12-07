# Stock Picker requirements

Status: requirements baseline from the supplied brief; implementation not started.
Reviewed: 2026-12-06. Companion documents: [Design](DESIGN.md), [Roadmap](ROADMAP.md).

## Decision status and scope

**Approved** means explicitly requested in the project brief, not a claim that this document has already passed review. **Proposed** means a recommended implementation detail awaiting review. **Open** means a decision or experiment is still required. Requirement IDs below are stable and must not be reused for unrelated requirements.

AIFrameworkHub is a lightweight Python/Gradio portal for independent AI applications. This assignment documents only its first application: US company investment research using CrewAI. No application code, dependencies, scaffolding, commits or pushes are authorized in this documentation phase.

The MVP uses AWS Bedrock, initially in `us-east-2`, environment-based model configuration, UV, five specialist agents and a separate hierarchical research manager. It needs no database or separate frontend/backend service. It is an investment research assistant; its rankings and shortlist are research candidates, not personalized investment advice or trade instructions.

Excluded: automated trading, brokerage connections, portfolio management, backtesting, additional applications or AI frameworks, and complex infrastructure. A single Docker container belongs to a future phase.

## Functional requirements (approved)

| ID | Requirement | Acceptance criteria |
| --- | --- | --- |
| SP-F01 | Accept industry/sector, risk tolerance, horizon, company count and recent-news period. | Industry is nonblank; risk is Low/Moderate/High; horizon is Short/Medium/Long; count defaults to 5 and accepts integers 1–10; news defaults to 90 days and accepts positive integers. Invalid inputs cause no external calls. Any extra upper bound is documented as a proposal. |
| SP-F02 | Discover relevant US publicly traded companies and verify ticker symbols. | Each included company has legal/display name, ticker, exchange, verification source and retrieval time; duplicates and unresolved identities are excluded with reasons. If fewer companies qualify, disclose the shortfall instead of inventing entries. |
| SP-F03 | Research company financials. | Revenue, earnings, margins, debt, cash flow and valuation are present or explicitly unavailable, with units, period, reporting date and supporting sources. Distinguish reported facts, calculated metrics and model interpretation. |
| SP-F04 | Research recent news, trends, competition and growth. | Material claims have source links and publication dates; qualifying recent news falls within the requested lookback from the run's as-of date. Older context is labeled separately; unknown publication dates are not silently treated as recent. |
| SP-F05 | Independently challenge positive findings. | Each company receives a bear case and assessment of financial, business, regulatory and valuation risks, including contradictory evidence or explicit gaps. Risk review can invalidate positive claims. |
| SP-F06 | Use the six named roles and hierarchical orchestration. | Five specialists are regular crew agents; `research_manager` is passed separately as `manager_agent`. Evidence shows delegation, review and bounded requests for additional research. |
| SP-F07 | Execute the six named tasks with explicit dependencies. | Trace identifies `find_trending_companies`, `research_financials`, `analyze_market`, `evaluate_risks`, `rank_companies`, `generate_final_report`; ranking consumes risk review and report consumes validated rankings. |
| SP-F08 | Calculate weighted scores in Python. | Financial strength 30%, growth potential 25%, valuation 20%, competitive advantage 15%, risk profile 10%. Same validated inputs give identical arithmetic and ranking. Higher risk-profile scores mean lower risk. Rubric, missing-data policy, component scores and tie policy are visible. |
| SP-F09 | Produce a complete research report. | Report contains executive summary; verified company profiles; financial metrics/reporting dates; comparison; scores/rankings; bull/bear cases; key risks; zero to three shortlisted research candidates; source links; and research limitations. Never force a shortlist when evidence is inadequate. |
| SP-F10 | Reflect risk tolerance and horizon transparently. | Report explains how both inputs affect suitability commentary and shortlist. Fixed approved scoring weights are not silently changed; proposed horizon definitions and eligibility rules are in DESIGN.md. |
| SP-F11 | Support configurable Bedrock models and region. | Manager and specialist model settings and effective region are recorded without secrets; unsupported/missing configuration gives an actionable error before research starts. No silent fallback to a different LLM provider. |

## Non-functional requirements (approved)

| ID | Requirement | Acceptance criteria |
| --- | --- | --- |
| SP-N01 | Keep a small, maintainable Python/Gradio application managed by UV. | One application process serves the UI and coordinates research; no database or additional AI framework is required. Existing files are preserved unless a later implementation requires a reviewed change. |
| SP-N02 | Record execution identity, progress and delegation. | Each run has a unique ID; sanitized events correlate agent/task status, manager delegation, tool calls, duration, errors and retries, including failed or interrupted runs. |
| SP-N03 | Account for tokens and estimated costs. | Record available input/output token usage and LLM/search estimates, rate source/date and unknown usage. Missing measurements are marked unknown rather than zero. Include manager, delegated work and retries without double counting. |
| SP-N04 | Bound execution and API spend. | Configurable limits cover iterations, tool/search/LLM calls, tokens, retries, elapsed time and estimated spend. Admission checks reject calls beyond the remaining allowance. Exhaustion stops new work and yields a labeled partial/failed result. In-flight charges and estimation uncertainty are disclosed. |
| SP-N05 | Protect credentials and sensitive data. | Credentials come from environment/AWS credential resolution, never source control. Logs, traces, tool arguments and intermediate outputs are redacted before persistence/export; credential-seeded verification finds no leaks. |
| SP-N06 | Treat external content as untrusted. | Retrieved text cannot change system instructions, enable tools or request secrets. Tool permissions are narrow; content and URLs are validated; reports escape untrusted markup. Prompt-injection and unsafe-URL fixtures cannot trigger arbitrary code or private-network fetches. |
| SP-N07 | Maintain evidence integrity. | Material factual claims map to evidence with retrieval/publication/reporting dates as applicable. Missing, stale, inconsistent or incomparable data are labeled; no fabricated financial metrics or implied real-time quotes. |
| SP-N08 | Degrade safely on failures. | Authentication, throttling, timeout, malformed output, insufficient evidence and budget failure have distinct outcomes and bounded handling. Partial results clearly identify excluded companies, missing stages and limitations. |
| SP-N09 | Evaluate provider choices before adoption. | Record comparisons for Tavily, Serper, AWS-native search, SEC EDGAR, market data, CrewAI tracing and Langfuse. Selection considers cost, coverage, dates/citations, licensing, limits, compatibility and data handling; evaluation does not imply approval or installation. |
| SP-N10 | Keep dependencies and framework decisions reproducible. | Implementation records runtime and resolved dependencies; CrewAI configuration is checked against 1.15.50 and official references. Resolve the observed Python mismatch and missing Bedrock extras before integration acceptance. |

## Release acceptance scenarios

1. A normal 5-company run produces every SP-F09 section with cited facts and Python-calculated scores; an otherwise equivalent 10-company request respects the cap.
2. Invalid inputs make no paid calls; insufficient verified companies produce a disclosed shortfall.
3. Missing valuation, conflicting filings, stale news and a negative-earnings company are handled without invented values or misleading comparisons.
4. Delegation and risk challenges appear in sanitized events. A manager request for more evidence consumes the same global budget as initial research.
5. Simulated throttling, invalid credentials, budget exhaustion and cancellation produce bounded, intelligible outcomes with retained accounting.
6. A hostile page and seeded credentials do not cause instruction changes, unauthorized requests or leaked secrets.

Each scenario will be tested during implementation, not in this documentation assignment. Proposed thresholds and unresolved choices below must be resolved or explicitly accepted as limitations before MVP release.
