"""Maintenance recommendation endpoints (generation, query, human review)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.recommendation_schemas import (
    GenerateRecommendationRequest,
    GenerateRecommendationResponse,
    RecommendationCounts,
    RecommendationDetail,
    RecommendationListResponse,
    RecommendationView,
    ReviewRequest,
    UnderReviewRequest,
)
from app.core.errors import ResourceNotFoundError, ServiceUnavailableError
from app.core.security import require_api_key
from app.database.models import MaintenanceRecommendationRow
from app.maintenance.recommendation_service import RecommendationService

router = APIRouter(tags=["maintenance"], dependencies=[Depends(require_api_key)])


def _service(request: Request) -> RecommendationService:
    service = getattr(request.app.state, "recommendations", None)
    if service is None:
        raise ServiceUnavailableError("The recommendation engine is not initialised.")
    return service


def _view(row: MaintenanceRecommendationRow) -> RecommendationView:
    return RecommendationView(
        recommendation_id=row.recommendation_id,
        machine_id=row.machine_id,
        category=row.category,
        title=row.title,
        description=row.description,
        proposed_action=row.proposed_action,
        priority=row.priority,
        rule_id=row.rule_id,
        rule_version=row.rule_version,
        status=row.status,
        approval_status=row.approval_status,
        reviewer=row.reviewer,
        review_comment=row.review_comment,
        reviewed_at=row.reviewed_at,
        superseded_by=row.superseded_by,
        explanation_source=row.explanation_source,
        explanation=row.explanation,
        model_versions=row.model_versions,
        generated_at=row.generated_at,
    )


def _detail(row: MaintenanceRecommendationRow) -> RecommendationDetail:
    return RecommendationDetail(**_view(row).model_dump(), evidence_snapshot=row.evidence_snapshot)


@router.get("/maintenance/recommendations", response_model=RecommendationListResponse)
async def list_recommendations(
    request: Request,
    machine_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> RecommendationListResponse:
    rows, total = _service(request).list(
        machine_id=machine_id,
        status=status,
        approval_status=approval_status,
        limit=limit,
        offset=offset,
    )
    return RecommendationListResponse(items=[_view(row) for row in rows], total=total)


@router.get("/maintenance/recommendations/counts", response_model=RecommendationCounts)
async def recommendation_counts(request: Request) -> RecommendationCounts:
    return RecommendationCounts(**_service(request).counts())


@router.get("/maintenance/recommendations/{recommendation_id}", response_model=RecommendationDetail)
async def get_recommendation(request: Request, recommendation_id: str) -> RecommendationDetail:
    return _detail(_service(request).get(recommendation_id))


@router.get("/maintenance/recommendations/{recommendation_id}/evidence")
async def get_recommendation_evidence(request: Request, recommendation_id: str) -> JSONResponse:
    row = _service(request).get(recommendation_id)
    return JSONResponse(
        {
            "recommendation_id": row.recommendation_id,
            "evidence_fingerprint": row.evidence_fingerprint,
            "evidence_snapshot": row.evidence_snapshot,
        }
    )


@router.get("/machines/{machine_id}/recommendations", response_model=RecommendationListResponse)
async def machine_recommendations(
    request: Request,
    machine_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> RecommendationListResponse:
    service = _service(request)
    if machine_id not in service.collector.machine_ids():
        raise ResourceNotFoundError(f"Unknown machine: {machine_id}")
    rows, total = service.list(machine_id=machine_id, limit=limit, offset=offset)
    return RecommendationListResponse(items=[_view(row) for row in rows], total=total)


@router.post("/maintenance/recommendations/generate", response_model=GenerateRecommendationResponse)
async def generate_recommendation(
    request: Request, body: GenerateRecommendationRequest
) -> GenerateRecommendationResponse:
    import anyio.to_thread

    row, created = await anyio.to_thread.run_sync(
        lambda: _service(request).generate(body.machine_id, query_text=body.query_text)
    )
    return GenerateRecommendationResponse(recommendation=_view(row), created=created)


@router.post("/maintenance/recommendations/{recommendation_id}/review", response_model=RecommendationView)
async def mark_under_review(
    request: Request, recommendation_id: str, body: UnderReviewRequest
) -> RecommendationView:
    return _view(_service(request).mark_under_review(recommendation_id, body.reviewer))


@router.post("/maintenance/recommendations/{recommendation_id}/approve", response_model=RecommendationView)
async def approve_recommendation(
    request: Request, recommendation_id: str, body: ReviewRequest
) -> RecommendationView:
    row = _service(request).review(
        recommendation_id, reviewer=body.reviewer, decision="ACCEPT", comment=body.comment
    )
    return _view(row)


@router.post("/maintenance/recommendations/{recommendation_id}/reject", response_model=RecommendationView)
async def reject_recommendation(
    request: Request, recommendation_id: str, body: ReviewRequest
) -> RecommendationView:
    row = _service(request).review(
        recommendation_id, reviewer=body.reviewer, decision="REJECT", comment=body.comment
    )
    return _view(row)
