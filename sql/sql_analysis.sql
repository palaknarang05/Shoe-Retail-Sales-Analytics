-- =====================================================================
-- SoleScope - SQL analysis (MySQL 8.0+ / MariaDB 10.5+)
-- Run AFTER `python run_etl.py` has loaded the cleaned tables.
-- Definitions used everywhere:
--   gross_sales = quantity_sold x selling_price_per_unit
--   net_revenue = gross_sales - discount_amount        (matches the Tableau "Net Revenue" field)
--   discount_amount is a TOTAL per sale line, not per unit.
-- Queries are tagged "-- Qnn:" so analysis/run_sql.py can execute them one by one.
-- Q01, Q02, Q03, Q04, Q05 and Q11 are the original queries from the first version of this
-- project (extended with shares/ranks where noted); table names are now lower-case.
-- =====================================================================
USE shoe_retail_analytics;

-- Q01: Row counts per table - first sanity check after every load.
SELECT 'products' AS table_name, COUNT(*) AS total_rows FROM products
UNION ALL SELECT 'suppliers', COUNT(*) FROM suppliers
UNION ALL SELECT 'purchases', COUNT(*) FROM purchases
UNION ALL SELECT 'sales',     COUNT(*) FROM sales;

-- Q02: Headline KPIs - units, gross sales, discounts, net revenue (original query, extended).
-- discount_rate_pct = discounts as % of gross sales; avg_net_price = net revenue per unit sold.
SELECT
    COUNT(*)                                                        AS sale_lines,
    SUM(quantity_sold)                                              AS total_units_sold,
    ROUND(SUM(quantity_sold * selling_price_per_unit), 2)           AS gross_sales,
    ROUND(SUM(discount_amount), 2)                                  AS total_discounts,
    ROUND(SUM(quantity_sold * selling_price_per_unit) - SUM(discount_amount), 2) AS net_revenue,
    ROUND(100 * SUM(discount_amount) / SUM(quantity_sold * selling_price_per_unit), 2) AS discount_rate_pct,
    ROUND((SUM(quantity_sold * selling_price_per_unit) - SUM(discount_amount)) / SUM(quantity_sold), 2) AS avg_net_price_per_unit
FROM sales;

-- Q03: Monthly trend with month-over-month growth.
-- CTE aggregates per month; LAG() (window function) fetches the previous month's revenue.
WITH monthly AS (
    SELECT DATE_FORMAT(sale_date, '%Y-%m') AS sales_month,
           SUM(quantity_sold)              AS units_sold,
           ROUND(SUM(quantity_sold * selling_price_per_unit - discount_amount), 2) AS net_revenue
    FROM sales
    GROUP BY DATE_FORMAT(sale_date, '%Y-%m')
)
SELECT sales_month, units_sold, net_revenue,
       ROUND(100 * (net_revenue - LAG(net_revenue) OVER (ORDER BY sales_month))
                 / LAG(net_revenue) OVER (ORDER BY sales_month), 1) AS mom_growth_pct,
       RANK() OVER (ORDER BY net_revenue DESC)                       AS revenue_rank
FROM monthly
ORDER BY sales_month;

-- Q04: Brand performance (original query + share of total + rank).
-- SUM(...) OVER () is a window total over all brands, giving each brand's revenue share.
SELECT p.brand,
       SUM(s.quantity_sold) AS units_sold,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue,
       ROUND(SUM(s.discount_amount), 2) AS total_discounts,
       ROUND(100 * SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount)
             / SUM(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount)) OVER (), 1) AS revenue_share_pct,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount) / SUM(s.quantity_sold), 2) AS avg_net_price_per_unit,
       RANK() OVER (ORDER BY SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount) DESC) AS revenue_rank
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.brand
ORDER BY net_revenue DESC;

-- Q05: Sole-type performance (original query + share of total).
SELECT p.sole_type,
       SUM(s.quantity_sold) AS units_sold,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue,
       ROUND(100 * SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount)
             / SUM(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount)) OVER (), 1) AS revenue_share_pct,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount) / SUM(s.quantity_sold), 2) AS avg_net_price_per_unit
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.sole_type
ORDER BY net_revenue DESC;

-- Q06: Shoe-size performance. Which sizes sell most?
SELECT p.size,
       SUM(s.quantity_sold) AS units_sold,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue,
       ROUND(100 * SUM(s.quantity_sold) / SUM(SUM(s.quantity_sold)) OVER (), 1) AS unit_share_pct
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.size
ORDER BY p.size;

-- Q07: Colour performance.
SELECT p.color,
       SUM(s.quantity_sold) AS units_sold,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue,
       ROUND(100 * SUM(s.quantity_sold) / SUM(SUM(s.quantity_sold)) OVER (), 1) AS unit_share_pct
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.color
ORDER BY net_revenue DESC;

-- Q08: Customer-type contribution (Retailer vs Individual).
-- CASE counts how many sale lines carried a discount; averages show order-size differences.
SELECT customer_type,
       COUNT(*)                                                       AS sale_lines,
       SUM(quantity_sold)                                             AS units_sold,
       ROUND(SUM(quantity_sold * selling_price_per_unit - discount_amount), 2) AS net_revenue,
       ROUND(100 * SUM(quantity_sold * selling_price_per_unit - discount_amount)
             / SUM(SUM(quantity_sold * selling_price_per_unit - discount_amount)) OVER (), 1) AS revenue_share_pct,
       ROUND(AVG(quantity_sold), 1)                                   AS avg_units_per_line,
       ROUND(SUM(quantity_sold * selling_price_per_unit - discount_amount) / SUM(quantity_sold), 2) AS avg_net_price_per_unit,
       SUM(CASE WHEN discount_amount > 0 THEN 1 ELSE 0 END)           AS discounted_lines,
       ROUND(100 * SUM(CASE WHEN discount_amount > 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_lines_discounted
FROM sales
GROUP BY customer_type
ORDER BY net_revenue DESC;

-- Q09: Discount bands. CASE buckets each sale line by its discount % of gross value;
-- shows how many lines/units fall in each band and the average line size.
SELECT CASE WHEN discount_amount = 0 THEN '0 No discount'
            WHEN discount_amount / (quantity_sold * selling_price_per_unit) < 0.07 THEN '1 Under 7%'
            WHEN discount_amount / (quantity_sold * selling_price_per_unit) < 0.10 THEN '2 7% to <10%'
            ELSE '3 10% and above' END AS discount_band,
       COUNT(*)                          AS sale_lines,
       SUM(quantity_sold)                AS units_sold,
       ROUND(AVG(quantity_sold), 1)      AS avg_units_per_line,
       ROUND(SUM(discount_amount), 2)    AS total_discounts
FROM sales
GROUP BY discount_band
ORDER BY discount_band;

-- Q10: Do discounted retailer lines differ in size from non-discounted retailer lines?
-- (Individuals never receive discounts in this data, so only retailers are compared.)
-- HAVING keeps only groups with enough lines to be meaningful.
SELECT CASE WHEN discount_amount > 0 THEN 'Discounted' ELSE 'Not discounted' END AS retailer_line_type,
       COUNT(*)                         AS sale_lines,
       ROUND(AVG(quantity_sold), 1)     AS avg_units_per_line,
       ROUND(AVG(selling_price_per_unit), 2) AS avg_list_price
FROM sales
WHERE customer_type = 'Retailer'
GROUP BY CASE WHEN discount_amount > 0 THEN 'Discounted' ELSE 'Not discounted' END
HAVING COUNT(*) >= 30;

-- Q11: Procurement overview (original query) - total units, spend, weighted average cost per unit.
SELECT SUM(quantity_purchased)                              AS units_purchased,
       ROUND(SUM(total_purchase_cost), 2)                   AS total_purchase_expenditure,
       ROUND(SUM(total_purchase_cost) / NULLIF(SUM(quantity_purchased), 0), 2) AS average_purchase_cost_per_unit
FROM purchases;

-- Q12: Supplier comparison - spend, units, weighted avg cost/unit, share of spend, rank.
SELECT su.supplier_name, su.supplier_city,
       COUNT(*)                                   AS purchase_orders,
       SUM(pu.quantity_purchased)                 AS units_purchased,
       ROUND(SUM(pu.total_purchase_cost), 2)      AS total_spend,
       ROUND(SUM(pu.total_purchase_cost) / SUM(pu.quantity_purchased), 2) AS weighted_avg_cost_per_unit,
       ROUND(100 * SUM(pu.total_purchase_cost) / SUM(SUM(pu.total_purchase_cost)) OVER (), 1) AS spend_share_pct,
       RANK() OVER (ORDER BY SUM(pu.total_purchase_cost) DESC) AS spend_rank
FROM purchases pu
JOIN suppliers su ON su.supplier_id = pu.supplier_id
GROUP BY su.supplier_id, su.supplier_name, su.supplier_city
ORDER BY total_spend DESC;

-- Q13: Procurement cost by sole type (what the business pays for each material family).
SELECT p.sole_type,
       SUM(pu.quantity_purchased)            AS units_purchased,
       ROUND(SUM(pu.total_purchase_cost), 2) AS total_spend,
       ROUND(SUM(pu.total_purchase_cost) / SUM(pu.quantity_purchased), 2) AS weighted_avg_cost_per_unit
FROM purchases pu
JOIN products p ON p.product_id = pu.product_id
GROUP BY p.sole_type
ORDER BY total_spend DESC;

-- Q14: Monthly sales vs purchases side by side.
-- Two CTEs (one per fact table) joined on month; LEFT JOIN keeps months even if one side is empty.
WITH s AS (
    SELECT DATE_FORMAT(sale_date, '%Y-%m') AS m, SUM(quantity_sold) AS units_sold,
           ROUND(SUM(quantity_sold * selling_price_per_unit - discount_amount), 2) AS net_revenue
    FROM sales GROUP BY DATE_FORMAT(sale_date, '%Y-%m')),
     p AS (
    SELECT DATE_FORMAT(purchase_date, '%Y-%m') AS m, SUM(quantity_purchased) AS units_purchased,
           ROUND(SUM(total_purchase_cost), 2) AS purchase_spend
    FROM purchases GROUP BY DATE_FORMAT(purchase_date, '%Y-%m'))
SELECT s.m AS month, s.units_sold, p.units_purchased, s.net_revenue, p.purchase_spend,
       ROUND(p.purchase_spend / s.net_revenue, 2) AS spend_to_revenue_ratio
FROM s LEFT JOIN p ON p.m = s.m
ORDER BY s.m;

-- Q15: Top 10 products by net revenue with brand/sole/size/colour; ROW_NUMBER() gives the rank.
SELECT ROW_NUMBER() OVER (ORDER BY SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount) DESC) AS rnk,
       p.product_id, p.brand, p.sole_type, p.size, p.color,
       SUM(s.quantity_sold) AS units_sold,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.product_id, p.brand, p.sole_type, p.size, p.color
ORDER BY net_revenue DESC
LIMIT 10;

-- Q16: Brand x sole-type revenue matrix (feeds the Tableau heatmap).
SELECT p.brand, p.sole_type,
       ROUND(SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount), 2) AS net_revenue
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.brand, p.sole_type
ORDER BY p.brand, net_revenue DESC;

-- Q17: Top-selling brand in each month (ROW_NUMBER over a per-month partition).
WITH bm AS (
    SELECT DATE_FORMAT(s.sale_date, '%Y-%m') AS month, p.brand,
           SUM(s.quantity_sold * s.selling_price_per_unit - s.discount_amount) AS net_revenue
    FROM sales s JOIN products p ON p.product_id = s.product_id
    GROUP BY DATE_FORMAT(s.sale_date, '%Y-%m'), p.brand),
     ranked AS (
    SELECT month, brand, ROUND(net_revenue, 2) AS net_revenue,
           ROW_NUMBER() OVER (PARTITION BY month ORDER BY net_revenue DESC) AS rn
    FROM bm)
SELECT month, brand AS top_brand, net_revenue FROM ranked WHERE rn = 1 ORDER BY month;

-- Q18: Estimated gross margin by brand.
-- ASSUMPTION: cost of goods = units sold x that product's year-average purchase cost
-- (total purchase cost / total units purchased). No stock-valuation data exists, so this is an estimate.
WITH unit_cost AS (
    SELECT product_id, SUM(total_purchase_cost) / SUM(quantity_purchased) AS avg_cost
    FROM purchases GROUP BY product_id),
     prod_sales AS (
    SELECT product_id, SUM(quantity_sold) AS units,
           SUM(quantity_sold * selling_price_per_unit - discount_amount) AS net_revenue
    FROM sales GROUP BY product_id)
SELECT p.brand,
       SUM(ps.units) AS units_sold,
       ROUND(SUM(ps.net_revenue), 2)                         AS net_revenue,
       ROUND(SUM(ps.units * uc.avg_cost), 2)                 AS est_cost_of_goods,
       ROUND(SUM(ps.net_revenue - ps.units * uc.avg_cost), 2) AS est_gross_profit,
       ROUND(100 * SUM(ps.net_revenue - ps.units * uc.avg_cost) / SUM(ps.net_revenue), 1) AS est_gross_margin_pct
FROM prod_sales ps
JOIN unit_cost uc ON uc.product_id = ps.product_id
JOIN products  p  ON p.product_id  = ps.product_id
GROUP BY p.brand
ORDER BY est_gross_profit DESC;

-- Q19: Units purchased minus units sold per product, compared with reorder_level.
-- IMPORTANT: there is NO opening stock or stock-on-hand table, so "net_units" is a
-- purchases-minus-sales indicator for 2023 only, not true inventory.
WITH pur AS (SELECT product_id, SUM(quantity_purchased) AS purchased FROM purchases GROUP BY product_id),
     sal AS (SELECT product_id, SUM(quantity_sold)      AS sold      FROM sales     GROUP BY product_id)
SELECT p.product_id, p.brand, p.sole_type, p.size, p.color, p.reorder_level,
       COALESCE(pur.purchased, 0) AS units_purchased,
       COALESCE(sal.sold, 0)      AS units_sold,
       COALESCE(pur.purchased, 0) - COALESCE(sal.sold, 0) AS net_units,
       CASE WHEN COALESCE(pur.purchased, 0) - COALESCE(sal.sold, 0) < 0                THEN 'Sold more than purchased'
            WHEN COALESCE(pur.purchased, 0) - COALESCE(sal.sold, 0) < p.reorder_level  THEN 'Below reorder level'
            ELSE 'At/above reorder level' END AS position_status
FROM products p
LEFT JOIN pur ON pur.product_id = p.product_id
LEFT JOIN sal ON sal.product_id = p.product_id
ORDER BY net_units;

-- Q20: Count of products by position_status (summary of Q19).
WITH pur AS (SELECT product_id, SUM(quantity_purchased) AS purchased FROM purchases GROUP BY product_id),
     sal AS (SELECT product_id, SUM(quantity_sold)      AS sold      FROM sales     GROUP BY product_id),
     st AS (
    SELECT p.product_id,
           CASE WHEN COALESCE(pur.purchased,0) - COALESCE(sal.sold,0) < 0                THEN 'Sold more than purchased'
                WHEN COALESCE(pur.purchased,0) - COALESCE(sal.sold,0) < p.reorder_level  THEN 'Below reorder level'
                ELSE 'At/above reorder level' END AS position_status
    FROM products p LEFT JOIN pur ON pur.product_id = p.product_id LEFT JOIN sal ON sal.product_id = p.product_id)
SELECT position_status, COUNT(*) AS products FROM st GROUP BY position_status ORDER BY products DESC;

-- Q21: Running purchases-minus-sales balance per product over time (window SUM ... OVER).
-- Flags products whose cumulative balance ever went negative, i.e. units were sold before enough
-- had been purchased. With no opening stock in the data this may reflect missing opening inventory.
WITH movements AS (
    SELECT product_id, purchase_date AS d,  quantity_purchased AS qty FROM purchases
    UNION ALL
    SELECT product_id, sale_date,          -quantity_sold            FROM sales),
     running AS (
    SELECT product_id, d,
           SUM(qty) OVER (PARTITION BY product_id ORDER BY d, qty DESC
                          ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS balance
    FROM movements)
SELECT COUNT(DISTINCT product_id) AS products_with_negative_balance,
       MIN(balance)               AS lowest_balance_seen
FROM running WHERE balance < 0;

-- Q22: Supplier spend by quarter (procurement trend). QUARTER() groups months into Q1-Q4.
SELECT su.supplier_name,
       CONCAT('Q', QUARTER(pu.purchase_date)) AS quarter,
       ROUND(SUM(pu.total_purchase_cost), 2)  AS spend,
       SUM(pu.quantity_purchased)             AS units
FROM purchases pu
JOIN suppliers su ON su.supplier_id = pu.supplier_id
GROUP BY su.supplier_name, QUARTER(pu.purchase_date)
ORDER BY su.supplier_name, quarter;

-- Q23: Brands with more than 5,000 units sold (HAVING filters AFTER aggregation).
SELECT p.brand, SUM(s.quantity_sold) AS units_sold
FROM sales s JOIN products p ON p.product_id = s.product_id
GROUP BY p.brand
HAVING SUM(s.quantity_sold) > 5000
ORDER BY units_sold DESC;
