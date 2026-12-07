"""
charts.py - draws the README charts from the tables written by analysis.py.
Run:  python analysis.py  then  python charts.py   (PNG files go to ../charts)
"""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, FuncFormatter

ROOT = Path(__file__).resolve().parent.parent
OUT, CH = ROOT / "outputs", ROOT / "charts"
CH.mkdir(exist_ok=True)

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
CRITICAL, GREY, INK, INK2, GRID = "#dc3c3d", "#9e9e9e", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlecolor": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "figure.dpi": 110, "savefig.dpi": 160,
})
lakh = FuncFormatter(lambda v, _: f"{v / 1e5:,.0f} L")
FOOT = "Simulated data for a fictional distributor"


def finish(fig, ax, name, title, subtitle):
    ax.set_title(title, loc="left", pad=22)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=INK2, fontsize=9)
    fig.text(0.01, 0.01, FOOT, color=GREY, fontsize=7.5)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(CH / name, bbox_inches="tight")
    plt.close(fig)


kpi = pd.read_csv(OUT / "kpi_summary.csv", index_col=0)["value"]
target = 0.95

# 1. OTIF by month -------------------------------------------------------------------------
m = pd.read_csv(OUT / "otif_by_month.csv")
m["label"] = pd.to_datetime(m.order_date).dt.strftime("%b")
fig, ax = plt.subplots(figsize=(8, 3.8))
ax.axvspan(8.5, 10.5, color="#f5f5f5", zorder=0)
ax.text(9.5, 0.758, "Festive peak", ha="center", color=INK2, fontsize=8.5)
ax.plot(m.label, m.otif, color=BLUE, lw=2, marker="o", ms=5, zorder=3)
ax.axhline(target, color=GREY, lw=1.2, ls="--")
ax.text(-0.1, target + 0.004, "Target 95%", ha="left", color=INK2, fontsize=8.5)
low = m.otif.idxmin()
ax.annotate(f"{m.otif[low]:.1%}", (low, m.otif[low]), xytext=(0, -16), textcoords="offset points",
            ha="center", color=INK, fontsize=9, fontweight="bold")
ax.set_ylim(0.75, 0.98); ax.yaxis.set_major_formatter(PercentFormatter(1, 0)); ax.grid(axis="x", visible=False)
finish(fig, ax, "01_otif_by_month.png", "OTIF stays below target and drops in Oct-Nov",
       f"Order lines delivered on time and in full, 2025  |  year: {kpi['OTIF %']:.1%}")

# 2. Supplier on-time ------------------------------------------------------------------------
sc = pd.read_csv(OUT / "supplier_scorecard.csv").sort_values("on_time_pct")
colors = [CRITICAL if r == "Action plan" else BLUE for r in sc.rating]
fig, ax = plt.subplots(figsize=(8, 4))
ax.barh(sc.supplier_id, sc.on_time_pct, color=colors, height=0.6, edgecolor="white", linewidth=2)
for y, (v, r, lt, clt) in enumerate(zip(sc.on_time_pct, sc.rating, sc.avg_lead_time, sc.contracted_lead_time_days)):
    note = f"  {v:.0%}" + (f"   Action plan: {lt:.1f}-day actual vs {clt}-day contract" if r == "Action plan" else "")
    ax.text(v, y, note, va="center", color=INK, fontsize=8.5)
ax.set_xlim(0, 1.6); ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
ax.xaxis.set_major_formatter(PercentFormatter(1, 0)); ax.grid(axis="y", visible=False)
finish(fig, ax, "02_supplier_on_time.png", "Two suppliers miss delivery dates far more than the rest",
       "Share of 2025 purchase orders received by the promised date")

# 3. Lost sales by supplier (Pareto) ---------------------------------------------------------
s = pd.read_csv(ROOT / "data" / "fact_sales_order_lines.csv", parse_dates=["order_date"])
p = pd.read_csv(ROOT / "data" / "dim_product.csv")
s = s[s.order_date.dt.year == 2025].merge(p[["sku_id", "supplier_id"]], on="sku_id")
lost = ((s.qty_ordered - s.qty_shipped) * s.unit_price).groupby(s.supplier_id).sum().sort_values()
bad = sc.loc[sc.rating == "Action plan", "supplier_id"].tolist()
fig, ax = plt.subplots(figsize=(8, 4))
ax.barh(lost.index, lost.values, color=[CRITICAL if i in bad else BLUE for i in lost.index], height=0.6,
        edgecolor="white", linewidth=2)
for y, v in enumerate(lost.values):
    ax.text(v, y, f"  {v / lost.sum():.0%}", va="center", color=INK, fontsize=8.5)
ax.xaxis.set_major_formatter(lakh); ax.grid(axis="y", visible=False)
ax.set_xlabel("Lost sales, INR lakh")
finish(fig, ax, "03_lost_sales_by_supplier.png",
       f"{kpi['Share of lost sales from SUP-04/SUP-08 SKUs']:.0%} of lost sales come from SKUs of two suppliers",
       f"Lost sales value in 2025 by the supplier of the SKU  |  total INR {lost.sum() / 1e5:.1f} lakh")

# 4. ABC cumulative curve --------------------------------------------------------------------
abc = pd.read_csv(OUT / "abc_classification.csv")
fig, ax = plt.subplots(figsize=(8, 3.8))
nA, nB = (abc.abc_class == "A").sum(), (abc.abc_class == "B").sum()
ax.axvspan(0.5, nA + 0.5, color="#eef5fd", zorder=0)
ax.axvspan(nA + 0.5, nA + nB + 0.5, color="#f7f7f7", zorder=0)
ax.plot(abc["rank"], abc.cum_share, color=BLUE, lw=2, zorder=3)
for x, lab in ((nA / 2, f"A: {nA} SKUs\n{abc[abc.abc_class == 'A'].share.sum():.0%} of value"),
               (nA + nB / 2, f"B: {nB} SKUs\n{abc[abc.abc_class == 'B'].share.sum():.0%}"),
               (nA + nB + (60 - nA - nB) / 2, f"C: {60 - nA - nB} SKUs\n{abc[abc.abc_class == 'C'].share.sum():.0%}")):
    ax.text(x + 0.5, 0.25, lab, ha="center", color=INK, fontsize=8.5)
ax.set_ylim(0, 1.02); ax.set_xlim(0.5, 60.5); ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
ax.set_xlabel("SKUs ranked by 2025 demand value"); ax.grid(axis="x", visible=False)
finish(fig, ax, "04_abc_curve.png", "A quarter of the SKUs carry two-thirds of the value",
       "Cumulative share of 2025 demand value (ABC classification)")

# 5. Days of supply by class -----------------------------------------------------------------
cs = pd.read_csv(OUT / "abc_class_summary.csv", index_col=0)
fig, ax = plt.subplots(figsize=(6.5, 3.4))
ax.bar(cs.index, cs.days_of_supply, color=BLUE, width=0.5, edgecolor="white", linewidth=2)
for x, (v, so) in enumerate(zip(cs.days_of_supply, cs.stockout_days)):
    ax.text(x, v + 4, f"{v:.0f} days\n{so:.0f} stock-out days", ha="center", color=INK, fontsize=8.5)
ax.set_ylim(0, 290); ax.set_ylabel("Days of supply (Dec 2025)"); ax.grid(axis="x", visible=False)
finish(fig, ax, "05_days_of_supply_by_class.png", "Stock sits in the wrong items",
       "A items run out most often while C items hold about 8 months of stock")

# 6. Forecast back-test ----------------------------------------------------------------------
fc = pd.read_csv(OUT / "forecast_backtest_2025.csv")
fc["label"] = pd.to_datetime(fc.month).dt.strftime("%b")
fig, ax = plt.subplots(figsize=(8, 3.8))
for col, colr, lab in (("actual", BLUE, "Actual"), ("moving_avg_3m", ORANGE,
                       f"3-month moving avg (MAPE {kpi['Forecast MAPE, 3-month moving average']:.1%})"),
                       ("seasonal_index", AQUA, f"Seasonal index (MAPE {kpi['Forecast MAPE, seasonal-index method']:.1%})")):
    ax.plot(fc.label, fc[col], color=colr, lw=2, marker="o", ms=4, label=lab)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}K")); ax.grid(axis="x", visible=False)
ax.set_ylabel("Units ordered")
ax.legend(frameon=False, fontsize=8.5, loc="upper left")
finish(fig, ax, "06_forecast_backtest.png", "A seasonal forecast tracks the festive peak better",
       "Monthly units ordered in 2025 vs forecasts made with earlier months only")
print("charts written to", CH)
