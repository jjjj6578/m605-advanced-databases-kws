-- =====================================================================
-- KWS Hybrid Database | 01_schema_ddl.sql
-- Relational tier: kws_relational_db  (MySQL 8.0, InnoDB)
-- Purpose : tables, keys, constraints (PK, FK, UNIQUE, CHECK, NOT NULL,
--           DEFAULT, ENUM domains) and performance indexes.
-- Normal form: 3NF - every non-key attribute depends on the key, the whole
--           key and nothing but the key (see report Section 2.2).
-- Run     : mysql -u root -p < database/mysql/01_schema_ddl.sql
-- =====================================================================

DROP DATABASE IF EXISTS kws_relational_db;
CREATE DATABASE kws_relational_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;
USE kws_relational_db;

-- ---------------------------------------------------------------------
-- 1. sales_districts : KWS sales territories (a district is assigned to
--    one sales region team; this is a business assignment, not derived
--    from the country, so there is no transitive dependency).
-- ---------------------------------------------------------------------
CREATE TABLE sales_districts (
    district_id     SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    district_code   VARCHAR(10)  NOT NULL,
    district_name   VARCHAR(80)  NOT NULL,
    country_code    CHAR(2)      NOT NULL,
    sales_region    ENUM('Central Europe','Eastern Europe','Scandinavia',
                         'North America','Western Europe') NOT NULL,
    CONSTRAINT pk_sales_districts PRIMARY KEY (district_id),
    CONSTRAINT uq_district_code   UNIQUE (district_code),
    CONSTRAINT chk_country_code   CHECK (country_code REGEXP '^[A-Z]{2}$')
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 2. clients : co-operatives, distributors and farms that buy seed
-- ---------------------------------------------------------------------
CREATE TABLE clients (
    client_id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
    coop_name           VARCHAR(120) NOT NULL,
    client_type         ENUM('Cooperative','Distributor','Farm') NOT NULL DEFAULT 'Cooperative',
    contact_first_name  VARCHAR(50)  NOT NULL,
    contact_last_name   VARCHAR(50)  NOT NULL,
    email               VARCHAR(120) NOT NULL,
    phone               VARCHAR(30)  NULL,
    district_id         SMALLINT UNSIGNED NOT NULL,
    credit_limit        DECIMAL(12,2) NOT NULL DEFAULT 10000.00,
    is_active           TINYINT(1)   NOT NULL DEFAULT 1,
    created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_clients        PRIMARY KEY (client_id),
    CONSTRAINT uq_clients_name   UNIQUE (coop_name),
    CONSTRAINT uq_clients_email  UNIQUE (email),
    CONSTRAINT chk_email_format  CHECK (email LIKE '%_@_%._%'),
    CONSTRAINT chk_credit_limit  CHECK (credit_limit >= 0),
    CONSTRAINT chk_is_active     CHECK (is_active IN (0,1)),
    CONSTRAINT fk_clients_district FOREIGN KEY (district_id)
        REFERENCES sales_districts (district_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 3. seed_varieties : product master (price list). Rich, crop-specific
--    marketing/agronomy content lives in MongoDB variety_catalog.
-- ---------------------------------------------------------------------
CREATE TABLE seed_varieties (
    variety_id      SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    variety_code    VARCHAR(20)  NOT NULL,
    variety_name    VARCHAR(60)  NOT NULL,
    crop_type       ENUM('Corn','Sugarbeet','Winter Wheat','Oilseed Rape','Rye','Barley') NOT NULL,
    sales_unit      VARCHAR(30)  NOT NULL,
    maturity_days   SMALLINT UNSIGNED NOT NULL,
    unit_price      DECIMAL(10,2) NOT NULL,
    launch_year     SMALLINT     NOT NULL,
    is_active       TINYINT(1)   NOT NULL DEFAULT 1,
    CONSTRAINT pk_seed_varieties PRIMARY KEY (variety_id),
    CONSTRAINT uq_variety_code   UNIQUE (variety_code),
    CONSTRAINT uq_variety_name   UNIQUE (variety_name),
    CONSTRAINT chk_unit_price    CHECK (unit_price > 0),
    CONSTRAINT chk_maturity      CHECK (maturity_days BETWEEN 60 AND 365),
    CONSTRAINT chk_launch_year   CHECK (launch_year BETWEEN 1990 AND 2100)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 4. seed_lots : physical inventory per production lot
-- ---------------------------------------------------------------------
CREATE TABLE seed_lots (
    lot_id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
    lot_number        VARCHAR(25)  NOT NULL,
    variety_id        SMALLINT UNSIGNED NOT NULL,
    production_site   VARCHAR(60)  NOT NULL,
    harvest_year      SMALLINT     NOT NULL,
    germination_rate  DECIMAL(5,2) NOT NULL,
    quantity_on_hand  INT          NOT NULL DEFAULT 0,
    storage_location  VARCHAR(15)  NULL,
    CONSTRAINT pk_seed_lots       PRIMARY KEY (lot_id),
    CONSTRAINT uq_lot_number      UNIQUE (lot_number),
    CONSTRAINT chk_germination    CHECK (germination_rate BETWEEN 0 AND 100),
    CONSTRAINT chk_stock_nonneg   CHECK (quantity_on_hand >= 0),     -- stock can never go negative
    CONSTRAINT fk_lots_variety FOREIGN KEY (variety_id)
        REFERENCES seed_varieties (variety_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 5. orders : order header (one client, one delivery district)
--    The order total is NOT stored (it would be derivable data and break
--    3NF); it is calculated from order_items in view v_order_totals.
-- ---------------------------------------------------------------------
CREATE TABLE orders (
    order_id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
    client_id             INT UNSIGNED NOT NULL,
    order_date            DATE         NOT NULL,
    status                ENUM('Pending','Confirmed','Shipped','Delivered','Cancelled') NOT NULL DEFAULT 'Pending',
    delivery_district_id  SMALLINT UNSIGNED NOT NULL,
    notes                 VARCHAR(255) NULL,
    CONSTRAINT pk_orders PRIMARY KEY (order_id),
    -- sales history must survive: a client with orders cannot be deleted
    CONSTRAINT fk_orders_client FOREIGN KEY (client_id)
        REFERENCES clients (client_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_orders_district FOREIGN KEY (delivery_district_id)
        REFERENCES sales_districts (district_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 6. order_items : resolves the M:N relationship orders <-> seed_lots
--    unit_price is the price AT TIME OF SALE (historic fact, not a copy
--    of the current list price), so storing it is correct in 3NF.
-- ---------------------------------------------------------------------
CREATE TABLE order_items (
    order_item_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    order_id       INT UNSIGNED NOT NULL,
    lot_id         INT UNSIGNED NOT NULL,
    quantity       INT          NOT NULL,
    unit_price     DECIMAL(10,2) NOT NULL,
    discount_pct   DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    CONSTRAINT pk_order_items     PRIMARY KEY (order_item_id),
    CONSTRAINT uq_order_lot       UNIQUE (order_id, lot_id),         -- one line per lot per order
    CONSTRAINT chk_item_qty       CHECK (quantity > 0),
    CONSTRAINT chk_item_price     CHECK (unit_price >= 0),
    CONSTRAINT chk_item_discount  CHECK (discount_pct BETWEEN 0 AND 50),
    -- order lines have no meaning without their order -> cascade delete
    CONSTRAINT fk_items_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_items_lot FOREIGN KEY (lot_id)
        REFERENCES seed_lots (lot_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 7. payments : money received against an order (0..n per order)
-- ---------------------------------------------------------------------
CREATE TABLE payments (
    payment_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    order_id      INT UNSIGNED NOT NULL,
    payment_date  DATE         NOT NULL,
    amount        DECIMAL(12,2) NOT NULL,
    method        ENUM('Bank Transfer','Direct Debit','Credit Card','Letter of Credit') NOT NULL,
    reference     VARCHAR(30)  NOT NULL,
    CONSTRAINT pk_payments        PRIMARY KEY (payment_id),
    CONSTRAINT uq_payment_ref     UNIQUE (reference),
    CONSTRAINT chk_payment_amount CHECK (amount > 0),
    CONSTRAINT fk_payments_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;

-- =====================================================================
-- INDEX OPTIMISATION
-- (InnoDB automatically indexes PRIMARY KEY, UNIQUE and FOREIGN KEY
--  columns; the indexes below are added for the query workload in
--  05_analytics_queries.sql - justified in 06_optimization_explain.sql)
-- =====================================================================
-- regional filters / GROUP BY sales_region
CREATE INDEX idx_district_region       ON sales_districts (sales_region, district_id);
-- client look-ups by region (via district) and by type
CREATE INDEX idx_clients_district_type ON clients (district_id, client_type);
-- "orders of client X in a date range" + time-series reports (composite, leftmost = client_id)
CREATE INDEX idx_orders_client_date    ON orders (client_id, order_date);
-- dashboards filter by status and period
CREATE INDEX idx_orders_status_date    ON orders (status, order_date);
-- crop-level reports on the product master
CREATE INDEX idx_varieties_crop        ON seed_varieties (crop_type, is_active);
-- low-stock alerts (range scan on quantity)
CREATE INDEX idx_lots_qty              ON seed_lots (quantity_on_hand);
-- covering index for revenue aggregation (order_id, quantity, price read from index only)
CREATE INDEX idx_items_order_cover     ON order_items (order_id, quantity, unit_price);
-- payment ageing reports
CREATE INDEX idx_payments_order_date   ON payments (order_id, payment_date);
