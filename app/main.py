"""
KWS Hybrid Database - command line entry point
==============================================

    python -m app.main setup      # build MySQL + MongoDB from /database (schema, logic, sample data)
    python -m app.main demo       # run the 6 cross-database use cases
    python -m app.main sql FILE   # run any SQL file from database/mysql and print result sets
    python -m app.main all        # setup + demo
"""
import argparse
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from tabulate import tabulate

from . import config, services
from .db import mysql_connect, mysql_cursor, mongo_db
from .setup_database import setup_all
from .sql_runner import run_sql_file


def banner(title):
    print("\n" + "=" * 78)
    print(f"  {title}")
    print("=" * 78)


def fmt(v):
    if isinstance(v, Decimal):
        return f"{v:,.2f}"
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, date):
        return v.isoformat()
    return v


def table(rows, cols=None):
    if not rows:
        print("   (no rows)")
        return
    cols = cols or list(rows[0].keys())
    print(tabulate([[fmt(r.get(c)) for c in cols] for r in rows], headers=cols, tablefmt="github",
                   disable_numparse=True))


# ---------------------------------------------------------------------------
def demo():
    db = mongo_db()

    banner("UC1  Place order: MySQL ACID transaction  ->  MongoDB audit log")
    with mysql_cursor() as cur:
        cur.execute("""SELECT s.client_id, s.coop_name, s.credit_limit, s.open_balance
                       FROM v_client_sales_summary s JOIN clients c ON c.client_id = s.client_id
                       WHERE c.is_active = 1 AND s.credit_limit - s.open_balance > 20000
                       ORDER BY s.client_id LIMIT 1""")
        client = cur.fetchone()
        cur.execute("SELECT lot_id, lot_number, quantity_on_hand FROM seed_lots WHERE quantity_on_hand > 500 "
                    "ORDER BY lot_id LIMIT 1")
        lot = cur.fetchone()
        cur.execute("SELECT client_id FROM clients WHERE is_active = 0 ORDER BY client_id LIMIT 1")
        inactive = cur.fetchone()
    print(f"Client : {client['client_id']} {client['coop_name']} (credit {client['credit_limit']:,.2f}, "
          f"open {client['open_balance']:,.2f})")
    print(f"Lot    : {lot['lot_id']} {lot['lot_number']} stock before = {lot['quantity_on_hand']}")
    attempts = [("valid order (25 units)", client["client_id"], lot["lot_id"], 25),
                ("more than in stock", client["client_id"], lot["lot_id"], 10 ** 6),
                ("inactive customer", inactive["client_id"], lot["lot_id"], 5)]
    for label, cid, lid, qty in attempts:
        res = services.place_order(cid, lid, qty)
        print(f" - {label:<24} -> " + (f"COMMITTED order {res['order_id']} total {res['order_total']:,.2f}"
                                       if res["ok"] else f"ROLLED BACK: {res['reason']}"))
    with mysql_cursor() as cur:
        cur.execute("SELECT quantity_on_hand FROM seed_lots WHERE lot_id = %s", (lot["lot_id"],))
        print(f"Lot stock after = {cur.fetchone()['quantity_on_hand']} (only the committed order reduced it)")
    print("\nLatest audit events written to MongoDB activity_logs:")
    table(list(db.activity_logs.find({"source": "integration-service"},
                                     {"_id": 0, "level": 1, "event_type": 1, "entity": 1, "details": 1})
               .sort("timestamp", -1).limit(3)))

    banner("UC2  Register field trial in MongoDB with referential checks in MySQL")
    with mysql_cursor() as cur:
        cur.execute("SELECT client_id FROM clients WHERE is_active = 1 ORDER BY client_id LIMIT 1")
        host = cur.fetchone()["client_id"]
        cur.execute("SELECT variety_code, crop_type FROM seed_varieties WHERE crop_type = 'Corn' LIMIT 1")
        var = cur.fetchone()
    base = {"season": 2027, "status": "Planned", "location": {"district_code": "DE-001", "country_code": "DE",
            "sales_region": "Central Europe", "geo": {"type": "Point", "coordinates": [9.93, 51.82]}},
            "plot": {"plot_number": 801, "area_ha": 1.5, "soil_type": "Loam"}, "observations": [],
            "created_at": services._now(), "schema_version": 2}
    good = dict(base, trial_id="TR_2027_801", crop_type=var["crop_type"], variety_code=var["variety_code"],
                host_client_id=host)
    bad = dict(base, trial_id="TR_2027_802", crop_type="Corn", variety_code="KWS-CRN-999", host_client_id=99999)
    for label, doc in [("valid trial", good), ("unknown client + variety", bad)]:
        res = services.register_trial(doc)
        print(f" - {label:<26} -> " + ("INSERTED " + res["trial_id"] if res["ok"]
                                       else "REJECTED: " + "; ".join(res["problems"])))

    banner("UC3  Customer 360 view (MySQL profile + orders, MongoDB trials + feedback)")
    with mysql_cursor() as cur:
        cur.execute("SELECT client_id FROM v_client_sales_summary ORDER BY lifetime_revenue DESC LIMIT 20")
        candidates = [r["client_id"] for r in cur.fetchall()]
    hosts = set(db.field_trials.distinct("host_client_id"))
    cid = next((c for c in candidates if c in hosts), candidates[0])
    view = services.client_360(cid)
    p = view["profile"]
    print(f"[MySQL]   {p['coop_name']} | {p['client_type']} | {p['district_name']}, {p['sales_region']}")
    print(f"          orders={p['orders_count']}  lifetime revenue={p['lifetime_revenue']:,.2f}  "
          f"open balance={p['open_balance']:,.2f}  credit limit={p['credit_limit']:,.2f}")
    table(view["recent_orders"])
    print(f"[MongoDB] hosted trials: {len(view['hosted_trials'])}")
    table([{"trial_id": t["trial_id"], "crop": t["crop_type"], "variety": t["variety_code"], "status": t["status"],
            "yield_t_ha": t.get("results", {}).get("yield_t_ha")} for t in view["hosted_trials"][:4]])
    fb = view["feedback"]
    print(f"[MongoDB] feedback: {fb['reviews']} reviews, avg rating "
          f"{round(fb['avg_rating'], 2) if fb['avg_rating'] else '-'}; latest: \"{fb['last']}\"")

    banner("UC4  Variety performance report (trial yield + sales + ratings) -> materialised in MongoDB")
    rows = [r for r in services.variety_performance_report() if r["harvested_trials"] > 0]
    table(rows[:10], ["variety_code", "variety_name", "crop_type", "harvested_trials", "avg_yield_t_ha",
                      "yield_index", "units_sold", "revenue", "avg_rating", "performance_score"])
    print(f"\n{db.variety_performance_report.count_documents({})} report documents upserted into "
          f"MongoDB collection variety_performance_report")

    banner("UC5  Regional insight: revenue (MySQL) vs. field conditions (MongoDB)")
    table(services.regional_insight())

    banner("UC6  Cross-database referential consistency check")
    table(services.consistency_check())
    print("\nAll use cases finished.")


def run_sql(path):
    p = Path(path)
    if not p.exists():
        p = config.SQL_DIR / path
    conn = mysql_connect()

    def printer(stmt, cols, rows):
        first = " ".join(stmt.split())[:110]
        print(f"\n>> {first}{'...' if len(first) == 110 else ''}")
        print(tabulate([[fmt(v) for v in r] for r in rows[:25]], headers=cols, tablefmt="github",
                       disable_numparse=True))
        if len(rows) > 25:
            print(f"   ... {len(rows) - 25} more rows")
    try:
        n = run_sql_file(conn, p, printer)
        print(f"\n{n} statements executed from {p.name}")
    finally:
        conn.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="KWS hybrid MySQL + MongoDB project")
    ap.add_argument("command", choices=["setup", "demo", "sql", "all"])
    ap.add_argument("file", nargs="?", help="SQL file for the 'sql' command")
    args = ap.parse_args(argv)
    if config.MONGO_MOCK:
        print("NOTE: KWS_MONGO_MOCK=1 -> MongoDB tier runs in-memory (mongomock), for testing only.")
    if args.command in ("setup", "all"):
        banner("SETUP  building both databases from /database")
        setup_all()
    if args.command in ("demo", "all"):
        demo()
    if args.command == "sql":
        if not args.file:
            sys.exit("usage: python -m app.main sql 05_analytics_queries.sql")
        run_sql(args.file)


if __name__ == "__main__":
    main()
