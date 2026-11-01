# backend/config.py
"""Application configuration and constants.

- TTL values (seconds) for each asset class – used by the cache layer.
- API keys are loaded from a `.env` file (via python-dotenv).
- Provider URLs and limits are documented here for reference.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root (if exists)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# ---------------------------------------------------------------------
# Cache TTL configuration (seconds) – matches the table we prepared.
# ---------------------------------------------------------------------
CACHE_TTL = {
    "crypto": {"ttl": 5, "status_live": "Canlı", "status_delayed": "Gecikmeli (~5s)"},
    "forex": {"ttl": 120, "status_live": "Canlı", "status_delayed": "Gecikmeli (~2 dk)"},
    "metals": {"ttl": 3600, "status_live": "Canlı", "status_delayed": "Gecikmeli (~1 sa)"},
    "commodities": {"ttl": 3600, "status_live": "Canlı", "status_delayed": "Gecikmeli (~1 sa)"},
    "equities": {"ttl": 7200, "status_live": "Canlı", "status_delayed": "Gecikmeli (~2 sa)"},
    "macro": {"ttl": 3600, "status_live": "Günlük", "status_delayed": "Gecikmeli (~1 sa)"},
}

# ---------------------------------------------------------------------
# External provider configuration (API keys, base URLs).
# ---------------------------------------------------------------------
BINANCE_REST_URL = "https://api.binance.com/api/v3/ticker/price"
COINBASE_REST_URL = "https://api.coinbase.com/v2/prices"
TWELVE_DATA_URL = "https://api.twelvedata.com"
METALS_API_URL = "https://metals-api.com/api/latest"
EIA_API_URL = "https://api.eia.gov/series"

# API keys – will be empty strings if not set; providers handle missing keys.
ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY", "")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "")
METALS_API_KEY = os.getenv("METALS_API_KEY", "")
EIA_API_KEY = os.getenv("EIA_API_KEY", "")

# ---------------------------------------------------------------------
# Helper utility for status labeling based on freshness.
# ---------------------------------------------------------------------
def get_status_label(asset_class: str, age_seconds: int) -> str:
    cfg = CACHE_TTL.get(asset_class, {})
    ttl = cfg.get("ttl", 0)
    if ttl == 0:
        return "Bilinmiyor"
    if age_seconds <= ttl:
        return cfg.get("status_live", "Canlı")
    else:
        return cfg.get("status_delayed", "Gecikmeli")

"""End of config.py"""
