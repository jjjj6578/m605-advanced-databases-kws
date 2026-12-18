"""Offline check: every sample document in database/mongodb/data/*.json satisfies the
$jsonSchema validator of its collection (schema/collections.json).

Supports the keywords used in this project: bsonType, required, enum, minimum,
maximum, pattern, minItems, maxItems, minLength, maxLength, items, properties.
Run: python tests/validate_mongo_data.py
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from bson import json_util

ROOT = Path(__file__).resolve().parents[1]


def bson_types(v):
    if isinstance(v, bool):
        return {"bool"}
    if isinstance(v, int):
        return {"int", "long"} if -2**31 <= v < 2**31 else {"long"}
    if isinstance(v, float):
        # mongosh's EJSON.parse turns 12.0 into Int32 12, so accept both for whole floats
        return {"double", "int"} if v.is_integer() else {"double"}
    if isinstance(v, str):
        return {"string"}
    if isinstance(v, datetime):
        return {"date"}
    if isinstance(v, list):
        return {"array"}
    if isinstance(v, dict):
        return {"object"}
    if v is None:
        return {"null"}
    return {type(v).__name__}


def check(value, schema, path, errors):
    if "bsonType" in schema:
        allowed = schema["bsonType"] if isinstance(schema["bsonType"], list) else [schema["bsonType"]]
        if not (bson_types(value) & set(allowed)):
            errors.append(f"{path}: type {bson_types(value)} not in {allowed}")
            return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > maximum")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match pattern")
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: too long")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems")
        if "items" in schema:
            for i, item in enumerate(value):
                check(item, schema["items"], f"{path}[{i}]", errors)
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required '{req}'")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                check(value[key], sub, f"{path}.{key}", errors)


def main():
    spec = json.loads((ROOT / "database/mongodb/schema/collections.json").read_text())
    total_err = 0
    for name, d in spec["collections"].items():
        f = ROOT / "database/mongodb/data" / f"{name}.json"
        if not f.exists():
            continue
        docs = json_util.loads(f.read_text())
        errors = []
        for i, doc in enumerate(docs):
            check(doc, d["validator"]["$jsonSchema"], f"{name}[{i}]", errors)
        total_err += len(errors)
        print(f"{name:<20} {len(docs):>4} docs  {'VALID' if not errors else str(len(errors)) + ' ERRORS'}")
        for e in errors[:5]:
            print("   ", e)
    sys.exit(1 if total_err else 0)


if __name__ == "__main__":
    main()
