# Agents and tasks

[Project overview](../README.md) - [Design](DESIGN.md) - [Requirements](REQUIREMENTS.md)

## Research team

The six roles and tasks are approved (SP-F06, SP-F07). Tool boundaries and operating rules are proposed.

- **`trending_company_finder`:** Discover industry-relevant companies; resolve identity and listing evidence. Popularity alone cannot justify selection. Search and identity lookup tools only.
- **`financial_researcher`:** Retrieve statements and dated valuation inputs; calculate/validate comparable metrics with source references. SEC and selected market-data adapters; no invented figures.
- **`market_intelligence_analyst`:** Analyze dated news, industry changes, competitors and opportunities. Search/fetch tools with date filtering and provenance.
- **`risk_analyst`:** Independently challenge the preceding evidence; inspect original sources and disconfirming information, not only optimistic summaries. Flag unresolved contradictions.
- **`stock_picker`:** Compare validated evidence, propose rubric assessments, invoke deterministic scoring, and draft ranked research findings and final report. No authority to execute trades.
- **`research_manager`:** Delegate, enforce evidence requirements, review risk findings, request bounded follow-up and reject unsupported conclusions. Separate manager; no direct research tools.

## Hierarchical delegation

```mermaid
flowchart TD
    M[research_manager] --> F[trending_company_finder]
    M --> A[financial_researcher]
    M --> B[market_intelligence_analyst]
    M --> R[risk_analyst]
    M --> P[stock_picker]
    R -. challenges findings .-> M
    P -. proposed report .-> M
```

Proposed defaults:

- Only the manager delegates; specialists use `allow_delegation=False`.
- Create fresh agents and crew per run; start with one active run and bounded queueing.
- Disable code execution, persistent memory and unnecessary planning.
- Run ordered synchronous tasks with explicit upstream context. Follow-up stays within the stage and original budget.
- Validate evidence and actual specialist participation after each stage. Allow one repair, then mark the stage partial/failed. A manager prompt alone does not enforce this gate.
- Python scoring is a narrow application tool, not arbitrary code execution.

## Tasks and context

1. **`find_trending_companies`** - finder; context: request. Output: Verified identities and excluded candidates.
2. **`research_financials`** - financial researcher; context: discovery. Output: Dated financial facts and missing-data register.
3. **`analyze_market`** - market analyst; context: discovery, financials. Output: Dated market evidence and growth/competition assessment.
4. **`evaluate_risks`** - risk analyst; context: discovery, financials, market. Output: Independent challenges, risk register and evidence gaps.
5. **`rank_companies`** - stock picker; context: all four prior outputs. Output: Validated component assessments and Python score table.
6. **`generate_final_report`** - stock picker; context: all five prior outputs. Output: Required report sections, citations and shortlist.

```mermaid
flowchart LR
    D[Discover] --> F[Financials]
    F --> M[Market]
    M --> R[Risk review]
    R --> S[Rank]
    S --> O[Final report]
```

The list defines full context dependencies; the diagram shows execution order. The manager coordinates and reviews each task rather than replacing specialist research.

## CrewAI 1.15.50 findings

Recorded on 2026-12-06 from installed source and official documentation. These findings have not been validated in a live run. Paths are relative to `.venv/Lib/site-packages/crewai/`.

### Approved hierarchical process with a custom manager

`crew.py:validate_process` requires `manager_agent` or `manager_llm` and rejects a manager in `agents`. Supply `process=Process.hierarchical`, the five specialists in `agents`, and a separate `manager_agent` with an explicit Claude Bedrock LLM. No separate `manager_llm` is needed for this custom manager.

### Manager tools

`crew.py:_create_manager_agent` enables delegation and rejects custom non-delegation tools. Initialize manager without search, finance or scoring tools; CrewAI supplies delegation tools. Specialists own research tools.

### Task ownership is not specialist execution

`crew.py:_get_agent_to_use` returns the manager in hierarchical mode. `_update_manager_tools` limits delegation to `task.agent` when set, otherwise offers the crew's agents. Proposed baseline: leave task agents unassigned, describe the required lead and review in each task, and validate actual delegation. Do not infer specialist participation from task completion alone.

### Context and ordering

`crew.py:_get_context` consumes explicit task contexts. Use the ordered six-task list and explicit upstream context. Bounded manager follow-up occurs within a stage; hierarchy does not automatically provide a dependency scheduler or unrestricted task creation.

Example: completion of `research_financials` under the manager's name is insufficient. Events must also show the financial specialist's delegated execution and evidence output.

Sources: [hierarchical process](https://docs.crewai.com/en/learn/hierarchical-process), [custom manager](https://docs.crewai.com/en/learn/custom-manager-agent). These pages redirected to version 1.15.50 during the original review. See [Design](DESIGN.md) for runtime/event controls and [Getting started](../../../docs/GETTING_STARTED.md) for Bedrock configuration findings.
