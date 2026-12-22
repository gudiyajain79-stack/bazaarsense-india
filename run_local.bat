@echo off
title BazaarSense India Local Server (No venv)
cd /d "%~dp0"

echo === BazaarSense Local Launcher (Windows, No venv) ===

python -c "import fastapi, uvicorn, numpy, pandas, scipy, sklearn, openpyxl, websockets" 2>nul
if errorlevel 1 (
  echo Installing Python packages directly (no venv)...
  python -m pip install -r backend\requirements.txt
)

if not exist "frontend\dist\index.html" (
  echo Building frontend...
  cd frontend && npm install && npm run build && cd ..
)

echo.
echo BazaarSense running at:
echo   -^> http://localhost:8000
echo   -^> http://127.0.0.1:8000
echo.
start "" http://localhost:8000
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
