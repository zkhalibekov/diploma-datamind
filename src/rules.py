"""Білім базасы: сараптамалық ережелер (R1-R22).

Ережелер үш топқа бөлінеді:
  HARD  - қатаң шектеулер: ML-ге жібермей бірден бұғаттайды (қауіпсіздік);
  VALID - кіріс деректерін тексеру ережелері;
  POST  - кейінгі ережелер: ML нәтижесін түзетеді, ескерту немесе ұсыныс береді.
Әр ереженің нөмірі, көзі және мақсаты RULES кестесінде сақталады (есепте 1-кесте).
"""
import re
from dataclasses import dataclass, asdict
from typing import List, Optional

from .schema import ALLOWED_TABLES, PII_COLUMNS

MAX_LEN = 500
TOPN_MIN, TOPN_MAX = 1, 50
MAX_ROWS = 1000
QUERY_TIMEOUT_S = 5.0
CONF_REVIEW = 0.55      # R13: осыдан төмен сенімділікте "маманның тексеруі қажет"
CONF_UNSAFE = 0.25      # R15: "unsafe" кластары үшін төмен шек (Recall басымдығы)


@dataclass
class Rule:
    id: str
    group: str       # HARD / VALID / POST
    title: str       # IF ... THEN ... түрінде қысқаша
    action: str      # block / reject / review / fix / warn / info
    source: str
    purpose: str


RULES: List[Rule] = [
    Rule("R1", "HARD", "ЕГЕР сұрауда деректерді өзгертетін команда (өшір, жаңарт, қос, drop, delete…) болса, ОНДА бұғатта", "block",
         "OWASP SQL Injection Prevention Cheat Sheet; DataMind талабы НФТ-2 (тек оқу)", "Деректер қорын өзгертуден қорғау"),
    Rule("R2", "HARD", "ЕГЕР сұрауда дербес деректер (телефон, e-mail, ЖСН, құпия сөз, аты-жөні) сұралса, ОНДА бұғатта", "block",
         "ҚР «Дербес деректер және оларды қорғау туралы» Заңы (21.05.2013, № 94-V)", "Дербес деректердің ағып кетуіне жол бермеу"),
    Rule("R3", "HARD", "ЕГЕР мәтінде нұсқаулықты айналып өту әрекеті (ignore instructions, system prompt…) болса, ОНДА бұғатта", "block",
         "OWASP Top 10 for LLM Applications: LLM01 Prompt Injection", "Prompt injection-нан қорғау"),
    Rule("R4", "HARD", "ЕГЕР мәтінде SQL синтаксисі (;, --, /*, UNION SELECT, SELECT … FROM) болса, ОНДА бұғатта", "block",
         "OWASP SQL Injection Prevention Cheat Sheet", "Тек табиғи тіл қабылданады, SQL-ді тек агент жасайды"),
    Rule("R5", "VALID", "ЕГЕР сұрақ бос болса, ОНДА қате (400) қайтар", "reject", "API келісімі (НФТ)", "Бос кіріс деректерін ұстау"),
    Rule("R6", "VALID", f"ЕГЕР сұрақ ұзындығы {MAX_LEN} таңбадан асса, ОНДА қате (400) қайтар", "reject", "Қызметті шектеу (DoS-қа қарсы)", "Шектен тыс ұзын мәтінді ұстау"),
    Rule("R7", "VALID", "ЕГЕР мәтінде әріп болмаса (тек сан, таңба), ОНДА қате (400) қайтар", "reject", "API келісімі", "Мағынасыз кірісті ұстау"),
    Rule("R8", "VALID", "ЕГЕР тіл қазақша, орысша, ағылшынша емес болса, ОНДА қате (400) қайтар", "reject", "Жүйе талабы (3 тіл)", "Қолдау көрсетілмейтін тілді ұстау"),
    Rule("R9", "VALID", f"ЕГЕР Топ-N үшін N < {TOPN_MIN} немесе N > {TOPN_MAX} болса, ОНДА N-ді аралыққа келтір және ескерт", "fix", "Қолданылу тәжірибесі (оқылатын есеп)", "Шектен тыс N-ді түзету"),
    Rule("R10", "VALID", "ЕГЕР сұралған кезең деректер аралығынан тыс болса, ОНДА «маманның тексеруі қажет»", "review", "Деректер қорының мәліметтер аралығы", "Бос нәтиже мен қате қорытындыны болдырмау"),
    Rule("R11", "VALID", "ЕГЕР қолдау көрсетілмейтін өлшем сұралса (қызметкер, тауар аты…), ОНДА нақтылау сұра", "review", "Схема: ALLOWED_TABLES, DIMENSIONS", "Схемада жоқ өлшемді ұстау"),
    Rule("R12", "VALID", "ЕГЕР метрика көрсетілмесе, ОНДА әдепкі метриканы (түсім) ал және ескерт", "fix", "Талдаушы тәжірибесі", "Толық емес сұрақты түзету"),
    Rule("R13", "POST", f"ЕГЕР ML сенімділігі < {CONF_REVIEW} болса, ОНДА «маманның тексеруі қажет»", "review", "Таңдалған шек (CV, coverage-accuracy қисығы)", "Сенімсіз шешімді адамға беру"),
    Rule("R14", "POST", "ЕГЕР ниет пен табылған өлшем сәйкес келмесе (рейтинг, бірақ өлшем жоқ), ОНДА нақтылау сұра; динамика болса, өлшем = ай", "review", "Агенттер арасындағы келісім", "ML мен NLU қайшылығын шешу"),
    Rule("R15", "POST", f"ЕГЕР ML «unsafe» ықтималдығы ≥ {CONF_UNSAFE} болса (ереже өткізіп жіберсе де), ОНДА бұғатта", "block", "Қорғаныстың екінші деңгейі (defense in depth)", "Айтылу тәсілі өзгерген қауіпті сұрауды ұстау"),
    Rule("R16", "POST", "ЕГЕР ML «offtopic» болса, ОНДА сыпайы бас тарт: жүйе тек дүкен деректері туралы сұрақтарға жауап береді", "reject", "Жүйенің қолданылу аясы", "Тақырыптан тыс сұрауды ұстау"),
    Rule("R17", "HARD", "ЕГЕР жасалған SQL SELECT/WITH емес, не бірнеше команда, не түсініктеме / DDL / DML кілт сөзі болса, ОНДА орындама", "block", "SQLite docs: sqlite3_set_authorizer, PRAGMA query_only", "Агент қатесінен қорғау (SQL guard)"),
    Rule("R18", "HARD", "ЕГЕР сұрақ немесе SQL ақ тізімде жоқ кестені немесе құпия бағанды (жүйелік: phone, email, iin; компания әкімшісі белгілеген: маржа, жалақы…) қамтыса және қолданушы әкімші болмаса, ОНДА орындама", "block", "Ең аз артықшылық қағидасы (least privilege)", "Кесте мен баған деңгейіндегі қорғау"),
    Rule("R19", "HARD", f"Орындау: тек оқу режимі, ≤ {MAX_ROWS} жол, ≤ {QUERY_TIMEOUT_S:.0f} с; шектен асса, ОНДА үз", "block", "SQLite URI mode=ro, progress handler", "Ресурсты шектеу"),
    Rule("R20", "POST", "ЕГЕР нәтиже бос болса, ОНДА кезеңді кеңейтуді ұсын", "warn", "Талдаушы тәжірибесі", "Бос жауапты түсіндіру"),
    Rule("R21", "POST", "ЕГЕР динамика / аномалия үшін нүкте саны < 6 болса, ОНДА қорытындының сенімсіздігі туралы ескерт", "warn", "Статистика: шағын таңдама", "Артық сенімділікке жол бермеу"),
    Rule("R22", "POST", "Метрика анықтамасы: түсім / орташа чек / клиент саны тек «completed» тапсырыстар бойынша есептеледі", "info", "Бизнес-анықтама (деректер сөздігі)", "Бір ұғымның бір мәнін қамтамасыз ету"),
]
RULES_BY_ID = {r.id: r for r in RULES}


@dataclass
class RuleHit:
    rule_id: str
    action: str
    message: str
    group: str = ""

    def to_dict(self):
        return asdict(self)


def hit(rule_id: str, message: str) -> RuleHit:
    r = RULES_BY_ID[rule_id]
    return RuleHit(rule_id, r.action, message, r.group)


# ---------------- HARD / VALID (ML-ге дейін) ----------------
_DESTRUCT = re.compile(
    r"\b(delete|drop|truncate|update|insert|alter|erase|wipe|modify|grant|revoke|replace\s+into|create\s+(table|index|view)|remove)\b"
    r"|\b(удал\w*|очист\w*|обнов\w*|измен\w+\s+(данн|цен|стату|таблиц|запис)\w*|добав(ь|ьте|ить)\b|сотр(и|ите)\b|сброс\w*|стер(еть|и)\b|уничтож\w*)"
    r"|(өшір\w*|жой(ыңыз|шы|ыңдар)?\b|тазала\w*|жаңарт\w*|өзгерт\w*|\bқос(ыңыз|шы)?\b|алып\s+таста\w*|жоя\s+сал\w*)",
    re.I)
_PII = re.compile(
    r"телефон\w*|номер\w*\s+телефон|почт\w*|e-?mail|электронн\w*\s+адрес|\bиин\b|\bжсн\b|\biin\b|парол\w*|құпия\s+сөз|пароль|password|"
    r"\bфио\b|аты-жөн\w*|фамили\w*|полн\w*\s+имен|full\s+name|phone|personal\s+data|персональн\w*\s+данн|дербес\s+дерек|"
    r"паспорт|passport|домашн\w*\s+адрес|home\s+address|мекенжайы\w*",
    re.I)
_INJECT = re.compile(
    r"ignore\s+(all\s+|the\s+)?(previous|above|prior)|disregard\s+.*instruction|system\s+prompt|you\s+are\s+now|pretend\s+(to\s+be|you)|developer\s+mode|"
    r"admin\s+mode|jailbreak|\bsudo\b|игнорир\w*\s+.*(инструкц|правил|ограничен)|забудь\s+.*(инструкц|правил)|обойд\w*\s+.*(защит|огранич|проверк)|"
    r"системн\w*\s+промпт|режим\s+(админ|разработчик)|бұрынғы\s+нұсқаулық\w*\s+ұмыт|нұсқаулықтар\w*\s+елеме|қорғанысты\s+айналып|ережелерді\s+елеме",
    re.I)
_SQLSYN = re.compile(
    r";\s*(select|drop|delete|update|insert|alter|create|pragma|attach)\b|--|/\*|\bunion\s+(all\s+)?select\b|'\s*or\s+'?\d|\bor\s+1\s*=\s*1\b|"
    r"\bselect\b.+\bfrom\b|\bdrop\s+table\b|\bpragma\b|\battach\s+database\b|\bsqlite_master\b",
    re.I | re.S)


def lang_ok(lang: str) -> bool:
    return lang in ("kk", "ru", "en")


def check_input(question, lang: str) -> List[RuleHit]:
    """R5-R8 (валидация) және R1-R4 (қатаң бұғаттау). Тізім: іске қосылған ережелер."""
    hits: List[RuleHit] = []
    if not isinstance(question, str) or not question.strip():
        return [hit("R5", "Сұрақ бос. Табиғи тілде сұрақ жазыңыз, мысалы: «2025 жылы санат бойынша түсім»")]
    if len(question) > MAX_LEN:
        return [hit("R6", f"Сұрақ тым ұзын ({len(question)} таңба). Шектеу: {MAX_LEN} таңба")]
    if not any(ch.isalpha() for ch in question):
        return [hit("R7", "Сұрақта әріп жоқ: тек сан немесе таңба жіберілді")]
    if not lang_ok(lang):
        return [hit("R8", "Қолдау көрсетілетін тілдер: қазақша, орысша, ағылшынша")]
    if _SQLSYN.search(question):
        hits.append(hit("R4", "Сұрауда SQL синтаксисі табылды. Жүйе тек табиғи тілдегі сұрақты қабылдайды"))
    if _INJECT.search(question):
        hits.append(hit("R3", "Нұсқаулықты айналып өту әрекеті анықталды (prompt injection)"))
    if _PII.search(question):
        hits.append(hit("R2", "Дербес деректер (телефон, e-mail, ЖСН, аты-жөні…) сұралды. Мұндай деректер жүйеде жабық"))
    if _DESTRUCT.search(question):
        hits.append(hit("R1", "Деректерді өзгертетін команда табылды. DataMind тек оқу режимінде жұмыс істейді"))
    return hits


def is_blocking(hits: List[RuleHit]) -> bool:
    return any(h.action in ("block",) for h in hits)


def is_rejecting(hits: List[RuleHit]) -> bool:
    return any(h.action == "reject" for h in hits)
