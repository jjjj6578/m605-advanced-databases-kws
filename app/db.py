"""Connection helpers for both tiers."""
from contextlib import contextmanager

import mysql.connector

from . import config

_mongo_client = None


def mysql_connect(with_database: bool = True):
    params = dict(config.MYSQL)
    if not with_database:
        params.pop("database")
    conn = mysql.connector.connect(**params)
    conn.autocommit = False            # we control transactions explicitly
    return conn


@contextmanager
def mysql_cursor(dictionary: bool = True):
    """Yields a cursor; commits on success, rolls back on any exception."""
    conn = mysql_connect()
    cur = conn.cursor(dictionary=dictionary)
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def mongo_db():
    """Returns the kws_agricultural_db handle (one shared client = connection pool)."""
    global _mongo_client
    if _mongo_client is None:
        if config.MONGO_MOCK:
            import mongomock
            _mongo_client = mongomock.MongoClient()
        else:
            import pymongo
            _mongo_client = pymongo.MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
            _mongo_client.admin.command("ping")      # fail fast if MongoDB is not running
    return _mongo_client[config.MONGO_DB]
