"""Report generation orchestration: validate, snapshot, render, verify, persist.

A report row is only marked COMPLETED after the PDF passes validation
(signature, size, parseable, pages > 0). The snapshot stored with the row is
the exact data the PDF was rendered from, so later database changes cannot
silently alter an already generated report.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import BadRequestError, ResourceNotFoundError
from app.database.models import GeneratedReportRow

from .collector import REPORT_TYPES, ReportDataCollector, ReportSnapshot
from .renderer import render_report

MAX_PERIOD_DAYS = 366
TITLES = {
    "MACHINE": "Machine maintenance report",
    "FLEET": "Fleet health summary",
    "RECOMMENDATIONS": "Maintenance recommendation report",
    "ALERTS": "Alert and anomaly report",
    "PREDICTIONS": "Machine prediction report",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise BadRequestValue("Timestamps must be timezone-aware (ISO-8601 with offset or Z).")
    return value.astimezone(timezone.utc)


class BadRequestValue(ValueError):
    """Raised for invalid report requests; mapped to HTTP 400."""


class ReportService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        collector: ReportDataCollector,
        reports_dir: Path,
    ) -> None:
        self.SessionLocal = session_factory
        self.collector = collector
        self.reports_dir = Path(reports_dir)

    # -- generation --------------------------------------------------------------
    def generate(
        self,
        *,
        report_type: str,
        machine_ids: list[str],
        period_start: datetime,
        period_end: datetime,
        title: str | None = None,
    ) -> GeneratedReportRow:
        if report_type not in REPORT_TYPES:
            raise BadRequestValue(f"Unsupported report type: {report_type}")
        start = _as_utc(period_start)
        end = _as_utc(period_end)
        if end < start:
            raise BadRequestValue("period_end must not be before period_start.")
        if end - start > timedelta(days=MAX_PERIOD_DAYS):
            raise BadRequestValue(f"Reporting periods are limited to {MAX_PERIOD_DAYS} days.")
        known = set(self.collector.machine_ids())
        selected = sorted(set(machine_ids)) or sorted(known)
        unknown = [machine_id for machine_id in selected if machine_id not in known]
        if unknown:
            raise BadRequestValue(f"Unknown machine IDs: {', '.join(unknown)}")
        if report_type == "MACHINE" and len(selected) != 1:
            raise BadRequestValue("A MACHINE report needs exactly one machine_id.")

        report_id = str(uuid.uuid4())
        report_title = (title or TITLES[report_type])[:200]
        now = _utcnow()
        snapshot: ReportSnapshot = self.collector.collect(report_type, selected, start, end)
        snapshot_dict = snapshot.to_dict()
        snapshot_hash = snapshot.fingerprint()

        with self.SessionLocal() as session:
            row = GeneratedReportRow(
                report_id=report_id,
                title=report_title,
                report_type=report_type,
                scope_machine_ids=selected,
                period_start=start,
                period_end=end,
                generated_at=now,
                status="GENERATING",
                snapshot=snapshot_dict,
                snapshot_hash=snapshot_hash,
                model_versions=snapshot.model_versions(),
            )
            session.add(row)
            session.commit()

        self.reports_dir.mkdir(parents=True, exist_ok=True)
        storage_identifier = f"{report_id}.pdf"
        target = self.reports_dir / storage_identifier
        try:
            pdf_bytes, page_count = render_report(
                snapshot,
                report_id=report_id,
                title=report_title,
                period_start=start,
                period_end=end,
                generated_at=now,
            )
            target.write_bytes(pdf_bytes)
            self._validate_pdf(target, expected_pages=page_count)
        except Exception as error:
            target.unlink(missing_ok=True)
            with self.SessionLocal() as session:
                row = session.get(GeneratedReportRow, report_id)
                row.status = "FAILED"
                row.error_message = str(error)[:2000]
                session.commit()
            raise

        with self.SessionLocal() as session:
            row = session.get(GeneratedReportRow, report_id)
            row.status = "COMPLETED"
            row.storage_identifier = storage_identifier
            row.file_size_bytes = target.stat().st_size
            row.page_count = page_count
            session.commit()
            session.refresh(row)
            return row

    @staticmethod
    def _validate_pdf(path: Path, *, expected_pages: int) -> None:
        if not path.is_file():
            raise ValueError("Generated PDF file is missing.")
        payload = path.read_bytes()
        if not payload:
            raise ValueError("Generated PDF file is empty.")
        if not payload.startswith(b"%PDF-"):
            raise ValueError("Generated file does not have a PDF signature.")
        from pypdf import PdfReader

        pages = len(PdfReader(path).pages)
        if pages <= 0:
            raise ValueError("Generated PDF has no pages.")
        if pages != expected_pages:
            raise ValueError(f"Generated PDF page count {pages} does not match {expected_pages}.")

    # -- queries ------------------------------------------------------------------
    def get(self, report_id: str) -> GeneratedReportRow:
        with self.SessionLocal() as session:
            row = session.get(GeneratedReportRow, report_id)
            if row is None:
                raise ResourceNotFoundError(f"Unknown report: {report_id}")
            return row

    def pdf_path(self, report_id: str) -> Path:
        row = self.get(report_id)
        if row.status != "COMPLETED" or not row.storage_identifier:
            raise ResourceNotFoundError(f"Report {report_id} has no downloadable PDF (status {row.status}).")
        path = self.reports_dir / row.storage_identifier
        if not path.is_file():
            raise ResourceNotFoundError(f"The PDF for report {report_id} is no longer available on disk.")
        return path

    def list(
        self,
        *,
        report_type: str | None = None,
        machine_id: str | None = None,
        status: str | None = None,
        period_start: datetime | None = None,
        period_end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[GeneratedReportRow], int]:
        filters = []
        if report_type:
            filters.append(GeneratedReportRow.report_type == report_type)
        if status:
            filters.append(GeneratedReportRow.status == status)
        if machine_id:
            filters.append(GeneratedReportRow.scope_machine_ids.contains(machine_id))
        if period_start is not None:
            filters.append(GeneratedReportRow.period_end >= _as_utc(period_start))
        if period_end is not None:
            filters.append(GeneratedReportRow.period_start <= _as_utc(period_end))
        with self.SessionLocal() as session:
            total = session.scalar(select(func.count()).select_from(GeneratedReportRow).where(*filters)) or 0
            rows = session.scalars(
                select(GeneratedReportRow)
                .where(*filters)
                .order_by(GeneratedReportRow.generated_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            return list(rows), total

    def counts(self) -> dict[str, int]:
        with self.SessionLocal() as session:
            rows = session.execute(
                select(GeneratedReportRow.status, func.count()).group_by(GeneratedReportRow.status)
            ).all()
        by_status = {status: count for status, count in rows}
        return {
            "total": sum(by_status.values()),
            "completed": by_status.get("COMPLETED", 0),
            "failed": by_status.get("FAILED", 0),
            "generating": by_status.get("GENERATING", 0),
        }

    def delete(self, report_id: str) -> None:
        row = self.get(report_id)
        if row.storage_identifier:
            (self.reports_dir / row.storage_identifier).unlink(missing_ok=True)
        with self.SessionLocal() as session:
            row = session.get(GeneratedReportRow, report_id)
            session.delete(row)
            session.commit()

    def file_sha256(self, report_id: str) -> str:
        return hashlib.sha256(self.pdf_path(report_id).read_bytes()).hexdigest()
