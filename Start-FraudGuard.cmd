@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.11 or 3.12 and enable Add Python to PATH.
    pause
    exit /b 1
)
python -c "import fastapi, uvicorn, numpy, pandas, networkx, sklearn, xgboost"
if not errorlevel 1 goto run
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8765 in Edge or Chrome.
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto failed
exit /b 0
:run
echo Open http://127.0.0.1:8765 in Edge or Chrome.
python run.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo FraudGuard could not start. See the error above.
pause
exit /b 1
