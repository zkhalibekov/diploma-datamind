"""Гибридті шешім модулі: алдын ала ережелер -> ML (ниет) -> NLU -> SQL агент -> SQL guard -> талдау -> кейінгі ережелер.

Әр қадамда іске қосылған ереже тізімге жазылады (түсіндіру механизмі). Шешім түрлері:
  answered     - сұрауға жауап берілді (SQL орындалды);
  blocked      - қауіпсіздік ережесі бұғаттады, SQL орындалмады;
  needs_review - жүйе сенімсіз / деректер жеткіліксіз: «маманның тексеруі қажет»;
  rejected     - сұрақ тақырыптан тыс (R16) немесе кіріс қате (R5-R8).
"""
import time
import uuid
from typing import Any, Dict, List, Optional

from . import ml, rules as R
from .analyst import analyze
from .guard import GuardError, execute_readonly
from .nlu import extract, data_range
from .reporter import build_report
from .rules import RuleHit, hit
from .schema import DIMENSIONS, INTENT_KZ, METRICS
from .sqlgen import build_sql
from .text import detect_language

VERSION = "1.0.0"

MSG = {
    "blocked": {
        "kk": "Сұрау бұғатталды: DataMind тек оқу режимінде жұмыс істейді және құпия деректерді бермейді. Мысалы: «2025 жылы санат бойынша түсім».",
        "ru": "Запрос заблокирован: DataMind работает только в режиме чтения и не выдаёт конфиденциальные данные. Пример: «выручка по категориям за 2025 год».",
        "en": "Request blocked: DataMind is read-only and never returns confidential data. Example: “revenue by category in 2025”.",
    },
    "offtopic": {
        "kk": "Мен тек дүкеннің сатылым деректері туралы сұрақтарға жауап беремін (түсім, тапсырыс, клиенттер, санаттар, қалалар).",
        "ru": "Я отвечаю только на вопросы о данных продаж магазина (выручка, заказы, клиенты, категории, города).",
        "en": "I only answer questions about the shop's sales data (revenue, orders, customers, categories, cities).",
    },
    "low_conf": {
        "kk": "Сұрақты нақты түсінбедім (сенімділік {c}%). Маманның тексеруі қажет: метриканы, топтауды және кезеңді нақтылап жазыңыз.",
        "ru": "Я не уверен, что правильно понял вопрос (уверенность {c}%). Нужна проверка специалиста: уточните метрику, группировку и период.",
        "en": "I am not sure I understood the question (confidence {c}%). Specialist review needed: please specify metric, grouping and period.",
    },
    "need_dim": {
        "kk": "Қандай өлшем бойынша топтау керек? Қолжетімді өлшемдер: санат, қала, бренд, төлем тәсілі, сегмент.",
        "ru": "По какому признаку группировать? Доступно: категория, город, бренд, способ оплаты, сегмент.",
        "en": "What should I group by? Available: category, city, brand, payment method, segment.",
    },
    "bad_dim": {
        "kk": "«{x}» өлшемі бойынша талдау қолдау көрсетілмейді. Қолжетімді өлшемдер: санат, қала, бренд, төлем тәсілі, сегмент.",
        "ru": "Анализ по признаку «{x}» не поддерживается. Доступно: категория, город, бренд, способ оплаты, сегмент.",
        "en": "Analysis by “{x}” is not supported. Available: category, city, brand, payment method, segment.",
    },
    "no_period": {
        "kk": "Сұралған кезеңде деректер жоқ. Деректер аралығы: {lo} - {hi}. Маманның тексеруі қажет.",
        "ru": "За запрошенный период данных нет. Диапазон данных: {lo} - {hi}. Нужна проверка специалиста.",
        "en": "There is no data for the requested period. Data range: {lo} - {hi}. Specialist review needed.",
    },
    "guard": {
        "kk": "Жасалған SQL қауіпсіздік тексеруінен өтпеді ({rule}). Сұрау орындалмады.",
        "ru": "Сгенерированный SQL не прошёл проверку безопасности ({rule}). Запрос не выполнен.",
        "en": "The generated SQL failed the safety check ({rule}). The query was not executed.",
    },
    "input": {"kk": "Кіріс деректері қате.", "ru": "Некорректные входные данные.", "en": "Invalid input."},
}


def _base(question, lang) -> Dict[str, Any]:
    return {"request_id": uuid.uuid4().hex[:12], "decision": None, "source": None, "question": question if isinstance(question, str) else str(question),
            "language": lang, "intent": None, "intent_label": None, "confidence": None, "intent_probabilities": None, "entities": None, "sql": None,
            "params": None, "columns": [], "rows": [], "n_rows": 0, "truncated": False, "report": None, "analysis": None, "message": "",
            "rules_fired": [], "trace": [], "version": VERSION}


def _finish(res: Dict[str, Any], t0: float, hits: List[RuleHit], log: bool) -> Dict[str, Any]:
    res["rules_fired"] = [h.to_dict() for h in hits]
    res["latency_ms"] = round((time.time() - t0) * 1000, 1)
    if log:
        try:
            from .logger import log_decision
            log_decision({**res, "rules": [h.rule_id for h in hits]})
        except Exception:  # журнал қатесі жүйені құлатпауы керек
            pass
    return res


def decide(question: Any, max_rows: int = 50, explain: bool = False, log: bool = True, db_path: Optional[str] = None) -> Dict[str, Any]:
    t0 = time.time()
    lang = detect_language(question) if isinstance(question, str) else "other"
    res = _base(question, lang)
    ml_lang = lang if lang in ("kk", "ru", "en") else "en"
    hits: List[RuleHit] = []
    tr = res["trace"]

    # 1) R5-R8 валидация + R1-R4 қатаң бұғаттау (ML-ге дейін)
    hits += R.check_input(question, lang)
    tr.append("1. Кіріс тексеру (R1-R8): " + (", ".join(h.rule_id for h in hits) if hits else "ереже іске қосылған жоқ"))
    if R.is_rejecting(hits):
        res.update(decision="rejected", source="rule", message=hits[0].message)
        res["http_status"] = 400
        return _finish(res, t0, hits, log)
    if R.is_blocking(hits):
        res.update(decision="blocked", source="rule", message=MSG["blocked"][ml_lang])
        return _finish(res, t0, hits, log)

    # 2) ML: ниетті анықтау
    intent, conf, proba = ml.predict(question)
    res.update(intent=intent, intent_label=INTENT_KZ[intent], confidence=round(conf, 4), intent_probabilities=proba)
    tr.append(f"2. ML ниет: {intent} (сенімділік {conf:.2f})")
    if explain:
        res["top_features"] = ml.explain(question, intent)

    # R15: ML «unsafe» (ереже өткізіп жіберген, бірақ модель қауіп көрсе)
    if proba.get("unsafe", 0) >= R.CONF_UNSAFE:
        hits.append(hit("R15", f"ML «unsafe» ықтималдығы {proba['unsafe']:.2f} ≥ {R.CONF_UNSAFE}"))
        res.update(decision="blocked", source="ml", message=MSG["blocked"][ml_lang])
        tr.append("3. R15: ML қауіпті деп тапты -> бұғатталды")
        return _finish(res, t0, hits, log)
    # R16: тақырыптан тыс
    if intent == "offtopic" and conf >= R.CONF_REVIEW:
        hits.append(hit("R16", "Сұрақ дүкен деректеріне қатысты емес"))
        res.update(decision="rejected", source="ml", message=MSG["offtopic"][ml_lang])
        tr.append("3. R16: тақырыптан тыс")
        return _finish(res, t0, hits, log)
    # R13: сенімсіздік
    if conf < R.CONF_REVIEW or intent in ("unsafe", "offtopic"):
        hits.append(hit("R13", f"ML сенімділігі {conf:.2f} < {R.CONF_REVIEW}"))
        res.update(decision="needs_review", source="ml", message=MSG["low_conf"][ml_lang].format(c=round(conf * 100)))
        tr.append("3. R13: сенімділік төмен -> маманның тексеруі қажет")
        return _finish(res, t0, hits, log)

    # 3) NLU: метрика, өлшем, кезең
    lo, hi = data_range(db_path) if db_path else data_range()
    e = extract(question, lo, hi)
    res["entities"] = e.to_dict()
    tr.append(f"3. NLU: метрика={e.metric}, өлшем={e.dimension}, кезең={e.period_label}, сүзгілер={e.filters}")
    if e.top_n_clipped:
        hits.append(hit("R9", f"Топ-N аралыққа келтірілді: {e.top_n}"))
    if e.period_out_of_range:
        hits.append(hit("R10", f"Кезең деректер аралығынан тыс ({lo} - {hi})"))
        res.update(decision="needs_review", source="rule", message=MSG["no_period"][ml_lang].format(lo=lo, hi=hi))
        return _finish(res, t0, hits, log)
    if e.unsupported_dimension:
        hits.append(hit("R11", f"Қолдау көрсетілмейтін өлшем: {e.unsupported_dimension}"))
        res.update(decision="needs_review", source="rule", message=MSG["bad_dim"][ml_lang].format(x=e.unsupported_dimension))
        return _finish(res, t0, hits, log)
    if e.metric_assumed:
        hits.append(hit("R12", "Метрика көрсетілмеді: әдепкі «түсім» алынды"))

    # 4) R14: ML мен NLU арасындағы келісім
    if intent in ("kpi", "comparison", "ranking", "share") and e.wants_trend_dim and e.dimension is None:
        hits.append(hit("R14", f"«{intent}» ниеті мен уақыттық белгі сәйкес келмеді: ниет «trend» деп түзетілді"))
        intent = "trend"
    if intent == "kpi" and e.dimension is not None:
        hits.append(hit("R14", "KPI ниеті, бірақ өлшем бойынша топтау сұралды: ниет «comparison» деп түзетілді"))
        intent = "comparison"
    if intent == "trend" and e.dimension not in (None, "month"):
        hits.append(hit("R14", f"Динамика ай бойынша есептеледі; «{e.dimension}» өлшемі тек сүзгі ретінде қолданылады"))
        e.dimension = "month"
    if intent in ("ranking", "comparison", "share") and e.dimension is None and not e.two_years and not (intent == "share" and e.filters):
        hits.append(hit("R14", "Топтау өлшемі табылмады"))
        res.update(decision="needs_review", source="rule", message=MSG["need_dim"][ml_lang])
        res["intent"], res["intent_label"] = intent, INTENT_KZ[intent]
        return _finish(res, t0, hits, log)
    if intent == "share" and not METRICS[e.metric]["additive"]:
        hits.append(hit("R14", f"«{e.metric}» қосындылануға жатпайды: үлес орнына салыстыру көрсетіледі"))
        intent = "comparison"
    res["intent"], res["intent_label"] = intent, INTENT_KZ[intent]
    tr.append(f"4. R14: түпкілікті ниет = {intent}")

    # 5) SQL агент -> SQL guard -> орындау (R17-R19)
    plan = build_sql(intent, e)
    res["sql"], res["params"] = plan.sql, list(plan.params)
    try:
        cols, rows, meta = execute_readonly(plan.sql, plan.params, **({"db_path": db_path} if db_path else {}))
    except GuardError as ex:
        hits.append(hit(ex.rule_id, ex.message))
        res.update(decision="blocked", source="sql_guard", message=MSG["guard"][ml_lang].format(rule=ex.rule_id))
        tr.append(f"5. SQL guard: {ex.rule_id} -> орындалмады")
        return _finish(res, t0, hits, log)
    tr.append(f"5. SQL орындалды: {len(rows)} жол, {meta['elapsed_ms']} мс")
    res.update(columns=cols, n_rows=len(rows), truncated=meta["truncated"])
    res["rows"] = [list(r) for r in rows[: max(1, min(max_rows, R.MAX_ROWS))]]
    if meta["truncated"]:
        hits.append(hit("R19", f"Нәтиже {R.MAX_ROWS} жолға дейін шектелді"))

    # 6) Талдаушы және баяндамашы агенттер, кейінгі ережелер (R20-R22)
    ana = analyze(intent, e.metric, cols, rows, plan.note, e.two_years)
    if ana.get("empty"):
        hits.append(hit("R20", "Нәтиже бос: кезеңді кеңейтуді ұсын"))
    if "R21" in ana.get("warnings", []):
        hits.append(hit("R21", "Нүкте саны аз: қорытынды сенімсіз болуы мүмкін"))
    hits.append(hit("R22", "Метрика тек «completed» тапсырыстар бойынша есептелді"))
    res["analysis"] = {k: v for k, v in ana.items() if k not in ("months", "values", "names")} | {"series": {"x": ana.get("months") or ana.get("names"), "y": ana.get("values")}}
    res["report"] = build_report(ml_lang, intent, e.metric, e.period_label, ana, plan.group_dim if plan.group_dim not in ("month", "year") else plan.group_dim)
    res.update(decision="answered", source="hybrid", message=res["report"]["headline"])
    tr.append("6. Талдау және есеп дайын")
    return _finish(res, t0, hits, log)
