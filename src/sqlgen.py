"""SQL агенті: ниет пен NLU нәтижесінен параметрлі SQL (SQLite) құрастырады."""
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .nlu import Entities
from .schema import METRICS, DIMENSIONS
from .rules import MAX_ROWS

FROM_SQL = (
    "FROM orders o "
    "JOIN order_items oi ON oi.order_id = o.id "
    "JOIN products p ON p.id = oi.product_id "
    "JOIN categories c ON c.id = p.category_id "
    "JOIN customers cu ON cu.id = o.customer_id"
)
# R22: бизнес-анықтама. Түсім, орташа чек, тапсырыс және клиент саны тек аяқталған тапсырыстар бойынша
STATUS_FILTER = "o.status = 'completed'"
_FILTER_COL = {"city": "cu.city", "category": "c.name", "brand": "p.brand", "payment_method": "o.payment_method", "segment": "cu.segment"}


@dataclass
class SqlPlan:
    sql: str
    params: Tuple
    columns: List[str]
    group_dim: Optional[str]
    note: str = ""


def _where(e: Entities):
    conds, params = [STATUS_FILTER], []
    if e.date_from:
        conds.append("o.order_date BETWEEN ? AND ?")
        params += [e.date_from, e.date_to]
    for col, val in e.filters:
        conds.append(f"{_FILTER_COL[col]} = ?")
        params.append(val)
    return " AND ".join(conds), params


def build_sql(intent: str, e: Entities) -> SqlPlan:
    metric = METRICS[e.metric]["sql"]
    where, params = _where(e)
    dim = e.dimension
    if intent == "kpi":
        sql = f"SELECT {metric} AS value {FROM_SQL} WHERE {where}"
        return SqlPlan(sql, tuple(params), ["value"], None)

    if intent in ("trend", "anomaly") and (dim in (None, "month") or intent == "trend"):
        if intent == "anomaly" and dim not in (None, "month"):
            pass
        else:
            d = DIMENSIONS["month"]["sql"]
            sql = f"SELECT {d} AS month, {metric} AS value {FROM_SQL} WHERE {where} GROUP BY 1 ORDER BY 1 LIMIT {MAX_ROWS}"
            return SqlPlan(sql, tuple(params), ["month", "value"], "month")

    if intent == "anomaly":  # өлшем бойынша да, ай бойынша да
        d = DIMENSIONS[dim]["sql"]
        m = DIMENSIONS["month"]["sql"]
        sql = (f"SELECT {d} AS {dim}, {m} AS month, {metric} AS value {FROM_SQL} WHERE {where} "
               f"GROUP BY 1, 2 ORDER BY 1, 2 LIMIT {MAX_ROWS}")
        return SqlPlan(sql, tuple(params), [dim, "month", "value"], dim)

    if e.two_years and intent == "comparison":
        y = DIMENSIONS["year"]["sql"]
        if dim and dim not in ("month", "year"):
            d = DIMENSIONS[dim]["sql"]
            sql = (f"SELECT {d} AS {dim}, {y} AS year, {metric} AS value {FROM_SQL} WHERE {where} "
                   f"GROUP BY 1, 2 ORDER BY 1, 2 LIMIT {MAX_ROWS}")
            return SqlPlan(sql, tuple(params), [dim, "year", "value"], dim)
        sql = f"SELECT {y} AS year, {metric} AS value {FROM_SQL} WHERE {where} GROUP BY 1 ORDER BY 1 LIMIT {MAX_ROWS}"
        return SqlPlan(sql, tuple(params), ["year", "value"], "year")

    if intent == "share" and dim is None and e.filters and METRICS[e.metric]["additive"]:
        # "Ноутбуктердің түсімдегі үлесі": сүзгі бөлігі / жалпы
        part_cond = " AND ".join(f"{_FILTER_COL[c]} = ?" for c, _ in e.filters)
        part_params = [v for _, v in e.filters]
        base = [STATUS_FILTER]
        bparams = []
        if e.date_from:
            base.append("o.order_date BETWEEN ? AND ?")
            bparams += [e.date_from, e.date_to]
        expr = METRICS[e.metric]["sql"]
        part_expr = expr.replace("SUM(", f"SUM(CASE WHEN {part_cond} THEN ", 1)
        part_expr = part_expr.replace(")", " END)", 1) if expr.startswith("SUM(") else f"SUM(CASE WHEN {part_cond} THEN 1 ELSE 0 END)"
        if expr.startswith("COUNT(DISTINCT"):
            part_expr = f"COUNT(DISTINCT CASE WHEN {part_cond} THEN o.id END)"
        sql = f"SELECT {part_expr} AS part, {expr} AS total {FROM_SQL} WHERE {' AND '.join(base)}"
        return SqlPlan(sql, tuple(part_params + bparams), ["part", "total"], None, note="share_part")

    d = DIMENSIONS[dim]["sql"]
    inner = f"SELECT {d} AS {dim}, {metric} AS value {FROM_SQL} WHERE {where} GROUP BY 1"
    additive = METRICS[e.metric]["additive"]
    if intent == "ranking":
        n = e.top_n or 5
        if additive:
            sql = (f"SELECT {dim}, value, ROUND(100.0 * value / SUM(value) OVER (), 2) AS share_pct FROM ({inner}) "
                   f"ORDER BY value DESC LIMIT {int(n)}")
            return SqlPlan(sql, tuple(params), [dim, "value", "share_pct"], dim)
        sql = f"SELECT {dim}, value FROM ({inner}) ORDER BY value DESC LIMIT {int(n)}"
        return SqlPlan(sql, tuple(params), [dim, "value"], dim)
    # comparison / share
    if intent == "share" and additive:
        sql = (f"SELECT {dim}, value, ROUND(100.0 * value / SUM(value) OVER (), 2) AS share_pct FROM ({inner}) "
               f"ORDER BY value DESC LIMIT {MAX_ROWS}")
        return SqlPlan(sql, tuple(params), [dim, "value", "share_pct"], dim)
    sql = f"SELECT {dim}, value FROM ({inner}) ORDER BY value DESC LIMIT {MAX_ROWS}"
    return SqlPlan(sql, tuple(params), [dim, "value"], dim)
