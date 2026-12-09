"""Load repository settings before importing application or CrewAI code."""

from pathlib import Path

from dotenv import load_dotenv

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPOSITORY_ROOT / ".env"


def load_environment() -> bool:
    """Load only the root .env, matching CrewAI JSON CLI file precedence.

    The file overrides matching process variables. Variables not in the file
    remain available, including AWS profile/session and runtime-role settings.
    A missing file is valid for environments configured entirely externally.
    """
    return load_dotenv(ENV_FILE, override=True)
