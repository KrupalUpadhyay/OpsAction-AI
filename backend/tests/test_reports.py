from uuid import uuid4

import pytest
from pypdf import PdfReader
from io import BytesIO
from pydantic import ValidationError

from app.reports.pdf import render_report_pdf
from app.reports.schemas import ReportContract, build_revenue_report


def make_report():
    organization_id = uuid4()
    dataset_id = uuid4()
    return build_revenue_report(
        report_id=uuid4(),
        organization_id=organization_id,
        dataset_id=dataset_id,
        question="Compare net revenue",
        baseline_month="2025-09",
        baseline_revenue=1000,
        comparison_month="2025-10",
        comparison_revenue=850,
    )


def test_report_has_stable_evidence_ids_and_chart_links():
    report = make_report()
    source_ids = [source.source_id for source in report.evidence]
    assert source_ids == [
        f"dataset:{report.dataset_id}:metric:net_revenue:month:2025-09",
        f"dataset:{report.dataset_id}:metric:net_revenue:month:2025-10",
    ]
    assert report.findings[0].evidence_source_ids == source_ids
    assert [point.evidence_source_id for point in report.chart_series[0].points] == source_ids
    assert "15.00%" in report.executive_summary


def test_report_contract_rejects_missing_citations():
    payload = make_report().model_dump(mode="json")
    payload["findings"][0]["evidence_source_ids"] = ["missing-source"]
    with pytest.raises(ValidationError, match="references missing evidence"):
        ReportContract.model_validate(payload)


def test_report_contract_rejects_chart_data_that_disagrees_with_evidence():
    payload = make_report().model_dump(mode="json")
    payload["chart_series"][0]["points"][0]["y"] = 123456
    with pytest.raises(ValidationError, match="does not match its evidence source"):
        ReportContract.model_validate(payload)


def test_pdf_export_produces_a_pdf_from_validated_report():
    report = make_report()
    pdf = render_report_pdf(report)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000
    text = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)
    assert report.title in text
    assert "2025-09" in text and "2025-10" in text


@pytest.mark.parametrize("chart_type", ["line", "bar", "table"])
def test_pdf_supports_model_selected_report_sections_and_chart_types(chart_type):
    payload = make_report().model_dump(mode="json")
    payload["report_format"] = "detailed_analysis"
    payload["sections"] = [{
        "section_id": "period_notes",
        "heading": "Period notes",
        "section_type": "bullets",
        "items": ["Revenue was lower in the comparison period."],
    }]
    payload["chart_series"][0]["chart_type"] = chart_type
    report = ReportContract.model_validate(payload)
    pdf = render_report_pdf(report)
    assert pdf.startswith(b"%PDF-")
    text = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)
    assert "Period notes" in text
    assert "detailed analysis" in text.lower()
