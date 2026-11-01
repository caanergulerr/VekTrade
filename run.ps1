Write-Host "Kerdos Finans ve Ekonomi Platformu Başlatılıyor..." -ForegroundColor Cyan
Start-Process "http://localhost:8000"
python -m uvicorn backend.main:app --reload --port 8000
