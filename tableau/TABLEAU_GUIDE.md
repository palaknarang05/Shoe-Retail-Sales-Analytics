# Tableau Guide — SoleScope dashboards

## What I could and could not do
I **could not open or edit** `Shoe-Retail-Sales-Analytics.twb` (no Tableau in the build environment, and hand-editing workbook XML risks corrupting it).
So the workbook itself is **unchanged**. What I did instead:
- Produced verified data sources in `tableau/data/` (totals re-checked against the cleaned CSVs; see `analysis/export_tableau_data.py`).
- Wrote the exact calculated fields, KPIs, charts, filters and layouts to add (below) — about 30–45 minutes of work in Tableau Desktop.

## Existing workbook — what I found
- File is `.twb` (README previously said `.twbx`). It points at CSV paths on the original author's machine, so **re-point the data source first**.
- Existing calculated fields: `Net Revenue`, `Average Net Selling Price`, `Reorder Status`.
- Existing sheets include some duplicates/blank tabs (e.g. "Sheet 1", several "Product Performance Dashboard" variants). Keep one dashboard per name below.
- **`Reorder Status` is misleading:** it compares a product's *total yearly purchases* with its reorder level, which is not a stock measure. Replace with `Position Status` below.

## Step 1 — Connect (pick one)
**A. MySQL (preferred, shows the full pipeline):** Data → New Data Source → MySQL → server/db from your `.env`. Use custom SQL or the views
`vw_sales_enriched` and `vw_purchases_enriched`, plus the query in `sql/sql_analysis.sql` (Q19) for stock position.
**B. CSV (no database needed):** connect to the four files in `tableau/data/` (they are plain exports of the same views/queries). Edit Data Source → Replace Data Source in the old workbook.

Sources: `sales_enriched.csv` (Sales Overview + Product Performance), `purchases_enriched.csv` + `product_stock_position.csv` + `monthly_summary.csv` (Inventory & Procurement).
Do not join sales and purchases rows to each other; keep them as separate sources to avoid inflating totals.

## Step 2 — Calculated fields
| Name | Source | Formula |
|---|---|---|
| Gross Sales | sales | `[gross_sales]` (already a column; or `[quantity_sold]*[selling_price_per_unit]`) |
| Net Revenue | sales | `[net_revenue]` (= gross − discount_amount) |
| Discount Rate % | sales | `SUM([discount_amount]) / SUM([gross_sales])` |
| Avg Net Price / Unit | sales | `SUM([net_revenue]) / SUM([quantity_sold])` |
| Revenue MoM % | sales | `(SUM([net_revenue]) - LOOKUP(SUM([net_revenue]),-1)) / ABS(LOOKUP(SUM([net_revenue]),-1))` (table calc, compute along Month) |
| Revenue Share % | sales | `SUM([net_revenue]) / TOTAL(SUM([net_revenue]))` |
| Discount Band | sales | `IF [discount_amount]=0 THEN "None" ELSEIF [discount_amount]/[gross_sales]<0.07 THEN "<7%" ELSEIF [discount_amount]/[gross_sales]<0.10 THEN "7-<10%" ELSE "10%+" END` |
| Weighted Cost / Unit | purchases | `SUM([total_purchase_cost]) / SUM([quantity_purchased])` |
| Spend Share % | purchases | `SUM([total_purchase_cost]) / TOTAL(SUM([total_purchase_cost]))` |
| Position Status | stock position | `IF [net_units]<0 THEN "Sold more than purchased" ELSEIF [net_units]<[reorder_level] THEN "Below reorder level" ELSE "At/above reorder level" END` |

## Step 3 — Dashboards (1400×900 suggested; KPI tiles on top, charts below, filters on the left)

### Sales Overview
- **KPIs:** Net Revenue (9,561,145.91), Units Sold (130,696), Discount Rate % (3.44%), Avg Net Price/Unit (73.16).
- **Charts:** monthly net revenue line/bar with MoM %; brand net revenue bar; customer-type revenue share (donut or stacked bar: Retailer 89.5% / Individual 10.5%).
- **Filters (apply to all sheets):** date range, brand, sole type, customer type.

### Product Performance
- **Charts:** net revenue by sole type; units sold by brand; avg net price by brand; brand × sole type heatmap (colour = net revenue); units by size and by colour (add a note: *demand per SKU is roughly flat, see report F7*); top-10 products table.
- **Filters:** brand, sole type, size, colour, customer type.

### Inventory & Procurement
- **KPIs:** Units Purchased (258,101), Purchase Spend (14,803,577.31), Weighted Cost/Unit (57.36), Units Purchased ÷ Units Sold (1.97).
- **Charts:** spend by supplier (+ Spend Share %); units by supplier; weighted cost by supplier; spend by sole type; monthly units sold vs purchased (dual bars, `monthly_summary.csv`); product table with `Position Status`, net units and reorder level.
- **Filters:** supplier, sole type, month.
- **Label clearly:** "Purchases minus sales — no opening stock in data; not true inventory."

## Step 4 — Verify before publishing
Your dashboard KPIs must equal the figures above (they are produced by Q02/Q11 and cross-checked in `outputs/results/crosscheck_sql_vs_pandas.csv`). If a total differs, a join or filter is wrong. Save as `.twbx` (packaged) so the data travels with the workbook.
