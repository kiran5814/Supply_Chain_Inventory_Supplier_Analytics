"""Check the 2025 service metrics independently of the forecasting pipeline."""
from pathlib import Path
import csv
from decimal import Decimal
from math import isclose

root = Path(__file__).parent
def load(path):
    with (root/path).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

lines = [r for r in load("data/fact_sales_order_lines.csv") if r["order_date"].startswith("2025-")]
summary = {r["kpi"]:float(r["value"]) for r in load("outputs/kpi_summary.csv")}
assert len(lines) == 15658 == len({r["line_id"] for r in lines})
def complete(r):
    return bool(r["delivered_date"]) and r["delivered_date"] <= r["promised_date"] and int(r["qty_shipped"]) == int(r["qty_ordered"])

for name, sample in [("OTIF %", lines), ("OTIF % Oct-Nov (festive)", [r for r in lines if r["order_date"][5:7] in ("10","11")])]:
    actual = sum(complete(r) for r in sample) / len(sample)
    assert isclose(actual, summary[name])
    print(name, f"{actual:.2%}")
lost = sum((int(r["qty_ordered"])-int(r["qty_shipped"]))*Decimal(r["unit_price"]) for r in lines)
assert lost == Decimal("2976614") == summary["Lost sales (INR)"]
print("Estimated lost sales in INR", lost)
