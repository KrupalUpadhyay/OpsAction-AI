"""Evidence-backed report drafting tools for authenticated organizations."""

from __future__ import annotations

import re
from uuid import uuid4
from mcp.server import MCPServer

from app.analytics.kpis import get_retail_kpis
from app.core.config import settings
from app.mcp.auth import authorize_organization
from app.mcp.analytics_server import _ready_dataset
from app.reports.schemas import ReportContract, build_revenue_report

server = MCPServer(
    "OpsAction Reports",
    version="0.1.0",
    instructions="Create tenant-scoped report drafts from verified calculated metrics.",
)


@server.tool(structured_output=True)
def create_revenue_comparison_report(
    organization_id: str,
    dataset_id: str,
    baseline_month: str,
    comparison_month: str,
) -> ReportContract:
    """Save a fact-checked month-over-month revenue report draft."""
    for month in (baseline_month, comparison_month):
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            raise ValueError("Months must use YYYY-MM format")
    if baseline_month == comparison_month:
        raise ValueError("Choose two different months")

    client, organization_id, role = authorize_organization(organization_id)
    if role == "viewer":
        raise ValueError("Viewers cannot create reports")
    _ready_dataset(client, organization_id, dataset_id)
    kpis = get_retail_kpis(organization_id, dataset_id, settings.WAREHOUSE_DIR)
    monthly = {row["month"]: float(row["revenue"]) for row in kpis["monthly_trend"]}
    if baseline_month not in monthly or comparison_month not in monthly:
        raise ValueError("Dataset does not contain both requested months")
    baseline = monthly[baseline_month]
    comparison = monthly[comparison_month]
    report = build_revenue_report(
        report_id=uuid4(),
        organization_id=organization_id,
        dataset_id=dataset_id,
        question=f"Compare net revenue from {baseline_month} to {comparison_month}.",
        baseline_month=baseline_month,
        baseline_revenue=baseline,
        comparison_month=comparison_month,
        comparison_revenue=comparison,
    )
    saved = (
        client.table("investigation_reports")
        .insert({
            "id": str(report.report_id),
            "organization_id": organization_id,
            "dataset_id": dataset_id,
            "title": report.title,
            "report": report.model_dump(mode="json"),
        })
        .select("id")
        .single()
        .execute()
    )
    return report


if __name__ == "__main__":
    server.run(transport="stdio")
