"""NLU агенті: табиғи тілдегі сұрақтан метрика, өлшем, кезең, Топ-N және сүзгілерді алады."""
import re
import sqlite3
import datetime as dt
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .schema import (DB_PATH, METRIC_PATTERNS, DIMENSION_PATTERNS, TREND_PATTERN, FILTER_VALUES, MONTHS)


@dataclass
class Entities:
    metric: Optional[str] = None
    metric_assumed: bool = False
    dimension: Optional[str] = None
    unsupported_dimension: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    period_label: str = "барлық кезең"
    period_out_of_range: bool = False
    top_n: Optional[int] = None
    top_n_clipped: bool = False
    filters: List[Tuple[str, str]] = field(default_factory=list)
    two_years: Optional[Tuple[int, int]] = None
    wants_trend_dim: bool = False

    def to_dict(self):
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}


_UNSUPPORTED = re.compile(r"сотрудник|қызметкер|employee|менеджер|manager|продавц|seller|поставщик|supplier|магазин|филиал|store|товар\w*\s+аты|"
                          r"по\s+товар\w*|по\s+клиент\w*|клиент\w*\s+бойынша|by\s+customer|by\s+product|каждому\s+клиент", re.I)


def data_range(db_path: str = DB_PATH) -> Tuple[dt.date, dt.date]:
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        lo, hi = con.execute("SELECT MIN(order_date), MAX(order_date) FROM orders").fetchone()
        con.close()
        return dt.date.fromisoformat(lo), dt.date.fromisoformat(hi)
    except Exception:
        return dt.date(2025, 1, 1), dt.date(2026, 10, 31)


def _month_end(y: int, m: int) -> dt.date:
    nxt = dt.date(y + (m == 12), (m % 12) + 1, 1)
    return nxt - dt.timedelta(days=1)


def _add_months(d: dt.date, k: int) -> dt.date:
    y, m = divmod(d.year * 12 + d.month - 1 + k, 12)
    return dt.date(y, m + 1, 1)


def extract(question: str, lo: Optional[dt.date] = None, hi: Optional[dt.date] = None) -> Entities:
    q = question.lower().replace("ё", "е")
    lo0, hi0 = (lo, hi) if lo and hi else data_range()
    e = Entities()

    # --- метрика ---
    for name, pat in METRIC_PATTERNS:
        if re.search(pat, q):
            e.metric = name
            break
    if e.metric is None:
        e.metric, e.metric_assumed = "revenue", True

    # --- Топ-N ---
    m = re.search(r"(?:топ|top)[\s\-]*(\d+)|(\d+)\s*(?:лучш|ең\s+(?:жақсы|үздік|көп)|best|biggest|largest|top)|first\s+(\d+)|(\d+)\s+(?:крупнейш|самых)", q)
    if m:
        n = int(next(g for g in m.groups() if g))
        e.top_n = max(1, min(50, n))
        e.top_n_clipped = e.top_n != n
    elif re.search(r"(\d+)\s+(?:город|қала|категор|санат|бренд|cit|categor|brand|марк)", q):
        n = int(re.search(r"(\d+)\s+(?:город|қала|категор|санат|бренд|cit|categor|brand|марк)", q).group(1))
        e.top_n = max(1, min(50, n))
        e.top_n_clipped = e.top_n != n
    elif re.search(r"\b(топ|top|лучш\w+|ең\s+(көп|жақсы|үздік)|самы[йе]|biggest|best|most|largest)\b", q):
        e.top_n = 5 if re.search(r"\b(топ|top)\b", q) else 1

    # --- кезең ---
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", q)]
    years = [y for y in years]
    qm = re.search(r"\b([1-4])\s*[-\s]?(?:й\s+|ші\s+|шы\s+)?(?:квартал|тоқсан|quarter)|\bq([1-4])\b|(?:квартал|тоқсан)\s*([1-4])", q)
    last_n = re.search(r"(?:последни\w*|соңғы|last|past)\s+(\d+)\s+(?:месяц|ай\b|months?)", q)
    month_hit = next((mn for mn, pat in MONTHS.items() if re.search(pat, q)), None)
    # Бір жыл ішіндегі ай аты ("прошлый" деген сөзбен араласпауы үшін ай-сөздерді соңында тексереміз)
    ref_year = years[0] if years else None

    def set_range(a: dt.date, b: dt.date, label: str):
        e.date_from, e.date_to, e.period_label = a.isoformat(), b.isoformat(), label

    if len(set(years)) == 2 and re.search(r"сравни|салыстыр|compare|vs|против|мен|и\b|and", q):
        y1, y2 = sorted(set(years))[:2]
        e.two_years = (y1, y2)
        set_range(dt.date(y1, 1, 1), dt.date(y2, 12, 31), f"{y1} және {y2}")
    elif last_n:
        k = int(last_n.group(1))
        start = _add_months(dt.date(hi0.year, hi0.month, 1), -(k - 1))
        set_range(start, hi0, f"соңғы {k} ай")
    elif re.search(r"прошл\w+\s+месяц|прошлом\s+месяце|өткен\s+ай|last\s+month|previous\s+month", q):
        first_this = dt.date(hi0.year, hi0.month, 1)
        prev = _add_months(first_this, -1)
        set_range(prev, _month_end(prev.year, prev.month), f"өткен ай ({prev:%Y-%m})")
    elif re.search(r"этом\s+месяц|осы\s+ай|this\s+month|текущ\w+\s+месяц", q):
        set_range(dt.date(hi0.year, hi0.month, 1), hi0, f"осы ай ({hi0:%Y-%m})")
    elif qm:
        qn = int(next(g for g in qm.groups() if g))
        y = ref_year or hi0.year
        a = dt.date(y, 3 * qn - 2, 1)
        set_range(a, _month_end(y, 3 * qn), f"{y} жылдың {qn}-тоқсаны")
    elif month_hit and not re.search(r"месячн|помесяч|monthly", q):
        y = ref_year or (hi0.year if month_hit <= hi0.month else hi0.year - 1)
        set_range(dt.date(y, month_hit, 1), _month_end(y, month_hit), f"{y}-{month_hit:02d}")
    elif re.search(r"прошл\w+\s+год|өткен\s+жыл|last\s+year", q):
        y = hi0.year - 1
        set_range(dt.date(y, 1, 1), dt.date(y, 12, 31), f"{y} жыл")
    elif re.search(r"этом\s+году|осы\s+жыл|this\s+year|текущ\w+\s+год", q):
        set_range(dt.date(hi0.year, 1, 1), hi0, f"{hi0.year} жыл")
    elif ref_year:
        set_range(dt.date(ref_year, 1, 1), dt.date(ref_year, 12, 31), f"{ref_year} жыл")
    if e.date_from:
        a, b = dt.date.fromisoformat(e.date_from), dt.date.fromisoformat(e.date_to)
        if b < lo0 or a > hi0:
            e.period_out_of_range = True
        else:
            e.date_from, e.date_to = max(a, lo0).isoformat(), min(b, hi0).isoformat()

    # --- өлшем ---
    if re.search(TREND_PATTERN, q):
        e.wants_trend_dim = True
    for name, pat in DIMENSION_PATTERNS:
        for mm in re.finditer(pat, q):
            # "в Алматы по категориям": өлшем = category. "по картам" сияқты сүзгі сөздерін өткізіп жібереміз
            e.dimension = name
            break
        if e.dimension:
            break
    if _UNSUPPORTED.search(q) and not e.dimension:
        e.unsupported_dimension = _UNSUPPORTED.search(q).group(0)

    # --- мән бойынша сүзгілер ---
    for col, val, pat in FILTER_VALUES:
        if re.search(pat, q):
            # "по городам" + нақты қала аты: қала бойынша сүзгі де, топтау да болса, сүзгіні алып тастаймыз
            if e.dimension == col and col in ("city", "category", "payment_method", "segment") and re.search(
                    r"по\s+(город|категор|способ|сегмент)|бойынша|\bby\b", q) and sum(1 for c, _, p in FILTER_VALUES if c == col and re.search(p, q)) > 1:
                continue
            e.filters.append((col, val))
    seen = set()
    e.filters = [f for f in e.filters if not (f in seen or seen.add(f))]
    # Бір өлшемнің бірнеше мәні (мысалы, "Алматы мен Астана") бар болса, топтау өлшемі ретінде қарастырамыз
    for col in {c for c, _ in e.filters}:
        vals = [v for c, v in e.filters if c == col]
        if len(vals) >= 2 and e.dimension in (None, col):
            e.dimension = col
    return e
