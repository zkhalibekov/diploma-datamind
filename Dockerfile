# DataMind: API + интерфейс бір образда (бонус: Docker арқылы іске қосу)
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Деректер қоры мен модель жоқ болса, құрастыру кезінде жасалады
RUN python scripts/make_db.py && python scripts/make_questions.py && python scripts/train.py
EXPOSE 8000 8501
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port 8000 & streamlit run app/ui.py --server.port 8501 --server.address 0.0.0.0 --server.headless true"]
