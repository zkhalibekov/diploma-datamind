"""Журнал: әр сұрау мен шешім SQLite файлына жазылады (уақыты, кіріс, шешім, шешім көзі)."""
import json
import os
import sqlite3
import threading
import time
from typing import Dict, List

from .schema import LOG_PATH

_lock = threading.Lock()
DDL = """
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, ts TEXT, question TEXT, lang TEXT, intent TEXT, confidence REAL,
    decision TEXT, source TEXT, rules TEXT, sql TEXT, n_rows INTEGER, latency_ms REAL);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, ts TEXT, agree INTEGER, comment TEXT);
"""


def _con(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(DDL)
    return con


def log_decision(rec: Dict, path: str = None) -> None:
    path = path or LOG_PATH
    with _lock:
        con = _con(path)
        con.execute("INSERT INTO decisions (request_id, ts, question, lang, intent, confidence, decision, source, rules, sql, n_rows, latency_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rec.get("request_id"), time.strftime("%Y-%m-%d %H:%M:%S"), rec.get("question"), rec.get("lang"), rec.get("intent"),
                     rec.get("confidence"), rec.get("decision"), rec.get("source"), json.dumps(rec.get("rules", []), ensure_ascii=False),
                     rec.get("sql"), rec.get("n_rows"), rec.get("latency_ms")))
        con.commit()
        con.close()


def log_feedback(request_id: str, agree: bool, comment: str = "", path: str = None) -> None:
    path = path or LOG_PATH
    with _lock:
        con = _con(path)
        con.execute("INSERT INTO feedback (request_id, ts, agree, comment) VALUES (?,?,?,?)", (request_id, time.strftime("%Y-%m-%d %H:%M:%S"), int(agree), comment))
        con.commit()
        con.close()


def last_decisions(n: int = 10, path: str = None) -> List[Dict]:
    path = path or LOG_PATH
    with _lock:
        con = _con(path)
        cur = con.execute("SELECT request_id, ts, question, intent, confidence, decision, source, rules, latency_ms FROM decisions ORDER BY id DESC LIMIT ?", (n,))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        con.close()
    for r in rows:
        r["rules"] = json.loads(r["rules"]) if r["rules"] else []
    return rows


def stats(n: int = 10, path: str = None) -> Dict:
    rows = last_decisions(n, path)
    out = {"n": len(rows), "by_decision": {}, "by_intent": {}, "avg_latency_ms": None, "avg_confidence": None}
    for r in rows:
        out["by_decision"][r["decision"]] = out["by_decision"].get(r["decision"], 0) + 1
        out["by_intent"][str(r["intent"])] = out["by_intent"].get(str(r["intent"]), 0) + 1
    if rows:
        lat = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
        conf = [r["confidence"] for r in rows if r["confidence"] is not None]
        out["avg_latency_ms"] = round(sum(lat) / len(lat), 2) if lat else None
        out["avg_confidence"] = round(sum(conf) / len(conf), 3) if conf else None
    return out
