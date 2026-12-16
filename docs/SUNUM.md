# VekTrade — Yazılım Tasarımı ve Mimarisi Sunumu

> Fırat Üniversitesi Yazılım Mühendisliği · Sunum metni ve konuşma notları

---

## 1. Proje tek cümlede

VekTrade, Binance'ten canlı kripto verisi ve haberleri toplayıp duygu analizi yapan, birden fazla tahmin modelini aynı anda çalıştıran ve her modelin kendi sanal cüzdanıyla işlem yapmasını sağlayan bir **canlı borsa simülasyonu ve model karşılaştırma platformudur**. Çıkış noktası hocalarımızın EAAI 2026 makalesindeki **RoBERTa + GCN-BiLSTM** hibrit yaklaşımıdır.

---

## 2. Tahmin algoritmaları

Sistemde **4 tahmin modeli** ve **2 referans (baseline)** vardır. Ayrıca tahmine girdi üreten **2 duygu analizcisi** bulunur.

### 2.1 İşlem yapan 4 model

| # | Model | Kaba tanım | Özgünlük |
|---|---|---|---|
| 1 | **GCN-BiLSTM (Hibrit)** | Son 30 mumun her biri grafta bir düğümdür. Kenarlar iki kaynaktan gelir: zamanca yakınlık (±2 mum) ve özellik benzerliği (kosinüs > 0.5). İki katmanlı grafik evrişimi mumlar arası ilişkiyi, BiLSTM zaman sırasını öğrenir; dikkat (attention) katmanı önemli anları ağırlıklandırır. | **Fikir makaleden.** Graf kurgusu, katman yapısı ve kodlama bizim uyarlamamız. |
| 2 | **LSTM** | 2 katmanlı klasik LSTM. Aynı 8 özellikten bir sonraki mumun log getirisini tahmin eder. | Standart model, karşılaştırma için. |
| 3 | **GRU** | LSTM'in daha hafif kapılı versiyonu. | Standart model, karşılaştırma için. |
| 4 | **RSI + EMA (Kural tabanlı)** | EMA12/26 kesişimi ve RSI filtresiyle sinyal üretir. Haber duygusu −0.4'ün altındaysa alımı engeller ("duygu kapısı"). | **Bizim tasarımımız.** Eğitim gerektirmeyen referans. |

**Ortak girdiler (8 özellik, 30 mumluk pencere):** log getiri, high-low aralığı, hacim değişimi, SMA20 oranı, EMA12/26 oranı, RSI, MACD histogramı, duygu skoru.

### 2.2 Referanslar (işlem yapmaz, ölçüt verir)

- **Naive (persistence):** "Fiyat değişmez." Fiyat hatası için alt sınır.
- **Tarihsel oran:** "Geçmişte yükselme oranı neyse olasılık odur." Yön olasılığı (Brier) için alt sınır.

### 2.3 Duygu analizi (tahmine girdi)

- **RoBERTa** (`cardiffnlp/twitter-roberta-base-sentiment-latest`): haber başlıklarına −1 ile +1 arasında skor verir.
- **Sözlük tabanlı yedek:** model yüklenemezse devreye girer.

### 2.4 Bize özgü katkılar

1. **Ortak model iskeleti:** üç derin model aynı eğitim hattını kullanır. Ölçekleyici yalnızca eğitim verisiyle kurulur (sızıntı yok), erken durdurma vardır, hedef log getiridir.
2. **Adaptif sinyal eşiği:** sabit eşik yerine validasyondaki |tahmin| dağılımının %80'lik dilimi kullanılır; model yalnızca kendi en güçlü tahminlerinde işlem açar. (Sabit eşikle botların hiç işlem açmadığını bulup düzelttik.)
3. **Olasılık katmanı:** her nokta tahmini P(yükseliş) = Φ(r̂/σ) ile olasılığa ve %80 güven bandına çevrilir.
4. **Duygu entegrasyonu:**
   - Canlıda RoBERTa haber endeksi kullanılır; eski haberin etkisi zamanla azalır (yarı ömür 4 saat).
   - Eğitimde geçmiş haber arşivi olmadığı için Fear & Greed endeksi vekil olarak kullanılır.
5. **Test protokolü** (bölüm 4): ekip arkadaşımızın *finans.* projesinden uyarlanmıştır.

> **Dürüst sonuç:** 1 dakikalık veride hiçbir model basit referansı anlamlı biçimde geçemiyor. BTC walk-forward Brier skorları: GRU 0.2518, referans 0.2503. Bu, kısa vadeli fiyatın büyük ölçüde gürültü olmasıyla uyumlu. Makale günlük veriyle çalıştığı için asıl karşılaştırma `1h` / `1d` ile yapılmalıdır.

---

## 3. Mimari

### 3.1 Katmanlar ve veri akışı

```
Binance WS/REST ─┐
RSS haberleri ───┼─► Event Bus (bellek içi | Redis Streams)
                 │        │
                 │        ├─► Duygu servisi (RoBERTa) ─► news.scored
                 │        └─► TradingCore (orkestratör)
                 │               ├─ MarketState (mumlar)
                 │               ├─ 4 strateji ─► tahmin ─► Değişmez Tahmin Günlüğü
                 │               └─ Bot sinyali ─► RiskManager ─► Paper Trading motoru
                 ▼
          PostgreSQL/TimescaleDB veya SQLite
                 ▼
          FastAPI (REST + WebSocket) ─► Next.js arayüz (3 sekme)
```

- **Tek süreç modu (geliştirme):** bellek içi event bus ve SQLite.
- **Dağıtık mod (Docker Compose):** Redis Streams, TimescaleDB, ayrı ingestion ve sentiment servisleri. Kod aynı kalır, yalnızca ayar (`VEK_REDIS_URL`) değişir.
- **Not:** Docker / PostgreSQL yolu kurulu ama henüz denenmedi.

### 3.2 Kullanılan tasarım desenleri

| Desen | Nerede | Ne kazandırdı |
|---|---|---|
| **Strategy** | `services/forecasting/base.py` → `BaseForecastingStrategy` (`train`, `predict`, `save`, `load`, `uncertainty`) | 4 model aynı arayüzle değiştirilebilir. Orkestratör hangi modelin çalıştığını bilmez. |
| **Template Method** | `services/forecasting/torch_strategy.py`: `train()` iskeleti sabit, alt sınıflar yalnızca `build_model()` yazar | LSTM, GRU ve GCN-BiLSTM toplam ~15 satır. Eğitim hattı tek yerde. |
| **Registry + Factory** | `forecasting/registry.py` → `create_strategy()`, `sentiment/analyzer.py` → `create_analyzer()`, `core/bus.py` → `create_bus()` | Yeni model = sınıf + registry'ye 1 satır (Open/Closed ilkesi). |
| **Publish/Subscribe (Event Bus)** | `services/core/bus.py`: soyut `EventBus` + `InMemoryBus` + `RedisStreamBus` | Servisler birbirini tanımaz. Aynı kod tek süreçte ve dağıtıkta çalışır. |
| **Observer** | `services/api_gateway/ws.py` → `WebSocketHub`; TradingCore'un `broadcast` geri çağrısı | Mum, tahmin ve işlem olayları anında tüm tarayıcılara gider. |
| **Facade / Mediator** | `services/orchestrator/core.py` → `TradingCore` | Piyasa, duygu, strateji, risk ve trading bileşenlerini tek noktada koordine eder; API yalnızca bununla konuşur. |
| **Adapter** | `TransformerSentiment` / `LexiconSentiment`, `BinanceKlineStream` / `SimulatedKlineStream` | Dış kaynak farklılıkları ortak arayüzün arkasında. İnternet yokken simüle piyasa kullanılabilir. |
| **Null Object / Fallback** | `_noop_broadcast`, model yüklenemezse sözlük analizcisi | `if None` kontrolleri yok, sistem çökmez. |
| **Memento** | `PaperTradingEngine.to_state()` / `from_state()` → `Wallet.state` JSON | Sunucu kapanıp açılınca cüzdanlar kaldığı yerden devam eder. |
| **Dependency Injection** | `create_app(settings)`, `TradingCore(settings, bus, db, broadcast)` | Testlerde simüle piyasa ve geçici DB enjekte edilir; 41 test internetsiz çalışır. |
| **Singleton (önbellekli)** | `services/core/config.py` → `get_settings()` (`lru_cache`) | Tüm servisler tek ayar nesnesini paylaşır (`VEK_` ortam değişkenleri). |
| **Repository** | `services/db/session.py` → `Database` (`upsert_candles`, `recent_news`, …) | SQL ayrıntısı tek yerde; SQLite ile PostgreSQL farkı (upsert sözdizimi) gizli. |
| **Append-only Ledger** | `services/journal/ledger.py` + DB tetikleyicileri | Tahmin kayıtları değiştirilemez; sonuçlar denetlenebilir. |

### 3.3 SOLID'den örnekler

- **S (tek sorumluluk):** risk kuralları `RiskManager`'da, emir eşleme `PaperTradingEngine`'de, hesap kalıcılığı `TradingService`'te.
- **O (açık-kapalı):** yeni model eklemek mevcut kodu değiştirmez.
- **D (bağımlılığın tersine çevrilmesi):** orkestratör somut Redis'e değil, soyut `EventBus`'a bağlıdır.

---

## 4. Test ve doğrulama

1. **41 otomatik test** (`pytest`):
   - trading motoru (komisyon, slipaj, SL/TP, limit emir);
   - 4 modelin eğit / tahmin / kaydet / yükle döngüsü;
   - uçtan uca API;
   - test protokolünün kendisi.
2. **Offline protokol** (`python -m services.forecasting.train`):
   - verinin son %20'si kilitli son test olarak ayrılır;
   - geliştirme döneminde 3 ilerleyen walk-forward penceresi, aralarında 1 mum boşluk ve sızıntı kontrolü vardır;
   - model seçimi ortalama Brier skoruyla yapılır;
   - son test (`--final-test`) sürüm başına yalnızca bir kez açılır ve SHA-256 ile mühürlenir.
3. **Canlı tahmin günlüğü:**
   - her tahmin bir kez kaydedilir; zamanında / geç ayrımı yapılır;
   - UPDATE/DELETE veritabanı tetikleyicileriyle engellidir;
   - hedef mum kapanınca otomatik puanlanır; naive ve tarihsel oran referanslarıyla karşılaştırılır.

---

## 5. Arayüz (sadeleştirilmiş hali)

Arayüz teknik terim içermeyecek şekilde sadeleştirildi ve sunumdaki konulara karşılık gelen **3 sekmeye** ayrıldı:

| Sekme | İçerik | Sunumda anlatılacak |
|---|---|---|
| **Canlı İşlem** | Fiyat grafiği (en fazla 2 tahmin çizgisi), modellerin önerisi (AL / SAT / BEKLE), haberlerin havası (olumlu / olumsuz), al-sat paneli, portföy, işlem geçmişi, haberler | Veri akışı, duygu analizi, sanal işlem |
| **Model Yarışı** | "Hangi model daha çok kazandı?" sıralaması (kazanç, kâr/zarar, en büyük düşüş, işlem sayısı), hesap değeri grafiği | Strategy deseni: aynı arayüzde 4 model yarışıyor |
| **Tahmin İsabeti** | Geçmiş veride sınav ve canlı tahmin karnesi: yönü doğru bilme, ortalama fark ($), "basit tahminden iyi mi?" | Test protokolü ve dürüst değerlendirme |

Yapılan sadeleştirmeler:
- **Terimler sade Türkçe oldu:**
  - PnL → "Kâr / Zarar"; Stop-Loss / Take-Profit → "Zarar kes / Kâr al";
  - BUY / SELL / HOLD → "AL / SAT / BEKLE"; duygu skoru → "Olumlu / Olumsuz";
  - Brier, RMSE, bant gibi metrikler arka planda hesaplanıyor; ekranda "yönü doğru bilme", "ortalama fark" ve "basit tahminden iyi mi?" görünüyor.
- **Al-sat paneli:** limit emir ve zarar kes / kâr al "Gelişmiş" bölümünde gizli. Masraf ayrıntısı tooltip'te.
- **Model yarışı tablosu 12 sütundan 5'e indi.** Yanıltıcı görünen Sharpe kaldırıldı (backend'de hâlâ hesaplanıyor).
- **Tekrarlayan metrikler kaldırıldı:** bellek içi "canlı doğruluk" sayacı (`LiveAccuracy`), kalıcı tahmin günlüğüyle aynı işi yaptığı için backend'den de silindi.
- **Tek hesap seçimi:** portföy ve işlem geçmişi aynı hesabı gösterir; "tüm botlar" bir onay kutusu.
- **Haber akışı** ilk 5 haberi gösterir. **Karnedeki son tahminler** açılır bölümde ve yalnızca sonucu belli olanları içerir.
- **Eski tahminler otomatik temizlenir:** grafik tahminleri son 500 mumla sınırlı. Kilitli tahmin günlüğüne dokunulmaz.

---

## 6. Olası sorular ve kısa cevaplar

- **"Modeliniz makaledeki sonucu tekrarlıyor mu?"** — 1 dakikalık veride hayır; tüm modeller referansa çok yakın. Protokolümüz bunu dürüstçe gösterecek şekilde tasarlandı. Makale ölçeği için `--interval 1d` ile tekrar eğitilebilir.
- **"Sharpe oranını neden göstermiyorsunuz?"** — Backend'de hesaplanıyor (`/api/strategies`). 1 dakikalık getirilerden yıllıklandırıldığı için (yılda ~525.600 periyot) küçük kayıplar bile −60 gibi yanıltıcı değerlere dönüşüyor. Bu yüzden arayüzde "en büyük düşüş"ü tercih ettik.
- **"Yeni bir model eklemek ne kadar sürer?"** — `BaseForecastingStrategy`'den türeyen bir sınıf (derin modelse yalnızca `build_model()`) ve `registry.py`'ye bir satır. API, botlar, günlük ve arayüz otomatik olarak yeni modeli içerir.
- **"Test setine bakıp ayar değiştirmediğinizi nasıl biliyoruz?"** — Son test sürüm başına bir kez açılır. Sonuç, kod ve ayar özetleriyle birlikte `reports/final_test_locks.json`'a mühürlenir ve bu dosya git'te paylaşılır.
