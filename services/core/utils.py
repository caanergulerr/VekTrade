import math
from typing import Any


def json_safe(obj: Any) -> Any:
    """NaN/inf değerlerini None'a çevirir (tarayıcı JSON.parse'ı NaN kabul etmez)."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    return obj
