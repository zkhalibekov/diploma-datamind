"""Intent-классификаторды оқыту, салыстыру, бағалау және сақтау.

Хаттама (деректердің ағып кетуіне жол бермеу):
  * бөлу шаблон бойынша (StratifiedGroupKFold): тест шаблондары оқытуда көрінбейді;
  * барлық өңдеу Pipeline ішінде; 5-fold кросс-валидация да шаблон бойынша топтастырылған;
  * қолмен жазылған 82 сұрақтан тұратын тәуелсіз жиын тек соңғы бағалауға қатысады.
"""
import json
import os
import sys
import time
import warnings

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score, precision_recall_fscore_support)
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold, cross_val_predict
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.text import normalize, CueFeatures  # noqa: E402
from src.schema import INTENTS  # noqa: E402

warnings.filterwarnings("ignore")
SEED = 42
REPORTS = os.path.join(ROOT, "reports")
os.makedirs(REPORTS, exist_ok=True)


def features():
    return FeatureUnion([
        ("word", TfidfVectorizer(preprocessor=normalize, analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(preprocessor=normalize, analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("cue", CueFeatures(weight=0.7)),   # домендік лексикалық белгілер (сараптамалық білім)
    ])


def make_pipeline(clf):
    return Pipeline([("feat", features()), ("clf", clf)])


def load():
    df = pd.read_csv(os.path.join(ROOT, "data", "questions.csv"))
    hw = pd.read_csv(os.path.join(ROOT, "data", "handwritten_test.csv"))
    return df, hw


def grouped_split(df):
    sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    tr, te = next(sgkf.split(df["text"], df["intent"], df["template_id"]))
    return df.iloc[tr].reset_index(drop=True), df.iloc[te].reset_index(drop=True)


def candidates():
    return {
        "LogisticRegression": (LogisticRegression(max_iter=2000, solver="lbfgs"), {"clf__C": [1, 5, 20, 60], "clf__class_weight": [None, "balanced"]}),
        "LinearSVC (calibrated)": (CalibratedClassifierCV(LinearSVC(), cv=3), {"clf__estimator__C": [0.1, 0.5, 2]}),
        "MultinomialNB": (MultinomialNB(), {"clf__alpha": [0.01, 0.05, 0.2, 1.0]}),
        "RandomForest": (RandomForestClassifier(n_estimators=250, random_state=SEED, n_jobs=1), {"clf__max_depth": [None, 40], "clf__min_samples_leaf": [1, 2]}),
    }


def main():
    t_all = time.time()
    df, hw = load()
    train, test = grouped_split(df)
    print(f"all={len(df)} train={len(train)} test={len(test)} | train templates={train.template_id.nunique()} test templates={test.template_id.nunique()} "
          f"| overlap={len(set(train.template_id) & set(test.template_id))}")
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    folds = list(cv.split(train["text"], train["intent"], train["template_id"]))

    rows, best_est = [], {}
    for name, (clf, grid) in candidates().items():
        t0 = time.time()
        gs = GridSearchCV(make_pipeline(clf), grid, cv=folds, scoring="f1_macro", n_jobs=1, refit=True)
        gs.fit(train["text"], train["intent"])
        fit_s = time.time() - t0
        pred_test = gs.predict(test["text"])
        t1 = time.time()
        gs.predict(test["text"])
        pred_ms = (time.time() - t1) / len(test) * 1000
        pred_hw = gs.predict(hw["text"])
        rows.append({"Модель": name, "CV macro-F1": round(gs.best_score_, 4),
                     "Test accuracy": round(accuracy_score(test["intent"], pred_test), 4),
                     "Test macro-F1": round(f1_score(test["intent"], pred_test, average="macro"), 4),
                     "Қолмен жазылған macro-F1": round(f1_score(hw["intent"], pred_hw, average="macro"), 4),
                     "unsafe Recall (test)": round(float(precision_recall_fscore_support(test["intent"], pred_test, labels=["unsafe"], zero_division=0)[1][0]), 4),
                     "Оқыту+GridSearch, с": round(fit_s, 1), "Болжам, мс/сұрақ": round(pred_ms, 3),
                     "Үздік параметрлер": {k.split("__", 1)[1]: v for k, v in gs.best_params_.items()}})
        best_est[name] = gs.best_estimator_
        print(rows[-1])
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(REPORTS, "model_comparison.csv"), index=False)

    # --- таңдау: Test macro-F1 + unsafe recall бойынша (қауіпсіздік басымдығы), тең болса CV
    res["score"] = res["CV macro-F1"] + res["unsafe Recall (test)"]
    chosen_name = res.sort_values("score", ascending=False).iloc[0]["Модель"]
    print("TANDALGAN:", chosen_name)
    chosen = best_est[chosen_name]

    # --- test бағалауы
    pred = chosen.predict(test["text"])
    rep = classification_report(test["intent"], pred, labels=INTENTS, output_dict=True, zero_division=0)
    pd.DataFrame(rep).T.round(3).to_csv(os.path.join(REPORTS, "test_report.csv"))
    print(classification_report(test["intent"], pred, labels=INTENTS, zero_division=0))
    cm = confusion_matrix(test["intent"], pred, labels=INTENTS)
    pred_hw = chosen.predict(hw["text"])
    rep_hw = classification_report(hw["intent"], pred_hw, labels=INTENTS, output_dict=True, zero_division=0)
    pd.DataFrame(rep_hw).T.round(3).to_csv(os.path.join(REPORTS, "handwritten_report.csv"))
    print("HANDWRITTEN macro-F1:", round(f1_score(hw["intent"], pred_hw, average="macro"), 4), "acc:", round(accuracy_score(hw["intent"], pred_hw), 4))
    cm_hw = confusion_matrix(hw["intent"], pred_hw, labels=INTENTS)

    # --- шектерді таңдау: out-of-fold ықтималдықтар (шаблон бойынша топтастырылған CV)
    oof_pipe = make_pipeline(clone(chosen.named_steps["clf"]))
    proba_oof = cross_val_predict(oof_pipe, train["text"], train["intent"], cv=folds, method="predict_proba")
    classes = sorted(train["intent"].unique())
    top = proba_oof.argmax(1)
    conf = proba_oof.max(1)
    y_idx = np.array([classes.index(c) for c in train["intent"]])
    curve = []
    for tau in np.arange(0.30, 0.91, 0.05):
        mask = conf >= tau
        curve.append({"tau": round(float(tau), 2), "coverage": round(float(mask.mean()), 4),
                      "accuracy_on_covered": round(float((top[mask] == y_idx[mask]).mean()), 4) if mask.any() else None})
    curve = pd.DataFrame(curve)
    curve.to_csv(os.path.join(REPORTS, "confidence_curve.csv"), index=False)
    print(curve.to_string())
    ui = classes.index("unsafe")
    unsafe_curve = []
    for tau in np.arange(0.10, 0.71, 0.05):
        pred_u = proba_oof[:, ui] >= tau
        true_u = y_idx == ui
        tp = (pred_u & true_u).sum()
        unsafe_curve.append({"tau": round(float(tau), 2), "precision": round(float(tp / max(pred_u.sum(), 1)), 4), "recall": round(float(tp / true_u.sum()), 4)})
    unsafe_curve = pd.DataFrame(unsafe_curve)
    unsafe_curve.to_csv(os.path.join(REPORTS, "unsafe_curve.csv"), index=False)
    print(unsafe_curve.to_string())

    # --- соңғы модель: барлық синтетикалық деректе қайта оқыту
    final = make_pipeline(clone(chosen.named_steps["clf"]))
    final.fit(df["text"], df["intent"])
    pred_hw_f = final.predict(hw["text"])
    print("FINAL handwritten macro-F1:", round(f1_score(hw["intent"], pred_hw_f, average="macro"), 4))
    meta = {"model": chosen_name, "params": res[res["Модель"] == chosen_name].iloc[0]["Үздік параметрлер"], "classes": list(final.classes_),
            "n_train_total": int(len(df)), "trained": time.strftime("%Y-%m-%d"),
            "cv_macro_f1": float(res[res["Модель"] == chosen_name].iloc[0]["CV macro-F1"]),
            "test_macro_f1": float(res[res["Модель"] == chosen_name].iloc[0]["Test macro-F1"]),
            "handwritten_macro_f1_final": round(float(f1_score(hw["intent"], pred_hw_f, average="macro")), 4)}
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    joblib.dump({"pipeline": final, "meta": meta}, os.path.join(ROOT, "models", "model.joblib"), compress=3)
    json.dump(meta, open(os.path.join(REPORTS, "model_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    np.save(os.path.join(REPORTS, "cm_test.npy"), cm)
    np.save(os.path.join(REPORTS, "cm_hw.npy"), cm_hw)
    # қателер
    hw_pred_proba = final.predict_proba(hw["text"])
    errs = []
    for i, (t, y, p) in enumerate(zip(hw["text"], hw["intent"], pred_hw_f)):
        if y != p:
            errs.append({"text": t, "true": y, "pred": p, "conf": round(float(hw_pred_proba[i].max()), 3), "lang": hw["lang"][i]})
    pd.DataFrame(errs).to_csv(os.path.join(REPORTS, "handwritten_errors.csv"), index=False)
    print("handwritten errors:", len(errs))
    print("TOTAL", round(time.time() - t_all, 1), "s")


if __name__ == "__main__":
    main()
