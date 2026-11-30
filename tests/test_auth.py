from app.auth import authenticate, hash_password, verify_password


def test_hash_roundtrip():
    h = hash_password("x1")
    assert verify_password("x1", h) and not verify_password("x2", h)


def test_login():
    assert authenticate("admin", "DataMind@2026")["role"] == "admin"
    assert authenticate("admin", "bad") is None and authenticate("zzz", "bad") is None
