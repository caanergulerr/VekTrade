# VekTrade 📈🚀
### Modüler ve Ölçeklenebilir Finansal Veri Analiz ve Canlı Borsa Simülasyon Mimarisi

VekTrade; borsa ve kripto piyasalarından gelen canlı veri akışlarını (fiyat, işlem hacmi, haber verileri) eş zamanlı işleyen, makine öğrenmesi/derin öğrenme tabanlı tahmin modellerini modüler bir yapıda çalıştıran ve sanal bakiye üzerinden canlı alım-satım simülasyonu (Paper Trading) yapabilen esnek ve ölçeklenebilir bir fintech yazılım mimarisidir.

Bu proje; Fırat Üniversitesi Teknoloji Fakültesi Yazılım Mühendisliği Bölümü bünyesinde hazırlanan *"A new hybrid approach combining transformer-based language models and graph neural networks for cryptocurrency forecasting"* (EAAI, 2026) çalışmasında önerilen **RoBERTa + GCN-BiLSTM** modelini referans tahmin motoru olarak benimser ve bunu canlı bir borsa simülasyon ekosistemine dönüştürür.

---

> 📘 Geliştirme süreci, ekip kurulumu, sürekli çalıştırma ve test protokolü: **[docs/GELISTIRME_SURECI.md](docs/GELISTIRME_SURECI.md)**
> 🎤 Yazılım tasarımı ve mimarisi sunum metni (algoritmalar, tasarım desenleri, arayüz): **[docs/SUNUM.md](docs/SUNUM.md)**

## 🚀 Hızlı Başlangıç (tek komut, Docker gerektirmez)

**Windows:** `scripts\baslat.bat` dosyasına çift tıklayın. İlk çalıştırmada kurulumu yapar, sonra API'yi ve arayüzü açar. macOS/Linux: `./scripts/start.sh`

Elle kurulum:

```bash
git clone https://github.com/caanergulerr/VekTrade.git
cd VekTrade

# Python 3.11 önerilir (PyTorch/Transformers uyumluluğu)
python -m venv .venv
# Windows:  .\.venv\Scripts\activate      Linux/Mac:  source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

# 1) (Opsiyonel) Modelleri eğit + walk-forward karşılaştırma raporu üret (~3-4 dk)
python -m services.forecasting.train

# 2) Backend: veri akışı + duygu analizi + tahmin motoru + paper trading + API
uvicorn services.api_gateway.main:app --port 8000

# 3) Arayüz (ayrı terminalde)
cd web && npm install && npm run dev        # http://localhost:3000
```

- Bu modda **SQLite + bellek içi event bus** kullanılır; Redis/PostgreSQL gerekmez.
- 1. adım atlanırsa backend, eksik modelleri açılışta arka planda kendisi eğitir (`VEK_AUTO_TRAIN=true`).
- İnternet yoksa: `VEK_MARKET_SOURCE=simulated` ile sentetik piyasa verisiyle tüm sistem çalışır.
- API dokümantasyonu (Swagger): http://localhost:8000/docs

### 🐳 Dağıtık mod (Docker Compose)

```bash
cp .env.example .env      # şifreleri değiştirin
docker compose up --build # TimescaleDB + Redis + ingestion + sentiment + api + web
```

Sadece altyapıyı ayağa kaldırıp kodu yerelde çalıştırmak için: `docker compose up postgres redis` ve `.env` içinde `VEK_DATABASE_URL` / `VEK_REDIS_URL` satırlarını açın.

### 🧪 Testler

```bash
pytest          # 33 test: motor, indikatörler, 4 model, duygu, bus, uçtan uca API
```

---

## 🏛️ Mimari

```
   Binance WebSocket (kline)          RSS haberleri (CoinDesk, Cointelegraph, Decrypt)
            │                                      │
            ▼                                      ▼
 ┌──────────────────────┐              ┌──────────────────────┐
 │ ingestion/binance.py │              │  ingestion/news.py   │
 │ (+ simulated.py)     │              │  sembol etiketleme   │
 └──────────┬───────────┘              └──────────┬───────────┘
            │ market.kline                         │ news.raw
            ▼                                      ▼
 ╔════════════════════════════════════════════════════════════════╗
 ║   Event Bus  —  Redis Streams (dağıtık) / bellek içi (tek proc) ║
 ╚════════════════════════════════════════════════════════════════╝
            │                                      │ news.raw
            │                          ┌───────────▼────────────┐
            │                          │ sentiment/worker.py    │
            │                          │ RoBERTa → skor [-1, 1] │
            │                          └───────────┬────────────┘
            │ market.kline                         │ news.scored
            ▼                                      ▼
 ┌────────────────────────────────────────────────────────────────┐
 │ orchestrator/core.py  (TradingCore)                            │
 │  • MarketState: mum geçmişi + anlık mum                        │
 │  • SentimentIndex: zaman sönümlü duygu endeksi                 │
 │  • Her tick → limit emir / Stop-Loss / Take-Profit eşleme      │
 │  • Her mum kapanışı → 4 strateji tahmini → bot sinyalleri      │
 └───────┬───────────────────────────┬────────────────────────────┘
         ▼                           ▼
 ┌──────────────────────┐   ┌───────────────────────────────────┐
 │ forecasting/         │   │ paper_trading/                    │
 │  BaseForecasting-    │   │  engine.py  emir eşleme, PnL      │
 │  Strategy (Strategy  │   │  risk.py    boyutlandırma, SL/TP, │
 │  Pattern) + registry │   │             max drawdown koruması │
 │  • rsi_ema           │   │  service.py cüzdanlar + kalıcılık │
 │  • lstm / gru        │   │  metrics.py Sharpe, DD, win rate  │
 │  • gcn_bilstm        │   └───────────────────────────────────┘
 └──────────────────────┘
         │                                   │
         ▼                                   ▼
 ┌────────────────────────────────────────────────────────────────┐
 │ api_gateway/  FastAPI REST + WebSocket (/ws)                   │
 └───────────────────────────────┬────────────────────────────────┘
                                 ▼
 ┌────────────────────────────────────────────────────────────────┐
 │ web/  Next.js + Tailwind + TradingView Lightweight Charts      │
 │  mum grafiği + tahmin çizgileri + işlem işaretleri, duygu      │
 │  barometresi, emir paneli, portföy, model karşılaştırma tablosu│
 │  özsermaye eğrileri, haber akışı, işlem geçmişi                │
 └────────────────────────────────────────────────────────────────┘
```

Veritabanı (PostgreSQL/TimescaleDB veya SQLite): `users`, `wallets`, `orders`, `trades`, `candles` (TimescaleDB'de hypertable), `news`, `predictions`, `equity_snapshots`.

---

## 🧠 Tahmin Motoru

Tüm modeller `services/forecasting/base.py` içindeki `BaseForecastingStrategy` arayüzünü uygular (`train`, `predict`, `predict_series`, `save`, `load`). Yeni model eklemek için sınıfı yazıp `registry.py`'ye bir satır eklemek yeterlidir.

| Strateji | Açıklama |
| :--- | :--- |
| `rsi_ema` | EMA(12/26) kesişimi + RSI(14) filtresi + negatif duyguda alım engeli (kural tabanlı baseline) |
| `lstm` | 2 katmanlı LSTM regresör |
| `gru` | 2 katmanlı GRU regresör |
| `gcn_bilstm` | **Hibrit model**: zaman penceresi graf olarak modellenir (düğüm = zaman adımı). Komşuluk = zamansal kenarlar (\|i−j\| ≤ 2) ∪ kosinüs-benzerlik kenarları (> 0.5), simetrik normalize. 2 katman GCN (+ residual) → BiLSTM → son adım + attention havuzlama → regresyon |

**Girdiler (8 özellik, 30 mumluk pencere):** log getiri, high-low aralığı, hacim değişimi, SMA20 oranı, EMA12/26 oranı, RSI, MACD histogramı, **duygu skoru**.
**Hedef:** bir sonraki mumun log getirisi → fiyat tahmini `close × e^r̂`.
**Duygu özelliği:** canlıda RoBERTa haber endeksi; eğitimde geçmiş haber arşivi olmadığından *Crypto Fear & Greed* endeksi vekil olarak kullanılır.
**Sinyal:** derin modellerde eşik adaptiftir: validasyondaki |tahmin| dağılımının %80'lik dilimi (`VEK_SIGNAL_THRESHOLD_QUANTILE`). Yani model yalnızca kendi en güçlü tahminlerinde işlem açar.

### 🧪 Test protokolü

**Offline:** `python -m services.forecasting.train`, verinin son %20'sini **kilitli son test** olarak ayırır. Geliştirme döneminde **3 ilerleyen walk-forward penceresi** (1 mum boşluk, sızıntı kontrolü) ile **RMSE, MAE, MAPE, R², yön doğruluğu, Brier ve %80 bant kapsamasını** raporlar. Model seçimi **ortalama Brier** ile yapılır; *naive / tarihsel oran* referansı da adaydır. `--final-test` son testi **sürüm başına yalnızca bir kez** açar ve sonucu SHA-256 ile mühürler (`reports/final_test_locks.json`). Canlı checkpoint'ler yalnızca geliştirme verisiyle eğitilir.

**Canlı:** Her tahmin **değişmez tahmin günlüğüne** (`forecast_journal`) bir kez yazılır. Kayıtlar *zamanında* / *geç* diye ayrılır, SHA-256 ile mühürlenir ve tetikleyiciler UPDATE/DELETE'i engeller. Hedef mum kapanınca sonuçlandırılır; revize edilen kapanışlar skordan çıkarılır. Metrikler naive ve tarihsel oran referanslarıyla karşılaştırılır.

Ayrıntılar: [docs/GELISTIRME_SURECI.md §6](docs/GELISTIRME_SURECI.md#6-test-süreci). Yöntem, ekip arkadaşımızın *finans.* projesindeki protokolden uyarlanmıştır.

> **Not:** Makaledeki hibrit model günlük verilerle değerlendirilmiştir. 1 dakikalık mumlarda kısa vadeli fiyat hareketleri büyük oranda gürültü olduğundan tüm modeller naive baseline'a çok yakın sonuç verir. Daha anlamlı karşılaştırma için `--interval 1h --candles 5000` gibi daha uzun periyotlar önerilir (canlı sistem için `VEK_INTERVAL=1h`).

---

## 💼 Paper Trading

- Piyasa ve limit emir, emir iptali, rezerve bakiye/miktar
- Komisyon (%0.1) ve slipaj (%0.05) simülasyonu; alış komisyonu maliyet bazına dahil
- Pozisyon bazlı Stop-Loss / Take-Profit
- Ortalama maliyet, gerçekleşen / gerçekleşmemiş PnL, özsermaye eğrisi
- Metrikler: toplam getiri, Sharpe oranı, maksimum düşüş, kazanma oranı, kâr faktörü
- **Her strateji kendi 10.000 USDT'lik bot cüzdanıyla canlı işlem yapar** → modeller canlı PnL ile de karşılaştırılır
- Risk yönetimi: özsermayenin %25'i ile giriş, %2 SL / %4 TP, %25 drawdown'da yeni girişleri durduran devre kesici

---

## 🔌 API

| Metod | Uç nokta | Açıklama |
| :--- | :--- | :--- |
| GET | `/health` | Servis durumu |
| GET | `/api/config` | Semboller, interval, stratejiler, risk ayarları |
| GET | `/api/market/candles?symbol=BTCUSDT&limit=300` | Mum geçmişi (+ anlık mum) |
| GET | `/api/market/prices` | Son fiyatlar |
| GET | `/api/sentiment` | Sembol bazlı ve piyasa geneli duygu endeksi |
| GET | `/api/news?limit=30` | Skorlanmış haberler |
| GET | `/api/strategies` | Model durumu, son tahminler, canlı doğruluk, bot performansı |
| GET | `/api/predictions?symbol=BTCUSDT&strategy=gcn_bilstm` | Tahmin geçmişi |
| GET | `/api/reports/latest` | Offline model karşılaştırma raporu (walk-forward) |
| GET | `/api/reports/protocol` | Protokol sürümü, Brier ile seçilen modeller, son test durumu |
| GET | `/api/journal?symbol=&strategy=&limit=` | Değişmez tahmin günlüğü (salt okunur): kayıtlar + on_time/late metrikleri |
| GET | `/api/journal.csv` | Günlüğün CSV dışa aktarımı |
| GET / POST | `/api/accounts` | Hesapları listele / yeni sanal hesap aç |
| GET | `/api/accounts/{id}` | Portföy özeti + performans |
| POST | `/api/accounts/{id}/orders` | Emir (`MARKET`/`LIMIT`, opsiyonel `stop_loss`, `take_profit`) |
| DELETE | `/api/accounts/{id}/orders/{order_id}` | Limit emir iptali |
| POST | `/api/accounts/{id}/protection` | Pozisyona SL/TP ata |
| POST | `/api/accounts/{id}/reset` | Hesabı sıfırla |
| GET | `/api/accounts/{id}/trades`, `/equity` | İşlem geçmişi, özsermaye eğrisi |
| WS | `/ws` | Canlı olaylar: `kline`, `prediction`, `trade`, `portfolios`, `news`, `sentiment`, `strategy_status` |

---

## 📂 Dizin Yapısı

```
VekTrade/
├── services/
│   ├── core/            # config, event bus (Redis Streams / bellek içi), şemalar
│   ├── db/              # SQLAlchemy modelleri, async oturum, upsert'ler
│   ├── ingestion/       # Binance REST+WS, simülatör, RSS haber toplayıcı
│   ├── features/        # SMA, EMA, RSI, MACD + model özellikleri
│   ├── sentiment/       # RoBERTa analizci, duygu endeksi, worker
│   ├── forecasting/     # BaseStrategy, rule-based, LSTM/GRU, GCN-BiLSTM, eğitim CLI
│   ├── paper_trading/   # emir eşleme motoru, risk, metrikler, cüzdan servisi
│   ├── orchestrator/    # TradingCore: canlı akış ↔ tahmin ↔ işlem
│   └── api_gateway/     # FastAPI REST + WebSocket
├── web/                 # Next.js dashboard
├── tests/               # pytest
├── checkpoints/         # eğitilmiş modeller (git'e dahil değil)
├── reports/             # offline karşılaştırma raporları (git'e dahil değil)
├── Dockerfile, docker-compose.yml, .env.example
└── requirements.txt
```

---

## 👥 Ekip Görev Dağılımı

| Rol | Ana Görev Alanları | İlgili Modüller |
| :--- | :--- | :--- |
| **Veri Akışı & Altyapı** | Binance WS, haber toplayıcı, Redis Streams, TimescaleDB, Docker | `ingestion/`, `core/bus.py`, `db/`, `docker-compose.yml` |
| **Yapay Zeka & Tahmin Motoru** | RoBERTa duygu hattı, GCN-BiLSTM, indikatörler, `BaseStrategy`, baseline'lar | `sentiment/`, `features/`, `forecasting/` |
| **Borsa Simülasyonu & Arayüz** | Paper trading, risk yönetimi, FastAPI, dashboard | `paper_trading/`, `orchestrator/`, `api_gateway/`, `web/` |

---

## 🗺️ Yol Haritası

### 📌 Faz 1: Altyapı, Veri Toplama ve Temel Arayüz
- [x] Docker Compose ile TimescaleDB ve Redis ortamı
- [x] Binance WebSocket fiyat toplayıcı (+ REST geçmiş veri, çevrimdışı simülatör)
- [x] FastAPI iskeleti ve veritabanı şeması (Users, Wallets, Orders, Trades, Candles, News, Predictions)

### 📌 Faz 2: Duygu Analizi ve Paper Trading Motoru
- [x] RSS haber toplayıcı ve sembol etiketleme
- [x] RoBERTa ile anlık duygu skorlama worker'ı + zaman sönümlü duygu endeksi
- [x] Paper Trading: piyasa/limit emir, komisyon, slipaj, rezerv, PnL
- [x] Frontend: fiyat grafiği ve alım-satım paneli

### 📌 Faz 3: GCN-BiLSTM ve Modüler Tahmin Motoru
- [x] GCN-BiLSTM hibrit mimarisi (zaman pencereli graf + BiLSTM)
- [x] `BaseForecastingStrategy` arayüzü + LSTM, GRU, RSI/EMA stratejileri
- [x] Periyodik çıkarım → bot sinyalleri → paper trading
- [x] Stop-Loss, Take-Profit, Max Drawdown koruması

### 📌 Faz 4: Dashboard, Testler, Karşılaştırma & Sunum
- [x] WebSocket ile canlı grafik (fiyat + tahmin çizgisi + duygu barometresi)
- [x] PnL ekranı, işlem geçmişi, performans karnesi (win rate, Sharpe, drawdown)
- [x] Offline (RMSE, MAE, R²) ve canlı (yön doğruluğu, MAPE, PnL) model karşılaştırması
- [x] Birim ve uçtan uca testler
- [ ] Günlük/saatlik veriyle uzun dönem model karşılaştırması ve sunum raporu
- [ ] Kullanıcı kimlik doğrulama (şu an hesaplar isimle açılır, şifre yok)
- [ ] X (Twitter) veri kaynağı (API ücretli; `NewsCollector` yeni kaynaklara açık)

---

⚠️ *Bu yazılım akademik bir simülasyondur, yatırım tavsiyesi değildir. Tüm işlemler sanal bakiye ile yapılır.*
