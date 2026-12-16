"""Piyasa duygu endeksi: haber skorlarının üstel zaman sönümlü ağırlıklı ortalaması."""
from __future__ import annotations

import math
import time
from collections import deque

import httpx
import pandas as pd

from services.core.schemas import NewsItem


class SentimentIndex:
    def __init__(self, half_life_minutes: float = 240.0, max_items: int = 2000):
        self.half_life = half_life_minutes * 60
        self.items: deque[NewsItem] = deque(maxlen=max_items)

    def add(self, item: NewsItem) -> bool:
        """Haberi ekler; aynı id daha önce eklendiyse (ör. yeniden başlatma sonrası RSS tekrarı)
        yok sayar, böylece haber endekste iki kez ağırlık almaz. Eklendiyse True döner."""
        if item.sentiment is None or any(it.id == item.id for it in self.items):
            return False
        self.items.append(item)
        return True

    def value(self, symbol: str | None = None, now: float | None = None) -> float:
        """`symbol` için endeks: o sembolü anan haberler 1.0, genel kripto haberleri 0.5 ağırlıklı."""
        now = now or time.time()
        num = den = 0.0
        for it in self.items:
            if symbol is None or not it.symbols:
                rel = 1.0 if symbol is None else 0.5
            elif symbol in it.symbols:
                rel = 1.0
            else:
                continue
            age = max(0.0, now - it.published_at)
            w = rel * math.pow(0.5, age / self.half_life)
            num += w * (it.sentiment or 0.0)
            den += w
        return round(num / den, 4) if den > 1e-9 else 0.0

    def snapshot(self, symbols: list[str]) -> dict[str, float]:
        out = {s: self.value(s) for s in symbols}
        out["MARKET"] = self.value(None)
        return out


async def fetch_fear_greed_history(limit: int = 0) -> pd.DataFrame:
    """alternative.me Kripto Korku & Açgözlülük endeksi (günlük). Model eğitiminde geçmiş duygu
    özelliği için vekil olarak kullanılır; [-1, 1] aralığına ölçeklenir."""
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get("https://api.alternative.me/fng/", params={"limit": limit, "format": "json"})
        r.raise_for_status()
        data = r.json().get("data", [])
    df = pd.DataFrame(
        {"timestamp": [int(d["timestamp"]) * 1000 for d in data],
         "sentiment": [(int(d["value"]) - 50) / 50 for d in data]}
    )
    return df.sort_values("timestamp").reset_index(drop=True)
