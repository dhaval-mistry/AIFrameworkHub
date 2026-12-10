"""Validated shared search settings; no file loading or credentials here."""

import os
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WebSearchSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    default_results: int = Field(default=3, ge=1, le=25)
    max_results: int = Field(default=10, ge=1, le=25)
    max_text_chars: int = Field(default=2000, ge=1)

    @model_validator(mode="after")
    def check_result_limits(self) -> Self:
        if self.default_results > self.max_results:
            raise ValueError("Default search results cannot exceed maximum results.")
        return self

    @classmethod
    def from_environment(cls) -> Self:
        return cls.model_validate(
            {
                name: os.environ[f"WEB_SEARCH_{name.upper()}"]
                for name in cls.model_fields
                if f"WEB_SEARCH_{name.upper()}" in os.environ
            }
        )
