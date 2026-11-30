"""Қарапайым аутентификация (PBKDF2-HMAC-SHA256, тұздалған хэш). Құпия сөздер ашық түрде сақталмайды.

Қолданушылар app/users.json файлында: {"login": {"hash": "...", "role": "admin|analyst", "name": "..."}}
Жаңа қолданушы қосу:  python scripts/add_user.py <login> <password> <admin|analyst> "<Аты-жөні>"
"""
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

USERS_FILE = Path(os.environ.get("DATAMIND_USERS", Path(__file__).with_name("users.json")))
ITERATIONS = 200_000


def hash_password(password: str, salt: str | None = None) -> str:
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


def load_users() -> dict:
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_users(users: dict) -> None:
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, USERS_FILE)


def register(login: str, password: str, company: str):
    """Жаңа компания тіркеу. Қайтарады: (user, қате_мәтіні). Жұмыс кеңістігі = логин (бір компания - бір кеңістік)."""
    import re
    login = (login or "").strip().lower()
    company = (company or "").strip()
    if not re.match(r"^[a-z0-9][a-z0-9_.-]{2,31}$", login):
        return None, "Логин: 3-32 символ, тек латын әріптері, сан, _ . -"
    if login in ("demo", "admin", "analyst", "root"):
        return None, "Бұл логин бос емес"
    if len(company) < 2:
        return None, "Компания атауын жазыңыз"
    if len(password or "") < 8:
        return None, "Құпия сөз кемінде 8 символ болуы керек"
    users = load_users()
    if login in users:
        return None, "Бұл логин бос емес"
    users[login] = {"hash": hash_password(password), "role": "owner", "name": company, "workspace": login}
    _save_users(users)
    return {"login": login, "role": "owner", "name": company, "workspace": login}, None


def authenticate(login: str, password: str):
    """Сәтті болса {'login','role','name'}, әйтпесе None. Қолданушы жоқ болса да уақыт бірдей кетеді."""
    user = load_users().get((login or "").strip().lower())
    stored = user["hash"] if user else hash_password("dummy", "00" * 16)
    ok = verify_password(password or "", stored)
    if user and ok:
        return {"login": login.strip().lower(), "role": user.get("role", "analyst"), "name": user.get("name", login),
                "workspace": user.get("workspace", "demo")}
    return None
