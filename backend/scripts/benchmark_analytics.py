"""Measure local DuckDB KPI query latency for a tenant-owned dataset.

Run from backend/: python scripts/benchmark_analytics.py --org-id ... --dataset-id ...
This is a local query benchmark, not a service load test.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analytics.kpis import get_retail_kpis
from app.core.config import settings


def percentile(samples: list[float], fraction: float) -> float:
    ordered = sorted(samples)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", required=True, help="Authorized example organization UUID")
    parser.add_argument("--dataset-id", required=True, help="Dataset UUID in that organization")
    parser.add_argument("--repetitions", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10_000:
        parser.error("--repetitions must be between 1 and 10000")

    # First query opens the tenant's DuckDB file and warms the query path.
    result = get_retail_kpis(args.org_id, args.dataset_id, settings.WAREHOUSE_DIR)
    samples_ms: list[float] = []
    for _ in range(args.repetitions):
        started = time.perf_counter()
        result = get_retail_kpis(args.org_id, args.dataset_id, settings.WAREHOUSE_DIR)
        samples_ms.append((time.perf_counter() - started) * 1000)

    output = {
        "scope": "local DuckDB analytics function; excludes HTTP, Supabase, browser, and LLM time",
        "organization_id": args.org_id,
        "dataset_id": args.dataset_id,
        "repetitions": args.repetitions,
        "line_items": result["overview"]["line_items"],
        "months_returned": len(result["monthly_trend"]),
        "latency_ms": {
            "min": round(min(samples_ms), 2),
            "median": round(statistics.median(samples_ms), 2),
            "p95": round(percentile(samples_ms, 0.95), 2),
            "max": round(max(samples_ms), 2),
        },
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
