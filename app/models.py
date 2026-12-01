from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field


class FetchStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"


class GoldRate(BaseModel):
    source: str
    purity: str
    rate_per_gram: Decimal = Field(gt=0)
    currency: str = "INR"
    city: str | None = None
    state: str | None = None
    captured_at: datetime
    source_url: str
    note: str | None = None


class SourceResult(BaseModel):
    source: str
    status: FetchStatus
    rates: list[GoldRate] = Field(default_factory=list)
    error: str | None = None
    source_url: str | None = None


class RateReport(BaseModel):
    generated_at: datetime
    timezone: str
    results: list[SourceResult]

    @property
    def successful_rates(self) -> list[GoldRate]:
        return [rate for result in self.results for rate in result.rates]

