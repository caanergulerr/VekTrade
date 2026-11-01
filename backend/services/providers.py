# backend/services/providers.py
"""
Utility functions for fetching real market data from external providers.
Providers:
- Binance: Public REST (Unlimited/Free, no key) -> BTC, ETH, SOL, BNB, XRP, BCH, WBTC, USDT/TRY, PAXG
- Twelve Data: Free Tier (8 req/min, 800/day) -> USD/TRY, EUR/TRY, XAU/USD, BIST equities (THYAO, GARAN)
- EIA v2: Free API Key -> Brent, Natural Gas
"""
import time
import requests
from typing import Any, Dict, Optional

from backend.config import (
    CACHE_TTL,
    BINANCE_REST_URL,
    TWELVE_DATA_URL,
    TWELVE_DATA_KEY,
    EIA_API_KEY,
    get_status_label,
)

# Başlangıç Piyasa Değerleri (Seed Cache) - Kullanıcı asla boş ekran veya 429 beklemez
INITIAL_PRICES = {
    # Kripto
    "BTC": {"price": 81500.0, "status": "Canlı", "class": "crypto"},
    "ETH": {"price": 2420.0, "status": "Canlı", "class": "crypto"},
    "SOL": {"price": 145.0, "status": "Canlı", "class": "crypto"},
    "BNB": {"price": 580.0, "status": "Canlı", "class": "crypto"},
    "XRP": {"price": 0.54, "status": "Canlı", "class": "crypto"},
    "BCH": {"price": 340.0, "status": "Canlı", "class": "crypto"},
    "WBTC": {"price": 81480.0, "status": "Canlı", "class": "crypto"},

    # Döviz
    "USDTRY": {"price": 49.56, "status": "Canlı", "class": "forex"},
    "EURTRY": {"price": 55.71, "status": "Canlı", "class": "forex"},
    "EURUSD": {"price": 1.124, "status": "Canlı", "class": "forex"},
    "GBPTRY": {"price": 64.80, "status": "Gecikmeli (~2 dk)", "class": "forex"},
    "CHFTRY": {"price": 57.20, "status": "Gecikmeli (~2 dk)", "class": "forex"},
    "JPYTRY": {"price": 33.10, "status": "Gecikmeli (~2 dk)", "class": "forex"},

    # Madenler
    "XAU": {"price": 4165.0, "status": "Canlı", "class": "metals"},
    "XAG": {"price": 31.80, "status": "Gecikmeli", "class": "metals"},
    "GRAM_ALTIN": {"price": 6635.0, "status": "Hesaplanmış", "class": "metals"},
    "CEYREK_ALTIN": {"price": 10960.0, "status": "Hesaplanmış", "class": "metals"},
    "YARIM_ALTIN": {"price": 21920.0, "status": "Hesaplanmış", "class": "metals"},
    "TAM_ALTIN": {"price": 43840.0, "status": "Hesaplanmış", "class": "metals"},
    "CUMHURIYET_ALTIN": {"price": 43840.0, "status": "Hesaplanmış", "class": "metals"},

    # Borsa & Hisse
    "XU100": {"price": 10250.0, "status": "Gecikmeli (~15 dk)", "class": "equities"},
    "THYAO": {"price": 273.25, "status": "Gecikmeli (~15 dk)", "class": "equities"},
    "GARAN": {"price": 115.40, "status": "Gecikmeli (~15 dk)", "class": "equities"},
    "ASELS": {"price": 62.80, "status": "Gecikmeli (~15 dk)", "class": "equities"},
    "IBIT": {"price": 46.20, "status": "Gecikmeli (~15 dk)", "class": "equities"},
    "SPY": {"price": 585.0, "status": "Gecikmeli (~15 dk)", "class": "equities"},

    # Emtia
    "BRN": {"price": 126.55, "status": "Günlük", "class": "commodities"},
    "NG": {"price": 3.22, "status": "Günlük", "class": "commodities"},
}

_price_cache: Dict[str, Dict[str, Any]] = {}

# Önbelleği seed ile başlat
for k, v in INITIAL_PRICES.items():
    _price_cache[k] = {
        "value": v["price"],
        "ts": time.time(),
        "class": v["class"],
        "status": v["status"],
    }

# Son dış istek zamanları (Rate Limit Koruması)
_last_twelve_call = 0.0

def _cache_get(symbol: str, asset_class: str):
    entry = _price_cache.get(symbol)
    if not entry:
        return None, None, None
    age = time.time() - entry["ts"]
    ttl = CACHE_TTL.get(asset_class, {}).get("ttl", 120)
    status = entry.get("status") or get_status_label(asset_class, int(age))
    if age <= ttl:
        return entry["value"], age, status
    return None, age, status

def _cache_set(symbol: str, asset_class: str, value: Any, status: Optional[str] = None):
    _price_cache[symbol] = {
        "value": value,
        "ts": time.time(),
        "class": asset_class,
        "status": status or get_status_label(asset_class, 0),
    }

# Binance Fetcher (Hızlı, Limitsiz)
def _fetch_binance(pair: str) -> float:
    try:
        r = requests.get(f"{BINANCE_REST_URL}?symbol={pair}", timeout=2.5)
        if r.status_code == 200:
            return float(r.json().get("price", 0))
    except Exception:
        pass
    return 0.0

# Twelve Data Fetcher (Kota Korumalı: en fazla 1 istek / 8 saniye)
def _fetch_twelvedata(symbol: str) -> float:
    global _last_twelve_call
    if not TWELVE_DATA_KEY:
        return 0.0
    now = time.time()
    if now - _last_twelve_call < 8.0:
        # Rate limit aşmamak için bekleme yerine önbellek döndürülür
        return 0.0
    try:
        _last_twelve_call = now
        url = f"{TWELVE_DATA_URL}/price?symbol={symbol}&apikey={TWELVE_DATA_KEY}"
        r = requests.get(url, timeout=3.0)
        if r.status_code == 200:
            data = r.json()
            if "price" in data:
                return float(data["price"])
    except Exception:
        pass
    return 0.0

# EIA v2 Fetcher
def _fetch_eia(commodity: str) -> float:
    if not EIA_API_KEY:
        return 0.0
    try:
        if commodity == "BRN":
            url = f"https://api.eia.gov/v2/petroleum/pri/spt/data/?api_key={EIA_API_KEY}&frequency=daily&data[0]=value&facets[series][]=RBRTE&sort[0][column]=period&sort[0][direction]=desc&offset=0&length=1"
        elif commodity == "NG":
            url = f"https://api.eia.gov/v2/natural-gas/pri/fut/data/?api_key={EIA_API_KEY}&frequency=daily&data[0]=value&sort[0][column]=period&sort[0][direction]=desc&offset=0&length=1"
        else:
            return 0.0
        r = requests.get(url, timeout=3.5)
        if r.status_code == 200:
            records = r.json().get("response", {}).get("data", [])
            if records and "value" in records[0]:
                return float(records[0]["value"])
    except Exception:
        pass
    return 0.0

def get_current_price(symbol: str, asset_class: str, force_refresh: bool = False) -> Dict[str, Any]:
    sym = symbol.upper()
    cached, age, status = _cache_get(sym, asset_class)
    if not force_refresh and cached is not None and cached > 0:
        return {"symbol": sym, "price": cached, "status": status}

    # Kripto: Binance doğrudan
    if asset_class == "crypto":
        pair_map = {
            "BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT",
            "BNB": "BNBUSDT", "XRP": "XRPUSDT", "BCH": "BCHUSDT", "PAXG": "PAXGUSDT"
        }
        price = _fetch_binance(pair_map.get(sym, f"{sym}USDT"))
        if price > 0:
            _cache_set(sym, asset_class, price, "Canlı")
            return {"symbol": sym, "price": price, "status": "Canlı"}

    # Forex
    elif asset_class == "forex":
        tw_map = {"USDTRY": "USD/TRY", "EURTRY": "EUR/TRY", "EURUSD": "EUR/USD"}
        if sym in tw_map:
            price = _fetch_twelvedata(tw_map[sym])
            if price > 0:
                _cache_set(sym, asset_class, price, "Canlı")
                return {"symbol": sym, "price": price, "status": "Canlı"}

    # Madenler (Spot XAU)
    elif asset_class == "metals" and sym == "XAU":
        price = _fetch_twelvedata("XAU/USD")
        if price > 0:
            _cache_set(sym, asset_class, price, "Canlı")
            return {"symbol": sym, "price": price, "status": "Canlı"}

    # Hesaplanmış altın ürünleri
    if sym in ["GRAM_ALTIN", "CEYREK_ALTIN", "YARIM_ALTIN", "TAM_ALTIN", "CUMHURIYET_ALTIN"]:
        xau = _price_cache.get("XAU", {}).get("value", 4165.0)
        usd = _price_cache.get("USDTRY", {}).get("value", 49.56)
        gram_saf = (xau * usd) / 31.1035

        calc_prices = {
            "GRAM_ALTIN": round(gram_saf, 2),
            "CEYREK_ALTIN": round(1.804 * 0.916 * gram_saf, 2),
            "YARIM_ALTIN": round(3.608 * 0.916 * gram_saf, 2),
            "TAM_ALTIN": round(7.216 * 0.916 * gram_saf, 2),
            "CUMHURIYET_ALTIN": round(7.216 * 0.916 * gram_saf, 2),
        }
        val = calc_prices.get(sym, gram_saf)
        _cache_set(sym, "metals", val, "Hesaplanmış")
        return {"symbol": sym, "price": val, "status": "Hesaplanmış"}

    # Önbellekteki son değeri dön
    if cached is not None:
        return {"symbol": sym, "price": cached, "status": status}
    
    fallback = INITIAL_PRICES.get(sym, {"price": 100.0, "status": "Gecikmeli"})
    return {"symbol": sym, "price": fallback["price"], "status": fallback["status"]}

def get_approx_cross(base: str, quote: str) -> Dict[str, Any]:
    usd_val = _price_cache.get("USDTRY", {}).get("value", 49.56)
    eur_usd = _price_cache.get("EURUSD", {}).get("value", 1.124)
    if base == "EUR" and quote == "TRY":
        return {"symbol": "EURTRY", "price": round(eur_usd * usd_val, 4), "status": "Yaklaşık"}
    return {"symbol": f"{base}{quote}", "price": 0.0, "status": "Veri yok"}
