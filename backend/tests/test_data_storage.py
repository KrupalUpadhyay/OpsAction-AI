import pandas as pd
import pytest
from uuid import uuid4
from app.data.storage import (
    get_warehouse_path,
    store_retail_dataset,
)

def sample_canonical_data():
    return pd.DataFrame({
        "order_item_id": ["ITEM-1", "ITEM-2"],
        "order_id": ["ORDER-1", "ORDER-1"],
        "order_date": pd.to_datetime([
            "2026-01-01",
            "2026-01-01",
            ], utc=True),
        "customer_id": ["C1", "C1"],
        "product_id": ["P1", "P2"],
        "category": ["Electronics", "Accessories"],
        "quantity": [2, 1],
        "unit_price": [100.0, 50.0],
        "discount_amount": [10.0, 0.0],
        "region": ["North", "North"],
    })

def test_store_retail_dataset(tmp_path):
    org_id = str(uuid4())
    dataset_id = str(uuid4())
    dataframe = sample_canonical_data()

    count = store_retail_dataset(
        org_id,
        dataset_id,
        dataframe,
        tmp_path,
    )

    assert count == 2
    path = get_warehouse_path(org_id, tmp_path)
    import duckdb
    connection = duckdb.connect(str(path), read_only=True)

    try:
        result = connection.execute(
            """
            SELECT COUNT(*), SUM(quantity * unit_price - discount_amount)
            FROM retail_line_items
            WHERE dataset_id = ?
            """,
            [dataset_id],
        ).fetchone()

        assert result[0] == 2
        assert result[1] == 240.0

    finally:
        connection.close()

def test_organizations_get_separate_warehouses(tmp_path):
    org_a = str(uuid4())
    org_b = str(uuid4())

    path_a = get_warehouse_path(org_a, tmp_path)
    path_b = get_warehouse_path(org_b, tmp_path)

    assert path_a != path_b

def test_reject_invalid_organization_id(tmp_path):
    with pytest.raises(ValueError, match="Invalid organization ID"):
        get_warehouse_path("not-a-uuid", tmp_path)

def test_reject_duplicate_dataset_id(tmp_path):
    org_id = str(uuid4())
    dataset_id = str(uuid4())
    dataframe = sample_canonical_data()

    store_retail_dataset(
        org_id, dataset_id, dataframe, tmp_path
    )

    with pytest.raises(ValueError, match="already exists"):
        store_retail_dataset(
            org_id, dataset_id, dataframe, tmp_path
        )

def test_reject_duplicate_order_item_ids(tmp_path):
    dataframe = sample_canonical_data()
    dataframe.loc[1, "order_item_id"] = "ITEM-1"

    with pytest.raises(ValueError, match="Duplicate order_item_id"):
        store_retail_dataset(
            str(uuid4()),
            str(uuid4()),
            dataframe,
            tmp_path,
        )

def test_reject_missing_canonical_columns(tmp_path):
    dataframe = sample_canonical_data().drop(columns=["product_id"])

    with pytest.raises(ValueError, match="Missing canonical columns"):
        store_retail_dataset(
            str(uuid4()),
            str(uuid4()),
            dataframe,
            tmp_path,
        )
