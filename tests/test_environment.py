"""Offline checks for configuration loading and launcher routing."""

import json
import os
import sys
from datetime import date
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


def test_file_precedence_preserves_external_aws_profile(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("HUB_TEST_SETTING=from-file\n", encoding="utf-8")
    monkeypatch.setattr(environment, "ENV_FILE", env_file)
    with patch.dict(
        os.environ,
        {"HUB_TEST_SETTING": "from-shell", "AWS_PROFILE": "test-profile"},
        clear=True,
    ):
        environment.load_environment()
        assert os.environ["HUB_TEST_SETTING"] == "from-file"
        assert os.environ["AWS_PROFILE"] == "test-profile"


def test_missing_file_allows_external_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr(environment, "ENV_FILE", tmp_path / "missing.env")
    with patch.dict(os.environ, {"AWS_PROFILE": "test-profile"}, clear=True):
        assert environment.load_environment() is False
        assert os.environ["AWS_PROFILE"] == "test-profile"


def test_stock_picker_routes_to_root_cli_without_running_crew(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake_cli = ModuleType("crewai_cli.cli")
    fake_cli.crewai = Mock()
    with (
        patch.dict(sys.modules, {"crewai_cli.cli": fake_cli}),
        patch.object(run, "load_environment") as load,
    ):
        run.main(["stock-picker", "--inputs", '{"industry":"test"}'])
        load.assert_called_once_with()
        assert Path.cwd() == environment.REPOSITORY_ROOT
        fake_cli.crewai.assert_called_once()
        invocation = fake_cli.crewai.call_args.kwargs
        assert invocation["prog_name"] == "crewai"
        assert invocation["args"][:2] == ["run", "--inputs"]
        assert len(invocation["args"]) == 3
        assert json.loads(invocation["args"][2]) == {
            "industry": "test",
            "current_date": date.today().isoformat(),
        }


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
