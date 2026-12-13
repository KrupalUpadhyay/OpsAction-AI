import asyncio
import pytest

import app.mcp.analytics_server as analytics_module
import app.mcp.database_server as database_module
import app.mcp.documents_server as documents_module
import app.mcp.reports_server as reports_module
import app.mcp.communications_server as communications_module
from app.mcp.analytics_server import compare_monthly_revenue, server as analytics_server
from app.mcp.database_server import server as database_server
from app.mcp.documents_server import search_organization_documents, server as documents_server
from app.mcp.reports_server import server as reports_server
from app.mcp.communications_server import server as communications_server
from app.data.demo import build_retail_demo_data
from app.data.storage import store_retail_dataset
from app.core.config import settings
from uuid import uuid4


def test_mcp_servers_register_only_scoped_read_tools():
    assert {tool.name for tool in asyncio.run(analytics_server.list_tools())} == {
        "get_retail_dataset_kpis",
        "compare_monthly_revenue",
    }
    assert {tool.name for tool in asyncio.run(documents_server.list_tools())} == {
        "search_organization_documents",
    }
    assert {tool.name for tool in asyncio.run(database_server.list_tools())} == {
        "list_connected_postgres_tables",
        "read_connected_postgres_table",
    }
    assert {tool.name for tool in asyncio.run(reports_server.list_tools())} == {
        "create_revenue_comparison_report",
    }
    assert {tool.name for tool in asyncio.run(communications_server.list_tools())} == {
        "create_communication_draft",
    }


def test_analytics_tool_rejects_bad_month_before_authentication():
    with pytest.raises(ValueError, match="YYYY-MM"):
        compare_monthly_revenue("not-used", "not-used", "2025-13", "2025-10")


def test_new_tools_reject_bad_input_before_authentication():
    with pytest.raises(ValueError, match="YYYY-MM"):
        reports_module.create_revenue_comparison_report(
            "not-used", "not-used", "2025-13", "2025-10"
        )
    with pytest.raises(ValueError, match="valid email"):
        communications_module.create_communication_draft(
            "not-used", "email", ["not-an-email"], "Subject", "Body"
        )




def test_mcp_call_runs_real_tenant_kpi_calculation(tmp_path, monkeypatch):
    organization_id = str(uuid4())
    dataset_id = str(uuid4())
    rows = build_retail_demo_data()["order_items"]
    store_retail_dataset(organization_id, dataset_id, rows, tmp_path)
    monkeypatch.setattr(settings, "WAREHOUSE_DIR", str(tmp_path))
    monkeypatch.setattr(
        analytics_module,
        "authorize_organization",
        lambda org_id: (object(), organization_id, "analyst"),
    )
    monkeypatch.setattr(analytics_module, "_ready_dataset", lambda *_: None)

    result = asyncio.run(
        analytics_module.server.call_tool(
            "compare_monthly_revenue",
            {
                "organization_id": organization_id,
                "dataset_id": dataset_id,
                "baseline_month": "2025-09",
                "comparison_month": "2025-10",
            },
        )
    )

    assert result.structured_content["change_percent"] == pytest.approx(-15)


@pytest.mark.parametrize("query", [" ", "x", "q" * 201])
def test_document_tool_validates_query_before_authentication(query):
    with pytest.raises(ValueError, match="Search query"):
        search_organization_documents("not-used", query)


@pytest.mark.parametrize(
    "tool,expected_message",
    [
        (documents_module.search_organization_documents, "source documents"),
        (database_module.list_connected_postgres_tables, "database tables"),
    ],
)
def test_viewer_cannot_read_source_data_tools(monkeypatch, tool, expected_message):
    monkeypatch.setattr(
        documents_module if "document" in tool.__name__ else database_module,
        "authorize_organization",
        lambda _: (object(), "org-id", "viewer"),
    )
    arguments = (
        ("org-id", "terms")
        if "document" in tool.__name__
        else ("org-id", "connection-id")
    )
    with pytest.raises(ValueError, match=expected_message):
        tool(*arguments)
