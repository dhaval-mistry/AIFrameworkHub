"""The research workflow as the UI shows it: one entry per real CrewAI task.

The setup screen uses it for the "How it works" strip; the progress screen
will reuse the same names, icons and colours, matched by ``task_name``.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    task_name: str  # The CrewAI task this step stands for.
    label: str
    agent: str
    color: str
    icon: str  # 24x24 SVG path.


DISCOVERY = Step(
    "find_trending_companies",
    "Confirm ticker",
    "Discovery agent",
    "#2563EB",
    "M10.5 18a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15M16 16l5 5",
)
FINANCES = Step(
    "research_financials",
    "Finances",
    "Financial researcher",
    "#0F766E",
    "M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
)
MARKET = Step(
    "analyze_market",
    "Market",
    "Market analyst",
    "#7C3AED",
    "M3 17l6-6 4 4 8-8M14 7h7v7",
)
RISKS = Step(
    "evaluate_risks",
    "Risks",
    "Risk analyst",
    "#EA580C",
    "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
)
RANKING = Step(
    "rank_companies",
    "Score and rank",
    "Python scoring and analyst",
    "#4F46E5",
    "M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z",
)
REPORT = Step(
    "generate_final_report",
    "Write report",
    "Report writer",
    "#0284C7",
    "M6 2h8l5 5v15H6zM14 2v5h5M9 13h7M9 17h5",
)

# Columns in order; the middle column runs at the same time.
COLUMNS = ((DISCOVERY,), (FINANCES, MARKET, RISKS), (RANKING,), (REPORT,))
STEPS = tuple(step for column in COLUMNS for step in column)
