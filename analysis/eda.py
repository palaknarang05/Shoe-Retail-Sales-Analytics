#!/usr/bin/env python3
"""Python EDA for SoleScope (pandas + NumPy + matplotlib; no machine learning).

Reads the CLEANED tables written by run_etl.py (data/processed/*_clean.csv), then:
  1. prints/saves descriptive statistics,
  2. saves 8 figures to outputs/figures/,
  3. cross-checks key SQL results (outputs/results/Qnn.csv, produced by analysis/run_sql.py)
     against independent pandas calculations -> outputs/results/crosscheck_sql_vs_pandas.csv.

Usage:  python analysis/eda.py        (run run_etl.py and analysis/run_sql.py first)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC, RES, FIG = ROOT / "data" / "processed", ROOT / "outputs" / "results", ROOT / "outputs" / "figures"
FIG.mkdir(parents=True, exist_ok=True); RES.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": .25, "font.size": 9})
C = "#2a9d8f"


def load():
    prod = pd.read_csv(PROC / "products_clean.csv")
    sup = pd.read_csv(PROC / "suppliers_clean.csv")
    sales = pd.read_csv(PROC / "sales_clean.csv", parse_dates=["sale_date"])
    pur = pd.read_csv(PROC / "purchases_clean.csv", parse_dates=["purchase_date"])
    # Derived columns - same definitions as the SQL view vw_sales_enriched
    sales["gross_sales"] = sales.quantity_sold * sales.selling_price_per_unit
    sales["net_revenue"] = sales.gross_sales - sales.discount_amount
    sales["discount_pct"] = np.where(sales.gross_sales > 0, 100 * sales.discount_amount / sales.gross_sales, 0)
    sales["month"] = sales.sale_date.dt.to_period("M").astype(str)
    sales = sales.merge(prod, on="product_id")
    pur["month"] = pur.purchase_date.dt.to_period("M").astype(str)
    pur = pur.merge(prod, on="product_id").merge(sup, on="supplier_id")
    return prod, sup, sales, pur


def save(name):
    plt.tight_layout(); plt.savefig(FIG / f"{name}.png"); plt.close()


def figures(sales, pur):
    m = sales.groupby("month").agg(units=("quantity_sold", "sum"), rev=("net_revenue", "sum"))
    fig, ax = plt.subplots(figsize=(8, 3.6)); ax.bar(m.index, m.rev / 1e3, color=C)
    ax.set_ylabel("Net revenue (thousand)"); ax.set_title("Monthly net revenue (2023)")
    ax.tick_params(axis="x", rotation=45)
    ax2 = ax.twinx(); ax2.plot(m.index, m.units / 1e3, color="#e76f51", marker="o"); ax2.set_ylabel("Units sold (thousand)")
    ax2.grid(False); save("01_monthly_revenue_units")

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    b = sales.groupby("brand").net_revenue.sum().sort_values()
    axes[0].barh(b.index, b / 1e6, color=C); axes[0].set_title("Net revenue by brand (million)")
    s = sales.groupby("sole_type").net_revenue.sum().sort_values()
    axes[1].barh(s.index, s / 1e6, color="#264653"); axes[1].set_title("Net revenue by sole type (million)")
    save("02_brand_soletype_revenue")

    c = sales.groupby("customer_type").agg(rev=("net_revenue", "sum"), units=("quantity_sold", "sum"),
                                           lines=("sale_id", "count"))
    fig, axes = plt.subplots(1, 3, figsize=(9, 3))
    for ax, col, t in zip(axes, ["lines", "units", "rev"], ["Sale lines", "Units sold", "Net revenue"]):
        ax.pie(c[col], labels=c.index, autopct="%1.1f%%", colors=[C, "#e9c46a"], startangle=90); ax.set_title(t)
    save("03_customer_type_share")

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for ct, col in zip(["Retailer", "Individual"], [C, "#e9c46a"]):
        axes[0].hist(sales[sales.customer_type == ct].quantity_sold, bins=25, alpha=.7, label=ct, color=col)
    axes[0].set_title("Units per sale line"); axes[0].legend(); axes[0].set_xlabel("quantity_sold")
    d = sales[sales.discount_amount > 0].discount_pct
    axes[1].hist(d, bins=20, color="#e76f51"); axes[1].set_title(f"Discount % of gross (discounted lines, n={len(d)})")
    axes[1].set_xlabel("discount %"); save("04_quantity_and_discount_distribution")

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    sz = sales.groupby("size").quantity_sold.sum(); axes[0].bar(sz.index.astype(str), sz, color=C); axes[0].set_title("Units sold by size")
    col = sales.groupby("color").quantity_sold.sum().sort_values(); axes[1].barh(col.index, col, color="#264653"); axes[1].set_title("Units sold by colour")
    save("05_size_colour")

    fig, ax = plt.subplots(figsize=(8, 3.6))
    order = sales.groupby("brand").selling_price_per_unit.median().sort_values().index
    ax.boxplot([sales[sales.brand == b].selling_price_per_unit for b in order], tick_labels=order)
    ax.set_title("Selling price per unit by brand (box = IQR)"); save("06_price_by_brand")

    pm = pur.groupby("month").quantity_purchased.sum()
    fig, ax = plt.subplots(figsize=(8, 3.6)); x = np.arange(len(pm))
    ax.bar(x - .2, m.units / 1e3, .4, label="Units sold", color=C); ax.bar(x + .2, pm.reindex(m.index) / 1e3, .4, label="Units purchased", color="#264653")
    ax.set_xticks(x, m.index, rotation=45); ax.set_ylabel("thousand units"); ax.legend(); ax.set_title("Units sold vs units purchased by month")
    save("07_units_sold_vs_purchased")

    sp = pur.groupby("supplier_name").agg(spend=("total_purchase_cost", "sum"), units=("quantity_purchased", "sum"))
    sp["cost"] = sp.spend / sp.units; sp = sp.sort_values("spend")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    axes[0].barh(sp.index, sp.spend / 1e6, color=C); axes[0].set_title("Purchase spend by supplier (million)")
    axes[1].barh(sp.index, sp.cost, color="#264653"); axes[1].set_title("Weighted avg cost per unit"); axes[1].set_yticklabels([])
    save("08_supplier_spend_and_cost")


def stats(sales, pur):
    s = sales[["quantity_sold", "selling_price_per_unit", "discount_amount", "gross_sales", "net_revenue"]].describe().round(2)
    p = pur[["quantity_purchased", "purchase_cost_per_unit", "total_purchase_cost"]].describe().round(2)
    s.to_csv(RES / "eda_describe_sales.csv"); p.to_csv(RES / "eda_describe_purchases.csv")
    print("\nSALES descriptive statistics\n", s.to_string(), "\n\nPURCHASES descriptive statistics\n", p.to_string())
    out = {}
    pr = sales.groupby("product_id").net_revenue.sum().sort_values(ascending=False)
    out["top10_products_share_pct"] = round(100 * pr.head(10).sum() / pr.sum(), 1)
    out["top_product"] = [pr.index[0], round(pr.iloc[0], 2)]
    out["median_units_per_line"] = float(sales.quantity_sold.median())
    out["mean_units_per_line"] = round(float(sales.quantity_sold.mean()), 1)
    out["retailer_median_units"] = float(sales[sales.customer_type == "Retailer"].quantity_sold.median())
    out["individual_median_units"] = float(sales[sales.customer_type == "Individual"].quantity_sold.median())
    out["corr_qty_vs_price"] = round(float(sales.quantity_sold.corr(sales.selling_price_per_unit)), 3)
    out["discounted_line_discount_pct_range"] = [round(float(sales[sales.discount_amount > 0].discount_pct.min()), 2),
                                                 round(float(sales[sales.discount_amount > 0].discount_pct.max()), 2)]
    dow = sales.groupby(sales.sale_date.dt.day_name()).net_revenue.sum().round(0)
    out["revenue_by_weekday"] = dow.to_dict()
    qtr = sales.groupby(sales.sale_date.dt.quarter).net_revenue.sum().round(2)
    out["revenue_by_quarter"] = {f"Q{k}": float(v) for k, v in qtr.items()}
    out["units_purchased_to_sold_ratio"] = round(pur.quantity_purchased.sum() / sales.quantity_sold.sum(), 2)
    out["january_purchase_units"] = int(pur[pur.month == "2023-01"].quantity_purchased.sum())
    out["share_of_units_sold_to_retailers_pct"] = round(100 * sales[sales.customer_type == "Retailer"].quantity_sold.sum() / sales.quantity_sold.sum(), 1)
    (RES / "eda_summary.json").write_text(json.dumps(out, indent=2, default=float))
    print("\nSUMMARY", json.dumps(out, indent=2, default=float))
    return out


def crosscheck(sales, pur):
    """Recompute headline metrics in pandas and compare with the SQL result files."""
    checks = []

    def add(name, sql_val, pd_val, tol=0.01):
        checks.append({"check": name, "sql": sql_val, "pandas": round(float(pd_val), 2),
                       "match": bool(abs(float(sql_val) - float(pd_val)) <= tol)})

    q = lambda n: pd.read_csv(RES / f"{n}.csv")
    k = q("Q02").iloc[0]
    add("total units sold", k.total_units_sold, sales.quantity_sold.sum())
    add("gross sales", k.gross_sales, sales.gross_sales.sum())
    add("total discounts", k.total_discounts, sales.discount_amount.sum())
    add("net revenue", k.net_revenue, sales.net_revenue.sum())
    mo = q("Q03").set_index("sales_month"); pm = sales.groupby("month").net_revenue.sum()
    add("best month revenue (Aug)", mo.net_revenue.max(), pm.max()); add("worst month revenue (Feb)", mo.net_revenue.min(), pm.min())
    add("best month == Aug (1/0)", float(mo.net_revenue.idxmax() == "2023-08"), float(pm.idxmax() == "2023-08"), 0)
    for tbl, col, qn in [("brand", "brand", "Q04"), ("sole_type", "sole_type", "Q05")]:
        sq = q(qn).set_index(col).net_revenue; pdv = sales.groupby(col).net_revenue.sum()
        for key in sq.index: add(f"net revenue by {tbl}: {key}", sq[key], pdv[key])
    cu = q("Q08").set_index("customer_type").net_revenue; pc = sales.groupby("customer_type").net_revenue.sum()
    for key in cu.index: add(f"net revenue customer: {key}", cu[key], pc[key])
    pu = q("Q11").iloc[0]
    add("units purchased", pu.units_purchased, pur.quantity_purchased.sum())
    add("purchase spend", pu.total_purchase_expenditure, pur.total_purchase_cost.sum())
    sp = q("Q12").set_index("supplier_name").total_spend; ps = pur.groupby("supplier_name").total_purchase_cost.sum()
    for key in sp.index: add(f"spend supplier: {key}", sp[key], ps[key])
    df = pd.DataFrame(checks); df.to_csv(RES / "crosscheck_sql_vs_pandas.csv", index=False)
    print(f"\nCROSS-CHECK: {int(df.match.sum())}/{len(df)} checks match between SQL and pandas")
    if not df.match.all():
        print(df[~df.match].to_string()); raise SystemExit("SQL vs pandas MISMATCH")


if __name__ == "__main__":
    prod, sup, sales, pur = load()
    print("Rows:", {"products": len(prod), "suppliers": len(sup), "sales": len(sales), "purchases": len(pur)})
    stats(sales, pur); figures(sales, pur); crosscheck(sales, pur)
    print("Figures saved to", FIG)
