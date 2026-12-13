#!/usr/bin/env python3
"""Extra pandas checks behind the business-insights report (so every number is reproducible).

Tests the follow-up questions raised by the SQL/EDA results before we write any recommendation:
  A. Do Individuals pay more than Retailers for the SAME product, or is it a product-mix effect?
  B. What quantity threshold, if any, do discounted retailer lines share?
  C. Size / colour demand per SKU (some sizes/colours simply have more SKUs).
  D. Do suppliers charge different prices for the SAME product, or is it product mix?
  E. How many sale lines sell below the product's weighted-average purchase cost?
Writes outputs/results/insight_checks.json.   Usage: python analysis/insight_checks.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eda import load, RES  # noqa: E402

prod, sup, sales, pur = load()
out = {}

# A. same-product price comparison (list price per unit before discount)
pp = sales.pivot_table(index="product_id", columns="customer_type", values="selling_price_per_unit", aggfunc="mean")
out["A_individual_vs_retailer_list_price"] = {
    "products_compared": int(pp.dropna().shape[0]),
    "avg_ratio_individual_to_retailer": round(float((pp["Individual"] / pp["Retailer"]).mean()), 3),
    "products_where_individual_price_higher": int((pp["Individual"] > pp["Retailer"]).sum()),
}

# B. quantity vs discount among retailers
r = sales[sales.customer_type == "Retailer"]
d = r[r.discount_amount > 0]
out["B_discount_qty_threshold"] = {
    "min_units_discounted_line": int(d.quantity_sold.min()),
    "retailer_lines_with_units_ge_min": int((r.quantity_sold >= d.quantity_sold.min()).sum()),
    "of_those_discounted": int(((r.quantity_sold >= d.quantity_sold.min()) & (r.discount_amount > 0)).sum()),
    "pct_discounted_when_units_ge_50": round(float(100 * (r[r.quantity_sold >= 50].discount_amount > 0).mean()), 1),
    "pct_discounted_when_units_lt_50": round(float(100 * (r[r.quantity_sold < 50].discount_amount > 0).mean()), 1),
}

# C. demand per SKU
for col in ("size", "color"):
    g = sales.groupby(col).agg(units=("quantity_sold", "sum")).join(prod.groupby(col).size().rename("skus"))
    g["units_per_sku"] = (g.units / g.skus).round(0)
    out[f"C_units_per_sku_by_{col}"] = g.to_dict("index")

# D. supplier price for the same product
pp2 = pur.groupby(["product_id", "supplier_id"]).apply(lambda x: x.total_purchase_cost.sum() / x.quantity_purchased.sum(), include_groups=False).unstack()
rel = pp2.sub(pp2.mean(axis=1), axis=0).div(pp2.mean(axis=1), axis=0)     # % vs product's average across suppliers
out["D_supplier_price_vs_product_avg_pct"] = (100 * rel.mean()).round(2).rename(index=dict(zip(sup.supplier_id, sup.supplier_name))).to_dict()
out["D_avg_spread_max_vs_min_supplier_pct"] = round(float((100 * (pp2.max(axis=1) / pp2.min(axis=1) - 1)).mean()), 1)
mix = pur.merge(sup[["supplier_id"]], on="supplier_id").groupby(["supplier_name", "sole_type"]).quantity_purchased.sum().unstack().fillna(0)
out["D_supplier_sole_mix_pct"] = (100 * mix.div(mix.sum(axis=1), axis=0)).round(1).to_dict("index")

# E. below-cost sales
wcost = pur.groupby("product_id").apply(lambda x: x.total_purchase_cost.sum() / x.quantity_purchased.sum(), include_groups=False)
s = sales.assign(wcost=sales.product_id.map(wcost))
s["net_price"] = s.net_revenue / s.quantity_sold
below = s[s.net_price < s.wcost]
out["E_below_cost_lines"] = {"lines": int(len(below)), "pct_of_lines": round(100 * len(below) / len(s), 2),
                             "units": int(below.quantity_sold.sum()),
                             "est_loss": round(float(((below.wcost - below.net_price) * below.quantity_sold).sum()), 2),
                             "customer_types": below.customer_type.value_counts().to_dict(),
                             "est_overall_gross_margin_pct": round(float(100 * (s.net_revenue.sum() - (s.quantity_sold * s.wcost).sum()) / s.net_revenue.sum()), 1)}
# F. half-year split
h = sales.groupby(np.where(sales.sale_date.dt.month <= 6, "H1", "H2")).net_revenue.sum()
out["F_half_year"] = {"H1": round(float(h["H1"]), 2), "H2": round(float(h["H2"]), 2), "H2_vs_H1_pct": round(float(100 * (h["H2"] / h["H1"] - 1)), 1), "H2_share_pct": round(float(100 * h["H2"] / h.sum()), 1)}
wk = sales.sale_date.dt.dayofweek >= 5
out["G_weekend_share_of_revenue_pct"] = round(float(100 * sales[wk].net_revenue.sum() / sales.net_revenue.sum()), 1)
out["G_weekend_sale_lines"] = int(wk.sum())
# H. purchases relative to sales
out["H_purchase_spend_minus_net_revenue"] = round(float(pur.total_purchase_cost.sum() - sales.net_revenue.sum()), 2)
out["H_jan_purchase_share_of_year_pct"] = round(float(100 * pur[pur.month == "2023-01"].quantity_purchased.sum() / pur.quantity_purchased.sum()), 1)
(RES / "insight_checks.json").write_text(json.dumps(out, indent=2, default=float))
print(json.dumps(out, indent=2, default=float))
