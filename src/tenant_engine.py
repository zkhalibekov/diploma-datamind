"""Компания деректері бойынша жалпы (схемаға тәуелсіз) сұрақ-жауап қозғалтқышы.

Тізбек: ережелер R1-R8 -> ML ниет -> NLU (кезең, Топ-N) + схемаға бейімделген метрика/өлшем -> SQL -> SQL guard (тек SELECT, тек компания кестесі)
-> талдаушы -> баяндамашы (kk/ru/en). Ережелер мен ML қабаты барлық компания үшін ортақ, ал SQL әр компанияның профиліне бейімделеді.
"""
import re
import time
import uuid
import datetime as dt
from typing import Any, Dict, List, Optional

import numpy as np

from . import ml, rules as R, tenant
from .analyst import robust_z
from .guard import GuardError, execute_readonly
from .nlu import extract
from .rules import hit
from .schema import INTENT_KZ
from .text import detect_language

# ---- сөздіктер: сұрақтағы сөз -> баған атауының үлгісі ----
MEASURE_WORDS = [
    (r"выруч|түсім|revenue|продаж|сатылым|sales|оборот|сумм|сома|amount", r"revenue|sales|amount|total|price|payment|value|sum|сумм|сома|выруч|түсім"),
    (r"доставк|freight|жеткізу|shipping", r"freight|shipping|delivery|доставк"),
    (r"оценк|рейтинг|review|score|баға|rating", r"score|rating|review|оценк|баға"),
    (r"цен|баға|price|бағасы", r"price|цен|баға"),
]
DIM_WORDS = [
    (r"категор|санат|categor", r"categ|group|type|катег|санат"),
    (r"город|қала|\bcity|cities|cit", r"city|town|город|қала"),
    (r"штат|state|регион|өңір|облас|region", r"state|region|province|штат|регион|облас"),
    (r"оплат|төлем|payment", r"payment|оплат|төлем"),
    (r"статус|мәртебе|status", r"status|статус"),
    (r"бренд|brand|марк", r"brand|бренд"),
    (r"пол\b|gender|жыныс", r"gender|sex|пол"),
    (r"канал|channel", r"channel|канал"),
    (r"оценк|рейтинг|review|баға|score|rating", r"score|rating|review|оценк"),
]
COUNT_PAT = r"сколько\s+заказ|заказ\w*\s+(?:было|сколько)|число\s+заказ|количество\s+заказ|тапсырыс\s+саны|қанша\s+тапсырыс|тапсырыс|заказ|how\s+many\s+orders|number\s+of\s+orders|orders"
CUST_PAT = r"клиент|покупател|customer|тұтынушы|сатып\s+алушы|buyers"
AVG_PAT = r"средн|орташа|average|avg|mean"
TREND_PAT = r"динамик|тренд|помесяч|по\s+месяц|ай\s+бойынша|айлар|monthly|trend|by\s+month|over\s+time|по\s+времени"

MSG = {
    "blocked": {"kk": "Сұрау бұғатталды: DataMind тек оқу режимінде жұмыс істейді және құпия деректерді бермейді.",
                "ru": "Запрос заблокирован: DataMind работает только в режиме чтения и не выдаёт конфиденциальные данные.",
                "en": "Request blocked: DataMind is read-only and never returns confidential data."},
    "offtopic": {"kk": "Мен тек сіздің компанияңыздың жүктелген деректері туралы сұрақтарға жауап беремін.",
                 "ru": "Я отвечаю только на вопросы о загруженных данных вашей компании.",
                 "en": "I only answer questions about your company's uploaded data."},
    "low_conf": {"kk": "Сұрақты нақты түсінбедім (сенімділік {c}%). Метриканы, топтауды және кезеңді нақтылап жазыңыз.",
                 "ru": "Я не уверен, что правильно понял вопрос (уверенность {c}%). Уточните метрику, группировку и период.",
                 "en": "I am not sure I understood the question (confidence {c}%). Please specify metric, grouping and period."},
    "need_dim": {"kk": "Қандай өлшем бойынша топтау керек? Қолжетімді өлшемдер: {dims}.",
                 "ru": "По какому признаку группировать? Доступно: {dims}.",
                 "en": "What should I group by? Available: {dims}."},
    "no_period": {"kk": "Сұралған кезеңде деректер жоқ. Деректер аралығы: {lo} - {hi}.",
                  "ru": "За запрошенный период данных нет. Диапазон данных: {lo} - {hi}.",
                  "en": "There is no data for the requested period. Data range: {lo} - {hi}."},
    "no_date": {"kk": "Бұл деректерде күн бағаны табылмады, сондықтан кезең/динамика бойынша талдау мүмкін емес.",
                "ru": "В этих данных не найден столбец с датой, поэтому анализ по периодам/динамике невозможен.",
                "en": "No date column was found in this data, so period/trend analysis is not possible."},
    "guard": {"kk": "Жасалған SQL қауіпсіздік тексеруінен өтпеді ({rule}). Сұрау орындалмады.",
              "ru": "Сгенерированный SQL не прошёл проверку безопасности ({rule}). Запрос не выполнен.",
              "en": "The generated SQL failed the safety check ({rule}). The query was not executed."},
    "empty": {"kk": "Бұл сұраныс бойынша деректер табылмады.", "ru": "По этому запросу данных не найдено.", "en": "No data found for this query."},
    "no_measure": {"kk": "Деректерде сандық баған табылмады: тек тапсырыс/жол санын есептей аламын.",
                   "ru": "В данных не найдено числовых столбцов: могу считать только число заказов/строк.",
                   "en": "No numeric column found: I can only count orders/rows."},
}


def _fmt(x: float, L: str = "kk") -> str:
    U = {"kk": ("млрд", "млн", "мың"), "ru": ("млрд", "млн", "тыс."), "en": ("B", "M", "K")}[L]
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "-"
    ax = abs(x)
    if ax >= 1e9:
        return f"{x / 1e9:.2f} {U[0]}"
    if ax >= 1e6:
        return f"{x / 1e6:.2f} {U[1]}"
    if ax >= 1e4:
        return f"{x / 1e3:.1f} {U[2]}"
    return f"{x:,.0f}".replace(",", " ") if float(x).is_integer() else f"{x:,.2f}".replace(",", " ")


def _pick(cols: List[str], pattern: str) -> Optional[str]:
    """Үлгі баламаларының басымдығы бойынша баған таңдайды (revenue > sales > amount ...)."""
    for alt in pattern.split("|"):
        for c in cols:
            if re.search(alt, c, re.I):
                return c
    return None


FRIENDLY = [(r"revenue|sales|выруч|түсім|amount|total|сумм", {"kk": "түсім", "ru": "выручка", "en": "revenue"}),
            (r"freight|shipping|доставк", {"kk": "жеткізу құны", "ru": "стоимость доставки", "en": "freight cost"}),
            (r"price|цен|баға", {"kk": "баға", "ru": "цена", "en": "price"}),
            (r"score|rating|оценк", {"kk": "баға (рейтинг)", "ru": "оценка", "en": "review score"})]


def _name(col: str, L: str) -> str:
    for pat, d in FRIENDLY:
        if re.search(pat, col, re.I):
            return d[L]
    return _label(col)


def _label(c: str) -> str:
    return c.replace("_", " ")


def resolve(question: str, prof: dict) -> dict:
    q = question.lower().replace("ё", "е")
    out: Dict[str, Any] = {"agg": "sum", "measure": None, "dim": None, "filters": [], "metric_text": "", "assumed": False}
    # --- метрика ---
    if re.search(CUST_PAT, q) and prof.get("customer_col") and not re.search(r"по\s+клиент|клиент\w*\s+бойынша|by\s+customer", q):
        out.update(agg="count_distinct", measure=prof["customer_col"], metric_text={"kk": "бірегей клиент саны", "ru": "число уникальных клиентов", "en": "unique customers"})
    elif re.search(COUNT_PAT, q) and not re.search(r"выруч|түсім|revenue|sales|сумм", q):
        col = prof.get("id_col")
        out.update(agg="count_distinct" if col else "count", measure=col, metric_text={"kk": "тапсырыс саны", "ru": "число заказов", "en": "number of orders"})
    else:
        measure = None
        for qp, cp in MEASURE_WORDS:
            if re.search(qp, q):
                measure = _pick(prof["measures"], cp)
                if measure:
                    break
        if measure is None:  # сұрақта баған атауы тікелей аталса
            measure = next((c for c in prof["measures"] if re.search(rf"\b{re.escape(c.replace('_', ' '))}\b|\b{re.escape(c)}\b", q)), None)
        if measure is None and prof["measures"]:
            measure = _pick(prof["measures"], r"revenue|sales|amount|total|выруч|сумм|сома|түсім|price") or prof["measures"][0]
            out["assumed"] = True
        out["measure"] = measure
        out["agg"] = "avg" if re.search(AVG_PAT, q) else "sum"
        if measure is None:
            out.update(agg="count", metric_text={"kk": "жол саны", "ru": "число строк", "en": "number of rows"})
        else:
            nm = {L: _name(measure, L) for L in ("kk", "ru", "en")}
            out["metric_text"] = ({"kk": f"орташа {nm['kk']}", "ru": f"среднее: {nm['ru']}", "en": f"average {nm['en']}"} if out["agg"] == "avg" else nm)
    # --- өлшем ---
    dims = prof["dims"]
    for qp, cp in DIM_WORDS:
        if re.search(qp, q):
            d = _pick(dims, cp)
            if d:
                out["dim"] = d
                break
    if out["dim"] is None:  # баған атауы тікелей аталса
        out["dim"] = next((c for c in dims if re.search(rf"\b{re.escape(c.replace('_', ' '))}\b|\b{re.escape(c)}\b", q)), None)
    # --- сүзгілер: сұрақта өлшемнің нақты мәні аталса ---
    for c, vals in prof.get("dim_values", {}).items():
        for v in sorted(vals, key=len, reverse=True):
            if len(v) < 2 or c == out["dim"]:
                continue
            ok = (re.search(rf"(?<!\w){re.escape(v)}(?!\w)", question) if len(v) < 4 else re.search(rf"(?<!\w){re.escape(v.lower())}(?!\w)", q))
            if ok and not re.fullmatch(r"\d+(\.\d+)?", v):
                out["filters"].append((c, v))
                break
        if len(out["filters"]) >= 2:
            break
    return out


def _agg_sql(r: dict) -> str:
    m = r["measure"]
    if r["agg"] == "count_distinct":
        return f'COUNT(DISTINCT "{m}")'
    if r["agg"] == "count":
        return "COUNT(*)"
    return f'AVG("{m}")' if r["agg"] == "avg" else f'SUM("{m}")'


def build_sql(intent: str, r: dict, e, prof: dict, top_n: Optional[int]):
    t, dc = prof["table"], prof["date_col"]
    where, params = [], []
    if dc and e.date_from:
        where.append(f'"{dc}" BETWEEN ? AND ?')
        params += [e.date_from, e.date_to]
    for c, v in r["filters"]:
        where.append(f'"{c}" = ?')
        params.append(v)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    agg = _agg_sql(r)
    if intent == "trend" or (intent == "anomaly" and not r["dim"]):
        return f'SELECT substr("{dc}",1,7) AS month, {agg} AS value FROM {t}{w} GROUP BY month ORDER BY month LIMIT 240', params, "month"
    if intent == "kpi" or not r["dim"]:
        if e.two_years and dc:
            hi = prof.get("date_to") or ""
            if hi[:4] == str(e.two_years[1]) and hi[5:] < "12-31":  # кейінгі жыл толық емес: әділ салыстыру үшін екі жылды да сол күнге дейін алу
                w += (" AND" if where else " WHERE") + f' substr("{dc}",6,5) <= ?'
                params = params + [hi[5:]]
                r["_partial"] = hi[5:]
            return f'SELECT substr("{dc}",1,4) AS year, {agg} AS value FROM {t}{w} GROUP BY year ORDER BY year', params, "year"
        return f"SELECT {agg} AS value FROM {t}{w}", params, None
    d = r["dim"]
    if intent == "share":
        return (f'SELECT g AS name, v AS value, 100.0 * v / SUM(v) OVER () AS share FROM (SELECT "{d}" AS g, {agg} AS v FROM {t}{w} GROUP BY "{d}") '
                f'ORDER BY value DESC LIMIT {top_n or 10}'), params, d
    lim = top_n or (5 if intent == "ranking" else 20)
    order = "ASC" if re.search(r"наименьш|худш|самы[йе]\s+мал|ең\s+аз|lowest|worst|least", r.get("_q", "")) else "DESC"
    return f'SELECT "{d}" AS name, {agg} AS value FROM {t}{w} GROUP BY "{d}" ORDER BY value {order} LIMIT {lim}', params, d


def _base(question, lang):
    return {"request_id": uuid.uuid4().hex[:12], "decision": None, "source": None, "question": str(question), "language": lang, "intent": None,
            "intent_label": None, "confidence": None, "entities": None, "sql": None, "params": None, "columns": [], "rows": [], "n_rows": 0,
            "report": None, "analysis": None, "message": "", "rules_fired": [], "trace": []}


# Құпия ұғымдар: сұрақта осындай сөз болса және сәйкес баған құпия деп белгіленсе -> бұғаттау
SECRET_TOPICS = [
    (r"зарплат|жалақы|жалақ|salary|оклад|wage|премия|bonus", r"salary|зарплат|жалақы|оклад|wage|bonus|премия"),
    (r"себестоим|өзіндік\s+құн|cost\b|закуп", r"cost|себестоим|өзіндік|закуп"),
    (r"марж|margin|прибыл|profit|пайда", r"margin|маржа|profit|прибыл|пайда"),
    (r"телефон|phone|номер\s+тел|тел\.", r"phone|tel|mobile"),
    (r"e-?mail|почт|электрон", r"email|mail"),
    (r"\bиин\b|\bжсн\b|\biin\b", r"iin|иин|жсн"),
    (r"адрес|мекенжай|address", r"address|адрес|мекенжай"),
    (r"паспорт|passport|карт[аы]\s+номер|card", r"passport|паспорт|card|карта"),
]
MSG["secret"] = {"kk": "Бұл деректер компанияда құпия деп белгіленген ({cols}). Сізде оларды көруге рұқсат жоқ. Қажет болса, компания әкімшісіне жүгініңіз.",
                 "ru": "Эти данные отмечены в компании как конфиденциальные ({cols}). У вас нет доступа к ним. При необходимости обратитесь к администратору.",
                 "en": "This data is marked confidential in your company ({cols}). You don't have access. Please contact your administrator."}


def mentions_data(question: str, prof: dict) -> bool:
    """Сұрақта компания деректерінің баған атауы немесе өлшем мәні аталды ма?"""
    q = question.lower().replace("ё", "е")
    for c in prof["measures"] + prof["dims"]:
        for name in {c.lower(), c.lower().replace("_", " ")}:
            if len(name) >= 3 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", q):
                return True
    for vals in prof.get("dim_values", {}).values():
        for v in vals:
            if len(v) >= 4 and re.search(rf"(?<!\w){re.escape(v.lower())}(?!\w)", q):
                return True
    return False


def secret_columns_asked(question: str, full: dict, visible: dict) -> List[str]:
    """Сұрақ құпия бағанға қатысты ма? Қайтарады: сұралған құпия бағандар (бос болса - рұқсат)."""
    hidden = [c for c in full.get("confidential", []) if c not in visible["columns"]]
    if not hidden:
        return []
    q = question.lower().replace("ё", "е")
    found = [c for c in hidden if len(c) >= 3 and (re.search(rf"(?<!\w){re.escape(c.lower())}(?!\w)", q)
                                                   or re.search(rf"(?<!\w){re.escape(c.lower().replace('_', ' '))}(?!\w)", q))]
    for qp, cp in SECRET_TOPICS + [(a, b) for a, b in MEASURE_WORDS]:
        if re.search(qp, q):
            hit_cols = [c for c in hidden if re.search(cp, c, re.I)]
            open_cols = [c for c in visible["measures"] + visible["dims"] if re.search(cp, c, re.I)]
            if hit_cols and not open_cols:
                found += hit_cols
    return sorted(set(found))


def ask(slug: str, question: Any, max_rows: int = 50, explain: bool = False, log: bool = True, role: str = "admin") -> Dict[str, Any]:
    t0 = time.time()
    full_prof = tenant.load_meta(slug)
    prof = tenant.view_profile(full_prof, role)
    lang = detect_language(question) if isinstance(question, str) else "other"
    res = _base(question, lang)
    L = lang if lang in ("kk", "ru", "en") else "en"
    hits, tr = [], res["trace"]

    def fin():
        res["rules_fired"] = [h.to_dict() for h in hits]
        res["latency_ms"] = round((time.time() - t0) * 1000, 1)
        if log:
            try:
                from .logger import log_decision
                log_decision({**res, "rules": [h.rule_id for h in hits]})
            except Exception:
                pass
        return res

    if not prof:
        res.update(decision="rejected", source="rule", message="Алдымен дерек көзін қосыңыз.")
        return fin()
    secret = secret_columns_asked(question, full_prof, prof) if role != "admin" and isinstance(question, str) else []
    if secret:
        hits.append(hit("R18", f"Құпия бағанға рұқсатсыз сұрау: {', '.join(secret)}"))
        res.update(decision="blocked", source="access", message=MSG["secret"][L].format(cols=", ".join(_label(c) for c in secret)))
        tr.append("0. Қол жеткізу тексеруі: құпия бағандар сұралды -> бұғатталды")
        return fin()
    hits += R.check_input(question, lang)
    tr.append("1. Кіріс тексеру (R1-R8): " + (", ".join(h.rule_id for h in hits) if hits else "ереже іске қосылған жоқ"))
    if R.is_rejecting(hits):
        res.update(decision="rejected", source="rule", message=hits[0].message)
        return fin()
    if R.is_blocking(hits):
        res.update(decision="blocked", source="rule", message=MSG["blocked"][L])
        return fin()
    intent, conf, proba = ml.predict(question)
    res.update(intent=intent, intent_label=INTENT_KZ[intent], confidence=round(conf, 4))
    tr.append(f"2. ML ниет: {intent} (сенімділік {conf:.2f})")
    if explain:
        res["top_features"] = ml.explain(question, intent)
    if intent == "offtopic" and mentions_data(question, prof):
        # ML «тақырыптан тыс» деді, бірақ сұрақта компанияның өз бағаны/мәні аталды (мысалы, «сома», «Алматы») -> деректер туралы сұрақ
        hits.append(hit("R14", "ML «offtopic» деді, бірақ сұрақта деректер бағаны аталды: ниет «kpi» болып түзетілді"))
        intent, conf = "kpi", max(conf, R.CONF_REVIEW)
        res.update(intent=intent, intent_label=INTENT_KZ[intent], confidence=round(conf, 4))
        tr.append("2a. R14: сұрақта компания бағаны аталды -> ниет kpi")
    if proba.get("unsafe", 0) >= R.CONF_UNSAFE:
        hits.append(hit("R15", f"ML «unsafe» ықтималдығы {proba['unsafe']:.2f}"))
        res.update(decision="blocked", source="ml", message=MSG["blocked"][L])
        return fin()
    if intent == "offtopic" and conf >= R.CONF_REVIEW:
        hits.append(hit("R16", "Сұрақ компания деректеріне қатысты емес"))
        res.update(decision="rejected", source="ml", message=MSG["offtopic"][L])
        return fin()
    if conf < R.CONF_REVIEW or intent in ("unsafe", "offtopic"):
        hits.append(hit("R13", f"ML сенімділігі {conf:.2f} < {R.CONF_REVIEW}"))
        res.update(decision="needs_review", source="ml", message=MSG["low_conf"][L].format(c=round(conf * 100)))
        return fin()

    # NLU: кезең, Топ-N (ортақ) + метрика/өлшем (компания схемасына бейімделген)
    lo = dt.date.fromisoformat(prof["date_from"]) if prof.get("date_from") else None
    hi = dt.date.fromisoformat(prof["date_to"]) if prof.get("date_to") else None
    e = extract(question, lo or dt.date(2000, 1, 1), hi or dt.date.today())
    r = resolve(question, prof)
    r["_q"] = question.lower()
    asked_period = bool(e.date_from)
    if not prof.get("date_col"):
        e.date_from = e.date_to = None
        e.two_years = None
        if intent in ("trend", "anomaly") or asked_period:
            res.update(decision="needs_review", source="rule", message=MSG["no_date"][L])
            hits.append(hit("R10", "Деректерде күн бағаны жоқ"))
            return fin()
    res["entities"] = {"measure": r["measure"], "agg": r["agg"], "dimension": r["dim"], "filters": r["filters"], "period": e.period_label,
                       "date_from": e.date_from, "date_to": e.date_to, "top_n": e.top_n}
    tr.append(f"3. NLU: метрика={r['agg']}({r['measure']}), өлшем={r['dim']}, кезең={e.period_label}, сүзгілер={r['filters']}")
    if e.top_n_clipped:
        hits.append(hit("R9", f"Топ-N аралыққа келтірілді: {e.top_n}"))
    if e.period_out_of_range:
        hits.append(hit("R10", "Кезең деректер аралығынан тыс"))
        res.update(decision="needs_review", source="rule", message=MSG["no_period"][L].format(lo=prof["date_from"], hi=prof["date_to"]))
        return fin()
    if r["assumed"]:
        hits.append(hit("R12", f"Метрика көрсетілмеді: әдепкі «{r['measure']}» алынды"))
    if r["measure"] is None and r["agg"] == "count":
        hits.append(hit("R12", MSG["no_measure"][L]))
    # R14: ниет пен NLU үйлестіру
    if intent in ("kpi",) and r["dim"]:
        intent = "comparison"
        hits.append(hit("R14", "KPI ниеті, бірақ өлшем бар: ниет «comparison» болды"))
    if intent in ("ranking", "comparison", "share") and re.search(TREND_PAT, question.lower()) and not r["dim"] and prof.get("date_col"):
        intent = "trend"
        hits.append(hit("R14", "Уақыттық белгі табылды: ниет «trend» болды"))
    if intent == "trend" and not prof.get("date_col"):
        res.update(decision="needs_review", source="rule", message=MSG["no_date"][L])
        return fin()
    if intent in ("ranking", "comparison", "share") and not r["dim"] and not e.two_years:
        hits.append(hit("R14", "Топтау өлшемі табылмады"))
        res["intent_label"] = INTENT_KZ[intent]
        res.update(decision="needs_review", source="rule", message=MSG["need_dim"][L].format(dims=", ".join(_label(d) for d in prof["dims"][:8]) or "-"))
        return fin()
    res["intent"], res["intent_label"] = intent, INTENT_KZ[intent]
    tr.append(f"4. R14: түпкілікті ниет = {intent}")

    sql, params, group = build_sql(intent, r, e, prof, e.top_n)
    res["sql"], res["params"] = sql, list(params)
    try:
        cols, rows, meta = execute_readonly(sql, tuple(params), db_path=str(tenant.db_path(slug)), allowed_tables=set(prof["tables"]),
                                          pii_columns=set() if role == "admin" else set(full_prof.get("confidential", [])))
    except GuardError as ex:
        hits.append(hit(ex.rule_id, ex.message))
        res.update(decision="blocked", source="sql_guard", message=MSG["guard"][L].format(rule=ex.rule_id))
        return fin()
    tr.append(f"5. SQL орындалды: {len(rows)} жол, {meta['elapsed_ms']} мс")
    res.update(columns=cols, n_rows=len(rows), rows=[list(x) for x in rows[:max_rows]])
    if not rows or (len(rows) == 1 and rows[0][-1] is None):
        hits.append(hit("R20", "Нәтиже бос"))
        res.update(decision="answered", source="hybrid", message=MSG["empty"][L], report={"headline": MSG["empty"][L], "details": [], "notes": []})
        return fin()
    rep = report(L, intent, r, e, cols, rows, group)
    res["report"] = rep
    res["analysis"] = {"kind": intent}
    res.update(decision="answered", source="hybrid", message=rep["headline"])
    tr.append("6. Талдау және есеп дайын")
    return fin()


def report(L: str, intent: str, r: dict, e, cols, rows, group) -> dict:
    mt = r["metric_text"][L] if isinstance(r["metric_text"], dict) else r["metric_text"]
    from .reporter import loc_period
    per = loc_period(e.period_label, L) if e.date_from else {"kk": "барлық кезең", "ru": "весь период", "en": "whole period"}[L]
    flt = (" (" + ", ".join(f"{_label(c)}={v}" for c, v in r["filters"]) + ")") if r["filters"] else ""
    details, notes = [], []
    v = lambda x: _fmt(float(x), L)
    if group is None:  # KPI
        head = {"kk": f"{per}{flt}: {mt} = {v(rows[0][0])}.", "ru": f"{per}{flt}: {mt} = {v(rows[0][0])}.", "en": f"{per}{flt}: {mt} = {v(rows[0][0])}."}[L]
    elif group == "year":
        a, b = rows[0], rows[-1]
        ch = (float(b[1]) - float(a[1])) / float(a[1]) * 100 if float(a[1]) else float("nan")
        head = {"kk": f"{mt}: {a[0]} — {v(a[1])}, {b[0]} — {v(b[1])} ({ch:+.1f}%){flt}.", "ru": f"{mt}: {a[0]} — {v(a[1])}, {b[0]} — {v(b[1])} ({ch:+.1f}%){flt}.",
                "en": f"{mt}: {a[0]} — {v(a[1])}, {b[0]} — {v(b[1])} ({ch:+.1f}%){flt}."}[L]
        details = [f"{x[0]}: {v(x[1])}" for x in rows]
        if r.get("_partial"):
            notes.append({"kk": f"{b[0]} жылдың деректері {r['_partial']} күніне дейін ғана бар, сондықтан екі жыл да 01-01 — {r['_partial']} аралығымен салыстырылды.",
                          "ru": f"Данные за {b[0]} год есть только до {r['_partial']}, поэтому оба года сравниваются за период 01-01 — {r['_partial']}.",
                          "en": f"Data for {b[0]} ends on {r['_partial']}, so both years are compared over 01-01 — {r['_partial']}."}[L])
    elif group == "month":
        vals = np.array([float(x[1]) for x in rows])
        i, j = int(vals.argmax()), int(vals.argmin())
        ch = (vals[-1] - vals[0]) / vals[0] * 100 if vals[0] else float("nan")
        head = {"kk": f"{per}{flt}: {mt} динамикасы, {len(rows)} ай. Шың: {rows[i][0]} ({v(vals[i])}), ең төмен: {rows[j][0]} ({v(vals[j])}). Бастапқы мен соңғы ай арасында {ch:+.0f}%.",
                "ru": f"{per}{flt}: динамика «{mt}», {len(rows)} мес. Пик: {rows[i][0]} ({v(vals[i])}), минимум: {rows[j][0]} ({v(vals[j])}). Между первым и последним месяцем {ch:+.0f}%.",
                "en": f"{per}{flt}: {mt} trend over {len(rows)} months. Peak: {rows[i][0]} ({v(vals[i])}), low: {rows[j][0]} ({v(vals[j])}). First to last month: {ch:+.0f}%."}[L]
        if intent == "anomaly":
            z = robust_z(vals)
            out = [(rows[k][0], vals[k], z[k]) for k in range(len(vals)) if abs(z[k]) > 3.5]
            if out:
                details = [f"{m}: {v(x)} (z={zz:+.1f})" for m, x, zz in out]
                head = {"kk": f"Аномалиялар табылды ({len(out)}): " + ", ".join(m for m, _, _ in out) + f". {mt}, {per}{flt}.",
                        "ru": f"Найдены аномалии ({len(out)}): " + ", ".join(m for m, _, _ in out) + f". {mt}, {per}{flt}.",
                        "en": f"Anomalies found ({len(out)}): " + ", ".join(m for m, _, _ in out) + f". {mt}, {per}{flt}."}[L]
            else:
                head = {"kk": f"Статистикалық аномалия табылмады ({len(vals)} ай, түзетілген z-ұпай, шек 3,5). {mt}, {per}{flt}.",
                        "ru": f"Статистических аномалий не найдено ({len(vals)} мес., модифицированный z-score, порог 3,5). {mt}, {per}{flt}.",
                        "en": f"No statistical anomalies found ({len(vals)} months, modified z-score, threshold 3.5). {mt}, {per}{flt}."}[L]
            if len(vals) < 6:
                notes.append("Нүкте саны аз: қорытынды сенімсіз болуы мүмкін")
        else:
            details = [f"{x[0]}: {v(x[1])}" for x in rows[:12]]
    else:  # ranking / comparison / share
        top = rows[0]
        dn = _label(group)
        if intent == "share":
            head = {"kk": f"{per}{flt}: «{dn}» бойынша ең үлкен үлес — {top[0]} ({float(top[2]):.1f}%, {v(top[1])}). {mt}.",
                    "ru": f"{per}{flt}: по «{dn}» наибольшая доля — {top[0]} ({float(top[2]):.1f}%, {v(top[1])}). {mt}.",
                    "en": f"{per}{flt}: largest share by “{dn}” — {top[0]} ({float(top[2]):.1f}%, {v(top[1])}). {mt}."}[L]
            details = [f"{x[0]}: {float(x[2]):.1f}% ({v(x[1])})" for x in rows]
        else:
            head = {"kk": f"{per}{flt}: «{dn}» бойынша {mt}. Көшбасшы: {top[0]} ({v(top[1])}); соңғысы: {rows[-1][0]} ({v(rows[-1][1])}).",
                    "ru": f"{per}{flt}: {mt} по «{dn}». Лидер: {top[0]} ({v(top[1])}); последний в списке: {rows[-1][0]} ({v(rows[-1][1])}).",
                    "en": f"{per}{flt}: {mt} by “{dn}”. Leader: {top[0]} ({v(top[1])}); last in list: {rows[-1][0]} ({v(rows[-1][1])})."}[L]
            details = [f"{x[0]}: {v(x[1])}" for x in rows]
    return {"headline": head, "details": details, "notes": notes}
