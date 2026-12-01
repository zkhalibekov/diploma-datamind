"""Оркестратор: сұрақты қабылдап, қажет агенттерге бөледі және нәтижені жинайды.

Агенттер: 1 Деректерді тазалау, 2 SQL, 3 Зерттеу (EDA), 4 Аномалия/болжам, 5 Визуализация, 6 Есеп.
Күйі (бүгін): 1 бастапқы (сапа есебі), 2 жұмыс істейді, 3 жұмыс істейді, 4 аномалия бар/болжам жоспарда, 5 негізгі, 6 жұмыс істейді.
"""
import re
from typing import Any, Dict

from . import dashboard, tenant_engine

AGENTS = [
    ("🧹", "Деректерді тазалау", "beta", "Бос мәндер мен қайталанған жолдарды табады"),
    ("🗄️", "SQL агенті", "ok", "Сұрақты қауіпсіз SQL-ге айналдырады"),
    ("🔎", "Зерттеу (EDA)", "ok", "Орташа, медиана, корреляция"),
    ("🚨", "Аномалия және болжам", "beta", "Ауытқуларды табады; болжам — жоспарда"),
    ("📈", "Визуализация", "ok", "Нәтижеге сәйкес график салады"),
    ("📝", "Есеп (Report)", "ok", "Қорытындыны kk / ru / en жазады"),
]
EDA_PAT = r"статистик|корреляц|сипаттама|корреляция|describe|summary|correlat|statistic|распределен|орташа\s+мән\s+мен"
QUALITY_PAT = r"качеств\w*\s+данн|пропуск|дубликат|бос\s+мән|қайталан|data\s+quality|missing|duplicate|сапа|чист|тазала"


def run(ws: str, question: str, max_rows: int = 50, role: str = "admin") -> Dict[str, Any]:
    """role: сұрақ қойған қолданушының рөлі. Әкімші емес болса, құпия бағандар барлық агенттен жасырылады."""
    ql = question.lower()
    route = ["🧭 Оркестратор"]
    if re.search(QUALITY_PAT, ql):
        from . import tenant
        prof = tenant.view_profile(tenant.load_meta(ws), role)
        qual = dashboard.quality(ws, prof)
        res = tenant_engine._base(question, "kk")
        res.update(decision="answered", source="agent", intent_label="Деректер сапасы", latency_ms=0, report={"headline": f"Деректер сапасы: {qual['score']}/100. Қайталанған жол: {qual['dups']}. "
                   f"Бос мәні бар бағандар: {', '.join(f'{k} ({v}%)' for k, v in qual['nulls'].items()) or 'жоқ'}.", "details": [], "notes": [f"Тексерілген жол: {qual['sample_rows']}"]})
        res["agents"] = route + ["🧹 Тазалау агенті", "📝 Есеп агенті"]
        res["extra"] = {"quality": qual}
        return res
    if re.search(EDA_PAT, ql):
        res = tenant_engine._base(question, "ru")
        e = dashboard.eda(ws, role)
        res.update(decision="answered", source="agent", intent_label="Зерттеу (EDA)", latency_ms=0,
                   report={"headline": "Сандық бағандардың сипаттамалық статистикасы және корреляциясы.", "details": [], "notes": []})
        res["agents"] = route + ["🔎 Зерттеу агенті", "📈 Визуализация агенті", "📝 Есеп агенті"]
        res["extra"] = {"eda": e}
        return res
    res = tenant_engine.ask(ws, question, max_rows=max_rows, explain=True, role=role)
    chain = route + ["🗄️ SQL агенті"]
    if res["decision"] == "answered":
        if res.get("intent") == "anomaly":
            chain.append("🚨 Аномалия агенті")
        chain += ["📈 Визуализация агенті", "📝 Есеп агенті"]
    elif res["decision"] in ("blocked", "rejected"):
        chain = route + ["🛡️ Қауіпсіздік агенті"]
    res["agents"] = chain
    return res
