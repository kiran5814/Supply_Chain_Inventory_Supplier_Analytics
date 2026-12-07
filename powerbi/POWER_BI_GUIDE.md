# Power BI build guide

Build a 3-page report on the same data in about 2–3 hours. Save it as `powerbi/SCM_Analytics.pbix` and add screenshots of each page to the `charts/` folder.

## 1. Load the data (Power Query)

1. **Home → Get data → Text/CSV** and load all 8 files from `data/`.
2. In **Transform data**, check the types:
   - Date: `order_date`, `promised_date`, `delivered_date`, `po_date`, `received_date`, `snapshot_month`, `dim_date[date]`, `dim_date[month_start]`
   - Whole number: every `qty_*` column, `stockout_days`, `moq_units`, `case_pack`
   - Decimal: `unit_price`, `unit_cost`, `closing_value`, `avg_on_hand_qty`
3. Empty `delivered_date` (nothing shipped) and empty PO receipt columns (open POs) must stay **null**. Do not replace them.
4. Close & Apply.

## 2. Data model (star schema)

In **Model view**, create these one-to-many relationships (single direction):

| From (one side) | To (many side) |
|---|---|
| `dim_date[date]` | `fact_sales_order_lines[order_date]` |
| `dim_date[date]` | `fact_purchase_orders[po_date]` |
| `dim_date[date]` | `fact_inventory_monthly[snapshot_month]` |
| `dim_product[sku_id]` | `sku_id` in all three fact tables |
| `dim_warehouse[warehouse_id]` | `warehouse_id` in all three fact tables |
| `dim_supplier[supplier_id]` | `fact_purchase_orders[supplier_id]` |
| `dim_customer[customer_id]` | `fact_sales_order_lines[customer_id]` |

Mark `dim_date` as the date table (**Table tools → Mark as date table → date**). Sort `month_name` by `month_number`.

## 3. Calculated columns

```DAX
-- fact_sales_order_lines
On Time = IF ( NOT ISBLANK ( fact_sales_order_lines[delivered_date] )
               && fact_sales_order_lines[delivered_date] <= fact_sales_order_lines[promised_date], 1, 0 )
In Full = IF ( fact_sales_order_lines[qty_shipped] = fact_sales_order_lines[qty_ordered], 1, 0 )
OTIF = fact_sales_order_lines[On Time] * fact_sales_order_lines[In Full]
Lost Sales Value = ( fact_sales_order_lines[qty_ordered] - fact_sales_order_lines[qty_shipped] ) * fact_sales_order_lines[unit_price]

-- fact_purchase_orders
Lead Time Days = IF ( fact_purchase_orders[po_status] = "Received",
                      DATEDIFF ( fact_purchase_orders[po_date], fact_purchase_orders[received_date], DAY ) )
PO On Time = IF ( fact_purchase_orders[po_status] = "Received"
                  && fact_purchase_orders[received_date] <= fact_purchase_orders[promised_date], 1, 0 )

-- dim_product: ABC class on 2025 demand value
Demand Value 2025 =
    CALCULATE (
        SUMX ( fact_sales_order_lines, fact_sales_order_lines[qty_ordered] * fact_sales_order_lines[unit_price] ),
        dim_date[year] = 2025
    )
Cum Share 2025 =
    VAR v = dim_product[Demand Value 2025]
    RETURN DIVIDE (
        SUMX ( FILTER ( dim_product, dim_product[Demand Value 2025] >= v ), dim_product[Demand Value 2025] ),
        SUM ( dim_product[Demand Value 2025] )
    )
ABC Class = SWITCH ( TRUE (), dim_product[Cum Share 2025] <= 0.70, "A", dim_product[Cum Share 2025] <= 0.90, "B", "C" )
```

## 4. Measures

Create an empty table called `_Measures` (Enter data → one blank column) to keep measures in one place.

```DAX
Order Lines      = COUNTROWS ( fact_sales_order_lines )
OTIF %           = DIVIDE ( SUM ( fact_sales_order_lines[OTIF] ), [Order Lines] )
On Time %        = DIVIDE ( SUM ( fact_sales_order_lines[On Time] ), [Order Lines] )
In Full %        = DIVIDE ( SUM ( fact_sales_order_lines[In Full] ), [Order Lines] )
OTIF Target      = 0.95
Fill Rate %      = DIVIDE ( SUM ( fact_sales_order_lines[qty_shipped] ), SUM ( fact_sales_order_lines[qty_ordered] ) )
Revenue          = SUMX ( fact_sales_order_lines, fact_sales_order_lines[qty_shipped] * fact_sales_order_lines[unit_price] )
Lost Sales       = SUM ( fact_sales_order_lines[Lost Sales Value] )
Lost Sales %     = DIVIDE ( [Lost Sales], [Revenue] )

POs Received     = CALCULATE ( COUNTROWS ( fact_purchase_orders ), fact_purchase_orders[po_status] = "Received" )
Supplier On Time % = DIVIDE ( SUM ( fact_purchase_orders[PO On Time] ), [POs Received] )
Avg Lead Time    = AVERAGE ( fact_purchase_orders[Lead Time Days] )
Lead Time SD     = STDEV.S ( fact_purchase_orders[Lead Time Days] )
Rejection %      = DIVIDE ( SUM ( fact_purchase_orders[qty_rejected] ),
                            SUM ( fact_purchase_orders[qty_received] ) + SUM ( fact_purchase_orders[qty_rejected] ) )

COGS             = SUMX ( fact_sales_order_lines, fact_sales_order_lines[qty_shipped] * RELATED ( dim_product[unit_cost] ) )
Avg Inventory Value =
    AVERAGEX (
        VALUES ( dim_date[month_start] ),
        CALCULATE ( SUMX ( fact_inventory_monthly, fact_inventory_monthly[avg_on_hand_qty] * fact_inventory_monthly[unit_cost] ) )
    )
Inventory Turnover = DIVIDE ( [COGS], [Avg Inventory Value] )
DIO              = DIVIDE ( 365, [Inventory Turnover] )
Stock-out Days   = SUM ( fact_inventory_monthly[stockout_days] )
```

**Check your numbers** with the year slicer on 2025: OTIF % = 88.5%, Fill Rate % = 94.2%, Lost Sales = 29,76,614, Supplier On Time % = 84.9%, Inventory Turnover = 4.4, DIO = 82. These match the SQL queries and the Excel dashboard.

## 5. Report pages

**Page 1 – Customer Service**
- Slicers (one row at the top): Year, Warehouse, Category.
- Cards: OTIF %, Fill Rate %, Lost Sales, Lost Sales %.
- Line chart: OTIF % and OTIF Target by `dim_date[month_start]`.
- Matrix: warehouse (rows) x month (columns) showing OTIF %, with conditional formatting (red below 95%).

**Page 2 – Supplier Performance**
- Table: supplier, POs Received, Supplier On Time %, Avg Lead Time, `dim_supplier[contracted_lead_time_days]`, Lead Time SD, Rejection %.
- Bar chart: Supplier On Time % by supplier, sorted ascending.
- Bar chart: Lost Sales by `dim_product[supplier_id]` (the Pareto that points to SUP-04 and SUP-08).
- Scatter: Avg Lead Time (x) vs Supplier On Time % (y), one dot per supplier.

**Page 3 – Inventory Health**
- Cards: Avg Inventory Value, Inventory Turnover, DIO, Stock-out Days.
- Column chart: Stock-out Days by `dim_product[ABC Class]`.
- Treemap: Avg Inventory Value by category.
- Table: load `outputs/reorder_plan.csv` as a separate table and show SKU, warehouse, ABC class, reorder point vs current reorder point, and order quantity, filtered to class A.

**Design tips:** one colour for normal bars and one highlight colour for problems, titles that state the finding ("Two suppliers miss delivery dates far more than the rest"), and the same slicers on every page (View → Sync slicers).
