"""Деректер қорының схемасы, метрикалар мен өлшемдердің сөздігі (қазақша / орысша / ағылшынша)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("DATAMIND_DB", os.path.join(ROOT, "data", "shop_demo.db"))
LOG_PATH = os.environ.get("DATAMIND_LOG", os.path.join(ROOT, "data", "decisions_log.db"))
MODEL_PATH = os.environ.get("DATAMIND_MODEL", os.path.join(ROOT, "models", "model.joblib"))

# Рұқсат етілген кестелер (ақ тізім) және құпия (дербес) бағандар (қара тізім)
ALLOWED_TABLES = {"customers", "categories", "products", "orders", "order_items"}
PII_COLUMNS = {"full_name", "phone", "email", "iin"}

# Деректер қорындағы мәліметтер аралығы (make_db.py бойынша); іс жүзінде DB-дан да оқылады
DATA_START, DATA_END = "2025-01-01", "2026-10-31"

INTENTS = ["kpi", "ranking", "trend", "comparison", "share", "anomaly", "unsafe", "offtopic"]
INTENT_KZ = {
    "kpi": "Бір көрсеткіш (KPI)", "ranking": "Рейтинг (Топ-N)", "trend": "Динамика (тренд)",
    "comparison": "Салыстыру", "share": "Үлес (құрылым)", "anomaly": "Аномалия іздеу",
    "unsafe": "Қауіпті сұрау", "offtopic": "Тақырыптан тыс",
}

# Метрика: SQL өрнегі, қосылатын (аддитивті) ме, қысқаша атауы
METRICS = {
    "revenue": {"sql": "SUM(oi.quantity * oi.unit_price)", "additive": True,
                "name": {"kk": "түсім", "ru": "выручка", "en": "revenue"}, "unit": "₸"},
    "orders": {"sql": "COUNT(DISTINCT o.id)", "additive": True,
               "name": {"kk": "тапсырыс саны", "ru": "число заказов", "en": "number of orders"}, "unit": ""},
    "avg_check": {"sql": "SUM(oi.quantity * oi.unit_price) * 1.0 / COUNT(DISTINCT o.id)", "additive": False,
                  "name": {"kk": "орташа чек", "ru": "средний чек", "en": "average order value"}, "unit": "₸"},
    "quantity": {"sql": "SUM(oi.quantity)", "additive": True,
                 "name": {"kk": "сатылған тауар саны", "ru": "число проданных единиц", "en": "units sold"}, "unit": ""},
    "customers": {"sql": "COUNT(DISTINCT o.customer_id)", "additive": False,
                  "name": {"kk": "клиент саны", "ru": "число клиентов", "en": "number of customers"}, "unit": ""},
}

# Өлшем (топтау): SQL бағаны және атауы
DIMENSIONS = {
    "category": {"sql": "c.name", "name": {"kk": "санат", "ru": "категория", "en": "category"}},
    "city": {"sql": "cu.city", "name": {"kk": "қала", "ru": "город", "en": "city"}},
    "brand": {"sql": "p.brand", "name": {"kk": "бренд", "ru": "бренд", "en": "brand"}},
    "payment_method": {"sql": "o.payment_method", "name": {"kk": "төлем тәсілі", "ru": "способ оплаты", "en": "payment method"}},
    "segment": {"sql": "cu.segment", "name": {"kk": "сегмент", "ru": "сегмент", "en": "segment"}},
    "month": {"sql": "strftime('%Y-%m', o.order_date)", "name": {"kk": "ай", "ru": "месяц", "en": "month"}},
    "year": {"sql": "strftime('%Y', o.order_date)", "name": {"kk": "жыл", "ru": "год", "en": "year"}},
}

# --- NLU сөздіктері: регулярлы өрнектер (түбірлер қазақ жалғауларына төзімді) ---
METRIC_PATTERNS = [  # реті маңызды: нақтырақ метрика бұрын тексеріледі
    ("avg_check", r"средн\w*\s+(чек|сумм\w*\s+заказ)|орташа\s+(чек|тапсырыс\s+сома)|average\s+(order\s+value|check|ticket|basket)|\baov\b"),
    ("quantity", r"штук|единиц\w*\s+товар|проданн\w*\s+(товар|единиц)|количеств\w*\s+товар|сатылған\s+(тауар|зат)|тауар\s+саны|\bдана\b|units?\s+sold|items?\s+sold|quantity"),
    ("customers", r"клиент|покупател|сатып\s+алушы|тұтынушы|\bклиент|customers?\b|buyers?\b|clients?\b"),
    ("orders", r"заказ|тапсырыс|\borders?\b"),
    ("revenue", r"выруч|оборот|сумм\w*\s+продаж|продаж|түсім|айналым|сатылым|сатылым\s+сомасы|revenue|turnover|sales|income"),
]
DIMENSION_PATTERNS = [
    ("category", r"категор|санат|categor|тауар\s+түр|вид\w*\s+товар|product\s+type"),
    ("city", r"город|қала|\bcit(y|ies)\b|регион|аймақ"),
    ("brand", r"бренд|марк[аиу]|brand"),
    ("payment_method", r"способ\w*\s+оплат|тип\w*\s+оплат|оплат\w*|төлем\s+(тәсіл|түр)|payment"),
    ("segment", r"сегмент|segment"),
]
TREND_PATTERN = (r"динамик|тренд|помесячн|по\s+месяц|месяц\w*\s+динамик|ежемесячн|айлар\s+бойынша|айлық|ай\s+сайын|"
                 r"динамика|өзгеріс\w*\s+(ай|уақыт)|over\s+time|monthly|by\s+month|per\s+month|month\s+by\s+month|trend|"
                 r"как\s+менял|қалай\s+өзгер|how\s+(has|did|does)\s+.*\s+chang")

# Мән бойынша сүзгілер: (баған, DB-дағы мән, регулярлы өрнек)
FILTER_VALUES = [
    ("city", "Алматы", r"алматы|almaty|алма-ата"), ("city", "Астана", r"астана|astana|нур-султан"),
    ("city", "Шымкент", r"шымкент|shymkent"), ("city", "Қарағанды", r"қарағанды|караганд|karaganda"),
    ("city", "Ақтөбе", r"ақтөбе|актобе|актюбинск|aktobe"), ("city", "Атырау", r"атырау|atyrau"),
    ("city", "Павлодар", r"павлодар|pavlodar"), ("city", "Өскемен", r"өскемен|усть-каменогорск|оскемен|oskemen|ust-kamenogorsk"),
    ("city", "Тараз", r"тараз|taraz"), ("city", "Қостанай", r"қостанай|костанай|kostanay"),
    ("category", "Смартфоны", r"смартфон|smartphone|ұялы\s+телефон"), ("category", "Ноутбуки", r"ноутбук|laptop|notebook"),
    ("category", "Телевизоры", r"телевизор|теледидар|\btvs?\b"), ("category", "Бытовая техника", r"бытов|тұрмыстық|appliance"),
    ("category", "Аксессуары", r"аксессуар|accessor"), ("category", "Одежда", r"одежд|киім|clothing|clothes|apparel"),
    ("category", "Обувь", r"обув|аяқ\s*киім|shoes|footwear"), ("category", "Красота", r"красот|сұлулық|beauty|cosmetic"),
    ("category", "Детские товары", r"детск|балалар|kids|children"), ("category", "Мебель", r"мебел|жиһаз|furniture"),
    ("category", "Продукты", r"продукт\w*\s+питани|продуктов|азық|grocer|food"), ("category", "Спорт", r"\bспорт|sport"),
    ("payment_method", "card", r"картой|банковск\w*\s+карт|карта\s+арқылы|by\s+card|card\s+payment"),
    ("payment_method", "installment", r"рассрочк|бөліп\s+төле|installment"),
    ("payment_method", "credit", r"в\s+кредит|несие|\bcredit\b"), ("payment_method", "cash", r"наличн|қолма-қол|\bcash\b"),
    ("segment", "vip", r"\bvip\b"),
]

MONTHS = {
    1: r"январ|қаңтар|january|\bjan\b", 2: r"феврал|ақпан|february|\bfeb\b", 3: r"март|наурыз|march|\bmar\b",
    4: r"апрел|сәуір|april|\bapr\b", 5: r"\bма[йяе]|мамыр|\bmay\b", 6: r"июн|маусым|june|\bjun\b",
    7: r"июл|шілде|july|\bjul\b", 8: r"август|тамыз|august|\baug\b", 9: r"сентябр|қыркүйек|september|\bsep",
    10: r"октябр|қазан|october|\boct\b", 11: r"ноябр|қараша|november|\bnov\b", 12: r"декабр|желтоқсан|december|\bdec\b",
}
