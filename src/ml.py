"""ML қабаты: intent-классификаторды жүктеу, болжау және түсіндіру (ең әсерлі белгілер)."""
import os
import threading
from typing import Dict, List, Tuple

import joblib
import numpy as np

from .schema import MODEL_PATH

_lock = threading.Lock()
_bundle = None


def load(path: str = MODEL_PATH, force: bool = False):
    global _bundle
    with _lock:
        if _bundle is None or force:
            _bundle = joblib.load(path)
        return _bundle


def is_loaded() -> bool:
    return _bundle is not None


def predict(text: str) -> Tuple[str, float, Dict[str, float]]:
    b = load()
    pipe = b["pipeline"]
    proba = pipe.predict_proba([text])[0]
    classes = list(pipe.classes_)
    i = int(np.argmax(proba))
    return classes[i], float(proba[i]), {c: round(float(p), 4) for c, p in zip(classes, proba)}


def _feature_names(pipe) -> List[str]:
    names: List[str] = []
    for name, tr in pipe.named_steps["feat"].transformer_list:
        if name in ("word", "char"):
            names += [f"{name}:{n}" for n in tr.get_feature_names_out()]
        else:
            from .text import CUES
            names += [f"cue:{k}" for k in CUES]
    return names


def explain(text: str, intent: str, k: int = 6) -> List[Dict]:
    """Таңдалған ниетке ең көп үлес қосқан белгілер (сызықтық модельдің салмағы x белгі мәні)."""
    b = load()
    pipe = b["pipeline"]
    clf = pipe.named_steps["clf"]
    X = pipe.named_steps["feat"].transform([text])
    classes = list(pipe.classes_)
    ci = classes.index(intent)
    coefs = None
    if hasattr(clf, "calibrated_classifiers_"):  # CalibratedClassifierCV(LinearSVC)
        coefs = np.mean([cc.estimator.coef_ for cc in clf.calibrated_classifiers_], axis=0)
    elif hasattr(clf, "coef_"):
        coefs = clf.coef_
    if coefs is None:
        return []
    row = coefs[ci] if coefs.shape[0] > 1 else coefs[0]
    contrib = X.multiply(row).toarray().ravel() if hasattr(X, "multiply") else X * row
    names = _feature_names(pipe)
    idx = np.argsort(-contrib)[:k]
    return [{"feature": names[i], "contribution": round(float(contrib[i]), 4)} for i in idx if contrib[i] > 0]
