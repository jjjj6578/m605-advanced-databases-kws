# M605 Advanced Databases – KWS Hybrid SQL + NoSQL Database

| | |
|---|---|
| **Student** | Jagruti Ramesh Girase |
| **Student ID** | GH1057897 |
| **Module** | M605 Advanced Databases |
| **Domain** | KWS Agricultural Operations – seed sales (SQL) and field trials (NoSQL) |
| **Repository** | https://github.com/jjjj6578/m605-advanced-databases-kws |
| **Video demo** | _add the new video link here_ |

A hybrid database system for a seed-breeding company modelled on KWS:

* **MySQL 8.0 – `kws_relational_db`.** Holds customers, sales districts, seed varieties, inventory lots, orders, order lines and payments. This data needs ACID transactions, foreign keys and exact `DECIMAL` money values.
* **MongoDB – `kws_agricultural_db`.** Holds field-trial documents with embedded field visits, a rich variety catalogue, free-text customer feedback and an event log. This data is semi-structured or unstructured and its fields vary by crop.
* **Python application layer.** Builds both databases from the files in `/database` and runs six cross-database business use cases.

All data is **synthetic**. No real KWS data is used.

---

## Repository structure

```text
m605-advanced-databases-kws/
├── database/                         <-- THE DATABASE PROJECT (assessable artefacts)
│   ├── mysql/
│   │   ├── 01_schema_ddl.sql                 7 tables, PK/FK/UNIQUE/CHECK/DEFAULT/ENUM, 8 indexes
│   │   ├── 02_views_procedures_triggers.sql  3 views, 1 function, 2 procedures, 3 triggers
│   │   ├── 03_sample_data.sql                2,167 rows (120 to 966 per table)
│   │   ├── 04_crud_queries.sql               CREATE/READ/UPDATE/DELETE + constraint demo
│   │   ├── 05_analytics_queries.sql          13 analytical queries (CTE, window functions, ROLLUP…)
│   │   └── 06_optimization_explain.sql       EXPLAIN / EXPLAIN ANALYZE, 200k-row benchmark
│   └── mongodb/
│       ├── schema/collections.json           $jsonSchema validators + index definitions
│       ├── data/*.json                       800 documents (>= 120 per collection)
│       ├── 01_setup_collections.js           create collections, validators, indexes, load data
│       ├── 02_crud_operations.js             CRUD incl. embedded arrays, text and geo queries
│       ├── 03_aggregation_pipelines.js       10 aggregation pipelines ($lookup, $facet, $bucket…)
│       └── 04_indexes_explain.js             COLLSCAN vs IXSCAN with explain('executionStats')
├── app/                              <-- application / integration layer (Python)
│   ├── main.py        CLI: setup | demo | sql <file> | all
│   ├── services.py    6 cross-database use cases
│   ├── setup_database.py, sql_runner.py, db.py, config.py
├── data_generator/generate_sample_data.py   reproducible data for BOTH databases (seed 605)
├── tests/            pipeline test, schema-validation test
├── docs/
│   ├── diagrams/     ER diagram, MongoDB document structure, architecture (PNG + DOT source)
│   ├── sample_output/ real console output of every script
│   └── VIDEO_SCRIPT.md
├── docker-compose.yml, requirements.txt, .env.example
```

## Entity-relationship diagram (MySQL)

![ER diagram](docs/diagrams/er_diagram.png)

```mermaid
erDiagram
    SALES_DISTRICTS ||--o{ CLIENTS : "has"
    SALES_DISTRICTS ||--o{ ORDERS : "delivers to"
    CLIENTS ||--o{ ORDERS : "places"
    ORDERS ||--|{ ORDER_ITEMS : "contains"
    SEED_VARIETIES ||--o{ SEED_LOTS : "stocked as"
    SEED_LOTS ||--o{ ORDER_ITEMS : "sold in"
    ORDERS ||--o{ PAYMENTS : "paid by"
```

## Document structure (MongoDB)

![MongoDB document structure](docs/diagrams/mongodb_document_structure.png)

## Architecture

![Architecture](docs/diagrams/architecture.png)

---

## How to run

### Prerequisites
* MySQL Server 8.0 and MongoDB Community 6.0 or newer, running locally. Alternatively, run `docker compose up -d`.
* Python 3.10+
* Optional: MySQL Workbench, MongoDB Compass and `mongosh`.

### Option A – one command (Python)
```bash
pip install -r requirements.txt
cp .env.example .env            # then put your MySQL root password in .env
python -m app.main setup        # builds BOTH databases from /database
python -m app.main demo         # runs the 6 cross-database use cases
python -m app.main sql 05_analytics_queries.sql   # runs any SQL file and prints the results
```

### Option B – run the database scripts directly
```bash
# MySQL (or open each file in MySQL Workbench and press the lightning button)
mysql -u root -p < database/mysql/01_schema_ddl.sql
mysql -u root -p kws_relational_db < database/mysql/02_views_procedures_triggers.sql
mysql -u root -p < database/mysql/03_sample_data.sql
mysql -u root -p -t kws_relational_db < database/mysql/04_crud_queries.sql
mysql -u root -p -t kws_relational_db < database/mysql/05_analytics_queries.sql
mysql -u root -p -t kws_relational_db < database/mysql/06_optimization_explain.sql

# MongoDB (run from the repository root)
mongosh "mongodb://localhost:27017" database/mongodb/01_setup_collections.js
mongosh "mongodb://localhost:27017" database/mongodb/02_crud_operations.js
mongosh "mongodb://localhost:27017" database/mongodb/03_aggregation_pipelines.js
mongosh "mongodb://localhost:27017" database/mongodb/04_indexes_explain.js
```
Alternatively, import `database/mongodb/data/*.json` with `mongoimport --jsonArray`, or through Compass.

### Tests
```bash
python tests/validate_mongo_data.py    # all sample documents satisfy the $jsonSchema validators
python tests/test_mongo_pipelines.py   # executes every pipeline from 03_aggregation_pipelines.js
```

### Regenerate the sample data (optional)
```bash
python data_generator/generate_sample_data.py   # identical output on every machine
```

---

## How the brief is covered

| Brief / rubric requirement | Where |
|---|---|
| SQL schema, normalisation (3NF), constraints | `database/mysql/01_schema_ddl.sql`, ER diagram |
| SQL indexing and optimisation | `01_schema_ddl.sql` (8 indexes), `06_optimization_explain.sql` |
| NoSQL data model, embedding vs. referencing | `database/mongodb/schema/collections.json`, document-structure diagram, report §2.3 |
| NoSQL indexes (unique, compound, multikey, text, 2dsphere, TTL) | `collections.json`, `04_indexes_explain.js` |
| At least 100 records per table and collection | `03_sample_data.sql` (120–966 rows per table), `data/*.json` (120–300 docs per collection) |
| CRUD operations | `04_crud_queries.sql`, `02_crud_operations.js` |
| Advanced queries (joins, aggregations, complex filters) | `05_analytics_queries.sql` (13 queries), `03_aggregation_pipelines.js` (10 pipelines) |
| Business logic in the database | views, `sp_place_order` (ACID), triggers in `02_views_procedures_triggers.sql` |
| SQL ↔ NoSQL integration | `app/services.py` (UC1–UC6) |
| Documentation, diagrams, sample data, video | `docs/`, report PDF, video link above |
