"""Executes every aggregation pipeline from database/mongodb/03_aggregation_pipelines.js.

The pipelines are extracted from the .js file with Node.js (tests/extract_js_pipelines.js),
so the test runs exactly what the mongosh script runs.

  python tests/test_mongo_pipelines.py           # uses MONGO_URI (real MongoDB)
  KWS_MONGO_MOCK=1 python tests/test_mongo_pipelines.py   # in-memory mongomock
(with mongomock, $geoNear is skipped because mongomock has no geo support)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import config                      # noqa: E402
from app.db import mongo_db                 # noqa: E402
from app.setup_database import setup_mongodb  # noqa: E402


def mock_shim(node):
    """mongomock lacks a few standard operators ($round, $sortByCount, $stdDevPop).
    In mock mode only, rewrite them to equivalents so the REST of each pipeline is still
    verified. A real MongoDB server runs the original pipeline unchanged."""
    if isinstance(node, list):
        out = []
        for item in node:
            if isinstance(item, dict) and "$sortByCount" in item:
                out += [{"$group": {"_id": item["$sortByCount"], "count": {"$sum": 1}}}, {"$sort": {"count": -1}}]
            else:
                out.append(mock_shim(item))
        return out
    if isinstance(node, dict):
        if "$round" in node:
            return mock_shim(node["$round"][0])
        if "$stdDevPop" in node:
            return {"$max": node["$stdDevPop"]}       # placeholder accumulator in mock mode
        return {k: mock_shim(v) for k, v in node.items()}
    return node


def main():
    if config.MONGO_MOCK:
        setup_mongodb(log=lambda *_: None)
    raw = subprocess.check_output(["node", str(ROOT / "tests" / "extract_js_pipelines.js"),
                                   str(ROOT / "database" / "mongodb" / "03_aggregation_pipelines.js")])
    pipelines = json.loads(raw)
    db = mongo_db()
    failures = 0
    for n, p in enumerate(pipelines, start=1):
        stages = [next(iter(s)) for s in p["pipeline"]]
        if config.MONGO_MOCK and "$geoNear" in stages:
            print(f"P{n:<2} SKIPPED in mongomock ($geoNear)")
            continue
        try:
            pipe = mock_shim(p["pipeline"]) if config.MONGO_MOCK else p["pipeline"]
            out = list(db[p["collection"]].aggregate(pipe))
            print(f"P{n:<2} OK  {len(out):>3} result docs  stages={stages}")
            print("     first:", json.dumps(out[0], default=str)[:160] if out else "-")
        except Exception as exc:          # noqa: BLE001
            failures += 1
            print(f"P{n:<2} FAILED: {type(exc).__name__}: {exc}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
