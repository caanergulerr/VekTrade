import os
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .database import engine, Base, get_db
from .models import PositionDB, PositionCreate, PositionResponse
from .services import market, providers
from .services import forecast

# Veritabanı tablolarını oluştur
Base.metadata.create_all(bind=engine)

# Başlangıçta örnek portföy pozisyonlarını yükle (boş ise)
with Session(engine) as init_session:
    if init_session.query(PositionDB).count() == 0:
        default_positions = [
            PositionDB(symbol="BTC", quantity=0.15, cost=60000.0),
            PositionDB(symbol="ETH", quantity=2.0, cost=2400.0),
            PositionDB(symbol="XAU", quantity=1.0, cost=3000.0),
        ]
        init_session.add_all(default_positions)
        init_session.commit()

app = FastAPI(
    title="Kerdos API",
    description="Kerdos Finans ve Ekonomi Platformu Backend API",
    version="1.0.0"
)

# ----------------- API ENDPOINTS -----------------

@app.get("/api/assets")
def get_assets():
    """Tanımlı varlıkların listesi ve anlık özet bilgileri."""
    return market.get_asset_list()

@app.get("/api/prices/{symbol}")
def get_prices(symbol: str, days: int = Query(default=120, ge=5, le=365)):
    """Belirli bir varlık için zaman serisi fiyat geçmişi."""
    series = market.generate_price_history(symbol, days=days)
    if not series:
        raise HTTPException(status_code=404, detail=f"'{symbol}' varlığı bulunamadı.")
    return series

@app.get("/api/price/{symbol}")
def get_single_price(symbol: str):
    """Belirli bir varlık için anlık fiyat ve veri durumu."""
    asset = market.ASSETS.get(symbol.upper())
    if not asset:
        raise HTTPException(status_code=404, detail=f"'{symbol}' varlığı bulunamadı.")
    return providers.get_current_price(symbol.upper(), asset["class"])

@app.get("/api/approx/{base}/{quote}")
def get_cross_rate(base: str, quote: str):
    """Çapraz kur hesaplama (örn EUR/TRY)."""
    return providers.get_approx_cross(base.upper(), quote.upper())

@app.get("/api/forecast/{symbol}")
def get_forecast(symbol: str, days: int = Query(default=14, ge=1, le=60)):
    """
    Belirli bir varlık için n günlük fiyat tahmini (orta, üst ve alt sınır).
    Servis modülü: backend.services.forecast
    """
    series = market.generate_price_history(symbol, days=120)
    if not series:
        raise HTTPException(status_code=404, detail=f"'{symbol}' varlığı bulunamadı.")
    
    raw_prices = [p["raw"] for p in series]
    fc = forecast.calculate_statistical_forecast(raw_prices, n_days=days)
    return fc

@app.get("/api/sentiment/{symbol}")
def get_sentiment(symbol: str):
    """Varlık için piyasa duygu skoru (-1 ile +1 arası)."""
    sym = symbol.upper()
    if sym not in market.ASSETS:
        raise HTTPException(status_code=404, detail=f"'{symbol}' varlığı bulunamadı.")
    asset = market.ASSETS[sym]
    return {
        "symbol": sym,
        "name": asset["name"],
        "sentiment": asset["sentiment"]
    }

@app.get("/api/indicators")
def get_indicators():
    """Makroekonomik göstergeler."""
    return market.get_indicators()

@app.get("/api/news")
def get_news():
    """Ekonomi ve piyasa haber akışı (duygu etiketiyle)."""
    return market.get_news()

# ----------------- PORTFÖY (CRUD - SQLite) -----------------

@app.get("/api/portfolio", response_model=List[PositionResponse])
def get_portfolio(db: Session = Depends(get_db)):
    """Kullanıcının portföy pozisyonlarını listeler."""
    return db.query(PositionDB).all()

@app.post("/api/portfolio", response_model=PositionResponse)
def add_portfolio_position(pos: PositionCreate, db: Session = Depends(get_db)):
    """Portföye yeni bir varlık pozisyonu ekler."""
    sym = pos.symbol.upper()
    if sym not in market.ASSETS:
        raise HTTPException(status_code=400, detail=f"Geçersiz varlık sembolü: {pos.symbol}")
    if pos.quantity <= 0 or pos.cost <= 0:
        raise HTTPException(status_code=400, detail="Miktar ve maliyet 0'dan büyük olmalıdır.")
    
    db_item = PositionDB(symbol=sym, quantity=pos.quantity, cost=pos.cost)
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item

@app.delete("/api/portfolio/{position_id}")
def delete_portfolio_position(position_id: int, db: Session = Depends(get_db)):
    """Portföyden bir pozisyonu siler."""
    item = db.query(PositionDB).filter(PositionDB.id == position_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Pozisyon bulunamadı.")
    db.delete(item)
    db.commit()
    return {"success": True, "deleted_id": position_id}

# ----------------- FRONTEND STATİK SERVİSİ -----------------
# API rotalarından sonra en sona mount edilir, böylece API çağrıları yakalanır
frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
