"""Integration test: needs a reachable MySQL (uses DB_* env vars). Skipped otherwise.
Proves (1) re-running creates no duplicates and (2) a failed load rolls back completely.
"""
import copy

import pytest
from sqlalchemy import text

from etl import config, load
from etl.extract import extract_all
from etl.transform import transform_all

TEST_DB = "solescope_test"


@pytest.fixture(scope="module")
def engine():
    s = dict(config.db_settings(), database=TEST_DB)
    try:
        eng = load.get_engine(s)
        with eng.connect():
            pass
    except Exception as exc:
        pytest.skip(f"MySQL not reachable: {exc}")
    load.create_schema(eng)
    yield eng
    with eng.begin() as c:
        c.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for t in load.DELETE_ORDER:
            c.execute(text(f"DROP TABLE IF EXISTS {t}"))
    eng.dispose()


def _count(eng, t):
    with eng.connect() as c:
        return c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one()


def test_rerun_is_idempotent(engine):
    clean, _, _ = transform_all(extract_all())
    first = load.load_all(engine, clean, full_refresh=True)
    second = load.load_all(engine, clean)          # plain re-run, no refresh
    third = load.load_all(engine, clean)
    assert first == second == third
    assert _count(engine, "sales") == len(clean["sales"])


def test_failed_load_rolls_back(engine):
    clean, _, _ = transform_all(extract_all())
    load.load_all(engine, clean, full_refresh=True)
    before = {t: _count(engine, t) for t in load.LOAD_ORDER}
    bad = copy.deepcopy(clean)
    bad["sales"].loc[0, "product_id"] = "P_DOES_NOT_EXIST"      # violates foreign key
    with pytest.raises(Exception):
        load.load_all(engine, bad, full_refresh=True)           # deletes first, then fails
    assert {t: _count(engine, t) for t in load.LOAD_ORDER} == before   # nothing lost
