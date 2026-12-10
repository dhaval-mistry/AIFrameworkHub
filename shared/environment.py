"""Load repository settings before importing application or CrewAI code."""

from pathlib import Path

from dotenv import load_dotenv

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPOSITORY_ROOT / ".env"


def load_environment() -> bool:
    """Load root defaults without overriding deployment/process variables.

    Explicit process variables win over the local file, including AWS
    profile/session and runtime-role settings.
    A missing file is valid for environments configured entirely externally.
    """
    return load_dotenv(ENV_FILE, override=False)
