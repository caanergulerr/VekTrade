# VekTrade 📈🚀
### Modüler ve Ölçeklenebilir Finansal Veri Analiz ve Canlı Borsa Simülasyon Mimarisi

VekTrade; borsa ve kripto piyasalarından gelen canlı veri akışlarını (fiyat, işlem hacmi, sosyal medya ve haber verileri) eş zamanlı işleyen, makine öğrenmesi/derin öğrenme tabanlı tahmin modellerini modüler bir yapıda çalıştıran ve sanal bakiye üzerinden canlı alım-satım simülasyonu (Paper Trading) yapabilen esnek ve ölçeklenebilir bir fintech yazılım mimarisidir.

Bu proje; Fırat Üniversitesi Teknoloji Fakültesi Yazılım Mühendisliği Bölümü bünyesinde hazırlanan *"A new hybrid approach combining transformer-based language models and graph neural networks for cryptocurrency forecasting"* (EAAI, 2026) çalışmasında önerilen **RoBERTa + GCN-BiLSTM** modelini referans tahmin motoru olarak benimser ve bunu canlı bir borsa simülasyon ekosistemine dönüştürür.

---

## 🎯 Projenin Temel Amaçları
1. **Canlı ve Eş Zamanlı Veri Akışı:** Binance WebSocket API ile anlık kline/ticker verilerini ve haber/sosyal medya akışlarını milisaniyeler seviyesinde kuyruğa almak.
2. **Doğal Dil İşleme & Duygu Analizi:** Finansal haber ve sosyal medya metinlerini Transformer (RoBERTa / FinBERT) tabanlı duygu analiziyle skorlayarak piyasa duygu endeksi üretmek.
3. **Modüler Tahmin Motoru (Strategy Pattern):** Farklı tahmin modellerini (GCN-BiLSTM, LSTM, GRU, Kural Tabanlı Stratejiler) sisteme kolayca takılıp çıkarılabilir (plug & play) bir arayüzle sunmak.
4. **Gerçekçi Paper Trading Motoru:** Kullanıcılara sanal bakiye vererek, gerçek piyasa koşullarındaki komisyon oranları ve slipaj (slippage) maliyetlerini simüle ederek canlı işlem yaptırmak.
5. **İzlenebilirlik & Dashboard:** Canlı fiyatlar, model tahminleri, duygu göstergeleri ve portföy PnL (Kâr/Zarar) metriklerini modern bir arayüzde gerçek zamanlı görselleştirmek.

---

## 🏛️ Mimari Yapı

```
                               ┌────────────────────────────────────────┐
                               │       Canlı Veri Kaynakları           │
                               │  - Binance WebSocket (OHLCV/Ticker)    │
                               │  - X (Twitter) & DuckDuckGo / RSS News │
                               └──────────────────┬─────────────────────┘
                                                  │
                                                  ▼
                               ┌────────────────────────────────────────┐
                               │  1. Ingestion Layer & Event Bus       │
                               │     (Redis Streams / Message Queue)    │
                               └──────────────────┬─────────────────────┘
                                                  │
                                                  ▼
                               ┌────────────────────────────────────────┐
                               │  2. Feature Engineering & Sentiment    │
                               │     - SMA, EMA, RSI Hesaplama          │
                               │     - RoBERTa Duygu Skorlama Worker    │
                               └──────────────────┬─────────────────────┘
                                                  │
                                                  ▼
                               ┌────────────────────────────────────────┐
                               │  3. Forecasting Engine (Modüler Motor) │
                               │     - Strategy Interface               │
                               │     - GCN + BiLSTM Hibrit Modeli       │
                               │     - Klasik Baseline Modeller         │
                               └──────────────────┬─────────────────────┘
                                                  │
                                                  ▼
                               ┌────────────────────────────────────────┐
                               │  4. Paper Trading & Execution Engine   │
                               │     - Sanal Cüzdan & Emir Defteri      │
                               │     - Slippage, Fee & PnL Takibi       │
                               │     - Risk Yönetimi (SL / TP)          │
                               └──────────────────┬─────────────────────┘
                                                  │
                                                  ▼
                               ┌────────────────────────────────────────┐
                               │  5. API Gateway & Frontend Dashboard   │
                               │     - FastAPI (REST & WebSockets)      │
                               │     - Modern Web Terminal & SPA UI     │
                               └────────────────────────────────────────┘
```

---

## 👥 3 Kişilik Ekip Görev Dağılımı

| Rol | Sorumlu | Ana Görev Alanları | Kullanacağı Teknolojiler |
| :--- | :--- | :--- | :--- |
| **Geliştirici 1: Veri Akışı & Altyapı Mühendisi (Data & Infrastructure)** | Üye 1 | • Binance WebSocket kline/ticker veri hattı<br>• Sosyal medya & RSS haber toplayıcı scraper/streamer<br>• Redis Streams / kuyruk yönetimi<br>• PostgreSQL/TimescaleDB veri saklama ve Docker yapılandırması | Python, WebSockets, Redis, PostgreSQL, Docker |
| **Geliştirici 2: Yapay Zeka & Tahmin Motoru Uzmanı (AI & Strategy Lead)** | Üye 2 | • Makaledeki RoBERTa duygu analizi pipeline'ı<br>• GCN-BiLSTM hibrit modelinin entegrasyonu ve eğitimi<br>• Teknik indikatör modülü (SMA, EMA, RSI)<br>• Modüler tahmin motoru arayüzü (`BaseStrategy`) ve baseline modeller | PyTorch, PyTorch Geometric, HuggingFace Transformers, Pandas, NumPy |
| **Geliştirici 3: Borsa Simülasyonu & Arayüz Mühendisi (Trading & Full-Stack)** | Üye 3 | • Paper Trading motoru (Emir eşleme, sanal cüzdan, bakiye yönetimi)<br>• Komisyon, slippage ve risk yönetimi (SL/TP, Sharpe, Drawdown)<br>• FastAPI REST & WebSocket endpoint'leri<br>• Terminal dashboard arayüzü | FastAPI, JavaScript SPA, TailwindCSS, Lightweight Charts |

---

## 🗺️ Proje Yol Haritası (4 Faz - 8 Hafta)

### 📌 Faz 1: Altyapı, Veri Toplama ve Temel Arayüz (Hafta 1 - 2)
- [x] Git reposu ve ortak kodlama standartlarının belirlenmesi.
- [x] Temel FastAPI iskeletinin, SQLite ve REST uç noktalarının kurulması.
- [x] Canlı ve dinamik web terminali (Kripto, Döviz, Madenler, Portföy takibi, Arama).
- [ ] Docker compose ile PostgreSQL ve Redis ortamlarının ayağa kaldırılması.
- [ ] Binance WebSocket fiyat toplayıcı servisin yazılması.

### 📌 Faz 2: Duygu Analizi ve Kağıt Borsa (Paper Trading) Motoru (Hafta 3 - 4)
- [ ] Haber / sosyal medya verisi için scraper/API entegrasyonu.
- [ ] Pretrained RoBERTa modeliyle anlık metin duygu skorlama hattının (worker) kurulması.
- [x] Paper Trading Motoru iskeleti: Sanal bakiye yükleme, piyasa/limit emir eşleme, komisyon ve kayma simülasyonu.
- [x] Temel frontend prototipi: Fiyat grafiği ve sanal portföy paneli.

### 📌 Faz 3: GCN-BiLSTM Modelinin ve Modüler Tahmin Motorunun Entegrasyonu (Hafta 5 - 6)
- [ ] Makaledeki GCN-BiLSTM hibrit mimarisinin uygulanması (Zaman pencereli Adjacency Graf + BiLSTM).
- [ ] Modüler `BaseStrategy` arayüzünün oluşturulması (GCN-BiLSTM, LSTM, Kural Tabanlı RSI/EMA stratejileri).
- [ ] Model çıkarımlarının (Inference) periyodik olarak tahmin motoru üzerinden Paper Trading'e sinyal üretmesi.
- [ ] Risk yönetimi mekanizmaları: Stop-Loss, Take-Profit, Max Drawdown koruması.

### 📌 Faz 4: Dashboard, Testler, Karşılaştırma & Sunum Hazırlığı (Hafta 7 - 8)
- [ ] WebSocket ile anlık grafik güncelleme (Fiyat + Model Tahmin Çizgisi + Duygu Barometresi).
- [ ] Kâr/Zarar (PnL) analiz ekranı, işlem geçmişi ve performans karnesi (Win rate, Sharpe ratio).
- [ ] Model performanslarının karşılaştırmalı analizi (Makaledeki gibi RMSE, MAE, R² ve canlı PnL karşılaştırması).
- [ ] Raporlama, testler ve hocalara yapılacak sunum demosunun hazırlanması.

---

## 📂 Dizin Yapısı

```
VekTrade/
├── backend/                   # FastAPI ana servisleri, modelleri ve sağlayıcılar
│   ├── services/              # Fiyat sağlayıcıları, piyasa ve tahmin mantığı
│   ├── config.py              # TTL ve API ayarları
│   ├── database.py            # SQLite bağlantı katmanı
│   └── main.py                # FastAPI uç noktaları ve statik dosya sunumu
├── frontend/                  # Canlı VekTrade terminal arayüzü
│   ├── index.html             # Ana HTML şablonu
│   ├── style.css              # Tasarım sistemi ve tema değişkenleri
│   └── app.js                 # İstemci tarafı durum ve veri yönetimi
├── services/
│   ├── ingestion/             # Canlı fiyat ve haber veri toplayıcıları
│   ├── sentiment/             # RoBERTa duygu analiz worker'ı
│   ├── forecasting/           # GCN-BiLSTM ve diğer tahmin modelleri
│   ├── paper_trading/         # Sanal borsa, cüzdan ve emir eşleme motoru
│   └── api_gateway/           # FastAPI backend & WebSocket orkestrasyonu
├── assets.yaml                # Tanımlı varlık listesi ve konfigürasyonlar
├── docker-compose.yml         # Geliştirme ortamı (Redis, PostgreSQL vb.)
├── requirements.txt           # Python bağımlılıkları
├── .env.example               # Çevre değişkenleri şablonu
└── README.md
```

---

## 🚀 Başlangıç (Quickstart)

```bash
# Repoyu klonlayın
git clone https://github.com/caanergulerr/VekTrade.git
cd VekTrade

# Sanal ortam oluşturup bağımlılıkları yükleyin
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

pip install -r requirements.txt

# Çevre değişkenlerini ayarlayın
cp .env.example .env

# Terminal uygulamasını başlatın
uvicorn backend.main:app --port 8000
```
Tarayıcınızda [http://127.0.0.1:8000](http://127.0.0.1:8000) adresine gidin.
