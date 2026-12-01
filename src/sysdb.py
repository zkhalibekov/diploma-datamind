"""Жүйелік деректер қоры (SQLite): компаниялар, қолданушылар, дерек көздері, әрекеттер журналы.

Бұл — компания деректерінен бөлек дерекқор. Компанияның өз деректері data/workspaces/<slug>/data.db ішінде жатады,
ал мұнда тек «кім кім, қай компанияда, қандай рөлде» деген ақпарат сақталады.

Файл: data/datamind.db (жолын DATAMIND_SYSDB айнымалысымен өзгертуге болады, тесттер осыны пайдаланады).
"""
import datetime as dt
import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
_lock = threading.Lock()

# Рөлдер: код -> (қазақша атауы, сипаттамасы)
ROLES = {
    "admin": ("Әкімші", "Барлық деректерді, оның ішінде құпия бағандарды көреді; қызметкерлерді, дерек көзін және каталогты басқарады"),
    "analyst": ("Талдаушы", "Құпия емес деректерді толық көреді (кестені қоса); қызметкерлерді басқармайды"),
    "employee": ("Қызметкер", "Тек құпия емес деректер бойынша жиынтық сандарды (статистиканы) көреді, жеке жолдарды көрмейді"),
}

DDL = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS companies (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    slug        TEXT NOT NULL UNIQUE,            -- жұмыс кеңістігінің папкасы: data/workspaces/<slug>
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    login           TEXT NOT NULL UNIQUE,
    full_name       TEXT NOT NULL,
    email           TEXT,
    role            TEXT NOT NULL CHECK (role IN ('admin','analyst','employee')),
    is_owner        INTEGER NOT NULL DEFAULT 0,  -- компанияны тіркеген бірінші әкімші (өшіруге болмайды)
    is_active       INTEGER NOT NULL DEFAULT 1,
    password_hash   TEXT NOT NULL,               -- PBKDF2-SHA256, ашық құпия сөз сақталмайды
    must_change_pw  INTEGER NOT NULL DEFAULT 0,  -- әкімші берген уақытша құпия сөз -> алғашқы кіруде ауыстыру
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    created_at      TEXT NOT NULL,
    last_login      TEXT
);
CREATE TABLE IF NOT EXISTS data_sources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id  INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('excel','csv','sqlite','postgresql','mysql','demo')),
    name        TEXT NOT NULL,
    details     TEXT,                            -- JSON: хост, база, кестелер (құпия сөз САҚТАЛМАЙДЫ)
    row_count   INTEGER,
    date_from   TEXT,
    date_to     TEXT,
    created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL,
    is_current  INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    company_id  INTEGER,
    user_id     INTEGER,
    login       TEXT,
    action      TEXT NOT NULL,                   -- login, login_failed, register, question, user_add, source_add ...
    detail      TEXT,
    decision    TEXT                             -- сұрақ болса: answered / blocked / needs_review / rejected
);
CREATE INDEX IF NOT EXISTS ix_audit_company ON audit_log(company_id, id);
CREATE INDEX IF NOT EXISTS ix_users_company ON users(company_id);
"""


def db_file() -> Path:
    return Path(os.environ.get("DATAMIND_SYSDB", ROOT / "data" / "datamind.db"))


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    p = db_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.executescript(DDL)
    return con


def _rows(cur) -> List[Dict[str, Any]]:
    return [dict(r) for r in cur.fetchall()]


def query(sql: str, params=()) -> List[Dict[str, Any]]:
    with _lock:
        con = connect()
        try:
            return _rows(con.execute(sql, params))
        finally:
            con.close()


def one(sql: str, params=()) -> Optional[Dict[str, Any]]:
    r = query(sql, params)
    return r[0] if r else None


def execute(sql: str, params=()) -> int:
    """INSERT/UPDATE/DELETE. Қайтарады: жаңа жазбаның id-і (INSERT болса)."""
    with _lock:
        con = connect()
        try:
            cur = con.execute(sql, params)
            con.commit()
            return cur.lastrowid
        finally:
            con.close()


# ------------------------------------------------------------------ журнал
def audit(action: str, user: Optional[dict] = None, detail: str = "", decision: Optional[str] = None,
          company_id: Optional[int] = None, login: Optional[str] = None) -> None:
    execute("INSERT INTO audit_log (ts, company_id, user_id, login, action, detail, decision) VALUES (?,?,?,?,?,?,?)",
            (now(), (user or {}).get("company_id", company_id), (user or {}).get("id"), (user or {}).get("login", login),
             action, (detail or "")[:500], decision))


def audit_list(company_id: int, limit: int = 200, action: Optional[str] = None) -> List[Dict[str, Any]]:
    if action:
        return query("SELECT * FROM audit_log WHERE company_id=? AND action=? ORDER BY id DESC LIMIT ?", (company_id, action, limit))
    return query("SELECT * FROM audit_log WHERE company_id=? ORDER BY id DESC LIMIT ?", (company_id, limit))


# ------------------------------------------------------------------ дерек көздері
def add_source(company_id: int, user_id: Optional[int], kind: str, name: str, prof: dict, details: Optional[dict] = None) -> int:
    execute("UPDATE data_sources SET is_current=0 WHERE company_id=?", (company_id,))
    return execute("INSERT INTO data_sources (company_id, kind, name, details, row_count, date_from, date_to, created_by, created_at) "
                   "VALUES (?,?,?,?,?,?,?,?,?)",
                   (company_id, kind, name, json.dumps(details or {}, ensure_ascii=False), prof.get("rows"), prof.get("date_from"),
                    prof.get("date_to"), user_id, now()))


def current_source(company_id: int) -> Optional[Dict[str, Any]]:
    r = one("SELECT * FROM data_sources WHERE company_id=? AND is_current=1 ORDER BY id DESC LIMIT 1", (company_id,))
    if r and r.get("details"):
        r["details"] = json.loads(r["details"])
    return r


def clear_current_source(company_id: int) -> None:
    execute("UPDATE data_sources SET is_current=0 WHERE company_id=?", (company_id,))
