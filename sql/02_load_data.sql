/* =====================================================================
   02_load_data.sql  -  load the CSV files into SQL Server
   1. Copy the project's data folder to C:\SupplyChainProject\data\
      (or change the path in every line below).
   2. Run this script in SSMS after 01_create_tables.sql.
   Empty cells in the CSV files (open POs, unshipped lines) load as NULL.
   Alternative: SSMS > right-click database > Tasks > Import Flat File.
   ===================================================================== */
USE SupplyChainDB;
GO

-- Dimensions first (facts reference them)
BULK INSERT dim_date               FROM 'C:\SupplyChainProject\data\dim_date.csv'               WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dim_supplier           FROM 'C:\SupplyChainProject\data\dim_supplier.csv'           WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dim_warehouse          FROM 'C:\SupplyChainProject\data\dim_warehouse.csv'          WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dim_product            FROM 'C:\SupplyChainProject\data\dim_product.csv'            WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dim_customer           FROM 'C:\SupplyChainProject\data\dim_customer.csv'           WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);

BULK INSERT fact_sales_order_lines FROM 'C:\SupplyChainProject\data\fact_sales_order_lines.csv' WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT fact_purchase_orders   FROM 'C:\SupplyChainProject\data\fact_purchase_orders.csv'   WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT fact_inventory_monthly FROM 'C:\SupplyChainProject\data\fact_inventory_monthly.csv' WITH (FORMAT = 'CSV', FIRSTROW = 2, ROWTERMINATOR = '0x0a', TABLOCK);
GO

-- Row-count check: expect 731 / 10 / 4 / 60 / 120 / 30,033 / 1,296 / 5,760
SELECT 'dim_date' AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL SELECT 'dim_supplier',           COUNT(*) FROM dim_supplier
UNION ALL SELECT 'dim_warehouse',          COUNT(*) FROM dim_warehouse
UNION ALL SELECT 'dim_product',            COUNT(*) FROM dim_product
UNION ALL SELECT 'dim_customer',           COUNT(*) FROM dim_customer
UNION ALL SELECT 'fact_sales_order_lines', COUNT(*) FROM fact_sales_order_lines
UNION ALL SELECT 'fact_purchase_orders',   COUNT(*) FROM fact_purchase_orders
UNION ALL SELECT 'fact_inventory_monthly', COUNT(*) FROM fact_inventory_monthly;
GO
