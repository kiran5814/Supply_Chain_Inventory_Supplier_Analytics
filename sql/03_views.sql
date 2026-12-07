/* =====================================================================
   03_views.sql  -  reusable views for the 2025 analysis
   Run after 02_load_data.sql. Each CREATE VIEW must start its own batch (GO).
   ===================================================================== */
USE SupplyChainDB;
GO

/* ---------------------------------------------------------------------
   View 1: ABC classification of SKUs on 2025 demand value
   A = SKUs that make up the first 70% of demand value, B = next 20%, C = last 10%
   Demand (qty_ordered) is used, not shipments, so stock-outs do not hide demand.
   --------------------------------------------------------------------- */
CREATE OR ALTER VIEW vw_abc_class_2025 AS
WITH sku_value AS (
    SELECT sku_id,
           SUM(qty_ordered * unit_price) AS demand_value
    FROM fact_sales_order_lines
    WHERE order_date >= '2025-01-01' AND order_date < '2026-01-01'
    GROUP BY sku_id
),
ranked AS (
    SELECT sku_id,
           demand_value,
           RANK() OVER (ORDER BY demand_value DESC) AS value_rank,
           SUM(demand_value) OVER (ORDER BY demand_value DESC ROWS UNBOUNDED PRECEDING)
               / SUM(demand_value) OVER () AS cum_share
    FROM sku_value
)
SELECT sku_id,
       demand_value,
       value_rank,
       cum_share,
       CASE WHEN cum_share <= 0.70 THEN 'A'
            WHEN cum_share <= 0.90 THEN 'B'
            ELSE 'C' END AS abc_class
FROM ranked;
GO

/* ---------------------------------------------------------------------
   View 2: supplier delivery performance for POs placed in 2025 (received only)
   --------------------------------------------------------------------- */
CREATE OR ALTER VIEW vw_supplier_performance_2025 AS
WITH po AS (
    SELECT supplier_id,
           qty_received,
           qty_rejected,
           DATEDIFF(DAY, po_date, received_date) AS lead_time_days,
           CASE WHEN received_date <= promised_date THEN 1 ELSE 0 END AS on_time,
           CASE WHEN received_date > promised_date
                THEN DATEDIFF(DAY, promised_date, received_date) ELSE 0 END AS delay_days
    FROM fact_purchase_orders
    WHERE po_status = 'Received'
      AND po_date >= '2025-01-01' AND po_date < '2026-01-01'
)
SELECT supplier_id,
       COUNT(*)                     AS po_count,
       AVG(1.0 * on_time)           AS on_time_rate,
       AVG(1.0 * delay_days)        AS avg_delay_days,
       AVG(1.0 * lead_time_days)    AS avg_lead_time_days,
       STDEV(lead_time_days)        AS lead_time_sd_days,
       1.0 * SUM(qty_rejected) / (SUM(qty_received) + SUM(qty_rejected)) AS rejection_rate
FROM po
GROUP BY supplier_id;
GO

/* ---------------------------------------------------------------------
   View 3: daily demand statistics per SKU x warehouse in 2025
   dim_date gives every calendar day, so days with no orders count as zero demand.
   --------------------------------------------------------------------- */
CREATE OR ALTER VIEW vw_daily_demand_stats_2025 AS
WITH grid AS (
    SELECT p.sku_id, w.warehouse_id, d.[date]
    FROM dim_product p
    CROSS JOIN dim_warehouse w
    CROSS JOIN dim_date d
    WHERE d.[year] = 2025
),
daily AS (
    SELECT g.sku_id,
           g.warehouse_id,
           g.[date],
           ISNULL(SUM(s.qty_ordered), 0) AS units
    FROM grid g
    LEFT JOIN fact_sales_order_lines s
           ON s.sku_id = g.sku_id
          AND s.warehouse_id = g.warehouse_id
          AND s.order_date = g.[date]
    GROUP BY g.sku_id, g.warehouse_id, g.[date]
)
SELECT sku_id,
       warehouse_id,
       AVG(1.0 * units) AS avg_daily_demand,
       STDEV(units)     AS sd_daily_demand
FROM daily
GROUP BY sku_id, warehouse_id;
GO
