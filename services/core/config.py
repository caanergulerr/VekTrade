"""Merkezi konfigürasyon. Tüm ayarlar `VEK_` önekli ortam değişkenleri veya `.env` ile ezilebilir."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

INTERVAL_SECONDS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "12h": 43200, "1d": 86400,
}


def interval_to_seconds(interval: str) -> int:
    try:
        return INTERVAL_SECONDS[interval]
    except KeyError as exc:
        raise ValueError(f"Desteklenmeyen interval: {interval}") from exc


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VEK_", extra="ignore")

    env: str = "dev"
    log_level: str = "INFO"

    # Altyapı
    database_url: str = "sqlite+aiosqlite:///./vektrade.db"
    redis_url: str | None = None  # None => bellek içi event bus (tek process modu)

    # Piyasa verisi
    symbols: list[str] = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    interval: str = "1m"
    market_source: str = "binance"  # binance | simulated
    binance_rest_url: str = "https://data-api.binance.vision"
    binance_ws_url: str = "wss://data-stream.binance.vision"
    history_limit: int = 500

    # Haber & duygu
    news_feeds: list[str] = [
        "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "https://cointelegraph.com/rss",
        "https://decrypt.co/feed",
    ]
    news_poll_seconds: int = 120
    sentiment_backend: str = "auto"  # auto | transformers | lexicon
    sentiment_model: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"
    sentiment_half_life_minutes: float = 240.0

    # Tahmin motoru
    strategies: list[str] = ["rsi_ema", "lstm", "gru", "gcn_bilstm"]
    auto_train: bool = True
    train_candles: int = 1500
    train_epochs: int = 25
    checkpoint_dir: str = "checkpoints"
    window_size: int = 30
    signal_threshold: float = 0.0003  # beklenen getiri eşiği (BUY/SELL)
    signal_threshold_quantile: float = 0.8  # >0: derin modeller için adaptif eşik (val |tahmin| yüzdeliği)

    # Paper trading & risk
    initial_balance: float = 10_000.0
    commission_pct: float = 0.001
    slippage_pct: float = 0.0005
    position_fraction: float = 0.25
    stop_loss_pct: float = 0.02
    take_profit_pct: float = 0.04
    max_drawdown_pct: float = 0.25
    min_confidence: float = 0.0

    # Açılışta önceki çalışmadan kalan bitmemiş (satılmamış) işlemler iptal edilir: all | bots | none
    void_open_positions_on_start: str = "all"

    # Değişmez tahmin günlüğü (on_time penceresi = aralık × oran, en fazla 30 dk)
    journal_enabled: bool = True
    journal_on_time_fraction: float = 0.25

    # Servis bayrakları (dağıtık modda ayrı konteynerlerde çalıştırmak için kapatılabilir)
    run_ingestion: bool = True
    run_news: bool = True
    run_sentiment: bool = True

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def interval_seconds(self) -> int:
        return interval_to_seconds(self.interval)


@lru_cache
def get_settings() -> Settings:
    return Settings()
