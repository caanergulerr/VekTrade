# VekTrade | Finans ve Ekonomi Platformu

Modern ve hafif mimariye sahip, gerçek zamanlı piyasa verileri ve analitik araçları sunan finansal terminal arayüzü.

## 🚀 Özellikler

- **Çoklu Varlık Desteği:** Kripto (Binance), Döviz (Forex), Altın & Kıymetli Madenler, Borsa ve Emtia verileri.
- **Canlı ve Dinamik Fiyat Akışı:** Otomatik veri yenileme ve durum rozetleri (Canlı / Gecikmeli / Yaklaşık).
- **Zaman Serisi & İstatistiksel Tahmin:** Geçmiş fiyat serileri ve 14 günlük tahmin bandı (alt, orta, üst sınır).
- **Portföy Takibi:** SQLite tabanlı yerel portföy pozisyonu yönetimi (CRUD).
- **Modern Arayüz:** Karanlık/Aydınlık tema desteği, TR/EN dil seçenekleri, duyarlı (responsive) grid ve `Ctrl+K` varlık arama.

## 🛠️ Kurulum ve Çalıştırma

1. **Depoyu klonlayın:**
   ```bash
   git clone https://github.com/caanergulerr/VekTrade.git
   cd VekTrade
   ```

2. **Gereksinimleri yükleyin:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Çevre Değişkenlerini Ayarlayın:**
   `.env.example` dosyasını `.env` olarak kopyalayın ve API anahtarlarınızı girin:
   ```bash
   cp .env.example .env
   ```

4. **Uygulamayı Başlatın:**
   ```bash
   uvicorn backend.main:app --port 8000
   ```
   veya Windows üzerinde:
   ```cmd
   run.bat
   ```

5. **Tarayıcıda Açın:**
   [http://127.0.0.1:8000](http://127.0.0.1:8000)

## 📁 Proje Yapısı

```
├── backend/            # FastAPI servisleri, modelleri ve sağlayıcılar
│   ├── services/       # Fiyat sağlayıcıları, piyasa ve tahmin mantığı
│   ├── config.py       # TTL ve API ayarları
│   ├── database.py     # SQLite bağlantı katmanı
│   └── main.py         # FastAPI uç noktaları ve statik dosya sunumu
├── frontend/           # Modern SPA arayüzü
│   ├── index.html      # Ana HTML şablonu
│   ├── style.css       # Tasarım sistemi ve tema değişkenleri
│   └── app.js          # İstemci tarafı durum ve veri yönetimi
├── assets.yaml         # Tanımlı varlık listesi ve konfigürasyonlar
├── requirements.txt    # Python bağımlılıkları
└── run.bat / run.ps1   # Hızlı başlatma betikleri
```
