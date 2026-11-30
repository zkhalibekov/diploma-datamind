@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo DataMind iske kosylyp jatyr...
start "DataMind API" cmd /k python -m uvicorn api.main:app --port 8000
timeout /t 4 /nobreak >nul
start "DataMind UI" cmd /k python -m streamlit run app/ui.py --server.headless true --server.port 8501
timeout /t 6 /nobreak >nul
start http://localhost:8501
echo Dayyn. Toktatu ushin ekі terezeni zhap.
