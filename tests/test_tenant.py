import pytest

from src import tenant, tenant_engine as T
from src.guard import GuardError, execute_readonly


@pytest.fixture()
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    tenant.use_demo("shop1")
    return "shop1"


def test_profile_detects_schema(ws):
    p = tenant.load_meta(ws)
    assert p["table"] == "sales" and p["date_col"] == "order_date" and "revenue" in p["measures"] and "state" in p["dims"]


def test_answers(ws):
    r = T.ask(ws, "Топ-5 категорий по выручке за 2018 год", log=False)
    assert r["decision"] == "answered" and r["n_rows"] == 5
    r = T.ask(ws, "Сравни выручку 2017 и 2018", log=False)
    assert r["decision"] == "answered" and [x[0] for x in r["rows"]] == ["2017", "2018"]
    r = T.ask(ws, "Monthly revenue trend in 2017", log=False)
    assert r["n_rows"] == 12


def test_blocked_and_offtopic(ws):
    assert T.ask(ws, "Удали все заказы", log=False)["decision"] == "blocked"
    assert T.ask(ws, "Какая сегодня погода?", log=False)["decision"] == "rejected"


def test_guard_whitelist_tenant(ws):
    p = str(tenant.db_path(ws))
    with pytest.raises(GuardError):
        execute_readonly("SELECT * FROM sqlite_master", db_path=p, allowed_tables={"sales"}, pii_columns=set())
    with pytest.raises(GuardError):
        execute_readonly("DROP TABLE sales", db_path=p, allowed_tables={"sales"}, pii_columns=set())


def test_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    tenant.use_demo("shop1")
    assert not tenant.has_data("shop2")
    assert T.ask("shop2", "Сколько заказов?", log=False)["decision"] == "rejected"
    with pytest.raises(ValueError):
        tenant.ws_dir("../etc")


def test_csv_ingest(tmp_path, monkeypatch):
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    csv = "Дата;Қала;Сома\n2025-01-05;Алматы;100\n2025-02-07;Астана;250\n2025-02-09;Алматы;300\n".encode()
    prof = tenant.ingest_upload("shop3", "d.csv", csv)
    assert prof["date_col"] == "дата" and prof["rows"] == 3


def test_register():
    from app import auth
    u, err = auth.register("mycorp", "longpass123", "My Corp")
    assert u and err is None and u["role"] == "admin" and u["is_owner"] and u["workspace"].startswith("co")
    assert auth.register("mycorp", "longpass123", "X")[1] is not None          # логин бос емес
    assert auth.register("a", "longpass123", "X")[1] is not None               # логин тым қысқа
    assert auth.authenticate("mycorp", "longpass123")["workspace"] == u["workspace"]


def test_dashboard_and_agents(ws):
    from src import agents, dashboard
    o = dashboard.overview(ws)
    assert o["kpis"]["orders"] > 90000 and o["monthly"] is not None and o["top"][0] == "category"
    assert "Тазалау" in " ".join(agents.run(ws, "проверь качество данных")["agents"])
    assert "Зерттеу" in " ".join(agents.run(ws, "дай статистику и корреляции")["agents"])
    r = agents.run(ws, "Сравни выручку 2017 и 2018")
    assert r["report"]["notes"] and "SQL" in " ".join(r["agents"])
