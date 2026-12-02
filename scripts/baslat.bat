@echo off
REM VekTrade - Windows tek tikla baslatma (ilk calistirmada kurulumu da yapar)
chcp 65001 >nul
cd /d "%~dp0.."

if not exist .venv (
  echo [1/3] Python 3.11 sanal ortami kuruluyor...
  py -3.11 -m venv .venv || (echo Python 3.11 bulunamadi: https://www.python.org/downloads/release/python-3119/ & pause & exit /b 1)
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  .venv\Scripts\python -m pip install -r requirements.txt
)

if not exist web\node_modules (
  echo [2/3] Arayuz bagimliliklari kuruluyor...
  pushd web
  call npm install
  popd
)

echo [3/3] Servisler baslatiliyor...
start "VekTrade API" cmd /k ".venv\Scripts\python -m uvicorn services.api_gateway.main:app --port 8000"
start "VekTrade Web" cmd /k "cd web && npm run dev"
timeout /t 10 >nul
start http://localhost:3000
echo Kapatmak icin acilan iki pencereyi kapatin.
