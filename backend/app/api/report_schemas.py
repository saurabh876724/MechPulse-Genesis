"""Request/response schemas for the report endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr


class GenerateReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: Literal["MACHINE", "FLEET", "RECOMMENDATIONS", "ALERTS", "PREDICTIONS"]
    machine_ids: list[StrictStr] = Field(default_factory=list, max_length=64)
    period_start: datetime
    period_end: datetime
    title: StrictStr | None = Field(default=None, max_length=200)


class ReportView(BaseModel):
    report_id: StrictStr
    title: StrictStr
    report_type: StrictStr
    scope_machine_ids: list[StrictStr]
    period_start: datetime
    period_end: datetime
    generated_at: datetime
    status: StrictStr
    file_size_bytes: StrictInt | None
    page_count: StrictInt | None
    snapshot_hash: StrictStr
    model_versions: dict
    error_message: StrictStr | None


class ReportListResponse(BaseModel):
    items: list[ReportView]
    total: StrictInt


class ReportCounts(BaseModel):
    total: StrictInt
    completed: StrictInt
    failed: StrictInt
    generating: StrictInt
