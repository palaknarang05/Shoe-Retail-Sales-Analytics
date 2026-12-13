#!/usr/bin/env python3
"""Run every tagged query in sql/sql_analysis.sql and save each result to outputs/results/<Qnn>.csv.

Usage: python analysis/run_sql.py
"""
import re
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl import load  # noqa: E402

SQL_FILE = ROOT / "sql" / "sql_analysis.sql"
OUT = ROOT / "outputs" / "results"


def parse_queries(sql: str) -> dict:
    """{'Q01': 'SELECT ...', ...}; a query starts at its '-- Qnn:' tag and ends at ';'."""
    queries = {}
    for m in re.finditer(r"--\s*(Q\d+):.*?\n(.*?);\s*(?=\n--|\Z)", sql, flags=re.S):
        body = "\n".join(l for l in m.group(2).splitlines() if not l.strip().startswith("--"))
        queries[m.group(1)] = body.strip()
    return queries


def run_all() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    engine = load.get_engine()
    results = {}
    with engine.connect() as conn:
        for qid, q in parse_queries(SQL_FILE.read_text(encoding="utf-8")).items():
            df = pd.read_sql(text(q), conn)
            df.to_csv(OUT / f"{qid}.csv", index=False)
            results[qid] = df
    return results


if __name__ == "__main__":
    res = run_all()
    for k, v in res.items():
        print(f"{k}: {v.shape[0]} rows x {v.shape[1]} cols")
