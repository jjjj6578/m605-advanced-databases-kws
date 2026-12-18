"""Application / integration layer: business use cases that need BOTH databases.

MySQL owns money, stock and customer identity (ACID). MongoDB owns trial
documents, catalogue content, feedback text and logs (flexible schema).
The two engines never talk to each other directly, so every cross-database
rule (referential checks, joins, reporting, audit) lives here.
"""
from datetime import datetime, timezone
from decimal import Decimal

import mysql.connector

from .db import mysql_connect, mysql_cursor, mongo_db


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _log(event_type, entity_type, entity_id, details, level="INFO"):
    """Write an audit event into MongoDB activity_logs (semi-structured)."""
    mongo_db().activity_logs.insert_one({
        "timestamp": _now(), "level": level, "event_type": event_type,
        "source": "integration-service",
        "actor": {"user_id": "svc_integration", "role": "system"},
        "entity": {"type": entity_type, "id": entity_id},
        "details": details,
    })


# ---------------------------------------------------------------------------
# UC1  Place an order (SQL transaction)  ->  audit event (NoSQL)
# ---------------------------------------------------------------------------
def place_order(client_id: int, lot_id: int, quantity: int):
    """Calls the ACID stored procedure sp_place_order. Success or failure is
    written to MongoDB activity_logs so operations can monitor the flow."""
    conn = mysql_connect()
    cur = conn.cursor()
    try:
        result = cur.callproc("sp_place_order", (client_id, lot_id, quantity, 0))
        order_id = result[3]
        conn.commit()
        cur.execute("SELECT fn_order_total(%s)", (order_id,))
        total = cur.fetchone()[0]
        _log("ORDER_PLACED", "order", order_id,
             {"order_id": order_id, "client_id": client_id, "lot_id": lot_id,
              "quantity": quantity, "order_total": float(total)})
        return {"ok": True, "order_id": order_id, "order_total": total}
    except mysql.connector.Error as err:
        conn.rollback()
        _log("ORDER_REJECTED", "client", client_id,
             {"client_id": client_id, "lot_id": lot_id, "quantity": quantity, "reason": err.msg}, level="WARN")
        return {"ok": False, "reason": err.msg}
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# UC2  Register a trial (NoSQL) with referential checks against SQL
# ---------------------------------------------------------------------------
def register_trial(doc: dict):
    """Application-level referential integrity: MongoDB cannot check that the
    host client and the variety exist in MySQL, so the service does it."""
    with mysql_cursor() as cur:
        cur.execute("SELECT client_id, is_active FROM clients WHERE client_id = %s", (doc["host_client_id"],))
        client = cur.fetchone()
        cur.execute("SELECT variety_code, crop_type FROM seed_varieties WHERE variety_code = %s",
                    (doc["variety_code"],))
        variety = cur.fetchone()
    problems = []
    if not client:
        problems.append(f"client {doc['host_client_id']} does not exist in MySQL")
    elif not client["is_active"]:
        problems.append(f"client {doc['host_client_id']} is inactive")
    if not variety:
        problems.append(f"variety {doc['variety_code']} does not exist in MySQL")
    elif variety["crop_type"] != doc["crop_type"]:
        problems.append(f"crop_type {doc['crop_type']} does not match variety ({variety['crop_type']})")
    if problems:
        _log("TRIAL_REJECTED", "trial", doc["trial_id"], {"problems": problems}, level="WARN")
        return {"ok": False, "problems": problems}
    mongo_db().field_trials.replace_one({"trial_id": doc["trial_id"]}, doc, upsert=True)
    _log("TRIAL_REGISTERED", "trial", doc["trial_id"],
         {"variety_code": doc["variety_code"], "host_client_id": doc["host_client_id"]})
    return {"ok": True, "trial_id": doc["trial_id"]}


# ---------------------------------------------------------------------------
# UC3  Customer 360: one customer view assembled from both stores
# ---------------------------------------------------------------------------
def client_360(client_id: int):
    with mysql_cursor() as cur:
        cur.execute("SELECT * FROM v_client_sales_summary WHERE client_id = %s", (client_id,))
        profile = cur.fetchone()
        cur.execute("""SELECT order_id, order_date, status, order_total, outstanding_amount
                       FROM v_order_totals WHERE client_id = %s
                       ORDER BY order_date DESC LIMIT 3""", (client_id,))
        recent_orders = cur.fetchall()
    db = mongo_db()
    trials = list(db.field_trials.find({"host_client_id": client_id},
                                       {"_id": 0, "trial_id": 1, "crop_type": 1, "variety_code": 1,
                                        "status": 1, "results.yield_t_ha": 1}).sort("season", -1))
    fb = list(db.customer_feedback.aggregate([
        {"$match": {"client_id": client_id}},
        {"$group": {"_id": None, "reviews": {"$sum": 1}, "avg_rating": {"$avg": "$rating"},
                    "last": {"$last": "$comment"}}}]))
    return {"profile": profile, "recent_orders": recent_orders, "hosted_trials": trials,
            "feedback": fb[0] if fb else {"reviews": 0, "avg_rating": None, "last": None}}


# ---------------------------------------------------------------------------
# UC4  Variety performance report: trial yields (NoSQL) + sales (SQL)
#      merged in Python and materialised back into MongoDB
# ---------------------------------------------------------------------------
TRIAL_YIELD_PIPELINE = [
    {"$match": {"status": "Harvested"}},
    {"$group": {"_id": "$variety_code", "crop_type": {"$first": "$crop_type"},
                "trials": {"$sum": 1}, "avg_yield": {"$avg": "$results.yield_t_ha"},
                "avg_resistance": {"$avg": "$results.pest_resistance_rating"}}},
]
FEEDBACK_PIPELINE = [
    {"$group": {"_id": "$variety_code", "reviews": {"$sum": 1}, "avg_rating": {"$avg": "$rating"}}},
]
SQL_VARIETY_SALES = """
    SELECT v.variety_code, v.variety_name, v.crop_type, v.unit_price,
           COALESCE(SUM(CASE WHEN o.status <> 'Cancelled' THEN oi.quantity END), 0)                 AS units_sold,
           COALESCE(SUM(CASE WHEN o.status <> 'Cancelled' THEN oi.quantity * oi.unit_price END), 0) AS revenue
    FROM   seed_varieties v
    LEFT JOIN seed_lots l    ON l.variety_id = v.variety_id
    LEFT JOIN order_items oi ON oi.lot_id    = l.lot_id
    LEFT JOIN orders o       ON o.order_id   = oi.order_id
    GROUP BY v.variety_code, v.variety_name, v.crop_type, v.unit_price
"""


def variety_performance_report():
    db = mongo_db()
    yields = {d["_id"]: d for d in db.field_trials.aggregate(TRIAL_YIELD_PIPELINE)}
    ratings = {d["_id"]: d for d in db.customer_feedback.aggregate(FEEDBACK_PIPELINE)}
    with mysql_cursor() as cur:
        cur.execute(SQL_VARIETY_SALES)
        sales = cur.fetchall()

    # crop averages for a fair "yield index" (100 = crop average)
    crop_yields = {}
    for y in yields.values():
        crop_yields.setdefault(y["crop_type"], []).append(y["avg_yield"])
    crop_avg = {c: sum(v) / len(v) for c, v in crop_yields.items()}
    crop_rev = {}
    for s in sales:
        crop_rev.setdefault(s["crop_type"], []).append(float(s["revenue"]))
    crop_rev_avg = {c: (sum(v) / len(v)) or 1 for c, v in crop_rev.items()}

    rows, generated = [], _now()
    for s in sales:
        y = yields.get(s["variety_code"])
        r = ratings.get(s["variety_code"])
        yield_index = round(100 * y["avg_yield"] / crop_avg[s["crop_type"]], 1) if y else None
        sales_index = round(100 * float(s["revenue"]) / crop_rev_avg[s["crop_type"]], 1)
        rating = round(r["avg_rating"], 2) if r else None
        # weighted score: agronomic performance 50 %, market success 30 %, customer voice 20 %
        score = round(0.5 * (yield_index or 100) + 0.3 * min(sales_index, 250) / 2.5 + 0.2 * ((rating or 3) * 20), 1)
        rows.append({
            "variety_code": s["variety_code"], "variety_name": s["variety_name"], "crop_type": s["crop_type"],
            "list_price": float(s["unit_price"]), "units_sold": int(s["units_sold"]),
            "revenue": float(s["revenue"]), "sales_index": sales_index,
            "harvested_trials": y["trials"] if y else 0,
            "avg_yield_t_ha": round(y["avg_yield"], 2) if y else None, "yield_index": yield_index,
            "reviews": r["reviews"] if r else 0, "avg_rating": rating,
            "performance_score": score, "generated_at": generated,
        })
    # materialise the report (SQL + NoSQL facts) as documents for dashboards
    for row in rows:
        db.variety_performance_report.replace_one({"variety_code": row["variety_code"]}, row, upsert=True)
    _log("REPORT_GENERATED", "report", "variety_performance", {"rows": len(rows)})
    return sorted(rows, key=lambda x: x["performance_score"], reverse=True)


# ---------------------------------------------------------------------------
# UC5  Regional insight: revenue (SQL) next to field conditions (NoSQL)
# ---------------------------------------------------------------------------
def regional_insight():
    with mysql_cursor() as cur:
        cur.execute("""SELECT d.sales_region, COUNT(DISTINCT o.order_id) AS orders,
                              ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
                       FROM orders o
                       JOIN order_items oi ON oi.order_id = o.order_id
                       JOIN sales_districts d ON d.district_id = o.delivery_district_id
                       WHERE o.status <> 'Cancelled'
                       GROUP BY d.sales_region""")
        sql_rows = {r["sales_region"]: r for r in cur.fetchall()}
    field = {d["_id"]: d for d in mongo_db().field_trials.aggregate([
        {"$unwind": "$observations"},
        {"$group": {"_id": "$location.sales_region",
                    "visits": {"$sum": 1},
                    "avg_moisture": {"$avg": "$observations.soil_moisture_pct"},
                    "high_pest_visits": {"$sum": {"$cond": [{"$eq": ["$observations.pest_pressure", "High"]}, 1, 0]}}}}])}
    out = []
    for region in sorted(set(sql_rows) | set(field)):
        s, f = sql_rows.get(region, {}), field.get(region, {})
        out.append({"sales_region": region, "orders": s.get("orders", 0),
                    "revenue": s.get("revenue", Decimal("0")),
                    "field_visits": f.get("visits", 0),
                    "avg_soil_moisture_pct": round(f["avg_moisture"], 2) if f else None,
                    "high_pest_pressure_pct": round(100 * f["high_pest_visits"] / f["visits"], 1) if f else None})
    return out


# ---------------------------------------------------------------------------
# UC6  Cross-database consistency check (orphan detection)
# ---------------------------------------------------------------------------
def consistency_check():
    with mysql_cursor() as cur:
        cur.execute("SELECT client_id FROM clients")
        client_ids = {r["client_id"] for r in cur.fetchall()}
        cur.execute("SELECT variety_code FROM seed_varieties")
        variety_codes = {r["variety_code"] for r in cur.fetchall()}
        cur.execute("SELECT order_id FROM orders")
        order_ids = {r["order_id"] for r in cur.fetchall()}
    db = mongo_db()
    checks = [
        ("field_trials.host_client_id -> clients", db.field_trials.distinct("host_client_id"), client_ids),
        ("field_trials.variety_code -> seed_varieties", db.field_trials.distinct("variety_code"), variety_codes),
        ("variety_catalog.variety_code -> seed_varieties", db.variety_catalog.distinct("variety_code"), variety_codes),
        ("customer_feedback.client_id -> clients", db.customer_feedback.distinct("client_id"), client_ids),
        ("customer_feedback.order_id -> orders", db.customer_feedback.distinct("order_id"), order_ids),
    ]
    report = []
    for name, refs, valid in checks:
        orphans = sorted(set(refs) - valid, key=str)
        report.append({"reference": name, "distinct_refs": len(refs), "orphans": len(orphans),
                       "examples": orphans[:3]})
    missing_catalog = sorted(variety_codes - set(db.variety_catalog.distinct("variety_code")))
    report.append({"reference": "seed_varieties without catalogue doc", "distinct_refs": len(variety_codes),
                   "orphans": len(missing_catalog), "examples": missing_catalog[:3]})
    return report
