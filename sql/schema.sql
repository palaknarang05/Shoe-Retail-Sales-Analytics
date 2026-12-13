-- =====================================================================
-- SoleScope - MySQL schema (idempotent: safe to run repeatedly)
-- Target: MySQL 8.0.16+ (CHECK constraints enforced) - also runs on MariaDB 10.5+.
-- Tables use CREATE TABLE IF NOT EXISTS, so re-running never drops data.
-- Load order (parents first): suppliers, products -> purchases, sales
-- =====================================================================

-- Dimension: suppliers (6 rows in the source data)
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id    VARCHAR(10)  NOT NULL,
    supplier_name  VARCHAR(150) NOT NULL,
    supplier_city  VARCHAR(100) NULL,
    PRIMARY KEY (supplier_id)
);

-- Dimension: products - one row per brand / sole / size / colour SKU
CREATE TABLE IF NOT EXISTS products (
    product_id     VARCHAR(10)  NOT NULL,
    brand          VARCHAR(100) NOT NULL,
    sole_type      VARCHAR(50)  NOT NULL,
    size           SMALLINT     NOT NULL,
    color          VARCHAR(50)  NOT NULL,
    reorder_level  INT          NOT NULL,
    PRIMARY KEY (product_id),
    CONSTRAINT chk_products_size    CHECK (size BETWEEN 3 AND 15),
    CONSTRAINT chk_products_reorder CHECK (reorder_level >= 0)
);

-- Fact: purchases (procurement from suppliers)
CREATE TABLE IF NOT EXISTS purchases (
    purchase_id             VARCHAR(12)   NOT NULL,
    purchase_date           DATE          NOT NULL,
    supplier_id             VARCHAR(10)   NOT NULL,
    product_id              VARCHAR(10)   NOT NULL,
    quantity_purchased      INT           NOT NULL,
    purchase_cost_per_unit  DECIMAL(10,2) NOT NULL,
    total_purchase_cost     DECIMAL(12,2) NOT NULL,
    PRIMARY KEY (purchase_id),
    KEY idx_purchases_date     (purchase_date),
    KEY idx_purchases_supplier (supplier_id),
    KEY idx_purchases_product  (product_id),
    CONSTRAINT fk_purchases_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (supplier_id),
    CONSTRAINT fk_purchases_product  FOREIGN KEY (product_id)  REFERENCES products  (product_id),
    CONSTRAINT chk_purchases_qty   CHECK (quantity_purchased > 0),
    CONSTRAINT chk_purchases_cost  CHECK (purchase_cost_per_unit > 0)
);

-- Fact: sales (one row per sale line)
CREATE TABLE IF NOT EXISTS sales (
    sale_id                 VARCHAR(12)   NOT NULL,
    sale_date               DATE          NOT NULL,
    product_id              VARCHAR(10)   NOT NULL,
    customer_type           VARCHAR(30)   NOT NULL,
    quantity_sold           INT           NOT NULL,
    selling_price_per_unit  DECIMAL(10,2) NOT NULL,
    discount_amount         DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (sale_id),
    KEY idx_sales_date     (sale_date),
    KEY idx_sales_product  (product_id),
    CONSTRAINT fk_sales_product FOREIGN KEY (product_id) REFERENCES products (product_id),
    CONSTRAINT chk_sales_qty      CHECK (quantity_sold > 0),
    CONSTRAINT chk_sales_price    CHECK (selling_price_per_unit > 0),
    CONSTRAINT chk_sales_discount CHECK (discount_amount >= 0)
);

-- Audit: one row per table per ETL run (written after the load transaction finishes)
CREATE TABLE IF NOT EXISTS etl_run_log (
    log_id          INT AUTO_INCREMENT PRIMARY KEY,
    run_id          VARCHAR(40)  NOT NULL,
    run_started_at  DATETIME     NOT NULL,
    table_name      VARCHAR(30)  NOT NULL,
    rows_extracted  INT          NOT NULL,
    rows_rejected   INT          NOT NULL,
    rows_loaded     INT          NOT NULL,
    status          VARCHAR(12)  NOT NULL,
    message         VARCHAR(500) NULL
);

-- Convenience view: sales with product attributes and derived money columns.
-- gross_sales = quantity x price; net_revenue = gross_sales - discount_amount.
-- (Same definition as the existing Tableau "Net Revenue" calculated field.)
CREATE OR REPLACE VIEW vw_sales_enriched AS
SELECT s.sale_id, s.sale_date, DATE_FORMAT(s.sale_date, '%Y-%m') AS sale_month,
       s.product_id, p.brand, p.sole_type, p.size, p.color, s.customer_type,
       s.quantity_sold, s.selling_price_per_unit, s.discount_amount,
       ROUND(s.quantity_sold * s.selling_price_per_unit, 2)                      AS gross_sales,
       ROUND(s.quantity_sold * s.selling_price_per_unit - s.discount_amount, 2)  AS net_revenue
FROM sales s
JOIN products p ON p.product_id = s.product_id;

-- Convenience view: purchases with supplier and product attributes.
CREATE OR REPLACE VIEW vw_purchases_enriched AS
SELECT pu.purchase_id, pu.purchase_date, DATE_FORMAT(pu.purchase_date, '%Y-%m') AS purchase_month,
       pu.supplier_id, su.supplier_name, su.supplier_city,
       pu.product_id, p.brand, p.sole_type, p.size, p.color, p.reorder_level,
       pu.quantity_purchased, pu.purchase_cost_per_unit, pu.total_purchase_cost
FROM purchases pu
JOIN suppliers su ON su.supplier_id = pu.supplier_id
JOIN products  p  ON p.product_id  = pu.product_id;
