
"""Common data models shared by Stock Picker research tasks."""

from datetime import date

from pydantic import BaseModel, Field, HttpUrl


class ResearchSource(BaseModel):
    """Represent evidence supporting a research finding."""

    title: str = Field(
        description="Title of the source document or article."
    )

    url: HttpUrl = Field(
        description="URL of the original source."
    )

    published_date: date | None = Field(
        default=None,
        description="Publication date, if available."
    )

    evidence: str = Field(
        description="Relevant evidence extracted from the source."
    )
