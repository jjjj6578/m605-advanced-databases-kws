# Changes since the first submission

The lecturer's feedback said the repository was mainly Python, that the database code was embedded in Python files and did not cover the required analytics, and that the database work could not be identified. This version answers that point by point. The domain stays the same: KWS Agricultural Operations.

| Feedback | Before | Now |
|---|---|---|
| Database code hidden inside Python | DDL and queries were strings in `init_kws_advanced.py` and `queries_kws.py` | Ten standalone database scripts in `/database` (6 SQL, 4 mongosh). Python only *executes* these files. |
| Not a structured database project | 2 tables, 1 collection | 7 normalised tables, 5 collections, plus views, a function, procedures and triggers |
| Analytics insufficient | 1 JOIN with LIMIT 5, 1 `$group` | 13 SQL analytical queries and 10 aggregation pipelines |
| Constraints and optimisation | Only PK/FK; indexes wrapped in `try/except: pass` | PK, FK with a chosen ON DELETE rule, UNIQUE, CHECK, NOT NULL, DEFAULT and ENUM. 8 SQL indexes and 18 MongoDB indexes, with EXPLAIN evidence and a benchmark |
| NoSQL modelling | Flat 6-field document | Embedded bounded arrays, references to MySQL, crop-specific optional fields, `$jsonSchema` validation |
| Weak cross-database link | Positional pairing (1st client gets plot 1) | Real key references (`host_client_id`, `variety_code`, `order_id`), checked by the application layer (UC2, UC6) |
| Sample data | Counter-based values (`150 + i*10`) | Realistic, reproducible generator writing both tiers from one seed |
| Did not run everywhere | Hard-coded password, no requirements file | `.env.example`, `requirements.txt`, `docker-compose.yml`, one-command setup |
