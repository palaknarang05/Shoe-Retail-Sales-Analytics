"""EXTRACT: read the four raw CSV files without altering them.

Everything is read as text (dtype=str, no NA coercion) so that the transform
step - not pandas' guessing - decides what is missing, numeric or a date. The
raw files on disk are opened read-only and are never written to.
"""
import logging
from pathlib import Path

import pandas as pd

from .config import EXPECTED_COLUMNS, RAW_DIR, RAW_FILES

log = logging.getLogger(__name__)


def extract_table(name: str, raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    path = raw_dir / RAW_FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Raw file missing: {path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    missing = [c for c in EXPECTED_COLUMNS[name] if c not in df.columns]
    extra = [c for c in df.columns if c not in EXPECTED_COLUMNS[name]]
    if missing:
        raise ValueError(f"{path.name}: missing expected columns {missing}")
    if extra:
        log.warning("%s: unexpected extra columns ignored: %s", path.name, extra)
    log.info("Extracted %-9s %6d rows x %d cols from %s", name, len(df), df.shape[1], path.name)
    return df[EXPECTED_COLUMNS[name]]


def extract_all(raw_dir: Path = RAW_DIR) -> dict:
    """Return {table_name: raw DataFrame} for all four sources."""
    return {name: extract_table(name, raw_dir) for name in RAW_FILES}


def profile(raw: dict) -> pd.DataFrame:
    """Schema / record-count / missing / duplicate summary of the raw data."""
    rows = []
    for name, df in raw.items():
        blanks = int((df.apply(lambda s: s.str.strip() == "")).sum().sum())
        rows.append({
            "table": name,
            "rows": len(df),
            "columns": df.shape[1],
            "blank_cells": blanks,
            "exact_duplicate_rows": int(df.duplicated().sum()),
            "duplicate_primary_keys": int(df.iloc[:, 0].str.strip().duplicated().sum()),
        })
    return pd.DataFrame(rows)
