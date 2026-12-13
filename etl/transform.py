"""TRANSFORM: clean, standardise and validate the raw tables.

Design rules
------------
* Every record is either KEPT (clean) or REJECTED with a reason. Nothing is dropped
  silently. Rejected rows are returned so the runner can write them to a log file.
* Imputation is limited to one case (blank discount -> 0.00) and is logged.
* Warnings (e.g. two products sharing identical attributes) never remove data.
* Functions are pure (DataFrame in -> DataFrame out) so they can be unit-tested.
"""
import logging
import re

import numpy as np
import pandas as pd

from . import config

log = logging.getLogger(__name__)


class Rejects:
    """Collects rejected rows: (table, key, rule, detail)."""

    def __init__(self):
        self.rows = []

    def add(self, table, df, rule, key_col):
        for _, r in df.iterrows():
            self.rows.append({"table": table, "record_key": r.get(key_col, ""),
                              "rule": rule, "source_line": r.get("_row", ""),
                              "record": r.drop(labels=["_row"], errors="ignore").astype(str).to_dict()})

    def to_frame(self):
        return pd.DataFrame(self.rows, columns=["table", "record_key", "rule", "source_line", "record"])


# --------------------------------------------------------------------------- helpers
def _clean_text(s: pd.Series) -> pd.Series:
    """Trim and collapse repeated whitespace."""
    return s.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)


def _standardise_category(s: pd.Series, canonical: list, label: str, warnings: list) -> pd.Series:
    """Map case/spacing variants to the canonical spelling; keep unknown values title-cased."""
    lookup = {re.sub(r"\s+", "", c).casefold(): c for c in canonical}
    key = _clean_text(s).str.replace(r"\s+", "", regex=True).str.casefold()
    out = key.map(lookup)
    unknown = out.isna() & (key != "")
    if unknown.any():
        warnings.append(f"{label}: {int(unknown.sum())} value(s) not in canonical list: "
                        f"{sorted(_clean_text(s)[unknown].unique())}")
        out[unknown] = _clean_text(s)[unknown].str.title()
    return out.fillna("")


def _num(s: pd.Series) -> pd.Series:
    """Text -> float; strips currency symbols/commas; invalid -> NaN."""
    return pd.to_numeric(_clean_text(s).str.replace(r"[,\s$₹]", "", regex=True), errors="coerce")


def _reject(df, mask, table, rule, key_col, rej):
    """Move rows matching `mask` into the reject log and return the survivors."""
    if mask.any():
        rej.add(table, df[mask], rule, key_col)
        log.warning("%s: rejected %d row(s) - %s", table, int(mask.sum()), rule)
    return df[~mask]


def _dedupe(df, key_col, table, rej):
    exact = df.drop(columns="_row").duplicated(keep="first")
    df = _reject(df, exact, table, "exact duplicate row", key_col, rej)
    dup_key = df[key_col].duplicated(keep="first")
    return _reject(df, dup_key, table, "duplicate primary key (first occurrence kept)", key_col, rej)


# --------------------------------------------------------------------------- tables
def transform_suppliers(raw, rej, warnings):
    df = raw.copy(); df["_row"] = range(2, len(df) + 2)
    df["supplier_id"] = _clean_text(df["supplier_id"]).str.upper()
    df["supplier_name"] = _clean_text(df["supplier_name"])
    df["supplier_city"] = _clean_text(df["supplier_city"]).str.title()
    df = _reject(df, (df["supplier_id"] == "") | (df["supplier_name"] == ""), "suppliers",
                 "missing supplier_id or supplier_name", "supplier_id", rej)
    df = _dedupe(df, "supplier_id", "suppliers", rej)
    df["supplier_city"] = df["supplier_city"].replace("", np.nan)  # city is optional -> NULL
    return df.drop(columns="_row").reset_index(drop=True)


def transform_products(raw, rej, warnings):
    df = raw.copy(); df["_row"] = range(2, len(df) + 2)
    df["product_id"] = _clean_text(df["product_id"]).str.upper()
    for col in ("brand", "sole_type", "color"):
        df[col] = _standardise_category(df[col], config.CANONICAL[col], col, warnings)
    df["size"] = _num(df["size"]); df["reorder_level"] = _num(df["reorder_level"])

    req = (df["product_id"] == "") | (df[["brand", "sole_type", "color"]] == "").any(axis=1) \
        | df[["size", "reorder_level"]].isna().any(axis=1)
    df = _reject(df, req, "products", "missing/non-numeric required field", "product_id", rej)
    lo, hi = config.SIZE_RANGE
    df = _reject(df, (df["size"] < lo) | (df["size"] > hi) | (df["size"] % 1 != 0),
                 "products", f"size outside {lo}-{hi} or non-integer", "product_id", rej)
    df = _reject(df, (df["reorder_level"] < 0) | (df["reorder_level"] % 1 != 0),
                 "products", "reorder_level negative or non-integer", "product_id", rej)
    df = _dedupe(df, "product_id", "products", rej)
    df[["size", "reorder_level"]] = df[["size", "reorder_level"]].astype(int)

    twins = df.duplicated(["brand", "sole_type", "size", "color"], keep=False)
    if twins.any():  # warning only: distinct product_ids are legitimate (e.g. different batches)
        ids = ", ".join(df.loc[twins, "product_id"])
        warnings.append(f"products: identical brand/sole/size/colour under different product_ids "
                        f"(kept, flagged): {ids}")
    return df.drop(columns="_row").reset_index(drop=True)


def _date(s):
    return pd.to_datetime(_clean_text(s), errors="coerce", format="mixed")


def _date_ok(d):
    lo, hi = (pd.Timestamp(x) for x in config.PLAUSIBLE_DATE_RANGE)
    return d.notna() & (d >= lo) & (d <= hi)


def transform_sales(raw, products, rej, warnings):
    df = raw.copy(); df["_row"] = range(2, len(df) + 2)
    df["sale_id"] = _clean_text(df["sale_id"]).str.upper()
    df["product_id"] = _clean_text(df["product_id"]).str.upper()
    df["customer_type"] = _standardise_category(df["customer_type"], config.CANONICAL["customer_type"],
                                                "customer_type", warnings)
    df["sale_date"] = _date(df["sale_date"])
    for c in ("quantity_sold", "selling_price_per_unit"):
        df[c] = _num(df[c])

    blank_disc = _clean_text(df["discount_amount"]) == ""
    df["discount_amount"] = _num(df["discount_amount"])
    if blank_disc.any():  # the single documented imputation
        warnings.append(f"sales: {int(blank_disc.sum())} blank discount_amount value(s) imputed as 0.00")
        df.loc[blank_disc, "discount_amount"] = 0.0

    df = _reject(df, (df["sale_id"] == "") | (df["product_id"] == "") | (df["customer_type"] == "")
                 | ~_date_ok(df["sale_date"]) | df[["quantity_sold", "selling_price_per_unit",
                                                     "discount_amount"]].isna().any(axis=1),
                 "sales", "missing/invalid required field (id, date, customer_type or number)", "sale_id", rej)
    df = _reject(df, (df["quantity_sold"] <= 0) | (df["quantity_sold"] % 1 != 0), "sales",
                 "quantity_sold must be a positive integer", "sale_id", rej)
    df = _reject(df, df["selling_price_per_unit"] <= 0, "sales", "selling_price_per_unit must be > 0", "sale_id", rej)
    df = _reject(df, df["discount_amount"] < 0, "sales", "negative discount_amount", "sale_id", rej)
    gross = df["quantity_sold"] * df["selling_price_per_unit"]
    df = _reject(df, df["discount_amount"] > gross + config.MONEY_TOLERANCE, "sales",
                 "discount_amount exceeds gross sale value", "sale_id", rej)
    df = _dedupe(df, "sale_id", "sales", rej)
    df = _reject(df, ~df["product_id"].isin(products["product_id"]), "sales",
                 "product_id not found in products (orphan)", "sale_id", rej)
    df["quantity_sold"] = df["quantity_sold"].astype(int)
    df[["selling_price_per_unit", "discount_amount"]] = df[["selling_price_per_unit", "discount_amount"]].round(2)
    df["sale_date"] = df["sale_date"].dt.date
    return df.drop(columns="_row").reset_index(drop=True)


def transform_purchases(raw, products, suppliers, rej, warnings):
    df = raw.copy(); df["_row"] = range(2, len(df) + 2)
    for c in ("purchase_id", "supplier_id", "product_id"):
        df[c] = _clean_text(df[c]).str.upper()
    df["purchase_date"] = _date(df["purchase_date"])
    for c in ("quantity_purchased", "purchase_cost_per_unit", "total_purchase_cost"):
        df[c] = _num(df[c])

    df = _reject(df, (df[["purchase_id", "supplier_id", "product_id"]] == "").any(axis=1)
                 | ~_date_ok(df["purchase_date"])
                 | df[["quantity_purchased", "purchase_cost_per_unit", "total_purchase_cost"]].isna().any(axis=1),
                 "purchases", "missing/invalid required field (id, date or number)", "purchase_id", rej)
    df = _reject(df, (df["quantity_purchased"] <= 0) | (df["quantity_purchased"] % 1 != 0), "purchases",
                 "quantity_purchased must be a positive integer", "purchase_id", rej)
    df = _reject(df, df["purchase_cost_per_unit"] <= 0, "purchases", "purchase_cost_per_unit must be > 0", "purchase_id", rej)
    # Total must equal qty x unit cost (cross-column check; we cannot tell which field is wrong, so reject).
    recomputed = (df["quantity_purchased"] * df["purchase_cost_per_unit"]).round(2)
    df = _reject(df, (recomputed - df["total_purchase_cost"]).abs() > config.MONEY_TOLERANCE, "purchases",
                 "total_purchase_cost != quantity x unit cost", "purchase_id", rej)
    df = _dedupe(df, "purchase_id", "purchases", rej)
    df = _reject(df, ~df["product_id"].isin(products["product_id"]), "purchases",
                 "product_id not found in products (orphan)", "purchase_id", rej)
    df = _reject(df, ~df["supplier_id"].isin(suppliers["supplier_id"]), "purchases",
                 "supplier_id not found in suppliers (orphan)", "purchase_id", rej)
    df["quantity_purchased"] = df["quantity_purchased"].astype(int)
    df[["purchase_cost_per_unit", "total_purchase_cost"]] = df[["purchase_cost_per_unit", "total_purchase_cost"]].round(2)
    df["purchase_date"] = df["purchase_date"].dt.date
    return df.drop(columns="_row").reset_index(drop=True)


def transform_all(raw: dict):
    """Run all transforms in dependency order (parents before children).

    Returns (clean: dict[str, DataFrame], rejects: DataFrame, warnings: list[str]).
    """
    rej, warnings = Rejects(), []
    suppliers = transform_suppliers(raw["suppliers"], rej, warnings)
    products = transform_products(raw["products"], rej, warnings)
    sales = transform_sales(raw["sales"], products, rej, warnings)
    purchases = transform_purchases(raw["purchases"], products, suppliers, rej, warnings)

    # Soft relationship check: products that never appear in sales / purchases (informational).
    for name, child, col in (("sales", sales, "product_id"), ("purchases", purchases, "product_id")):
        unused = set(products["product_id"]) - set(child[col])
        if unused:
            warnings.append(f"products with no {name}: {sorted(unused)}")
    for w in warnings:
        log.warning("DATA WARNING - %s", w)
    clean = {"suppliers": suppliers, "products": products, "purchases": purchases, "sales": sales}
    return clean, rej.to_frame(), warnings
