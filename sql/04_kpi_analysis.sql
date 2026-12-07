/* =====================================================================
   04_kpi_analysis.sql  -  the analysis queries (Measure and Analyze phases)
   Run after 03_views.sql. Each query answers one business question.
   ===================================================================== */
USE SupplyChainDB;
GO

/* Q1. How good is customer service in 2025?
   OTIF = line delivered on or before the promised date AND shipped in full. */
SELECT COUNT(*) AS order_lines,
       CAST(100.0 * SUM(CASE WHEN delivered_date <= promised_date AND qty_shipped = qty_ordered THEN 1 ELSE 0 END)
            / COUNT(*) AS DECIMAL(5,2))                                   AS otif_pct,
       CAST(100.0 * SUM(CASE WHEN delivered_date <= promised_date THEN 1 ELSE 0 END)
            / COUNT(*) AS DECIMAL(5,2))                                   AS on_time_pct,
       CAST(100.0 * SUM(CASE WHEN qty_shipped = qty_ordered THEN 1 ELSE 0 END)
            / COUNT(*) AS DECIMAL(5,2))                                   AS in_full_pct,
       CAST(100.0 * SUM(qty_shipped) / SUM(qty_ordered) AS DECIMAL(5,2))  AS fill_rate_pct,
       SUM(qty_shipped * unit_price)                                      AS revenue_inr,
       SUM((qty_ordered - qty_shipped) * unit_price)                      AS lost_sales_inr
FROM fact_sales_order_lines
WHERE order_date >= '2025-01-01' AND order_date < '2026-01-01';
GO

/* Q2. Where and when does OTIF drop? (warehouse x month) */
SELECT s.warehouse_id,
       d.month_start,
       d.is_festive_season,
       COUNT(*) AS order_lines,
       CAST(100.0 * SUM(CASE WHEN s.delivered_date <= s.promised_date AND s.qty_shipped = s.qty_ordered
                             THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,2)) AS otif_pct
FROM fact_sales_order_lines s
JOIN dim_date d ON d.[date] = s.order_date
WHERE d.[year] = 2025
GROUP BY s.warehouse_id, d.month_start, d.is_festive_season
ORDER BY s.warehouse_id, d.month_start;
GO

/* Q3. Supplier scorecard with a weighted score
   Score = 60% on-time + 25% quality (0% rejects = full marks, 6%+ = zero)
         + 15% lead-time reliability (0-day SD = full marks, 6+ days = zero) */
WITH sc AS (
    SELECT v.*,
           s.contracted_lead_time_days,
           100 * ( 0.60 * v.on_time_rate
                 + 0.25 * (1 - CASE WHEN v.rejection_rate / 0.06 > 1 THEN 1 ELSE v.rejection_rate / 0.06 END)
                 + 0.15 * (1 - CASE WHEN v.lead_time_sd_days / 6 > 1 THEN 1 ELSE v.lead_time_sd_days / 6 END)
                 ) AS score
    FROM vw_supplier_performance_2025 v
    JOIN dim_supplier s ON s.supplier_id = v.supplier_id
)
SELECT supplier_id,
       po_count,
       contracted_lead_time_days,
       CAST(avg_lead_time_days AS DECIMAL(5,1))   AS avg_lead_time_days,
       CAST(lead_time_sd_days AS DECIMAL(5,1))    AS lead_time_sd_days,
       CAST(100 * on_time_rate AS DECIMAL(5,1))   AS on_time_pct,
       CAST(avg_delay_days AS DECIMAL(5,2))       AS avg_delay_days,
       CAST(100 * rejection_rate AS DECIMAL(5,2)) AS rejection_pct,
       CAST(score AS DECIMAL(5,1))                AS score,
       CASE WHEN score >= 85 THEN 'Preferred' WHEN score >= 70 THEN 'Watch' ELSE 'Action plan' END AS rating,
       CASE WHEN avg_lead_time_days > 20 THEN 'Lead time longer than 20-day reorder cover' ELSE 'OK' END AS cover_check
FROM sc
ORDER BY score;
GO

/* Q4. ABC classification (Pareto) */
SELECT a.value_rank,
       a.sku_id,
       p.product_name,
       p.category,
       p.supplier_id,
       a.demand_value,
       CAST(100 * a.cum_share AS DECIMAL(5,2)) AS cum_share_pct,
       a.abc_class
FROM vw_abc_class_2025 a
JOIN dim_product p ON p.sku_id = a.sku_id
ORDER BY a.value_rank;
GO

/* Q5. Which ABC class suffers the stock-outs and lost sales? */
WITH lost AS (
    SELECT a.abc_class,
           COUNT(DISTINCT s.sku_id)                       AS sku_count,
           SUM(s.qty_ordered * s.unit_price)              AS demand_value,
           SUM((s.qty_ordered - s.qty_shipped) * s.unit_price) AS lost_sales_inr
    FROM fact_sales_order_lines s
    JOIN vw_abc_class_2025 a ON a.sku_id = s.sku_id
    WHERE s.order_date >= '2025-01-01' AND s.order_date < '2026-01-01'
    GROUP BY a.abc_class
),
so AS (
    SELECT a.abc_class, SUM(i.stockout_days) AS stockout_days
    FROM fact_inventory_monthly i
    JOIN vw_abc_class_2025 a ON a.sku_id = i.sku_id
    WHERE i.snapshot_month >= '2025-01-01' AND i.snapshot_month < '2026-01-01'
    GROUP BY a.abc_class
)
SELECT l.abc_class,
       l.sku_count,
       l.demand_value,
       l.lost_sales_inr,
       CAST(100.0 * l.lost_sales_inr / SUM(l.lost_sales_inr) OVER () AS DECIMAL(5,1)) AS share_of_lost_sales_pct,
       so.stockout_days
FROM lost l
JOIN so ON so.abc_class = l.abc_class
ORDER BY l.abc_class;
GO

/* Q6. Lost sales by supplier (Pareto of the root cause) */
SELECT p.supplier_id,
       SUM((s.qty_ordered - s.qty_shipped) * s.unit_price) AS lost_sales_inr,
       CAST(100.0 * SUM((s.qty_ordered - s.qty_shipped) * s.unit_price)
            / SUM(SUM((s.qty_ordered - s.qty_shipped) * s.unit_price)) OVER () AS DECIMAL(5,1)) AS share_pct
FROM fact_sales_order_lines s
JOIN dim_product p ON p.sku_id = s.sku_id
WHERE s.order_date >= '2025-01-01' AND s.order_date < '2026-01-01'
GROUP BY p.supplier_id
ORDER BY lost_sales_inr DESC;
GO

/* Q7. Inventory health: turnover, days inventory outstanding, and days of supply by class */
WITH cogs AS (
    SELECT SUM(s.qty_shipped * p.unit_cost) AS cogs_inr
    FROM fact_sales_order_lines s
    JOIN dim_product p ON p.sku_id = s.sku_id
    WHERE s.order_date >= '2025-01-01' AND s.order_date < '2026-01-01'
),
monthly_inv AS (
    SELECT snapshot_month, SUM(avg_on_hand_qty * unit_cost) AS avg_inventory_value
    FROM fact_inventory_monthly
    WHERE snapshot_month >= '2025-01-01' AND snapshot_month < '2026-01-01'
    GROUP BY snapshot_month
)
SELECT c.cogs_inr,
       AVG(m.avg_inventory_value)                                   AS avg_inventory_inr,
       CAST(c.cogs_inr / AVG(m.avg_inventory_value) AS DECIMAL(5,2)) AS inventory_turnover,
       CAST(365 * AVG(m.avg_inventory_value) / c.cogs_inr AS DECIMAL(6,1)) AS days_inventory_outstanding
FROM cogs c CROSS JOIN monthly_inv m
GROUP BY c.cogs_inr;
GO

WITH stock AS (
    SELECT a.abc_class, SUM(i.closing_value) AS dec_closing_value
    FROM fact_inventory_monthly i
    JOIN vw_abc_class_2025 a ON a.sku_id = i.sku_id
    WHERE i.snapshot_month = '2025-12-01'
    GROUP BY a.abc_class
),
demand AS (
    SELECT a.abc_class, SUM(s.qty_ordered * p.unit_cost) AS demand_at_cost
    FROM fact_sales_order_lines s
    JOIN dim_product p ON p.sku_id = s.sku_id
    JOIN vw_abc_class_2025 a ON a.sku_id = s.sku_id
    WHERE s.order_date >= '2025-01-01' AND s.order_date < '2026-01-01'
    GROUP BY a.abc_class
)
SELECT st.abc_class,
       st.dec_closing_value,
       CAST(st.dec_closing_value / (d.demand_at_cost / 365.0) AS DECIMAL(6,1)) AS days_of_supply
FROM stock st
JOIN demand d ON d.abc_class = st.abc_class
ORDER BY st.abc_class;
GO

/* Q8. Monthly demand trend, year-on-year growth and a 3-month moving-average forecast */
WITH m AS (
    SELECT d.month_start, SUM(s.qty_ordered) AS units
    FROM fact_sales_order_lines s
    JOIN dim_date d ON d.[date] = s.order_date
    GROUP BY d.month_start
)
SELECT month_start,
       units,
       LAG(units, 12) OVER (ORDER BY month_start) AS units_last_year,
       CAST(100.0 * (units - LAG(units, 12) OVER (ORDER BY month_start))
            / LAG(units, 12) OVER (ORDER BY month_start) AS DECIMAL(6,1)) AS yoy_growth_pct,
       CAST(AVG(1.0 * units) OVER (ORDER BY month_start ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING)
            AS DECIMAL(10,0)) AS forecast_moving_avg_3m
FROM m
ORDER BY month_start;
GO

/* Q9. Recommended reorder point, safety stock and order quantity per SKU x warehouse (Improve phase)
   Safety stock  = z x SQRT(LT x sd_daily^2 + avg_daily^2 x sd_LT^2)
   Reorder point = avg_daily x LT + safety stock      (current rule: 20 x avg_daily for every SKU)
   EOQ           = SQRT(2 x annual demand x order cost / holding cost); order cost = 1,500, holding = 20% of cost
   z by class    : A = 2.05 (98% service), B = 1.65 (95%), C = 1.28 (90%) */
WITH base AS (
    SELECT d.sku_id,
           d.warehouse_id,
           a.abc_class,
           p.supplier_id,
           p.unit_cost,
           p.moq_units,
           p.case_pack,
           d.avg_daily_demand   AS dd,
           d.sd_daily_demand    AS sdd,
           v.avg_lead_time_days AS lt,
           v.lead_time_sd_days  AS sdlt,
           CASE a.abc_class WHEN 'A' THEN 2.05 WHEN 'B' THEN 1.65 ELSE 1.28 END AS z
    FROM vw_daily_demand_stats_2025 d
    JOIN dim_product p                    ON p.sku_id = d.sku_id
    JOIN vw_abc_class_2025 a              ON a.sku_id = d.sku_id
    JOIN vw_supplier_performance_2025 v   ON v.supplier_id = p.supplier_id
),
calc AS (
    SELECT base.*,
           z * SQRT(lt * sdd * sdd + dd * dd * sdlt * sdlt)  AS safety_stock,
           SQRT(2 * dd * 365 * 1500 / (0.20 * unit_cost))    AS eoq
    FROM base
)
SELECT sku_id,
       warehouse_id,
       abc_class,
       supplier_id,
       CAST(dd AS DECIMAL(8,2))                 AS avg_daily_demand,
       CAST(lt AS DECIMAL(5,1))                 AS lead_time_days,
       CAST(safety_stock AS DECIMAL(10,0))      AS safety_stock,
       CAST(dd * lt + safety_stock AS DECIMAL(10,0)) AS reorder_point,
       CAST(dd * 20 AS DECIMAL(10,0))           AS current_reorder_point,
       CAST(eoq AS DECIMAL(10,0))               AS eoq,
       CEILING(1.0 * (CASE WHEN eoq > moq_units THEN eoq ELSE moq_units END) / case_pack) * case_pack AS order_qty,
       CASE WHEN moq_units > eoq THEN 'MOQ-bound' ELSE 'EOQ' END AS order_qty_driver
FROM calc
ORDER BY abc_class, sku_id, warehouse_id;
GO
