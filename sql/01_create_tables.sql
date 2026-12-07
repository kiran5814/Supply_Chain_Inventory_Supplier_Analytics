/* =====================================================================
   Supply Chain Inventory & Supplier Analytics
   01_create_tables.sql  -  SQL Server (2017 or later)
   Star schema: 5 dimension tables + 3 fact tables
   ===================================================================== */

IF DB_ID('SupplyChainDB') IS NULL
    CREATE DATABASE SupplyChainDB;
GO
USE SupplyChainDB;
GO

DROP TABLE IF EXISTS fact_sales_order_lines, fact_purchase_orders, fact_inventory_monthly,
                     dim_customer, dim_product, dim_supplier, dim_warehouse, dim_date;
GO

-- ---------------------------------------------------------------- dimensions
CREATE TABLE dim_date (
    [date]              DATE        PRIMARY KEY,
    [year]              INT,
    [quarter]           VARCHAR(2),
    month_number        INT,
    month_name          VARCHAR(3),
    month_start         DATE,
    weekday_name        VARCHAR(3),
    is_festive_season   VARCHAR(3)          -- Oct and Nov (Diwali season)
);

CREATE TABLE dim_supplier (
    supplier_id                 VARCHAR(10) PRIMARY KEY,
    supplier_name               VARCHAR(50),
    supplier_city               VARCHAR(30),
    contracted_lead_time_days   INT,
    payment_terms_days          INT
);

CREATE TABLE dim_warehouse (
    warehouse_id    VARCHAR(10) PRIMARY KEY,
    warehouse_city  VARCHAR(30)
);

CREATE TABLE dim_product (
    sku_id          VARCHAR(10) PRIMARY KEY,
    product_name    VARCHAR(60),
    category        VARCHAR(40),
    supplier_id     VARCHAR(10) REFERENCES dim_supplier(supplier_id),
    unit_price      DECIMAL(10,2),
    unit_cost       DECIMAL(10,2),
    moq_units       INT,                     -- supplier minimum order quantity
    case_pack       INT                      -- units per case; orders are rounded up to full cases
);

CREATE TABLE dim_customer (
    customer_id     VARCHAR(10) PRIMARY KEY,
    customer_type   VARCHAR(20),
    warehouse_id    VARCHAR(10) REFERENCES dim_warehouse(warehouse_id)
);

-- ---------------------------------------------------------------- facts
CREATE TABLE fact_sales_order_lines (          -- one row per customer order line
    line_id         VARCHAR(12) PRIMARY KEY,
    order_id        VARCHAR(12),
    order_date      DATE,
    customer_id     VARCHAR(10) REFERENCES dim_customer(customer_id),
    warehouse_id    VARCHAR(10) REFERENCES dim_warehouse(warehouse_id),
    sku_id          VARCHAR(10) REFERENCES dim_product(sku_id),
    qty_ordered     INT,
    qty_shipped     INT,                     -- less than ordered when the warehouse was out of stock
    promised_date   DATE,                    -- order date + 2 days
    delivered_date  DATE NULL,               -- NULL when nothing could be shipped
    unit_price      DECIMAL(10,2)
);

CREATE TABLE fact_purchase_orders (            -- one row per purchase order line to a supplier
    po_id           VARCHAR(10) PRIMARY KEY,
    po_date         DATE,
    supplier_id     VARCHAR(10) REFERENCES dim_supplier(supplier_id),
    sku_id          VARCHAR(10) REFERENCES dim_product(sku_id),
    warehouse_id    VARCHAR(10) REFERENCES dim_warehouse(warehouse_id),
    qty_ordered     INT,
    unit_cost       DECIMAL(10,2),
    promised_date   DATE,                    -- po_date + contracted lead time
    received_date   DATE NULL,               -- NULL while the PO is still open
    qty_received    INT NULL,                -- accepted at goods receipt
    qty_rejected    INT NULL,                -- failed the quality check
    po_status       VARCHAR(10)
);

CREATE TABLE fact_inventory_monthly (          -- one row per month x warehouse x SKU
    snapshot_month  DATE,
    warehouse_id    VARCHAR(10) REFERENCES dim_warehouse(warehouse_id),
    sku_id          VARCHAR(10) REFERENCES dim_product(sku_id),
    opening_qty     INT,
    received_qty    INT,
    shipped_qty     INT,
    closing_qty     INT,
    avg_on_hand_qty DECIMAL(10,1),
    stockout_days   INT,                     -- days that ended with zero stock
    unit_cost       DECIMAL(10,2),
    closing_value   DECIMAL(14,2),
    PRIMARY KEY (snapshot_month, warehouse_id, sku_id)
);
GO
