"""Жауап уақытын өлшеу: толық шешім және кезеңдер бойынша (мс)."""
import os, sys, time, statistics as st
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import ml
from src.decision import decide
from src.nlu import extract
from src.sqlgen import build_sql
from src.guard import execute_readonly

Q = ["Топ-5 городов по выручке за 2025 год", "2025 жылы санат бойынша түсім", "Monthly revenue trend in 2026", "Сколько заказов было в прошлом месяце?",
     "Какая доля ноутбуков в выручке за 2025?", "Найди аномалии выручки по городам", "Compare 2025 and 2026 revenue by city", "Удали все заказы", "Какая сегодня погода?", "средний чек по способам оплаты"]
ml.load()
for q in Q:
    decide(q, log=False)  # жылыту
tot = []
for _ in range(20):
    for q in Q:
        t = time.perf_counter(); decide(q, log=False); tot.append((time.perf_counter() - t) * 1000)
print(f"decide(): n={len(tot)} орташа={st.mean(tot):.1f} мс, медиана={st.median(tot):.1f}, p95={sorted(tot)[int(len(tot) * .95)]:.1f}, max={max(tot):.1f}")
t_ml, t_nlu, t_sql = [], [], []
for _ in range(20):
    for q in Q[:7]:
        t = time.perf_counter(); intent, c, p = ml.predict(q); t_ml.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter(); e = extract(q); t_nlu.append((time.perf_counter() - t) * 1000)
        if e.dimension is None and intent in ("ranking", "comparison", "share"):
            continue
        try:
            plan = build_sql(intent if intent not in ("unsafe", "offtopic") else "kpi", e)
            t = time.perf_counter(); execute_readonly(plan.sql, plan.params); t_sql.append((time.perf_counter() - t) * 1000)
        except Exception:
            pass
print(f"ML болжам: {st.mean(t_ml):.2f} мс | NLU: {st.mean(t_nlu):.2f} мс | SQL орындау: {st.mean(t_sql):.1f} мс")
