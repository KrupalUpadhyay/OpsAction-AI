import pandas as pd
from app.data.validation import validate_retail_dataframe

def sample_data():
    return pd.DataFrame({
        "order_id": ["O1", "O2"],
        "order_date": ["2026-01-01", "2026-01-02"],
        "customer_id": ["C1", "C2"],
        "product_id": ["P1", "P2"],
        "category": ["Electronics", "Clothing"],
        "quantity": [2, 1],
        "unit_price": [100.0, 50.0],
        "discount": [10.0, 0.0],
        "region": ["North", "South"],
    })

def test_valid_dataset():
    result = validate_retail_dataframe(sample_data())

    assert result.valid
    assert result.total_rows == 2
    assert result.valid_rows == 2
    assert result.errors == []

def test_missing_required_column():
    dataframe = sample_data().drop(columns=["product_id"])
    result = validate_retail_dataframe(dataframe)
    assert not result.valid
    assert any("product_id" in error for error in result.errors)

def test_invalid_quantity():
    dataframe = sample_data()
    dataframe.loc[0, "quantity"] = -2

    result = validate_retail_dataframe(dataframe)
    assert not result.valid
    assert result.valid_rows == 1

def test_multiple_items_same_order_are_valid():
    dataframe = sample_data()
    dataframe.loc[1, "order_id"] = "O1"

    result = validate_retail_dataframe(dataframe)
    assert result.valid
    assert result.valid_rows == 2
    assert result.dataframe["order_id"].nunique() == 1
    assert result.dataframe["order_item_id"].is_unique

def test_invalid_date():
    dataframe = sample_data()
    dataframe.loc[0, "order_date"] = "not-a-date"

    result = validate_retail_dataframe(dataframe)
    assert not result.valid
    assert result.valid_rows == 1

def test_column_normalization():
    dataframe = sample_data()
    dataframe.columns = [
        "Order ID",
        "Order Date",
        "Customer ID",
        "Product ID",
        "Category",
        "Quantity",
        "Unit Price",
        "Discount",
        "Region",
    ]

    result = validate_retail_dataframe(dataframe)

    assert result.valid
    assert "order_id" in result.dataframe.columns

def test_missing_customer_id_uses_default():
    dataframe = sample_data().drop(columns=["customer_id"])

    result = validate_retail_dataframe(dataframe)
    assert result.valid
    assert (result.dataframe["customer_id"] == "UNKNOWN").all()