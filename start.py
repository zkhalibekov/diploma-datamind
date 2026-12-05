"""DataMind-ты бір батырмамен іске қосу: VS Code-та осы файлды ашып, оң жақ жоғарыдағы ▶ (Run Python File) басыңыз.

Не істейді: (1) жетіспейтін пакеттерді (openpyxl, sqlalchemy, psycopg2, pymysql...) өзі орнатады, (2) веб-интерфейсті іске қосады, (3) браузерді ашады: http://localhost:8501
Тоқтату: терминалда Ctrl+C немесе VS Code-та ■ (Stop).
"""
import importlib.util
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8501
API_PORT = 8000

for pkg, pip_name in [("streamlit", "streamlit"), ("openpyxl", "openpyxl"), ("sklearn", "scikit-learn"), ("pandas", "pandas"), ("altair", "altair"),
                     ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("sqlalchemy", "sqlalchemy"), ("psycopg2", "psycopg2-binary"), ("pymysql", "pymysql")]:
    if importlib.util.find_spec(pkg) is None:
        print(f"[DataMind] {pip_name} орнатылып жатыр...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

threading.Thread(target=lambda: (time.sleep(4), webbrowser.open(f"http://localhost:{PORT}")), daemon=True).start()
# REST API (FastAPI) фонда: http://localhost:8000/docs  (сыртқы жүйелер токенмен сұрақ қоя алады)
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(API_PORT), "--log-level", "warning"], cwd=ROOT)
print(f"[DataMind] Іске қосылды: http://localhost:{PORT}   API: http://localhost:{API_PORT}/docs   (тоқтату: Ctrl+C)")
try:
    subprocess.run([sys.executable, "-m", "streamlit", "run", "app/ui.py", "--server.port", str(PORT), "--server.headless", "true"], cwd=ROOT)
finally:
    api.terminate()
