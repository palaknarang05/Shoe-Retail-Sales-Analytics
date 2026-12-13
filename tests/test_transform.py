"""Unit tests: feed deliberately dirty data to the transform step and check the outcome.
Run: pytest -q
"""
import pandas as pd

from etl.transform import Rejects, transform_products, transform_sales, transform_purchases, transform_suppliers


def df(cols, rows):
    return pd.DataFrame(rows, columns=cols, dtype=str)


P_COLS = ["product_id", "brand", "sole_type", "size", "color", "reorder_level"]
S_COLS = ["sale_id", "sale_date", "product_id", "customer_type", "quantity_sold",
          "selling_price_per_unit", "discount_amount"]
U_COLS = ["purchase_id", "purchase_date", "supplier_id", "product_id", "quantity_purchased",
          "purchase_cost_per_unit", "total_purchase_cost"]
SU_COLS = ["supplier_id", "supplier_name", "supplier_city"]


def prods():
    return transform_products(df(P_COLS, [["P001", "Relaxo", "PU", "8", "Black", "100"]]), Rejects(), [])


def test_text_standardised():
    p = transform_products(df(P_COLS, [[" p001 ", "  relaxo", "pu", "8", "BLACK ", "100"],
                                       ["P002", "bata", "rubber", "9", "navy", "50"]]), Rejects(), [])
    assert p.loc[0, ["product_id", "brand", "sole_type", "color"]].tolist() == ["P001", "Relaxo", "PU", "Black"]
    assert p.loc[1, "sole_type"] == "Rubber"


def test_bad_products_rejected():
    rej, w = Rejects(), []
    p = transform_products(df(P_COLS, [["P001", "Bata", "PU", "8", "Tan", "100"],
                                       ["P002", "Bata", "PU", "abc", "Tan", "100"],      # non-numeric size
                                       ["P003", "Bata", "PU", "40", "Tan", "100"],       # implausible size
                                       ["P001", "Bata", "PU", "8", "Tan", "100"]]), rej, w)   # exact duplicate
    assert p["product_id"].tolist() == ["P001"]
    assert len(rej.rows) == 3


def test_duplicate_attributes_warn_not_drop():
    w = []
    p = transform_products(df(P_COLS, [["P001", "Bata", "PU", "8", "Tan", "100"],
                                       ["P002", "Bata", "PU", "8", "Tan", "200"]]), Rejects(), w)
    assert len(p) == 2 and any("identical" in x for x in w)


def test_sales_validation_rules():
    rej, w = Rejects(), []
    raw = df(S_COLS, [
        ["S1", "2023-01-05", "P001", "retailer", "10", "50", "20"],      # good (case fixed)
        ["S2", "2023-01-06", "P001", "Retailer", "10", "50", ""],        # blank discount -> 0
        ["S3", "not a date", "P001", "Retailer", "10", "50", "0"],       # bad date
        ["S4", "2023-01-07", "P001", "Retailer", "-5", "50", "0"],       # negative qty
        ["S5", "2023-01-08", "P001", "Retailer", "5", "0", "0"],         # zero price
        ["S6", "2023-01-09", "P001", "Retailer", "5", "10", "999"],      # discount > gross
        ["S7", "2023-01-10", "P999", "Retailer", "5", "10", "0"],        # orphan product
        ["S1", "2023-01-05", "P001", "retailer", "10", "50", "20"],      # exact duplicate
        ["S8", "2023-01-11", "P001", "Individual", "2.5", "10", "0"],    # fractional qty
    ])
    s = transform_sales(raw, prods(), rej, w)
    assert s["sale_id"].tolist() == ["S1", "S2"]
    assert s.loc[0, "customer_type"] == "Retailer"
    assert s.loc[1, "discount_amount"] == 0.0 and any("imputed" in x for x in w)
    assert len(rej.rows) == 7
    assert str(s["quantity_sold"].dtype).startswith("int")


def test_purchase_rules_and_fk():
    rej, w = Rejects(), []
    sup = transform_suppliers(df(SU_COLS, [["s01", " Agra Soles ", "agra"]]), rej, w)
    assert sup.loc[0, "supplier_id"] == "S01" and sup.loc[0, "supplier_city"] == "Agra"
    raw = df(U_COLS, [
        ["U1", "2023-01-01", "S01", "P001", "10", "5.00", "50.00"],      # good
        ["U2", "2023-01-01", "S01", "P001", "10", "5.00", "55.00"],      # total != qty x unit
        ["U3", "2023-01-01", "S99", "P001", "10", "5.00", "50.00"],      # orphan supplier
        ["U4", "2023-01-01", "S01", "P404", "10", "5.00", "50.00"],      # orphan product
        ["U5", "2023-13-45", "S01", "P001", "10", "5.00", "50.00"],      # bad date
    ])
    u = transform_purchases(raw, prods(), sup, rej, w)
    assert u["purchase_id"].tolist() == ["U1"] and len(rej.rows) == 4
