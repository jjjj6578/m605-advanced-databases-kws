-- =====================================================================
-- KWS Hybrid Database | 06_optimization_explain.sql (MySQL 8.0)
-- Query optimisation evidence:
--   O1  list all indexes (SHOW INDEX)
--   O2  composite index vs. full table scan (EXPLAIN, IGNORE INDEX)
--   O3  covering index ("Using index")
--   O4  sargable vs. non-sargable date predicates
--   O5  benchmark on 200,000 rows with EXPLAIN ANALYZE (measured timings)
-- Run: mysql -u root -p -t kws_relational_db < database/mysql/06_optimization_explain.sql
-- =====================================================================
USE kws_relational_db;
ANALYZE TABLE clients, orders, order_items, seed_lots, seed_varieties, payments, sales_districts;

-- O1. Index inventory ---------------------------------------------------
SELECT table_name, index_name, GROUP_CONCAT(column_name ORDER BY seq_in_index) AS columns,
       IF(non_unique = 0, 'UNIQUE', 'NON-UNIQUE') AS uniqueness
FROM   information_schema.statistics
WHERE  table_schema = 'kws_relational_db'
GROUP BY table_name, index_name, non_unique
ORDER BY table_name, index_name;

-- O2. Composite index (client_id, order_date) -------------------------
-- Business query: one customer's orders in a season.
-- (a) optimiser forced to ignore the indexes -> type=ALL (full scan)
EXPLAIN SELECT order_id, order_date, status
FROM   orders IGNORE INDEX (idx_orders_client_date)
WHERE  client_id = 42 AND order_date BETWEEN '2026-01-01' AND '2026-06-30';
-- (b) normal plan -> type=range on idx_orders_client_date, far fewer rows examined
EXPLAIN SELECT order_id, order_date, status
FROM   orders
WHERE  client_id = 42 AND order_date BETWEEN '2026-01-01' AND '2026-06-30';

-- O3. Covering index ---------------------------------------------------
-- All columns needed are inside idx_items_order_cover -> Extra = "Using index"
-- (InnoDB never has to read the table rows themselves)
EXPLAIN SELECT order_id, SUM(quantity * unit_price) AS order_total
FROM   order_items
WHERE  order_id BETWEEN 100 AND 200
GROUP BY order_id;

-- O4. Sargable predicates ---------------------------------------------
-- (a) wrapping the column in a function hides it from the index
EXPLAIN SELECT COUNT(*) FROM orders WHERE status = 'Delivered' AND YEAR(order_date) = 2026;
-- (b) rewritten as a range on the raw column -> idx_orders_status_date range scan
EXPLAIN SELECT COUNT(*) FROM orders
WHERE  status = 'Delivered' AND order_date >= '2026-01-01' AND order_date < '2027-01-01';

-- O5. Benchmark at scale -----------------------------------------------
-- 320 orders is too small for timings to differ, so a scratch copy with
-- 200,000 rows is generated (same structure, synthetic values) and the
-- same query is measured with EXPLAIN ANALYZE before and after indexing.
DROP TABLE IF EXISTS bench_orders;
CREATE TABLE bench_orders (
    order_id    INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    client_id   INT UNSIGNED NOT NULL,
    order_date  DATE NOT NULL,
    status      VARCHAR(12) NOT NULL,
    amount      DECIMAL(12,2) NOT NULL
) ENGINE = InnoDB;

SET SESSION cte_max_recursion_depth = 200000;
INSERT INTO bench_orders (client_id, order_date, status, amount)
WITH RECURSIVE seq (n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 200000)
SELECT 1 + (n * 7919) % 5000,
       DATE '2022-01-01' + INTERVAL (n * 37) % 1800 DAY,
       ELT(1 + n % 5, 'Pending','Confirmed','Shipped','Delivered','Cancelled'),
       100 + (n * 13) % 9000
FROM seq;
ANALYZE TABLE bench_orders;

-- BEFORE: no secondary index -> "Table scan on bench_orders" over 200k rows
EXPLAIN ANALYZE
SELECT COUNT(*), SUM(amount) FROM bench_orders
WHERE  client_id = 1234 AND order_date >= '2025-01-01' AND order_date < '2026-01-01';

CREATE INDEX idx_bench_client_date ON bench_orders (client_id, order_date);

-- AFTER: "Index range scan ... using idx_bench_client_date" over a handful of rows
EXPLAIN ANALYZE
SELECT COUNT(*), SUM(amount) FROM bench_orders
WHERE  client_id = 1234 AND order_date >= '2025-01-01' AND order_date < '2026-01-01';

DROP TABLE bench_orders;     -- scratch table only
