#!/usr/bin/env python3
"""Export verified, analysis-ready tables from MySQL for Tableau (tableau/data/*.csv).

Each export is read from a MySQL view/query, then its totals are re-checked against the
cleaned CSVs from the ETL step. The script stops if any total differs.

Files written
  sales_enriched.csv        one row per sale line (view vw_sales_enriched): brand, sole, size, colour, net_revenue ...
  purchases_enriched.csv    one row per purchase (view vw_purchases_enriched): supplier, product attributes, cost
  product_stock_position.csv  per product: units purchased, sold, net units, reorder level, status (query Q19)
  monthly_summary.csv       per month: units/revenue sold and units/spend purchased (query Q14)
Usage: python analysis/export_tableau_data.py
"""
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl import load  # noqa: E402
from analysis.run_sql import parse_queries, SQL_FILE  # noqa: E402

OUT = ROOT / "tableau" / "data"
PROC = ROOT / "data" / "processed"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    qs = parse_queries(SQL_FILE.read_text(encoding="utf-8"))
    eng = load.get_engine()
    with eng.connect() as c:
        sales = pd.read_sql(text("SELECT * FROM vw_sales_enriched ORDER BY sale_id"), c)
        pur = pd.read_sql(text("SELECT * FROM vw_purchases_enriched ORDER BY purchase_id"), c)
        pos = pd.read_sql(text(qs["Q19"]), c)
        mon = pd.read_sql(text(qs["Q14"]), c)

    # ---- verify against cleaned CSVs ------------------------------------------------
    cs = pd.read_csv(PROC / "sales_clean.csv"); cp = pd.read_csv(PROC / "purchases_clean.csv")
    net = (cs.quantity_sold * cs.selling_price_per_unit - cs.discount_amount).sum()
    checks = {
        "sales rows": (len(sales), len(cs)),
        "sales units": (sales.quantity_sold.sum(), cs.quantity_sold.sum()),
        "sales net revenue": (round(sales.net_revenue.sum(), 2), round(net, 2)),
        "purchase rows": (len(pur), len(cp)),
        "purchase spend": (round(pur.total_purchase_cost.sum(), 2), round(cp.total_purchase_cost.sum(), 2)),
        "position units purchased": (pos.units_purchased.sum(), cp.quantity_purchased.sum()),
        "position units sold": (pos.units_sold.sum(), cs.quantity_sold.sum()),
        "monthly units sold": (mon.units_sold.sum(), cs.quantity_sold.sum()),
    }
    bad = {k: v for k, v in checks.items() if abs(float(v[0]) - float(v[1])) > 0.01}
    if bad:
        raise SystemExit(f"Export verification FAILED: {bad}")
    for k, v in checks.items():
        print(f"OK  {k}: {v[0]}")

    sales.to_csv(OUT / "sales_enriched.csv", index=False)
    pur.to_csv(OUT / "purchases_enriched.csv", index=False)
    pos.to_csv(OUT / "product_stock_position.csv", index=False)
    mon.rename(columns={"spend_to_revenue_ratio": "purchase_spend_to_revenue_ratio"}).to_csv(OUT / "monthly_summary.csv", index=False)
    print("Exports written to", OUT)


if __name__ == "__main__":
    main()
