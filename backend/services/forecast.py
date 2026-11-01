import math
from typing import List, Dict, Any

def calculate_statistical_forecast(prices: List[float], n_days: int = 14) -> List[Dict[str, float]]:
    """
    Basit istatistiksel tahmin servisi:
    Son 20 günün log-getirilerini, ortalamasını ve oynaklığını (standart sapma)
    kullanarak gelecek n gün için orta senaryo ile %80 olasılık bandını (hi/lo) hesaplar.
    
    Not: İleride Bi-LSTM + GNN ve duygu analizi modelleri bu modüle entegre edilecektir.
    """
    if not prices or len(prices) < 2:
        return []
    
    # Son 20 günlük (veya mevcut kadar) logaritmik getiriler
    lookback = min(20, len(prices) - 1)
    returns = []
    start_idx = len(prices) - lookback
    for i in range(start_idx, len(prices)):
        r = math.log(prices[i] / prices[i - 1])
        returns.append(r)
        
    m0 = sum(returns) / len(returns)
    sd = math.sqrt(sum((b - m0) ** 2 for b in returns) / len(returns)) if len(returns) > 1 else 0.01
    mu = m0 * 0.5
    last_val = prices[-1]
    
    forecasts = []
    for j in range(n_days):
        k = j + 1
        mid = last_val * math.exp(mu * k)
        # %80 güven aralığı için z ~ 1.28
        w = 1.28 * sd * math.sqrt(k)
        hi = mid * math.exp(w)
        lo = mid * math.exp(-w)
        forecasts.append({
            "day": k,
            "mid": round(mid, 2),
            "hi": round(hi, 2),
            "lo": round(lo, 2)
        })
        
    return forecasts
