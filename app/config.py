"""Configuration loaded from environment variables / a local .env file.

No password is hard-coded in the repository: copy .env.example to .env and
fill in your own MySQL password.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:          # python-dotenv is optional
    pass

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "database" / "mysql"
MONGO_DIR = ROOT / "database" / "mongodb"

MYSQL = {
    "host": os.getenv("MYSQL_HOST", "localhost"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
    "database": os.getenv("MYSQL_DATABASE", "kws_relational_db"),
}
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB = os.getenv("MONGO_DATABASE", "kws_agricultural_db")
# KWS_MONGO_MOCK=1 runs the MongoDB tier in-memory with mongomock (testing only,
# no validators / text / geo indexes). Leave unset to use a real MongoDB server.
MONGO_MOCK = os.getenv("KWS_MONGO_MOCK", "0") == "1"
