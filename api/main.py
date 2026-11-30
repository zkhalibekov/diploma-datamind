"""DataMind REST API (FastAPI): POST /predict, POST /explain, GET /health, GET /stats, POST /feedback, GET /rules.

Іске қосу:  uvicorn api.main:app --port 8000      Swagger: http://127.0.0.1:8000/docs
"""
import os
import sqlite3
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import logger, ml  # noqa: E402
from src.decision import VERSION, decide  # noqa: E402
from src.rules import RULES  # noqa: E402
from src.schema import DB_PATH, MODEL_PATH  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ml.load()
    except Exception as ex:  # модель жоқ болса да API ашылады, /health сол туралы айтады
        print("MODEL LOAD ERROR:", ex)
    yield


app = FastAPI(title="DataMind: гибридті интеллектуалды жүйе", version=VERSION, lifespan=lifespan,
              description="Табиғи тілдегі сұрақ -> ережелер + ML (ниет) -> SQL агент -> SQL guard -> талдау -> есеп. Тек оқу режимі.")


class PredictRequest(BaseModel):
    question: str = Field(..., description="Табиғи тілдегі сұрақ (kk / ru / en)", examples=["2025 жылы санат бойынша түсім"])
    max_rows: int = Field(50, ge=1, le=1000, description="Жауапта қайтарылатын жолдардың ең көп саны")


class FeedbackRequest(BaseModel):
    request_id: str = Field(..., min_length=1)
    agree: bool
    comment: str = Field("", max_length=500)


def _guard_model():
    if not ml.is_loaded():
        try:
            ml.load()
        except Exception:
            return JSONResponse(status_code=503, content={"detail": "ML моделі жүктелмеген: models/model.joblib табылмады. scripts/train.py іске қосыңыз."})
    return None


@app.post("/predict", summary="Сұрақты өңдеу: шешім + есеп")
def predict(req: PredictRequest):
    err = _guard_model()
    if err:
        return err
    res = decide(req.question, max_rows=req.max_rows)
    if res.get("http_status") == 400:
        return JSONResponse(status_code=400, content={"detail": res["message"], "rule_id": res["rules_fired"][0]["rule_id"], "request_id": res["request_id"]})
    res.pop("trace", None)
    return res


@app.post("/explain", summary="Шешімнің себебі: ережелер, ML белгілері, NLU, SQL")
def explain(req: PredictRequest):
    err = _guard_model()
    if err:
        return err
    res = decide(req.question, max_rows=5, explain=True, log=False)
    if res.get("http_status") == 400:
        return JSONResponse(status_code=400, content={"detail": res["message"], "rule_id": res["rules_fired"][0]["rule_id"]})
    return {"question": res["question"], "language": res["language"], "decision": res["decision"], "source": res["source"], "intent": res["intent"],
            "confidence": res["confidence"], "intent_probabilities": res["intent_probabilities"], "rules_fired": res["rules_fired"],
            "top_features": res.get("top_features", []), "entities": res["entities"], "sql": res["sql"], "params": res["params"], "trace": res["trace"]}


@app.get("/health", summary="Жүйенің күйі")
def health():
    db_ok, n_orders = False, None
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        n_orders = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        con.close()
        db_ok = True
    except Exception:
        pass
    model_ok = ml.is_loaded() or os.path.exists(MODEL_PATH)
    meta = ml.load()["meta"] if ml.is_loaded() else None
    return {"status": "ok" if (db_ok and model_ok) else "degraded", "version": VERSION, "model_loaded": ml.is_loaded(), "model": meta,
            "database": {"connected": db_ok, "orders": n_orders, "mode": "read-only"}, "rules": len(RULES)}


@app.get("/stats", summary="Соңғы шешімдердің статистикасы")
def stats(n: int = Query(10, ge=1, le=1000)):
    return {**logger.stats(n), "last": logger.last_decisions(n)}


@app.post("/feedback", summary="Пайдаланушының келіспеуі / келісімі")
def feedback(req: FeedbackRequest):
    logger.log_feedback(req.request_id, req.agree, req.comment)
    return {"saved": True}


@app.get("/rules", summary="Білім базасы: ережелер тізімі")
def rules():
    return [asdict(r) for r in RULES]
