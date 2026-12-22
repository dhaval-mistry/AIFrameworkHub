"""Launch Stock Picker or a Python UI script with repository-root settings."""

import argparse
import json
import os
import runpy
import sys
from pathlib import Path

from shared.environment import REPOSITORY_ROOT, load_environment


def run_stock_picker(args: list[str]) -> None:
    """Parse transport arguments; leave research validation to the service."""
    parser = argparse.ArgumentParser(
        prog="python run.py stock-picker", allow_abbrev=False
    )
    parser.add_argument(
        "--inputs", default="{}", help="Research inputs as a JSON object"
    )
    options = parser.parse_args(args)
    try:
        inputs = json.loads(options.inputs)
    except json.JSONDecodeError as exc:
        raise SystemExit("Invalid JSON: --inputs requires a JSON object.") from exc
    if not isinstance(inputs, dict):
        raise SystemExit("--inputs must contain a JSON object.")

    from pydantic import ValidationError

    from projects.stock_picker.services.execution import execute_stock_picker
    from shared.providers.aws.auth import AWSAuthenticationError

    try:
        report = execute_stock_picker(inputs)
    except AWSAuthenticationError as exc:
        raise SystemExit(str(exc)) from exc
    except ValidationError as exc:
        # Do not echo user values or provider configuration in error messages.
        issues = "; ".join(
            f"{'.'.join(map(str, error['loc']))}: {error['msg']}"
            for error in exc.errors(include_input=False)
        )
        raise SystemExit(f"Stock Picker validation failed: {issues}") from exc
    except Exception as exc:
        raise SystemExit(
            f"Stock Picker execution failed ({type(exc).__name__}); "
            "no approved report was returned. Check configuration and retry."
        ) from exc
    print(
        "Stock Picker: no companies approved"
        if getattr(report, "status", None) == "no_companies_found"
        else "Python factual report; AI-generated expert commentary unavailable"
        if getattr(report, "report_mode", None) == "factual_fallback"
        else "Guardrail-approved Stock Picker report"
    )
    print(report.model_dump_json(indent=2))


def main(argv: list[str] | None = None) -> None:
    # Set encoding inside Python too: shell redirection alone cannot fix text
    # that Python already encoded with a legacy Windows code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        raise SystemExit(
            "Usage: python run.py stock-picker [--inputs JSON] | wayhall"
            " | <script.py> [args] | --check-env"
        )

    load_environment()
    os.chdir(REPOSITORY_ROOT)
    target, *remaining = args
    if target == "--check-env":
        if remaining:
            raise SystemExit("--check-env does not accept arguments")
        print("Root environment loader ready; no application or crew was started.")
    elif target == "stock-picker":
        run_stock_picker(remaining)
    elif target == "wayhall":
        if remaining:
            raise SystemExit("wayhall does not accept arguments")
        # Imported here so the CLI never loads Gradio.
        from portal.app import main as launch_portal

        launch_portal()
    else:
        script = Path(target).resolve()
        if script.suffix != ".py" or not script.is_file():
            raise SystemExit(
                "Expected stock-picker, wayhall or an existing Python script."
            )
        sys.argv = [str(script), *remaining]
        runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
