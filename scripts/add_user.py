"""Терминалдан қолданушы қосу (әдетте бұл «Қызметкерлер» бетінде жасалады).

    python scripts/add_user.py <login> <admin|analyst|employee> "<Аты-жөні>" [компания_slug=demo]

Уақытша құпия сөз экранға шығады; қолданушы алғашқы кіруде оны ауыстырады.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import auth  # noqa: E402
from src import sysdb  # noqa: E402

if len(sys.argv) < 4 or sys.argv[2] not in sysdb.ROLES:
    sys.exit(__doc__)
auth.ensure_ready()
slug = sys.argv[4] if len(sys.argv) > 4 else "demo"
owner = sysdb.one("SELECT u.* FROM users u JOIN companies c ON c.id=u.company_id WHERE c.slug=? AND u.role='admin' ORDER BY u.is_owner DESC LIMIT 1", (slug,))
if not owner:
    sys.exit(f"Компания табылмады немесе әкімшісі жоқ: {slug}")
pw, err = auth.add_user({"id": owner["id"], "role": "admin", "company_id": owner["company_id"], "login": owner["login"]}, sys.argv[1], sys.argv[3], sys.argv[2])
sys.exit(f"Қате: {err}") if err else print(f"OK: {sys.argv[1]} ({sysdb.ROLES[sys.argv[2]][0]}), уақытша құпия сөз: {pw}")
