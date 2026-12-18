-- =====================================================================
-- KWS Hybrid Database | 02_views_procedures_triggers.sql (MySQL 8.0)
-- Business logic kept INSIDE the database: views, a stored function,
-- stored procedures with ACID transactions, and integrity triggers.
-- Run after 01_schema_ddl.sql:
--   mysql -u root -p kws_relational_db < database/mysql/02_views_procedures_triggers.sql
-- =====================================================================
USE kws_relational_db;

-- ---------------------------------------------------------------------
-- VIEWS
-- ---------------------------------------------------------------------
-- Order value, amount paid and outstanding balance per order.
-- (Sub-queries are aggregated separately so items x payments never multiply.)
CREATE OR REPLACE VIEW v_order_totals AS
SELECT  o.order_id,
        o.client_id,
        o.order_date,
        o.status,
        COALESCE(i.line_count, 0)                         AS line_count,
        COALESCE(i.order_total, 0.00)                     AS order_total,
        COALESCE(p.paid_amount, 0.00)                     AS paid_amount,
        CASE WHEN o.status = 'Cancelled' THEN 0.00            -- nothing is owed on a cancelled order
             ELSE COALESCE(i.order_total, 0) - COALESCE(p.paid_amount, 0) END AS outstanding_amount
FROM    orders o
LEFT JOIN (SELECT order_id, COUNT(*) AS line_count,
                  SUM(quantity * unit_price) AS order_total
           FROM   order_items GROUP BY order_id) i ON i.order_id = o.order_id
LEFT JOIN (SELECT order_id, SUM(amount) AS paid_amount
           FROM   payments GROUP BY order_id) p    ON p.order_id = o.order_id;

-- One row per client with region and lifetime sales KPIs.
CREATE OR REPLACE VIEW v_client_sales_summary AS
SELECT  c.client_id,
        c.coop_name,
        c.client_type,
        d.district_name,
        d.country_code,
        d.sales_region,
        c.credit_limit,
        COUNT(t.order_id)                                              AS orders_count,
        COALESCE(SUM(CASE WHEN t.status <> 'Cancelled' THEN t.order_total END), 0) AS lifetime_revenue,
        COALESCE(SUM(CASE WHEN t.status <> 'Cancelled' THEN t.outstanding_amount END), 0) AS open_balance,
        MAX(t.order_date)                                              AS last_order_date
FROM    clients c
JOIN    sales_districts d ON d.district_id = c.district_id
LEFT JOIN v_order_totals t ON t.client_id = c.client_id
GROUP BY c.client_id, c.coop_name, c.client_type, d.district_name, d.country_code,
         d.sales_region, c.credit_limit;

-- Inventory with variety details and a stock status flag.
CREATE OR REPLACE VIEW v_inventory_status AS
SELECT  l.lot_id, l.lot_number, v.variety_code, v.variety_name, v.crop_type,
        l.production_site, l.harvest_year, l.germination_rate, l.quantity_on_hand,
        CASE WHEN l.quantity_on_hand = 0   THEN 'OUT OF STOCK'
             WHEN l.quantity_on_hand < 150 THEN 'LOW'
             ELSE 'OK' END AS stock_status
FROM    seed_lots l
JOIN    seed_varieties v ON v.variety_id = l.variety_id;

DELIMITER $$

-- ---------------------------------------------------------------------
-- STORED FUNCTION : total value of one order
-- ---------------------------------------------------------------------
DROP FUNCTION IF EXISTS fn_order_total $$
CREATE FUNCTION fn_order_total(p_order_id INT UNSIGNED)
RETURNS DECIMAL(12,2)
READS SQL DATA
BEGIN
    DECLARE v_total DECIMAL(12,2);
    SELECT COALESCE(SUM(quantity * unit_price), 0) INTO v_total
    FROM   order_items WHERE order_id = p_order_id;
    RETURN v_total;
END $$

-- ---------------------------------------------------------------------
-- STORED PROCEDURE : place a single-line order as ONE ACID transaction
--   1. lock the lot row (SELECT ... FOR UPDATE) -> no overselling under concurrency
--   2. validate client status, stock and credit limit
--   3. insert order + order line, decrement stock
--   4. COMMIT, or ROLLBACK everything on any error
-- ---------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_place_order $$
CREATE PROCEDURE sp_place_order(
    IN  p_client_id INT UNSIGNED,
    IN  p_lot_id    INT UNSIGNED,
    IN  p_quantity  INT,
    OUT p_order_id  INT UNSIGNED)
BEGIN
    DECLARE v_stock       INT;
    DECLARE v_price       DECIMAL(10,2);
    DECLARE v_active      TINYINT;
    DECLARE v_district    SMALLINT UNSIGNED;
    DECLARE v_credit      DECIMAL(12,2);
    DECLARE v_open        DECIMAL(12,2);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;                      -- pass the original error to the caller
    END;

    START TRANSACTION;

    SELECT is_active, district_id, credit_limit
      INTO v_active, v_district, v_credit
      FROM clients WHERE client_id = p_client_id;
    IF v_active IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Client does not exist';
    ELSEIF v_active = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Client account is inactive';
    END IF;

    SELECT l.quantity_on_hand, v.unit_price
      INTO v_stock, v_price
      FROM seed_lots l JOIN seed_varieties v ON v.variety_id = l.variety_id
     WHERE l.lot_id = p_lot_id
       FOR UPDATE;                     -- row lock until COMMIT/ROLLBACK
    IF v_stock IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Seed lot does not exist';
    ELSEIF v_stock < p_quantity THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient stock for this seed lot';
    END IF;

    SELECT COALESCE(SUM(outstanding_amount), 0) INTO v_open
      FROM v_order_totals
     WHERE client_id = p_client_id AND status <> 'Cancelled';
    IF v_open + (v_price * p_quantity) > v_credit THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Credit limit exceeded';
    END IF;

    INSERT INTO orders (client_id, order_date, status, delivery_district_id)
    VALUES (p_client_id, CURDATE(), 'Pending', v_district);
    SET p_order_id = LAST_INSERT_ID();

    INSERT INTO order_items (order_id, lot_id, quantity, unit_price)
    VALUES (p_order_id, p_lot_id, p_quantity, v_price);

    UPDATE seed_lots SET quantity_on_hand = quantity_on_hand - p_quantity
     WHERE lot_id = p_lot_id;

    COMMIT;
END $$

-- ---------------------------------------------------------------------
-- STORED PROCEDURE : regional sales report for a given year
-- ---------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_regional_sales_report $$
CREATE PROCEDURE sp_regional_sales_report(IN p_year INT)
BEGIN
    SELECT  d.sales_region,
            COUNT(DISTINCT o.order_id)                AS orders,
            COUNT(DISTINCT o.client_id)               AS buying_clients,
            ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
            ROUND(SUM(oi.quantity * oi.unit_price) / COUNT(DISTINCT o.order_id), 2) AS avg_order_value
    FROM    orders o
    JOIN    order_items oi    ON oi.order_id = o.order_id
    JOIN    sales_districts d ON d.district_id = o.delivery_district_id
    WHERE   o.status <> 'Cancelled'
      AND   o.order_date >= MAKEDATE(p_year, 1)
      AND   o.order_date <  MAKEDATE(p_year + 1, 1)          -- sargable date range (uses index)
    GROUP BY d.sales_region
    ORDER BY revenue DESC;
END $$

-- ---------------------------------------------------------------------
-- TRIGGERS
-- ---------------------------------------------------------------------
-- (a) default the line price to the current list price when not supplied
DROP TRIGGER IF EXISTS trg_order_items_bi $$
CREATE TRIGGER trg_order_items_bi
BEFORE INSERT ON order_items
FOR EACH ROW
BEGIN
    IF NEW.unit_price IS NULL THEN
        SET NEW.unit_price = (SELECT v.unit_price
                                FROM seed_lots l JOIN seed_varieties v ON v.variety_id = l.variety_id
                               WHERE l.lot_id = NEW.lot_id);
    END IF;
END $$

-- (b) business rule: a payment may never exceed the open balance of its order
DROP TRIGGER IF EXISTS trg_payments_bi $$
CREATE TRIGGER trg_payments_bi
BEFORE INSERT ON payments
FOR EACH ROW
BEGIN
    DECLARE v_total DECIMAL(12,2);
    DECLARE v_paid  DECIMAL(12,2);
    SET v_total = fn_order_total(NEW.order_id);
    SELECT COALESCE(SUM(amount), 0) INTO v_paid FROM payments WHERE order_id = NEW.order_id;
    IF v_paid + NEW.amount > v_total THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Payment exceeds outstanding order balance';
    END IF;
END $$

-- (c) cancelling an order that has not shipped returns its seed to stock
DROP TRIGGER IF EXISTS trg_orders_au_cancel $$
CREATE TRIGGER trg_orders_au_cancel
AFTER UPDATE ON orders
FOR EACH ROW
BEGIN
    IF NEW.status = 'Cancelled' AND OLD.status IN ('Pending','Confirmed') THEN
        UPDATE seed_lots l
          JOIN order_items oi ON oi.lot_id = l.lot_id
           SET l.quantity_on_hand = l.quantity_on_hand + oi.quantity
         WHERE oi.order_id = NEW.order_id;
    END IF;
END $$

DELIMITER ;
