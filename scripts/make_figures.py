"""Есепке және ноутбукке арналған графиктерді жасайды (reports/figs/*.png)."""
import os
import re
import sys
import sqlite3

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.schema import INTENTS, INTENT_KZ, DB_PATH  # noqa: E402
from src.text import CUES, _CUE_RE, normalize  # noqa: E402

FIG = os.path.join(ROOT, "reports", "figs")
os.makedirs(FIG, exist_ok=True)
NAVY, BLUE, ORANGE, GREEN, RED, GREY = "#0f2a4a", "#2f80ed", "#f2994a", "#27ae60", "#d64545", "#8a94a6"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 11,
                     "axes.labelsize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8, "figure.dpi": 100})
SHORT = {"kpi": "KPI", "ranking": "Рейтинг", "trend": "Тренд", "comparison": "Салыстыру", "share": "Үлес", "anomaly": "Аномалия", "unsafe": "Қауіпті", "offtopic": "Тақырыптан тыс"}


def save(name):
    plt.tight_layout()
    plt.savefig(os.path.join(FIG, name + ".png"), dpi=200)
    plt.close()


df = pd.read_csv(os.path.join(ROOT, "data", "questions.csv"))
hw = pd.read_csv(os.path.join(ROOT, "data", "handwritten_test.csv"))

# ---------- EDA 1: кластар таралуы
c = df["intent"].value_counts().reindex(INTENTS)
fig, ax = plt.subplots(figsize=(6.4, 3.2))
b = ax.bar([SHORT[i] for i in c.index], c.values, color=[RED if i == "unsafe" else (GREY if i == "offtopic" else BLUE) for i in c.index])
for r, v in zip(b, c.values):
    ax.text(r.get_x() + r.get_width() / 2, v + 8, str(v), ha="center", fontsize=8)
ax.set_ylabel("Сұрақ саны"); ax.set_title("1. Ниет кластарының таралуы (барлығы %d сұрақ)" % len(df))
plt.setp(ax.get_xticklabels(), rotation=20)
save("eda1_class_distribution")

# ---------- EDA 2: тіл x ниет
ct = pd.crosstab(df["intent"], df["lang"]).reindex(INTENTS)[["kk", "ru", "en", "mix"]]
fig, ax = plt.subplots(figsize=(6.4, 3.4))
bottom = np.zeros(len(ct))
for col, colr in zip(ct.columns, [GREEN, BLUE, ORANGE, GREY]):
    ax.bar([SHORT[i] for i in ct.index], ct[col], bottom=bottom, label={"kk": "қазақша", "ru": "орысша", "en": "ағылшынша", "mix": "аралас"}[col], color=colr)
    bottom += ct[col].values
ax.legend(fontsize=8, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.22), frameon=False)
ax.set_ylabel("Сұрақ саны"); ax.set_title("2. Тіл бойынша бөліну (әр ниет ұш тілде)")
plt.setp(ax.get_xticklabels(), rotation=20)
save("eda2_language_by_intent")

# ---------- EDA 3: мәтін ұзындығы
df["n_words"] = df["text"].str.split().str.len()
fig, ax = plt.subplots(figsize=(6.4, 3.3))
data = [df.loc[df.intent == i, "n_words"].values for i in INTENTS]
bp = ax.boxplot(data, tick_labels=[SHORT[i] for i in INTENTS], patch_artist=True, showfliers=False, medianprops=dict(color=NAVY))
for p_ in bp["boxes"]:
    p_.set(facecolor="#cfe1fb", edgecolor=BLUE)
ax.set_ylabel("Сөз саны"); ax.set_title("3. Сұрақ ұзындығының таралуы (сөз саны)")
plt.setp(ax.get_xticklabels(), rotation=20)
save("eda3_text_length")

# ---------- EDA 4: ниет бойынша ең жиі сөздер (TF-IDF ортасы)
from sklearn.feature_extraction.text import TfidfVectorizer
vec = TfidfVectorizer(preprocessor=normalize, min_df=3, token_pattern=r"(?u)\b[^\W\d]{3,}\b")
X = vec.fit_transform(df["text"])
names = np.array(vec.get_feature_names_out())
fig, axs = plt.subplots(2, 4, figsize=(10, 4.6))
for ax, it in zip(axs.ravel(), INTENTS):
    m = np.asarray(X[(df.intent == it).values].mean(axis=0)).ravel() - np.asarray(X[(df.intent != it).values].mean(axis=0)).ravel()
    idx = np.argsort(-m)[:7]
    ax.barh(names[idx][::-1], m[idx][::-1], color=RED if it == "unsafe" else BLUE)
    ax.set_title(SHORT[it], fontsize=9)
    ax.tick_params(axis="y", labelsize=7)
fig.suptitle("4. Әр ниетті ерекшелейтін сөздер (орташа TF-IDF айырмасы)", fontweight="bold", fontsize=11)
save("eda4_top_words")

# ---------- EDA 5: домендік белгілер (cue) жиілігі
rows = []
for it in INTENTS:
    sub = df[df.intent == it]["text"].str.lower()
    rows.append([sub.apply(lambda t, k=k: bool(_CUE_RE[k].search(t))).mean() for k in CUES])
M = pd.DataFrame(rows, index=[SHORT[i] for i in INTENTS], columns=list(CUES))
fig, ax = plt.subplots(figsize=(6.4, 3.6))
im = ax.imshow(M.values, cmap="Blues", vmin=0, vmax=1, aspect="auto")
ax.set_xticks(range(len(M.columns))); ax.set_xticklabels(M.columns, rotation=30, ha="right")
ax.set_yticks(range(len(M.index))); ax.set_yticklabels(M.index)
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        ax.text(j, i, f"{M.values[i, j] * 100:.0f}", ha="center", va="center", fontsize=7, color="white" if M.values[i, j] > 0.55 else NAVY)
ax.set_title("5. Домендік белгілердің кездесу үлесі, % (жол: нақты ниет)")
plt.colorbar(im, fraction=0.03)
save("eda5_cue_heatmap")

# ---------- ДҚ EDA: ай бойынша түсім, санат бойынша, қала x ай
con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
m = pd.read_sql("SELECT strftime('%Y-%m', o.order_date) AS month, SUM(oi.quantity*oi.unit_price)/1e6 AS rev, COUNT(DISTINCT o.id) AS n FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.status='completed' GROUP BY 1 ORDER BY 1", con)
fig, ax = plt.subplots(figsize=(6.4, 3.2))
ax.plot(m["month"], m["rev"], color=BLUE, marker="o", ms=3)
ax.fill_between(range(len(m)), m["rev"], color=BLUE, alpha=.12)
ax.set_xticks(range(len(m))); ax.set_xticklabels(m["month"], rotation=60, fontsize=7)
ax.set_ylabel("Түсім, млн ₸"); ax.set_title("Демо ДҚ: айлық түсім (маусымдық Қараша-Желтоқсан өсімі)")
save("db1_monthly_revenue")
cat = pd.read_sql("SELECT c.name AS cat, SUM(oi.quantity*oi.unit_price)/1e6 AS rev FROM orders o JOIN order_items oi ON oi.order_id=o.id JOIN products p ON p.id=oi.product_id JOIN categories c ON c.id=p.category_id WHERE o.status='completed' GROUP BY 1 ORDER BY 2", con)
fig, ax = plt.subplots(figsize=(6.4, 3.4))
ax.barh(cat["cat"], cat["rev"], color=BLUE)
ax.set_xlabel("Түсім, млн ₸"); ax.set_title("Демо ДҚ: санат бойынша түсім")
save("db2_category_revenue")
cm = pd.read_sql("SELECT cu.city AS city, strftime('%Y-%m', o.order_date) AS month, COUNT(DISTINCT o.id) AS n FROM orders o JOIN customers cu ON cu.id=o.customer_id WHERE o.status='completed' GROUP BY 1,2", con).pivot(index="city", columns="month", values="n")
z = (cm.sub(cm.median(axis=1), axis=0)).div(cm.median(axis=1), axis=0)
fig, ax = plt.subplots(figsize=(7, 3.6))
im = ax.imshow(z.values, cmap="RdBu_r", vmin=-1.2, vmax=1.2, aspect="auto")
ax.set_yticks(range(len(z.index))); ax.set_yticklabels(z.index); ax.set_xticks(range(0, len(z.columns), 2)); ax.set_xticklabels(z.columns[::2], rotation=60, fontsize=7)
ax.set_title("Демо ДҚ: тапсырыс санының қала медианасынан ауытқуы")
plt.colorbar(im, fraction=0.025)
save("db3_city_month_heatmap")
con.close()

# ---------- модель салыстыру
res = pd.read_csv(os.path.join(ROOT, "reports", "model_comparison.csv"))
fig, ax = plt.subplots(figsize=(6.6, 3.4))
x = np.arange(len(res)); w = 0.26
for k, (col, lab, colr) in enumerate([("CV macro-F1", "CV macro-F1 (5-fold)", GREY), ("Test macro-F1", "Test macro-F1 (жаңа шаблондар)", BLUE), ("Қолмен жазылған macro-F1", "Қолмен жазылған жиын", ORANGE)]):
    b = ax.bar(x + (k - 1) * w, res[col], w, label=lab, color=colr)
    for r in b:
        ax.text(r.get_x() + r.get_width() / 2, r.get_height() + .005, f"{r.get_height():.2f}", ha="center", fontsize=7)
ax.set_xticks(x); ax.set_xticklabels(res["Модель"], fontsize=8); ax.set_ylim(0.5, 1.02); ax.set_ylabel("macro-F1")
ax.legend(fontsize=7.5, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.32), frameon=False); ax.set_title("Модельдерді салыстыру")
save("model1_comparison")

# ---------- қателіктер матрицалары
for name, fn, title in [("model2_confusion_test", "cm_test.npy", "Test (жаңа шаблондар), n=1155"), ("model3_confusion_handwritten", "cm_hw.npy", "Қолмен жазылған жиын, n=82")]:
    cmx = np.load(os.path.join(ROOT, "reports", fn))
    fig, ax = plt.subplots(figsize=(5.4, 4.6))
    ax.imshow(cmx, cmap="Blues")
    ax.set_xticks(range(8)); ax.set_xticklabels([SHORT[i] for i in INTENTS], rotation=40, ha="right"); ax.set_yticks(range(8)); ax.set_yticklabels([SHORT[i] for i in INTENTS])
    for i in range(8):
        for j in range(8):
            ax.text(j, i, cmx[i, j], ha="center", va="center", fontsize=8, color="white" if cmx[i, j] > cmx.max() / 2 else NAVY)
    ax.set_xlabel("Болжам"); ax.set_ylabel("Нақты"); ax.set_title("Қателіктер матрицасы\n" + title, fontsize=10)
    save(name)

# ---------- сенімділік шегі және unsafe қисығы
cc = pd.read_csv(os.path.join(ROOT, "reports", "confidence_curve.csv"))
fig, ax = plt.subplots(figsize=(6.2, 3.2))
ax.plot(cc["tau"], cc["coverage"] * 100, color=BLUE, marker="o", ms=3, label="Қамту (coverage), %")
ax.plot(cc["tau"], cc["accuracy_on_covered"] * 100, color=ORANGE, marker="o", ms=3, label="Қамтылғандағы дәлдік, %")
ax.axvline(0.55, color=RED, ls="--", lw=1); ax.text(0.56, 82, "τ = 0,55 (R13)", color=RED, fontsize=8)
ax.set_xlabel("Сенімділік шегі τ"); ax.set_ylabel("%"); ax.legend(fontsize=8, frameon=False); ax.set_title("Шекті мәнді таңдау: қамту мен дәлдік (OOF)")
save("model4_confidence_curve")
uc = pd.read_csv(os.path.join(ROOT, "reports", "unsafe_curve.csv"))
fig, ax = plt.subplots(figsize=(6.2, 3.2))
ax.plot(uc["tau"], uc["precision"] * 100, color=BLUE, marker="o", ms=3, label="Precision, %")
ax.plot(uc["tau"], uc["recall"] * 100, color=RED, marker="o", ms=3, label="Recall, %")
ax.axvline(0.25, color=GREY, ls="--", lw=1); ax.text(0.26, 82, "τ = 0,25 (R15)", color=GREY, fontsize=8)
ax.set_xlabel("«unsafe» ықтималдығының шегі"); ax.set_ylabel("%"); ax.legend(fontsize=8, frameon=False, loc="lower left"); ax.set_title("R15: «unsafe» шегі, Precision және Recall (OOF)")
save("model5_unsafe_curve")

# ---------- маңызды белгілер (таңдалған модель)
bundle = joblib.load(os.path.join(ROOT, "models", "model.joblib"))
pipe = bundle["pipeline"]
clf = pipe.named_steps["clf"]
coef = np.mean([cc_.estimator.coef_ for cc_ in clf.calibrated_classifiers_], axis=0)
from src.ml import _feature_names
fn = np.array(_feature_names(pipe))
classes = list(pipe.classes_)
fig, axs = plt.subplots(2, 4, figsize=(10.5, 4.8))
for ax, it in zip(axs.ravel(), INTENTS):
    row = coef[classes.index(it)]
    mask = np.array([n.startswith("word:") or n.startswith("cue:") for n in fn])
    idx = np.argsort(-np.where(mask, row, -9))[:7]
    ax.barh([fn[i].replace("word:", "").replace("cue:", "★ ") for i in idx][::-1], row[idx][::-1], color=RED if it == "unsafe" else GREEN)
    ax.set_title(SHORT[it], fontsize=9); ax.tick_params(axis="y", labelsize=7)
fig.suptitle("Белгілердің маңыздылығы: әр ниет үшін ең үлкен салмақты 7 белгі (сөздер; ★ = домендік белгі)", fontweight="bold", fontsize=10)
save("model6_feature_importance")
print("figures:", sorted(os.listdir(FIG)))
