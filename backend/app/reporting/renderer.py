"""ReportLab rendering of a ReportSnapshot into a professional PDF."""

from __future__ import annotations

import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .charts import CHANNELS, sensor_chart, status_distribution
from .collector import ReportSnapshot

DISCLAIMER = (
    "MechPulse AI is a software-based predictive maintenance decision-support prototype. "
    "Predictions, anomaly detections and simulated readings are not certified industrial safety "
    "assessments or confirmed physical machine failures."
)

INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
LINE = colors.HexColor("#cbd5e1")
STATUS_COLORS = {
    "APPROVED": colors.HexColor("#047857"),
    "PENDING": colors.HexColor("#b45309"),
    "REJECTED": colors.HexColor("#be123c"),
    "OPEN": colors.HexColor("#be123c"),
    "ACKNOWLEDGED": colors.HexColor("#b45309"),
    "RESOLVED": colors.HexColor("#334155"),
    "CRITICAL": colors.HexColor("#be123c"),
    "WARNING": colors.HexColor("#b45309"),
    "NORMAL": colors.HexColor("#047857"),
}


class _NumberedCanvas:
    """Two-pass canvas adding 'Page X of Y' and the report id to every footer."""

    def __init__(self, *args, report_id: str, **kwargs):
        from reportlab.pdfgen.canvas import Canvas

        self._canvas = Canvas(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._report_id = report_id

    def __getattr__(self, name):
        return getattr(self._canvas, name)

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self._canvas.__dict__))
        self._canvas._startPage()

    def save(self) -> None:
        total = len(self._saved_page_states)
        for number, state in enumerate(self._saved_page_states, start=1):
            # Restore this page's canvas state, stamp the footer, then finish it.
            self._canvas.__dict__.update(state)
            width, _ = A4
            self._canvas.setFont("Helvetica", 7)
            self._canvas.setFillColor(MUTED)
            self._canvas.drawString(18 * mm, 10 * mm, f"MechPulse AI · {self._report_id}")
            self._canvas.drawRightString(width - 18 * mm, 10 * mm, f"Page {number} of {total}")
            self._canvas.showPage()
        self._canvas.save()


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", parent=base["Title"], fontSize=22, textColor=INK, alignment=0, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", parent=base["Normal"], fontSize=10, textColor=MUTED, spaceAfter=14),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontSize=14, textColor=INK, spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=11, textColor=INK, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=8.5, leading=12, textColor=INK),
        "small": ParagraphStyle("small", parent=base["Normal"], fontSize=7, leading=9.5, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontSize=7, leading=9, textColor=INK),
        "disclaimer": ParagraphStyle(
            "disclaimer",
            parent=base["Normal"],
            fontSize=7.5,
            leading=10,
            textColor=MUTED,
            borderColor=LINE,
            borderWidth=0.5,
            borderPadding=6,
            backColor=colors.HexColor("#f8fafc"),
        ),
    }


def _table(rows: list[list[str]], widths: list[float], styles, header: bool = True) -> Table:
    data = [[Paragraph(cell, styles["cell"]) for cell in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")))
    table.setStyle(TableStyle(style))
    return table


def _status_paragraph(label: str, styles) -> Paragraph:
    # Text marker plus colour: readable in grayscale.
    marker = {"APPROVED": "[APPROVED]", "PENDING": "[PENDING]", "REJECTED": "[REJECTED]"}.get(label, f"[{label}]")
    return Paragraph(f"<b>{marker}</b> {label}", styles["cell"])


def _fmt(value) -> str:
    if value is None:
        return "Not available"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _sensor_stats(readings: list[dict]) -> list[list[str]]:
    rows = [["Channel", "Unit", "Latest", "Min", "Max", "Mean", "N"]]
    units = {
        "air_temperature_k": "K", "process_temperature_k": "K", "rotational_speed_rpm": "rpm",
        "torque_nm": "Nm", "tool_wear_min": "min", "pressure_bar": "bar", "vibration_mm_s": "mm/s",
    }
    for channel, label, _ in CHANNELS:
        values = [row[channel] for row in readings]
        if not values:
            rows.append([label, units[channel], "Not available", "-", "-", "-", "0"])
            continue
        rows.append(
            [
                label, units[channel], f"{values[-1]:.2f}", f"{min(values):.2f}",
                f"{max(values):.2f}", f"{sum(values) / len(values):.2f}", str(len(values)),
            ]
        )
    return rows


def render_report(
    snapshot: ReportSnapshot,
    *,
    report_id: str,
    title: str,
    period_start: datetime,
    period_end: datetime,
    generated_at: datetime,
) -> tuple[bytes, int]:
    """Render the snapshot to PDF bytes. Returns (pdf_bytes, page_count)."""
    styles = _styles()
    buffer = io.BytesIO()
    width = A4[0] - 36 * mm
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="MechPulse AI",
        subject=f"{snapshot.report_type} maintenance report",
    )
    frame = Frame(
        doc.leftMargin,
        doc.bottomMargin,
        doc.width,
        doc.height,
        id="content",
    )
    doc.addPageTemplates([PageTemplate(id="report", frames=[frame])])
    story = []

    # -- cover / executive summary --
    story.append(Paragraph("MechPulse AI", styles["h2"]))
    story.append(Paragraph(title, styles["title"]))
    story.append(
        Paragraph(
            f"Report {report_id} · type {snapshot.report_type} · machines "
            f"{', '.join(machine['machine_id'] for machine in snapshot.machines) or 'none'}",
            styles["subtitle"],
        )
    )
    story.append(
        _table(
            [
                ["Field", "Value"],
                ["Report ID", report_id],
                ["Report type", snapshot.report_type],
                ["Reporting period", f"{period_start.isoformat()} - {period_end.isoformat()} (UTC)"],
                ["Generated at", generated_at.astimezone(timezone.utc).isoformat()],
                ["Data source", "Simulated industrial telemetry (data_source=SIMULATED, is_synthetic=true)"],
                ["Machines included", str(len(snapshot.machines))],
            ],
            [45 * mm, width - 45 * mm],
            styles,
        )
    )
    story.append(Spacer(1, 8))
    story.append(Paragraph("Executive summary", styles["h1"]))
    total_readings = sum(len(rows) for rows in snapshot.readings.values())
    total_predictions = sum(len(rows) for rows in snapshot.predictions.values())
    total_anomalies = sum(len(rows) for rows in snapshot.anomalies.values())
    pending = sum(1 for row in snapshot.recommendations if row["approval_status"] == "PENDING")
    story.append(
        Paragraph(
            f"This report covers {len(snapshot.machines)} machine(s) over the selected period and summarises "
            f"{total_readings} persisted sensor reading(s), {total_predictions} failure prediction(s), "
            f"{total_anomalies} Sentinel anomaly detection(s), {len(snapshot.alerts)} alert(s) and "
            f"{len(snapshot.recommendations)} maintenance recommendation(s) ({pending} awaiting human review). "
            "Machines without data are listed as such - missing data is never treated as healthy.",
            styles["body"],
        )
    )
    story.append(Spacer(1, 8))
    story.append(Paragraph(DISCLAIMER, styles["disclaimer"]))
    story.append(PageBreak())

    # -- machine and system overview --
    story.append(Paragraph("Machine and system overview", styles["h1"]))
    story.append(
        _table(
            [["Machine", "Equipment", "Product", "Condition", "Status"]]
            + [
                [m["machine_id"], m["equipment_type"], m["product_type"], m["operating_condition"], m["status"]]
                for m in snapshot.machines
            ],
            [24 * mm, 55 * mm, 18 * mm, 30 * mm, width - 127 * mm],
            styles,
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        _table(
            [["Machine", "Readings in period", "Predictions", "Anomalies"]]
            + [
                [
                    m["machine_id"],
                    str(len(snapshot.readings.get(m["machine_id"], []))),
                    str(len(snapshot.predictions.get(m["machine_id"], []))),
                    str(len(snapshot.anomalies.get(m["machine_id"], []))),
                ]
                for m in snapshot.machines
            ],
            [35 * mm, 40 * mm, 35 * mm, width - 110 * mm],
            styles,
        )
    )
    distribution = status_distribution(snapshot.machines)
    if distribution:
        story.append(Spacer(1, 6))
        story.append(Image(io.BytesIO(distribution), width=90 * mm, height=40 * mm))
    if snapshot.missing:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Data availability notes", styles["h2"]))
        for note in snapshot.missing:
            story.append(Paragraph(f"- {note}", styles["small"]))
    story.append(PageBreak())

    # -- sensor analysis (first machine with data, or all machines) --
    story.append(Paragraph("Sensor analysis", styles["h1"]))
    for machine in snapshot.machines:
        readings = snapshot.readings.get(machine["machine_id"], [])
        story.append(Paragraph(f"{machine['machine_id']} · {machine['equipment_type']}", styles["h2"]))
        if not readings:
            story.append(Paragraph("No sensor readings were recorded in the reporting period.", styles["small"]))
            continue
        story.append(
            Paragraph(
                f"{len(readings)} reading(s); coverage {readings[0]['timestamp']} - {readings[-1]['timestamp']} (UTC). "
                "All values are simulated.",
                styles["small"],
            )
        )
        story.append(Spacer(1, 3))
        story.append(_table(_sensor_stats(readings), [40 * mm, 12 * mm, 20 * mm, 20 * mm, 20 * mm, 20 * mm, width - 132 * mm], styles))
        for channel, label, color in CHANNELS:
            image = sensor_chart(readings, channel, label, color)
            if image is None:
                continue
            story.append(Image(io.BytesIO(image), width=width, height=width * 1.9 / 7.2))
    story.append(PageBreak())

    # -- predictive maintenance findings --
    story.append(Paragraph("Predictive maintenance findings", styles["h1"]))
    story.append(Paragraph("Failure predictions (AI4I six-feature model)", styles["h2"]))
    prediction_rows = [["Machine", "Time", "Probability", "Threshold", "Label", "Model version"]]
    for machine_id, rows in snapshot.predictions.items():
        for row in rows:
            prediction_rows.append(
                [
                    machine_id, row["recorded_at"] or "-", _fmt(row["failure_probability"]),
                    _fmt(row["decision_threshold"]), "FAILURE" if row["prediction"] else "NORMAL",
                    row["model_version"],
                ]
            )
    if len(prediction_rows) == 1:
        story.append(Paragraph("No failure predictions were recorded in the period.", styles["small"]))
    else:
        story.append(_table(prediction_rows, [20 * mm, 38 * mm, 20 * mm, 20 * mm, 18 * mm, width - 116 * mm], styles))
    story.append(Paragraph("A positive prediction is a model output, not a confirmed machine failure.", styles["small"]))

    story.append(Paragraph("Sentinel anomaly detections (Isolation Forest)", styles["h2"]))
    anomaly_rows = [["Machine", "Time", "Score", "Severity", "Status", "Affected parameters"]]
    for machine_id, rows in snapshot.anomalies.items():
        for row in rows:
            anomaly_rows.append(
                [
                    machine_id, row["recorded_at"] or "-", _fmt(row["anomaly_score"]), row["severity"],
                    row["status"], ", ".join(row["affected_parameters"]) or "-",
                ]
            )
    if len(anomaly_rows) == 1:
        story.append(Paragraph("No anomaly detections were recorded in the period.", styles["small"]))
    else:
        story.append(_table(anomaly_rows, [18 * mm, 36 * mm, 16 * mm, 18 * mm, 16 * mm, width - 104 * mm], styles))
    story.append(Paragraph("The anomaly score is a decision_function value, not a failure probability.", styles["small"]))

    if snapshot.alerts:
        story.append(Paragraph("Alerts", styles["h2"]))
        alert_rows = [["Alert", "Machine", "Time", "Severity", "Status"]]
        for row in snapshot.alerts:
            alert_rows.append([row["alert_id"], row["machine_id"], row["recorded_at"] or "-", row["severity"], row["status"]])
        story.append(_table(alert_rows, [28 * mm, 22 * mm, 38 * mm, 20 * mm, width - 108 * mm], styles))
    story.append(PageBreak())

    # -- recommendations --
    story.append(Paragraph("Maintenance recommendations", styles["h1"]))
    if not snapshot.recommendations:
        story.append(Paragraph("No maintenance recommendations exist for the selected machines.", styles["small"]))
    for row in snapshot.recommendations:
        block = [
            Paragraph(f"{row['machine_id']} · {row['title']}", styles["h2"]),
            _status_paragraph(row["status"], styles),
            _status_paragraph(row["approval_status"], styles),
            Paragraph(f"Category: {row['category']} · priority {row['priority']} · rule {row['rule_id']} v{row['rule_version']}", styles["small"]),
            Paragraph(f"<b>Detected issue:</b> {row['description']}", styles["body"]),
            Paragraph(f"<b>Proposed action:</b> {row['proposed_action']}", styles["body"]),
        ]
        evidence = row.get("evidence_snapshot") or {}
        prediction = evidence.get("failure_prediction")
        anomaly = evidence.get("anomaly")
        if prediction:
            block.append(Paragraph(f"ML evidence: p={prediction.get('failure_probability')} vs threshold {prediction.get('decision_threshold')} (model v{prediction.get('model_version')}).", styles["small"]))
        if anomaly:
            block.append(Paragraph(f"Sentinel evidence: score {anomaly.get('anomaly_score')} ({anomaly.get('score_type')}), severity {anomaly.get('severity')}.", styles["small"]))
        for document in evidence.get("documents", [])[:3]:
            page = f", p.{document['page_number']}" if document.get("page_number") else ""
            block.append(Paragraph(f"Source: {document.get('document_name')}{page} - {str(document.get('excerpt', ''))[:160]}", styles["small"]))
        if row.get("reviewer"):
            block.append(
                Paragraph(
                    f"Reviewed by {row['reviewer']} at {row['reviewed_at'] or '-'}: {row.get('review_comment') or 'no comment'}",
                    styles["small"],
                )
            )
        else:
            block.append(Paragraph("Not yet reviewed - approval requires an explicit human action.", styles["small"]))
        story.append(KeepTogether(block))
        story.append(Spacer(1, 6))
    story.append(PageBreak())

    # -- limitations and sources --
    story.append(Paragraph("Limitations and sources", styles["h1"]))
    limitations = [
        "All telemetry is simulated (data_source=SIMULATED, is_synthetic=true) unless stored otherwise.",
        "Failure probabilities come from a classifier trained on the synthetic AI4I 2020 dataset and are model outputs, not verified failures.",
        "Anomaly scores are Isolation Forest decision_function values trained on simulated NORMAL data; they are not probabilities.",
        "Recommendations are rule-based decision support; approval reflects a human reviewer's judgement, not certification.",
        "The report reflects a snapshot taken at generation time; later database changes do not alter it.",
    ]
    for item in limitations:
        story.append(Paragraph(f"- {item}", styles["small"]))
    story.append(Spacer(1, 6))
    versions = snapshot.model_versions()
    story.append(Paragraph("Model versions", styles["h2"]))
    story.append(Paragraph(", ".join(versions["models"]) if versions["models"] else "No model outputs in this report.", styles["small"]))
    story.append(Paragraph("Document sources", styles["h2"]))
    document_names = sorted(
        {
            document.get("document_name")
            for row in snapshot.recommendations
            for document in (row.get("evidence_snapshot") or {}).get("documents", [])
            if document.get("document_name")
        }
    )
    story.append(Paragraph(", ".join(document_names) if document_names else "No supporting documents cited.", styles["small"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(DISCLAIMER, styles["disclaimer"]))

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, report_id=report_id, **kwargs),
    )
    pdf_bytes = buffer.getvalue()
    page_count = _count_pages(pdf_bytes)
    return pdf_bytes, page_count


def _count_pages(pdf_bytes: bytes) -> int:
    from pypdf import PdfReader

    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)
