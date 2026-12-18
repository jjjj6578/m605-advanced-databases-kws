"""
KWS Hybrid Database - deterministic sample data generator
=========================================================

Generates realistic, synthetic (NOT real KWS) data for both tiers from ONE seed,
so the relational rows and the MongoDB documents reference each other correctly:

  MySQL  -> database/mysql/03_sample_data.sql   (multi-row INSERT statements)
  MongoDB-> database/mongodb/data/*.json         (Extended JSON arrays for mongoimport)

Every table / collection receives at least 100 records.
Run:  python data_generator/generate_sample_data.py
The output is identical on every machine (fixed random seed + fixed reference date).
"""
import json
import random
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

SEED = 605
REF_DATE = date(2026, 11, 30)          # fixed "today" so data is reproducible
rng = random.Random(SEED)

ROOT = Path(__file__).resolve().parents[1]
SQL_OUT = ROOT / "database" / "mysql" / "03_sample_data.sql"
JSON_DIR = ROOT / "database" / "mongodb" / "data"


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------
# 1. SALES DISTRICTS (120)
# --------------------------------------------------------------------------
COUNTRY_AREAS = {
    # country: (default sales region, [areas], lat, lon)
    "DE": ("Central Europe", ["Lower Saxony", "Saxony-Anhalt", "Bavaria", "Brandenburg", "Mecklenburg",
                              "Thuringia", "Hesse", "Westphalia", "Schleswig-Holstein", "Baden"], 51.2, 10.4),
    "AT": ("Central Europe", ["Lower Austria", "Upper Austria", "Burgenland", "Styria"], 47.8, 15.4),
    "CH": ("Central Europe", ["Bern", "Vaud", "Zurich"], 46.9, 7.8),
    "CZ": ("Central Europe", ["Bohemia", "Moravia", "Vysocina"], 49.6, 15.3),
    "PL": ("Eastern Europe", ["Greater Poland", "Kuyavia", "Lublin", "Silesia", "Pomerania", "Masovia"], 52.1, 19.1),
    "RO": ("Eastern Europe", ["Banat", "Muntenia", "Moldavia", "Dobruja"], 45.3, 25.6),
    "UA": ("Eastern Europe", ["Poltava", "Vinnytsia", "Kirovohrad", "Cherkasy"], 49.0, 32.0),
    "HU": ("Eastern Europe", ["Bacs-Kiskun", "Bekes", "Hajdu-Bihar"], 47.0, 19.8),
    "DK": ("Scandinavia", ["Jutland", "Funen", "Zealand"], 55.9, 9.6),
    "SE": ("Scandinavia", ["Skane", "Ostergotland", "Vastra Gotaland"], 56.9, 14.2),
    "FI": ("Scandinavia", ["Uusimaa", "Satakunta"], 61.0, 23.5),
    "NO": ("Scandinavia", ["Ostfold", "Innlandet"], 60.2, 11.1),
    "US": ("North America", ["Iowa", "Illinois", "Nebraska", "Minnesota", "North Dakota", "Idaho"], 42.0, -94.0),
    "CA": ("North America", ["Ontario", "Manitoba", "Alberta"], 49.5, -98.0),
    "FR": ("Western Europe", ["Picardie", "Champagne", "Beauce", "Normandie"], 49.0, 2.5),
    "NL": ("Western Europe", ["Groningen", "Flevoland", "Zeeland"], 52.6, 5.6),
    "BE": ("Western Europe", ["Flanders", "Hainaut"], 50.7, 4.1),
    "GB": ("Western Europe", ["Lincolnshire", "Norfolk", "Yorkshire"], 53.0, -0.4),
}
SUFFIXES = ["North", "South", "East", "West", "Central"]

districts = []
pool = []
for cc, (reg, areas, lat, lon) in COUNTRY_AREAS.items():
    for a in areas:
        pool.append((cc, reg, a, lat, lon))
i = 0
while len(districts) < 120:
    cc, reg, area, lat, lon = pool[i % len(pool)]
    suffix = SUFFIXES[(i // len(pool)) % len(SUFFIXES)]
    # KWS sales regions are business territories: a few districts are managed by a
    # neighbouring region's team (e.g. eastern AT/CZ by the Eastern Europe team).
    sales_region = reg
    if cc in ("AT", "CZ") and suffix in ("East",):
        sales_region = "Eastern Europe"
    if cc == "CA" and suffix == "East":
        sales_region = "North America"
    did = len(districts) + 1
    districts.append({
        "district_id": did,
        "district_code": f"{cc}-{did:03d}",
        "district_name": f"{area} {suffix}",
        "country_code": cc,
        "sales_region": sales_region,
        "lat": round(lat + rng.uniform(-1.2, 1.2), 4),
        "lon": round(lon + rng.uniform(-1.8, 1.8), 4),
    })
    i += 1

# --------------------------------------------------------------------------
# 2. CLIENTS (150)
# --------------------------------------------------------------------------
NAMES = {
    "DE": (["Lukas", "Anna", "Jonas", "Lea", "Felix", "Marie", "Tobias", "Katrin"], ["Muller", "Schmidt", "Wagner", "Becker", "Hoffmann", "Krause"]),
    "AT": (["Florian", "Julia", "Stefan"], ["Gruber", "Huber", "Bauer"]),
    "CH": (["Reto", "Sabine"], ["Meier", "Keller"]),
    "CZ": (["Jan", "Petra", "Tomas"], ["Novak", "Dvorak", "Svoboda"]),
    "PL": (["Piotr", "Agnieszka", "Tomasz", "Katarzyna"], ["Kowalski", "Nowak", "Wisniewski", "Wojcik"]),
    "RO": (["Andrei", "Ioana", "Mihai"], ["Popescu", "Ionescu", "Stan"]),
    "UA": (["Oleksandr", "Olena", "Andriy"], ["Shevchenko", "Kovalenko", "Bondarenko"]),
    "HU": (["Bence", "Zsofia", "Gabor"], ["Nagy", "Kovacs", "Toth"]),
    "DK": (["Mads", "Freja", "Soren"], ["Jensen", "Nielsen", "Hansen"]),
    "SE": (["Erik", "Elin", "Lars"], ["Andersson", "Johansson", "Karlsson"]),
    "FI": (["Mikko", "Aino"], ["Virtanen", "Korhonen"]),
    "NO": (["Ola", "Ingrid"], ["Hansen", "Olsen"]),
    "US": (["Michael", "Jennifer", "David", "Sarah", "Kevin"], ["Miller", "Johnson", "Anderson", "Peterson", "Schultz"]),
    "CA": (["Liam", "Chloe", "Ethan"], ["Tremblay", "Wilson", "Martin"]),
    "FR": (["Pierre", "Camille", "Julien"], ["Dubois", "Lefevre", "Moreau"]),
    "NL": (["Daan", "Sanne", "Bram"], ["de Vries", "Jansen", "Bakker"]),
    "BE": (["Wout", "Lotte"], ["Peeters", "Maes"]),
    "GB": (["Oliver", "Emma", "Harry"], ["Smith", "Taylor", "Brown"]),
}
COOP_WORDS = {
    "Cooperative": ["Agri Cooperative", "Farmers Co-op", "Growers Union", "Agrar eG", "Rolnicza Spoldzielnia"],
    "Distributor": ["Seed Distribution", "Agro Trade", "Seed Supply Ltd", "Crop Inputs GmbH"],
    "Farm": ["Family Farm", "Estate Farm", "Agri Holding", "Landgut"],
}
CLIENT_TYPES = ["Cooperative"] * 6 + ["Distributor"] * 2 + ["Farm"] * 3

clients = []
used_names = set()
for cid in range(1, 151):
    d = districts[rng.randrange(len(districts))]
    ctype = rng.choice(CLIENT_TYPES)
    first = rng.choice(NAMES[d["country_code"]][0])
    last = rng.choice(NAMES[d["country_code"]][1])
    base = f"{d['district_name']} {rng.choice(COOP_WORDS[ctype])}"
    name = base
    n = 2
    while name in used_names:
        name = f"{base} {n}"
        n += 1
    used_names.add(name)
    slug = "".join(ch for ch in first.lower() if ch.isalpha())
    lslug = "".join(ch for ch in last.lower() if ch.isalpha())
    clients.append({
        "client_id": cid,
        "coop_name": name,
        "client_type": ctype,
        "contact_first_name": first,
        "contact_last_name": last,
        "email": f"{slug}.{lslug}{cid}@{d['country_code'].lower()}-agri.example.com",
        "phone": f"+{rng.randint(30, 49)} {rng.randint(100, 999)} {rng.randint(100000, 999999)}",
        "district_id": d["district_id"],
        "credit_limit": money({"Cooperative": rng.randrange(40000, 150001, 500),
                               "Distributor": rng.randrange(80000, 250001, 1000),
                               "Farm": rng.randrange(20000, 60001, 500)}[ctype]),
        "is_active": 0 if rng.random() < 0.06 else 1,
        "created_at": datetime(2023, 1, 1) + timedelta(days=rng.randrange(0, 1000), hours=rng.randrange(8, 18)),
    })

# --------------------------------------------------------------------------
# 3. SEED VARIETIES (120)
# --------------------------------------------------------------------------
CROPS = {
    # crop: (code, unit, price range per unit, maturity range days, count)
    "Corn": ("CRN", "Unit (50k seeds)", (165, 265), (95, 140), 26),
    "Sugarbeet": ("SBT", "Unit (100k pellets)", (210, 330), (160, 200), 24),
    "Winter Wheat": ("WWT", "Bag (25 kg)", (32, 58), (270, 310), 22),
    "Oilseed Rape": ("OSR", "Unit (1.5M seeds)", (95, 175), (290, 330), 20),
    "Rye": ("RYE", "Unit (1M seeds)", (70, 120), (280, 310), 16),
    "Barley": ("BRL", "Bag (25 kg)", (28, 50), (100, 280), 12),
}
SYL_A = ["Al", "Bra", "Cel", "Del", "Em", "For", "Gal", "Hel", "Ix", "Jun", "Kel", "Lum", "Mar", "Nor",
         "Or", "Pra", "Quin", "Ros", "Sol", "Tor", "Ul", "Val", "Wil", "Xan", "Zel"]
SYL_B = ["ano", "ido", "eus", "ina", "ora", "ex", "ium", "ando", "ita", "on", "aro", "ent", "ilo", "ys"]
varieties = []
used_vn = set()
vid = 0
for crop, (code, unit, prange, mrange, count) in CROPS.items():
    for k in range(1, count + 1):
        vid += 1
        while True:
            vn = "KWS " + rng.choice(SYL_A) + rng.choice(SYL_B)
            if vn not in used_vn:
                used_vn.add(vn)
                break
        varieties.append({
            "variety_id": vid,
            "variety_code": f"KWS-{code}-{k:03d}",
            "variety_name": vn.upper() if crop in ("Sugarbeet",) else vn,
            "crop_type": crop,
            "sales_unit": unit,
            "maturity_days": rng.randint(*mrange),
            "unit_price": money(rng.randint(prange[0] * 100, prange[1] * 100) / 100),
            "launch_year": rng.randint(2015, 2026),
            "is_active": 0 if rng.random() < 0.08 else 1,
        })
VAR_BY_ID = {v["variety_id"]: v for v in varieties}

# --------------------------------------------------------------------------
# 4. SEED LOTS (inventory, 140)
# --------------------------------------------------------------------------
SITES = ["Einbeck Plant (DE)", "Klein Wanzleben Plant (DE)", "Szarvas Plant (HU)", "Kutno Plant (PL)",
         "Waterloo Plant (US)", "Nerac Plant (FR)", "Bergen op Zoom Plant (NL)", "Craiova Plant (RO)"]
lots = []
for lid in range(1, 141):
    v = varieties[(lid - 1) % len(varieties)] if lid <= len(varieties) else rng.choice(varieties)
    hy = rng.choice([2024, 2025, 2025, 2026])
    lots.append({
        "lot_id": lid,
        "lot_number": f"L{hy}-{v['variety_code'][4:7]}-{lid:04d}",
        "variety_id": v["variety_id"],
        "production_site": rng.choice(SITES),
        "harvest_year": hy,
        "germination_rate": money(rng.uniform(88.0, 99.5)),
        "quantity_on_hand": rng.randint(40, 2500),
        "storage_location": f"WH-{rng.choice('ABCDEF')}{rng.randint(1, 30):02d}",
    })

# --------------------------------------------------------------------------
# 5. ORDERS (320) / 6. ORDER ITEMS (~850) / 7. PAYMENTS
# --------------------------------------------------------------------------
def seasonal_date():
    # seed buying peaks before spring sowing (Jan-Apr) and autumn sowing (Aug-Sep)
    while True:
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, (REF_DATE - date(2025, 1, 1)).days + 1))
        weight = 1.0 if d.month in (1, 2, 3, 4, 8, 9) else 0.35
        if rng.random() < weight:
            return d

orders, items, payments = [], [], []
active_clients = [c for c in clients if c["is_active"]]
order_dates = sorted(seasonal_date() for _ in range(320))
iid = 0
pid = 0
for oid, od in enumerate(order_dates, start=1):
    c = rng.choice(active_clients)
    age = (REF_DATE - od).days
    if age < 10:
        status = rng.choice(["Pending", "Pending", "Confirmed"])
    elif age < 30:
        status = rng.choice(["Confirmed", "Shipped", "Shipped"])
    else:
        status = "Cancelled" if rng.random() < 0.05 else "Delivered"
    orders.append({"order_id": oid, "client_id": c["client_id"], "order_date": od, "status": status,
                   "delivery_district_id": c["district_id"],
                   "notes": rng.choice([None, None, None, "Deliver before sowing window",
                                        "Split delivery requested", "Treated seed only",
                                        "Call contact before delivery"])})
    total = Decimal("0")
    chosen = rng.sample(lots, rng.randint(1, 5))
    for lot in chosen:
        iid += 1
        v = VAR_BY_ID[lot["variety_id"]]
        qty = rng.randint(5, 120)
        discount = Decimal(str(rng.choice([0, 0, 0, 0.03, 0.05, 0.08])))
        price = money(v["unit_price"] * (1 - discount))
        items.append({"order_item_id": iid, "order_id": oid, "lot_id": lot["lot_id"],
                      "quantity": qty, "unit_price": price, "discount_pct": money(discount * 100)})
        total += price * qty
    if status in ("Shipped", "Delivered"):
        r = rng.random()
        if r < 0.70:      # fully paid in one payment
            parts = [total]
        elif r < 0.85:    # paid in two instalments
            first = money(total * Decimal("0.5"))
            parts = [first, total - first]
        else:             # partially paid -> outstanding balance
            parts = [money(total * Decimal(str(rng.choice([0.3, 0.5, 0.6]))))]
        pay_day = od
        for p in parts:
            pid += 1
            pay_day = pay_day + timedelta(days=rng.randint(5, 40))
            if pay_day > REF_DATE:
                pay_day = REF_DATE
            payments.append({"payment_id": pid, "order_id": oid, "payment_date": pay_day, "amount": money(p),
                             "method": rng.choice(["Bank Transfer", "Bank Transfer", "Direct Debit",
                                                   "Credit Card", "Letter of Credit"]),
                             "reference": f"PAY-{od.year}-{pid:05d}"})

# --------------------------------------------------------------------------
# write SQL
# --------------------------------------------------------------------------
def sql_val(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, datetime):
        return f"'{v:%Y-%m-%d %H:%M:%S}'"
    if isinstance(v, date):
        return f"'{v:%Y-%m-%d}'"
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def inserts(table, cols, rows, chunk=50):
    out = []
    for s in range(0, len(rows), chunk):
        part = rows[s:s + chunk]
        vals = ",\n".join("  (" + ", ".join(sql_val(r[c]) for c in cols) + ")" for r in part)
        out.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES\n{vals};\n")
    return "\n".join(out)


def write_sql():
    parts = [
        "-- =====================================================================",
        "-- KWS Hybrid Database | 03_sample_data.sql (MySQL 8.0)",
        "-- AUTO-GENERATED by data_generator/generate_sample_data.py (seed=605).",
        "-- Synthetic data only - no real KWS customer or trial data is used.",
        f"-- Row counts: sales_districts={len(districts)}, clients={len(clients)}, "
        f"seed_varieties={len(varieties)}, seed_lots={len(lots)},",
        f"--             orders={len(orders)}, order_items={len(items)}, payments={len(payments)}",
        "-- =====================================================================",
        "USE kws_relational_db;",
        "SET FOREIGN_KEY_CHECKS = 0;",
        "TRUNCATE TABLE payments; TRUNCATE TABLE order_items; TRUNCATE TABLE orders;",
        "TRUNCATE TABLE seed_lots; TRUNCATE TABLE seed_varieties; TRUNCATE TABLE clients; TRUNCATE TABLE sales_districts;",
        "SET FOREIGN_KEY_CHECKS = 1;",
        "-- Every order_item carries an explicit historical unit_price (price at time of sale).",
        "START TRANSACTION;\n",
        inserts("sales_districts", ["district_id", "district_code", "district_name", "country_code", "sales_region"], districts),
        inserts("clients", ["client_id", "coop_name", "client_type", "contact_first_name", "contact_last_name", "email",
                            "phone", "district_id", "credit_limit", "is_active", "created_at"], clients),
        inserts("seed_varieties", ["variety_id", "variety_code", "variety_name", "crop_type", "sales_unit",
                                   "maturity_days", "unit_price", "launch_year", "is_active"], varieties),
        inserts("seed_lots", ["lot_id", "lot_number", "variety_id", "production_site", "harvest_year",
                              "germination_rate", "quantity_on_hand", "storage_location"], lots),
        inserts("orders", ["order_id", "client_id", "order_date", "status", "delivery_district_id", "notes"], orders),
        inserts("order_items", ["order_item_id", "order_id", "lot_id", "quantity", "unit_price", "discount_pct"], items),
        inserts("payments", ["payment_id", "order_id", "payment_date", "amount", "method", "reference"], payments),
        "COMMIT;\n",
    ]
    SQL_OUT.write_text("\n".join(parts), encoding="utf-8")


# --------------------------------------------------------------------------
# MongoDB documents
# --------------------------------------------------------------------------
def dt(d):
    if isinstance(d, date) and not isinstance(d, datetime):
        d = datetime(d.year, d.month, d.day, 9, 0, 0)
    return {"$date": d.strftime("%Y-%m-%dT%H:%M:%SZ")}


SOILS = ["Loam", "Sandy loam", "Clay loam", "Silt loam", "Chernozem", "Loess"]
RESEARCHERS = [("Dr. Hanna Vogel", "h.vogel"), ("Dr. Marek Zielinski", "m.zielinski"), ("Sofie Lund", "s.lund"),
               ("Dr. Paul Becker", "p.becker"), ("Emily Carter", "e.carter"), ("Dr. Ana Moldovan", "a.moldovan"),
               ("Jules Martin", "j.martin")]
BBCH = {"Corn": [13, 16, 32, 51, 65, 75, 87], "Sugarbeet": [14, 19, 31, 39, 45, 49],
        "Winter Wheat": [13, 25, 31, 39, 59, 69, 87], "Oilseed Rape": [14, 19, 31, 55, 65, 79],
        "Rye": [13, 25, 32, 51, 69, 87], "Barley": [13, 25, 31, 49, 69, 87]}
YIELD = {"Corn": (9.5, 14.0), "Sugarbeet": (65.0, 95.0), "Winter Wheat": (7.5, 11.0),
         "Oilseed Rape": (3.5, 5.2), "Rye": (6.5, 10.0), "Barley": (6.0, 9.0)}
TREATMENTS = ["Fungicide seed dressing", "Insecticide seed coating", "Biostimulant", "Nitrogen split application",
              "Reduced tillage", "Irrigation", "Untreated control"]


def build_trials():
    trials = []
    clients_by_district = {}
    for c in clients:
        clients_by_district.setdefault(c["district_id"], []).append(c)
    for t in range(1, 161):
        v = rng.choice(varieties)
        host = rng.choice(clients)
        d = districts[host["district_id"] - 1]
        season = rng.choice([2024, 2025, 2025, 2026, 2026])
        crop = v["crop_type"]
        sow = date(season, rng.choice([3, 4, 4, 5]), rng.randint(1, 28)) if crop in ("Corn", "Sugarbeet", "Barley") \
            else date(season - 1, rng.choice([8, 9, 9, 10]), rng.randint(1, 28))
        visits = rng.randint(3, 6)
        stages = sorted(rng.sample(BBCH[crop], min(visits, len(BBCH[crop]))))
        obs = []
        vd = sow
        for st in stages:
            vd = vd + timedelta(days=rng.randint(18, 40))
            if vd > REF_DATE:
                break
            o = {"visit_date": dt(vd), "bbch_stage": st,
                 "soil_moisture_pct": round(rng.uniform(14.0, 38.0), 1),
                 "plant_height_cm": round(min(st * rng.uniform(2.0, 3.4), 320), 1),
                 "pest_pressure": rng.choice(["Low", "Low", "Medium", "High"])}
            if rng.random() < 0.35:
                o["notes"] = rng.choice(["Uniform emergence across plot", "Aphids observed on margins",
                                         "Leaf spot symptoms on lower leaves", "Waterlogging after heavy rain",
                                         "Good canopy closure", "Minor frost damage", "Weed pressure controlled"])
            obs.append(o)
        status = "Harvested" if season < 2026 or (season == 2026 and rng.random() < 0.55) else "Active"
        if rng.random() < 0.05:
            status = "Abandoned"
        r = RESEARCHERS[rng.randrange(len(RESEARCHERS))]
        doc = {
            "trial_id": f"TR_{season}_{t:03d}",
            "season": season,
            "status": status,
            "crop_type": crop,
            "variety_code": v["variety_code"],              # reference -> MySQL seed_varieties.variety_code
            "host_client_id": host["client_id"],            # reference -> MySQL clients.client_id
            "location": {"district_code": d["district_code"], "country_code": d["country_code"],
                         "sales_region": d["sales_region"],
                         "geo": {"type": "Point", "coordinates": [round(d["lon"] + rng.uniform(-0.2, 0.2), 5),
                                                                  round(d["lat"] + rng.uniform(-0.2, 0.2), 5)]}},
            "plot": {"plot_number": t, "area_ha": round(rng.uniform(0.05, 2.5), 2), "soil_type": rng.choice(SOILS),
                     "replicates": rng.choice([2, 3, 4])},
            "sowing_date": dt(sow),
            "treatments": rng.sample(TREATMENTS, rng.randint(1, 3)),
            "observations": obs,                            # bounded embedded array (max ~7 visits)
            "researcher": {"name": r[0], "email": f"{r[1]}@kws-trials.example.com"},
            "schema_version": 1,
            "created_at": dt(sow),
        }
        if status == "Harvested":
            lo, hi = YIELD[crop]
            res = {"harvest_date": dt(sow + timedelta(days=v["maturity_days"])),
                   "yield_t_ha": round(rng.uniform(lo, hi), 2),
                   "pest_resistance_rating": rng.randint(4, 9)}
            # crop-specific attributes show why a flexible schema is useful
            if crop == "Sugarbeet":
                res["sugar_content_pct"] = round(rng.uniform(16.0, 19.5), 2)
            elif crop == "Oilseed Rape":
                res["oil_content_pct"] = round(rng.uniform(42.0, 48.0), 2)
            elif crop in ("Winter Wheat", "Rye", "Barley"):
                res["protein_pct"] = round(rng.uniform(10.5, 14.5), 2)
            elif crop == "Corn":
                res["grain_moisture_pct"] = round(rng.uniform(18.0, 32.0), 1)
            doc["results"] = res
        if rng.random() < 0.3:    # newer documents (schema v2) carry drone NDVI imagery scores
            doc["schema_version"] = 2
            doc["remote_sensing"] = {"provider": rng.choice(["DroneScan", "SkyAgri"]),
                                     "ndvi_series": [round(rng.uniform(0.3, 0.9), 2) for _ in range(rng.randint(3, 6))]}
        trials.append(doc)
    return trials


TRAITS = {
    "Corn": ["High dry-matter yield", "Excellent cold tolerance", "Fast dry-down", "Good stay-green",
             "Fusarium tolerance", "Suitable for biogas", "Drought tolerance"],
    "Sugarbeet": ["Rhizomania tolerance", "Cercospora tolerance", "Nematode tolerance", "High sugar yield",
                  "Low bolting risk", "Good storage stability"],
    "Winter Wheat": ["Yellow rust resistance", "High protein (A-quality)", "Good lodging resistance",
                     "Early maturity", "Septoria tolerance"],
    "Oilseed Rape": ["Clubroot resistance", "Pod shatter resistance", "TuYV resistance", "High oil content",
                     "Vigorous autumn growth"],
    "Rye": ["Hybrid vigour", "Ergot tolerance (PollenPlus)", "Low input suitability", "Good winter hardiness"],
    "Barley": ["Malting quality", "Net blotch tolerance", "Short straw", "High hectolitre weight"],
}


def build_catalog():
    docs = []
    for v in varieties:
        crop = v["crop_type"]
        agr = {"maturity_days": v["maturity_days"]}
        if crop == "Corn":
            agr.update({"fao_number": rng.choice([180, 200, 220, 240, 260, 280]),
                        "use": rng.sample(["Grain", "Silage", "Biogas"], rng.randint(1, 2)),
                        "recommended_density_plants_m2": rng.choice([8.5, 9.0, 9.5, 10.0])})
        elif crop == "Sugarbeet":
            agr.update({"tolerances": rng.sample(["Rhizomania", "Cercospora", "Nematodes", "Rhizoctonia"],
                                                 rng.randint(1, 3)),
                        "pelleting": rng.choice(["Standard", "Priming+"])})
        elif crop in ("Winter Wheat", "Barley"):
            agr.update({"quality_class": rng.choice(["A", "B", "E", "C"]),
                        "seed_rate_kg_ha": rng.randint(120, 200)})
        elif crop == "Oilseed Rape":
            agr.update({"hybrid": True, "sowing_window": rng.choice(["Early", "Normal", "Late"]),
                        "seed_rate_seeds_m2": rng.choice([35, 40, 45, 50])})
        elif crop == "Rye":
            agr.update({"hybrid": True, "pollenplus": rng.random() < 0.7})
        doc = {
            "variety_code": v["variety_code"],              # reference -> MySQL seed_varieties
            "variety_name": v["variety_name"],
            "crop_type": crop,
            "marketing": {"headline": f"{v['variety_name']} - {rng.choice(TRAITS[crop]).lower()} for {rng.choice(['all sites', 'light soils', 'heavy soils', 'early sowing', 'high-yield sites'])}",
                          "description": f"{v['variety_name']} is a {crop.lower()} variety launched in {v['launch_year']}. "
                                         f"It combines {', '.join(t.lower() for t in rng.sample(TRAITS[crop], 2))} "
                                         f"and performs best in {rng.choice(['continental', 'maritime', 'northern', 'dry'])} conditions."},
            "traits": rng.sample(TRAITS[crop], rng.randint(2, 4)),
            "agronomy": agr,
            "recommended_regions": rng.sample(["Central Europe", "Eastern Europe", "Scandinavia", "North America",
                                               "Western Europe"], rng.randint(1, 3)),
            "certifications": rng.sample(["EU Common Catalogue", "OECD Seed Scheme", "USDA PVP", "Organic approved"],
                                         rng.randint(1, 2)),
            "documents": [{"type": "Data sheet", "url": f"https://catalog.example.com/{v['variety_code'].lower()}.pdf"}],
            "last_reviewed": dt(REF_DATE - timedelta(days=rng.randint(10, 400))),
        }
        if rng.random() < 0.25:
            doc["awards"] = [{"year": rng.randint(2019, 2026),
                              "title": rng.choice(["Variety of the Year", "Best Newcomer", "Top Yield Trial Winner"])}]
        docs.append(doc)
    return docs


GOOD = ["Excellent emergence and very even stand", "Yield clearly above our farm average",
        "Very good disease tolerance this season", "Easy to manage and reliable", "Strong performance on light soils"]
MID = ["Solid variety but slower early growth than expected", "Average yield, acceptable quality",
       "Good results but seed delivery was late", "Performed well, though lodging on one field"]
BAD = ["Poor emergence after cold spell", "Yield below expectations on heavy soil",
       "High disease pressure, tolerance weaker than advertised", "Delivery problems and damaged bags"]


def build_feedback():
    docs = []
    delivered = [o for o in orders if o["status"] == "Delivered"]
    items_by_order = {}
    for it in items:
        items_by_order.setdefault(it["order_id"], []).append(it)
    lots_by_id = {l["lot_id"]: l for l in lots}
    for f in range(1, 221):
        o = rng.choice(delivered)
        it = rng.choice(items_by_order[o["order_id"]])
        v = VAR_BY_ID[lots_by_id[it["lot_id"]]["variety_id"]]
        rating = rng.choices([5, 4, 3, 2, 1], weights=[35, 30, 18, 10, 7])[0]
        text = rng.choice(GOOD if rating >= 4 else MID if rating == 3 else BAD)
        extra = rng.choice(["", " Would order again next season.", " Advisor support was helpful.",
                            " We will compare with other varieties next year.", ""])
        created = o["order_date"] + timedelta(days=rng.randint(60, 200))
        if created > REF_DATE:
            created = REF_DATE
        doc = {
            "client_id": o["client_id"],                    # reference -> MySQL clients
            "order_id": o["order_id"],                      # reference -> MySQL orders
            "variety_code": v["variety_code"],              # reference -> MySQL seed_varieties
            "rating": rating,
            "title": text.split(",")[0][:60],
            "comment": f"{text} with {v['variety_name']}.{extra}",
            "tags": rng.sample(["emergence", "yield", "disease", "delivery", "quality", "support", "price"],
                               rng.randint(1, 3)),
            "channel": rng.choice(["Advisor visit", "Web portal", "Mobile app", "Email"]),
            "helpful_votes": rng.randint(0, 25),
            "created_at": dt(created),
        }
        if rating <= 2 and rng.random() < 0.7:
            doc["kws_response"] = {"by": "Customer Service", "text": "Thank you for the feedback - an advisor will contact you.",
                                   "responded_at": dt(min(created + timedelta(days=rng.randint(1, 7)), REF_DATE))}
        docs.append(doc)
    return docs


def build_logs(trials):
    docs = []
    for n in range(1, 301):
        ts = datetime(2026, 6, 1) + timedelta(minutes=rng.randint(0, (REF_DATE - date(2026, 6, 1)).days * 1440))
        et = rng.choice(["ORDER_PLACED", "ORDER_STATUS_CHANGED", "TRIAL_VISIT_RECORDED", "PRICE_UPDATED",
                         "USER_LOGIN", "REPORT_EXPORTED"])
        if et == "ORDER_PLACED":
            o = rng.choice(orders)
            details = {"order_id": o["order_id"], "client_id": o["client_id"], "items": rng.randint(1, 5)}
            entity = {"type": "order", "id": o["order_id"]}
        elif et == "ORDER_STATUS_CHANGED":
            o = rng.choice(orders)
            details = {"order_id": o["order_id"], "from": "Confirmed", "to": rng.choice(["Shipped", "Delivered"])}
            entity = {"type": "order", "id": o["order_id"]}
        elif et == "TRIAL_VISIT_RECORDED":
            t = rng.choice(trials)
            details = {"trial_id": t["trial_id"], "bbch_stage": rng.choice(BBCH[t["crop_type"]]),
                       "device": rng.choice(["Tablet", "Phone"])}
            entity = {"type": "trial", "id": t["trial_id"]}
        elif et == "PRICE_UPDATED":
            v = rng.choice(varieties)
            details = {"variety_code": v["variety_code"], "old_price": float(v["unit_price"]),
                       "new_price": float(money(v["unit_price"] * Decimal("1.03")))}
            entity = {"type": "variety", "id": v["variety_code"]}
        elif et == "USER_LOGIN":
            details = {"ip": f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}",
                       "success": rng.random() > 0.08}
            entity = {"type": "user", "id": f"u{rng.randint(1, 40):03d}"}
        else:
            details = {"report": rng.choice(["regional_sales", "trial_summary", "outstanding_invoices"]),
                       "format": rng.choice(["csv", "pdf", "xlsx"])}
            entity = {"type": "report", "id": details["report"]}
        docs.append({
            "timestamp": {"$date": ts.strftime("%Y-%m-%dT%H:%M:%SZ")},
            "level": "WARN" if (et == "USER_LOGIN" and not details.get("success", True)) else "INFO",
            "event_type": et,
            "source": rng.choice(["web-portal", "mobile-app", "integration-service", "erp-sync"]),
            "actor": {"user_id": f"u{rng.randint(1, 40):03d}",
                      "role": rng.choice(["sales_rep", "agronomist", "admin", "customer"])},
            "entity": entity,
            "details": details,
        })
    return docs


def write_json(name, docs):
    (JSON_DIR / f"{name}.json").write_text(json.dumps(docs, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    write_sql()
    trials = build_trials()
    catalog = build_catalog()
    feedback = build_feedback()
    logs = build_logs(trials)
    write_json("field_trials", trials)
    write_json("variety_catalog", catalog)
    write_json("customer_feedback", feedback)
    write_json("activity_logs", logs)
    print("MySQL rows    : districts=%d clients=%d varieties=%d lots=%d orders=%d order_items=%d payments=%d"
          % (len(districts), len(clients), len(varieties), len(lots), len(orders), len(items), len(payments)))
    print("MongoDB docs  : field_trials=%d variety_catalog=%d customer_feedback=%d activity_logs=%d"
          % (len(trials), len(catalog), len(feedback), len(logs)))
    print("Written to    :", SQL_OUT.relative_to(ROOT), "and", JSON_DIR.relative_to(ROOT))
