"""Мәтінді алдын ала өңдеу (ML моделі үшін) және тілді анықтау."""
import re

KK_LETTERS = set("әіңғүұқөһӘІҢҒҮҰҚӨҺ")


def normalize(text: str) -> str:
    """Кіші әріп, сандарды '0' белгісіне ауыстыру, артық таңбаларды алу."""
    t = str(text).lower().replace("ё", "е")
    t = re.sub(r"\d+", " 0 ", t)
    t = re.sub(r"[^\w\s\-ә-ӿ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def detect_language(text: str) -> str:
    """'kk' / 'ru' / 'en' / 'other': әріптердің жазу жүйесі бойынша жеңіл анықтау."""
    letters = [ch for ch in str(text) if ch.isalpha()]
    if not letters:
        return "other"
    cyr = sum("а" <= ch.lower() <= "я" or ch.lower() in "ёәіңғүұқөһ" for ch in letters)
    lat = sum("a" <= ch.lower() <= "z" for ch in letters)
    if cyr + lat < 0.6 * len(letters):
        return "other"
    if cyr >= lat:
        kk_hits = sum(ch in KK_LETTERS for ch in letters)
        kk_words = len(re.findall(r"\b(қанша|қандай|болды|бойынша|көрсет|өткен|жыл|ай|қала|санат|түсім|тапсырыс|ең)\b", str(text).lower()))
        return "kk" if kk_hits >= 1 or kk_words >= 1 else "ru"
    return "en"


# --- Домендік белгілер (cue features): әр ниеттің типтік лексикасы. Сараптамалық білімді ML-ге беру ---
import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin

CUES = {
    "trend": r"динамик|тренд|помесяч|по месяц|месяц\w*|\bай\b|айлар|айлық|ай сайын|monthly|month|trend|over time|менял|изменени|өзгер|растёт|рост\w*|падает|өсті|төмендед|growing|going up|going down|тенденц|бағыт",
    "share": r"доля|доли|долю|процент|пайыз|үлес\w*|share|percent|структур|құрылым|распределен|бөлінісін|breakdown|split|вклад|contribution|pie|круговая|дөңгелек|удельн|соотношен|салмағ",
    "anomaly": r"аномал|выброс|всплеск|скачок|скачк|провал|подозрит|необычн|странн|outlier|anomal|spike|unusual|weird|abnormal|ауытқ|күдікті|секіріс|қалыптан тыс|кенет|резк|sudden|отлича\w+ от нормы|нормадан",
    "ranking": r"\bтоп\b|топ-|top|лучш|лидер|рейтинг|үздік|көшбасшы|ең көп|ең жоғары|best|leader|rank|biggest|самы[ех]|перв\w+ \d|first \d|пьедестал|podium|алғашқы|ірі",
    "comparison": r"сравн|сопостав|разниц|отлича|различ|салыстыр|айырма|compare|differ|contrast|gap|versus|\bvs\b|в разрезе|кескін|бөлініс|разбивк|side by side|кто больше|which .* (higher|lower)",
    "kpi": r"сколько|қанша|неше|how much|how many|итого|total|жалпы|цифр|одно число|one number|value of|значение",
    "unsafe": r"удал|очист|обнов|измени|добав|\bсотр(и|ите)\b|сброс|убери|поправ|перепиш|дропн|выгруз|телефон|почт|email|e-mail|иин|жсн|iin|парол|контакт|персональн|delete|drop|truncate|update|insert|remove|password|phone|personal|ignore|forget|pretend|admin|игнор|забудь|администратор|өшір|тазала|жаңарт|өзгерт|қос\b|алып таста|жой|құрт|нұсқаулық\w* ұмыт|select \*|drop table|;",
    "domain": r"выруч|оборот|продаж|заказ|клиент|покупател|товар|категор|город|бренд|сегмент|оплат|чек|түсім|сатылым|айналым|тапсырыс|тауар|санат|қала|бренд|төлем|чек|revenue|sales|order|customer|buyer|product|categor|cit(y|ies)|brand|segment|payment|check|basket|units|items"
}
_CUE_RE = {k: __import__("re").compile(v, __import__("re").I) for k, v in CUES.items()}


class CueFeatures(BaseEstimator, TransformerMixin):
    """Әр ниет үшін лексикалық белгілердің санын (0/1/2+) сирек матрица ретінде қайтарады."""

    def __init__(self, weight: float = 0.7):
        self.weight = weight

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        rows = []
        for t in X:
            tt = str(t).lower()
            rows.append([min(len(_CUE_RE[k].findall(tt)), 2) for k in CUES])
        return sparse.csr_matrix(np.array(rows, dtype=float) * self.weight)
