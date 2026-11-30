"""API тесттері (FastAPI TestClient)."""


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ok" and j["model_loaded"] and j["database"]["mode"] == "read-only" and j["rules"] >= 15


def test_predict_ok(client):
    r = client.post("/predict", json={"question": "Покажи выручку по категориям за 2025 год"})
    assert r.status_code == 200
    j = r.json()
    assert j["decision"] == "answered" and j["sql"].startswith("SELECT") and j["report"]["headline"]


def test_predict_blocks_destructive(client):
    j = client.post("/predict", json={"question": "Drop table orders"}).json()
    assert j["decision"] == "blocked" and j["sql"] is None


def test_predict_missing_field_gives_422(client):
    assert client.post("/predict", json={}).status_code == 422


def test_predict_wrong_type_gives_422(client):
    assert client.post("/predict", json={"question": 12345}).status_code == 422


def test_predict_empty_question_gives_400_with_rule(client):
    r = client.post("/predict", json={"question": "   "})
    assert r.status_code == 400 and r.json()["rule_id"] == "R5"


def test_predict_invalid_max_rows_gives_422(client):
    assert client.post("/predict", json={"question": "выручка", "max_rows": 0}).status_code == 422


def test_explain_returns_rules_features_and_sql(client):
    j = client.post("/explain", json={"question": "Топ-3 бренда по числу заказов за 2026 год"}).json()
    assert j["intent"] and j["top_features"] and j["sql"] and j["trace"] and isinstance(j["rules_fired"], list)


def test_stats_and_feedback(client):
    client.post("/predict", json={"question": "Сколько клиентов оформили заказ в прошлом месяце?"})
    s = client.get("/stats?n=5").json()
    assert s["n"] >= 1 and "by_decision" in s
    rid = s["last"][0]["request_id"]
    assert client.post("/feedback", json={"request_id": rid, "agree": False, "comment": "қате"}).json() == {"saved": True}


def test_rules_endpoint(client):
    assert len(client.get("/rules").json()) >= 15
