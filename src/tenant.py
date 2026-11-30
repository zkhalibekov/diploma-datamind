"""Компания (tenant) жұмыс кеңістігі: әр компанияның өз папкасы, өз деректер қоры (SQLite) және профилі.

Дерек көзі: Excel/CSV (жүктеу -> SQLite), SQLite файлы, демо (Olist). Postgres/MySQL — келесі кезең.
Изоляция: жұмыс кеңістігінің жолы тек жүйеге кірген қолданушының жазбасынан алынады (клиент жібермейді).
"""
import io
import json
import re
import shutil
import sqlite3
from pathlib import Path
from typing import Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WS_ROOT = ROOT / "data" / "workspaces"
DEMO_DB = ROOT / "data" / "demo_olist.db"
SLUG = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,31}$")
_RESERVED = {"select", "insert", "update", "delete", "drop", "alter", "create", "replace", "truncate", "attach", "detach", "pragma", "vacuum",
             "reindex", "analyze", "begin", "commit", "rollback", "savepoint", "release", "from", "join", "where", "table", "index", "order", "group"}
ID_HINT = re.compile(r"(^|_)(id|uuid|guid|zip|code|index|№|номер|нөмір)($|_)|_id$", re.I)
DATE_HINT = re.compile(r"date|time|дата|күн|месяц|month|period|day|ts$|_at$", re.I)
MAX_DIM_VALUES = 150


def ws_dir(slug: str) -> Path:
    if not SLUG.match(slug or ""):
        raise ValueError("Жарамсыз жұмыс кеңістігі")
    return WS_ROOT / slug


def db_path(slug: str) -> Path:
    return ws_dir(slug) / "data.db"


def meta_path(slug: str) -> Path:
    return ws_dir(slug) / "meta.json"


def load_meta(slug: str):
    try:
        return json.loads(meta_path(slug).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def has_data(slug: str) -> bool:
    return db_path(slug).exists() and load_meta(slug) is not None


def _clean_name(name: str, used: set) -> str:
    n = re.sub(r"[^\w]+", "_", str(name).strip().lower(), flags=re.U).strip("_") or "col"
    if n[0].isdigit():
        n = "c_" + n
    if n in _RESERVED:
        n += "_"
    base, i = n, 2
    while n in used:
        n, i = f"{base}_{i}", i + 1
    used.add(n)
    return n


def _normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    used: set = set()
    df = df.copy()
    df.columns = [_clean_name(c, used) for c in df.columns]
    df = df.dropna(how="all").dropna(axis=1, how="all")
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            df[c] = s.dt.strftime("%Y-%m-%d")
        elif s.dtype == object:
            sample = s.dropna().astype(str).head(300)
            if len(sample) and (DATE_HINT.search(c) or sample.str.match(r"^\d{4}-\d{2}-\d{2}|^\d{2}[./]\d{2}[./]\d{4}").mean() > 0.9):
                parsed = pd.to_datetime(s, errors="coerce", dayfirst=bool(sample.str.match(r"^\d{2}[./]\d{2}[./]\d{4}").mean() > 0.9))
                if parsed.notna().sum() >= 0.9 * s.notna().sum() and s.notna().sum() > 0:
                    df[c] = parsed.dt.strftime("%Y-%m-%d")
    return df


def read_upload(name: str, data: bytes) -> Dict[str, pd.DataFrame]:
    ext = name.lower().rsplit(".", 1)[-1]
    if ext in ("xlsx", "xlsm", "xls"):
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
        return {k: v for k, v in sheets.items() if len(v)}
    if ext in ("csv", "txt", "tsv"):
        for enc in ("utf-8-sig", "cp1251", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
        return {Path(name).stem: df}
    raise ValueError("Қолдау көрсетілетін форматтар: .xlsx, .csv")


def _write_tables(slug: str, tables: Dict[str, pd.DataFrame]) -> List[str]:
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    p = db_path(slug)
    if p.exists():
        p.unlink()
    con = sqlite3.connect(p)
    names = []
    for i, (raw, df) in enumerate(tables.items(), 1):
        t = f"t{i}_" + (re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")[:20] or "data")
        t = re.sub(r"[^a-z0-9_]", "", t)
        _normalize_df(df).to_sql(t, con, index=False)
        names.append(t)
    con.commit()
    con.close()
    return names


def ingest_upload(slug: str, name: str, data: bytes) -> dict:
    tables = read_upload(name, data)
    if not tables:
        raise ValueError("Файл бос")
    _write_tables(slug, tables)
    return build_profile(slug, source=f"Файл: {name}")


def ingest_sqlite(slug: str, data: bytes, name: str = "database.db") -> dict:
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    if not data.startswith(b"SQLite format 3"):
        raise ValueError("Бұл SQLite файлы емес")
    p = db_path(slug)
    p.write_bytes(data)
    return build_profile(slug, source=f"SQLite: {name}")


def use_demo(slug: str) -> dict:
    if not DEMO_DB.exists():
        raise FileNotFoundError("Демо-дерек табылмады (data/demo_olist.db). scripts/make_olist.py іске қосыңыз")
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEMO_DB, db_path(slug))
    return build_profile(slug, source="Демо: Olist (Бразилия e-commerce, ашық датасет)")


def reset(slug: str):
    shutil.rmtree(ws_dir(slug), ignore_errors=True)


def build_profile(slug: str, source: str) -> dict:
    p = db_path(slug)
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    tabs = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    if not tabs:
        con.close()
        raise ValueError("Дерекқорда кесте жоқ")
    counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tabs}
    main = max(tabs, key=lambda t: counts[t])
    df = pd.read_sql_query(f'SELECT * FROM "{main}" LIMIT 30000', con)
    n = counts[main]
    date_col, measures, dims, ids = None, [], [], []
    dim_values: Dict[str, List[str]] = {}
    for c in df.columns:
        s = df[c].dropna()
        if s.empty:
            continue
        nun = s.nunique()
        is_num = pd.api.types.is_numeric_dtype(s)
        if not is_num and s.astype(str).str.match(r"^\d{4}-\d{2}-\d{2}").mean() > 0.95:
            if date_col is None or DATE_HINT.search(c):
                date_col = c
            continue
        if ID_HINT.search(c) or (not is_num and nun > 0.5 * len(s) and nun > 200):
            ids.append(c)
        elif is_num and nun > 12:
            measures.append(c)
        elif 2 <= nun <= 5000:
            dims.append(c)
            if nun <= MAX_DIM_VALUES:
                dim_values[c] = sorted(map(str, s.unique()))
    lo = hi = None
    if date_col:
        lo, hi = con.execute(f'SELECT MIN("{date_col}"), MAX("{date_col}") FROM "{main}"').fetchone()
    # агрегат санау үшін "бірегей тапсырыс" бағаны
    id_col = next((c for c in ids if re.search(r"order|заказ|тапсырыс|sale|invoice|чек", c, re.I)), ids[0] if ids else None)
    cust_col = next((c for c in ids if re.search(r"customer|client|клиент|покупател|user", c, re.I)), None)
    con.close()
    prof = {"source": source, "tables": counts, "table": main, "rows": n, "date_col": date_col, "date_from": lo, "date_to": hi,
            "measures": measures, "dims": dims, "dim_values": dim_values, "id_col": id_col, "customer_col": cust_col,
            "columns": list(df.columns)}
    meta_path(slug).write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    return prof


def preview(slug: str, n: int = 20) -> pd.DataFrame:
    prof = load_meta(slug)
    con = sqlite3.connect(f"file:{db_path(slug)}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(f'SELECT * FROM "{prof["table"]}" LIMIT {int(n)}', con)
    finally:
        con.close()
