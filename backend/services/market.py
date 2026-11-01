# backend/services/market.py
"""Market service – provides asset metadata, price history (synthetic), and real‑time prices.
"""
import math
import datetime
import time
from typing import List, Dict, Any

from backend.config import CACHE_TTL
from . import providers

# ---------------------------------------------------------------------
# Asset definitions
# ---------------------------------------------------------------------
ASSETS = {
    # Kripto
    "BTC": {"symbol": "BTC", "name": "Bitcoin", "unit": "$", "class": "crypto", "seed": 11, "sentiment": 0.65},
    "ETH": {"symbol": "ETH", "name": "Ethereum", "unit": "$", "class": "crypto", "seed": 23, "sentiment": 0.42},
    "SOL": {"symbol": "SOL", "name": "Solana", "unit": "$", "class": "crypto", "seed": 33, "sentiment": 0.55},
    "BNB": {"symbol": "BNB", "name": "BNB", "unit": "$", "class": "crypto", "seed": 15, "sentiment": 0.20},
    "XRP": {"symbol": "XRP", "name": "XRP", "unit": "$", "class": "crypto", "seed": 19, "sentiment": 0.15},
    "BCH": {"symbol": "BCH", "name": "Bitcoin Cash", "unit": "$", "class": "crypto", "seed": 27, "sentiment": -0.10},
    "WBTC": {"symbol": "WBTC", "name": "Wrapped BTC", "unit": "$", "class": "crypto", "seed": 29, "sentiment": 0.60},
    
    # Döviz
    "USDTRY": {"symbol": "USDTRY", "name": "USD/TRY", "unit": "₺", "class": "forex", "seed": 41, "sentiment": -0.05},
    "EURTRY": {"symbol": "EURTRY", "name": "EUR/TRY", "unit": "₺", "class": "forex", "seed": 43, "sentiment": 0.10},
    "EURUSD": {"symbol": "EURUSD", "name": "EUR/USD", "unit": "$", "class": "forex", "seed": 45, "sentiment": 0.05},
    "GBPTRY": {"symbol": "GBPTRY", "name": "GBP/TRY", "unit": "₺", "class": "forex", "seed": 47, "sentiment": 0.08},
    "CHFTRY": {"symbol": "CHFTRY", "name": "CHF/TRY", "unit": "₺", "class": "forex", "seed": 49, "sentiment": 0.02},
    "JPYTRY": {"symbol": "JPYTRY", "name": "JPY/TRY (100)", "unit": "₺", "class": "forex", "seed": 51, "sentiment": -0.15},

    # Madenler ve Türkiye Altın Ürünleri
    "XAU": {"symbol": "XAU", "name": "Ons Altın", "unit": "$", "class": "metals", "seed": 37, "sentiment": 0.70},
    "XAG": {"symbol": "XAG", "name": "Ons Gümüş", "unit": "$", "class": "metals", "seed": 39, "sentiment": 0.45},
    "GRAM_ALTIN": {"symbol": "GRAM_ALTIN", "name": "Gram Altın", "unit": "₺", "class": "metals", "seed": 53, "sentiment": 0.72},
    "CEYREK_ALTIN": {"symbol": "CEYREK_ALTIN", "name": "Çeyrek Altın", "unit": "₺", "class": "metals", "seed": 55, "sentiment": 0.68},
    "YARIM_ALTIN": {"symbol": "YARIM_ALTIN", "name": "Yarım Altın", "unit": "₺", "class": "metals", "seed": 57, "sentiment": 0.68},
    "TAM_ALTIN": {"symbol": "TAM_ALTIN", "name": "Tam Altın", "unit": "₺", "class": "metals", "seed": 59, "sentiment": 0.68},
    "CUMHURIYET_ALTIN": {"symbol": "CUMHURIYET_ALTIN", "name": "Cumhuriyet Altını", "unit": "₺", "class": "metals", "seed": 61, "sentiment": 0.70},

    # Borsa & Endeks
    "XU100": {"symbol": "XU100", "name": "BIST 100", "unit": "₺", "class": "equities", "seed": 65, "sentiment": 0.35},
    "THYAO": {"symbol": "THYAO", "name": "Türk Hava Yolları", "unit": "₺", "class": "equities", "seed": 67, "sentiment": 0.50},
    "GARAN": {"symbol": "GARAN", "name": "Garanti BBVA", "unit": "₺", "class": "equities", "seed": 69, "sentiment": 0.25},
    "ASELS": {"symbol": "ASELS", "name": "Aselsan", "unit": "₺", "class": "equities", "seed": 71, "sentiment": 0.48},
    "IBIT": {"symbol": "IBIT", "name": "iShares Bitcoin ETF", "unit": "$", "class": "equities", "seed": 73, "sentiment": 0.58},
    "SPY": {"symbol": "SPY", "name": "S&P 500 ETF (SPY)", "unit": "$", "class": "equities", "seed": 75, "sentiment": 0.30},

    # Emtia
    "BRN": {"symbol": "BRN", "name": "Brent Petrol", "unit": "$", "class": "commodities", "seed": 77, "sentiment": -0.20},
    "NG": {"symbol": "NG", "name": "Doğal Gaz", "unit": "$", "class": "commodities", "seed": 79, "sentiment": -0.10},
}

import random

def _seeded_rng(seed: int):
    r = random.Random(seed)
    return r.random

def generate_price_history(symbol: str, days: int = 120) -> List[Dict[str, Any]]:
    """Generate price history for charts, scaled to the current latest price."""
    sym = symbol.upper()
    asset = ASSETS.get(sym)
    if not asset:
        return []

    # Get latest current price for scaling
    price_info = providers.get_current_price(sym, asset["class"])
    cur_price = price_info.get("price", 0.0)
    if cur_price <= 0:
        cur_price = 100.0

    rng = _seeded_rng(asset.get("seed", 1))
    raw_vals = []
    x = 1.0
    for _ in range(days):
        z = (rng() + rng() + rng() - 1.5) * 2.0
        drift = 0.0003
        vol = 0.018
        x *= math.exp(drift + vol * z * 0.8)
        raw_vals.append(x)
    
    scale = cur_price / raw_vals[-1]
    prices = [v * scale for v in raw_vals]
    today = datetime.date.today()
    result = []
    for i, p in enumerate(prices):
        d = today - datetime.timedelta(days=(days - 1 - i))
        result.append({"date": d.isoformat(), "price": round(p, 2), "raw": p})
    return result

def get_asset_list() -> List[Dict[str, Any]]:
    lst = []
    for a in ASSETS.values():
        symbol = a["symbol"]
        asset_class = a["class"]
        price_info = providers.get_current_price(symbol, asset_class)
        price = price_info.get("price", 0.0)
        status = price_info.get("status", "Bilinmiyor")
        lst.append({
            "symbol": symbol,
            "name": a["name"],
            "unit": a["unit"],
            "class": asset_class,
            "price": price,
            "status": status,
            "sentiment": a.get("sentiment", 0),
        })
    return lst

def get_indicators() -> List[Dict[str, Any]]:
    return [
        {"name": "TCMB Politika Faizi", "value": "%50,0", "val_num": 50.0, "seed": 61, "up": False, "status": "Günlük"},
        {"name": "TÜFE Yıllık Enflasyon", "value": "%49,38", "val_num": 49.38, "seed": 62, "up": False, "status": "Aylık"},
        {"name": "TCMB Brüt Rezervler", "value": "$156 Mlr", "val_num": 156.0, "seed": 63, "up": True, "status": "Haftalık"},
        {"name": "ABD Fed Politika Faizi", "value": "%5,00", "val_num": 5.00, "seed": 64, "up": False, "status": "Dönemsel"},
        {"name": "Türkiye 5Y CDS", "value": "265 bp", "val_num": 265, "seed": 65, "up": False, "status": "Canlı"},
    ]

def get_news() -> List[Dict[str, str]]:
    return [
        {"title": "TCMB Para Politikası Kurulu faiz kararını açıkladı", "sentiment": "p", "source": "Reuters", "time": "15 dk önce"},
        {"title": "Küresel piyasalarda altın rekor seviyeye yakın seyrediyor", "sentiment": "p", "source": "Bloomberg HT", "time": "32 dk önce"},
        {"title": "Borsa İstanbul'da BIST 100 endeksi günü pozitif tamamladı", "sentiment": "p", "source": "AA Finans", "time": "1 sa önce"},
        {"title": "Petrol fiyatları küresel talep beklentileriyle dengeleniyor", "sentiment": "n", "source": "Investing", "time": "2 sa önce"},
        {"title": "Bitcoin ve altcoinlerde volatilite artış kaydetti", "sentiment": "p", "source": "CoinDesk", "time": "3 sa önce"},
    ]
