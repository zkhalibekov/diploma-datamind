"""Басты бет (дашборд): компания деректерінің автоматты шолуы. Барлық SQL guard арқылы, тек оқу режимінде орындалады."""
import re
import sqlite3
from typing import Any, Dict

import numpy as np
import pandas as pd

from . import tenant
from .guard import execute_readonly
from .tenant_engine import _pick


def _q(ws: str, prof: dict, sql: str, params=()):
    return execute_readonly(sql, tuple(params), db_path=str(tenant.db_path(ws)), allowed_tables=set(prof["tables"]), pii_columns=set(), max_rows=500)


def main_measure(prof: dict):
    return _pick(prof["measures"], r"revenue|sales|amount|total|выруч|сумм|сома|түсім|price") or (prof["measures"][0] if prof["measures"] else None)


def overview(ws: str, role: str = "admin") -> Dict[str, Any]:
    """Басты бет. Рөлге қарай: әкімші емес болса құпия бағандар (мысалы, маржа) дашбордқа шықпайды."""
    prof = tenant.view_profile(tenant.load_meta(ws), role)
    t, dc, m = prof["table"], prof.get("date_col"), main_measure(prof)
    out: Dict[str, Any] = {"measure": m, "kpis": {}, "monthly": None, "top": None, "share": None, "quality": None, "yoy": None}
    agg = f'SUM("{m}")' if m else "COUNT(*)"
    out["kpis"]["total"] = _q(ws, prof, f"SELECT {agg} FROM {t}")[1][0][0]
    out["kpis"]["rows"] = prof["rows"]
    if prof.get("id_col"):
        n = _q(ws, prof, f'SELECT COUNT(DISTINCT "{prof["id_col"]}") FROM {t}')[1][0][0]
        out["kpis"]["orders"] = n
        if m and n:
            out["kpis"]["avg_order"] = out["kpis"]["total"] / n
    if prof.get("customer_col"):
        out["kpis"]["customers"] = _q(ws, prof, f'SELECT COUNT(DISTINCT "{prof["customer_col"]}") FROM {t}')[1][0][0]
    if dc:
        cols, rows, _ = _q(ws, prof, f'SELECT substr("{dc}",1,7) AS month, {agg} AS value FROM {t} GROUP BY month ORDER BY month')
        out["monthly"] = pd.DataFrame(rows, columns=cols)
        cols, rows, _ = _q(ws, prof, f'SELECT substr("{dc}",1,4) AS year, {agg} AS value FROM {t} GROUP BY year ORDER BY year')
        mm = out["monthly"].copy()
        mm["y"], mm["m"] = mm.month.str[:4], mm.month.str[5:]
        ys = sorted(mm.y.unique())
        if len(ys) >= 2:
            cur, prev = ys[-1], ys[-2]
            months = set(mm[mm.y == cur].m)
            a = float(mm[(mm.y == prev) & mm.m.isin(months)].value.sum())
            b = float(mm[mm.y == cur].value.sum())
            if a:
                out["yoy"] = (prev, cur, (b - a) / a * 100, len(months))
    dims = prof["dims"]
    d1 = _pick(dims, r"categ|group|type|катег|санат") or (dims[0] if dims else None)
    d2 = _pick([d for d in dims if d != d1], r"payment|state|region|status|channel|city|оплат|төлем") or next((d for d in dims if d != d1), None)
    if d1:
        cols, rows, _ = _q(ws, prof, f'SELECT "{d1}" AS name, {agg} AS value FROM {t} GROUP BY "{d1}" ORDER BY value DESC LIMIT 8')
        out["top"] = (d1, pd.DataFrame(rows, columns=cols))
    if d2:
        cols, rows, _ = _q(ws, prof, f'SELECT "{d2}" AS name, {agg} AS value FROM {t} GROUP BY "{d2}" ORDER BY value DESC LIMIT 6')
        out["share"] = (d2, pd.DataFrame(rows, columns=cols))
    out["quality"] = quality(ws, prof)
    return out


def quality(ws: str, prof: dict) -> dict:
    """Деректер сапасы (тазалау агентінің бастапқы нұсқасы): бос мәндер, қайталанған жолдар."""
    con = sqlite3.connect(f"file:{tenant.db_path(ws)}?mode=ro", uri=True)
    try:
        cols = ", ".join(f'"{c}"' for c in prof["columns"])
        df = pd.read_sql_query(f'SELECT {cols} FROM "{prof["table"]}" LIMIT 50000', con)
    finally:
        con.close()
    nulls = (df.isna().mean() * 100).round(1)
    nulls = nulls[nulls > 0].sort_values(ascending=False)
    return {"sample_rows": len(df), "dups": int(df.duplicated().sum()), "nulls": nulls.head(5).to_dict(),
            "score": float(max(0, round(100 - float(df.isna().mean().mean() * 100) - 100 * float(df.duplicated().mean()), 1)))}


def eda(ws: str, role: str = "admin") -> dict:
    """Зерттеу агенті: сандық бағандардың сипаттамалық статистикасы және корреляциясы (тек рұқсат етілген бағандар)."""
    prof = tenant.view_profile(tenant.load_meta(ws), role)
    if not prof["measures"]:
        return {"describe": pd.DataFrame(), "corr": None}
    con = sqlite3.connect(f"file:{tenant.db_path(ws)}?mode=ro", uri=True)
    try:
        cols = ", ".join(f'"{c}"' for c in prof["measures"])
        df = pd.read_sql_query(f'SELECT {cols} FROM "{prof["table"]}"', con)
    finally:
        con.close()
    desc = df.describe().T[["mean", "50%", "std", "min", "max"]].rename(columns={"50%": "median"}).round(2)
    corr = df.corr().round(2) if df.shape[1] > 1 else None
    return {"describe": desc, "corr": corr}
