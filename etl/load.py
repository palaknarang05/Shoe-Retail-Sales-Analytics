"""LOAD: write cleaned tables into MySQL.

Safety features
---------------
* One transaction for all four tables: any error rolls everything back.
* Idempotent: INSERT ... ON DUPLICATE KEY UPDATE on each primary key, so re-running
  never creates duplicate rows. `full_refresh=True` first deletes table contents
  (inside the same transaction) for an exact mirror of the cleaned data.
* Credentials come from environment variables (see etl/config.py / .env.example).
* After loading, row counts and key totals are reconciled against the cleaned data.
"""
import logging
import re
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

from . import config

log = logging.getLogger(__name__)

LOAD_ORDER = ["suppliers", "products", "purchases", "sales"]       # parents first
DELETE_ORDER = list(reversed(LOAD_ORDER))                           # children first
PRIMARY_KEY = {"suppliers": "supplier_id", "products": "product_id",
               "purchases": "purchase_id", "sales": "sale_id"}
# One numeric column per table used for a post-load checksum.
CHECKSUM_COL = {"suppliers": None, "products": "reorder_level",
                "purchases": "total_purchase_cost", "sales": "quantity_sold"}


def _url(settings: dict, with_db: bool = True) -> URL:
    return URL.create("mysql+pymysql", username=settings["user"], password=settings["password"],
                      host=settings["host"], port=settings["port"],
                      database=settings["database"] if with_db else None)


def get_engine(settings: dict = None) -> Engine:
    s = settings or config.db_settings()
    if not re.fullmatch(r"[A-Za-z0-9_]+", s["database"]):
        raise ValueError("DB_NAME may only contain letters, digits and underscores")
    # Create the database if needed (server-level connection), then connect to it.
    boot = create_engine(_url(s, with_db=False))
    with boot.begin() as c:
        c.execute(text(f"CREATE DATABASE IF NOT EXISTS `{s['database']}` "
                       "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    boot.dispose()
    return create_engine(_url(s), pool_pre_ping=True)


def _statements(sql: str):
    """Split a schema file on ';' after stripping -- comments."""
    no_comments = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def create_schema(engine: Engine, schema_file=config.SCHEMA_FILE):
    with engine.begin() as conn:
        for stmt in _statements(schema_file.read_text(encoding="utf-8")):
            conn.execute(text(stmt))
    log.info("Schema ensured from %s (CREATE ... IF NOT EXISTS; no data dropped)", schema_file.name)


def _records(df: pd.DataFrame):
    """DataFrame -> list of dicts with NaN converted to None (SQL NULL)."""
    return [{k: (None if pd.isna(v) else v) for k, v in row.items()}
            for row in df.to_dict("records")]


def _upsert_sql(table: str, cols: list) -> str:
    pk = PRIMARY_KEY[table]
    col_list = ", ".join(f"`{c}`" for c in cols)
    params = ", ".join(f":{c}" for c in cols)
    updates = ", ".join(f"`{c}` = VALUES(`{c}`)" for c in cols if c != pk)
    return f"INSERT INTO `{table}` ({col_list}) VALUES ({params}) ON DUPLICATE KEY UPDATE {updates}"


def load_all(engine: Engine, clean: dict, full_refresh: bool = False, chunk: int = 1000) -> dict:
    """Load all tables atomically. Returns {table: rows_in_db_after_load}."""
    counts = {}
    with engine.begin() as conn:                      # commits on success, rolls back on any exception
        if full_refresh:
            for t in DELETE_ORDER:
                conn.execute(text(f"DELETE FROM `{t}`"))
            log.info("full-refresh: existing rows deleted (uncommitted until load succeeds)")
        for t in LOAD_ORDER:
            df = clean[t]
            sql = text(_upsert_sql(t, list(df.columns)))
            recs = _records(df)
            for i in range(0, len(recs), chunk):
                conn.execute(sql, recs[i:i + chunk])
            counts[t] = conn.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar_one()
            _reconcile(conn, t, df, counts[t], full_refresh)
            log.info("Loaded %-9s %6d cleaned rows -> %d rows now in table", t, len(df), counts[t])
    return counts


def _reconcile(conn, table, df, db_rows, full_refresh):
    """Compare DB with cleaned data; raise (=> rollback) if the load looks wrong."""
    if db_rows < len(df) or (full_refresh and db_rows != len(df)):
        raise RuntimeError(f"{table}: row-count mismatch (cleaned={len(df)}, db={db_rows})")
    col = CHECKSUM_COL[table]
    if col and full_refresh:
        db_sum = float(conn.execute(text(f"SELECT COALESCE(SUM(`{col}`),0) FROM `{table}`")).scalar_one())
        if abs(db_sum - float(df[col].sum())) > 0.01:
            raise RuntimeError(f"{table}.{col}: checksum mismatch (cleaned={df[col].sum()}, db={db_sum})")
    if db_rows > len(df):
        log.warning("%s: table holds %d rows but cleaned data has %d (older rows from earlier runs); "
                    "use --full-refresh for an exact mirror", table, db_rows, len(df))


def write_audit(engine: Engine, run_id: str, started: datetime, stats: dict, status: str, message: str = ""):
    """Write one audit row per table. Uses its own transaction so FAILED runs are still recorded."""
    with engine.begin() as conn:
        for t, s in stats.items():
            conn.execute(text(
                "INSERT INTO etl_run_log (run_id, run_started_at, table_name, rows_extracted, rows_rejected,"
                " rows_loaded, status, message) VALUES (:r, :st, :t, :e, :j, :l, :s, :m)"),
                {"r": run_id, "st": started, "t": t, "e": s["extracted"], "j": s["rejected"],
                 "l": s["loaded"], "s": status, "m": message[:500]})
