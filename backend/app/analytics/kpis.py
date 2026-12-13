from pathlib import Path
from app.analytics.queries import (
    fetch_summary,
    fetch_monthly_trend,
    fetch_dimension_breakdown,
)

def _to_number(value):
    """Convert DuckDB numeric values into standard Python numbers."""
    if value is None:
        return 0

    value = float(value)

    if value.is_integer():
        return int(value)

    return round(value, 2)

def get_retail_kpis(
    organization_id: str,
    dataset_id: str,
    warehouse_dir: str | Path,
) -> dict:
    summary = fetch_summary(
        organization_id, dataset_id, warehouse_dir
    )

    total_orders = int(summary["total_orders"])
    net_revenue = _to_number(summary["net_revenue"])

    return {
        "overview": {
            "line_items": int(summary["line_items"]),
            "total_orders": total_orders,
            "total_products": int(summary["total_products"]),
            "total_customers": int(summary["total_customers"]),
            "units_sold": int(summary["units_sold"]),
            "gross_revenue": _to_number(summary["gross_revenue"]),
            "total_discounts": _to_number(
                summary["total_discounts"]
            ),
            "net_revenue": net_revenue,
            "average_order_value": (
                round(net_revenue / total_orders, 2)
                if total_orders else 0
            ),
        },
        "monthly_trend": fetch_monthly_trend(
            organization_id, dataset_id, warehouse_dir
        ),
        "category_performance": fetch_dimension_breakdown(
            organization_id, dataset_id, warehouse_dir,
            "category", 20,
        ),
        "regional_performance": fetch_dimension_breakdown(
            organization_id, dataset_id, warehouse_dir,
            "region", 20,
        ),
        "top_products": fetch_dimension_breakdown(
            organization_id, dataset_id, warehouse_dir,
            "product", 10,
        ),
    }