"""Аутентификация және қолданушыларды басқару.

* Құпия сөз PBKDF2-HMAC-SHA256 арқылы тұзбен (salt) хэштеледі, ашық түрде ешқайда сақталмайды.
* Қолданушылар жүйелік деректер қорында (src/sysdb.py -> data/datamind.db) сақталады.
* Бір компанияда бірнеше қолданушы болады: Әкімші, Талдаушы, Қызметкер.
* 5 рет қатарынан қате құпия сөз -> аккаунт 5 минутқа бұғатталады (brute-force қорғанысы).
* Әкімші берген уақытша құпия сөзбен кірген адам алдымен өз құпия сөзін ауыстырады.
"""
import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
from pathlib import Path
from typing import Optional, Tuple

from src import sysdb
from src.tenant import translit

ITERATIONS = 200_000
MAX_FAILED = 5
LOCK_MINUTES = 5
LOGIN_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESERVED = {"demo", "root", "system", "datamind"}
LEGACY_USERS_FILE = Path(__file__).with_name("users.json")   # ескі нұсқа: бір рет көшіріледі


# ------------------------------------------------------------------ құпия сөз
def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, TypeError):
        return False


def password_problem(pw: str) -> Optional[str]:
    """Құпия сөз талаптарына сай болмаса - қате мәтіні, сай болса - None."""
    pw = pw or ""
    if len(pw) < 8:
        return "Құпия сөз кемінде 8 символ болуы керек"
    if not re.search(r"[A-Za-zА-Яа-яӘәҒғҚқҢңӨөҰұҮүҺһІі]", pw) or not re.search(r"\d", pw):
        return "Құпия сөзде кемінде бір әріп және бір сан болуы керек"
    return None


def temp_password() -> str:
    """Әкімші қызметкерге беретін уақытша құпия сөз (оқуға оңай: шатастыратын 0/O, 1/l жоқ)."""
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(10))
        if not password_problem(pw):
            return pw


def normalize_login(raw: str) -> str:
    """Логинді қалыпқа келтіру: «Erlan Sarsenov» -> «erlan.sarsenov», «Ерлан» -> «erlan» (кирилл -> латын, бос орын -> нүкте)."""
    s = translit((raw or "").strip())
    s = re.sub(r"\s+", ".", s)
    s = re.sub(r"[^a-z0-9_.-]", "", s)
    return re.sub(r"\.{2,}", ".", s).strip(".-_")[:32]


def login_problem(login: str) -> Optional[str]:
    if not LOGIN_RE.match(login or ""):
        return "Логин: 3-32 символ, тек кіші латын әріптері, сан және _ . -"
    if login in RESERVED or sysdb.one("SELECT 1 AS x FROM users WHERE login=?", (login,)):
        return "Бұл логин бос емес, басқасын таңдаңыз"
    return None


# ------------------------------------------------------------------ сессиядағы қолданушы
def _session_user(row: dict) -> dict:
    """UI сессиясында сақталатын қолданушы (хэшсіз)."""
    comp = sysdb.one("SELECT name, slug FROM companies WHERE id=?", (row["company_id"],))
    return {"id": row["id"], "login": row["login"], "full_name": row["full_name"], "name": row["full_name"], "email": row.get("email"),
            "role": row["role"], "is_owner": bool(row["is_owner"]), "must_change_pw": bool(row["must_change_pw"]),
            "company_id": row["company_id"], "company": comp["name"], "workspace": comp["slug"]}


def refresh(user: dict) -> Optional[dict]:
    """Сессиядағы қолданушыны ДҚ-дан жаңарту: әкімші рөлді өзгертсе немесе өшірсе, бірден күшіне енеді."""
    row = sysdb.one("SELECT * FROM users WHERE id=?", (user["id"],))
    if not row or not row["is_active"]:
        return None
    return _session_user(row)


# ------------------------------------------------------------------ тіркелу және кіру
def register_company(company: str, full_name: str, login: str, password: str, email: str = "") -> Tuple[Optional[dict], Optional[str]]:
    """Жаңа компания + оның бірінші әкімшісін (иесін) тіркеу. Қайтарады: (қолданушы, қате)."""
    ensure_ready()
    company, full_name, email = (company or "").strip(), (full_name or "").strip(), (email or "").strip()
    login = normalize_login(login)
    if len(company) < 2:
        return None, "Компания атауын жазыңыз"
    if len(full_name) < 3:
        return None, "Аты-жөніңізді толық жазыңыз"
    err = login_problem(login) or password_problem(password)
    if err:
        return None, err
    if email and not EMAIL_RE.match(email):
        return None, "Email қате жазылған"
    cid = sysdb.execute("INSERT INTO companies (name, slug, created_at) VALUES (?,?,?)", (company, f"tmp-{secrets.token_hex(6)}", sysdb.now()))
    sysdb.execute("UPDATE companies SET slug=? WHERE id=?", (f"co{cid:05d}", cid))
    uid = sysdb.execute("INSERT INTO users (company_id, login, full_name, email, role, is_owner, password_hash, created_at) VALUES (?,?,?,?,?,?,?,?)",
                        (cid, login, full_name, email or None, "admin", 1, hash_password(password), sysdb.now()))
    user = _session_user(sysdb.one("SELECT * FROM users WHERE id=?", (uid,)))
    sysdb.audit("register", user, f"Компания тіркелді: {company}")
    return user, None


def register(login: str, password: str, company: str):
    """Ескі интерфейспен үйлесімділік: аты-жөні ретінде компания атауы алынады."""
    return register_company(company, company if len((company or "").strip()) >= 3 else f"{company} admin", login, password)


def login_attempt(login: str, password: str) -> Tuple[Optional[dict], Optional[str]]:
    """Кіру. Қайтарады: (қолданушы, қате). Қате болса себебін айтады, бірақ логиннің бар-жоғын ашпайды."""
    ensure_ready()
    login = normalize_login(login)
    row = sysdb.one("SELECT * FROM users WHERE login=?", (login,))
    generic = "Логин немесе құпия сөз қате"
    if not row:
        verify_password(password or "", hash_password("dummy", "00" * 16))   # уақыт бірдей кетсін
        sysdb.audit("login_failed", login=login, detail="белгісіз логин")
        return None, generic
    now = dt.datetime.now()
    if row["locked_until"] and dt.datetime.fromisoformat(row["locked_until"]) > now:
        left = int((dt.datetime.fromisoformat(row["locked_until"]) - now).total_seconds() // 60) + 1
        return None, f"Аккаунт уақытша бұғатталған (қате құпия сөз тым көп). {left} минуттан кейін қайталаңыз."
    if not verify_password(password or "", row["password_hash"]):
        fails = row["failed_attempts"] + 1
        locked = (now + dt.timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds") if fails >= MAX_FAILED else None
        sysdb.execute("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?", (0 if locked else fails, locked, row["id"]))
        sysdb.audit("login_failed", company_id=row["company_id"], login=login, detail="қате құпия сөз" + (" -> бұғатталды" if locked else ""))
        if locked:
            return None, f"Құпия сөз {MAX_FAILED} рет қате енгізілді. Аккаунт {LOCK_MINUTES} минутқа бұғатталды."
        return None, f"{generic} (қалған әрекет: {MAX_FAILED - fails})"
    if not row["is_active"]:
        return None, "Аккаунт өшірілген. Компания әкімшісіне хабарласыңыз."
    sysdb.execute("UPDATE users SET failed_attempts=0, locked_until=NULL, last_login=? WHERE id=?", (sysdb.now(), row["id"]))
    user = _session_user(row)
    sysdb.audit("login", user)
    return user, None


def authenticate(login: str, password: str) -> Optional[dict]:
    return login_attempt(login, password)[0]


def change_password(user: dict, old: str, new: str) -> Optional[str]:
    row = sysdb.one("SELECT * FROM users WHERE id=?", (user["id"],))
    if not row or not verify_password(old or "", row["password_hash"]):
        return "Ағымдағы құпия сөз қате"
    if old == new:
        return "Жаңа құпия сөз ескісінен өзгеше болуы керек"
    err = password_problem(new)
    if err:
        return err
    sysdb.execute("UPDATE users SET password_hash=?, must_change_pw=0 WHERE id=?", (hash_password(new), user["id"]))
    sysdb.audit("password_change", user)
    return None


# ------------------------------------------------------------------ қызметкерлерді басқару (тек әкімші)
def _require_admin(actor: dict) -> None:
    if not actor or actor.get("role") != "admin":
        raise PermissionError("Бұл әрекет тек әкімшіге рұқсат етілген")


def _target(actor: dict, user_id: int) -> dict:
    _require_admin(actor)
    row = sysdb.one("SELECT * FROM users WHERE id=? AND company_id=?", (user_id, actor["company_id"]))
    if not row:
        raise PermissionError("Қолданушы табылмады (басқа компанияның қолданушысын басқаруға болмайды)")
    return row


def list_users(actor: dict) -> list:
    _require_admin(actor)
    return sysdb.query("SELECT id, login, full_name, email, role, is_owner, is_active, must_change_pw, created_at, last_login "
                       "FROM users WHERE company_id=? ORDER BY is_owner DESC, role, full_name", (actor["company_id"],))


def add_user(actor: dict, login: str, full_name: str, role: str, email: str = "") -> Tuple[Optional[str], Optional[str]]:
    """Қызметкер қосу. Қайтарады: (уақытша_құпия_сөз, қате)."""
    _require_admin(actor)
    login, full_name, email = normalize_login(login), (full_name or "").strip(), (email or "").strip()
    if role not in sysdb.ROLES:
        return None, "Рөл қате"
    if len(full_name) < 3:
        return None, "Қызметкердің аты-жөнін толық жазыңыз"
    err = login_problem(login)
    if err:
        return None, err
    if email and not EMAIL_RE.match(email):
        return None, "Email қате жазылған"
    pw = temp_password()
    sysdb.execute("INSERT INTO users (company_id, login, full_name, email, role, password_hash, must_change_pw, created_at) VALUES (?,?,?,?,?,?,1,?)",
                  (actor["company_id"], login, full_name, email or None, role, hash_password(pw), sysdb.now()))
    sysdb.audit("user_add", actor, f"{login} ({sysdb.ROLES[role][0]}) қосылды")
    return pw, None


def set_role(actor: dict, user_id: int, role: str) -> Optional[str]:
    row = _target(actor, user_id)
    if role not in sysdb.ROLES:
        return "Рөл қате"
    if row["is_owner"]:
        return "Компания иесінің рөлін өзгертуге болмайды"
    sysdb.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
    sysdb.audit("user_role", actor, f"{row['login']}: {row['role']} -> {role}")
    return None


def set_active(actor: dict, user_id: int, active: bool) -> Optional[str]:
    row = _target(actor, user_id)
    if row["is_owner"] or row["id"] == actor["id"]:
        return "Компания иесін немесе өзіңізді өшіруге болмайды"
    sysdb.execute("UPDATE users SET is_active=? WHERE id=?", (int(active), user_id))
    sysdb.audit("user_active" if active else "user_disable", actor, row["login"])
    return None


def reset_password(actor: dict, user_id: int) -> str:
    row = _target(actor, user_id)
    pw = temp_password()
    sysdb.execute("UPDATE users SET password_hash=?, must_change_pw=1, failed_attempts=0, locked_until=NULL WHERE id=?", (hash_password(pw), user_id))
    sysdb.audit("user_reset_pw", actor, row["login"])
    return pw


def delete_user(actor: dict, user_id: int) -> Optional[str]:
    row = _target(actor, user_id)
    if row["is_owner"] or row["id"] == actor["id"]:
        return "Компания иесін немесе өзіңізді жоюға болмайды"
    sysdb.execute("DELETE FROM users WHERE id=?", (user_id,))
    sysdb.audit("user_delete", actor, row["login"])
    return None


# ------------------------------------------------------------------ бірінші іске қосу
_ready = {}


def ensure_ready() -> None:
    """Жүйелік ДҚ бос болса: ескі app/users.json-дағы аккаунттарды көшіреді (admin, analyst -> «Demo Retail» компаниясы)."""
    key = str(sysdb.db_file())
    if _ready.get(key):
        return
    if not sysdb.one("SELECT 1 AS x FROM users LIMIT 1"):
        try:
            legacy = json.loads(LEGACY_USERS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            legacy = {}
        demo_id = None
        for login, u in legacy.items():
            if u.get("role") in ("admin", "analyst"):
                if demo_id is None:
                    demo_id = sysdb.execute("INSERT INTO companies (name, slug, created_at) VALUES (?,?,?)", ("Demo Retail", "demo", sysdb.now()))
                cid, role, owner = demo_id, u["role"], int(u["role"] == "admin" and login == "admin")
            else:  # ескі нұсқада тіркелген компания: логин = жұмыс кеңістігі
                cid = sysdb.execute("INSERT INTO companies (name, slug, created_at) VALUES (?,?,?)", (u.get("name", login), u.get("workspace", login), sysdb.now()))
                role, owner = "admin", 1
            sysdb.execute("INSERT INTO users (company_id, login, full_name, role, is_owner, password_hash, created_at) VALUES (?,?,?,?,?,?,?)",
                          (cid, login, u.get("name", login), role, owner, u["hash"], sysdb.now()))
    _ready[key] = True
