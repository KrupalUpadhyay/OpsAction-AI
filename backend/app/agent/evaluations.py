"""Deterministic quality checks for evidence-linked reports."""

from typing import Any


def evaluate_report_evidence(report: dict[str, Any] | None) -> dict[str, float | bool]:
    if not report:
        return {"evidence_coverage": 0.0, "citations_valid": False}

    evidence_ids = {
        source.get("source_id")
        for source in report.get("evidence", [])
        if isinstance(source, dict) and source.get("source_id")
    }
    factual_findings = [
        finding
        for finding in report.get("findings", [])
        if isinstance(finding, dict) and finding.get("label") == "fact"
    ]
    cited_findings = [
        finding
        for finding in factual_findings
        if set(finding.get("evidence_source_ids", [])).intersection(evidence_ids)
    ]
    coverage = len(cited_findings) / len(factual_findings) if factual_findings else 0.0

    chart_points = [
        point
        for series in report.get("chart_series", [])
        if isinstance(series, dict)
        for point in series.get("points", [])
        if isinstance(point, dict)
    ]
    charts_valid = all(point.get("evidence_source_id") in evidence_ids for point in chart_points)
    citations_valid = bool(factual_findings) and coverage == 1.0 and charts_valid
    return {"evidence_coverage": coverage, "citations_valid": citations_valid}
