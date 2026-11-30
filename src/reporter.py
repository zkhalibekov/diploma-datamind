"""Баяндамашы агент: талдау нәтижесін пайдаланушының тілінде (kk/ru/en) қысқаша есепке айналдырады."""
from typing import Any, Dict, List

from .schema import METRICS, DIMENSIONS

PAY = {"card": {"kk": "банк картасы", "ru": "банковская карта", "en": "card"},
       "installment": {"kk": "бөліп төлеу", "ru": "рассрочка", "en": "installment"},
       "credit": {"kk": "несие", "ru": "кредит", "en": "credit"},
       "cash": {"kk": "қолма-қол", "ru": "наличные", "en": "cash"}}


def fmt_num(x: float, lang: str, decimals: int = 1) -> str:
    s = f"{x:,.{decimals}f}"
    if lang == "en":
        return s
    return s.replace(",", " ").replace(".", ",")


def fmt_val(metric: str, v: float, lang: str) -> str:
    unit = METRICS[metric]["unit"]
    if v is None or v != v:
        return "-"
    if unit == "₸":
        if abs(v) >= 1e9:
            return f"{fmt_num(v / 1e9, lang, 2)} " + ("млрд ₸" if lang != "en" else "bn ₸")
        if abs(v) >= 1e6:
            return f"{fmt_num(v / 1e6, lang, 1)} " + ("млн ₸" if lang != "en" else "m ₸")
        return f"{fmt_num(v, lang, 0)} ₸"
    return fmt_num(v, lang, 0)


def label(dim: str, name: str, lang: str) -> str:
    if dim == "payment_method" and name in PAY:
        return PAY[name][lang]
    return str(name)


T = {
    "kk": {
        "kpi": "{period}: {metric} = {value}.",
        "ranking": "{period}: «{metric}» бойынша {dim} Топ-{n}. Көш бастаған: {first} ({value}).",
        "ranking_share": "Топ-{n} жалпы үлестің {cum}% құрайды; көшбасшының үлесі {share}%.",
        "top_ratio": "Бірінші мен екінші орын арасындағы айырма: {r} есе.",
        "trend": "{period}: «{metric}» динамикасы ({k} ай). Бірінші айдан соңғыға дейінгі өзгеріс: {chg}%.",
        "peak": "Ең жоғары мән: {m} ({v}); ең төмен: {m2} ({v2}).",
        "slope": "Орташа сызықтық тренд: айына {s}.",
        "comparison": "{period}: «{metric}» {dim} бойынша салыстыру. Ең жоғары: {a} ({va}); ең төмен: {b} ({vb}). Айырма: {r} есе.",
        "share": "{period}: «{metric}» құрылымы {dim} бойынша. Ең үлкен үлес: {a} ({sa}%).",
        "hhi": "Шоғырлану индексі (HHI) = {h}: {lvl}.",
        "hhi_low": "төмен (үлестер біркелкі)", "hhi_mid": "орташа", "hhi_high": "жоғары (бір-екі топқа тәуелді)",
        "share_part": "{period}: «{metric}» бойынша таңдалған бөліктің үлесі {p}% ({part} / {total}).",
        "year_compare": "Жылдар бойынша салыстыру: {items}. Өзгеріс: {chg}%.",
        "year_compare_dim": "{a} пен {b} жылдарын салыстыру ({dim} бойынша). Ең үлкен өсім: {up} ({upv}%); ең үлкен төмендеу: {down} ({downv}%).",
        "anomaly_none": "{period}: «{metric}» бойынша аномалия табылған жоқ (түзетілген z-ұпай ≤ 3,5).",
        "anomaly": "{period}: «{metric}» бойынша {n} аномалия табылды. Ең күштісі: {g} {m} (медианадан {r} есе, z = {z}).",
        "empty": "Таңдалған шарттар бойынша деректер жоқ. Кезеңді кеңейтіп көріңіз.",
        "R21": "Нүкте саны аз (6-дан кем): қорытынды сенімсіз болуы мүмкін.",
        "partial": "2026 жыл толық емес (қазанға дейін), сондықтан жылдық салыстыру біржақты болуы мүмкін.",
        "note_def": "Анықтама: тек «completed» тапсырыстар есептелді (қайтарылған және бас тартылғандар қосылмайды).",
    },
    "ru": {
        "kpi": "{period}: {metric} = {value}.",
        "ranking": "{period}: Топ-{n} по показателю «{metric}» ({dim}). Лидер: {first} ({value}).",
        "ranking_share": "Топ-{n} дают {cum}% от общей суммы; доля лидера {share}%.",
        "top_ratio": "Лидер опережает второе место в {r} раза.",
        "trend": "{period}: динамика «{metric}» ({k} мес.). Изменение от первого к последнему месяцу: {chg}%.",
        "peak": "Максимум: {m} ({v}); минимум: {m2} ({v2}).",
        "slope": "Линейный тренд: {s} в месяц.",
        "comparison": "{period}: сравнение «{metric}» по полю «{dim}». Максимум: {a} ({va}); минимум: {b} ({vb}). Разрыв: {r} раза.",
        "share": "{period}: структура «{metric}» по полю «{dim}». Крупнейшая доля: {a} ({sa}%).",
        "hhi": "Индекс концентрации (HHI) = {h}: {lvl}.",
        "hhi_low": "низкая (доли распределены равномерно)", "hhi_mid": "умеренная", "hhi_high": "высокая (зависимость от одной-двух групп)",
        "share_part": "{period}: доля выбранной части по «{metric}» составляет {p}% ({part} из {total}).",
        "year_compare": "Сравнение по годам: {items}. Изменение: {chg}%.",
        "year_compare_dim": "Сравнение {a} и {b} (по полю «{dim}»). Максимальный рост: {up} ({upv}%); максимальное падение: {down} ({downv}%).",
        "anomaly_none": "{period}: аномалий по «{metric}» не найдено (модифицированный z-score ≤ 3,5).",
        "anomaly": "{period}: найдено аномалий по «{metric}»: {n}. Самая сильная: {g} {m} (в {r} раза от медианы, z = {z}).",
        "empty": "По выбранным условиям данных нет. Попробуйте расширить период.",
        "R21": "Мало точек (меньше 6): вывод может быть ненадёжным.",
        "partial": "2026 год неполный (до октября), поэтому годовое сравнение может быть смещённым.",
        "note_def": "Определение: учитываются только заказы со статусом «completed» (возвраты и отмены не входят).",
    },
    "en": {
        "kpi": "{period}: {metric} = {value}.",
        "ranking": "{period}: Top-{n} by «{metric}» ({dim}). Leader: {first} ({value}).",
        "ranking_share": "The top-{n} account for {cum}% of the total; the leader's share is {share}%.",
        "top_ratio": "The leader is {r}x ahead of the runner-up.",
        "trend": "{period}: trend of «{metric}» ({k} months). Change from first to last month: {chg}%.",
        "peak": "Peak: {m} ({v}); low: {m2} ({v2}).",
        "slope": "Linear trend: {s} per month.",
        "comparison": "{period}: comparison of «{metric}» by {dim}. Highest: {a} ({va}); lowest: {b} ({vb}). Gap: {r}x.",
        "share": "{period}: breakdown of «{metric}» by {dim}. Largest share: {a} ({sa}%).",
        "hhi": "Concentration index (HHI) = {h}: {lvl}.",
        "hhi_low": "low (shares are even)", "hhi_mid": "moderate", "hhi_high": "high (dependence on one or two groups)",
        "share_part": "{period}: the selected part accounts for {p}% of «{metric}» ({part} of {total}).",
        "year_compare": "Year-over-year: {items}. Change: {chg}%.",
        "year_compare_dim": "Comparing {a} and {b} (by {dim}). Biggest growth: {up} ({upv}%); biggest decline: {down} ({downv}%).",
        "anomaly_none": "{period}: no anomalies found in «{metric}» (modified z-score ≤ 3.5).",
        "anomaly": "{period}: {n} anomalies found in «{metric}». Strongest: {g} {m} ({r}x the median, z = {z}).",
        "empty": "No data for the selected conditions. Try widening the period.",
        "R21": "Too few points (fewer than 6): the conclusion may be unreliable.",
        "partial": "2026 is incomplete (through October), so a year-over-year comparison may be biased.",
        "note_def": "Definition: only orders with status 'completed' are counted (returns and cancellations are excluded).",
    },
}


def loc_period(label: str, lang: str) -> str:
    """NLU кезең белгісін (қазақша) пайдаланушы тіліне аударады."""
    import re
    if lang == "kk":
        return label
    ru = lang == "ru"
    if label == "барлық кезең":
        return "всё время" if ru else "all time"
    m = re.fullmatch(r"(\d{4}) жыл", label)
    if m:
        return f"{m.group(1)} год" if ru else m.group(1)
    m = re.fullmatch(r"өткен ай \((.+)\)", label)
    if m:
        return f"прошлый месяц ({m.group(1)})" if ru else f"last month ({m.group(1)})"
    m = re.fullmatch(r"осы ай \((.+)\)", label)
    if m:
        return f"текущий месяц ({m.group(1)})" if ru else f"this month ({m.group(1)})"
    m = re.fullmatch(r"соңғы (\d+) ай", label)
    if m:
        return f"последние {m.group(1)} мес." if ru else f"last {m.group(1)} months"
    m = re.fullmatch(r"(\d{4}) жылдың (\d)-тоқсаны", label)
    if m:
        return f"{m.group(2)} квартал {m.group(1)}" if ru else f"Q{m.group(2)} {m.group(1)}"
    m = re.fullmatch(r"(\d{4}) және (\d{4})", label)
    if m:
        return f"{m.group(1)} и {m.group(2)}" if ru else f"{m.group(1)} and {m.group(2)}"
    return label


def _sgn(x):
    return f"{x:+.1f}"


def build_report(lang: str, intent: str, metric: str, period: str, analysis: Dict[str, Any], dimension: str = None) -> Dict[str, Any]:
    t = T[lang]
    period = loc_period(period, lang)
    mname = METRICS[metric]["name"][lang]
    dname = DIMENSIONS[dimension]["name"][lang] if dimension in DIMENSIONS else ""
    lines: List[str] = []
    notes: List[str] = []
    if analysis.get("empty"):
        return {"headline": t["empty"], "details": [], "notes": []}
    k = analysis["kind"]
    fv = lambda v: fmt_val(metric, v, lang)
    if k == "kpi":
        head = t["kpi"].format(period=period, metric=mname, value=fv(analysis["value"]))
    elif k == "share_part":
        head = t["share_part"].format(period=period, metric=mname, p=fmt_num(analysis["share_pct"], lang, 1),
                                      part=fv(analysis["part"]), total=fv(analysis["total"]))
    elif k == "ranking":
        n = len(analysis["names"])
        head = t["ranking"].format(period=period, metric=mname, dim=dname, n=n,
                                   first=label(dimension, analysis["names"][0], lang), value=fv(analysis["values"][0]))
        if "shares" in analysis:
            lines.append(t["ranking_share"].format(n=n, cum=fmt_num(analysis["top_share_cum"], lang, 1), share=fmt_num(analysis["shares"][0], lang, 1)))
        if analysis.get("top_ratio"):
            lines.append(t["top_ratio"].format(r=fmt_num(analysis["top_ratio"], lang, 2)))
    elif k == "trend":
        chg = analysis.get("change_pct")
        head = t["trend"].format(period=period, metric=mname, k=len(analysis["months"]), chg=_sgn(chg) if chg is not None else "-")
        if "peak" in analysis:
            lines.append(t["peak"].format(m=analysis["peak"][0], v=fv(analysis["peak"][1]), m2=analysis["trough"][0], v2=fv(analysis["trough"][1])))
            lines.append(t["slope"].format(s=fv(analysis["slope_per_month"])))
    elif k == "comparison":
        nm, vl = analysis["names"], analysis["values"]
        head = t["comparison"].format(period=period, metric=mname, dim=dname, a=label(dimension, nm[0], lang), va=fv(vl[0]),
                                      b=label(dimension, nm[-1], lang), vb=fv(vl[-1]),
                                      r=fmt_num(analysis.get("spread_ratio") or 0, lang, 2))
    elif k == "share":
        nm = analysis["names"]
        sh = analysis.get("shares", [])
        head = t["share"].format(period=period, metric=mname, dim=dname, a=label(dimension, nm[0], lang),
                                 sa=fmt_num(sh[0], lang, 1) if sh else "-")
        if "hhi" in analysis:
            h = analysis["hhi"]
            lvl = t["hhi_low"] if h < 1500 else (t["hhi_mid"] if h < 2500 else t["hhi_high"])
            lines.append(t["hhi"].format(h=h, lvl=lvl))
    elif k == "year_compare":
        items = "; ".join(f"{i['name']}: {fv(i['value'])}" for i in analysis["items"])
        head = t["year_compare"].format(items=items, chg=_sgn(analysis["change_pct"]) if "change_pct" in analysis else "-")
        notes.append(t["partial"])
    elif k == "year_compare_dim":
        it = analysis["items"]
        ys = analysis["years"]
        head = t["year_compare_dim"].format(a=ys[0], b=ys[1], dim=dname, up=label(dimension, it[0]["name"], lang), upv=_sgn(it[0]["change_pct"]),
                                            down=label(dimension, it[-1]["name"], lang), downv=_sgn(it[-1]["change_pct"]))
        notes.append(t["partial"])
    elif k == "anomaly":
        if not analysis["anomalies"]:
            head = t["anomaly_none"].format(period=period, metric=mname)
        else:
            a = analysis["anomalies"][0]
            head = t["anomaly"].format(period=period, metric=mname, n=analysis["total_anomalies"], g=label(dimension, a["group"], lang) if a["group"] != "барлығы" else "",
                                       m=a["month"], r=fmt_num(a["ratio_to_median"] or 0, lang, 2), z=fmt_num(a["z"], lang, 1))
            for a in analysis["anomalies"][1:5]:
                lines.append(f"{label(dimension, a['group'], lang)} {a['month']}: {fv(a['value'])} (z = {fmt_num(a['z'], lang, 1)})")
    else:
        head = ""
    for w in analysis.get("warnings", []):
        notes.append(t[w])
    if metric in ("revenue", "avg_check", "orders", "customers", "quantity"):
        notes.append(t["note_def"])
    return {"headline": head.strip(), "details": lines, "notes": notes}
