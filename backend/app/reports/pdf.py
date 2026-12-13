"""Safe PDF rendering for validated report contracts."""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, String
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.reports.schemas import ReportContract


def _chart_drawing(series) -> Drawing:
    values = [point.y for point in series.points]
    lower = min(0.0, min(values))
    upper = max(1.0, max(values))
    padding = max((upper - lower) * 0.12, 1.0)

    drawing = Drawing(470, 210)
    if series.chart_type == "line":
        x0, y0, width, height = 48, 38, 390, 145
        drawing.add(Line(x0, y0, x0 + width, y0, strokeColor=colors.HexColor("#B8C5D1")))
        positions = [
            (x0 + (index * width / max(1, len(values) - 1)), y0 + ((value - (lower - padding if lower < 0 else 0)) / ((upper + padding) - (lower - padding if lower < 0 else 0))) * height)
            for index, value in enumerate(values)
        ]
        drawing.add(PolyLine([coordinate for point in positions for coordinate in point], strokeColor=colors.HexColor("#237A78"), strokeWidth=2))
        for point, (x, y) in zip(series.points, positions):
            drawing.add(Circle(x, y, 3, fillColor=colors.HexColor("#237A78"), strokeColor=colors.HexColor("#237A78")))
            drawing.add(String(x, y0 - 13, str(point.x)[:18], fontSize=8, textAnchor="middle", fillColor=colors.HexColor("#536278")))
        return drawing
    chart = VerticalBarChart()
    chart.x = 48
    chart.y = 38
    chart.width = 390
    chart.height = 145
    chart.data = [values]
    chart.categoryAxis.categoryNames = [point.x for point in series.points]
    chart.categoryAxis.labels.boxAnchor = "n"
    chart.categoryAxis.labels.dy = -2
    chart.categoryAxis.labels.fontSize = 8
    chart.valueAxis.valueMin = lower - padding if lower < 0 else 0
    chart.valueAxis.valueMax = upper + padding
    chart.valueAxis.valueStep = max((chart.valueAxis.valueMax - chart.valueAxis.valueMin) / 5, 1)
    chart.valueAxis.labels.fontSize = 8
    chart.valueAxis.labelTextFormat = "$%0.0f"
    chart.bars[0].fillColor = colors.HexColor("#237A78")
    chart.bars[0].strokeColor = colors.HexColor("#17324D")
    chart.barSpacing = 12
    chart.groupSpacing = 28
    drawing.add(chart)
    return drawing


def render_report_pdf(report: ReportContract) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=report.title,
        author="OpsAction AI",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OpsTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#17324D")
    )
    body = styles["BodyText"]
    story = [
        Paragraph(escape(report.title), title_style),
        Paragraph(f"Report format: {escape(report.report_format.replace('_', ' '))}", styles["Italic"]),
        Spacer(1, 10),
        Paragraph("Executive summary", styles["Heading2"]),
        Paragraph(escape(report.executive_summary), body),
        Spacer(1, 8),
        Paragraph("Question", styles["Heading2"]),
        Paragraph(escape(report.question), body),
        Spacer(1, 8),
    ]
    for section in report.sections:
        story.append(Paragraph(escape(section.heading), styles["Heading2"]))
        if section.section_type == "bullets":
            story.extend(Paragraph(f"• {escape(item)}", body) for item in section.items)
        elif section.section_type == "table" and section.columns:
            table_rows = [[escape(column) for column in section.columns]]
            table_rows.extend([[escape(cell) for cell in row] for row in section.rows])
            section_table = Table(table_rows, repeatRows=1)
            section_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B8C5D1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]))
            story.append(section_table)
        else:
            story.append(Paragraph(escape(section.content), body))
        story.append(Spacer(1, 6))
    story.extend([
        Spacer(1, 8),
        Paragraph("Findings", styles["Heading2"]),
    ])
    for finding in report.findings:
        refs = ", ".join(finding.evidence_source_ids) or "No evidence linked"
        story.append(
            Paragraph(
                f"<b>{escape(finding.label.title())}:</b> {escape(finding.statement)}<br/>"
                f"<font size='8'>Evidence: {escape(refs)}</font>",
                body,
            )
        )
        story.append(Spacer(1, 5))

    for series in report.chart_series:
        story.extend([Spacer(1, 6), Paragraph(escape(series.label), styles["Heading2"])])
        if series.chart_type != "table":
            story.append(_chart_drawing(series))
        rows = [["Label", "Value", "Evidence source"]]
        rows.extend([
            [point.x, f"{point.y:,.2f} {series.unit}".strip(), point.evidence_source_id]
            for point in series.points
        ])
        table = Table(rows, colWidths=[1.0 * inch, 1.2 * inch, 4.9 * inch], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B8C5D1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("WORDWRAP", (2, 1), (2, -1), "CJK"),
        ]))
        story.append(table)

    story.extend([
        Spacer(1, 10),
        Paragraph("Evidence used", styles["Heading2"]),
    ])
    evidence_rows = [["Source", "Period / detail", "Value / excerpt"]]
    evidence_rows.extend([
        [
            (source.metric or source.source_name or source.source_type).replace("_", " ").title(),
            source.period or source.source_name or "—",
            (f"{source.value:,.2f} {source.unit}" if source.value is not None else str(source.details)[:500]),
        ]
        for source in report.evidence
    ])
    evidence_table = Table(evidence_rows, colWidths=[2.3 * inch, 1.3 * inch, 3.5 * inch], repeatRows=1)
    evidence_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B8C5D1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story.append(evidence_table)

    if report.next_steps:
        story.extend([
            Spacer(1, 10),
            Paragraph("Recommended next checks", styles["Heading2"]),
        ])
        story.extend(
            Paragraph(f"• {escape(step)}", body) for step in report.next_steps
        )

    story.extend([
        Spacer(1, 10),
        Paragraph("Methodology", styles["Heading2"]),
        Paragraph(escape(report.methodology), body),
    ])
    if report.limitations:
        story.append(Paragraph("Limitations", styles["Heading2"]))
        story.extend(Paragraph(f"• {escape(item)}", body) for item in report.limitations)
    story.append(Spacer(1, 10))
    story.append(Paragraph(f"Report ID: {report.report_id}", styles["Code"]))
    story.append(Paragraph(f"Dataset ID: {report.dataset_id}", styles["Code"]))
    document.build(story)
    return output.getvalue()
