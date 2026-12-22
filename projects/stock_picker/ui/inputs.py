"""Turn setup-form values into the exact inputs the research service accepts.

No Gradio here: this is plain Python so it can be tested on its own and reused
by any future front end. The backend's ``ResearchContext`` stays the authority
for the input rules; this module only adds the UI's stricter company limit and
friendly wording, and never invents a value the user did not give.
"""

from datetime import date

from pydantic import ValidationError

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.runtime_context import ResearchContext

# The backend accepts up to 10 companies, but the 24-call budget only covers
# small runs (Live Test #4 ran out with two). The form offers 1 or 2 for now.
MAX_UI_COMPANIES = 2
COMPANY_CHOICES = tuple(range(1, MAX_UI_COMPANIES + 1))
# The form offers only these industries. The backend accepts any industry
# name; this list keeps visitors to ones the research prompts handle well.
INDUSTRIES = (
    "Semiconductors",
    "Banking",
    "Cybersecurity",
    "Cloud Computing",
    "Healthcare",
    "Electric Vehicles",
    "Insurance",
    "Retail",
    "Energy",
    "Software & Technology",
)
DEFAULT_INDUSTRY = "Semiconductors"
RISK_CHOICES = ("Low", "Moderate", "High")
HORIZON_CHOICES = ("Short", "Medium", "Long")
DEFAULT_RISK = "Moderate"
DEFAULT_HORIZON = "Medium"

# Field names from ResearchContext mapped to messages a visitor understands.
_FIELD_MESSAGES = {
    "industry": "Choose an industry from the list.",
    "company_count": f"Companies must be a whole number from 1 to {MAX_UI_COMPANIES}.",
    "news_days": "The news window must be a whole number of days, at least 1.",
    "risk_tolerance": "Choose a risk tolerance: Low, Moderate or High.",
    "investment_horizon": "Choose an investment horizon: Short, Medium or Long.",
}


class InputError(ValueError):
    """A setup problem the visitor can fix; the message is safe to show."""


def form_defaults() -> dict:
    """Starting values for the form: counts come from settings, like the CLI."""
    settings = StockPickerSettings.from_environment()
    return {
        "industry": DEFAULT_INDUSTRY,
        "company_count": min(settings.company_count, MAX_UI_COMPANIES),
        "news_days": settings.news_days,
        "risk_tolerance": DEFAULT_RISK,
        "investment_horizon": DEFAULT_HORIZON,
    }


def _whole_number(value, field: str) -> int:
    """Accept 2 or 2.0, but reject 2.5 instead of silently rounding it.

    Gradio number fields return floats, while ResearchContext requires strict
    integers, so a whole float is converted and anything else is refused.
    """
    if isinstance(value, bool) or value is None:
        raise InputError(_FIELD_MESSAGES[field])
    if isinstance(value, float):
        if not value.is_integer():
            raise InputError(_FIELD_MESSAGES[field])
        return int(value)
    if isinstance(value, int):
        return value
    raise InputError(_FIELD_MESSAGES[field])


def prepare_inputs(
    industry, company_count, news_days, risk_tolerance, investment_horizon
) -> dict:
    """Return the service inputs, or raise InputError with one clear message.

    ``current_date`` is never returned: the service always sets the research
    date itself. A placeholder date is used only to run the shared validation.
    """
    if industry not in INDUSTRIES:
        raise InputError(_FIELD_MESSAGES["industry"])
    count = _whole_number(company_count, "company_count")
    if not 1 <= count <= MAX_UI_COMPANIES:
        raise InputError(_FIELD_MESSAGES["company_count"])
    inputs = {
        "industry": industry,
        "company_count": count,
        "news_days": _whole_number(news_days, "news_days"),
        "risk_tolerance": risk_tolerance,
        "investment_horizon": investment_horizon,
    }
    try:
        ResearchContext.model_validate({**inputs, "current_date": date.today()})
    except ValidationError as exc:
        field = str(exc.errors(include_input=False)[0]["loc"][0])
        raise InputError(
            _FIELD_MESSAGES.get(field, "Check the inputs and try again.")
        ) from None
    return inputs
