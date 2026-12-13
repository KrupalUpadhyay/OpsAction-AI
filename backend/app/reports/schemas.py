"""Typed contract shared by the investigation graph, API, MCP, and exports."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class EvidenceSource(BaseModel):
    source_id: str = Field(min_length=1, max_length=240)
    source_type: Literal["dataset_metric", "mcp_tool_result", "document_excerpt", "database_result"] = "dataset_metric"
    dataset_id: UUID | None = None
    metric: str | None = Field(default=None, max_length=120)
    period: str | None = Field(default=None, max_length=120)
    value: float | None = None
    unit: str = Field(default="", max_length=80)
    source_name: str = Field(default="", max_length=240)
    details: dict[str, Any] = Field(default_factory=dict)


class Finding(BaseModel):
    finding_id: str = Field(min_length=1, max_length=120)
    label: Literal["fact", "hypothesis", "assumption", "data_gap"]
    statement: str = Field(min_length=1, max_length=2000)
    evidence_source_ids: list[str] = Field(default_factory=list, max_length=20)


class ChartPoint(BaseModel):
    x: str
    y: float
    evidence_source_id: str


class ChartSeries(BaseModel):
    series_id: str
    label: str
    chart_type: Literal["line", "bar", "table"] = "bar"
    unit: str = ""
    points: list[ChartPoint] = Field(min_length=1, max_length=120)


class ReportSection(BaseModel):
    section_id: str = Field(min_length=1, max_length=120)
    heading: str = Field(min_length=1, max_length=160)
    section_type: Literal["narrative", "bullets", "table"] = "narrative"
    content: str = Field(default="", max_length=5000)
    items: list[str] = Field(default_factory=list, max_length=30)
    columns: list[str] = Field(default_factory=list, max_length=12)
    rows: list[list[str]] = Field(default_factory=list, max_length=100)


class ReportContract(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    report_id: UUID
    organization_id: UUID
    dataset_id: UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: Literal["draft", "final", "rejected"] = "draft"
    title: str = Field(min_length=1, max_length=200)
    report_format: Literal["executive_brief", "detailed_analysis", "data_story", "custom"] = "custom"
    question: str = Field(min_length=1, max_length=2000)
    executive_summary: str = Field(min_length=1, max_length=3000)
    findings: list[Finding] = Field(min_length=1, max_length=50)
    evidence: list[EvidenceSource] = Field(default_factory=list, max_length=200)
    chart_series: list[ChartSeries] = Field(default_factory=list, max_length=20)
    sections: list[ReportSection] = Field(default_factory=list, max_length=20)
    methodology: str = Field(min_length=1, max_length=3000)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    next_steps: list[str] = Field(default_factory=list, max_length=20)
    investigation_plan: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_evidence_links(self):
        source_ids = [source.source_id for source in self.evidence]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Evidence source IDs must be unique within a report")
        known = set(source_ids)
        source_by_id = {source.source_id: source for source in self.evidence}
        for source in self.evidence:
            if source.dataset_id is not None and source.dataset_id != self.dataset_id:
                raise ValueError("Evidence source belongs to a different dataset")
            if source.value is not None and not math.isfinite(source.value):
                raise ValueError("Evidence values must be finite numbers")
            if source.source_type == "dataset_metric":
                if source.dataset_id is None or source.metric is None or source.period is None or source.value is None:
                    raise ValueError("Dataset metric evidence needs a dataset, metric, period, and value")
                expected_id = f"dataset:{source.dataset_id}:metric:{source.metric}:month:{source.period}"
                if source.source_id != expected_id:
                    raise ValueError("Evidence source ID does not match its dataset and metric")
        for finding in self.findings:
            if not set(finding.evidence_source_ids).issubset(known):
                raise ValueError("Finding references missing evidence")
        for series in self.chart_series:
            for point in series.points:
                if point.evidence_source_id not in known:
                    raise ValueError("Chart point references missing evidence")
                if not math.isfinite(point.y):
                    raise ValueError("Chart point values must be finite")
                source = source_by_id[point.evidence_source_id]
                if source.source_type == "dataset_metric" and (
                    point.x != source.period or source.value is None or not math.isclose(point.y, source.value, abs_tol=0.01)
                ):
                    raise ValueError("Chart point does not match its evidence source")
        for finding in self.findings:
            if finding.label == "fact" and not finding.evidence_source_ids:
                raise ValueError("Factual findings must cite at least one evidence source")
        return self


def build_revenue_report(
    *,
    report_id: str | UUID,
    organization_id: str | UUID,
    dataset_id: str | UUID,
    question: str,
    baseline_month: str,
    baseline_revenue: float,
    comparison_month: str,
    comparison_revenue: float,
    baseline_orders: int | None = None,
    comparison_orders: int | None = None,
    investigation_plan: list[str] | None = None,
) -> ReportContract:
    report_uuid = UUID(str(report_id))
    org_uuid = UUID(str(organization_id))
    dataset_uuid = UUID(str(dataset_id))
    baseline = round(float(baseline_revenue), 2)
    comparison = round(float(comparison_revenue), 2)
    delta = round(comparison - baseline, 2)
    percent = round(delta / baseline * 100, 2) if baseline else None
    direction = "increased" if delta > 0 else "decreased" if delta < 0 else "was unchanged"
    pct = f" ({abs(percent):.2f}%)" if percent is not None else " (percentage unavailable because baseline revenue is zero)"
    def month_name(month: str) -> str:
        return datetime.strptime(month, "%Y-%m").strftime("%B %Y")

    summary = (
        f"Net revenue {direction} from ${baseline:,.2f} in {month_name(baseline_month)} "
        f"to ${comparison:,.2f} in {month_name(comparison_month)}—a change of "
        f"${abs(delta):,.2f}{pct}."
    )
    baseline_id = f"dataset:{dataset_uuid}:metric:net_revenue:month:{baseline_month}"
    comparison_id = f"dataset:{dataset_uuid}:metric:net_revenue:month:{comparison_month}"
    evidence = [
        EvidenceSource(
            source_id=baseline_id,
            dataset_id=dataset_uuid,
            metric="net_revenue",
            period=baseline_month,
            value=baseline,
        ),
        EvidenceSource(
            source_id=comparison_id,
            dataset_id=dataset_uuid,
            metric="net_revenue",
            period=comparison_month,
            value=comparison,
        ),
    ]
    findings = [Finding(
        finding_id="revenue_month_comparison",
        label="fact",
        statement=(
            f"Net revenue {direction} by ${abs(delta):,.2f}{pct} between "
            f"{month_name(baseline_month)} and {month_name(comparison_month)}."
        ),
        evidence_source_ids=[baseline_id, comparison_id],
    )]
    next_steps = [
        "Compare order count and average order value to see whether the revenue movement coincided with fewer orders or a change in basket size.",
        "Break the same months down by product, category, or region to locate where the movement was concentrated.",
        "Check discounting and returns for both periods before assigning a business cause.",
    ]
    if baseline_orders is not None and comparison_orders is not None:
        order_delta = comparison_orders - baseline_orders
        order_direction = "increased" if order_delta > 0 else "decreased" if order_delta < 0 else "was unchanged"
        order_percent = (order_delta / baseline_orders * 100) if baseline_orders else None
        order_pct = f" ({abs(order_percent):.2f}%)" if order_percent is not None else " (percentage unavailable because baseline order count is zero)"
        summary += f" Order count {order_direction} from {baseline_orders:,} to {comparison_orders:,}{order_pct}."
        baseline_order_id = f"dataset:{dataset_uuid}:metric:order_count:month:{baseline_month}"
        comparison_order_id = f"dataset:{dataset_uuid}:metric:order_count:month:{comparison_month}"
        evidence.extend([
            EvidenceSource(source_id=baseline_order_id, dataset_id=dataset_uuid, metric="order_count", period=baseline_month, value=baseline_orders, unit="orders"),
            EvidenceSource(source_id=comparison_order_id, dataset_id=dataset_uuid, metric="order_count", period=comparison_month, value=comparison_orders, unit="orders"),
        ])
        findings.append(Finding(
            finding_id="order_volume_comparison",
            label="fact",
            statement=f"Order count {order_direction} by {abs(order_delta):,}{order_pct}.",
            evidence_source_ids=[baseline_order_id, comparison_order_id],
        ))
        if baseline_orders > 0 and comparison_orders > 0:
            baseline_aov = round(baseline / baseline_orders, 2)
            comparison_aov = round(comparison / comparison_orders, 2)
            aov_delta = round(comparison_aov - baseline_aov, 2)
            aov_direction = "increased" if aov_delta > 0 else "decreased" if aov_delta < 0 else "was unchanged"
            aov_percent = aov_delta / baseline_aov * 100 if baseline_aov else None
            aov_pct = f" ({abs(aov_percent):.2f}%)" if aov_percent is not None else " (percentage unavailable because baseline average order value is zero)"
            summary += f" Average net revenue per order {aov_direction} from ${baseline_aov:,.2f} to ${comparison_aov:,.2f}{aov_pct}."
            baseline_aov_id = f"dataset:{dataset_uuid}:metric:average_order_value:month:{baseline_month}"
            comparison_aov_id = f"dataset:{dataset_uuid}:metric:average_order_value:month:{comparison_month}"
            evidence.extend([
                EvidenceSource(source_id=baseline_aov_id, dataset_id=dataset_uuid, metric="average_order_value", period=baseline_month, value=baseline_aov, unit="USD/order"),
                EvidenceSource(source_id=comparison_aov_id, dataset_id=dataset_uuid, metric="average_order_value", period=comparison_month, value=comparison_aov, unit="USD/order"),
            ])
            findings.append(Finding(
                finding_id="average_order_value_comparison",
                label="fact",
                statement=f"Average net revenue per order {aov_direction} by ${abs(aov_delta):,.2f}{aov_pct}.",
                evidence_source_ids=[baseline_aov_id, comparison_aov_id],
            ))
            next_steps[0] = "Order count and average net revenue per order are compared above. Check product mix, discounting, and returns to investigate what may explain those movements."
    findings.append(Finding(
        finding_id="causal_data_gap",
        label="data_gap",
        statement="This comparison describes what changed; it does not establish why. Product mix, discounting, returns, and other causal factors were not tested in this report.",
    ))
    return ReportContract(
        report_id=report_uuid,
        organization_id=org_uuid,
        dataset_id=dataset_uuid,
        title=f"Revenue comparison: {baseline_month} to {comparison_month}",
        question=question,
        executive_summary=summary,
        findings=findings,
        evidence=evidence,
        chart_series=[
            ChartSeries(
                series_id="net_revenue_by_month",
                label="Net revenue",
                points=[
                    ChartPoint(x=baseline_month, y=baseline, evidence_source_id=baseline_id),
                    ChartPoint(x=comparison_month, y=comparison, evidence_source_id=comparison_id),
                ],
            )
        ],
        methodology=(
            "Net revenue is calculated from validated order-item data as quantity multiplied by unit price, less discounts. "
            "The percent change uses the baseline month's net revenue as the denominator. When order counts are available, "
            "average net revenue per order is net revenue divided by distinct orders. These comparisons are descriptive and do not prove causation."
        ),
        limitations=[
            "The report compares two complete monthly totals; it does not control for seasonality or differences in the dates covered.",
            "Order count and average order value help describe the movement, but product mix, discounting, returns, and other causes are not analyzed here.",
        ],
        next_steps=next_steps,
        investigation_plan=investigation_plan or [
            "Calculate net revenue for both requested months.",
            "Compare the totals and validate the evidence references.",
        ],
    )
