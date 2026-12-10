"""PDF report endpoints: generate, list, inspect, download, delete."""

from __future__ import annotations

import anyio.to_thread
from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.report_schemas import (
    GenerateReportRequest,
    ReportCounts,
    ReportListResponse,
    ReportView,
)
from app.core.errors import BadRequestError, ResourceNotFoundError, ServiceUnavailableError
from app.core.security import require_api_key
from app.database.models import GeneratedReportRow
from app.reporting.report_service import BadRequestValue, ReportService

router = APIRouter(prefix="/reports", tags=["reports"], dependencies=[Depends(require_api_key)])


def _service(request: Request) -> ReportService:
    service = getattr(request.app.state, "reports", None)
    if service is None:
        raise ServiceUnavailableError("The reporting service is not initialised.")
    return service


def _view(row: GeneratedReportRow) -> ReportView:
    return ReportView(
        report_id=row.report_id,
        title=row.title,
        report_type=row.report_type,
        scope_machine_ids=list(row.scope_machine_ids),
        period_start=row.period_start,
        period_end=row.period_end,
        generated_at=row.generated_at,
        status=row.status,
        file_size_bytes=row.file_size_bytes,
        page_count=row.page_count,
        snapshot_hash=row.snapshot_hash,
        model_versions=row.model_versions,
        error_message=row.error_message,
    )


@router.post("/generate", response_model=ReportView, status_code=201)
async def generate_report(request: Request, body: GenerateReportRequest) -> ReportView:
    service = _service(request)
    try:
        row = await anyio.to_thread.run_sync(
            lambda: service.generate(
                report_type=body.report_type,
                machine_ids=body.machine_ids,
                period_start=body.period_start,
                period_end=body.period_end,
                title=body.title,
            )
        )
    except BadRequestValue as error:
        raise BadRequestError(str(error)) from error
    return _view(row)


@router.get("", response_model=ReportListResponse)
async def list_reports(
    request: Request,
    report_type: str | None = Query(default=None),
    machine_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ReportListResponse:
    rows, total = _service(request).list(
        report_type=report_type, machine_id=machine_id, status=status, limit=limit, offset=offset
    )
    return ReportListResponse(items=[_view(row) for row in rows], total=total)


@router.get("/counts", response_model=ReportCounts)
async def report_counts(request: Request) -> ReportCounts:
    return ReportCounts(**_service(request).counts())


@router.get("/{report_id}", response_model=ReportView)
async def get_report(request: Request, report_id: str) -> ReportView:
    return _view(_service(request).get(report_id))


@router.get("/{report_id}/download")
async def download_report(request: Request, report_id: str) -> Response:
    service = _service(request)
    path = service.pdf_path(report_id)
    return Response(
        content=path.read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="mechpulse-report-{report_id}.pdf"'},
    )


@router.delete("/{report_id}", status_code=204, response_class=Response)
async def delete_report(request: Request, report_id: str) -> Response:
    try:
        _service(request).delete(report_id)
    except ResourceNotFoundError:
        raise
    return Response(status_code=204)
