from uuid import uuid4

import pytest

from app.analytics.kpis import get_retail_kpis
from app.data.demo import build_retail_demo_data
from app.data.storage import (
    inspect_dataset_storage,
    store_retail_dataset,
    store_retail_demo_dimensions,
)


def test_demo_data_is_deterministic_and_connected():
    first = build_retail_demo_data()
    second = build_retail_demo_data()

    assert set(first) == {
        "customers", "products", "orders", "order_items", "deliveries",
        "inventory", "marketing_spend", "financials",
    }
    assert first["orders"].equals(second["orders"])
    assert first["order_items"].equals(second["order_items"])
    assert len(first["orders"]) == 555
    assert first["order_items"]["order_id"].isin(first["orders"]["order_id"]).all()
    assert first["orders"]["customer_id"].isin(first["customers"]["customer_id"]).all()
    assert first["order_items"]["product_id"].isin(first["products"]["product_id"]).all()
    assert first["deliveries"]["order_id"].isin(first["orders"]["order_id"]).all()

    monthly_revenue = (
        first["order_items"]
        .assign(net=lambda rows: rows.quantity * rows.unit_price - rows.discount_amount)
        .groupby(first["order_items"]["order_date"].map(lambda value: value.strftime("%Y-%m")))["net"]
        .sum()
    )
    assert monthly_revenue["2025-10"] == pytest.approx(monthly_revenue["2025-09"] * 0.85)


def test_demo_dimensions_are_stored_in_tenant_warehouse(tmp_path):
    organization_id = str(uuid4())
    dataset_id = str(uuid4())
    tables = build_retail_demo_data()

    row_count = store_retail_dataset(
        organization_id,
        dataset_id,
        tables["order_items"],
        tmp_path,
    )
    counts = store_retail_demo_dimensions(
        organization_id,
        dataset_id,
        tables,
        tmp_path,
    )

    assert row_count == 555
    assert counts["orders"] == 555
    assert counts["customers"] == 60
    assert counts["products"] == 15
    assert inspect_dataset_storage(
        organization_id, dataset_id, tmp_path, "demo", 555
    )["complete"]

    import duckdb
    from app.data.storage import get_warehouse_path

    connection = duckdb.connect(str(get_warehouse_path(organization_id, tmp_path)), read_only=True)
    try:
        joined = connection.execute(
            """SELECT COUNT(*) FROM retail_demo_order_items AS items
               JOIN retail_demo_products AS products
                 USING (organization_id, dataset_id, product_id)
               JOIN retail_demo_orders AS orders
                 USING (organization_id, dataset_id, order_id)
               WHERE items.organization_id = ? AND items.dataset_id = ?""",
            [organization_id, dataset_id],
        ).fetchone()[0]
    finally:
        connection.close()
    assert joined == 555


def test_storage_reconciliation_marks_missing_dimension_tables(tmp_path):
    organization_id = str(uuid4())
    dataset_id = str(uuid4())
    line_items = build_retail_demo_data()["order_items"]
    store_retail_dataset(organization_id, dataset_id, line_items, tmp_path)

    result = inspect_dataset_storage(
        organization_id, dataset_id, tmp_path, "demo", len(line_items)
    )

    assert not result["complete"]
    assert "retail_demo_products" in result["missing_tables"]


def test_demo_seeded_dataset_supports_existing_kpis(tmp_path):
    organization_id = str(uuid4())
    dataset_id = str(uuid4())
    tables = build_retail_demo_data()
    store_retail_dataset(organization_id, dataset_id, tables["order_items"], tmp_path)

    result = get_retail_kpis(organization_id, dataset_id, tmp_path)
    trend = {row["month"]: row["revenue"] for row in result["monthly_trend"]}

    assert trend["2025-09"] > trend["2025-10"]
    assert trend["2025-10"] == pytest.approx(trend["2025-09"] * 0.85)
