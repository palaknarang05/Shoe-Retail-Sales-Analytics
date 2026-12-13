"""Central configuration for the SoleScope ETL.

Paths are resolved relative to the repository root so the pipeline runs from any
working directory. Database credentials are read from environment variables
(optionally loaded from a local `.env` file, which is git-ignored). No credential
is ever hard-coded.
"""
import os
from pathlib import Path

try:  # python-dotenv is optional; plain environment variables also work
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data"                 # raw CSVs - never modified by the pipeline
PROCESSED_DIR = ROOT / "data" / "processed"   # cleaned output of the transform step
LOG_DIR = ROOT / "logs"
SCHEMA_FILE = ROOT / "sql" / "schema.sql"

RAW_FILES = {
    "products": "Products.csv",
    "suppliers": "Suppliers.csv",
    "purchases": "Purchases.csv",
    "sales": "Sales.csv",
}

# Expected columns per file. Extraction fails fast if any are missing.
EXPECTED_COLUMNS = {
    "products": ["product_id", "brand", "sole_type", "size", "color", "reorder_level"],
    "suppliers": ["supplier_id", "supplier_name", "supplier_city"],
    "purchases": ["purchase_id", "purchase_date", "supplier_id", "product_id",
                  "quantity_purchased", "purchase_cost_per_unit", "total_purchase_cost"],
    "sales": ["sale_id", "sale_date", "product_id", "customer_type",
              "quantity_sold", "selling_price_per_unit", "discount_amount"],
}

# Canonical spellings used to standardise inconsistent text (matching is
# case-insensitive and whitespace-insensitive). Values not listed here are kept
# (title-cased) and reported as a warning, never silently dropped.
CANONICAL = {
    "brand": ["Action", "Bata", "Lancer", "Liberty", "Relaxo", "Unbranded"],
    "sole_type": ["EVA", "PU", "PVC", "Rubber", "TPR"],
    "color": ["Black", "Brown", "Navy", "Tan", "White"],
    "customer_type": ["Individual", "Retailer"],
}

# Business-rule limits used by validation.
SIZE_RANGE = (3, 15)          # plausible shoe sizes (UK/India style)
MONEY_TOLERANCE = 0.011       # rounding tolerance when re-computing totals (2 dp data)
PLAUSIBLE_DATE_RANGE = ("2000-01-01", "2100-01-01")


def db_settings() -> dict:
    """Return DB connection settings from environment variables."""
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "shoe_retail_analytics"),
    }
