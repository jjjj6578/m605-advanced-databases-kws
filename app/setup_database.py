"""Builds BOTH databases from the files in /database.

  MySQL  : 01_schema_ddl.sql -> 02_views_procedures_triggers.sql -> 03_sample_data.sql
  MongoDB: schema/collections.json (validators + indexes) + data/*.json
"""
import json

from bson import json_util

from . import config
from .db import mysql_connect, mongo_db
from .sql_runner import run_sql_file

SQL_SETUP_FILES = ["01_schema_ddl.sql", "02_views_procedures_triggers.sql", "03_sample_data.sql"]


def setup_mysql(log=print):
    conn = mysql_connect(with_database=False)
    try:
        for name in SQL_SETUP_FILES:
            n = run_sql_file(conn, config.SQL_DIR / name)
            log(f"  [MySQL]   {name:<36} {n:>4} statements executed")
        cur = conn.cursor()
        cur.execute("USE kws_relational_db")
        log("  [MySQL]   row counts:")
        for t in ["sales_districts", "clients", "seed_varieties", "seed_lots", "orders", "order_items", "payments"]:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            log(f"              {t:<18} {cur.fetchone()[0]:>5}")
        cur.close()
    finally:
        conn.close()


def setup_mongodb(log=print):
    db = mongo_db()
    spec = json.loads((config.MONGO_DIR / "schema" / "collections.json").read_text(encoding="utf-8"))
    for name, definition in spec["collections"].items():
        db.drop_collection(name)
        if definition.get("validator") and not config.MONGO_MOCK:
            db.create_collection(name, validator=definition["validator"],
                                 validationLevel="strict", validationAction="error")
        else:
            db.create_collection(name)
        coll = db[name]
        for ix in definition["indexes"]:
            keys = [(field, direction) for field, direction in ix["keys"]]
            if config.MONGO_MOCK and any(d in ("text", "2dsphere") for _, d in keys):
                continue          # mongomock cannot build text / geo indexes
            opts = dict(ix["options"])
            if config.MONGO_MOCK:
                opts.pop("weights", None)
            coll.create_index(keys, **opts)
        data_file = config.MONGO_DIR / "data" / f"{name}.json"
        if data_file.exists():
            docs = json_util.loads(data_file.read_text(encoding="utf-8"))
            coll.insert_many(docs, ordered=True)
        index_names = [i["name"] for i in coll.list_indexes()]
        log(f"  [MongoDB] {name:<28} docs={coll.count_documents({}):>4}  indexes={index_names}")


def setup_all(log=print):
    log("Building MySQL relational tier (kws_relational_db) ...")
    setup_mysql(log)
    log("Building MongoDB document tier (kws_agricultural_db) ...")
    setup_mongodb(log)
