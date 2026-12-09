"""Launch Stock Picker or a Python UI script with repository-root settings."""

import os
import runpy
import sys
from pathlib import Path
import json
from datetime import date

from shared.environment import REPOSITORY_ROOT, load_environment


def prepare_crew_args(args: list[str]) -> list[str]:
    """Prepare CrewAI CLI arguments with dynamic research context."""

    args = list(args)
    inputs = {}

    # Preserve any runtime inputs supplied by the caller.
    if "--inputs" in args:
        index = args.index("--inputs")

        if index + 1 >= len(args):
            raise SystemExit("--inputs requires a JSON object.")

        try:
            inputs = json.loads(args[index + 1])
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON inputs: {exc}") from exc

        if not isinstance(inputs, dict):
            raise SystemExit("--inputs must contain a JSON object.")

        del args[index:index + 2]

    # Always use the actual execution date for research.
    inputs["current_date"] = date.today().isoformat()

    return [*args, "--inputs", json.dumps(inputs)]


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        raise SystemExit(
            "Usage: python run.py stock-picker [CLI options] | <script.py> [args] | --check-env"
        )

    load_environment()
    os.chdir(REPOSITORY_ROOT)
    target, *remaining = args
    if target == "--check-env":
        if remaining:
            raise SystemExit("--check-env does not accept arguments")
        print("Root environment loader ready; no application or crew was started.")
    elif target == "stock-picker":
        from crewai_cli.cli import crewai

        # Enrich runtime inputs before invoking the native CrewAI CLI.
        crew_args = prepare_crew_args(remaining)
        crewai(args=["run", *crew_args], prog_name="crewai")

    else:
        script = Path(target).resolve()
        if script.suffix != ".py" or not script.is_file():
            raise SystemExit("Expected stock-picker or an existing Python script.")
        sys.argv = [str(script), *remaining]
        runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
