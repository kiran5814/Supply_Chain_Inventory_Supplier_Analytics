"""
generate_data.py
----------------
Builds the simulated two-year dataset (Jan 2024 - Dec 2025) used in this project.

Company: a FICTIONAL consumer-goods distributor with 4 warehouses (Hyderabad, Bengaluru,
Chennai, Mumbai), 60 SKUs in 6 categories and 10 suppliers. Real supply chain data is
confidential, so the data is simulated day by day with a real inventory model:

  * Customer demand  = base rate x warehouse share x month seasonality x 10% yearly growth
                       x weekday pattern, with random order sizes (so demand is "lumpy").
  * Stock is shipped from the warehouse's on-hand stock. If stock runs out, the order is
    shipped short and the unmet quantity is lost (no back-orders).
  * Replenishment uses the company's CURRENT policy (the problem we analyse):
        - reorder when stock + open POs <= 20 days of the last-90-day average demand
        - order 45 days of average demand, but never less than the supplier MOQ
    The same rule is used for every SKU, whatever its value, variability or lead time.
  * Suppliers have a contracted lead time, but two of them (SUP-04, SUP-08) are often late
    and reject more stock at goods-receipt quality checks.
  * Chennai warehouse has a transport problem, so more of its customer deliveries are late.

Run:  python generate_data.py            (writes CSV files to ../data)
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)
OUT = Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(exist_ok=True)

START, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2025-12-31")
DAYS = pd.date_range(START, END, freq="D")

# ------------------------------------------------------------------ warehouses
warehouses = pd.DataFrame({
    "warehouse_id": ["WH-HYD", "WH-BLR", "WH-CHN", "WH-MUM"],
    "warehouse_city": ["Hyderabad", "Bengaluru", "Chennai", "Mumbai"],
    "demand_share": [0.30, 0.28, 0.20, 0.22],
    "late_delivery_prob": [0.05, 0.06, 0.16, 0.07],   # Chennai: transport partner issue
})

# ------------------------------------------------------------------ suppliers
suppliers = pd.DataFrame({
    "supplier_id": [f"SUP-{i:02d}" for i in range(1, 11)],
    "supplier_name": [f"Supplier {i:02d}" for i in range(1, 11)],
    "supplier_city": ["Pune", "Chennai", "Hyderabad", "Delhi", "Ahmedabad",
                      "Bengaluru", "Kolkata", "Ludhiana", "Coimbatore", "Indore"],
    "contracted_lead_time_days": [10, 8, 7, 18, 12, 9, 14, 21, 10, 12],
    "payment_terms_days": [30, 30, 45, 30, 60, 30, 45, 30, 30, 45],
})
SUP_ON_TIME = dict(zip(suppliers.supplier_id, [0.93, 0.95, 0.96, 0.56, 0.90, 0.94, 0.88, 0.62, 0.92, 0.91]))
SUP_REJECT = dict(zip(suppliers.supplier_id, [0.010, 0.008, 0.006, 0.045, 0.015, 0.010, 0.020, 0.055, 0.012, 0.015]))
SUP_LATE_RANGE = {s: ((4, 16) if s in ("SUP-04", "SUP-08") else (1, 5)) for s in suppliers.supplier_id}

# ------------------------------------------------------------------ products
CATS = {
    "Personal Care": (["Herbal Shampoo 340ml", "Aloe Face Wash 150ml", "Neem Soap 4x125g", "Coconut Hair Oil 500ml",
                       "Fluoride Toothpaste 200g", "Body Lotion 400ml", "Talc Powder 300g", "Deodorant Spray 150ml",
                       "Hand Wash Refill 750ml", "Shaving Foam 200g"], (60, 350)),
    "Home Care": (["Detergent Powder 4kg", "Liquid Detergent 2L", "Dishwash Gel 750ml", "Floor Cleaner 2L",
                   "Toilet Cleaner 1L", "Glass Cleaner 500ml", "Fabric Softener 1L", "Dish Bar 3x200g",
                   "Mosquito Repellent Refill", "Air Freshener 240ml"], (80, 600)),
    "Packaged Foods": (["Basmati Rice 5kg", "Atta Whole Wheat 10kg", "Instant Noodles 12-pack", "Cooking Oil 5L",
                        "Toor Dal 1kg", "Breakfast Oats 1kg", "Tomato Ketchup 1kg", "Biscuits Family Pack",
                        "Spice Mix Masala 500g", "Sugar 5kg"], (90, 950)),
    "Beverages": (["Tea Premium 1kg", "Instant Coffee 200g", "Fruit Juice 1L x6", "Health Drink 1kg",
                   "Packaged Water 1L x12", "Soft Drink 2L x6", "Green Tea 100 bags", "Energy Drink 250ml x6",
                   "Buttermilk 200ml x12", "Lemon Squash 750ml"], (120, 700)),
    "Kitchen Appliances": (["Mixer Grinder 750W", "Electric Kettle 1.5L", "Induction Cooktop", "Pressure Cooker 5L",
                            "Non-stick Tawa", "Sandwich Maker", "Hand Blender 300W", "Rice Cooker 1.8L",
                            "Steel Water Bottle 1L", "Gas Lighter"], (150, 3800)),
    "Electrical & Lighting": (["LED Bulb 9W x4", "LED Batten 20W", "Extension Board 4-socket", "Ceiling Fan 1200mm",
                               "Table Lamp LED", "Emergency Light", "AA Batteries 10-pack", "Smart Plug 16A",
                               "Wall Switch Set", "LED Strip 5m"], (120, 2600)),
}
rows, sku_n = [], 0
for ci, (cat, (names, (p_lo, p_hi))) in enumerate(CATS.items()):
    for j, nm in enumerate(names):
        sku_n += 1
        price = float(np.round(rng.uniform(p_lo, p_hi), 0))
        rows.append({"sku_id": f"SKU-{sku_n:03d}", "product_name": nm, "category": cat,
                     "supplier_id": f"SUP-{((ci * 10 + j) % 10) + 1:02d}",
                     "unit_price": price,
                     "unit_cost": float(np.round(price * rng.uniform(0.62, 0.75), 2))})
products = pd.DataFrame(rows)

# Demand: a few SKUs sell a lot (Pareto). Cheaper items sell more units.
raw = rng.lognormal(mean=0.0, sigma=1.0, size=len(products))
base_value = np.sort(raw)[::-1]                      # daily sales value weight, sorted
order = rng.permutation(len(products))               # random SKU gets each weight
daily_value = np.empty(len(products)); daily_value[order] = base_value
# make sure several high-value SKUs come from the two unreliable suppliers
bad = products.index[products.supplier_id.isin(["SUP-04", "SUP-08"])].to_numpy()
top_slots = np.argsort(-daily_value)[:12]
for k, idx in enumerate(bad[:3]):                    # swap 3 of their SKUs into the top 12
    tgt = top_slots[[1, 4, 7][k]]
    daily_value[idx], daily_value[tgt] = daily_value[tgt], daily_value[idx]
SCALE = 26000.0                                      # total daily sales value (INR) all SKUs, all WHs, start
products["base_daily_units"] = np.maximum(0.4, daily_value / daily_value.sum() * SCALE * 5.5 / products.unit_price)
products["demand_cv"] = np.round(rng.uniform(0.35, 0.9, len(products)), 2)
cat_moq = {"Personal Care": 300, "Home Care": 250, "Packaged Foods": 200, "Beverages": 300,
           "Kitchen Appliances": 40, "Electrical & Lighting": 60}
products["moq_units"] = products.category.map(cat_moq)
products["case_pack"] = products.category.map({"Personal Care": 24, "Home Care": 12, "Packaged Foods": 10,
                                               "Beverages": 12, "Kitchen Appliances": 2, "Electrical & Lighting": 6})

# ------------------------------------------------------------------ customers
cust_rows = []
for w in warehouses.itertuples():
    for k in range(30):
        cust_rows.append({"customer_id": f"CUST-{len(cust_rows) + 1:03d}",
                          "customer_type": rng.choice(["Supermarket", "Kirana Store", "Modern Trade", "E-commerce"],
                                                      p=[0.30, 0.40, 0.18, 0.12]),
                          "warehouse_id": w.warehouse_id})
customers = pd.DataFrame(cust_rows)
cust_by_wh = {w: customers.loc[customers.warehouse_id == w, "customer_id"].to_numpy() for w in warehouses.warehouse_id}
cust_weight = {w: rng.dirichlet(np.ones(30) * 0.8) for w in warehouses.warehouse_id}

# ------------------------------------------------------------------ demand patterns
SEASON = {1: 0.90, 2: 0.88, 3: 0.95, 4: 1.00, 5: 1.04, 6: 0.98, 7: 0.93, 8: 0.98, 9: 1.06, 10: 1.32, 11: 1.26, 12: 1.04}
BEV_SUMMER = {4: 1.25, 5: 1.35, 6: 1.20}
WEEKDAY = [1.05, 1.0, 1.0, 1.02, 1.08, 1.10, 0.35]     # Mon..Sun
LINE_SIZE_DAYS = 6.0                                  # average order line = ~6 days of a SKU's demand at a WH


def seasonal(cat, d):
    m = SEASON[d.month] * (BEV_SUMMER.get(d.month, 1.0) if cat == "Beverages" else 1.0)
    growth = 1.10 ** ((d - START).days / 365.0)
    return m * growth * WEEKDAY[d.weekday()]


# ------------------------------------------------------------------ simulation
sup_lt = dict(zip(suppliers.supplier_id, suppliers.contracted_lead_time_days))
sales, pos, inv_daily = [], [], []
po_seq, line_seq = 0, 0

state = {}
for p in products.itertuples():
    for w in warehouses.itertuples():
        mu = p.base_daily_units * w.demand_share
        state[(p.sku_id, w.warehouse_id)] = {
            "on_hand": int(round(mu * 35)), "pipeline": [],       # pipeline: list of PO dicts
            "hist": [mu] * 90, "mu": mu}

prod_idx = {r.sku_id: r for r in products.itertuples()}
WH_LATE = dict(zip(warehouses.warehouse_id, warehouses.late_delivery_prob))
for d in DAYS:
    for (sku, wh), st in state.items():
        p = prod_idx[sku]
        # 1) receive POs arriving today
        arrived = [po for po in st["pipeline"] if po["received_date"] == d]
        for po in arrived:
            st["on_hand"] += po["qty_received"]
        st["pipeline"] = [po for po in st["pipeline"] if po["received_date"] != d]

        # 2) customer orders today
        mu_today = st["mu"] * seasonal(p.category, d)
        line_mean = max(1.0, st["mu"] * LINE_SIZE_DAYS)
        n_lines = rng.poisson(mu_today / line_mean)
        demand_today = 0
        wprob = WH_LATE[wh]
        for _ in range(n_lines):
            k = 1.0 / (p.demand_cv ** 2)
            qty = max(1, int(round(rng.gamma(k, line_mean / k))))
            shipped = min(qty, st["on_hand"])
            st["on_hand"] -= shipped
            demand_today += qty
            line_seq += 1
            promised = d + pd.Timedelta(days=2)
            if shipped > 0:
                late_p = wprob + (0.08 if d.month in (10, 11) else 0.0)
                transit = int(rng.integers(1, 3))
                if rng.random() < late_p:
                    transit += int(rng.integers(1, 5))
                delivered = d + pd.Timedelta(days=transit)
            else:
                delivered = pd.NaT
            cust = rng.choice(cust_by_wh[wh], p=cust_weight[wh])
            sales.append((line_seq, d, cust, wh, sku, qty, shipped, promised, delivered, p.unit_price))
        st["hist"] = st["hist"][1:] + [demand_today]

        # 3) replenishment - CURRENT policy (same for every SKU)
        avg90 = float(np.mean(st["hist"]))
        on_order = sum(po["qty_ordered"] for po in st["pipeline"])
        if st["on_hand"] + on_order <= avg90 * 20:
            qty = max(int(p.moq_units), int(np.ceil(avg90 * 45)))
            qty = int(np.ceil(qty / p.case_pack) * p.case_pack)
            sup = p.supplier_id
            lt = sup_lt[sup]
            if rng.random() < SUP_ON_TIME[sup]:
                actual = lt + int(rng.integers(-1, 1))
            else:
                lo, hi = SUP_LATE_RANGE[sup]
                actual = lt + int(rng.integers(lo, hi))
            rejected = int(rng.binomial(qty, SUP_REJECT[sup]))
            po_seq += 1
            po = {"po_id": f"PO-{po_seq:05d}", "po_date": d, "supplier_id": sup, "sku_id": sku,
                  "warehouse_id": wh, "qty_ordered": qty, "unit_cost": p.unit_cost,
                  "promised_date": d + pd.Timedelta(days=lt),
                  "received_date": d + pd.Timedelta(days=actual),
                  "qty_received": qty - rejected, "qty_rejected": rejected}
            st["pipeline"].append(po)
            pos.append(po)
        inv_daily.append((d, wh, sku, st["on_hand"]))

# ------------------------------------------------------------------ tables
sales_df = pd.DataFrame(sales, columns=["line_id", "order_date", "customer_id", "warehouse_id", "sku_id",
                                        "qty_ordered", "qty_shipped", "promised_date", "delivered_date",
                                        "unit_price"])
# group lines into customer orders (same customer, warehouse and day)
key = sales_df.order_date.dt.strftime("%Y%m%d") + "|" + sales_df.customer_id
sales_df.insert(1, "order_id", "SO-" + pd.Series(pd.factorize(key)[0] + 1, index=sales_df.index).astype(str).str.zfill(6))
sales_df["line_id"] = "SL-" + sales_df.line_id.astype(str).str.zfill(6)

po_df = pd.DataFrame(pos)
open_mask = po_df.received_date > END
po_df.loc[open_mask, ["received_date"]] = pd.NaT
po_df.loc[open_mask, ["qty_received", "qty_rejected"]] = np.nan
po_df["po_status"] = np.where(open_mask, "Open", "Received")

inv = pd.DataFrame(inv_daily, columns=["date", "warehouse_id", "sku_id", "closing_qty"])
inv["month"] = inv.date.dt.to_period("M")
recv = po_df.dropna(subset=["received_date"]).assign(month=lambda x: x.received_date.dt.to_period("M")) \
    .groupby(["month", "warehouse_id", "sku_id"]).qty_received.sum()
ship = sales_df.assign(month=sales_df.order_date.dt.to_period("M")) \
    .groupby(["month", "warehouse_id", "sku_id"]).qty_shipped.sum()
g = inv.groupby(["month", "warehouse_id", "sku_id"])
inv_m = pd.DataFrame({
    "closing_qty": g.closing_qty.last(),
    "avg_on_hand_qty": g.closing_qty.mean().round(1),
    "stockout_days": g.closing_qty.apply(lambda s: int((s == 0).sum())),
}).join(recv.rename("received_qty")).join(ship.rename("shipped_qty")).fillna(0).reset_index()
inv_m["received_qty"] = inv_m.received_qty.astype(int)
inv_m["shipped_qty"] = inv_m.shipped_qty.astype(int)
inv_m["opening_qty"] = inv_m.closing_qty - inv_m.received_qty + inv_m.shipped_qty
inv_m["month"] = inv_m.month.dt.to_timestamp().dt.strftime("%Y-%m-01")
inv_m = inv_m.rename(columns={"month": "snapshot_month"})
inv_m = inv_m.merge(products[["sku_id", "unit_cost"]], on="sku_id")
inv_m["closing_value"] = (inv_m.closing_qty * inv_m.unit_cost).round(2)
inv_m = inv_m[["snapshot_month", "warehouse_id", "sku_id", "opening_qty", "received_qty", "shipped_qty", "closing_qty",
               "avg_on_hand_qty", "stockout_days", "unit_cost", "closing_value"]]

# ------------------------------------------------------------------ write
fmt = lambda s: s.dt.strftime("%Y-%m-%d")
for c in ["order_date", "promised_date", "delivered_date"]:
    sales_df[c] = fmt(sales_df[c])
for c in ["po_date", "promised_date", "received_date"]:
    po_df[c] = fmt(po_df[c])
po_df["qty_received"] = po_df.qty_received.astype("Int64")
po_df["qty_rejected"] = po_df.qty_rejected.astype("Int64")

products_out = products[["sku_id", "product_name", "category", "supplier_id", "unit_price", "unit_cost",
                         "moq_units", "case_pack"]]
products_out.to_csv(OUT / "dim_product.csv", index=False)
suppliers.to_csv(OUT / "dim_supplier.csv", index=False)
warehouses[["warehouse_id", "warehouse_city"]].to_csv(OUT / "dim_warehouse.csv", index=False)
customers.to_csv(OUT / "dim_customer.csv", index=False)
sales_df.to_csv(OUT / "fact_sales_order_lines.csv", index=False)
po_df[["po_id", "po_date", "supplier_id", "sku_id", "warehouse_id", "qty_ordered", "unit_cost", "promised_date",
       "received_date", "qty_received", "qty_rejected", "po_status"]].to_csv(OUT / "fact_purchase_orders.csv", index=False)
inv_m.to_csv(OUT / "fact_inventory_monthly.csv", index=False)
cal = pd.DataFrame({"date": DAYS})
cal["year"] = cal.date.dt.year
cal["quarter"] = "Q" + cal.date.dt.quarter.astype(str)
cal["month_number"] = cal.date.dt.month
cal["month_name"] = cal.date.dt.strftime("%b")
cal["month_start"] = cal.date.dt.strftime("%Y-%m-01")
cal["weekday_name"] = cal.date.dt.strftime("%a")
cal["is_festive_season"] = cal.month_number.isin([10, 11]).map({True: "Yes", False: "No"})
cal["date"] = cal.date.dt.strftime("%Y-%m-%d")
cal.to_csv(OUT / "dim_date.csv", index=False)
print("sales lines", len(sales_df), "| POs", len(po_df), "| inventory rows", len(inv_m))
