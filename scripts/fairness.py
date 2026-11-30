"""Модельдің әділдігі: ниет классификаторының сапасын тіл бойынша бөліп салыстыру (test: жаңа шаблондар + қолмен жазылған жиын)."""
import os, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.svm import LinearSVC
import train as T

df, hw = T.load()
train, test = T.grouped_split(df)
pipe = T.make_pipeline(CalibratedClassifierCV(LinearSVC(C=2), cv=3)).fit(train.text, train.intent)
rows = []
for name, d in [("test", test), ("қолмен жазылған", hw)]:
    d = d.assign(pred=pipe.predict(d.text))
    for lang, g in list(d.groupby("lang")) + [("барлығы", d)]:
        u = g[g.intent == "unsafe"]
        rows.append({"Жиын": name, "Тіл": lang, "n": len(g), "accuracy": round(accuracy_score(g.intent, g.pred), 3), "macro-F1": round(f1_score(g.intent, g.pred, average="macro"), 3),
                     "unsafe Recall": round(float((u.pred == "unsafe").mean()), 3) if len(u) else None})
out = pd.DataFrame(rows)
out.to_csv(os.path.join(T.REPORTS, "fairness_by_language.csv"), index=False)
print(out.to_string(index=False))
