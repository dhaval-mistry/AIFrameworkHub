"""Common data models shared by Stock Picker research tasks."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    model_validator,
)

from shared.dates import publication_date


class ResearchSource(BaseModel):
    """Represent evidence supporting a research finding."""

    title: str = Field(description="Title of the source document or article.")

    url: HttpUrl | None = Field(
        default=None,
        description="Canonical collected URL; resolved from evidence_id by Python.",
    )
    evidence_id: str | None = Field(
        default=None, description="Collected search evidence ID, for example E001."
    )

    published_date: date | None = Field(
        default=None,
        description="Publication date in the configured research timezone; date-only sources stay unchanged.",
    )

    published_timestamp: AwareDatetime | None = Field(
        default=None,
        description="Original publication timestamp with its timezone offset, when available.",
    )

    evidence: str = Field(description="Relevant evidence extracted from the source.")

    @model_validator(mode="before")
    @classmethod
    def normalize_publication(cls, value: Any) -> Any:
        """Use a supplied instant as authority, even if a generated date differs."""
        if not isinstance(value, dict):
            return value
        value = dict(value)
        if value.get("evidence_id"):
            from projects.stock_picker.runtime_context import resolve_evidence

            record = resolve_evidence(value["evidence_id"])
            if value.get("url") and str(value["url"]).rstrip("/") != record[
                "url"
            ].rstrip("/"):
                raise ValueError("Evidence ID and URL do not match.")
            value.update(
                url=record["url"],
                title=record.get("title") or value.get("title"),
                published_timestamp=record.get("publishedAt")
                if record.get("publishedAt") and len(record["publishedAt"]) > 10
                else None,
                published_date=record.get("published_date"),
            )
        timestamp = value.get("published_timestamp")
        raw_date = value.get("published_date")
        value["published_date"] = publication_date(
            timestamp if timestamp is not None else raw_date
        )
        # Preserve an instant supplied through the older date field too.
        if timestamp is None and (
            isinstance(raw_date, datetime)
            or (isinstance(raw_date, str) and len(raw_date) > 10)
        ):
            value["published_timestamp"] = raw_date
        return value


class StrictContract(BaseModel):
    """Closed wire contracts: unknown fields are never silently ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResearchParameter[T](StrictContract):
    """One fixed research fact with its status, value and cited evidence IDs.

    AVAILABLE needs a value and evidence; UNAVAILABLE/UNVERIFIED need a null
    value and a reason. Missing information is valid output, not an error.
    """

    status: Literal["AVAILABLE", "UNAVAILABLE", "UNVERIFIED"]
    value: T | None
    evidence_ids: list[str]
    reason: str | None

    @model_validator(mode="after")
    def availability(self):
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate evidence IDs.")
        if self.status == "AVAILABLE":
            if (
                self.value is None
                or isinstance(self.value, str)
                and not self.value.strip()
            ):
                raise ValueError("AVAILABLE needs a non-null meaningful value.")
            if not self.evidence_ids:
                raise ValueError("AVAILABLE needs collected evidence.")
        elif self.value is not None or not self.reason or not self.reason.strip():
            raise ValueError("UNAVAILABLE/UNVERIFIED needs null value and a reason.")
        return self
