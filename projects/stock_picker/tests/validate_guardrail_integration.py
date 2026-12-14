"""Validate the six actual registered contract guards, with no model/provider calls."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()
from contract_fixtures import seed_contracts
from crewai.project.crew_loader import load_crew
from crewai.tasks.task_output import TaskOutput
from test_hybrid_scoring import create_research
from test_ranking_report_guardrails import narrative, output

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.runtime_context import (
    get_validated_result,
    publish_task_result,
    research_execution_scope,
)

with research_execution_scope():
    crew, _ = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
    configure_crew(crew, StockPickerSettings.from_environment())
    judgments = seed_contracts(create_research())
    tasks = {t.name: t for t in crew.tasks}
    for name in (
        "find_trending_companies",
        "research_financials",
        "analyze_market",
        "evaluate_risks",
    ):
        snapshot = get_validated_result(name)
        # Discovery replacement invalidates all dependents; seed each stage again.
        if name == "find_trending_companies":
            seed_contracts(create_research())
            snapshot = get_validated_result(name)
        success, result = tasks[name].guardrail(output(snapshot))
        assert success, str(result)
        if name == "find_trending_companies":
            judgments = seed_contracts(create_research())
        assert not tasks[name].guardrail(
            TaskOutput(
                description="Invalid fixture", agent="offline", raw="invalid JSON"
            )
        )[0]
    success, result = tasks["rank_companies"].guardrail(
        output(
            RankingAnalysis(companies=judgments, analysis="Offline supported analysis")
        )
    )
    assert success, str(result)
    publish_task_result("rank_companies", result.pydantic)
    success, result = tasks["generate_final_report"].guardrail(output(narrative()))
    assert success, str(result)
    assert result.pydantic is not None
    publish_task_result("generate_final_report", result.pydantic)
    saved = get_validated_result("generate_final_report").model_dump()
    malicious = narrative().model_dump()
    malicious["weighted_score"] = 0
    import json

    assert not tasks["generate_final_report"].guardrail(
        TaskOutput(description="Override", agent="offline", raw=json.dumps(malicious))
    )[0]
    assert get_validated_result("generate_final_report").model_dump() == saved
print(
    "All six registered contract guardrails, numerical authority, and rejected-output preservation: PASSED"
)
