import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# тесттер өз журналын пайдаланады (нақты журналды былғамайды)
os.environ["DATAMIND_LOG"] = os.path.join(tempfile.mkdtemp(), "test_log.db")
# тесттер өз жүйелік ДҚ-сын пайдаланады (нақты қолданушылар мен компанияларды былғамайды)
os.environ["DATAMIND_SYSDB"] = os.path.join(tempfile.mkdtemp(), "test_sys.db")


@pytest.fixture(scope="session", autouse=True)
def _prepare():
    if not os.path.exists(os.path.join(ROOT, "data", "shop_demo.db")):
        subprocess.check_call([sys.executable, os.path.join(ROOT, "scripts", "make_db.py")])
    if not os.path.exists(os.path.join(ROOT, "models", "model.joblib")):
        pytest.exit("models/model.joblib жоқ. Алдымен: python scripts/make_questions.py && python scripts/train.py", returncode=2)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from api.main import app
    with TestClient(app) as c:
        yield c
