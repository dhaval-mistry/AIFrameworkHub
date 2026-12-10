"""Offline checks for configuration loading and launcher routing."""

import os
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

import run
from shared import environment


def test_root_file_is_independent_of_working_directory(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("HUB_TEST_SETTING=from-root\n", encoding="utf-8")
    monkeypatch.setattr(environment, "ENV_FILE", env_file)
    elsewhere = tmp_path / "project"
    elsewhere.mkdir()
    (elsewhere / ".env").write_text("HUB_TEST_SETTING=wrong-file\n", encoding="utf-8")
    monkeypatch.chdir(elsewhere)
    with patch.dict(os.environ, {}, clear=True):
        environment.load_environment()
        assert os.environ["HUB_TEST_SETTING"] == "from-root"


def test_process_precedence_preserves_external_aws_profile(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "HUB_TEST_SETTING=from-file\nAWS_PROFILE=file-profile\n", encoding="utf-8"
    )
    monkeypatch.setattr(environment, "ENV_FILE", env_file)
    with patch.dict(
        os.environ,
        {"HUB_TEST_SETTING": "from-shell", "AWS_PROFILE": "test-profile"},
        clear=True,
    ):
        environment.load_environment()
        assert os.environ["HUB_TEST_SETTING"] == "from-shell"
        assert os.environ["AWS_PROFILE"] == "test-profile"


def test_missing_file_allows_external_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr(environment, "ENV_FILE", tmp_path / "missing.env")
    with patch.dict(os.environ, {"AWS_PROFILE": "test-profile"}, clear=True):
        assert environment.load_environment() is False
        assert os.environ["AWS_PROFILE"] == "test-profile"


def test_stock_picker_routes_to_service_without_running_crew(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    fake_service = ModuleType("projects.stock_picker.services.execution")
    fake_service.execute_stock_picker = Mock()
    fake_service.execute_stock_picker.return_value.model_dump_json.return_value = (
        '{"executive_summary": "Synthetic approved report"}'
    )
    with (
        patch.dict(sys.modules, {fake_service.__name__: fake_service}),
        patch.object(run, "load_environment") as load,
    ):
        run.main(["stock-picker", "--inputs", '{"industry":"test"}'])
        load.assert_called_once_with()
        assert Path.cwd() == environment.REPOSITORY_ROOT
        fake_service.execute_stock_picker.assert_called_once_with({"industry": "test"})
        assert "Synthetic approved report" in capsys.readouterr().out


def test_python_ui_script_loads_environment_before_execution(tmp_path, monkeypatch):
    script = tmp_path / "ui.py"
    script.write_text("# execution is mocked\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run.py"])
    events = []
    with (
        patch.object(
            run, "load_environment", side_effect=lambda: events.append("environment")
        ),
        patch.object(
            run.runpy, "run_path", side_effect=lambda *a, **k: events.append("script")
        ),
    ):
        run.main([str(script), "--demo-option"])
    assert events == ["environment", "script"]
    assert sys.argv == [str(script), "--demo-option"]


def test_environment_check_does_not_import_crewai(monkeypatch, capsys):
    monkeypatch.chdir(environment.REPOSITORY_ROOT)
    with patch.object(run, "load_environment"):
        run.main(["--check-env"])
    assert "no application or crew was started" in capsys.readouterr().out
