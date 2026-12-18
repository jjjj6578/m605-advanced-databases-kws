-- =====================================================================
-- KWS Hybrid Database | 04_crud_queries.sql (MySQL 8.0)
-- CREATE / READ / UPDATE / DELETE on the relational tier, using real
-- business scenarios. The script is re-runnable (it cleans up its own
-- demo rows first).
-- Run: mysql -u root -p -t kws_relational_db < database/mysql/04_crud_queries.sql
-- =====================================================================
USE kws_relational_db;

-- ---------- clean-up of rows created by a previous run ----------------
UPDATE orders SET status = 'Cancelled'                      -- trigger returns stock
 WHERE status IN ('Pending','Confirmed')
   AND client_id IN (SELECT client_id FROM clients WHERE email LIKE 'demo.%@kws-demo.example.com');
DELETE FROM orders  WHERE client_id IN (SELECT client_id FROM clients WHERE email LIKE 'demo.%@kws-demo.example.com');
DELETE FROM clients WHERE email LIKE 'demo.%@kws-demo.example.com';

-- =====================================================================
-- C : CREATE
-- =====================================================================
-- C1. Onboard a new co-operative customer (district resolved by its business code)
INSERT INTO clients (coop_name, client_type, contact_first_name, contact_last_name,
                     email, phone, district_id, credit_limit)
SELECT 'Elbe-Heide Agrar Demo eG', 'Cooperative', 'Martina', 'Kruger',
       'demo.martina.kruger@kws-demo.example.com', '+49 551 123456',
       district_id, 60000.00
FROM   sales_districts WHERE district_code = 'DE-001';
SET @demo_client = LAST_INSERT_ID();

-- C2. Second customer (used later to demonstrate DELETE)
INSERT INTO clients (coop_name, client_type, contact_first_name, contact_last_name,
                     email, district_id, credit_limit)
VALUES ('Funen Seed Demo Farm', 'Farm', 'Mads', 'Holm',
        'demo.mads.holm@kws-demo.example.com',
        (SELECT MIN(district_id) FROM sales_districts WHERE country_code = 'DK'), 8000.00);
SET @demo_client_2 = LAST_INSERT_ID();

-- C3. Place an order through the transactional stored procedure
--     (locks the lot, checks stock + credit limit, writes order + line, decrements stock)
SET @lot = (SELECT lot_id FROM seed_lots WHERE quantity_on_hand >= 500 ORDER BY lot_id LIMIT 1);
SELECT lot_id, lot_number, quantity_on_hand AS stock_before FROM seed_lots WHERE lot_id = @lot;
CALL sp_place_order(@demo_client, @lot, 40, @demo_order);
SELECT @demo_order AS new_order_id;

-- C4. Add a second line to the order; unit_price omitted -> trigger fills current list price
INSERT INTO order_items (order_id, lot_id, quantity, unit_price)
VALUES (@demo_order, (SELECT lot_id FROM seed_lots WHERE lot_id <> @lot AND quantity_on_hand > 100
                       ORDER BY lot_id LIMIT 1), 10, NULL);

-- =====================================================================
-- R : READ
-- =====================================================================
-- R1. Customer card with its sales district and region
SELECT c.client_id, c.coop_name, c.client_type, d.district_name, d.sales_region, c.credit_limit
FROM   clients c JOIN sales_districts d ON d.district_id = c.district_id
WHERE  c.client_id = @demo_client;

-- R2. Full order document: header + lines + variety (4-table join)
SELECT o.order_id, o.order_date, o.status, v.variety_name, v.crop_type, l.lot_number,
       oi.quantity, oi.unit_price, oi.quantity * oi.unit_price AS line_total
FROM   orders o
JOIN   order_items oi   ON oi.order_id  = o.order_id
JOIN   seed_lots l      ON l.lot_id     = oi.lot_id
JOIN   seed_varieties v ON v.variety_id = l.variety_id
WHERE  o.order_id = @demo_order;

-- R3. Order total via the stored function and the view
SELECT fn_order_total(@demo_order) AS total_by_function;
SELECT * FROM v_order_totals WHERE order_id = @demo_order;

-- R4. Stock after the order (40 units fewer than before)
SELECT lot_id, quantity_on_hand AS stock_after FROM seed_lots WHERE lot_id = @lot;

-- =====================================================================
-- U : UPDATE
-- =====================================================================
-- U1. Workflow: confirm the order
UPDATE orders SET status = 'Confirmed' WHERE order_id = @demo_order;

-- U2. Customer requests a higher credit limit
UPDATE clients SET credit_limit = credit_limit + 15000.00, phone = '+49 551 654321'
WHERE  client_id = @demo_client;
SELECT client_id, credit_limit, phone FROM clients WHERE client_id = @demo_client;

-- U3. ATOMICITY demo: a 3 % list-price increase for all active Corn varieties,
--     inspected inside the transaction and then ROLLED BACK (nothing persists)
START TRANSACTION;
  SELECT ROUND(AVG(unit_price), 2) AS avg_corn_price_before FROM seed_varieties WHERE crop_type = 'Corn' AND is_active = 1;
  UPDATE seed_varieties SET unit_price = ROUND(unit_price * 1.03, 2)
  WHERE  crop_type = 'Corn' AND is_active = 1;
  SELECT ROUND(AVG(unit_price), 2) AS avg_corn_price_inside_txn FROM seed_varieties WHERE crop_type = 'Corn' AND is_active = 1;
ROLLBACK;
SELECT ROUND(AVG(unit_price), 2) AS avg_corn_price_after_rollback FROM seed_varieties WHERE crop_type = 'Corn' AND is_active = 1;

-- U4. Cancel the order -> trigger trg_orders_au_cancel returns the seed to stock
UPDATE orders SET status = 'Cancelled' WHERE order_id = @demo_order;
SELECT lot_id, quantity_on_hand AS stock_after_cancel FROM seed_lots WHERE lot_id = @lot;

-- =====================================================================
-- D : DELETE
-- =====================================================================
-- D1. Remove one order line
DELETE FROM order_items
WHERE  order_id = @demo_order AND lot_id <> @lot;

-- D2. Delete the cancelled order: ON DELETE CASCADE removes its remaining lines
DELETE FROM orders WHERE order_id = @demo_order;
SELECT COUNT(*) AS remaining_lines_for_deleted_order FROM order_items WHERE order_id = @demo_order;

-- D3. Delete a customer that has no orders
DELETE FROM clients WHERE client_id = @demo_client_2;
SELECT COUNT(*) AS demo_clients_left FROM clients WHERE email LIKE 'demo.%@kws-demo.example.com';

-- =====================================================================
-- CONSTRAINT ENFORCEMENT DEMO
-- Each statement below SHOULD fail. A temporary procedure captures the
-- error so the script keeps running and prints what MySQL rejected.
-- =====================================================================
DROP PROCEDURE IF EXISTS demo_expected_errors;
DELIMITER $$
CREATE PROCEDURE demo_expected_errors()
BEGIN
    DECLARE v_msg TEXT;
    DECLARE v_no  INT;
    DROP TEMPORARY TABLE IF EXISTS tmp_rejections;
    CREATE TEMPORARY TABLE tmp_rejections (test VARCHAR(60), mysql_error INT, message VARCHAR(255));

    BEGIN  -- FK RESTRICT: client 1 has orders
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Delete client that has orders', v_no, LEFT(v_msg, 255)); END;
        DELETE FROM clients WHERE client_id = (SELECT client_id FROM orders LIMIT 1);
    END;
    BEGIN  -- CHECK constraint
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Negative stock quantity', v_no, LEFT(v_msg, 255)); END;
        UPDATE seed_lots SET quantity_on_hand = -5 WHERE lot_id = 1;
    END;
    BEGIN  -- UNIQUE constraint
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Duplicate client e-mail', v_no, LEFT(v_msg, 255)); END;
        INSERT INTO clients (coop_name, contact_first_name, contact_last_name, email, district_id)
        SELECT 'Duplicate Test', 'X', 'Y', email, district_id FROM clients WHERE client_id = 1;
    END;
    BEGIN  -- FK on insert: unknown client
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Order for non-existent client', v_no, LEFT(v_msg, 255)); END;
        INSERT INTO orders (client_id, order_date, delivery_district_id) VALUES (999999, CURDATE(), 1);
    END;
    BEGIN  -- trigger business rule: overpayment
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Payment larger than balance', v_no, LEFT(v_msg, 255)); END;
        INSERT INTO payments (order_id, payment_date, amount, method, reference)
        VALUES (1, CURDATE(), 99999999.00, 'Bank Transfer', 'PAY-DEMO-OVER');
    END;
    BEGIN  -- stored procedure validation: insufficient stock (whole txn rolled back)
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN GET DIAGNOSTICS CONDITION 1 v_no = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
              INSERT INTO tmp_rejections VALUES ('Order more seed than in stock', v_no, LEFT(v_msg, 255)); END;
        CALL sp_place_order((SELECT MIN(client_id) FROM clients WHERE is_active = 1), 1, 1000000, @x);
    END;
    SELECT test, mysql_error, LEFT(message, 90) AS message FROM tmp_rejections;
    DROP TEMPORARY TABLE tmp_rejections;
END $$
DELIMITER ;
CALL demo_expected_errors();
DROP PROCEDURE demo_expected_errors;
