"""MCP tools for calculated tenant retail analytics."""

from __future__ import annotations

import re
from mcp.server import MCPServer
from pydantic import BaseModel
from app.analytics.kpis import get_retail_kpis
from app.core.config import settings
from app.mcp.auth import authorize_organization

server = MCPServer(
    "OpsAction Analytics",
    version="0.1.0",
    instructions="Read calculated KPIs from datasets the authenticated user may access.",
)


class RevenueComparison(BaseModel):
    baseline_month: str
    baseline_net_revenue: float
    comparison_month: str
    comparison_net_revenue: float
    change_amount: float
    change_percent: float | None


def _ready_dataset(client, organization_id: str, dataset_id: str) -> None:
    row = (
        client.table("datasets")
        .select("id, status")
        .eq("organization_id", organization_id)
        .eq("id", dataset_id)
        .limit(1)
        .execute()
        .data
    )
    if not row or row[0]["status"] != "ready":
        raise ValueError("Dataset not found or not ready")


@server.tool()
def get_retail_dataset_kpis(organization_id: str, dataset_id: str) -> dict:
    """Return verified retail totals, monthly trends, and segment breakdowns."""
    client, organization_id, _ = authorize_organization(organization_id)
    _ready_dataset(client, organization_id, dataset_id)
    return get_retail_kpis(organization_id, dataset_id, settings.WAREHOUSE_DIR)


@server.tool(structured_output=True)
def compare_monthly_revenue(
    organization_id: str,
    dataset_id: str,
    baseline_month: str,
    comparison_month: str,
) -> RevenueComparison:
    """Compare calculated net revenue for two months in YYYY-MM format."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", baseline_month):
        raise ValueError("baseline_month must use YYYY-MM format")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", comparison_month):
        raise ValueError("comparison_month must use YYYY-MM format")
    client, organization_id, _ = authorize_organization(organization_id)
    _ready_dataset(client, organization_id, dataset_id)
    kpis = get_retail_kpis(organization_id, dataset_id, settings.WAREHOUSE_DIR)
    months = {row["month"]: row["revenue"] for row in kpis["monthly_trend"]}
    if baseline_month not in months or comparison_month not in months:
        raise ValueError("Dataset does not contain both requested months")
    baseline = float(months[baseline_month])
    comparison = float(months[comparison_month])
    change = comparison - baseline
    return RevenueComparison(
        baseline_month=baseline_month,
        baseline_net_revenue=baseline,
        comparison_month=comparison_month,
        comparison_net_revenue=comparison,
        change_amount=round(change, 2),
        change_percent=round(change / baseline * 100, 2) if baseline else None,
    )


if __name__ == "__main__":
    server.run(transport="stdio")
