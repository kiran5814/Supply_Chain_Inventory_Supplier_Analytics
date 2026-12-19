# Supply chain analytics | Inventory and supplier performance

**Python · SQL Server · Excel and VBA · Power BI design**

Why did a simulated distributor miss its service target while holding 82 days of inventory? I compared delivery timing, supplier reliability and stock availability across 60 SKUs and four warehouses. The results suggest testing stock reallocation before increasing every reorder point.

![Inventory dashboard](charts/00_excel_dashboard.png)

| 2025 result | What it means for a planner |
|---|---|
| 88.50% OTIF across 15,658 order lines | Delivery on time and in full missed the 95% target by 6.50 percentage points. |
| 81.73% OTIF in October and November | Review lead times and demand assumptions ahead of the seasonal peak. |
| ₹2,976,614 estimated lost sales | Short units × price, assuming unmet orders are lost. This measures exposure under the simulation. |
| 62.93% of estimated losses on SKUs linked to SUP-04 and SUP-08 | Investigate those suppliers first. The share alone does not establish causation. |

[Excel planner](excel/SCM_Inventory_Supplier_Analytics.xlsx) · [KPI calculations](python/analysis.py) · [SQL analysis](sql/04_kpi_analysis.sql) · [Supplier scorecard](outputs/supplier_scorecard.csv) · [Power BI guide](powerbi/POWER_BI_GUIDE.md)

Run `python verify.py` with standard Python 3 to check the saved service and loss metrics without regenerating data. The Power BI deliverable is a build guide. The optional VBA module is separate from the macro-free workbook.

## 1. Business problem (Define)

| | |
|---|---|
| **Problem statement** | In 2025, only **88.5%** of customer order lines were delivered on time and in full (OTIF), against a **95%** target. Stock-outs cost **INR 29.8 lakh** of lost sales (5.3% of revenue), while the company still held **82 days** of inventory on average. |
| **Goal** | Reach 95% OTIF and halve lost sales without increasing total inventory. |
| **Scope** | 4 warehouses (Hyderabad, Bengaluru, Chennai, Mumbai), 60 SKUs in 6 categories, 10 suppliers, Jan 2024 – Dec 2025 (2025 analysed, 2024 used as history). |
| **Stakeholders** | Supply planning, procurement, warehouse/logistics, finance. |

## 2. Dataset

The data is **simulated** with [`python/generate_data.py`](python/generate_data.py). The script runs a day-by-day inventory model. Customer demand has seasonality (Diwali peak in Oct–Nov, summer peak for beverages), 10% yearly growth and lumpy order sizes. Warehouses ship from on-hand stock and lose the sale when they run out. Stock is replenished with the company's **current rule** (reorder at 20 days of average demand, order 45 days or the supplier MOQ, whichever is larger). Suppliers have contracted lead times, and two of them are unreliable.

| Table | Rows | Grain |
|---|---:|---|
| `fact_sales_order_lines` | 30,033 | one customer order line: ordered vs shipped quantity, promised vs delivered date |
| `fact_purchase_orders` | 1,296 | one PO line to a supplier: promised vs received date, accepted vs rejected quantity |
| `fact_inventory_monthly` | 5,760 | month x warehouse x SKU: opening, receipts, shipments, closing, average stock, stock-out days |
| `dim_product` | 60 | category, supplier, price, cost, MOQ, case pack |
| `dim_supplier` | 10 | city, contracted lead time, payment terms |
| `dim_warehouse`, `dim_customer`, `dim_date` | 4 / 120 / 731 | lookups and calendar (festive-season flag) |

## 3. Approach: Lean Six Sigma DMAIC

| Phase | What I did | Tool |
|---|---|---|
| **Define** | Problem statement, SMART goal, SIPOC of the order-to-delivery process | README |
| **Measure** | Baseline KPIs: OTIF, fill rate, lost sales, supplier on-time %, lead time, turnover, days of supply | SQL, Excel, Python |
| **Analyze** | Pareto of lost sales, ABC classification, supplier scorecard, 5 Whys | SQL window functions, Excel |
| **Improve** | Class-based safety stock and reorder points, EOQ vs MOQ, seasonal forecast | Excel Reorder Planner, Forecast |
| **Control** | Dashboard, weekly VBA report that logs KPIs and flags SKUs to reorder | Excel + VBA, Power BI |

Every key number is computed three ways (Python, SQL and Excel formulas) and they match. That is how the model was validated.

**SIPOC (order-to-delivery):** Suppliers (10 vendors) → Inputs (POs, forecasts, stock) → Process (forecast → reorder → receive → store → pick → ship) → Outputs (delivered orders, invoices) → Customers (supermarkets, kirana stores, modern trade, e-commerce).

## 4. Key findings (Measure & Analyze)

### 4.1 Service drops in the festive season and in Chennai
![OTIF by month](charts/01_otif_by_month.png)

- OTIF was **88.5%** for the year. It fell to **81.7%** in Oct–Nov (low of 80.6% in October) against 90.3% in the rest of the year.
- Most failures are **late** deliveries (on-time 89.4%), not short ones (in-full 97.1%).
- **Chennai** has the lowest on-time rate (**84.4%** vs 89.7–92.0% in the other warehouses), which points to its transport partner.

### 4.2 Two suppliers account for most of the exposure
![Supplier on-time](charts/02_supplier_on_time.png)
![Lost sales by supplier](charts/03_lost_sales_by_supplier.png)

| Supplier | On-time | Actual vs contracted lead time | Lead-time SD | Rejections | Score | Rating |
|---|---:|---:|---:|---:|---:|---|
| SUP-04 | 52.1% | 22.4 vs 18 days | 5.7 days | 4.2% | 39.5 | Action plan |
| SUP-08 | 66.7% | 24.5 vs 21 days | 6.0 days | 5.2% | 43.2 | Action plan |
| Other 8 | 86–100% | within 1 day of contract | 0.5–1.3 days | 0.6–2.2% | 80–96 | Preferred / Watch |

The 12 SKUs bought from SUP-04 and SUP-08 cause **63% of all lost sales (INR 18.7 lakh)**.

**5 Whys: why do A items run out?**
1. Why did SKU-004 (Coconut Hair Oil) stock out? → The replenishment PO arrived after the stock was gone.
2. Why? → The PO was placed when 20 days of stock were left, but SUP-04 took **22.4 days** on average.
3. Why is 20 days used? → One reorder rule (20 days of cover) is applied to every SKU.
4. Why one rule for all? → Reorder points were never linked to each supplier's real lead time or each SKU's demand variability.
5. Why not? → There was no supplier scorecard or lead-time tracking. **Root cause: reorder points ignore actual lead time and variability.**

### 4.3 Stock sits in the wrong items
![ABC curve](charts/04_abc_curve.png)
![Days of supply](charts/05_days_of_supply_by_class.png)

| Class | SKUs | Share of demand value | Share of lost sales | Stock-out days | Days of supply (Dec) |
|---|---:|---:|---:|---:|---:|
| A | 15 | 69% | 90% | 953 | 52 |
| B | 20 | 21% | 7% | 431 | 142 |
| C | 25 | 10% | 3% | 371 | 232 |

- A items run out most often, while C items hold almost 8 months of stock.
- The C-item overstock comes from **supplier MOQs**: 153 of the 240 SKU x warehouse rows must order more than the economic order quantity. **INR 27.6 lakh (32% of average inventory)** is held only because of MOQs.
- Inventory turnover is **4.4x** (82 days of inventory) on INR 87.5 lakh of average stock.

### 4.4 The forecast misses the festive peak
![Forecast back-test](charts/06_forecast_backtest.png)

The current rule uses a trailing average, so it reacts to the Oct–Nov peak after it has started. A **seasonal-index forecast** (same month last year x year-to-date growth) cut forecast error (MAPE) from **14.0% to 9.7%** in a 2025 back-test. Demand grew 11.0% year on year.

## 5. Recommendations (Improve)

| # | Action | Evidence | Impact |
|---|---|---|---|
| 1 | **Set reorder points per SKU x warehouse** with safety stock = z x √(LT x σd² + d² x σLT²), using service levels by class (A 98%, B 95%, C 90%) | 20-day rule is shorter than the real lead time of SUP-04/SUP-08 | A items need INR 9.6 lakh more average stock (INR 1.9 lakh a year to carry) against **INR 8.6 lakh of gross margin lost** on A items in 2025. It pays back if it prevents 22% of those stock-outs. Example: SKU-004 in Hyderabad should reorder at 699 units, not 258. |
| 2 | **Supplier action plans for SUP-04 and SUP-08**: weekly lead-time review, penalty clause, dual-source the 4 A items they supply | 63% of lost sales; on-time 52% and 67% | If both meet their contract, safety stock falls by INR 1.25 lakh (Excel scenario switch) and the root cause of most A-item stock-outs goes away |
| 3 | **Renegotiate MOQs or consolidate orders across the 4 warehouses** for B and C items | 153 MOQ-bound rows; C items at 232 days of supply | Up to INR 27.6 lakh of inventory released, about **INR 5.5 lakh a year** of carrying cost |
| 4 | **Use the seasonal forecast** and build stock for Oct–Nov from September | MAPE 9.7% vs 14.0%; OTIF 81.7% in the festive months | Protects the peak months, which carry the highest demand |
| 5 | **Review the Chennai transport partner** | On-time 84.4% vs ~91% elsewhere | Closes most of Chennai's OTIF gap |

## 6. Control

- **Excel dashboard** with OTIF, fill rate, lost sales, supplier on-time, turnover, DIO, stock-out days and MOQ-forced stock, all driven by formulas and an Assumptions sheet.
- **VBA macro `RunWeeklyReport`** ([`vba/SCM_Weekly_Report.bas`](vba/SCM_Weekly_Report.bas)): recalculates, time-stamps the dashboard, highlights SKU x warehouse rows at or below the new reorder point (30 rows on December stock), appends the KPIs to a `KPI_History` sheet and exports the dashboard to PDF. `CompareSupplierFixScenario` runs the supplier what-if.
- **Power BI report** (build guide in [`powerbi/POWER_BI_GUIDE.md`](powerbi/POWER_BI_GUIDE.md)) for monthly review.

## 7. Project plan (Agile, 4 one-week sprints)

| Sprint | Backlog delivered |
|---|---|
| 1 | Business problem, KPI definitions, data model, dataset generated and loaded into SQL Server |
| 2 | SQL views and KPI queries, supplier scorecard, ABC classification |
| 3 | Excel model (Reorder Planner, Forecast, Dashboard) and VBA automation |
| 4 | Power BI report, recommendations, README; sprint review with findings |

**Design thinking:** the dashboard was designed for one user, a supply planner on Monday morning. Empathize: what does the planner decide each week? (What to order, which supplier to chase.) Define: show the REORDER list and the late suppliers first. Ideate and prototype: KPI cards and a one-click macro. Test: check every number against SQL.

## 8. Repository structure

```
Supply-Chain-Inventory-Supplier-Analytics/
├── data/        8 CSV files (star schema)
├── sql/         01_create_tables · 02_load_data · 03_views · 04_kpi_analysis  (SQL Server)
├── excel/       SCM_Inventory_Supplier_Analytics.xlsx  (dashboard, scorecard, ABC, forecast, reorder planner)
├── vba/         SCM_Weekly_Report.bas  (import into the workbook, save as .xlsm)
├── powerbi/     POWER_BI_GUIDE.md  (data model, Power Query, DAX measures, page layout)
├── python/      generate_data.py · analysis.py · charts.py
├── outputs/     KPI tables written by analysis.py
└── charts/      PNG charts used in this README
```

## 9. How to run

1. **Python:** `pip install -r requirements.txt`, then `python python/generate_data.py`, `python python/analysis.py`, `python python/charts.py`.
2. **SQL Server:** run `sql/01` to `sql/04` in SSMS (edit the CSV path in `02_load_data.sql`).
3. **Excel:** open `excel/SCM_Inventory_Supplier_Analytics.xlsx`. Change inputs on the Assumptions sheet (year, service levels, ordering cost, supplier scenario). To add the macros: Alt+F11 → File → Import File → `vba/SCM_Weekly_Report.bas` → save as `.xlsm` → Alt+F8 → `RunWeeklyReport`.
4. **Power BI:** follow `powerbi/POWER_BI_GUIDE.md`.

## 10. Assumptions and limitations

- Data is simulated for a fictional company, so the patterns are realistic but designed.
- Ordering cost (INR 1,500 per PO) and holding cost (20% a year) are assumptions; both are inputs in the Excel model.
- Lost sales assume no back-orders; a customer who is shorted buys elsewhere.
- Safety stock assumes roughly normal demand during lead time. Daily demand here is lumpy, so results should be checked with a simulation before roll-out.

## 11. Skills demonstrated

Supply chain KPIs (OTIF, fill rate, lead time, inventory turnover, DIO, days of supply) · inventory optimisation (ABC, safety stock, reorder point, EOQ, MOQ) · supplier performance management · demand forecasting (moving average, seasonal index, FORECAST.ETS, MAPE) · Excel (SUMIFS, COUNTIFS, AVERAGEIFS, SUMPRODUCT, INDEX-MATCH, named ranges, scenario levers, charts) · VBA macros · SQL Server (CTEs, window functions, views) · Power BI (star schema, DAX) · Python (pandas, matplotlib) · Lean Six Sigma DMAIC, Pareto, 5 Whys · Agile sprints · design thinking.


---

**Katta Satya Chandra Kiran** · [Portfolio](https://kiran5814.github.io/) · [LinkedIn](https://www.linkedin.com/in/satya-chandra-kiran-katta-b49a84286)
