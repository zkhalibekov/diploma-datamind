"""DataMind REST API (FastAPI).

v2 (компания жүйесі, токенмен):
  POST /v2/login     логин + құпия сөз -> токен (8 сағат)
  GET  /v2/me        токен иесі: компания, рөл
  POST /v2/ask       сұрақ -> 6 агент (рөлге қарай: құпия бағандар жабық), журналға жазылады
  GET  /v2/profile   компания деректерінің профилі (рөлге қарай)
v1 (демо-дүкен, ЕГЖ базасы): POST /predict, POST /explain, GET /health, GET /stats, POST /feedback, GET /rules.

Іске қосу:  start.py өзі қосады  (немесе: uvicorn api.main:app --port 8000)      Swagger: http://127.0.0.1:8000/docs
"""
import os
import sqlite3
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict

import secrets
import time

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import logger, ml  # noqa: E402
from src.decision import VERSION, decide  # noqa: E402
from src.rules import RULES  # noqa: E402
from src.schema import DB_PATH, MODEL_PATH  # noqa: E402
from app import auth  # noqa: E402
from src import agents, sysdb, tenant  # noqa: E402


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


# ====================================================================== v2: компания жүйесі (токенмен)
TOKEN_TTL = 8 * 3600
_tokens = {}   # токен -> (user_id, жарамдылық мерзімі). Жадта сақталады: сервер қайта қосылса, қайта кіру керек


class LoginRequest(BaseModel):
    login: str = Field(..., examples=["admin"])
    password: str = Field(..., examples=["DataMind@2026"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500, examples=["2026 жылы қала бойынша сома"])
    max_rows: int = Field(20, ge=1, le=200)


def current_user(authorization: str = Header(None, description="Bearer <токен>  (/v2/login жауабынан)")) -> dict:
    """Токенді тексереді және қолданушыны ДҚ-дан жаңартады (өшірілсе немесе рөлі өзгерсе, бірден күшіне енеді)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Токен жоқ. Алдымен POST /v2/login арқылы кіріңіз")
    item = _tokens.get(authorization[7:].strip())
    if not item or item[1] < time.time():
        raise HTTPException(401, "Токен жарамсыз немесе мерзімі өтті")
    user = auth.refresh({"id": item[0]})
    if not user:
        raise HTTPException(403, "Аккаунт өшірілген")
    return user


@app.post("/v2/login", summary="Кіру: логин + құпия сөз -> токен", tags=["v2: компания жүйесі"])
def v2_login(req: LoginRequest):
    user, err = auth.login_attempt(req.login, req.password)
    if not user:
        raise HTTPException(401, err)
    if user["must_change_pw"]:
        raise HTTPException(403, "Алдымен веб-интерфейсте уақытша құпия сөзді ауыстырыңыз")
    token = secrets.token_urlsafe(32)
    _tokens[token] = (user["id"], time.time() + TOKEN_TTL)
    return {"token": token, "token_type": "bearer", "expires_in": TOKEN_TTL,
            "user": {k: user[k] for k in ("login", "full_name", "role", "company")}}


@app.get("/v2/me", summary="Токен иесі", tags=["v2: компания жүйесі"])
def v2_me(user: dict = Depends(current_user)):
    return {k: user[k] for k in ("login", "full_name", "role", "company")} | {"role_label": sysdb.ROLES[user["role"]][0]}


@app.get("/v2/profile", summary="Компания деректерінің профилі (рөлге қарай)", tags=["v2: компания жүйесі"])
def v2_profile(user: dict = Depends(current_user)):
    if not tenant.has_data(user["workspace"]):
        raise HTTPException(404, "Компания әлі деректерді қоспаған")
    p = tenant.view_profile(tenant.load_meta(user["workspace"]), user["role"])
    return {k: p.get(k) for k in ("source", "table", "rows", "date_from", "date_to", "measures", "dims")} | \
           {"hidden_columns": len(p.get("confidential", [])) if user["role"] != "admin" else 0}


@app.post("/v2/ask", summary="Сұрақ -> 6 агент (рөлге қарай)", tags=["v2: компания жүйесі"])
def v2_ask(req: AskRequest, user: dict = Depends(current_user)):
    err = _guard_model()
    if err:
        return err
    if not tenant.has_data(user["workspace"]):
        raise HTTPException(404, "Компания әлі деректерді қоспаған")
    res = agents.run(user["workspace"], req.question, max_rows=req.max_rows, role=user["role"])
    sysdb.audit("question", user, f"[API] {req.question}", decision=res["decision"])
    out = {k: res.get(k) for k in ("request_id", "decision", "source", "message", "intent", "confidence", "language", "columns", "rows", "sql",
                                    "agents", "latency_ms")}
    out["headline"] = (res.get("report") or {}).get("headline")
    out["rules_fired"] = [r["rule_id"] for r in res.get("rules_fired", [])]
    out.pop("extra", None)
    return out
