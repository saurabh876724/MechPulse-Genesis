"""Task 13: PDF maintenance reporting - unit and integration tests.

Uses the isolated DATABASE_URL_TEST database (SAVEPOINT rollback per test)
and a temporary report directory. No test touches the development database.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest
from pypdf import PdfReader

from app.database.models import GeneratedReportRow, Machine, SensorReadingRow
from app.reporting.charts import sensor_chart, status_distribution
from app.reporting.collector import ReportDataCollector, ReportSnapshot
from app.reporting.renderer import render_report
from app.reporting.report_service import BadRequestValue, ReportService
from app.simulator.registry import create_default_registry

NOW = datetime.now(timezone.utc)
START = NOW - timedelta(days=7)


def _machines():
    return create_default_registry(seed=42).list_machines()


def _seed(db_session) -> None:
    for machine in _machines():
        if db_session.get(Machine, machine.machine_id) is None:
            db_session.add(
                Machine(
                    machine_id=machine.machine_id,
                    equipment_type=machine.equipment_type,
                    product_type=machine.product_type,
                    operating_condition="NORMAL",
                    status="RUNNING",
                )
            )
    db_session.flush()
    for index in range(6):
        db_session.add(
            SensorReadingRow(
                machine_id="MCH-001",
                recorded_at=NOW - timedelta(minutes=index),
                sequence_number=6 - index,
                operating_condition="NORMAL",
                air_temperature_k=298.0 + index,
                process_temperature_k=308.0,
                rotational_speed_rpm=1500.0,
                torque_nm=40.0,
                tool_wear_min=10.0 + index,
                pressure_bar=5.0,
                vibration_mm_s=2.0,
                data_source="SIMULATED",
                is_synthetic=True,
                simulator_version="1.0.0",
            )
        )
    db_session.flush()


@pytest.fixture()
def services(database_manager, db_session, tmp_path):
    from contextlib import contextmanager

    from app.database.repository import DatabaseTelemetryRepository

    _seed(db_session)

    @contextmanager
    def _session():
        yield db_session

    telemetry = DatabaseTelemetryRepository(database_manager.session_factory)
    telemetry.SessionLocal = _session
    collector = ReportDataCollector(telemetry, _machines())
    service = ReportService(_session, collector, tmp_path / "reports")
    return service, collector, tmp_path


# -- validation -----------------------------------------------------------------
def test_unknown_machine_is_rejected(services):
    service, _, _ = services
    with pytest.raises(BadRequestValue, match="Unknown machine"):
        service.generate(report_type="MACHINE", machine_ids=["MCH-999"], period_start=START, period_end=NOW)


def test_invalid_date_range_is_rejected(services):
    service, _, _ = services
    with pytest.raises(BadRequestValue, match="before period_start"):
        service.generate(report_type="FLEET", machine_ids=[], period_start=NOW, period_end=START)


def test_naive_datetime_is_rejected(services):
    service, _, _ = services
    with pytest.raises(BadRequestValue, match="timezone-aware"):
        service.generate(
            report_type="FLEET",
            machine_ids=[],
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 2),
        )


def test_machine_report_requires_exactly_one_machine(services):
    service, _, _ = services
    with pytest.raises(BadRequestValue, match="exactly one"):
        service.generate(report_type="MACHINE", machine_ids=[], period_start=START, period_end=NOW)


# -- collection and snapshot ---------------------------------------------------------
def test_collection_filters_by_period_and_records_missing(services):
    _, collector, _ = services
    snapshot = collector.collect("MACHINE", ["MCH-001"], START, NOW)
    assert len(snapshot.readings["MCH-001"]) == 6
    narrow = collector.collect("MACHINE", ["MCH-001"], START, NOW - timedelta(days=6, hours=23))
    assert narrow.readings["MCH-001"] == []
    assert any("no sensor readings" in note for note in narrow.missing)
    empty_machine = collector.collect("MACHINE", ["MCH-003"], START, NOW)
    assert any("MCH-003" in note for note in empty_machine.missing)


def test_snapshot_fingerprint_is_stable_and_sensitive():
    first = ReportSnapshot(report_type="FLEET")
    second = ReportSnapshot(report_type="FLEET")
    assert first.fingerprint() == second.fingerprint()
    second.missing.append("changed")
    assert first.fingerprint() != second.fingerprint()


# -- charts ---------------------------------------------------------------------------
def test_charts_skip_insufficient_data():
    assert sensor_chart([], "torque_nm", "Torque", "#000") is None
    assert sensor_chart([{"timestamp": "2026-01-01T00:00:00Z", "torque_nm": 1.0}], "torque_nm", "Torque", "#000") is None
    rows = [
        {"timestamp": f"2026-01-01T00:00:0{i}Z", "torque_nm": float(i)} for i in range(4)
    ]
    image = sensor_chart(rows, "torque_nm", "Torque (Nm)", "#059669")
    assert image is not None and image.startswith(b"\x89PNG")
    assert status_distribution([]) is None


# -- rendering ----------------------------------------------------------------------------
def test_rendered_pdf_is_valid_with_metadata_and_footer():
    snapshot = ReportSnapshot(report_type="MACHINE")
    snapshot.machines.append(
        {"machine_id": "MCH-001", "equipment_type": "Industrial Motor", "product_type": "M", "operating_condition": "NORMAL", "status": "RUNNING"}
    )
    snapshot.missing.append("MCH-001: no sensor readings in the reporting period")
    pdf, pages = render_report(
        snapshot, report_id="RPT-UNIT", title="Unit Test Report", period_start=START, period_end=NOW, generated_at=NOW
    )
    assert pdf.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf))
    assert pages == len(reader.pages) > 0
    assert reader.metadata.title == "Unit Test Report"
    first_page = reader.pages[0].extract_text() or ""
    last_page = reader.pages[-1].extract_text() or ""
    assert "MechPulse AI" in first_page
    assert "decision-support prototype" in first_page  # disclaimer on the cover
    assert f"Page {pages} of {pages}" in last_page
    assert "RPT-UNIT" in last_page


# -- persistence and API behavior ------------------------------------------------------------
def test_generate_persists_completed_report(services):
    service, _, tmp_path = services
    row = service.generate(report_type="MACHINE", machine_ids=["MCH-001"], period_start=START, period_end=NOW)
    assert row.status == "COMPLETED"
    assert row.file_size_bytes > 0
    assert row.page_count > 0
    assert row.snapshot["readings"]["MCH-001"]
    assert len(row.snapshot_hash) == 64
    path = service.pdf_path(row.report_id)
    assert path.is_file() and path.name == f"{row.report_id}.pdf"
    assert service.get(row.report_id).report_id == row.report_id
    items, total = service.list(report_type="MACHINE", machine_id="MCH-001")
    assert total == 1 and items[0].report_id == row.report_id
    counts = service.counts()
    assert counts["completed"] >= 1


def test_fleet_recommendation_and_alert_reports(services):
    service, _, _ = services
    for report_type in ("FLEET", "RECOMMENDATIONS", "ALERTS", "PREDICTIONS"):
        row = service.generate(report_type=report_type, machine_ids=[], period_start=START, period_end=NOW)
        assert row.status == "COMPLETED", report_type
        assert len(row.scope_machine_ids) == 5


def test_failed_generation_is_recorded_and_no_file_left(services, monkeypatch):
    service, _, tmp_path = services

    def _boom(*args, **kwargs):
        raise RuntimeError("renderer exploded")

    monkeypatch.setattr("app.reporting.report_service.render_report", _boom)
    with pytest.raises(RuntimeError):
        service.generate(report_type="MACHINE", machine_ids=["MCH-001"], period_start=START, period_end=NOW)
    with service.SessionLocal() as session:
        failed = session.query(GeneratedReportRow).filter(GeneratedReportRow.status == "FAILED").all()
        assert len(failed) == 1
        assert "renderer exploded" in failed[0].error_message
    assert not list((tmp_path / "reports").glob("*.pdf"))


def test_unavailable_report_file_is_not_downloadable(services):
    from app.core.errors import ResourceNotFoundError

    service, _, _ = services
    row = service.generate(report_type="MACHINE", machine_ids=["MCH-001"], period_start=START, period_end=NOW)
    (service.reports_dir / f"{row.report_id}.pdf").unlink()
    with pytest.raises(ResourceNotFoundError, match="no longer available"):
        service.pdf_path(row.report_id)
    with pytest.raises(ResourceNotFoundError):
        service.pdf_path("missing-id")


def test_delete_removes_row_and_file(services):
    from app.core.errors import ResourceNotFoundError

    service, _, _ = services
    row = service.generate(report_type="MACHINE", machine_ids=["MCH-001"], period_start=START, period_end=NOW)
    path = service.pdf_path(row.report_id)
    service.delete(row.report_id)
    assert not path.exists()
    with pytest.raises(ResourceNotFoundError):
        service.get(row.report_id)
