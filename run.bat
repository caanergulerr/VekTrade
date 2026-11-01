@echo off
echo Kerdos Finans ve Ekonomi Platformu Baslatiliyor...
start http://localhost:8000
python -m uvicorn backend.main:app --reload --port 8000
