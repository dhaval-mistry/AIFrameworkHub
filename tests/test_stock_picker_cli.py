"""CLI boundary failures stay offline and do not expose supplied values."""

from unittest.mock import patch

import pytest
from pydantic import ValidationError

import run
from projects.stock_picker.runtime_context import ResearchContext


def test_cli_rejects_bad_arguments_and_reports_service_failures():
    with patch(
        "projects.stock_picker.services.execution.execute_stock_picker"
    ) as execute:
        for args in (
            ["--inputs", "{"],
            ["--inputs", "[]"],
            ["--inputs"],
            ["--unknown"],
        ):
            with pytest.raises(SystemExit):
                run.run_stock_picker(args)
        execute.assert_not_called()
        try:
            ResearchContext.model_validate({"industry": "private-input-value"})
        except ValidationError as exc:
            execute.side_effect = exc
        with pytest.raises(
            SystemExit, match="validation failed.*current_date"
        ) as error:
            run.run_stock_picker(["--inputs", '{"industry":"Technology"}'])
        assert "private-input-value" not in str(error.value)
        execute.side_effect = RuntimeError("private-provider-secret")
        with pytest.raises(SystemExit, match="no approved report") as error:
            run.run_stock_picker([])
        assert "private-provider-secret" not in str(error.value)
