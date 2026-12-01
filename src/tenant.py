"""Компания (tenant) жұмыс кеңістігі: әр компанияның өз папкасы, өз деректер қоры (SQLite) және профилі.

Дерек көздері:
  * Excel / CSV  -> қай парақтарды алу керегін таңдауға болады -> SQLite
  * SQLite файлы -> көшірмесі алынады
  * PostgreSQL / MySQL -> тек оқу режимінде қосылып, таңдалған кестелердің көшірмесі (снимок) алынады;
    құпия сөз ешқайда сақталмайды, жаңарту үшін қайта енгізіледі
  * Демо (Olist)
Изоляция: жұмыс кеңістігінің жолы тек жүйеге кірген қолданушының жазбасынан алынады (клиент жібермейді).
Құпиялылық: meta.json ішінде "confidential" тізімі. Әкімшіден басқалар бұл бағандарды көрмейді (view_profile).
"""
import io
import json
import re
import shutil
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WS_ROOT = ROOT / "data" / "workspaces"
DEMO_DB = ROOT / "data" / "demo_olist.db"
SLUG = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,31}$")
_RESERVED = {"select", "insert", "update", "delete", "drop", "alter", "create", "replace", "truncate", "attach", "detach", "pragma", "vacuum",
             "reindex", "analyze", "begin", "commit", "rollback", "savepoint", "release", "from", "join", "where", "table", "index", "order", "group"}
ID_HINT = re.compile(r"(^|_)(id|uuid|guid|zip|code|index|№|номер\w*|нөмір\w*|код|артикул\w*|sku)($|_)|_id$", re.I)
# сан мәндері аз болса да метрика болатын бағандар (саны, мөлшері): топтау емес, қосылады
MEASURE_HINT = re.compile(r"(^|_)(саны|сан|количество|кол_во|qty|quantity|amount|сома|сумма|баға|цена|price|count)($|_)", re.I)
DATE_HINT = re.compile(r"date|time|дата|күн|месяц|month|period|day|ts$|_at$", re.I)
MAX_DIM_VALUES = 150
# сан болса да метрика емес: телефон, ЖСН, карта нөмірі -> идентификатор ретінде қаралады (қосуға/орташалауға болмайды)
IDLIKE_SECRET = re.compile(r"phone|tel|mobile|телефон|ұялы|iin|иин|жсн|card|карта|passport|паспорт|iban", re.I)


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


_TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі",
                     ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "kh", "ts",
                      "ch", "sh", "sh", "", "y", "", "e", "iu", "ia", "a", "g", "q", "n", "o", "u", "u", "h", "i"]))


def translit(text: str) -> str:
    """Кирилл -> латын (кесте атауы SQL үшін қарапайым болсын): «Сатылым» -> «satylym»."""
    return "".join(_TRANSLIT.get(ch, ch) for ch in str(text).lower())


def _table_name(raw: str, i: int, used: set) -> str:
    t = re.sub(r"[^a-z0-9_]", "", re.sub(r"[^a-z0-9]+", "_", translit(raw)).strip("_"))[:28]
    if not t or t[0].isdigit() or t in _RESERVED or t in used or t.startswith("sqlite"):
        t = f"t{i}_" + (t[:24] or "data")
    used.add(t)
    return t


def _write_tables(slug: str, tables: Dict[str, pd.DataFrame]) -> List[str]:
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "data.tmp.db"          # алдымен уақытша файлға жазамыз: қате болса, ескі дерек бұзылмайды
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    names, used = [], set()
    try:
        for i, (raw, df) in enumerate(tables.items(), 1):
            t = _table_name(raw, i, used)
            _normalize_df(df).to_sql(t, con, index=False)
            names.append(t)
        con.commit()
    finally:
        con.close()
    tmp.replace(db_path(slug))
    return names


def sheets_overview(name: str, data: bytes) -> List[dict]:
    """Жүктелген файлдағы парақтар: атауы, жол/баған саны, алғашқы 5 жол (таңдау үшін)."""
    return [{"sheet": k, "rows": len(v), "cols": v.shape[1], "head": v.head(5)} for k, v in read_upload(name, data).items()]


def ingest_upload(slug: str, name: str, data: bytes, sheets: Optional[List[str]] = None, main: Optional[str] = None) -> dict:
    """Excel/CSV -> жұмыс кеңістігінің SQLite-і. sheets: қай парақтарды алу (None = барлығы), main: негізгі парақ."""
    tables = read_upload(name, data)
    if sheets:
        tables = {k: v for k, v in tables.items() if k in sheets}
    if not tables:
        raise ValueError("Файл бос немесе парақ таңдалмады")
    names = _write_tables(slug, tables)
    main_t = names[list(tables).index(main)] if main in tables else None
    return build_profile(slug, source=f"Файл: {name}", main_table=main_t)


def ingest_sqlite(slug: str, data: bytes, name: str = "database.db") -> dict:
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    if not data.startswith(b"SQLite format 3"):
        raise ValueError("Бұл SQLite файлы емес")
    p = db_path(slug)
    p.write_bytes(data)
    return build_profile(slug, source=f"SQLite: {name}")


# ------------------------------------------------------------------ PostgreSQL / MySQL
SQL_KINDS = {"postgresql": ("PostgreSQL", 5432, "postgresql+psycopg2"), "mysql": ("MySQL", 3306, "mysql+pymysql")}


def _engine(kind: str, host: str, port: int, database: str, user: str, password: str):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    if kind not in SQL_KINDS:
        raise ValueError("Қолдау көрсетілмейтін ДҚ түрі")
    url = URL.create(SQL_KINDS[kind][2], username=user, password=password, host=host, port=int(port), database=database)
    args = {"connect_timeout": 8}
    if kind == "postgresql":
        args["options"] = "-c default_transaction_read_only=on -c statement_timeout=60000"   # сессия тек оқу режимінде
    return create_engine(url, connect_args=args, pool_pre_ping=True)


def sql_tables(kind: str, host: str, port: int, database: str, user: str, password: str) -> List[dict]:
    """Қосылымды тексеріп, кестелер тізімін қайтарады: [{'table', 'rows'}]. Қате болса түсінікті мәтінмен ValueError."""
    from sqlalchemy import inspect, text
    try:
        eng = _engine(kind, host, port, database, user, password)
        with eng.connect() as c:
            insp = inspect(c)
            schema = "public" if kind == "postgresql" else None
            out = []
            for t in insp.get_table_names(schema=schema)[:200]:
                q = f'SELECT COUNT(*) FROM "{t}"' if kind == "postgresql" else f"SELECT COUNT(*) FROM `{t}`"
                try:
                    n = c.execute(text(q)).scalar()
                except Exception:
                    n = None
                out.append({"table": t, "rows": n})
        eng.dispose()
        return out
    except ValueError:
        raise
    except Exception as ex:
        msg = str(ex).split("\n")[0]
        if "password authentication failed" in msg or "Access denied" in msg:
            msg = "Қолданушы аты немесе құпия сөз қате"
        elif "could not connect" in msg or "Connection refused" in msg or "timeout" in msg.lower() or "Can't connect" in msg:
            msg = "Серверге қосылу мүмкін болмады (хост/порт дұрыс па, сервер қосулы ма?)"
        elif "does not exist" in msg or "Unknown database" in msg:
            msg = "Мұндай деректер қоры жоқ"
        raise ValueError(msg) from None


def ingest_sql(slug: str, kind: str, host: str, port: int, database: str, user: str, password: str, tables: List[str],
               main: Optional[str] = None, row_limit: int = 300_000) -> dict:
    """Таңдалған кестелердің көшірмесін (снимок) тек оқу режимінде алып, жұмыс кеңістігіне жазады."""
    if not tables:
        raise ValueError("Кемінде бір кесте таңдаңыз")
    from sqlalchemy import text
    eng = _engine(kind, host, port, database, user, password)
    data: Dict[str, pd.DataFrame] = {}
    try:
        with eng.connect() as c:
            for t in tables:
                q = f'SELECT * FROM "{t}" LIMIT {int(row_limit)}' if kind == "postgresql" else f"SELECT * FROM `{t}` LIMIT {int(row_limit)}"
                data[t] = pd.read_sql_query(text(q), c)
    finally:
        eng.dispose()
    names = _write_tables(slug, data)
    main_t = names[tables.index(main)] if main in tables else None
    label = SQL_KINDS[kind][0]
    return build_profile(slug, source=f"{label}: {host}/{database}", main_table=main_t)


def use_demo(slug: str) -> dict:
    if not DEMO_DB.exists():
        raise FileNotFoundError("Демо-дерек табылмады (data/demo_olist.db). scripts/make_olist.py іске қосыңыз")
    d = ws_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEMO_DB, db_path(slug))
    return build_profile(slug, source="Демо: Olist (Бразилия e-commerce, ашық датасет)")


def reset(slug: str):
    shutil.rmtree(ws_dir(slug), ignore_errors=True)


# Құпия болуы ықтимал бағандар: әкімшіге автоматты ұсынылады (ол өзі растайды немесе өзгертеді)
CONF_HINT = re.compile(r"phone|tel|mobile|телефон|тел_|ұялы|email|e_mail|mail|iin|иин|жсн|passport|паспорт|card|карта|iban|account|счет|шот|address|адрес|мекенжай|"
                       r"salary|зарплат|жалақы|оклад|bonus|премия|cost|себестоим|өзіндік|margin|маржа|profit|прибыл|пайда|password|пароль|"
                       r"full_name|fio|фио|аты_жөні|birth|туған|дата_рожд", re.I)


def suggest_confidential(columns: List[str]) -> List[str]:
    return [c for c in columns if CONF_HINT.search(c)]


def build_profile(slug: str, source: str, main_table: Optional[str] = None) -> dict:
    p = db_path(slug)
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    tabs = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    if not tabs:
        con.close()
        raise ValueError("Дерекқорда кесте жоқ")
    counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tabs}
    main = main_table if main_table in tabs else max(tabs, key=lambda t: counts[t])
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
        if ID_HINT.search(c) or IDLIKE_SECRET.search(c) or (not is_num and nun > 0.5 * len(s) and nun > 200):
            ids.append(c)
        elif is_num and (nun > 12 or MEASURE_HINT.search(c)):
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
            "columns": list(df.columns), "confidential": suggest_confidential(list(df.columns))}
    save_meta(slug, prof)
    return prof


def save_meta(slug: str, prof: dict) -> None:
    meta_path(slug).write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")


def set_confidential(slug: str, columns: List[str]) -> dict:
    prof = load_meta(slug)
    prof["confidential"] = [c for c in prof["columns"] if c in set(columns)]
    save_meta(slug, prof)
    return prof


def set_main_table(slug: str, table: str) -> dict:
    prof = load_meta(slug)
    if table not in prof["tables"]:
        raise ValueError("Мұндай кесте жоқ")
    return build_profile(slug, prof["source"], main_table=table)


def view_profile(prof: dict, role: str) -> dict:
    """Рөлге қарай профиль: әкімші бәрін көреді, қалғандары үшін құпия бағандар профильден мүлдем алынады.
    Сондықтан SQL агенті оларды «білмейді», ал SQL guard оларға сілтеме жасалса бұғаттайды."""
    if not prof or role == "admin":
        return prof
    hidden = set(prof.get("confidential", []))
    if not hidden:
        return prof
    v = dict(prof)
    v["measures"] = [c for c in prof["measures"] if c not in hidden]
    v["dims"] = [c for c in prof["dims"] if c not in hidden]
    v["columns"] = [c for c in prof["columns"] if c not in hidden]
    v["dim_values"] = {k: x for k, x in prof.get("dim_values", {}).items() if k not in hidden}
    for key in ("id_col", "customer_col", "date_col"):
        if prof.get(key) in hidden:
            v[key] = None
    if prof.get("date_col") in hidden:
        v["date_from"] = v["date_to"] = None
    return v


def preview(slug: str, n: int = 20, role: str = "admin") -> pd.DataFrame:
    """Алғашқы n жол. Әкімші емес болса құпия бағандар алынып тасталады."""
    prof = view_profile(load_meta(slug), role)
    cols = ", ".join(f'"{c}"' for c in prof["columns"])
    con = sqlite3.connect(f"file:{db_path(slug)}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(f'SELECT {cols} FROM "{prof["table"]}" LIMIT {int(n)}', con)
    finally:
        con.close()
