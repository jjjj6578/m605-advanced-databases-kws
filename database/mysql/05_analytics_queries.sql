-- =====================================================================
-- KWS Hybrid Database | 05_analytics_queries.sql (MySQL 8.0)
-- Business analytics on the relational tier: multi-table JOINs,
-- GROUP BY / ROLLUP, HAVING, sub-queries, CTEs (incl. recursive),
-- window functions (RANK, DENSE_RANK, NTILE, LAG, running SUM) and
-- conditional aggregation (pivot).
-- Run: mysql -u root -p -t kws_relational_db < database/mysql/05_analytics_queries.sql
-- =====================================================================
USE kws_relational_db;

-- "As-of" date = latest order in the data, so results are stable whenever the script runs.
SET @as_of = (SELECT MAX(order_date) FROM orders WHERE client_id IN
              (SELECT client_id FROM clients WHERE email NOT LIKE 'demo.%'));

-- ---------------------------------------------------------------------
-- A1. Revenue by sales region and crop, with sub-totals and grand total
--     Business question: where does our seed revenue come from?
-- ---------------------------------------------------------------------
SELECT  COALESCE(d.sales_region, '== ALL REGIONS ==')     AS sales_region,
        COALESCE(v.crop_type,   '-- region total --')      AS crop_type,
        COUNT(DISTINCT o.order_id)                         AS orders,
        SUM(oi.quantity)                                   AS units_sold,
        ROUND(SUM(oi.quantity * oi.unit_price), 2)         AS revenue
FROM    orders o
JOIN    order_items oi    ON oi.order_id  = o.order_id
JOIN    seed_lots l       ON l.lot_id     = oi.lot_id
JOIN    seed_varieties v  ON v.variety_id = l.variety_id
JOIN    sales_districts d ON d.district_id = o.delivery_district_id
WHERE   o.status <> 'Cancelled'
GROUP BY d.sales_region, v.crop_type WITH ROLLUP;

-- ---------------------------------------------------------------------
-- A2. Monthly revenue trend: recursive CTE builds a full month calendar
--     (months without sales show 0), window functions add running total
--     and month-over-month growth.
-- ---------------------------------------------------------------------
WITH RECURSIVE months AS (
        SELECT DATE_FORMAT(MIN(order_date), '%Y-%m-01') AS month_start FROM orders
        UNION ALL
        SELECT DATE_ADD(month_start, INTERVAL 1 MONTH) FROM months
        WHERE  DATE_ADD(month_start, INTERVAL 1 MONTH) <= @as_of
),
monthly AS (
        SELECT DATE_FORMAT(o.order_date, '%Y-%m-01') AS month_start,
               SUM(oi.quantity * oi.unit_price)      AS revenue
        FROM   orders o JOIN order_items oi ON oi.order_id = o.order_id
        WHERE  o.status <> 'Cancelled'
        GROUP BY DATE_FORMAT(o.order_date, '%Y-%m-01')
)
SELECT  DATE_FORMAT(m.month_start, '%Y-%m')                               AS month,
        ROUND(COALESCE(x.revenue, 0), 2)                                   AS revenue,
        ROUND(SUM(COALESCE(x.revenue, 0)) OVER (PARTITION BY YEAR(m.month_start)
                                                ORDER BY m.month_start), 2) AS ytd_revenue,
        ROUND(100 * (COALESCE(x.revenue, 0) - LAG(COALESCE(x.revenue, 0)) OVER (ORDER BY m.month_start))
              / NULLIF(LAG(COALESCE(x.revenue, 0)) OVER (ORDER BY m.month_start), 0), 1) AS mom_growth_pct
FROM    months m
LEFT JOIN monthly x ON x.month_start = m.month_start
ORDER BY m.month_start;

-- ---------------------------------------------------------------------
-- A3. Top 10 customers by revenue, their rank and share of total revenue
-- ---------------------------------------------------------------------
SELECT  RANK() OVER (ORDER BY lifetime_revenue DESC)                     AS revenue_rank,
        coop_name, client_type, sales_region, orders_count,
        lifetime_revenue,
        ROUND(100 * lifetime_revenue / SUM(lifetime_revenue) OVER (), 2) AS pct_of_total
FROM    v_client_sales_summary
ORDER BY lifetime_revenue DESC
LIMIT 10;

-- ---------------------------------------------------------------------
-- A4. Top 3 best-selling varieties within each crop (DENSE_RANK per partition)
-- ---------------------------------------------------------------------
WITH variety_sales AS (
        SELECT v.crop_type, v.variety_code, v.variety_name,
               SUM(oi.quantity)                         AS units,
               ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
        FROM   order_items oi
        JOIN   orders o         ON o.order_id   = oi.order_id AND o.status <> 'Cancelled'
        JOIN   seed_lots l      ON l.lot_id     = oi.lot_id
        JOIN   seed_varieties v ON v.variety_id = l.variety_id
        GROUP BY v.crop_type, v.variety_code, v.variety_name
),
ranked AS (
        SELECT *, DENSE_RANK() OVER (PARTITION BY crop_type ORDER BY revenue DESC) AS rank_in_crop
        FROM   variety_sales
)
SELECT crop_type, rank_in_crop, variety_code, variety_name, units, revenue
FROM   ranked WHERE rank_in_crop <= 3
ORDER BY crop_type, rank_in_crop;

-- ---------------------------------------------------------------------
-- A5. Credit-risk watch list: open balance above 40 % of the credit limit
-- ---------------------------------------------------------------------
SELECT  client_id, coop_name, sales_region, credit_limit, open_balance,
        ROUND(100 * open_balance / credit_limit, 1) AS pct_of_limit_used
FROM    v_client_sales_summary
WHERE   open_balance > 0
HAVING  pct_of_limit_used > 40
ORDER BY pct_of_limit_used DESC;

-- ---------------------------------------------------------------------
-- A6. Dormant customers: active clients with no order in the last 180 days
--     (correlated NOT EXISTS anti-join, uses idx_orders_client_date)
-- ---------------------------------------------------------------------
SELECT  c.client_id, c.coop_name, d.sales_region,
        (SELECT MAX(o2.order_date) FROM orders o2 WHERE o2.client_id = c.client_id) AS last_order
FROM    clients c
JOIN    sales_districts d ON d.district_id = c.district_id
WHERE   c.is_active = 1
  AND   NOT EXISTS (SELECT 1 FROM orders o
                    WHERE  o.client_id = c.client_id
                      AND  o.order_date >= @as_of - INTERVAL 180 DAY)
ORDER BY last_order IS NULL, last_order
LIMIT 15;

-- ---------------------------------------------------------------------
-- A7. Low-stock alert with 12-month demand, so planners can re-allocate
-- ---------------------------------------------------------------------
SELECT  inv.lot_number, inv.variety_name, inv.crop_type, inv.quantity_on_hand,
        COALESCE(dem.units_last_12m, 0) AS units_last_12m,
        inv.stock_status
FROM    v_inventory_status inv
LEFT JOIN (SELECT oi.lot_id, SUM(oi.quantity) AS units_last_12m
           FROM   order_items oi JOIN orders o ON o.order_id = oi.order_id
           WHERE  o.status <> 'Cancelled' AND o.order_date >= @as_of - INTERVAL 12 MONTH
           GROUP BY oi.lot_id) dem ON dem.lot_id = inv.lot_id
WHERE   inv.stock_status <> 'OK'
ORDER BY inv.quantity_on_hand;

-- ---------------------------------------------------------------------
-- A8. Payment behaviour: average days from order to first payment,
--     by payment method and sales region
-- ---------------------------------------------------------------------
WITH first_payment AS (
        SELECT p.order_id, MIN(p.payment_date) AS first_paid,
               SUBSTRING_INDEX(GROUP_CONCAT(p.method ORDER BY p.payment_date), ',', 1) AS method
        FROM   payments p GROUP BY p.order_id
)
SELECT  d.sales_region, fp.method,
        COUNT(*)                                              AS paid_orders,
        ROUND(AVG(DATEDIFF(fp.first_paid, o.order_date)), 1)  AS avg_days_to_pay,
        MAX(DATEDIFF(fp.first_paid, o.order_date))            AS slowest_days
FROM    first_payment fp
JOIN    orders o          ON o.order_id = fp.order_id
JOIN    sales_districts d ON d.district_id = o.delivery_district_id
GROUP BY d.sales_region, fp.method
ORDER BY d.sales_region, avg_days_to_pay;

-- ---------------------------------------------------------------------
-- A9. Seasonality pivot: units sold per crop and quarter
--     (conditional aggregation turns rows into columns)
-- ---------------------------------------------------------------------
SELECT  v.crop_type,
        SUM(CASE WHEN QUARTER(o.order_date) = 1 THEN oi.quantity ELSE 0 END) AS q1_units,
        SUM(CASE WHEN QUARTER(o.order_date) = 2 THEN oi.quantity ELSE 0 END) AS q2_units,
        SUM(CASE WHEN QUARTER(o.order_date) = 3 THEN oi.quantity ELSE 0 END) AS q3_units,
        SUM(CASE WHEN QUARTER(o.order_date) = 4 THEN oi.quantity ELSE 0 END) AS q4_units,
        SUM(oi.quantity)                                                     AS total_units
FROM    order_items oi
JOIN    orders o         ON o.order_id = oi.order_id AND o.status <> 'Cancelled'
JOIN    seed_lots l      ON l.lot_id = oi.lot_id
JOIN    seed_varieties v ON v.variety_id = l.variety_id
GROUP BY v.crop_type
ORDER BY total_units DESC;

-- ---------------------------------------------------------------------
-- A10. Customer segmentation into revenue quartiles (NTILE)
-- ---------------------------------------------------------------------
WITH seg AS (
        SELECT client_id, client_type, lifetime_revenue,
               NTILE(4) OVER (ORDER BY lifetime_revenue DESC) AS quartile
        FROM   v_client_sales_summary
        WHERE  lifetime_revenue > 0
)
SELECT  CASE quartile WHEN 1 THEN 'A - Key account' WHEN 2 THEN 'B - Growth'
                      WHEN 3 THEN 'C - Standard'    ELSE 'D - Occasional' END AS segment,
        COUNT(*)                          AS clients,
        ROUND(MIN(lifetime_revenue), 2)   AS min_revenue,
        ROUND(MAX(lifetime_revenue), 2)   AS max_revenue,
        ROUND(SUM(lifetime_revenue), 2)   AS segment_revenue,
        SUM(client_type = 'Cooperative')  AS cooperatives,
        SUM(client_type = 'Distributor')  AS distributors,
        SUM(client_type = 'Farm')         AS farms
FROM    seg
GROUP BY quartile
ORDER BY quartile;

-- ---------------------------------------------------------------------
-- A11. Discount analysis: list-price value given away, per client type
-- ---------------------------------------------------------------------
SELECT  c.client_type,
        COUNT(*)                                                   AS order_lines,
        ROUND(AVG(oi.discount_pct), 2)                             AS avg_discount_pct,
        ROUND(SUM(oi.quantity * oi.unit_price), 2)                 AS net_revenue,
        ROUND(SUM(oi.quantity * oi.unit_price * oi.discount_pct / (100 - oi.discount_pct)), 2) AS discount_value
FROM    order_items oi
JOIN    orders o  ON o.order_id = oi.order_id AND o.status <> 'Cancelled'
JOIN    clients c ON c.client_id = o.client_id
GROUP BY c.client_type
ORDER BY discount_value DESC;

-- ---------------------------------------------------------------------
-- A12. Above-average orders: orders larger than the average order value
--      of their own sales region (correlated sub-query on a derived table)
-- ---------------------------------------------------------------------
WITH ov AS (
        SELECT t.order_id, t.order_date, t.order_total, d.sales_region, c.coop_name
        FROM   v_order_totals t
        JOIN   orders o          ON o.order_id = t.order_id
        JOIN   clients c         ON c.client_id = t.client_id
        JOIN   sales_districts d ON d.district_id = o.delivery_district_id
        WHERE  t.status <> 'Cancelled'
)
SELECT  ov.sales_region, ov.order_id, ov.coop_name, ov.order_date, ov.order_total,
        ROUND((SELECT AVG(x.order_total) FROM ov x WHERE x.sales_region = ov.sales_region), 2) AS region_avg
FROM    ov
WHERE   ov.order_total > 2 * (SELECT AVG(x.order_total) FROM ov x WHERE x.sales_region = ov.sales_region)
ORDER BY ov.sales_region, ov.order_total DESC;

-- ---------------------------------------------------------------------
-- A13. Parameterised report from a stored procedure
-- ---------------------------------------------------------------------
CALL sp_regional_sales_report(2025);
CALL sp_regional_sales_report(2026);
