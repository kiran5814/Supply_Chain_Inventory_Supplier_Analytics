"""
analysis.py
-----------
Calculates every KPI used in the project for the analysis year 2025 (2024 = history).
Writes result tables to ../outputs. The same numbers are rebuilt with formulas in the
Excel workbook and with queries in the SQL scripts, so each tool checks the others.

Run:  python analysis.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "outputs"
OUT.mkdir(exist_ok=True)

YEAR = 2025
OTIF_TARGET = 0.95
Z = {"A": 2.05, "B": 1.65, "C": 1.28}          # service level 98% / 95% / 90%
ORDER_COST = 1500.0                             # INR per purchase order (admin + freight + receiving)
HOLDING_RATE = 0.20                             # 20% of unit cost per year

# ------------------------------------------------------------------ load
sales = pd.read_csv(DATA / "fact_sales_order_lines.csv", parse_dates=["order_date", "promised_date", "delivered_date"])
po = pd.read_csv(DATA / "fact_purchase_orders.csv", parse_dates=["po_date", "promised_date", "received_date"])
inv = pd.read_csv(DATA / "fact_inventory_monthly.csv", parse_dates=["snapshot_month"])
prod = pd.read_csv(DATA / "dim_product.csv")
sup = pd.read_csv(DATA / "dim_supplier.csv")

# ------------------------------------------------------------------ 1. customer service (OTIF, fill rate)
sales["on_time"] = sales.delivered_date.notna() & (sales.delivered_date <= sales.promised_date)
sales["in_full"] = sales.qty_shipped == sales.qty_ordered
sales["otif"] = sales.on_time & sales.in_full
sales["demand_value"] = sales.qty_ordered * sales.unit_price
sales["revenue"] = sales.qty_shipped * sales.unit_price
sales["lost_sales_value"] = (sales.qty_ordered - sales.qty_shipped) * sales.unit_price
s = sales[sales.order_date.dt.year == YEAR].copy()

kpi = {
    "Order lines (2025)": len(s),
    "OTIF %": s.otif.mean(),
    "On-time %": s.on_time.mean(),
    "In-full %": s.in_full.mean(),
    "Fill rate % (units)": s.qty_shipped.sum() / s.qty_ordered.sum(),
    "Revenue (INR)": s.revenue.sum(),
    "Lost sales (INR)": s.lost_sales_value.sum(),
}
otif_wh = s.groupby("warehouse_id")[["otif", "on_time", "in_full"]].mean()
otif_month = s.groupby(s.order_date.dt.strftime("%Y-%m")).otif.mean()
kpi["OTIF % Oct-Nov (festive)"] = s[s.order_date.dt.month.isin([10, 11])].otif.mean()
kpi["OTIF % rest of year"] = s[~s.order_date.dt.month.isin([10, 11])].otif.mean()

# ------------------------------------------------------------------ 2. supplier scorecard (POs placed in 2025 and received)
r = po[(po.po_date.dt.year == YEAR) & (po.po_status == "Received")].copy()
r["on_time"] = r.received_date <= r.promised_date
r["delay_days"] = (r.received_date - r.promised_date).dt.days.clip(lower=0)
r["lead_time_days"] = (r.received_date - r.po_date).dt.days
sc = r.groupby("supplier_id").agg(
    po_count=("po_id", "count"), on_time_pct=("on_time", "mean"),
    avg_delay_days=("delay_days", "mean"), avg_lead_time=("lead_time_days", "mean"),
    lead_time_sd=("lead_time_days", "std"),
    qty_received=("qty_received", "sum"), qty_rejected=("qty_rejected", "sum"))
sc["rejection_pct"] = sc.qty_rejected / (sc.qty_received + sc.qty_rejected)
sc = sup.set_index("supplier_id")[["contracted_lead_time_days"]].join(sc)
# weighted score: 60% on-time, 25% quality, 15% lead-time reliability
sc["score"] = (0.60 * sc.on_time_pct + 0.25 * (1 - sc.rejection_pct / 0.06).clip(0, 1)
               + 0.15 * (1 - sc.lead_time_sd / 6).clip(0, 1)) * 100
sc["rating"] = np.select([sc.score >= 85, sc.score >= 70], ["Preferred", "Watch"], "Action plan")
spend = (r.qty_ordered * r.unit_cost).groupby(r.supplier_id).sum()
sc["po_value_inr"] = spend

# ------------------------------------------------------------------ 3. ABC classification (2025 demand value)
abc = s.groupby("sku_id").demand_value.sum().sort_values(ascending=False).to_frame()
abc["share"] = abc.demand_value / abc.demand_value.sum()
abc["cum_share"] = abc.share.cumsum()
abc["abc_class"] = np.where(abc.cum_share <= 0.70, "A", np.where(abc.cum_share <= 0.90, "B", "C"))
abc["rank"] = range(1, len(abc) + 1)
abc = abc.join(prod.set_index("sku_id")[["product_name", "category", "supplier_id"]])
cls = abc.abc_class

s["abc_class"] = s.sku_id.map(cls)
class_summary = s.groupby("abc_class").agg(sku_count=("sku_id", "nunique"), demand_value=("demand_value", "sum"),
                                           lost_sales=("lost_sales_value", "sum"))
class_summary["demand_share"] = class_summary.demand_value / class_summary.demand_value.sum()

# ------------------------------------------------------------------ 4. inventory health
inv["abc_class"] = inv.sku_id.map(cls)
inv["avg_value"] = inv.avg_on_hand_qty * inv.unit_cost
i = inv[inv.snapshot_month.dt.year == YEAR]
cogs = (s.qty_shipped * s.sku_id.map(prod.set_index("sku_id").unit_cost)).sum()
avg_inv_value = i.groupby("snapshot_month").avg_value.sum().mean()
kpi["COGS (INR)"] = cogs
kpi["Average inventory value (INR)"] = avg_inv_value
kpi["Inventory turnover (x)"] = cogs / avg_inv_value
kpi["Days inventory outstanding"] = 365 * avg_inv_value / cogs
class_summary["stockout_days"] = i.groupby("abc_class").stockout_days.sum()
dec = i[i.snapshot_month == f"{YEAR}-12-01"]
s["demand_cost"] = s.qty_ordered * s.sku_id.map(prod.set_index("sku_id").unit_cost)
class_summary["closing_inventory_value"] = dec.groupby("abc_class").closing_value.sum()
class_summary["days_of_supply"] = class_summary.closing_inventory_value / (s.groupby("abc_class").demand_cost.sum() / 365)
kpi["Stock-out days, A items"] = class_summary.loc["A", "stockout_days"]
kpi["Lost sales share from A items"] = class_summary.loc["A", "lost_sales"] / class_summary.lost_sales.sum()
bad = ["SUP-04", "SUP-08"]
bad_skus = prod[prod.supplier_id.isin(bad)].sku_id
kpi["Lost sales from SUP-04/SUP-08 SKUs (INR)"] = s[s.sku_id.isin(bad_skus)].lost_sales_value.sum()
kpi["Share of lost sales from SUP-04/SUP-08 SKUs"] = kpi["Lost sales from SUP-04/SUP-08 SKUs (INR)"] / s.lost_sales_value.sum()

# ------------------------------------------------------------------ 5. demand stats per SKU x warehouse (daily, incl. zero days)
days = pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31")
daily = s.groupby(["sku_id", "warehouse_id", "order_date"]).qty_ordered.sum().unstack("order_date") \
    .reindex(columns=days, fill_value=0).fillna(0)
full_idx = pd.MultiIndex.from_product([prod.sku_id, sorted(s.warehouse_id.unique())], names=["sku_id", "warehouse_id"])
daily = daily.reindex(full_idx, fill_value=0)
stats = pd.DataFrame({"avg_daily_demand": daily.mean(axis=1), "sd_daily_demand": daily.std(axis=1, ddof=1)})

# ------------------------------------------------------------------ 6. reorder planner (recommended policy)
plan = stats.reset_index().merge(prod[["sku_id", "product_name", "supplier_id", "unit_cost", "moq_units", "case_pack"]],
                                 on="sku_id")
plan["abc_class"] = plan.sku_id.map(cls)
plan = plan.merge(sc[["avg_lead_time", "lead_time_sd"]].reset_index(), on="supplier_id")
plan["z"] = plan.abc_class.map(Z)
d, sd, lt, ltsd = plan.avg_daily_demand, plan.sd_daily_demand, plan.avg_lead_time, plan.lead_time_sd
plan["safety_stock"] = plan.z * np.sqrt(lt * sd ** 2 + d ** 2 * ltsd ** 2)
plan["reorder_point"] = d * lt + plan.safety_stock
plan["current_reorder_point"] = d * 20
plan["annual_demand"] = d * 365
plan["eoq"] = np.sqrt(2 * plan.annual_demand * ORDER_COST / (HOLDING_RATE * plan.unit_cost))
plan["order_qty"] = np.ceil(np.maximum(plan.eoq, plan.moq_units) / plan.case_pack) * plan.case_pack
plan["moq_bound"] = plan.moq_units > plan.eoq
plan["target_avg_stock"] = plan.safety_stock + plan.order_qty / 2
cur = i.groupby(["sku_id", "warehouse_id"]).avg_on_hand_qty.mean().rename("current_avg_stock")
plan = plan.merge(cur.reset_index(), on=["sku_id", "warehouse_id"])
plan["stock_gap_value"] = (plan.current_avg_stock - plan.target_avg_stock) * plan.unit_cost
plan["moq_extra_value"] = np.where(plan.moq_bound, (plan.order_qty - plan.eoq) / 2 * plan.unit_cost, 0)

cls_val = plan.assign(cur=plan.current_avg_stock * plan.unit_cost, tgt=plan.target_avg_stock * plan.unit_cost) \
    .groupby("abc_class")[["cur", "tgt", "moq_extra_value"]].sum()
kpi["A items: current average stock (INR)"] = cls_val.loc["A", "cur"]
kpi["A items: target average stock (INR)"] = cls_val.loc["A", "tgt"]
kpi["A items: extra stock needed (INR)"] = cls_val.loc["A", "tgt"] - cls_val.loc["A", "cur"]
kpi["A items: yearly carrying cost of extra stock @20% (INR)"] = kpi["A items: extra stock needed (INR)"] * HOLDING_RATE
uc = s.sku_id.map(prod.set_index("sku_id").unit_cost)
s["lost_margin"] = (s.qty_ordered - s.qty_shipped) * (s.unit_price - uc)
kpi["A items: gross margin lost to stock-outs 2025 (INR)"] = s.loc[s.abc_class == "A", "lost_margin"].sum()
kpi["Planner rows MOQ-bound (of 240)"] = int(plan.moq_bound.sum())
kpi["Average stock forced by MOQs (INR)"] = plan.moq_extra_value.sum()
kpi["MOQ-forced stock as % of average inventory"] = plan.moq_extra_value.sum() / avg_inv_value
kpi["Yearly carrying cost of MOQ-forced stock @20% (INR)"] = plan.moq_extra_value.sum() * HOLDING_RATE
sc["lead_time_above_20d_cover"] = sc.avg_lead_time > 20

# ------------------------------------------------------------------ 7. demand forecast (monthly units, all SKUs)
m = sales.groupby(sales.order_date.dt.to_period("M")).qty_ordered.sum()
m.index = m.index.astype(str)
a24 = m[m.index.str.startswith("2024")].to_numpy()
a25 = m[m.index.str.startswith("2025")].to_numpy()
ma3, seas = [], []
allv = np.concatenate([a24, a25])
for k in range(12):
    ma3.append(allv[12 + k - 3:12 + k].mean())
    g = a25[:k].sum() / a24[:k].sum() if k > 0 else 1.0
    seas.append(a24[k] * g)
fc = pd.DataFrame({"month": [f"2025-{k + 1:02d}" for k in range(12)], "actual": a25,
                   "moving_avg_3m": np.round(ma3, 0), "seasonal_index": np.round(seas, 0)})
ev = fc.iloc[1:]                                  # Feb-Dec (Jan has no year-to-date growth yet)
mape = lambda f: float(np.mean(np.abs(ev.actual - f) / ev.actual))
kpi["Forecast MAPE, 3-month moving average"] = mape(ev.moving_avg_3m)
kpi["Forecast MAPE, seasonal-index method"] = mape(ev.seasonal_index)
growth = a25.sum() / a24.sum()
fc26 = pd.DataFrame({"month": ["2026-01", "2026-02", "2026-03"],
                     "seasonal_index": np.round(a25[:3] * growth, 0),
                     "moving_avg_3m": [round(a25[-3:].mean())] * 3})
kpi["YoY unit growth 2025 vs 2024"] = growth - 1

# ------------------------------------------------------------------ write
pd.Series(kpi, name="value").to_csv(OUT / "kpi_summary.csv", index_label="kpi")
otif_wh.to_csv(OUT / "otif_by_warehouse.csv")
otif_month.to_csv(OUT / "otif_by_month.csv")
sc.round(4).to_csv(OUT / "supplier_scorecard.csv")
abc.round(4).to_csv(OUT / "abc_classification.csv")
class_summary.join(cls_val).round(2).to_csv(OUT / "abc_class_summary.csv")
stats.round(3).to_csv(OUT / "sku_wh_demand_stats_2025.csv")
plan.round(2).to_csv(OUT / "reorder_plan.csv", index=False)
fc.to_csv(OUT / "forecast_backtest_2025.csv", index=False)
fc26.to_csv(OUT / "forecast_2026_q1.csv", index=False)

if __name__ == "__main__":
    pd.set_option("display.width", 160)
    for k, v in kpi.items():
        print(f"{k:55s} {v:,.4f}" if isinstance(v, float) else f"{k:55s} {v:,}")
    print(otif_wh.round(3)); print(sc.round(3)); print(class_summary.round(3)); print(fc); print(fc26)
