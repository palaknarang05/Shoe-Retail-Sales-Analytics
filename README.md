# SoleScope — Retail Sales & Business Analytics

An end-to-end analytics project for a shoe retailer: **raw CSVs → Python ETL → validation & cleaning → MySQL → SQL + Python analysis → Tableau dashboards → business insights.**

> **Synthetic data disclosure:** the dataset is synthetic and intended for learning and portfolio demonstration. Findings describe this dataset, not a real company. The currency is not specified.

## 1. Business problem & objectives
A footwear retailer needs to know: *how much do we sell and earn, which brands/products and customers drive it, how are discounts used, and are we buying stock sensibly from suppliers?* The project builds a repeatable pipeline that answers this from the raw files.

## 2. Data
| File | Rows | Columns |
|---|---|---|
| `Products.csv` | 55 | product_id, brand, sole_type, size, color, reorder_level |
| `Suppliers.csv` | 6 | supplier_id, supplier_name, supplier_city |
| `Purchases.csv` | 618 | purchase_id, purchase_date, supplier_id, product_id, quantity_purchased, purchase_cost_per_unit, total_purchase_cost |
| `Sales.csv` | 2,161 | sale_id, sale_date, product_id, customer_type, quantity_sold, selling_price_per_unit, discount_amount |

Period: Jan–Dec 2023. Relationships: `sales.product_id` and `purchases.product_id` → `products`; `purchases.supplier_id` → `suppliers`. All keys were verified to match. Raw files in `data/` are never modified (the ETL checks their SHA-256 before and after each run).
**Not available in the data:** customer ID, store/region, returns, opening/closing stock, currency.

## 3. Architecture & data flow
```
data/*.csv (raw, untouched)
   │  etl/extract.py    read as text, check columns, profile
   ▼
etl/transform.py        clean · standardise · validate · reject (with reason)
   │                      ├─ data/processed/*_clean.csv
   │                      └─ logs/rejected_records.csv, logs/data_quality_summary.csv
   ▼  etl/load.py        one transaction, upsert on primary keys
MySQL  shoe_retail_analytics   (suppliers, products, purchases, sales, etl_run_log + 2 views)
   ├─► sql/sql_analysis.sql  (23 queries)  ──► analysis/run_sql.py  ──► outputs/results/Qnn.csv
   ├─► analysis/eda.py       (pandas/NumPy/matplotlib) ──► outputs/figures/*.png + SQL-vs-pandas cross-check
   └─► analysis/export_tableau_data.py ──► tableau/data/*.csv  ──► Tableau dashboards
                                                                 └─► reports/business_insights.md
```
`run_etl.py` is the single execution entry point.

## 4. ETL process (`etl/`)
| Module | Role |
|---|---|
| `config.py` | paths, expected columns, canonical categories, limits; DB credentials from **environment variables** (`.env`, git-ignored) |
| `extract.py` | reads all CSVs as text, fails fast on missing columns, profiles rows/blanks/duplicates |
| `transform.py` | the cleaning and validation rules below |
| `load.py` | creates DB/schema, transactional upsert, reconciliation, audit log |
| `../run_etl.py` | orchestrates the run; flags `--dry-run`, `--full-refresh` |

**Transform rules** (every failing row is *rejected with a reason*, never silently dropped):
- Trim/collapse whitespace; map brand, sole type, colour and customer type to canonical spellings (case-insensitive); unknown values are kept and warned.
- Convert dates and numbers to proper types; unparseable → reject.
- Required fields present; blank `discount_amount` → 0.00 (the only imputation, logged).
- Quantities positive integers; prices > 0; discount ≥ 0 and ≤ gross sale value; shoe size 3–15; reorder level ≥ 0.
- `total_purchase_cost` must equal quantity × unit cost (±0.011).
- Exact duplicate rows and duplicate primary keys removed (first kept, rest logged).
- Referential checks: orphan product/supplier IDs rejected.
- Warnings only: P022 and P024 have identical brand/sole/size/colour (kept, flagged).

**Result on this dataset** (`logs/data_quality_summary.csv`, 2,840 source rows): **0 rejected, 0 blanks, 0 duplicates** — the source is clean. The rules are proven on deliberately dirty data in `tests/test_transform.py`.

**Rerun safety:** loading uses `INSERT … ON DUPLICATE KEY UPDATE`, so running twice never duplicates rows; `--full-refresh` replaces table contents so the DB exactly mirrors the cleaned data. The load is **one transaction**: any error rolls everything back (tested). Row counts and checksums are reconciled after load; each run is recorded in `etl_run_log`.

## 5. MySQL schema (`sql/schema.sql`)
```
suppliers(supplier_id PK, supplier_name, supplier_city)
products (product_id PK, brand, sole_type, size, color, reorder_level)
purchases(purchase_id PK, purchase_date, supplier_id FK→suppliers, product_id FK→products,
          quantity_purchased, purchase_cost_per_unit, total_purchase_cost)
sales    (sale_id PK, sale_date, product_id FK→products, customer_type,
          quantity_sold, selling_price_per_unit, discount_amount)
etl_run_log(...)   vw_sales_enriched   vw_purchases_enriched
```
Also: CHECK constraints (positive quantities/prices, size range), indexes on dates and foreign keys. `CREATE … IF NOT EXISTS` — re-running never drops data.
**Definitions:** `gross_sales = quantity × price`; `net_revenue = gross_sales − discount_amount` (discount is a *line total*).

## 6. SQL analysis (`sql/sql_analysis.sql`)
23 commented queries (`-- Q01 … Q23`): KPIs; monthly trend with MoM (CTE + `LAG`); brand/sole/size/colour performance with share-of-total (`SUM() OVER ()`) and ranks; customer-type contribution (`CASE`); discount bands; supplier comparison; procurement by sole type; monthly sales vs purchases (two CTEs); top-10 products (`ROW_NUMBER`); top brand per month (`PARTITION BY`); estimated margin; purchases-minus-sales position vs reorder level; running balance (window `SUM`); `HAVING` filters. The original queries (Q01–Q05, Q11) are preserved and extended.
Run them all: `python analysis/run_sql.py` → `outputs/results/`.

## 7. Python EDA (`analysis/eda.py`)
Descriptive statistics, 8 figures in `outputs/figures/`, and **28 cross-checks proving pandas results equal the SQL results** (`outputs/results/crosscheck_sql_vs_pandas.csv`). `analysis/insight_checks.py` tests follow-up questions (e.g. price tiering, supplier like-for-like prices) before any recommendation is made. No machine learning.

## 8. Tableau dashboards (`tableau/`)
Three dashboards: **Sales Overview**, **Product Performance**, **Inventory & Procurement** (screenshots in `images/`).
- ⚠️ **I could not edit the `.twb` workbook** (no Tableau available). It is unchanged. `tableau/TABLEAU_GUIDE.md` lists the exact data connections, calculated fields, KPIs, charts and filters to apply, including a fix for the misleading existing `Reorder Status` field.
- `tableau/data/*.csv` are verified exports from MySQL (totals checked against the cleaned data).

![Sales Overview](images/sales-overview.png)
![Product Performance](images/product-performance.png)
![Inventory & Procurement](images/inventory-procurement.png)

## 9. Verified business insights (full detail: `reports/business_insights.md`)
- Net revenue **9,561,145.91** from **130,696** units; discounts are only **3.44%** of gross sales.
- **Retailers = 89.5% of revenue**; individuals pay ~59% more per unit on every product, but buy ~8 units per line vs ~112.
- Discounts occur **only on retailer lines of 101+ units** (5–12% of line value).
- **H2 revenue +23.8% vs H1**; best month Aug, lowest Feb (one year only — seasonality unconfirmed).
- **Relaxo 35.7%** and **Action 28.2%** of revenue; **PU** is the top sole type (28.0%).
- Size/colour leaders mostly reflect SKU counts; units per SKU are nearly flat.
- **Purchases ≈ 1.97× units sold** (258,101 vs 130,696) — needs opening/closing stock data to interpret.
- Like-for-like supplier prices differ by <1% — no price case for switching suppliers.
- Estimated gross margin ≈ 21%; 50 lines (2.3%) sold below average purchase cost.

**Limitations:** synthetic data, single year, no customer/stock/returns data, margin is an estimate.

## 10. Installation & execution
Requirements: Python 3.10+, MySQL 8.0.16+ (CHECK constraints are enforced from this version).
```bash
pip install -r requirements.txt
cp .env.example .env          # then edit DB_USER / DB_PASSWORD (never commit .env)

python run_etl.py --dry-run   # optional: clean + validate only, no database
python run_etl.py             # full ETL into MySQL (safe to re-run)
python run_etl.py --full-refresh   # exact mirror of cleaned data
python analysis/run_sql.py    # run all SQL queries -> outputs/results/
python analysis/eda.py        # EDA, figures, SQL-vs-pandas cross-check
python analysis/insight_checks.py
python analysis/export_tableau_data.py   # verified CSVs for Tableau
pytest -q                     # unit + integration tests (integration needs MySQL)
```
The MySQL user needs permission to create the database (or create `shoe_retail_analytics` first).

## 11. What was tested
- ETL run, re-run and `--full-refresh`: identical row counts (55 / 6 / 618 / 2,161); failed load rolled back with no data loss.
- 7 pytest tests pass (dirty-data rules, idempotent reruns, rollback).
- All 23 SQL queries executed; 28/28 SQL-vs-pandas checks match.
- **Environment note:** testing used **MariaDB 10.11** (MySQL-compatible), not Oracle MySQL 8. The SQL uses only features common to both, but run it once on your MySQL 8 to confirm.
- **Not tested:** Tableau workbook (see §8).

## 12. Repository structure
```
├── data/                 raw CSVs (unchanged) + processed/ cleaned CSVs
├── etl/                  config, extract, transform, load
├── run_etl.py            execution entry point
├── sql/                  schema.sql, sql_analysis.sql
├── analysis/             run_sql.py, eda.py, insight_checks.py, export_tableau_data.py
├── tests/                transform + load tests
├── tableau/              workbook (.twb), TABLEAU_GUIDE.md, data/ exports
├── outputs/              results/ (SQL + EDA CSV/JSON), figures/
├── reports/              business_insights.md
├── logs/                 rejected_records.csv, data_quality_summary.csv, run logs
├── images/               dashboard screenshots
├── requirements.txt  .env.example  .gitignore
```
