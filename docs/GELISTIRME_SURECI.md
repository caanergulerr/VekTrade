# VekTrade — Geliştirme Süreci, Kurulum ve Test Rehberi

Bu doküman projeyi **nasıl ve hangi sırayla geliştirdiğimizi**, ekip üyelerinin projeyi **nasıl kuracağını**, sistemin **kapatılınca ne olduğunu** ve **test sürecinin nasıl yürütüleceğini** anlatır.

İçindekiler:
1. [Başlangıç durumu](#1-başlangıç-durumu)
2. [Geliştirme sırası (adım adım)](#2-geliştirme-sırası-adım-adım)
3. [Alınan teknik kararlar ve nedenleri](#3-alınan-teknik-kararlar-ve-nedenleri)
4. [Ekip üyeleri için kurulum](#4-ekip-üyeleri-için-kurulum)
5. [Sistem kapatılınca ne olur? Sürekli çalıştırma](#5-sistem-kapatılınca-ne-olur-sürekli-çalıştırma)
6. [Test süreci](#6-test-süreci)
7. [Ekip Git akışı](#7-ekip-git-akışı)
8. [Bilinen sınırlamalar ve sonraki adımlar](#8-bilinen-sınırlamalar-ve-sonraki-adımlar)

---

## 1. Başlangıç durumu

İlk commit'te projede yalnızca bir iskelet vardı:

| Dosya | İçerik |
| :--- | :--- |
| `services/api_gateway/main.py` | Sadece `/health` endpoint'i |
| `services/forecasting/base.py` | Soyut `train` / `predict` arayüzü |
| `services/paper_trading/engine.py` | Basit piyasa emri ve portföy özeti |
| `docker-compose.yml` | PostgreSQL + Redis |

İskeleti incelerken tespit edilen eksikler (hepsi giderildi):
- `ingestion/`, `sentiment/`, `web/` klasörleri yoktu.
- README'de `TimescaleDB` geçiyordu ama compose dosyası düz PostgreSQL kullanıyordu.
- Paper trading motorunda ortalama maliyet, gerçekleşen/gerçekleşmemiş PnL, limit emir ve girdi doğrulama yoktu. Negatif miktar ya da küçük harfli `"buy"` sessizce kabul ediliyordu.
- `datetime.utcnow()` kullanılıyordu (Python 3.12+ ile deprecated).

---

## 2. Geliştirme sırası (adım adım)

Sıra, **bağımlılık yönüne** göre belirlendi: her katman bir öncekinin üzerine kuruldu. Böylece her adımda bir öncekini test edebildik.

### Adım 0 — Ortam
- Sistemde Python 3.14 vardı. PyTorch ve Transformers için en güvenli sürüm olduğundan **Python 3.11 ile `.venv`** kuruldu.
- PyTorch'un **CPU** sürümü kuruldu. GPU sürümü ~4 GB daha büyük ve bu proje için gereksiz.

### Adım 1 — Çekirdek (`services/core/`)
- `config.py`: Tüm ayarlar tek yerde (`pydantic-settings`). `VEK_` önekli ortam değişkenleri veya `.env` ile değiştirilebilir.
- `schemas.py`: Servisler arası taşınan `Candle` ve `NewsItem` yapıları ve event bus topic adları.
- `bus.py`: **Event Bus** soyutlaması. İki uygulaması var:
  - `InMemoryBus`: tek process modu, Docker gerektirmez.
  - `RedisStreamBus`: dağıtık mod (XADD / XREAD).
  - Redis'e bağlanılamazsa otomatik olarak bellek içi bus'a düşer.

### Adım 2 — Veritabanı (`services/db/`)
- SQLAlchemy 2.0 async modelleri: `users`, `wallets`, `orders`, `trades`, `candles`, `news`, `predictions`, `equity_snapshots`.
- Aynı kod hem **SQLite** (yerel) hem **PostgreSQL/TimescaleDB** (Docker) ile çalışır.
- PostgreSQL'de TimescaleDB varsa `candles` tablosu otomatik olarak **hypertable**'a çevrilir.

### Adım 3 — Veri toplama (`services/ingestion/`)
- `binance.py`:
  - REST ile geçmiş mumlar (1000'lik sayfalarla).
  - WebSocket ile canlı kline akışı (otomatik yeniden bağlanma).
  - API anahtarı gerektirmeyen resmi `data-api.binance.vision` aynası kullanılır.
- `simulated.py`: İnternet yokken veya test için sentetik piyasa verisi (Geometrik Brown Hareketi).
- `news.py`: CoinDesk, Cointelegraph ve Decrypt RSS'lerinden haber toplama, tekrar eleme ve **sembol etiketleme** (ör. "bitcoin" → `BTCUSDT`).

### Adım 4 — Özellikler (`services/features/indicators.py`)
- SMA, EMA, Wilder RSI, MACD.
- Modellere giren 8 ölçekten bağımsız özellik: log getiri, high-low aralığı, hacim değişimi, SMA oranı, EMA oranı, RSI, MACD histogramı, duygu.

### Adım 5 — Duygu analizi (`services/sentiment/`)
- `analyzer.py`: **RoBERTa** (`cardiffnlp/twitter-roberta-base-sentiment-latest`). Skor = P(pozitif) − P(negatif) ∈ [−1, 1]. Model yüklenemezse sözlük tabanlı yedek analizci devreye girer.
- `index.py`: **Zaman sönümlü duygu endeksi**. Yarılanma süresi 4 saattir. Sembolü doğrudan anan haberler tam, genel kripto haberleri yarım ağırlıkla sayılır.
- `worker.py`: `news.raw` → RoBERTa → `news.scored`.

### Adım 6 — Tahmin motoru (`services/forecasting/`)
- `base.py`: Mevcut `BaseForecastingStrategy` arayüzü korunarak genişletildi (`predict_series`, `save`, `load`, `make_signal`).
- `rule_based.py`: RSI + EMA kesişimi. Duygu çok negatifse alım engellenir.
- `nn_models.py`: LSTM, GRU ve **GCN-BiLSTM**.
- `torch_strategy.py`: Ortak eğitim/çıkarım:
  - Kronolojik bölme.
  - Ölçekleyici yalnızca eğitim verisiyle uydurulur (veri sızıntısı yok).
  - Early stopping ve checkpoint kaydı.
- `registry.py`: Plug & play kayıt defteri. Yeni model = yeni sınıf + bir satır.
- `evaluation.py` ve `train.py`: Makaledeki metrikler (RMSE, MAE, MAPE, R²) + yön doğruluğu. **Naive baseline** ("fiyat değişmez") ile karşılaştırma.

### Adım 7 — Paper trading (`services/paper_trading/`)
- `engine.py` **baştan yazıldı** ama eski `execute_market_order` / `get_portfolio_summary` imzaları korundu. Yeni özellikler:
  - Limit emir ve iptal (rezerve bakiye/miktar).
  - Pozisyon bazlı Stop-Loss / Take-Profit.
  - Ortalama maliyet (alış komisyonu dahil).
  - Gerçekleşen/gerçekleşmemiş PnL ve özsermaye eğrisi.
  - Durumu JSON'a kaydedip geri yükleme.
- `metrics.py`: Toplam getiri, Sharpe, maksimum düşüş, kazanma oranı, kâr faktörü.
- `risk.py`: Pozisyon büyüklüğü (özsermayenin %25'i), %2 SL / %4 TP, %25 drawdown'da yeni girişleri durduran devre kesici.
- `service.py`: Cüzdanların veritabanına kalıcı yazılması. **Her strateji kendi bot cüzdanıyla işlem yapar.**

### Adım 8 — Orkestratör (`services/orchestrator/core.py`)
Tüm parçaları birbirine bağlayan `TradingCore`:
- Her fiyat tick'inde limit emir ve SL/TP kontrolü yapar.
- Her mum kapanışında:
  1. 4 model tahmin üretir.
  2. Tahminler DB'ye yazılır.
  3. Botlar sinyale göre işlem yapar.
  4. Özsermaye kaydı alınır.
- Canlı tahmin doğruluğu takip edilir: her tahmin bir sonraki kapanışla karşılaştırılır.
- Checkpoint'i olmayan modeller açılışta arka planda **otomatik eğitilir**.

### Adım 9 — API (`services/api_gateway/`)
- FastAPI REST endpoint'leri (README'deki tablo).
- `/ws` WebSocket: `kline`, `prediction`, `trade`, `portfolios`, `news`, `sentiment` olaylarını canlı yayınlar.

### Adım 10 — Testler (`tests/`)
33 test yazıldı (test protokolü eklendikten sonra **41**: walk-forward sızıntı kontrolü, Brier seçimi, son test kilidi ve kurcalama tespiti, günlükte tek kayıt, on_time/late, sonuçlandırma, revizyon, append-only tetikleyiciler, SHA-256 doğrulama):
- **Motor:** PnL, komisyon, slipaj, limit, SL/TP, doğrulama, durum kaydı, risk.
- **Veri ve özellikler:** İndikatörler ve duygu hizalama.
- **Modeller:** 4 modelin eğit/tahmin/kaydet/yükle döngüsü ve GCN komşuluk matrisi.
- **Duygu ve akış:** RSS ayrıştırma, sözlük, duygu endeksi, iki bus türü.
- **Uçtan uca API:** Simüle piyasa ile.

### Adım 11 — Gerçek veriyle ilk deneme
Binance'ten 1500 mum (1m) ile 3 coin × 4 model eğitildi (~45 sn). Sonuç:

| BTCUSDT 1m | RMSE | R² |
| :--- | ---: | ---: |
| RSI + EMA | 36.90 | 0.9599 |
| LSTM | 35.83 | 0.9622 |
| GRU | 35.77 | 0.9623 |
| GCN-BiLSTM | **35.28** | **0.9633** |
| Naive ("fiyat değişmez") | 35.65 | 0.9626 |

**Yorum:** GCN-BiLSTM en düşük hatayı veriyor ama naive baseline'a çok yakın. 1 dakikalık fiyat hareketleri büyük ölçüde gürültüdür. Makale günlük veri kullandığı için **sunum karşılaştırması 1h veya 1d ile yapılmalı** (bkz. [Bölüm 6](#6-test-süreci)).

### Adım 12 — Canlı çalıştırma ve bulunan sorun
- Sunucu canlı Binance akışıyla açıldı. RoBERTa haberleri mantıklı puanladı (ör. "Bitcoin ETF outflow streak…" → −0.68).
- **Sorun:** 15 dakika boyunca hiçbir bot işlem açmadı.
  - Neden: Modellerin beklediği getiri ~%0.005, sabit sinyal eşiği ise %0.03'tü.
- **Çözüm:** Derin modeller için **adaptif eşik**. Her model, validasyon setindeki kendi tahminlerinin en güçlü %20'lik diliminde sinyal üretir (`VEK_SIGNAL_THRESHOLD_QUANTILE=0.8`).
- Sonrasında GRU ve GCN-BiLSTM botları işlem açtı, SL/TP'ler otomatik kuruldu.

### Adım 13 — Arayüz (`web/`)
Next.js 15 + Tailwind 4 + Lightweight Charts 5. İçerik:
- Mum grafiği, üstünde model tahmin çizgileri ve işlem okları.
- Duygu barometresi.
- Emir paneli (piyasa/limit, SL/TP).
- Portföy.
- Model karşılaştırma tablosu (canlı PnL + offline metrikler).
- Özsermaye eğrileri.
- Haber akışı ve işlem geçmişi.

### Adım 14 — Docker ve dokümantasyon
- Backend `Dockerfile`, `web/Dockerfile`.
- Compose: TimescaleDB, Redis, ingestion, sentiment, api, web.
- `.env.example`, başlatma script'leri, README ve bu doküman.

---

## 3. Alınan teknik kararlar ve nedenleri

| Karar | Neden |
| :--- | :--- |
| Docker'sız tek komut modu (SQLite + bellek içi bus) | Ekipte herkes Docker kullanmayabilir; demo her bilgisayarda çalışmalı |
| GCN saf PyTorch ile yazıldı, `torch-geometric` kaldırıldı | Pencere ~30 düğüm, yoğun matris yeterli ve hızlı; kurulumu zor bir bağımlılık azaldı |
| Hedef = log getiri, fiyat = close·e^r̂ | Fiyat seviyesini doğrudan tahmin etmek modelin "son fiyatı kopyalamasına" yol açar |
| Eğitimde duygu vekili: Crypto Fear & Greed endeksi | Geçmiş haber arşivi yok; canlıda RoBERTa haber skoru kullanılıyor |
| Her modele ayrı bot cüzdanı | Modelleri yalnızca RMSE ile değil, **canlı PnL** ile de kıyaslamak için |
| Adaptif sinyal eşiği | Sabit eşik kısa periyotta hiç işlem ürettirmedi (Adım 12) |
| X (Twitter) yerine RSS | X API ücretli; `NewsCollector` yeni kaynaklara açık |
| Kimlik doğrulama yok | Akademik demo kapsamı; yol haritasında |

---

## 4. Ekip üyeleri için kurulum

**Gerekenler:** Git, **Python 3.11** (3.13/3.14 değil), Node.js 20+. Docker opsiyonel.

```bash
git clone https://github.com/caanergulerr/VekTrade.git
cd VekTrade
```

### En kolay yol (Windows)
`scripts\baslat.bat` dosyasına çift tıklayın. İlk seferde sırasıyla şunları yapar:
1. `.venv` kurar ve Python paketlerini yükler (~5-10 dk, PyTorch büyük).
2. `npm install` çalıştırır.
3. API'yi ve arayüzü iki ayrı pencerede açar.
4. Tarayıcıda http://localhost:3000'i açar.

macOS/Linux: `./scripts/start.sh`

### Elle kurulum
```bash
py -3.11 -m venv .venv                 # macOS/Linux: python3.11 -m venv .venv
.venv\Scripts\activate                 # macOS/Linux: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
pytest                                 # 41 test geçmeli

python -m services.forecasting.train   # modelleri eğit (~1 dk) + rapor
uvicorn services.api_gateway.main:app --port 8000

cd web && npm install && npm run dev   # ayrı terminalde → http://localhost:3000
```

Notlar:
- `checkpoints/`, `reports/`, `vektrade.db` git'e **gönderilmez**; herkes kendi bilgisayarında üretir. `train` komutunu çalıştırmasanız da backend açılışta eksik modelleri kendisi eğitir.
- İlk açılışta RoBERTa modeli (~500 MB) HuggingFace'ten bir kez indirilir.
- İnternet yoksa: `.env` içine `VEK_MARKET_SOURCE=simulated` yazın.

---

## 5. Sistem kapatılınca ne olur? Sürekli çalıştırma

### Kapatınca ne durur, ne kalır?

| | Kapatınca |
| :--- | :--- |
| Binance akışı, haber toplama, tahminler, **bot işlemleri** | **Durur.** Sistem kapalıyken hiçbir işlem yapılmaz |
| Cüzdan bakiyeleri ve tamamlanmış işlemler | **Kalır** (`vektrade.db` içindeki `wallets.state`) |
| **Bitmemiş işlemler** (satılmamış alımlar, SL/TP, bekleyen emirler) | **Açılışta iptal edilir:** alım hiç yapılmamış sayılır, para iade edilir, işlem geçmişinden silinir |
| İşlem geçmişi, tahmin geçmişi, haberler, özsermaye kayıtları | **Kalır** |
| Eğitilmiş modeller | **Kalır** (`checkpoints/`) |

Tekrar açtığınızda sistem kaldığı yerden devam eder:
- Son 500 mum yeniden indirilir.
- Cüzdanlar ve modeller yüklenir.
- Kapalı geçen sürede işlem yapılmamış olur. Özsermaye grafiğinde bu süre bir boşluk olarak görünür.
- **Bitmemiş işlemler iptal edilir** (`VEK_VOID_OPEN_POSITIONS_ON_START=all`, seçenekler `all | bots | none`). Sistem kapalıyken fiyat takip edilemediği için, açık kalan bir pozisyon açılışta aradaki fiyat sıçramasıyla gecikmiş bir stop-loss'a takılıp sahte bir zarar yazardı. (Bunu 2 haftalık kapalı kalmadan sonra botlarda -%10'luk zararla yaşadık.)

Sıfırdan başlamak için: arayüzde "Sıfırla" butonu ya da `vektrade.db` dosyasını silmek.

### Sürekli (7/24) çalıştırma seçenekleri

Canlı karşılaştırmanın anlamlı olması için sistemin **günlerce kesintisiz** çalışması gerekir:

1. **Bir bilgisayarı açık bırakmak** (en basit)
   - `scripts\baslat.bat` ile başlatıp pencereleri açık bırakın.
   - Windows'ta uyku modunu kapatın: *Ayarlar → Sistem → Güç → Uyku: Hiçbir zaman*.
2. **Sunucu / VPS üzerinde Docker Compose** (önerilen)
   - Okulun bir sunucusu, eski bir PC veya ucuz bir VPS (2 vCPU / 4 GB RAM yeterli) kullanılabilir.
   - Kurulum:
     ```bash
     cp .env.example .env && docker compose up -d --build
     ```
   - `restart: unless-stopped` sayesinde sunucu yeniden başlasa da servisler kendiliğinden ayağa kalkar.
   - Ekip arayüze `http://SUNUCU_IP:3000` ile erişir. Bunun için `.env` içinde `PUBLIC_API_URL=http://SUNUCU_IP:8000` ve `VEK_CORS_ORIGINS=["http://SUNUCU_IP:3000"]` ayarlanmalı.
   - ⚠️ Kimlik doğrulama olmadığından portları herkese açık internete açmayın. VPN veya en azından güvenlik duvarında IP kısıtlaması kullanın.
3. **Ortak test sunucusu tek olmalı.** Herkes kendi bilgisayarında ayrı çalıştırırsa her birinin ayrı veritabanı ve ayrı sonuçları olur. Resmi canlı test **tek bir makinede** yapılmalı.

---

## 6. Test süreci

Test dört katmanda yapılır.

### 6.1 Otomatik testler (her değişiklikte)
```bash
pytest
```
- PR açmadan önce **hepsi geçmeli**.
- Yeni özellik eklendiğinde `tests/` altına testi de eklenmeli.
- Uçtan uca API testi simüle piyasa kullandığı için internet gerektirmez.

### 6.2 Offline model karşılaştırması: walk-forward + kilitli son test
Ekip arkadaşımızın **finans.** projesindeki test yöntemi VekTrade'e uyarlandı (`services/forecasting/protocol.py`):

| Kural | VekTrade uygulaması |
| :--- | :--- |
| Son test ayrı ve kapalı | Verinin son %20'si (`--holdout-ratio`) **son test**tir. Model seçimi ve eğitim bu etiketleri görmez. |
| İlerleyen doğrulama | Geliştirme döneminin son **3 bloğu** (`--folds`, varsayılan blok = geliştirme verisinin %10'u) **expanding walk-forward** ile doğrulanır. Her pencerede model sıfırdan eğitilir. |
| Boşluk (gap) | Eğitim ile doğrulama arasında **1 mum** (`--gap`) boşluk bırakılır. Hedefi doğrulamaya taşan eğitim etiketi dışlanır (`check_no_leakage`). |
| Seçim ölçütü | 3 pencerenin **ortalama Brier skoru** (yön olasılığı hatası, düşük iyi). *Tarihsel yükseliş oranı* referansı da yarışır; kazanırsa bu da geçerli bir sonuçtur. Hiperparametre araması yapılmaz. |
| Olasılık ve bant | r̂ ve σ'dan **P(yükseliş) = Φ(r̂/σ)** ve **%80 bant** `close·e^(r̂ ± 1.28σ)` hesaplanır. σ derin modellerde validasyon artıklarının std'si, kural tabanlıda geçmiş getiri std'sidir. |
| Metrikler | RMSE, MAE, MAPE, R², yön doğruluğu, **Brier**, **bant kapsaması**. Her zaman **naive / tarihsel oran** referansıyla birlikte raporlanır. |
| Son test bir kez | `--final-test` son testi açar. Sonuç `reports/final_test_locks.json`'a SHA-256 mühürlü yazılır. Aynı **sürüm** (protokol + kod özeti + ayarlar) için tekrar çalıştırılırsa yeniden hesaplanmaz, kilitli sonuç gösterilir. Yeni deneme = yeni kod/ayar sürümü. |
| Canlıda kullanılan model | Checkpoint yalnızca **geliştirme dönemiyle** eğitilir. Son test etiketleri canlı modele de girmez. |

> Kod özeti hesaplanırken satır sonları LF'e normalize edilir. Böylece Windows'taki git `autocrlf` dönüşümü özeti bozmaz (finans. projesinde karşılaştığımız sorun).

```bash
python -m services.forecasting.train                 # walk-forward + seçim, son test KAPALI
python -m services.forecasting.train --final-test    # son testi aç (sürüm başına bir kez!)
```

**Ne zaman `--final-test`?** Ekip modelleri ve ayarları walk-forward sonuçlarına bakarak dondurduktan sonra, **sunumdan önce bir kez**. Son teste bakıp ayar değiştirip tekrar açmak "test setine bakmak" demektir; protokol bunu engeller.

Sunum için önerilen ayarlar:
```bash
# Saatlik: ~7 ay veri
python -m services.forecasting.train --interval 1h --candles 5000
# Günlük: makaledeki ölçeğe en yakın
python -m services.forecasting.train --interval 1d --candles 1500 --window 30
```
- Çıktı tabloyu terminalde gösterir. Sonuçlar `reports/latest.json` (arayüzdeki tablo; "WF RMSE" = walk-forward ortalaması) ve `reports/latest_protocol.json` (sürüm, seçim, son test durumu) dosyalarına yazılır.
- Her rapor `reports/comparison_<interval>_<zaman>.json` olarak saklanır. Sunumda bu dosyalardaki RMSE / MAE / R² / yön doğruluğu kullanılır.
- **Mutlaka naive baseline satırıyla birlikte raporlayın.** R² = 0.96 tek başına anlamsızdır; asıl soru "modelin hatası naive'den düşük mü?" sorusudur.
- Sonuçlar rastgele tohuma (`seed=42`) bağlıdır. Daha sağlam bir sonuç için farklı tohumlarla tekrarlayıp ortalama alınabilir.

### 6.3 Canlı test (forward test / paper trading)
Asıl "canlı borsa simülasyonu" testi budur. Önerilen protokol:

1. **Ayarlar** (`.env`). Her deneme ayrı veritabanında yapılmalı ki sonuçlar karışmasın:
   ```
   VEK_INTERVAL=1h
   VEK_DATABASE_URL=sqlite+aiosqlite:///./vektrade_1h.db
   ```
2. **Modelleri aynı interval ile eğitin:**
   ```bash
   python -m services.forecasting.train --interval 1h --candles 5000
   ```
3. **Sistemi en az 1-2 hafta kesintisiz çalıştırın** ([Bölüm 5](#sürekli-724-çalıştırma-seçenekleri)). 1h ile günde 24 tahmin ve model başına 3 coin üretilir; iki haftada ~1000 tahmin anlamlı bir örneklemdir.
4. **Tahminler otomatik olarak değişmez günlüğe yazılır** (bkz. 6.3.1). Elle kayıt gerekmez. Günlük dışa aktarım için:
   ```bash
   curl http://localhost:8000/api/journal.csv?limit=100000 > gunluk_2026-12-03.csv
   curl http://localhost:8000/api/strategies > portfoy_2026-12-03.json
   ```
   Toplanacak metrikler: getiri %, Sharpe, max drawdown, kazanma oranı, işlem sayısı, ayrıca günlükten **zamanında kayıtların** Brier, yön, MAE ve bant kapsaması.
5. **Deneme süresince kodu ve ayarları değiştirmeyin.** Değiştirirseniz yeni bir veritabanı dosyasıyla yeni deneme başlatın.
6. **Karşılaştırma ölçütü:** Al-ve-tut getirisi de not edilmeli (dönem başı ve sonu fiyat). Bir model ancak al-ve-tut'tan ve komisyon sonrası pozitif sonuç verirse "başarılı" sayılabilir.

#### 6.3.1 Değişmez tahmin günlüğü (`services/journal/ledger.py`)
finans. projesindeki *forecast ledger* protokolünün canlı mumlara uyarlamasıdır:

1. Her mum kapanışında her model, bir sonraki mum için tahminini **bir kez** kaydeder: `forecast_journal` tablosu, (strateji, sembol, aralık, hedef mum) başına tek satır. Tekrar çalıştırma önceki kaydı değiştirmez.
2. Kayıt, hedef mumun ilk **¼'ünde** (`VEK_JOURNAL_ON_TIME_FRACTION`, en fazla 30 dk) yapılmışsa `on_time`, sonra yapılmışsa `late` olur. Geç kayda eski zaman atanmaz. Hedef mum kapandıktan sonra kayıt yapılmaz.
3. Her kayıtta şunlar saklanır: gerçek kayıt zamanı, veri kesimi, referans fiyat, nokta tahmin, %80 bant, P(yükseliş), tarihsel oran referansı, sinyal, duygu skoru ve **model / kod / veri SHA-256 özetleri**.
4. Kayıt kimliği, kanonik JSON'un SHA-256 özetidir ve okumada yeniden doğrulanır. Bozuk kayıt `integrity_errors` olarak raporlanır ve skora girmez.
5. Tahmin, sonuç ve revizyon tabloları SQLite/PostgreSQL **tetikleyicileriyle** UPDATE/DELETE'e kapalıdır (append-only).
6. Yalnızca **kapanmış** hedef mum sonuçlandırılır. Borsa sonradan farklı kapanış bildirirse ilk sonuç korunur, `journal_revisions`'a uyarı eklenir ve kayıt toplu skordan çıkarılır.
7. Metrikler **zamanında / geç ayrı** hesaplanır: MAE, RMSE, MAPE, yön, Brier, bant kapsaması. Bunlar *değişimsiz fiyat* (naive MAE) ve *tarihsel oran* (referans Brier) ile karşılaştırılır.
8. Arayüzdeki **"Değişmez Tahmin Günlüğü"** paneli, `/api/journal` (salt okunur) ve `/api/journal.csv` bunları gösterir.

> Sınır: Bu, uygulama içi eklemeli kayıt disiplinidir. Veritabanı dosyasına doğrudan erişen birine karşı harici bir noter veya zaman damgası değildir.

### 6.4 Arayüz kontrol listesi (manuel)
- [ ] Üst barda 3 coin fiyatı canlı değişiyor, "Bağlı" yeşil
- [ ] Grafikte mumlar canlı güncelleniyor; model kartına tıklayınca tahmin çizgisi çıkıyor
- [ ] Piyasa alım → portföyde pozisyon, grafikte yeşil ok, işlem geçmişinde satır
- [ ] SL/TP girilmiş alım → pozisyon kartında SL/TP görünüyor
- [ ] Limit emir → "Açık emirler"de görünüyor, iptal edilebiliyor
- [ ] Bakiyeden fazla alım → kırmızı hata mesajı
- [ ] "Sıfırla" → bakiye 10.000'e dönüyor
- [ ] Yeni haber geldiğinde haber akışına ekleniyor ve duygu barometresi güncelleniyor
- [ ] Backend kapatılıp açıldığında bakiye ve pozisyonlar korunuyor
- [ ] Üç sekme (Canlı İşlem / Model Yarışı / Tahmin İsabeti) arasında geçiş çalışıyor
- [ ] Grafikte aynı anda en fazla 2 tahmin çizgisi var; 3.'sü seçilince en eskisi kapanıyor
- [ ] Portföyde seçilen hesap işlem geçmişinde de görünüyor; "tüm botlar" kutusu bot işlemlerini birleştiriyor
- [ ] Tahmin İsabeti'nde "Geçmiş Veride Sınav" ve "Canlı Tahmin Karnesi" görünüyor; karnede yalnızca sonuçlanmış tahminler listeleniyor

---

## 7. Ekip Git akışı

- `main` dalı her zaman çalışır durumda tutulur.
- Her iş için ayrı dal açın: `feature/twitter-kaynagi`, `fix/limit-emir` gibi.
- İşi bitirince Pull Request açın:
  - `pytest` geçmiş olmalı.
  - En az bir ekip üyesi incelemeli.
- Commit mesajları kısa ve açıklayıcı olmalı: `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`.
- **Asla commit etmeyin:** `.env`, `*.db`, `checkpoints/`, `node_modules/`. Bunlar `.gitignore`'da zaten var.

Önerilen görev paylaşımı (README'deki rollere göre):

| Üye | Sahip olduğu modüller | Sıradaki iş önerileri |
| :--- | :--- | :--- |
| Veri & Altyapı | `ingestion/`, `core/bus.py`, `db/`, Docker | Test sunucusunu kurmak, X/Reddit kaynağı, Alembic migration'ları |
| Yapay Zeka | `sentiment/`, `features/`, `forecasting/` | 1h/1d deneyleri, hiperparametre taraması, çoklu tohum ortalaması, sunum tabloları |
| Trading & Arayüz | `paper_trading/`, `orchestrator/`, `api_gateway/`, `web/` | Kimlik doğrulama, mobil görünüm, rapor/sunum sayfası |

---

## 8. Bilinen sınırlamalar ve sonraki adımlar

- **Docker Compose ile tam dağıtık mod henüz uçtan uca denenmedi** (geliştirme bilgisayarında Docker Desktop kapalıydı). Redis Streams bus'ı fakeredis ile test edildi, ancak PostgreSQL/TimescaleDB yolu ilk kez sunucuda çalıştırılırken kontrol edilmeli.
- Kimlik doğrulama yok; hesaplar sadece isimle açılıyor.
- Eğitimdeki duygu özelliği (Fear & Greed) ile canlıdaki (RoBERTa haber endeksi) farklı kaynaklardan geliyor. Uzun vadede canlıda toplanan haber skorları biriktikçe modeller bu veriyle yeniden eğitilmeli.
- Veritabanı şeması `create_all` ile oluşturuluyor. Şema değişirse eski `.db` dosyasını silmek gerekir; kalıcı kullanım için Alembic migration eklenmeli.
- Spot (long-only) simülasyon: açığa satış ve kaldıraç yok.
