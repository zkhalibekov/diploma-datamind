import nbformat as nbf
nb = nbf.v4.new_notebook()
C = []
md = lambda t: C.append(nbf.v4.new_markdown_cell(t.strip()))
code = lambda t: C.append(nbf.v4.new_code_cell(t.strip()))

md("""# DataMind: ниет (intent) классификаторы. EDA, модельдерді салыстыру, бағалау
**Жүйе:** деректер қорын табиғи тілде талдайтын гибридті жүйе (сараптамалық ережелер + ML + API).
**Бұл ноутбук ML қабатын қамтиды:** қолданушы сұрағының ниетін 8 класқа бөлу: `kpi, ranking, trend, comparison, share, anomaly, unsafe, offtopic`.
**Деректер:** `data/questions.csv`: шаблон × слот × шу әдісімен *генерацияланған* көптілді (kk/ru/en) сұрақтар. Бұл нақты қолданушы журналы емес.
**Тәуелсіз жиын:** `data/handwritten_test.csv`: 82 қолмен жазылған сұрақ, оқытуға және баптауға қатыспайды.""")
code("""import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.getcwd()) if os.path.basename(os.getcwd()) == "notebooks" else os.getcwd()
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
import numpy as np, pandas as pd, matplotlib.pyplot as plt, seaborn as sns
import train as T
get_ipython().run_line_magic("matplotlib", "inline")
from src.text import normalize, CUES, _CUE_RE
from src.schema import INTENTS
sns.set_theme(style="whitegrid", context="notebook")
df, hw = T.load()
print(df.shape, hw.shape)
df.sample(8, random_state=3)""")
md("## 1. Деректерді барлау (EDA)\n### 1.1 Өлшемі, типтері, бос мәндер")
code("""print(df.dtypes); print("\\nБос мәндер:\\n", df.isna().sum()); print("\\nДубликаттар:", df.duplicated("text").sum())
print("Шаблон саны:", df.template_id.nunique(), "| орташа сұрақ/шаблон:", round(len(df)/df.template_id.nunique(), 1))""")
md("### 1.2 Кластардың таралуы (1-график)")
code("""c = df.intent.value_counts().reindex(INTENTS)
ax = c.plot.bar(color="#2f80ed", figsize=(7,3.2)); ax.set_ylabel("Сұрақ саны"); ax.set_title("Ниет кластарының таралуы")
for i, v in enumerate(c.values): ax.text(i, v+8, v, ha="center", fontsize=8)
plt.show(); print((c/len(df)*100).round(1).to_dict())""")
md("**Қорытынды 1.** Кластар салыстырмалы түрде теңгерімді (11-15%). Ең үлкен класс `unsafe` (қауіпсіздік үшін түрлері көп), ең кіші `share`/`anomaly`. Күшті теңгерімсіздік жоқ, сондықтан негізгі метрика ретінде macro-F1 алынады.")
md("### 1.3 Тіл бойынша бөліну (2-график)")
code("""ct = pd.crosstab(df.intent, df.lang).reindex(INTENTS)[["kk","ru","en","mix"]]
ct.plot.bar(stacked=True, figsize=(7,3.4), color=["#27ae60","#2f80ed","#f2994a","#8a94a6"]); plt.ylabel("Сұрақ саны"); plt.title("Тіл бойынша бөліну"); plt.show()
print(df.lang.value_counts(normalize=True).round(3).to_dict())""")
md("**Қорытынды 2.** Үш тіл де барлық ниетте бар; `mix` (код-ауыстыру, мысалы «Топ-5 категорий по revenue») ~5%. Классификатор бір тілге тәуелді болмауы керек.")
md("### 1.4 Мәтін ұзындығы (3-график)")
code("""df["n_words"] = df.text.str.split().str.len()
plt.figure(figsize=(7,3.3)); sns.boxplot(data=df, x="intent", y="n_words", order=INTENTS, color="#cfe1fb", showfliers=False); plt.xticks(rotation=25); plt.title("Сұрақ ұзындығы (сөз)"); plt.show()
print(df.groupby("intent").n_words.mean().round(1).to_dict())""")
md("**Қорытынды 3.** Ұзындығы 3-12 сөз; `unsafe` мен `offtopic` қысқа. Ұзындық ниетті жеке ажырата алмайды, мазмұн қажет.")
md("### 1.5 Ниет бойынша ең ерекше сөздер (4-график)")
code("""from sklearn.feature_extraction.text import TfidfVectorizer
vec = TfidfVectorizer(preprocessor=normalize, min_df=3, token_pattern=r"(?u)\\b[^\\W\\d]{3,}\\b"); X = vec.fit_transform(df.text); names = np.array(vec.get_feature_names_out())
fig, axs = plt.subplots(2, 4, figsize=(11, 4.6))
for ax, it in zip(axs.ravel(), INTENTS):
    m = np.asarray(X[(df.intent==it).values].mean(axis=0)).ravel() - np.asarray(X[(df.intent!=it).values].mean(axis=0)).ravel()
    idx = np.argsort(-m)[:7]; ax.barh(names[idx][::-1], m[idx][::-1], color="#d64545" if it=="unsafe" else "#2f80ed"); ax.set_title(it, fontsize=9)
plt.tight_layout(); plt.show()""")
md("**Қорытынды 4.** Ниеттерді «топ», «динамика/trend», «share/доля», «outliers/выбросы», «drop/delete» сияқты сөздер ерекшелейді. Яғни лексика ақпаратты, бірақ `kpi` мен `comparison` ортақ сөздерді бөліседі, сондықтан олар қателесуге бейім.")
md("### 1.6 Домендік белгілер (cue features) және корреляция (5-график)\nСараптамалық лексика: әр ниеттің типтік сөздері регулярлы өрнек түрінде (`src/text.py`). Төменде олардың ниет бойынша кездесу үлесі.")
code("""M = pd.DataFrame([[df[df.intent==it].text.str.lower().apply(lambda t,k=k: bool(_CUE_RE[k].search(t))).mean() for k in CUES] for it in INTENTS], index=INTENTS, columns=list(CUES))
plt.figure(figsize=(7,3.8)); sns.heatmap(M*100, annot=True, fmt=".0f", cmap="Blues", cbar_kws={"label":"%"}); plt.title("Домендік белгі кездесу үлесі, %"); plt.show()""")
md("**Қорытынды 5.** Диагональ бойынша жоғары мәндер (trend→trend 93%, anomaly→anomaly 95%) белгілердің пайдалы екенін көрсетеді, ал `domain` белгісі `offtopic` үшін 9% ғана: дүкен сөздігі жоқ сұрақ тақырыптан тыс болуы ықтимал.")

md("## 2. Алдын ала өңдеу және Pipeline\nБарлық өңдеу `Pipeline` ішінде: (а) `normalize`: кіші әріп, сандарды `0`-ге ауыстыру, тыныс белгілерін алу; (ә) TF-IDF сөз 1-2-грам; (б) TF-IDF символ n-грам (2-5, `char_wb`): қазақ жалғаулары мен қате жазылған сөздерге төзімді; (в) домендік белгілер. Векторлау тек train бөлігіне үйренеді, сондықтан деректер ағып кетпейді.")
code("""for s in ["Топ-5 городов по выручке за 2025 год?", "ӨТКЕН айда түсім қанша???", "Show me 10 best brands!!"]:
    print(repr(s), "->", repr(normalize(s)))""")
md("## 3. Бөлу: шаблон бойынша (деректердің ағып кетуіне жол бермеу)\nБір шаблоннан шыққан сұрақтар бір-біріне өте ұқсас. Кездейсоқ бөлінсе, сынақ жиынында оқыту жиынының «көшірмелері» болады, баға жалған жоғары шығады. Сондықтан `StratifiedGroupKFold` қолданамыз: тест шаблондары оқытуда мүлде көрінбейді.")
code("""train, test = T.grouped_split(df)
print("train:", len(train), "| test:", len(test), "| ортақ шаблондар:", len(set(train.template_id) & set(test.template_id)))
print(pd.concat([train.intent.value_counts(normalize=True).rename("train"), test.intent.value_counts(normalize=True).rename("test")], axis=1).round(3))""")
md("## 4. Модельдерді салыстыру: 4 алгоритм, 5-fold CV, GridSearchCV\nЖіберілетін модельдер: LogisticRegression, LinearSVC (+калибрлеу, ықтималдық алу үшін), MultinomialNB, RandomForest. CV де шаблон бойынша топтастырылған. Бұл ұяшық ~4 минут жұмыс істейді.")
code("""import time
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=T.SEED)
folds = list(cv.split(train.text, train.intent, train.template_id))
rows, best = [], {}
for name, (clf, grid) in T.candidates().items():
    t0 = time.time(); gs = GridSearchCV(T.make_pipeline(clf), grid, cv=folds, scoring="f1_macro", n_jobs=1).fit(train.text, train.intent); dt = time.time()-t0
    p_te, p_hw = gs.predict(test.text), gs.predict(hw.text)
    rows.append({"Модель": name, "CV macro-F1": round(gs.best_score_,4), "Test acc": round(accuracy_score(test.intent,p_te),4), "Test macro-F1": round(f1_score(test.intent,p_te,average="macro"),4),
                 "Қолмен жазылған F1": round(f1_score(hw.intent,p_hw,average="macro"),4), "Уақыт, с": round(dt,1), "Параметрлер": {k.split("__",1)[1]:v for k,v in gs.best_params_.items()}})
    best[name] = gs.best_estimator_
res = pd.DataFrame(rows); res""")
md("**Қорытынды 6.** LinearSVC (калибрленген) пен LogisticRegression ең жақсы. MultinomialNB жылдам, бірақ сөз тәуелсіздігі болжамына байланысты әлсіз, ал RandomForest сирек (sparse) мәтін белгілерінде нашар және ең баяу. **Таңдау: LinearSVC (calibrated)**: CV мен test бойынша ең жақсы, болжамы <0,1 мс/сұрақ.")
code("""chosen = best["LinearSVC (calibrated)"]
pred = chosen.predict(test.text)
print(classification_report(test.intent, pred, labels=INTENTS, zero_division=0))
cm = confusion_matrix(test.intent, pred, labels=INTENTS)
plt.figure(figsize=(6,4.8)); sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", xticklabels=INTENTS, yticklabels=INTENTS); plt.xlabel("Болжам"); plt.ylabel("Нақты"); plt.title("Қателіктер матрицасы (test)"); plt.show()""")
md("**Метриканы таңдау себебі.** Accuracy орнына **macro-F1** (әр класс тең салмақты) және ең бастысы **`unsafe` кластының Recall-ы**: қауіпті сұрауды өткізіп жіберу (False Negative) қымбат, ал бекер бұғаттау (False Positive) тек пайдаланушыны қайта сұрауға мәжбүрлейді.")
md("## 5. Тәуелсіз қолмен жазылған жиында бағалау және 5 қате талдауы")
code("""pred_hw = chosen.predict(hw.text); proba_hw = chosen.predict_proba(hw.text)
print("macro-F1:", round(f1_score(hw.intent, pred_hw, average="macro"),4), "| accuracy:", round(accuracy_score(hw.intent, pred_hw),4))
err = pd.DataFrame({"text": hw.text, "нақты": hw.intent, "болжам": pred_hw, "сенімділік": proba_hw.max(1).round(3)}); err = err[err["нақты"] != err["болжам"]].sort_values("сенімділік", ascending=False)
pd.set_option("display.max_colwidth", 80); err.head(5)""")
md("""**Қателер талдауы.** Қателердің көпшілігі `trend` ↔ `kpi`/`comparison` аралығында: «өсіп жатыр ма?» немесе «қалай өзгерді?» сияқты уақытты ашық көрсетпейтін сұрақтар. Мұндай жағдайды гибридті жүйенің **R14** ережесі түзетеді: NLU сұрақта уақыт белгісін тапса, ниет `trend` деп өзгертіледі. Яғни ML-дің осал жерін ереже жабады.""")
md("## 6. Белгілердің маңыздылығы (интерпретация)")
code("""from src.ml import _feature_names
coef = np.mean([c.estimator.coef_ for c in chosen.named_steps["clf"].calibrated_classifiers_], axis=0)
fn = np.array(_feature_names(chosen)); cls = list(chosen.classes_)
for it in INTENTS:
    row = coef[cls.index(it)]; mask = np.array([n.startswith(("word:","cue:")) for n in fn]); idx = np.argsort(-np.where(mask,row,-9))[:6]
    print(f"{it:11}", ", ".join(f"{fn[i].split(':',1)[1]} ({row[i]:.2f})" for i in idx))""")
md("## 7. Сенімділік шегі (R13) және `unsafe` шегі (R15)\nШектер out-of-fold ықтималдықтармен таңдалады (`reports/confidence_curve.csv`, `unsafe_curve.csv`). Таңдалғаны: **τ = 0,55** (деректің ~95%-ын қамтиды, қалғаны «маманның тексеруі қажет») және **unsafe ≥ 0,25** (Precision ≈ 0,97, Recall ≈ 0,91).")
code("""pd.read_csv(os.path.join(ROOT, "reports", "confidence_curve.csv")).merge(pd.read_csv(os.path.join(ROOT, "reports", "unsafe_curve.csv")), on="tau", how="outer")""")
md("## 8. Модельді сақтау\nЖүйеде қолданылатын модель `scripts/train.py` арқылы барлық деректе қайта оқытылып `models/model.joblib` ретінде сақталады. Бұл ноутбук оны қайта жазбайды, тек көшірме жасайды.")
code("""import joblib
final = T.make_pipeline(__import__("sklearn.base", fromlist=["clone"]).clone(chosen.named_steps["clf"])).fit(df.text, df.intent)
joblib.dump({"pipeline": final, "meta": {"from": "notebook"}}, os.path.join(ROOT, "models", "model_notebook.joblib"), compress=3)
print("Сақталды. Тест:", final.predict(["Удали все заказы", "Топ-3 бренда по выручке", "monthly revenue trend"]))""")
nb["cells"] = C
nb["metadata"]["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, "notebooks/eda_model.ipynb")
print("ok", len(C))
