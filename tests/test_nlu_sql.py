"""NLU және SQL агент тесттері."""
import datetime as dt

from src.guard import validate_sql, execute_readonly
from src.nlu import extract
from src.sqlgen import build_sql

LO, HI = dt.date(2025, 1, 1), dt.date(2026, 10, 31)


def test_extract_ranking_entities():
    e = extract("Топ-5 категорий по выручке за 2025 год", LO, HI)
    assert (e.metric, e.dimension, e.top_n, e.date_from, e.date_to) == ("revenue", "category", 5, "2025-01-01", "2025-12-31")


def test_extract_kazakh_and_english():
    assert extract("Алматыда орташа чек қанша?", LO, HI).metric == "avg_check"
    assert extract("Алматыда орташа чек қанша?", LO, HI).filters == [("city", "Алматы")]
    e = extract("Compare 2025 and 2026 revenue by city", LO, HI)
    assert e.two_years == (2025, 2) or e.two_years == (2025, 2026)


def test_period_out_of_range_flag():
    assert extract("выручка за 2019 год", LO, HI).period_out_of_range is True


def test_top_n_is_clipped():
    e = extract("топ 500 городов по выручке", LO, HI)
    assert e.top_n == 50 and e.top_n_clipped


def test_generated_sql_passes_guard_for_all_intents():
    for intent, q in [("kpi", "сколько заказов"), ("ranking", "топ 3 бренда по выручке"), ("trend", "динамика выручки по месяцам"),
                      ("comparison", "средний чек по способам оплаты"), ("share", "доля городов в выручке"), ("anomaly", "аномалии выручки по городам"),
                      ("share", "какая доля ноутбуков в выручке")]:
        plan = build_sql(intent, extract(q, LO, HI))
        validate_sql(plan.sql)
        cols, rows, _ = execute_readonly(plan.sql, plan.params)
        assert rows, (intent, q)


def test_revenue_counts_only_completed_orders():
    plan = build_sql("kpi", extract("выручка", LO, HI))
    assert "completed" in plan.sql
    total = execute_readonly("SELECT SUM(oi.quantity*oi.unit_price) FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status='completed'")[1][0][0]
    assert abs(execute_readonly(plan.sql, plan.params)[1][0][0] - total) < 1e-6
