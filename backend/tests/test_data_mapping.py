import pandas as pd
import pytest
from app.data.mapping import map_retail_columns

def test_maps_company_a_columns():
    dataframe = pd.DataFrame({
        "InvoiceNo": ["I1"],
        "InvoiceDate": ["2026-01-01"],
        "StockCode": ["P1"],
        "Quantity": [2],
        "UnitPrice": [100],
        "CustomerID": ["C1"],
        "Country": ["India"],
    })

    result = map_retail_columns(dataframe)
    assert "order_id" in result.dataframe.columns
    assert "order_date" in result.dataframe.columns
    assert "product_id" in result.dataframe.columns
    assert "quantity" in result.dataframe.columns
    assert "unit_price" in result.dataframe.columns
    assert result.dataframe.loc[0, "order_id"] == "I1"
    assert result.dataframe.loc[0, "region"] == "India"

def test_maps_company_b_columns():
    dataframe = pd.DataFrame({
        "order_number": ["O1"],
        "purchase_date": ["2026-01-01"],
        "sku": ["P1"],
        "units": [3],
        "selling_price": [250],
        "buyer_id": ["C1"],
    })

    result = map_retail_columns(dataframe)
    assert result.dataframe.loc[0, "order_id"] == "O1"
    assert result.dataframe.loc[0, "product_id"] == "P1"
    assert result.dataframe.loc[0, "quantity"] == 3
    assert result.dataframe.loc[0, "unit_price"] == 250

def test_unknown_columns_generate_warning():
    dataframe = pd.DataFrame({
        "order_id": ["O1"],
        "custom_field": ["value"],
    })

    result = map_retail_columns(dataframe)
    assert any("custom_field" in warning for warning in result.warnings)
    assert "custom_field" not in result.dataframe.columns

def test_ambiguous_mapping_is_rejected():
    dataframe = pd.DataFrame({
        "order_id": ["O1"],
        "invoice_no": ["I1"],
    })

    with pytest.raises(ValueError, match="Ambiguous mapping"):
        map_retail_columns(dataframe)

def test_normalizes_source_column_names():
    dataframe = pd.DataFrame({
        "Order Number": ["O1"],
        "Purchase Date": ["2026-01-01"],
        "SKU": ["P1"],
        "Units Sold": [2],
        "Selling Price": [100],
    })

    result = map_retail_columns(dataframe)
    assert "order_id" in result.dataframe.columns
    assert "unit_price" in result.dataframe.columns
