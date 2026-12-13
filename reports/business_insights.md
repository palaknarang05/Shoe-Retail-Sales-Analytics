# SoleScope — Business Insights Report

**Scope:** 2,161 sale lines (Jan–Dec 2023), 618 purchase orders, 55 products, 6 suppliers.
**Data:** synthetic (see README). Every number below comes from a query in `sql/sql_analysis.sql`
(file `outputs/results/Qnn.csv`) or from `analysis/eda.py` / `analysis/insight_checks.py`; SQL and pandas
agree on all 28 cross-checks (`outputs/results/crosscheck_sql_vs_pandas.csv`). Currency is not stated in the data.

## 1. Headline numbers (Q02, Q11)
| Metric | Value |
|---|---|
| Units sold | 130,696 |
| Gross sales | 9,901,667.33 |
| Discounts | 340,521.42 (3.44% of gross) |
| **Net revenue** | **9,561,145.91** |
| Avg net price per unit | 73.16 |
| Units purchased / purchase spend | 258,101 / 14,803,577.31 (avg 57.36 per unit) |

## 2. Findings, what they mean, what to do

**F1 — Retailers are the business.** Retailers give 89.5% of net revenue (8,556,491.51) and 93.3% of units
from 1,087 lines averaging 112 units. Individuals are half the lines (1,074) but 10.5% of revenue (1,004,654.40), avg 8 units per line (Q08).
*Meaning:* revenue depends on bulk retail accounts. *Action:* protect retailer relationships first. The data has no customer ID,
so retailer concentration (one buyer dominating?) **cannot** be measured — capture a customer ID.

**F2 — Individuals pay about 59% more per unit than retailers, on every product.** For all 55 products the Individual list price
is higher than the Retailer price (average ratio 1.59, `insight_checks.json` A), so this is real price tiering, not product mix.
*Meaning:* the individual channel is small but high-priced. *Action:* test whether growing the individual channel is practical; the data cannot show demand or cost to serve.

**F3 — Discounts exist only for large retailer orders.** No Individual line is discounted. All 360 discounted lines are retailer lines of **101+ units**; no retailer line under 50 units
is discounted; 360 of the 612 retailer lines with 101+ units (59%) carry a discount, at 5.0–12.0% of line value (B, Q09, Q10).
Total discounts are only 3.44% of gross sales. *Meaning:* discounting looks volume-linked and limited. *Action:* document the rule: 41% of
qualifying large orders got no discount, so check whether that is intentional.

**F4 — Revenue was stronger in H2.** H2 net revenue 5,289,435.09 vs H1 4,271,710.82 (+23.8%, 55.3% of the year). Best month Aug 1,052,278.00,
then Oct 984,867.19; lowest Feb 576,442.01 (Q03). Only one year of data, so **seasonality cannot be confirmed**.
*Action:* plan Q3–Q4 stock and staffing with caution; check 2022/2024 data before treating it as a pattern.

**F5 — Two brands, 64% of revenue.** Relaxo 35.7% (3,411,156.39) and Action 28.2% (2,699,433.58); Relaxo was top brand in all 12 months (Q04, Q17).
Relaxo has the highest avg net price (85.46), Lancer the lowest (51.77). Top 10 of 55 products = 30.3% of revenue; top product P051 (Relaxo, PU, size 7, Navy) 390,429.78.
*Action:* keep Relaxo/Action stock availability a priority; review Lancer and Bata (6.6% and 6.0%) before ranging decisions.

**F6 — PU and Rubber lead on sole type.** PU 28.0% (2,681,627.72) and Rubber 25.2%; TPR is lowest at 10.1% (Q05). PU/Rubber also have the highest avg net price (79.44 / 80.38 vs TPR 61.02).

**F7 — Size and colour differences are mostly SKU counts, not stronger demand.** Sizes 6–7 and Navy lead in total units, but they also have the most SKUs
(11 SKUs each for size 6/7; 15 Navy). Units per SKU are nearly flat: sizes 2,220–2,552, colours 2,209–2,574 (C). *Action:* do not shift range toward 6/7 or Navy on totals alone.

**F8 — Purchases run at about twice sales volume.** 258,101 units were bought vs 130,696 sold (ratio 1.97); purchase spend exceeds net revenue by 5,242,431.40.
January alone is 49,414 units (19.1% of the year's purchases) vs 8,677 sold (Q14).
*Meaning:* either opening/closing stock is large or purchasing is well ahead of demand — **the data cannot tell which**. *Action:* add opening and closing stock figures,
then review purchase planning, starting with the January buy.

**F9 — Supplier price differences are small on like-for-like products.** Weighted avg cost ranges 51.27 (Delhi TPR Works) to 59.78 (Taj Footwear Components) (Q12), but for the *same product*
suppliers differ on average by <1% from the product average (Ludhiana +0.97%, Kanpur +0.82%, others −0.4% to −0.6%; D). The headline gap is mostly which products each supplier supplies.
*Action:* a price-based supplier switch is **not** supported by this data. Taj supplies 21.3% of spend, so it is the largest single dependency.

**F10 — Estimated margin ≈ 21%; 50 lines sold below cost.** Using each product's year-average purchase cost, estimated gross margin is 21.0% overall and 20.4–21.6% by brand (Q18) — brands are nearly identical.
50 of 2,161 lines (2.3%; 3,688 units; 28 retailer, 22 individual) sold below that average cost, an estimated 8,416.88 shortfall (E). *Action:* review those lines (price/cost timing?). Margin is an **estimate**; it ignores stock valuation, freight and overheads.

**F11 — Reorder check is limited.** On a purchases-minus-sales basis, 54 of 55 products are at/above reorder level; 1 (P044, net 0 units) is below; no product's running balance ever went negative (Q19–Q21).
*Caution:* with no stock-on-hand data this is an indicator, not inventory.

**F12 — Weekend sales are almost absent.** Saturday+Sunday = 623 of 2,161 lines but only 6.1% of revenue (G). Confirm whether stores/warehouses trade at weekends or whether weekend sales are under-recorded before acting.

## 3. Data limitations
- **Synthetic dataset** — patterns may reflect the generator, not a real business.
- One year only; no customer ID, store/region, returns, opening/closing stock, or currency.
- Margin is estimated from average purchase cost, not true cost of goods sold.
- Discount is a line total, assumed to apply to that line only.
- Two products (P022, P024) share identical brand/sole/size/colour; both kept and flagged by the ETL.
- Data quality: the ETL found **0 rejected records and 0 missing values**; this is a clean source, so the validation rules were demonstrated on dirty test data in `tests/`.
