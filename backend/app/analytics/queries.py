from pathlib import Path
from uuid import UUID
import duckdb
from app.data.storage import get_warehouse_path

def _validate_ids(organization_id: str, dataset_id: str):
    try:
        organization_id = str(UUID(str(organization_id)))
        dataset_id = str(UUID(str(dataset_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid organization or dataset ID") from exc

    return organization_id, dataset_id

def _fetch_all(
    organization_id: str,
    dataset_id: str,
    warehouse_dir: str | Path,
    sql: str,
    extra_params: list | None = None,
) -> list[dict]:
    organization_id, dataset_id = _validate_ids(
        organization_id, dataset_id
    )
    path = get_warehouse_path(organization_id, warehouse_dir)

    if not path.is_file():
        raise ValueError("Organization warehouse does not exist")

    connection = duckdb.connect(str(path), read_only=True)

    try:
        dataset_exists = connection.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM retail_line_items
                WHERE organization_id = ?
                  AND dataset_id = ?
            )
            """,
            [organization_id, dataset_id],
        ).fetchone()[0]

        if not dataset_exists:
            raise ValueError(
                "Dataset does not exist in this organization"
            )

        params = [organization_id, dataset_id]
        if extra_params:
            params.extend(extra_params)

        cursor = connection.execute(sql, params)
        columns = [item[0] for item in cursor.description]

        return [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]

    finally:
        connection.close()

def fetch_summary(
    organization_id: str,
    dataset_id: str,
    warehouse_dir: str | Path,
) -> dict:
    sql = """
        SELECT
            COUNT(*) AS line_items,
            COUNT(DISTINCT order_id) AS total_orders,
            COUNT(DISTINCT product_id) AS total_products,
            COUNT(DISTINCT customer_id)
                FILTER (WHERE customer_id <> 'UNKNOWN')
                AS total_customers,
            COALESCE(SUM(quantity), 0) AS units_sold,
            COALESCE(SUM(quantity * unit_price), 0)
                AS gross_revenue,
            COALESCE(SUM(discount_amount), 0)
                AS total_discounts,
            COALESCE(
                SUM(quantity * unit_price - discount_amount), 0
            ) AS net_revenue
        FROM retail_line_items
        WHERE organization_id = ?
          AND dataset_id = ?
    """
    rows = _fetch_all(
        organization_id, dataset_id, warehouse_dir, sql
    )
    return rows[0]

def fetch_monthly_trend(
    organization_id: str,
    dataset_id: str,
    warehouse_dir: str | Path,
) -> list[dict]:
    sql = """
        SELECT
            STRFTIME(DATE_TRUNC('month', order_date), '%Y-%m')
                AS month,
            COALESCE(
                SUM(quantity * unit_price - discount_amount), 0
            ) AS revenue,
            COUNT(DISTINCT order_id) AS orders,
            SUM(quantity) AS units_sold
        FROM retail_line_items
        WHERE organization_id = ?
          AND dataset_id = ?
        GROUP BY DATE_TRUNC('month', order_date)
        ORDER BY DATE_TRUNC('month', order_date)
    """

    return _fetch_all(
        organization_id, dataset_id, warehouse_dir, sql
    )

def fetch_dimension_breakdown(
    organization_id: str,
    dataset_id: str,
    warehouse_dir: str | Path,
    dimension: str,
    limit: int = 20,
) -> list[dict]:
    allowed_dimensions = {
        "category": "category",
        "region": "region",
        "product": "product_id",
    }

    if dimension not in allowed_dimensions:
        raise ValueError("Unsupported analytics dimension")

    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100")

    column = allowed_dimensions[dimension]

    # The SQL identifier comes only from the fixed whitelist above.
    sql = f"""
        SELECT
            {column} AS name,
            COALESCE(
                SUM(quantity * unit_price - discount_amount), 0
            ) AS revenue,
            SUM(quantity) AS units_sold,
            COUNT(DISTINCT order_id) AS orders
        FROM retail_line_items
        WHERE organization_id = ?
          AND dataset_id = ?
        GROUP BY {column}
        ORDER BY revenue DESC
        LIMIT ?
    """
    return _fetch_all(
        organization_id,
        dataset_id,
        warehouse_dir,
        sql,
        [limit],
    )
