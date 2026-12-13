from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile
import pandas as pd
import pytest
from app.data.ingestion import ingest_retail_file

def sample_dataframe():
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

def test_ingest_csv():
    dataframe = sample_dataframe()
    content = dataframe.to_csv(index=False).encode("utf-8")

    result = ingest_retail_file(content, "sales.csv")

    assert result.valid
    assert result.total_rows == 2
    assert result.valid_rows == 2

def test_ingest_xlsx():
    dataframe = sample_dataframe()
    buffer = BytesIO()

    dataframe.to_excel(buffer, index=False)

    result = ingest_retail_file(
        buffer.getvalue(),
        "sales.xlsx",
    )

    assert result.valid
    assert result.valid_rows == 2

def test_reject_unsupported_file():
    with pytest.raises(ValueError, match="Unsupported"):
        ingest_retail_file(b"data", "sales.json")

def test_reject_empty_file():
    with pytest.raises(ValueError, match="empty"):
        ingest_retail_file(b"", "sales.csv")

def test_reject_file_over_25_mb():
    content = b"x" * (25 * 1024 * 1024 + 1)

    with pytest.raises(ValueError, match="25 MB"):
        ingest_retail_file(content, "sales.csv")

def test_reject_invalid_xlsx_archive():
    with pytest.raises(ValueError, match="XLSX"):
        ingest_retail_file(b"not a zip archive", "sales.xlsx")

def test_reject_xlsx_archive_with_traversal_path():
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("../outside.xml", "untrusted")

    with pytest.raises(ValueError, match="unsafe path"):
        ingest_retail_file(buffer.getvalue(), "sales.xlsx")

def test_ingestion_returns_validation_errors():
    dataframe = sample_dataframe()
    dataframe.loc[0, "quantity"] = -5

    content = dataframe.to_csv(index=False).encode("utf-8")

    result = ingest_retail_file(content, "sales.csv")

    assert not result.valid
    assert result.valid_rows == 1
    assert result.errors
