"""Қолданушы қосу/жаңарту: python scripts/add_user.py <login> <password> <admin|analyst> "<Аты-жөні>" """
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.auth import USERS_FILE, hash_password, load_users  # noqa: E402

if len(sys.argv) < 4 or sys.argv[3] not in ("admin", "analyst"):
    sys.exit(__doc__)
login, pw, role = sys.argv[1].lower(), sys.argv[2], sys.argv[3]
name = sys.argv[4] if len(sys.argv) > 4 else login
users = load_users()
users[login] = {"hash": hash_password(pw), "role": role, "name": name}
USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"OK: {login} ({role}) -> {USERS_FILE}")
