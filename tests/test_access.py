"""Компания, қызметкерлер, рөлдер және құпия деректерге қол жеткізу тесттері."""
import pytest

from app import auth
from src import agents, dashboard, sysdb, tenant, tenant_engine as T


def _company(login="boss1"):
    u, err = auth.register_company("Алатау Сауда", "Сәрсенов Ерлан", login, "Strong123pass", "boss@alatau.kz")
    assert err is None, err
    return u


def test_password_rules():
    assert auth.password_problem("short1")
    assert auth.password_problem("onlyletters")
    assert auth.password_problem("12345678")
    assert auth.password_problem("Datamind2026") is None


def test_register_validation():
    assert auth.register_company("A", "Ерлан С", "goodlogin", "Strong123pass")[1]            # компания атауы қысқа
    u, err = auth.register_company("Компания", "Ерлан С", "Bad Login", "Strong123pass")       # логин өзі түзетіледі
    assert err is None and u["login"] == "bad.login"
    assert auth.login_attempt("Bad Login", "Strong123pass")[0]                                  # кіргенде де түзетіледі
    assert auth.register_company("Компания", "Ерлан С", "!!", "Strong123pass")[1]               # түзетуге келмейтін логин
    assert auth.register_company("Компания", "Ерлан С", "goodlogin2", "weak")[1]             # құпия сөз әлсіз
    assert auth.register_company("Компания", "Ерлан С", "goodlogin3", "Strong123pass", "not-an-email")[1]


def test_lockout():
    _company("lockme")
    for _ in range(auth.MAX_FAILED):
        u, err = auth.login_attempt("lockme", "wrongpass1")
        assert u is None
    u, err = auth.login_attempt("lockme", "Strong123pass")       # дұрыс құпия сөз де бұғат кезінде өтпейді
    assert u is None and "бұғат" in err


def test_employees_lifecycle():
    boss = _company("boss2")
    pw, err = auth.add_user(boss, "aigerim", "Айгерім Нұрланқызы", "employee")
    assert err is None and len(pw) == 10
    emp, err = auth.login_attempt("aigerim", pw)
    assert emp["role"] == "employee" and emp["must_change_pw"] and emp["company_id"] == boss["company_id"]
    assert auth.change_password(emp, pw, "Aigerim2026") is None
    assert not auth.refresh(emp)["must_change_pw"]
    # қызметкер басқаларды басқара алмайды
    with pytest.raises(PermissionError):
        auth.add_user(emp, "hacker", "Hacker Hacker", "admin")
    # басқа компанияның әкімшісі бұл қызметкерге қол жеткізе алмайды
    other = _company("boss3")
    with pytest.raises(PermissionError):
        auth.set_active(other, emp["id"], False)
    # иесін өшіруге болмайды, қызметкерді өшіруге болады
    assert auth.set_active(boss, boss["id"], False)
    assert auth.set_active(boss, emp["id"], False) is None
    assert auth.login_attempt("aigerim", "Aigerim2026")[0] is None
    assert len(auth.list_users(boss)) == 2
    assert sysdb.audit_list(boss["company_id"], action="user_add")


@pytest.fixture()
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    csv = ("Дата;Қала;Санат;Сома;Маржа;Телефон\n" + "\n".join(
        f"2025-{m:02d}-{d:02d};{c};{k};{100 + m * 10 + d};{20 + d + m * 3};+7701{m:02d}{d:05d}"
        for m in range(1, 13) for d in (3, 11, 19, 27) for c, k in (("Алматы", "Тамақ"), ("Астана", "Киім"), ("Шымкент", "Техника")))).encode()
    prof = tenant.ingest_upload("acme1", "sales.csv", csv)
    assert set(prof["confidential"]) == {"маржа", "телефон"}            # автоматты ұсыныс
    return "acme1"


def test_view_profile_hides_confidential(ws):
    full = tenant.load_meta(ws)
    v = tenant.view_profile(full, "employee")
    assert "маржа" not in v["measures"] and "телефон" not in v["columns"]
    assert "маржа" in tenant.view_profile(full, "admin")["measures"]
    assert "маржа" not in tenant.preview(ws, 5, role="analyst").columns
    assert "маржа" in tenant.preview(ws, 5, role="admin").columns


def test_employee_blocked_on_secret(ws):
    r = T.ask(ws, "Какая маржа по городам?", log=False, role="employee")
    assert r["decision"] == "blocked" and r["source"] == "access"
    r = T.ask(ws, "Қала бойынша маржа қанша?", log=False, role="admin")
    assert r["decision"] == "answered"
    r = T.ask(ws, "Выручка по городам", log=False, role="employee")
    assert r["decision"] == "answered" and "маржа" not in (r["sql"] or "")


def test_guard_blocks_confidential_column(ws):
    from src.guard import GuardError, execute_readonly
    with pytest.raises(GuardError):
        execute_readonly('SELECT SUM("маржа") FROM sales', db_path=str(tenant.db_path(ws)), allowed_tables={"sales"}, pii_columns={"маржа"})


def test_admin_changes_confidential(ws):
    tenant.set_confidential(ws, [])
    assert T.ask(ws, "Какая маржа по городам?", log=False, role="employee")["decision"] == "answered"
    tenant.set_confidential(ws, ["сома"])
    o = dashboard.overview(ws, role="employee")
    assert o["measure"] != "сома"
    assert agents.run(ws, "Выручка по городам", role="employee")["decision"] == "blocked"


def test_excel_sheet_choice(tmp_path, monkeypatch):
    import io
    import pandas as pd
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        pd.DataFrame({"date": pd.date_range("2025-01-01", periods=40), "city": ["A", "B"] * 20, "amount": range(40)}).to_excel(w, "Сатылым", index=False)
        pd.DataFrame({"x": range(100)}).to_excel(w, "Анықтама", index=False)
    data = buf.getvalue()
    ov = tenant.sheets_overview("f.xlsx", data)
    assert [o["sheet"] for o in ov] == ["Сатылым", "Анықтама"]
    prof = tenant.ingest_upload("xl1", "f.xlsx", data, sheets=["Сатылым", "Анықтама"], main="Сатылым")
    assert prof["date_col"] == "date" and len(prof["tables"]) == 2 and prof["rows"] == 40


@pytest.mark.skipif(not __import__("os").environ.get("DATAMIND_TEST_PG"), reason="PostgreSQL сервері жоқ (DATAMIND_TEST_PG=host:port:db:user:pw)")
def test_postgres_import(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    host, port, db, user, pw = os.environ["DATAMIND_TEST_PG"].split(":")
    with pytest.raises(ValueError):
        tenant.sql_tables("postgresql", host, int(port), db, user, "wrong-password")
    tabs = tenant.sql_tables("postgresql", host, int(port), db, user, pw)
    assert tabs
    big = max(tabs, key=lambda t: t["rows"] or 0)["table"]
    prof = tenant.ingest_sql("pg1", "postgresql", host, int(port), db, user, pw, [big], big, 1000)
    assert prof["rows"] <= 1000 and prof["source"].startswith("PostgreSQL")


def test_api_v2_token_and_roles(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from api.main import app
    monkeypatch.setattr(tenant, "WS_ROOT", tmp_path)
    boss, _ = auth.register_company("API Co", "Әкім Әкімов", "apiboss", "Strong123pass")
    csv = ("date,city,amount,margin\n" + "\n".join(f"2025-{m:02d}-{d:02d},{c},{100+m*d},{m*3+d}" for m in range(1, 13) for d in (5, 15, 25) for c in ("A", "B"))).encode()
    tenant.ingest_upload(boss["workspace"], "s.csv", csv)
    tenant.set_confidential(boss["workspace"], ["margin"])
    pw, _ = auth.add_user(boss, "apiemp", "Қызметкер Бір", "employee")
    emp = auth.login_attempt("apiemp", pw)[0]
    auth.change_password(emp, pw, "Employee2026")
    c = TestClient(app)
    assert c.post("/v2/ask", json={"question": "Выручка по городам"}).status_code == 401
    assert c.post("/v2/login", json={"login": "apiemp", "password": "wrong1234"}).status_code == 401
    tok = c.post("/v2/login", json={"login": "apiemp", "password": "Employee2026"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert c.get("/v2/me", headers=h).json()["role"] == "employee"
    assert "margin" not in c.get("/v2/profile", headers=h).json()["measures"]
    assert c.post("/v2/ask", json={"question": "Выручка по городам"}, headers=h).json()["decision"] == "answered"
    r = c.post("/v2/ask", json={"question": "Margin by city"}, headers=h).json()
    assert r["decision"] == "blocked" and "R18" in r["rules_fired"]
