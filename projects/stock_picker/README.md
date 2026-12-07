# Stock Picker

[AIFrameworkHub](../../README.md) · [Requirements](docs/REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md)

Research and compare US publicly traded companies in an industry. Stock Picker will produce a cited comparison, transparent rankings and up to three candidates for further research.

It is an investment research assistant, not an automated financial advisor or trading system.

## Development status

**Planning and documentation.** Requirements and proposed designs are documented. The application, provider integrations and scoring engine have not been implemented.

Approved technology: Python, Gradio, CrewAI and Claude through AWS Bedrock, initially in `us-east-2`. UV manages dependencies. The exact Claude model/profile, search provider and market-data provider remain open.

## Research workflow

```mermaid
flowchart LR
    I[Industry and preferences] --> D[Discover and verify companies]
    D --> F[Research financials and markets]
    F --> R[Challenge risks]
    R --> S[Score and rank in Python]
    S --> O[Cited research report]
```

A separate research manager coordinates five specialists:

- **Company finder:** discovers relevant companies and verifies tickers.
- **Financial researcher:** examines statements and valuation evidence.
- **Market analyst:** reviews news, competitors and growth opportunities.
- **Risk analyst:** independently challenges positive findings.
- **Stock picker:** compares evidence and prepares rankings and the report.

See [agents and tasks](docs/AGENTS_AND_TASKS.md) for exact role names and delegation rules.

## Inputs

- Industry or sector.
- Risk tolerance: Low, Moderate or High.
- Investment horizon: Short, Medium or Long.
- Company count: default 5, maximum 10.
- Recent-news period: default 90 days.

Example: **Semiconductors / Moderate / Long / 5 companies / 90 days**. This is an input example, not a completed research result.

## Expected report

- Executive summary, company profiles and verified tickers.
- Dated financial metrics, comparison and transparent scores.
- Bull/bear cases, key risks and zero to three research candidates.
- Source links, missing evidence and research limitations.

Python will apply the approved weights: financial strength 30%, growth 25%, valuation 20%, competitive advantage 15% and risk profile 10%. Missing-data and shortlist rules are proposed; see [scoring](docs/DESIGN.md#scoring).

## Detailed documentation

- [Requirements](docs/REQUIREMENTS.md): scope, stable IDs and acceptance criteria.
- [Design](docs/DESIGN.md): architecture, scoring, security and run controls.
- [Agents and tasks](docs/AGENTS_AND_TASKS.md): responsibilities and CrewAI findings.
- [Data sources](docs/DATA_SOURCES.md): search, financial evidence and provider evaluation.
- [Roadmap](docs/ROADMAP.md): phases, progress and release gates.
- [Common setup](../../docs/GETTING_STARTED.md): environment findings and planned configuration.
