"""Request/response schemas for maintenance recommendation endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr


class GenerateRecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: StrictStr = Field(min_length=1)
    query_text: StrictStr | None = Field(default=None, max_length=1000)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer: StrictStr = Field(min_length=1, max_length=120)
    decision: Literal["ACCEPT", "REJECT"]
    comment: StrictStr | None = Field(default=None, max_length=4000)


class UnderReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer: StrictStr = Field(min_length=1, max_length=120)


class RecommendationView(BaseModel):
    recommendation_id: StrictStr
    machine_id: StrictStr
    category: StrictStr
    title: StrictStr
    description: StrictStr
    proposed_action: StrictStr
    priority: StrictStr
    rule_id: StrictStr
    rule_version: StrictStr
    status: StrictStr
    approval_status: StrictStr
    reviewer: StrictStr | None
    review_comment: StrictStr | None
    reviewed_at: datetime | None
    superseded_by: StrictStr | None
    explanation_source: StrictStr
    explanation: StrictStr | None
    model_versions: dict
    generated_at: datetime


class RecommendationDetail(RecommendationView):
    evidence_snapshot: dict


class RecommendationListResponse(BaseModel):
    items: list[RecommendationView]
    total: StrictInt


class RecommendationCounts(BaseModel):
    total: StrictInt
    pending_review: StrictInt
    approved: StrictInt
    rejected: StrictInt
    expired_or_superseded: StrictInt


class GenerateRecommendationResponse(BaseModel):
    recommendation: RecommendationView
    created: bool
