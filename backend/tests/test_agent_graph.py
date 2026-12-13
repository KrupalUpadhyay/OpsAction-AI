import asyncio
from uuid import UUID, uuid4

import pytest
from starlette.requests import Request

from app.agent import graph as graph_module
from app.agent.graph import _ensure_report_findings, invoke_investigation, resume_investigation
from app.api import router as router_module
from app.api.router import (
    InvestigationCreate,
    InvestigationReview,
    export_investigation_report_pdf,
    list_investigation_report_versions,
    review_investigation,
    start_investigation,
)
from app.core.config import settings
from app.reports.schemas import EvidenceSource, Finding, ReportContract, ChartPoint, ChartSeries


def test_empty_generated_findings_become_an_honest_data_gap():
    no_evidence = _ensure_report_findings([], [])[0]
    assert no_evidence.label == "data_gap"
    assert no_evidence.evidence_source_ids == []
    assert "no usable evidence" in no_evidence.statement

    insufficient_evidence = _ensure_report_findings([], [{"details": {"summary": "unusable for this question"}}])[0]
    assert insufficient_evidence.label == "data_gap"
    assert insufficient_evidence.evidence_source_ids == []
    assert "did not support a specific conclusion" in insufficient_evidence.statement

    tool_error_only = _ensure_report_findings([], [{"details": {"tool_error": "TimeoutError"}}])[0]
    assert "no usable evidence" in tool_error_only.statement


def make_report(organization_id: str, dataset_id: str, report_id: str) -> dict:
    source_id = "mcp:analytics:get_retail_dataset_kpis:1"
    report = ReportContract(
        report_id=report_id,
        organization_id=organization_id,
        dataset_id=dataset_id,
        title="Sales trend review",
        question="How have sales changed?",
        executive_summary="Sales were 100 in the selected result.",
        findings=[Finding(
            finding_id="sales_total",
            label="fact",
            statement="The KPI result reports sales of 100.",
            evidence_source_ids=[source_id],
        )],
        evidence=[EvidenceSource(
            source_id=source_id,
            source_type="mcp_tool_result",
            metric="get_retail_dataset_kpis",
            source_name="Analytics MCP",
            details={"revenue": 100},
        )],
        chart_series=[ChartSeries(
            series_id="sales",
            label="Sales",
            points=[ChartPoint(x="selected period", y=100, evidence_source_id=source_id)],
        )],
        methodology="Read the KPI tool result.",
        limitations=["The result is descriptive."],
        next_steps=["Review the period breakdown."],
    )
    return report.model_dump(mode="json")


def configure_fake_agent(monkeypatch):
    async def fake_agent(state, access_token):
        report = make_report(state["organization_id"], state["datasets"][0]["id"], state["report_id"])
        return {
            "report": report,
            "plan": ["Read tenant-scoped KPI results."],
            "model_used": True,
            "tool_calls": [{"tool": "analytics__get_retail_dataset_kpis"}],
            "status": "awaiting_review",
        }

    monkeypatch.setattr(graph_module, "_run_agent", fake_agent)


def start_state(organization_id, dataset_id):
    return {
        "organization_id": organization_id,
        "datasets": [{"id": dataset_id, "name": "Demo dataset", "row_count": "555"}],
        "report_id": str(uuid4()),
        "question": "How have sales changed?",
    }


def test_investigation_runs_agent_and_checkpoints_review(tmp_path, monkeypatch):
    organization_id, dataset_id = str(uuid4()), str(uuid4())
    monkeypatch.setattr(settings, "AGENT_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite3"))
    configure_fake_agent(monkeypatch)
    thread_id = f"{organization_id}:{uuid4()}"
    paused = invoke_investigation(start_state(organization_id, dataset_id), thread_id, "private-token")
    assert paused["status"] == "awaiting_review"
    assert paused["model_used"] is True
    assert paused["tool_calls"][0]["tool"] == "analytics__get_retail_dataset_kpis"
    assert "private-token" not in str(paused)
    assert paused["report"]["chart_series"][0]["points"][0]["y"] == 100

    approved = resume_investigation(thread_id, approved=True)
    assert approved["status"] == "complete"
    assert approved["report"]["status"] == "final"


def test_investigation_can_record_rejection(tmp_path, monkeypatch):
    organization_id, dataset_id = str(uuid4()), str(uuid4())
    monkeypatch.setattr(settings, "AGENT_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite3"))
    configure_fake_agent(monkeypatch)
    thread_id = f"{organization_id}:{uuid4()}"
    invoke_investigation(start_state(organization_id, dataset_id), thread_id)
    rejected = resume_investigation(thread_id, approved=False)
    assert rejected["status"] == "rejected"
    assert rejected["report"]["status"] == "rejected"


def test_tool_schema_does_not_expose_organization_id_as_model_argument():
    schema = graph_module._tool_args_schema("analytics_tool", {
        "type": "object",
        "properties": {
            "organization_id": {"type": "string"},
            "dataset_id": {"type": "string"},
        },
        "required": ["organization_id", "dataset_id"],
    })
    assert "organization_id" not in schema.model_fields
    assert "dataset_id" in schema.model_fields


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table_name = table
        self.operation = "select"
        self.payload = None

    def select(self, *_args): return self
    def eq(self, *_args): return self
    def limit(self, *_args): return self
    def order(self, *_args, **_kwargs): return self
    def insert(self, payload):
        self.operation, self.payload = "insert", payload
        return self
    def update(self, payload):
        self.operation, self.payload = "update", payload
        return self
    def execute(self):
        if self.table_name == "datasets":
            return type("Result", (), {"data": [{"id": self.client.dataset_id, "name": "Demo", "row_count": 555}]})()
        if self.table_name == "investigation_report_versions":
            return type("Result", (), {"data": self.client.versions})()
        if self.operation == "insert":
            self.client.report = self.payload
            return type("Result", (), {"data": [self.payload]})()
        if self.operation == "update":
            self.client.report.update(self.payload)
            return type("Result", (), {"data": [{"id": self.client.report["id"]}]})()
        return type("Result", (), {"data": [self.client.report] if self.client.report else []})()


class FakeClient:
    def __init__(self, dataset_id):
        self.dataset_id = dataset_id
        self.report = None
        self.versions = [{"version_number": 1, "status": "draft"}]

    def table(self, table_name):
        return FakeQuery(self, table_name)


def test_api_start_review_and_pdf_use_tenant_report_row(tmp_path, monkeypatch):
    org_id, dataset_id = str(uuid4()), str(uuid4())
    monkeypatch.setattr(settings, "AGENT_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite3"))
    configure_fake_agent(monkeypatch)
    client = FakeClient(dataset_id)
    context = {"organization": {"id": org_id}, "role": "analyst"}
    payload = InvestigationCreate(question="How have sales changed?")
    request = Request({"type": "http", "headers": [(b"authorization", b"Bearer fake-session-token")]})
    started = start_investigation(org_id, payload, request, context, client)
    assert started["review_required"] is True
    assert client.report["status"] == "draft"
    report_id = started["report_id"]

    reviewed = review_investigation(
        org_id,
        UUID(started["investigation_id"]),
        InvestigationReview(approved=True),
        {"organization": {"id": org_id}, "role": "manager"},
        client,
    )
    assert reviewed["status"] == "complete"
    assert client.report["status"] == "final"

    versions = list_investigation_report_versions(
        org_id, UUID(report_id), {"organization": {"id": org_id}, "role": "viewer"}, client
    )
    assert versions == client.versions
    response = export_investigation_report_pdf(
        org_id, report_id, {"organization": {"id": org_id}, "role": "viewer"}, client
    )
    assert response.media_type == "application/pdf"
    assert response.body.startswith(b"%PDF-")
