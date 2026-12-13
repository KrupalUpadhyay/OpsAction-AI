from uuid import uuid4
import pytest
from app.analytics.kpis import get_retail_kpis
from app.data.storage import store_retail_dataset
from tests.test_data_storage import sample_canonical_data

def create_dataset(tmp_path):
    organization_id = str(uuid4())
    dataset_id = str(uuid4())
    dataframe = sample_canonical_data()

    store_retail_dataset(
        organization_id,
        dataset_id,
        dataframe,
        tmp_path,
    )

    return organization_id, dataset_id

def test_retail_kpis(tmp_path):
    organization_id, dataset_id = create_dataset(tmp_path)

    result = get_retail_kpis(
        organization_id,
        dataset_id,
        tmp_path,
    )

    overview = result["overview"]
    assert overview["line_items"] == 2
    assert overview["total_orders"] == 1
    assert overview["total_products"] == 2
    assert overview["total_customers"] == 1
    assert overview["units_sold"] == 3
    assert overview["gross_revenue"] == 250
    assert overview["total_discounts"] == 10
    assert overview["net_revenue"] == 240
    assert overview["average_order_value"] == 240

def test_monthly_trend(tmp_path):
    organization_id, dataset_id = create_dataset(tmp_path)

    result = get_retail_kpis(
        organization_id,
        dataset_id,
        tmp_path,
    )

    trend = result["monthly_trend"]
    assert len(trend) == 1
    assert trend[0]["month"] == "2026-01"
    assert trend[0]["revenue"] == 240

def test_category_performance(tmp_path):
    organization_id, dataset_id = create_dataset(tmp_path)

    result = get_retail_kpis(
        organization_id,
        dataset_id,
        tmp_path,
    )

    categories = result["category_performance"]
    assert len(categories) == 2
    assert categories[0]["name"] == "Electronics"
    assert categories[0]["revenue"] == 190

def test_top_products(tmp_path):
    organization_id, dataset_id = create_dataset(tmp_path)

    result = get_retail_kpis(
        organization_id,
        dataset_id,
        tmp_path,
    )

    products = result["top_products"]
    assert len(products) == 2
    assert products[0]["name"] == "P1"
    assert products[0]["revenue"] == 190

def test_organization_cannot_query_another_warehouse(tmp_path):
    organization_id, dataset_id = create_dataset(tmp_path)

    with pytest.raises(ValueError, match="warehouse does not exist"):
        get_retail_kpis(
            str(uuid4()),
            dataset_id,
            tmp_path,
        )

def test_dataset_isolation(tmp_path):
    organization_id, dataset_a = create_dataset(tmp_path)
    _, dataset_b = create_dataset(tmp_path)

    result = get_retail_kpis(
        organization_id,
        dataset_a,
        tmp_path,
    )

    assert result["overview"]["net_revenue"] == 240

    # Dataset B belongs to another organization, so it must not
    # be accessible under organization A.
    with pytest.raises(ValueError, match="Dataset does not exist in this organization"):
        get_retail_kpis(
            organization_id,
            dataset_b,
            tmp_path,
        )

def test_reject_invalid_dimension(tmp_path):
    from app.analytics.queries import fetch_dimension_breakdown

    organization_id, dataset_id = create_dataset(tmp_path)

    with pytest.raises(ValueError, match="Unsupported analytics dimension"):
        fetch_dimension_breakdown(
            organization_id,
            dataset_id,
            tmp_path,
            "arbitrary_sql",
        )
