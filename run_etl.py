#!/usr/bin/env python3
"""EXECUTION: run the full SoleScope ETL.

    python run_etl.py                 # extract -> transform -> write cleaned CSVs -> load MySQL
    python run_etl.py --dry-run       # no database: extract + transform + write cleaned CSVs/logs only
    python run_etl.py --full-refresh  # replace table contents so MySQL exactly mirrors cleaned data

Outputs
    data/processed/*.csv              cleaned tables (also usable by Tableau / notebooks)
    logs/etl_<timestamp>.log          full run log
    logs/rejected_records.csv         every invalid record with the rule it broke (header only if none)
    logs/data_quality_summary.csv     per-table counts: extracted / rejected / clean
Exit code is non-zero on failure.
"""
import argparse
import hashlib
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path

from etl import config
from etl.extract import extract_all, profile
from etl.transform import transform_all

log = logging.getLogger("run_etl")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_logging(stamp: str):
    config.LOG_DIR.mkdir(exist_ok=True)
    fmt = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(config.LOG_DIR / f"etl_{stamp}.log", encoding="utf-8")])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="skip MySQL; still writes cleaned CSVs and logs")
    ap.add_argument("--full-refresh", action="store_true", help="delete table contents before loading")
    ap.add_argument("--raw-dir", type=Path, default=config.RAW_DIR, help="folder holding the four raw CSVs")
    args = ap.parse_args(argv)

    started = datetime.now()
    stamp = started.strftime("%Y%m%d_%H%M%S")
    _setup_logging(stamp)
    run_id = f"{stamp}-{uuid.uuid4().hex[:6]}"
    log.info("ETL run %s started (dry_run=%s, full_refresh=%s)", run_id, args.dry_run, args.full_refresh)

    raw_files = [args.raw_dir / f for f in config.RAW_FILES.values()]
    hashes_before = {p.name: _sha256(p) for p in raw_files if p.exists()}

    # ---- 1. EXTRACT --------------------------------------------------------------
    raw = extract_all(args.raw_dir)
    prof = profile(raw)
    log.info("Raw profile:\n%s", prof.to_string(index=False))

    # ---- 2. TRANSFORM / VALIDATE -------------------------------------------------
    clean, rejects, warnings = transform_all(raw)
    stats = {t: {"extracted": len(raw[t]), "rejected": len(raw[t]) - len(clean[t]), "loaded": len(clean[t])}
             for t in clean}

    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for t, df in clean.items():
        df.to_csv(config.PROCESSED_DIR / f"{t}_clean.csv", index=False)
    rejects.to_csv(config.LOG_DIR / "rejected_records.csv", index=False)
    summary = prof.merge(
        __import__("pandas").DataFrame([{"table": t, "rejected": s["rejected"], "clean_rows": s["loaded"]}
                                         for t, s in stats.items()]), on="table")
    summary.to_csv(config.LOG_DIR / "data_quality_summary.csv", index=False)
    log.info("Cleaned CSVs written to %s; %d record(s) rejected; %d warning(s)",
             config.PROCESSED_DIR, len(rejects), len(warnings))

    # ---- 3. LOAD -----------------------------------------------------------------
    status, message = "SUCCESS", "; ".join(warnings)
    exit_code = 0
    engine = None
    if args.dry_run:
        log.info("Dry run: MySQL load skipped")
    else:
        from etl import load
        try:
            engine = load.get_engine()
            load.create_schema(engine)
            counts = load.load_all(engine, clean, full_refresh=args.full_refresh)
            log.info("Load committed. Rows in MySQL: %s", counts)
        except Exception as exc:       # transaction already rolled back by SQLAlchemy
            log.exception("LOAD FAILED - transaction rolled back, database unchanged")
            status, message, exit_code = "FAILED", str(exc), 1
        if engine is not None:
            try:
                load.write_audit(engine, run_id, started, stats, status, message)
            except Exception:
                log.exception("Could not write audit log")

    # ---- 4. Prove raw files were not touched ---------------------------------------
    hashes_after = {p.name: _sha256(p) for p in raw_files if p.exists()}
    assert hashes_before == hashes_after, "RAW FILES CHANGED - this must never happen"
    log.info("Raw files verified unchanged (SHA-256 before == after)")
    log.info("ETL run %s finished: %s", run_id, status)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
