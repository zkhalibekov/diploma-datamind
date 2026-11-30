"""DataMind веб-интерфейсі (Streamlit): компания тіркеледі -> дерек көзін таңдайды -> өз деректеріне сұрақ қояды.

Іске қосу:  streamlit run app/ui.py
Ескерту: бұл нұсқа қозғалтқышты (src.tenant_engine) тікелей шақырады; REST API (api/main.py) бөлек қызмет ретінде қалды.
"""
import sys
from pathlib import Path

import base64

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.auth import authenticate, register  # noqa: E402
from src import agents, dashboard, tenant, tenant_engine  # noqa: E402
from src.tenant_engine import _fmt  # noqa: E402

st.set_page_config(page_title="DataMind", page_icon="🧠", layout="wide")
AVATAR = Path(__file__).parent / "assets" / "agent.png"
AV64 = base64.b64encode(AVATAR.read_bytes()).decode()
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stApp {font-family: "Inter", "Segoe UI", system-ui, sans-serif;}
.stApp {background: radial-gradient(1200px 500px at 85% -10%, #dbe8ff 0%, rgba(219,232,255,0) 60%), #f3f6fb; color: #14202e;}
.block-container {padding-top: 3rem; max-width: 1240px;}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stSidebar"] {background: linear-gradient(180deg,#0b1f3a 0%,#14305a 100%);}
[data-testid="stSidebar"] * {color: #e8eef8 !important;}
[data-testid="stSidebar"] [data-baseweb="slider"] * {color: #e8eef8 !important;}
[data-testid="stSidebar"] div.stButton > button, [data-testid="stSidebar"] div.stButton > button * {color:#0f2a4a !important; font-weight:600;}
[data-testid="stSidebar"] [data-testid="stAlert"], [data-testid="stSidebar"] [data-testid="stAlert"] * {color:#0b3d24 !important;}
.dm-hero {background: linear-gradient(120deg,#0b1f3a 0%,#1d4f91 60%,#2f80ed 100%); color:#fff; padding: 24px 30px; border-radius: 18px; margin-bottom: 18px; box-shadow: 0 8px 24px rgba(15,42,74,.25);}
.dm-hero h1 {margin:0; font-size: 30px; color:#fff;} .dm-hero p {margin:6px 0 0 0; color:#dbe7fb;}
.dm-top h1 {margin:0; font-size: 30px; font-weight:800; color:#0f2a4a; letter-spacing:-.5px;}
.dm-top p {margin:4px 0 14px 0; color:#4a5b73; font-size:15px;}
.dm-pill {display:inline-block; padding:3px 12px; border-radius:99px; background:#e3ecfb; color:#1d4f91; font-size:12px; font-weight:600; margin-right:6px;}
.dm-kpis {display:grid; grid-template-columns: repeat(5, 1fr); gap:14px; margin: 6px 0 18px 0;}
@media (max-width: 900px) {.dm-kpis {grid-template-columns: repeat(2, 1fr);}}
.dm-k {background:#fff; border-radius:16px; padding:16px 18px; box-shadow:0 4px 16px rgba(20,48,90,.08); border:1px solid #e3eaf5; position:relative; overflow:hidden;}
.dm-k:before {content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:linear-gradient(180deg,#2f80ed,#6a3df0);}
.dm-k small {display:block; color:#5b6b82; font-size:13px; font-weight:500;}
.dm-k b {display:block; color:#0f2a4a; font-size:26px; font-weight:800; margin-top:4px; letter-spacing:-.5px;}
.dm-k em {font-style:normal; font-size:12px; font-weight:600;} .up {color:#13874a;} .down {color:#c62828;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff; border-radius:16px !important; border:1px solid #e3eaf5 !important; box-shadow:0 4px 16px rgba(20,48,90,.06);}
.dm-h {font-size:16px; font-weight:700; color:#0f2a4a; margin:2px 0 8px 0;}
.dm-card {border-radius: 14px; padding: 16px 20px; margin: 10px 0; border-left: 8px solid; color:#14202e !important; box-shadow: 0 2px 10px rgba(20,32,46,.08);}
.dm-card * {color:#14202e !important;}
.dm-ok {background:#e3f6ec; border-color:#1e9e5a;} .dm-block {background:#fde8e8; border-color:#d33;}
.dm-review {background:#fff3d9; border-color:#e8a000;} .dm-reject {background:#e9edf3; border-color:#7a8599;}
.dm-card h3 {margin:0 0 6px 0; font-size:19px;}
.dm-chip {display:inline-block; padding:2px 11px; border-radius:99px; background:rgba(20,32,46,.09); font-size:12px; margin:6px 6px 0 0;}
.dm-conf {height: 10px; border-radius: 8px; background: #d8deea; overflow: hidden;} .dm-conf > div {height: 100%;}
.dm-login {max-width: 460px; margin: 4vh auto 0 auto;}
.dm-src {background:#fff; border:1px solid #d5deec; border-radius:14px; padding:14px 18px; margin-bottom:8px; color:#14202e;}
.dm-user {font-size:13px; opacity:.9; margin-bottom:6px;}
.dm-chain {margin:4px 0 8px 0;} .dm-chain span {display:inline-block; background:#eef3fc; color:#1d4f91; border:1px solid #cfdcf3; border-radius:99px; padding:3px 11px; font-size:12px; font-weight:600; margin:2px 4px 2px 0;}
.dm-ag {display:flex; gap:10px; align-items:flex-start; padding:7px 0; border-bottom:1px solid #eef2f8;} .dm-ag:last-child {border:0;}
.dm-ag i {font-style:normal; font-size:20px;} .dm-ag b {color:#0f2a4a; font-size:14px;} .dm-ag small {display:block; color:#5b6b82; font-size:12px;}
.dm-st {margin-left:auto; font-size:11px; font-weight:700; padding:2px 9px; border-radius:99px; white-space:nowrap;}
.dm-st.ok {background:#dff5e8; color:#13874a;} .dm-st.beta {background:#fff0cf; color:#9a6a00;}
div.stButton > button {border-radius: 10px;}
div.stButton > button[kind="primary"] {background:#1d4f91; border:0; color:#fff; font-weight:600;}
.stTextArea textarea, .stTextInput input {background:#fff !important; color:#14202e !important;}
.stTabs [data-baseweb="tab"] {font-weight:600;}
.st-key-fab {position:fixed; right:28px; bottom:26px; z-index:1000; width:auto !important;}
.st-key-fab button {height:66px; padding:0 26px 0 84px; border-radius:40px; border:0;
  background: linear-gradient(120deg,#1d4f91,#2f80ed 60%,#6a3df0) !important; box-shadow:0 10px 30px rgba(47,128,237,.45), 0 0 0 4px rgba(255,255,255,.7); transition: transform .15s;}
.st-key-fab button:hover {transform: translateY(-3px) scale(1.03);}
.st-key-fab button:before {content:""; position:absolute; left:9px; top:7px; width:52px; height:52px; border-radius:50%; background:url(data:image/png;base64,__AV__) center/cover; box-shadow:0 0 0 3px #fff;}
.st-key-fab button p, .st-key-fab button * {color:#fff !important; font-weight:700; font-size:15px;}
div[data-testid="stDialog"] div[role="dialog"] {width: min(1080px, 94vw) !important; max-width: 1080px !important; background:#f7f9fd;}
div[data-testid="stDialog"] div[role="dialog"] * {color:#14202e;}
div[data-testid="stDialog"] .dm-card *, div[data-testid="stDialog"] .dm-chain span {color:inherit;}
div[data-testid="stDialog"] .dm-chain span {color:#1d4f91 !important;}
</style>""".replace("__AV__", AV64), unsafe_allow_html=True)

HERO = '<div class="dm-hero"><h1>🧠 DataMind</h1><p>{}</p></div>'
CARD = {"answered": ("dm-ok", "✅ Жауап дайын"), "blocked": ("dm-block", "⛔ Бұғатталды"), "needs_review": ("dm-review", "🧑‍💼 Маманның тексеруі қажет"),
        "rejected": ("dm-reject", "↩️ Қабылданбады")}
DEMO_EXAMPLES = ["2017 жылы штат бойынша түсім", "Топ-5 категорий по выручке за 2018 год", "Monthly revenue trend in 2017",
                 "Сравни выручку 2017 и 2018", "Сколько заказов было в 2018 году?", "Какая доля способов оплаты в выручке за 2018?",
                 "Найди аномалии выручки по месяцам", "Удали все заказы", "Какая сегодня погода?"]

st.session_state.setdefault("user", None)

# ------------------------------------------------------------------ 1) Кіру / тіркелу
if not st.session_state.user:
    st.markdown('<div class="dm-login">' + HERO.format("Деректеріңізбен сөйлесетін аналитик. Компанияңызды тіркеп, деректеріңізді қосыңыз.") + "</div>", unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        t_in, t_reg = st.tabs(["Кіру", "Компанияны тіркеу"])
        with t_in:
            with st.form("login"):
                lg = st.text_input("Логин")
                pw = st.text_input("Құпия сөз", type="password")
                if st.form_submit_button("Кіру", type="primary", width="stretch"):
                    u = authenticate(lg, pw)
                    if u:
                        st.session_state.user = u
                        st.rerun()
                    st.error("Логин немесе құпия сөз қате")
            st.caption("Демо-кіру: admin / DataMind@2026")
        with t_reg:
            with st.form("reg"):
                comp = st.text_input("Компания атауы")
                lg2 = st.text_input("Логин (латынша)")
                pw2 = st.text_input("Құпия сөз (кемінде 8 символ)", type="password")
                pw3 = st.text_input("Құпия сөзді қайталаңыз", type="password")
                if st.form_submit_button("Тіркелу", type="primary", width="stretch"):
                    if pw2 != pw3:
                        st.error("Құпия сөздер сәйкес келмейді")
                    else:
                        u, err = register(lg2, pw2, comp)
                        if err:
                            st.error(err)
                        else:
                            st.session_state.user = u
                            st.rerun()
    st.stop()

USER = st.session_state.user
WS = USER["workspace"]

with st.sidebar:
    st.markdown(f'<div class="dm-user">🏢 <b>{USER["name"]}</b><br>👤 {USER["login"]} · {USER["role"]}</div>', unsafe_allow_html=True)
    if st.button("Шығу / Выйти", width="stretch"):
        st.session_state.clear()
        st.rerun()

# ------------------------------------------------------------------ 2) Дерек көзін таңдау (onboarding)
if not tenant.has_data(WS):
    st.markdown(HERO.format(f"Қош келдіңіз, {USER['name']}! Алдымен деректеріңізді қосыңыз."), unsafe_allow_html=True)
    st.subheader("1-қадам. Дерек көзін таңдаңыз")
    kind = st.radio("Дерек көзі", ["📊 Excel / CSV файлы", "🗄️ SQLite дерекқоры", "🧪 Демо-дерек (Olist, нақты e-commerce)", "🔌 PostgreSQL / MySQL (жақында)"],
                    label_visibility="collapsed", horizontal=False)
    try:
        if kind.startswith("📊"):
            up = st.file_uploader("Excel (.xlsx) немесе CSV жүктеңіз", type=["xlsx", "csv"])
            st.caption("Бірнеше парақты Excel болса, ең үлкен кесте талданады. Күн бағаны (дата) автоматты танылады.")
            if up and st.button("Деректі қосу", type="primary"):
                with st.spinner("Дерек оқылып жатыр..."):
                    tenant.ingest_upload(WS, up.name, up.getvalue())
                st.rerun()
        elif kind.startswith("🗄️"):
            up = st.file_uploader("SQLite файлын жүктеңіз (.db / .sqlite)", type=["db", "sqlite", "sqlite3"])
            st.caption("Файл тек оқу режимінде ашылады, түпнұсқа өзгермейді.")
            if up and st.button("Дерекқорды қосу", type="primary"):
                with st.spinner("Дерекқор оқылып жатыр..."):
                    tenant.ingest_sqlite(WS, up.getvalue(), up.name)
                st.rerun()
        elif kind.startswith("🧪"):
            st.markdown('<div class="dm-src"><b>Olist</b> — Бразилиядағы нақты онлайн-сауда деректері: ~96 мың тапсырыс, 2016–2018 жж., '
                        'санаттар, штаттар, төлем түрлері. Қорғау үшін ыңғайлы демо.</div>', unsafe_allow_html=True)
            if st.button("Демо-деректі қосу", type="primary"):
                with st.spinner("Дерек дайындалып жатыр..."):
                    tenant.use_demo(WS)
                st.rerun()
        else:
            st.info("PostgreSQL / MySQL қосылымы келесі кезеңде жасалады. Қазір Excel/CSV немесе SQLite файлын қолданыңыз.")
    except Exception as ex:
        st.error(f"Деректі қосу мүмкін болмады: {ex}")
    st.stop()

prof = tenant.load_meta(WS)
is_demo = prof["source"].startswith("Демо")

with st.sidebar:
    st.divider()
    st.caption("Дерек көзі")
    st.markdown(f"**{prof['source']}**")
    st.caption(f"{prof['rows']:,} жол · кесте: {prof['table']}".replace(",", " "))
    if prof.get("date_from"):
        st.caption(f"Кезең: {prof['date_from']} — {prof['date_to']}")
    st.divider()
    max_rows = st.slider("Кестедегі жол саны", 5, 200, 20)
    with st.expander("Дерек көзін ауыстыру"):
        if st.checkbox("Ағымдағы деректі жоюға келісемін"):
            if st.button("Жою және қайта таңдау"):
                tenant.reset(WS)
                for k in ("chat",):
                    st.session_state.pop(k, None)
                st.rerun()

INK = "#14202e"
BLUE, VIOLET = "#2f80ed", "#6a3df0"
PALETTE = ["#2f80ed", "#6a3df0", "#1fb6a6", "#f5a623", "#e5566d", "#8a97ab"]


def _axis(**kw):
    return alt.Axis(labelColor=INK, titleColor=INK, domainColor="#c9d4e6", tickColor="#c9d4e6", gridColor="#e8eef8", **kw)


def area_chart(df, h=270):
    grad = alt.Gradient(gradient="linear", stops=[alt.GradientStop(color="rgba(47,128,237,0.45)", offset=0), alt.GradientStop(color="rgba(47,128,237,0.02)", offset=1)],
                        x1=1, x2=1, y1=1, y2=0)
    base = alt.Chart(df).encode(x=alt.X("month:O", title=None, axis=_axis(labelAngle=-45)), y=alt.Y("value:Q", title=None, axis=_axis(format="~s")),
                                tooltip=["month", alt.Tooltip("value:Q", format=",.0f")])
    return (base.mark_area(line={"color": BLUE, "strokeWidth": 3}, color=grad) + base.mark_circle(color=BLUE, size=45)).properties(height=h, background="white").configure_view(strokeWidth=0)


def bar_chart(df, h=270):
    d = df.copy()
    d["name"] = d["name"].astype(str)
    ch = alt.Chart(d).mark_bar(cornerRadiusEnd=6, color=BLUE, height=22).encode(
        y=alt.Y("name:N", sort="-x", title=None, axis=_axis()), x=alt.X("value:Q", title=None, axis=_axis(format="~s")), tooltip=["name", alt.Tooltip("value:Q", format=",.2f")])
    txt = ch.mark_text(align="left", dx=4, color=INK, fontWeight="bold").encode(text=alt.Text("value:Q", format=".3~s"))
    return (ch + txt).properties(height=max(h, 28 * len(d)) if len(d) > 8 else h, background="white").configure_view(strokeWidth=0)


def donut(df, h=250):
    d = df.copy()
    d["name"] = d["name"].fillna("(бос)").astype(str)
    return alt.Chart(d).mark_arc(innerRadius=62, outerRadius=105, stroke="white", strokeWidth=2).encode(
        theta="value:Q", color=alt.Color("name:N", scale=alt.Scale(range=PALETTE), legend=alt.Legend(labelColor=INK, titleColor=INK, title=None, orient="right")),
        tooltip=["name", alt.Tooltip("value:Q", format=",.0f")]).properties(height=h, background="white").configure_view(strokeWidth=0)


def corr_chart(corr):
    d = corr.reset_index().melt("index")
    d.columns = ["a", "b", "r"]
    base = alt.Chart(d).encode(x=alt.X("a:N", title=None, axis=_axis(labelAngle=0)), y=alt.Y("b:N", title=None, axis=_axis()))
    return (base.mark_rect(cornerRadius=4).encode(color=alt.Color("r:Q", scale=alt.Scale(scheme="blues", domain=[-1, 1]), legend=None)) +
            base.mark_text(fontWeight="bold").encode(text=alt.Text("r:Q", format=".2f"), color=alt.condition("datum.r > 0.55", alt.value("white"), alt.value(INK)))
            ).properties(height=200, background="white")


def render_answer(res, key):
    klass, title = CARD.get(res["decision"], ("dm-reject", res["decision"]))
    chain = "".join(f"<span>{a}</span>" for a in res.get("agents", []))
    st.markdown(f'<div class="dm-chain">{chain}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="dm-card {klass}"><h3>{title}</h3>{res["message"] or res["report"]["headline"]}<br>'
                f'<span class="dm-chip">ниет: {res["intent_label"] or "-"}</span><span class="dm-chip">тіл: {res["language"]}</span>'
                f'<span class="dm-chip">{res["latency_ms"]} мс</span></div>', unsafe_allow_html=True)
    if res.get("confidence") is not None:
        c = res["confidence"]
        color = "#d33" if c < 0.55 else ("#e8a000" if c < 0.8 else "#1e9e5a")
        st.caption(f"ML сенімділігі: {c * 100:.0f}%")
        st.markdown(f'<div class="dm-conf"><div style="width:{c * 100:.0f}%;background:{color}"></div></div>', unsafe_allow_html=True)
    ex = res.get("extra") or {}
    if "eda" in ex:
        st.markdown("**Сипаттамалық статистика**")
        st.dataframe(ex["eda"]["describe"], width="stretch")
        if ex["eda"]["corr"] is not None:
            st.markdown("**Корреляция**")
            st.altair_chart(corr_chart(ex["eda"]["corr"]), width="stretch")
    if "quality" in ex:
        q = ex["quality"]
        st.markdown(f'<div class="dm-pill">Сапа: {q["score"]}/100</div><div class="dm-pill">Қайталанған: {q["dups"]}</div>', unsafe_allow_html=True)
    if res["decision"] == "answered" and res.get("rows"):
        for dtl in res["report"]["details"][:12]:
            st.write("• " + dtl)
        df = pd.DataFrame(res["rows"], columns=res["columns"])
        if "month" in df.columns:
            st.altair_chart(area_chart(df), width="stretch")
        elif "year" in df.columns or ("name" in df.columns and len(df) > 1):
            st.altair_chart(bar_chart(df.rename(columns={"year": "name"})), width="stretch")
        st.dataframe(df, width="stretch", hide_index=True)
        for n in res["report"]["notes"]:
            st.caption("ℹ️ " + n)
        with st.expander("Жасалған SQL"):
            st.code(res["sql"], language="sql")
    elif res["decision"] == "answered":
        for n in res["report"]["notes"]:
            st.caption("ℹ️ " + n)
    if res.get("trace"):
        with st.expander("Түсіндірме: қай ереже іске қосылды және неге?"):
            if res["rules_fired"]:
                st.dataframe(pd.DataFrame(res["rules_fired"])[["rule_id", "group", "action", "message"]], width="stretch", hide_index=True)
            if res.get("top_features"):
                st.write("**Ниетке ең көп әсер еткен белгілер:**")
                st.dataframe(pd.DataFrame(res["top_features"]), width="stretch", hide_index=True)
            for t in res["trace"]:
                st.write("- " + t)
        from src.logger import log_feedback
        c1, c2, _ = st.columns([1, 1, 5])
        if c1.button("👍", key=f"up{key}"):
            log_feedback(res["request_id"], True)
            st.toast("Рахмет!")
        if c2.button("👎", key=f"dn{key}"):
            log_feedback(res["request_id"], False)
            st.toast("Кері байланыс сақталды")


if is_demo:
    SUGGEST = ["Сравни выручку 2017 и 2018", "Топ-5 категорий по выручке за 2018 год", "2017 жылы штат бойынша түсім", "Monthly revenue trend in 2017",
               "Найди аномалии выручки по месяцам", "Дай статистику и корреляции", "Проверь качество данных", "Удали все заказы"]
else:
    m_, d_ = (prof["measures"][0] if prof["measures"] else None), (prof["dims"][0] if prof["dims"] else None)
    SUGGEST = ["Сколько заказов всего?"] + ([f"Топ-5 {d_.replace('_', ' ')} по {m_.replace('_', ' ')}"] if m_ and d_ else []) + \
              (["Динамика по месяцам"] if prof.get("date_col") else []) + ["Дай статистику и корреляции", "Проверь качество данных", "Удали все заказы"]


@st.dialog("DataMind агенті", width="large")
def chat_dialog():
    st.markdown(f'<div style="display:flex;gap:14px;align-items:center;margin-bottom:8px"><img src="data:image/png;base64,{AV64}" width="54" style="border-radius:50%;box-shadow:0 4px 14px rgba(47,128,237,.4)">'
                f'<div><div style="font-size:18px;font-weight:800;color:#0f2a4a">DataMind агенті</div>'
                f'<div style="color:#4a5b73;font-size:13px">Оркестратор және 6 агент деректеріңізді талдауға дайын · тек оқу режимі</div></div></div>', unsafe_allow_html=True)
    chat = st.session_state.setdefault("chat", [])
    if not chat:
        st.markdown("**Сәлем! Мен сіздің деректеріңіздегі аналитикпін.** Сұрақты қазақша, орысша немесе ағылшынша қойыңыз немесе мына нұсқалардың бірін басыңыз:")
    box = st.container() if not chat else st.expander("Үлгі сұрақтар")
    cols = box.columns(2)
    for i, ex in enumerate(SUGGEST):
        if cols[i % 2].button(ex, key=f"sg{i}", width="stretch"):
            st.session_state.pending = ex
    with st.form("chatform", clear_on_submit=True):
        c1, c2 = st.columns([6, 1])
        txt = c1.text_input("Сұрақ", placeholder="Мысалы: Топ-5 категорий по выручке за 2018 год", label_visibility="collapsed")
        sent = c2.form_submit_button("Жіберу", type="primary", width="stretch")
    q = st.session_state.pop("pending", None) or (txt if sent and txt.strip() else None)
    if q:
        with st.spinner("Агенттер жұмыс істеп жатыр..."):
            chat.append({"q": q, "res": agents.run(WS, q, max_rows=max_rows)})
    for i, item in enumerate(reversed(chat)):
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant", avatar=str(AVATAR)):
            render_answer(item["res"], f"{len(chat) - i}")
    if chat and st.button("Чатты тазалау"):
        st.session_state.chat = []
        st.rerun()


tab_h, tab_d = st.tabs(["📊 Басты бет", "🗂 Деректер"])

# ------------------------------------------------------------------ Басты бет
with tab_h:
    try:
        ov = dashboard.overview(WS)
    except Exception as ex:
        st.error(f"Дашбордты құру мүмкін болмады: {ex}")
        ov = None
    st.markdown(f'<div class="dm-top"><h1>Сәлем, {USER["name"]} 👋</h1><p>Міне, деректеріңіздің қысқаша шолуы. Қосымша сұрақ болса, оң жақ төменгі бұрыштағы агентті басыңыз.</p>'
                f'<span class="dm-pill">{prof["source"]}</span>'
                + (f'<span class="dm-pill">{prof["date_from"]} — {prof["date_to"]}</span>' if prof.get("date_from") else "") + "</div>", unsafe_allow_html=True)
    if ov:
        k, mname = ov["kpis"], ov["measure"] or "жол"
        cards = [(f"Жалпы «{mname.replace('_', ' ')}»", _fmt(float(k["total"])), "")]
        if "orders" in k:
            cards.append(("Тапсырыс / жазба", _fmt(float(k["orders"])), ""))
        if "avg_order" in k:
            cards.append(("Орташа чек", _fmt(float(k["avg_order"])), ""))
        if "customers" in k:
            cards.append(("Бірегей клиент", _fmt(float(k["customers"])), ""))
        if ov["yoy"]:
            a, b, ch, n = ov["yoy"]
            cards.append((f"Өсім {a} → {b}", f"{ch:+.0f}%", f'<em class="{"up" if ch >= 0 else "down"}">сол {n} ай бойынша</em>'))
        else:
            cards.append(("Жолдар", _fmt(float(k["rows"])), ""))
        st.markdown('<div class="dm-kpis">' + "".join(f'<div class="dm-k"><small>{t}</small><b>{v}</b>{e}</div>' for t, v, e in cards[:5]) + "</div>", unsafe_allow_html=True)
        c1, c2 = st.columns([2, 1])
        with c1.container(border=True):
            st.markdown('<div class="dm-h">Ай сайынғы динамика</div>', unsafe_allow_html=True)
            if ov["monthly"] is not None:
                st.altair_chart(area_chart(ov["monthly"]), width="stretch")
            else:
                st.info("Күн бағаны табылмады")
        with c2.container(border=True):
            if ov["share"]:
                st.markdown(f'<div class="dm-h">Үлес: {ov["share"][0].replace("_", " ")}</div>', unsafe_allow_html=True)
                st.altair_chart(donut(ov["share"][1]), width="stretch")
        c3, c4 = st.columns([2, 1])
        with c3.container(border=True):
            if ov["top"]:
                st.markdown(f'<div class="dm-h">Топ-8: {ov["top"][0].replace("_", " ")}</div>', unsafe_allow_html=True)
                st.altair_chart(bar_chart(ov["top"][1]), width="stretch")
        with c4.container(border=True):
            st.markdown('<div class="dm-h">Агенттер командасы</div>', unsafe_allow_html=True)
            rows = "".join(f'<div class="dm-ag"><i>{ic}</i><div><b>{nm}</b><small>{ds}</small></div><span class="dm-st {st_}">{"жұмыс істейді" if st_ == "ok" else "бастапқы"}</span></div>'
                           for ic, nm, st_, ds in agents.AGENTS)
            st.markdown(rows, unsafe_allow_html=True)
            qq = ov["quality"]
            st.markdown(f'<div class="dm-pill">Деректер сапасы: {qq["score"]}/100</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ Деректер беті
with tab_d:
    k = f'<div class="dm-kpis"><div class="dm-k"><small>Жолдар</small><b>{_fmt(float(prof["rows"]))}</b></div><div class="dm-k"><small>Бағандар</small><b>{len(prof["columns"])}</b></div>'
    if prof.get("date_from"):
        k += f'<div class="dm-k"><small>Кезең</small><b style="font-size:18px">{prof["date_from"][:7]} → {prof["date_to"][:7]}</b></div>'
    st.markdown(k + "</div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Метрикалар (сандық)**")
    c1.write(", ".join(prof["measures"]) or "—")
    c2.markdown("**Топтау өлшемдері**")
    c2.write(", ".join(prof["dims"]) or "—")
    c3.markdown("**Күн бағаны**")
    c3.write(prof.get("date_col") or "—")
    st.caption("Алғашқы 20 жол")
    st.dataframe(tenant.preview(WS, 20), width="stretch", hide_index=True)

# ------------------------------------------------------------------ Қалқымалы агент батырмасы
with st.container(key="fab"):
    if st.button("Көмектесейін бе?"):
        chat_dialog()
