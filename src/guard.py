"""SQL guard (R17-R19): SQL-ді орындамас бұрын тексереді және тек оқу режимінде орындайды.

Қорғаныс көп деңгейлі (defense in depth):
  1) мәтіндік тексеру: тек SELECT/WITH, бір команда, түсініктемесіз, DDL/DML кілт сөзсіз;
  2) ақ тізім: тек рұқсат етілген кестелер, құпия бағандарсыз;
  3) орындау: SQLite URI mode=ro + PRAGMA query_only + authorizer + уақыт шектеуі + жол шектеуі.
"""
import re
import sqlite3
import time
from typing import List, Tuple

from .schema import ALLOWED_TABLES, PII_COLUMNS, DB_PATH
from .rules import MAX_ROWS, QUERY_TIMEOUT_S

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|truncate|attach|detach|pragma|vacuum|reindex|analyze|begin|commit|rollback|"
    r"savepoint|release|load_extension|writefile|readfile)\b", re.I)


class GuardError(Exception):
    def __init__(self, rule_id: str, message: str):
        super().__init__(message)
        self.rule_id, self.message = rule_id, message


def validate_sql(sql: str, allowed_tables=None, pii_columns=None) -> None:
    """Ереже бұзылса GuardError көтереді. allowed_tables/pii_columns: компания (tenant) өз кестелері үшін."""
    allowed = ALLOWED_TABLES if allowed_tables is None else {t.lower() for t in allowed_tables}
    pii = PII_COLUMNS if pii_columns is None else pii_columns
    s = sql.strip()
    body = s[:-1].strip() if s.endswith(";") else s
    if ";" in body:
        raise GuardError("R17", "Бірнеше SQL-команда жіберуге болмайды")
    if "--" in body or "/*" in body or "*/" in body:
        raise GuardError("R17", "SQL ішінде түсініктеме (comment) тыйым салынған")
    if not re.match(r"^\s*(select|with)\b", body, re.I):
        raise GuardError("R17", "Тек SELECT/WITH сұрауына рұқсат етіледі")
    m = _FORBIDDEN.search(re.sub(r"'[^']*'", "''", body))
    if m:
        raise GuardError("R17", f"Тыйым салынған кілт сөз: {m.group(0).upper()}")
    # R18: кестелер ақ тізімде болуы керек
    tables = set(t.lower() for t in re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", body, re.I))
    ctes = set(t.lower() for t in re.findall(r"(?:\bwith|,)\s*([a-zA-Z_]\w*)\s+as\s*\(", body, re.I))
    bad = tables - allowed - ctes
    if bad:
        raise GuardError("R18", f"Ақ тізімде жоқ кесте: {', '.join(sorted(bad))}")
    for col in pii:
        if re.search(rf"\b{col}\b", body, re.I):
            raise GuardError("R18", f"Құпия баған сұралды: {col}")
    if re.search(r"(?<!count\()\*(?!\s*\))", re.sub(r"\bcount\s*\(\s*\*\s*\)", "", body, flags=re.I)) and \
            re.search(r"select\s+(distinct\s+)?\*|,\s*\*\s*(,|from)|\.\*", body, re.I):
        raise GuardError("R18", "SELECT * тыйым салынған (құпия бағандарды қамтуы мүмкін)")


def _authorizer(action, arg1, arg2, dbname, source):
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)}
    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY


def execute_readonly(sql: str, params: Tuple = (), db_path: str = DB_PATH, timeout_s: float = QUERY_TIMEOUT_S,
                     max_rows: int = MAX_ROWS, allowed_tables=None, pii_columns=None) -> Tuple[List[str], List[tuple], dict]:
    """SQL-ді тексеріп, тек оқу режимінде орындайды. Қайтарады: (бағандар, жолдар, мета)."""
    validate_sql(sql, allowed_tables, pii_columns)
    t0 = time.time()
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only = ON")
        con.set_authorizer(_authorizer)
        con.set_progress_handler(lambda: 1 if time.time() - t0 > timeout_s else 0, 10000)
        try:
            cur = con.execute(sql, params)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchmany(max_rows + 1)
        except sqlite3.OperationalError as ex:
            if "interrupted" in str(ex).lower():
                raise GuardError("R19", f"Сұрау {timeout_s:.0f} секундтан асты, үзілді")
            if "not authorized" in str(ex).lower() or "readonly" in str(ex).lower():
                raise GuardError("R19", "Орындау кезінде рұқсат етілмеген әрекет тоқтатылды (тек оқу режимі)")
            raise GuardError("R17", f"SQL қатесі: {ex}")
        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        return cols, rows, {"truncated": truncated, "elapsed_ms": round((time.time() - t0) * 1000, 1)}
    finally:
        con.close()
