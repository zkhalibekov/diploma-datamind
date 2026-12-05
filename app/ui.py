"""DataMind веб-интерфейсі (Streamlit).

Жұмыс ағыны:
  1) Кіру немесе компанияны тіркеу (компания + оның әкімшісі)
  2) Әкімші дерек көзін таңдайды: Excel/CSV, PostgreSQL, MySQL, SQLite немесе демо
  3) Әкімші қызметкерлерді қосады және құпия бағандарды белгілейді
  4) Кез келген қызметкер өз рөліне рұқсат етілген деректер бойынша агентке сұрақ қояды

Іске қосу:  streamlit run app/ui.py   (немесе VS Code-та start.py -> ▶)
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import admin, auth, intel  # noqa: E402
from app.charts import area_chart, bar_chart, corr_chart, donut  # noqa: E402
from app.style import AV64, AVATAR, CSS  # noqa: E402
from src import agents, dashboard, sysdb, tenant  # noqa: E402
from src.tenant_engine import _fmt  # noqa: E402

st.set_page_config(page_title="DataMind", page_icon="🧠", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

HERO = '<div class="dm-hero"><h1>🧠 DataMind</h1><p>{}</p></div>'
CARD = {"answered": ("dm-ok", "✅ Жауап дайын"), "blocked": ("dm-block", "⛔ Бұғатталды"), "needs_review": ("dm-review", "🧑‍💼 Сұрақты нақтылау қажет"),
        "rejected": ("dm-reject", "↩️ Қабылданбады")}


def role_badge(role: str) -> str:
    return f'<span class="dm-role {role}">{sysdb.ROLES[role][0]}</span>'


def flash():
    msg = st.session_state.pop("flash", None)
    if msg:
        st.success(msg)


def logout():
    if st.session_state.get("user"):
        sysdb.audit("logout", st.session_state.user)
    st.session_state.clear()
    st.rerun()


# ================================================================== 1) Кіру / тіркелу
def auth_screen():
    st.markdown('<div class="dm-login">' + HERO.format("Компанияңыздың деректерімен сөйлесетін AI-аналитик. Кіріңіз немесе компанияңызды тіркеңіз.")
                + "</div>", unsafe_allow_html=True)
    if st.session_state.get("auth_msg"):
        st.warning(st.session_state.pop("auth_msg"))
    _, mid, _ = st.columns([1, 1.5, 1])
    with mid:
        t_in, t_reg = st.tabs(["🔓 Кіру", "🏢 Компанияны тіркеу"])
        with t_in:
            with st.form("login"):
                lg = st.text_input("Логин")
                pw = st.text_input("Құпия сөз", type="password")
                if st.form_submit_button("Кіру", type="primary", width="stretch"):
                    u, err = auth.login_attempt(lg, pw)
                    if u:
                        st.session_state.user = u
                        st.rerun()
                    st.error(err)
            st.caption("Демо-кіру: admin / DataMind@2026 (Demo Retail компаниясының әкімшісі)")
        with t_reg:
            st.caption("Компанияны тіркеген адам оның **әкімшісі** болады: деректерді қосады, қызметкерлерді шақырады, құпия деректерді белгілейді.")
            with st.form("reg"):
                comp = st.text_input("Компания атауы", placeholder="мысалы: Алатау Сауда ЖШС")
                fn = st.text_input("Аты-жөніңіз", placeholder="мысалы: Сәрсенов Ерлан")
                c1, c2 = st.columns(2)
                lg2 = c1.text_input("Логин (латынша)", placeholder="erlan.s", help="Бос орын мен бас әріп болса, жүйе өзі түзетеді: «Erlan Sarsenov» -> erlan.sarsenov")
                em = c2.text_input("Email (міндетті емес)")
                pw2 = st.text_input("Құпия сөз", type="password", help="Кемінде 8 символ, ішінде әріп те, сан да болсын")
                pw3 = st.text_input("Құпия сөзді қайталаңыз", type="password")
                agree = st.checkbox("Компания деректерін DataMind жүйесінде өңдеуге келісемін (ҚР «Дербес деректер және оларды қорғау туралы» Заңы)")
                if st.form_submit_button("Тіркелу", type="primary", width="stretch"):
                    if not agree:
                        st.error("Тіркелу үшін деректерді өңдеуге келісім беріңіз")
                    elif pw2 != pw3:
                        st.error("Құпия сөздер сәйкес келмейді")
                    else:
                        u, err = auth.register_company(comp, fn, lg2, pw2, em)
                        if err:
                            st.error(err)
                        else:
                            st.session_state.user = u
                            st.session_state.flash = (f"🎉 «{u['company']}» компаниясы тіркелді. Сіздің логиніңіз: **{u['login']}** "
                                                      f"(келесі жолы осы логинмен кіресіз). Енді деректеріңізді қосыңыз.")
                            st.rerun()
    st.stop()


def change_password_form(user: dict, first: bool):
    if first:
        st.markdown(HERO.format(f"Қош келдіңіз, {user['full_name']}! Сізге әкімші уақытша құпия сөз берді."), unsafe_allow_html=True)
        st.info("Қауіпсіздік үшін алдымен өз құпия сөзіңізді ойлап табыңыз. Оны тек сіз білесіз, әкімші де білмейді.")
    with st.form("chpw", clear_on_submit=True):
        old = st.text_input("Ағымдағы (уақытша) құпия сөз" if first else "Ағымдағы құпия сөз", type="password")
        new = st.text_input("Жаңа құпия сөз", type="password", help="Кемінде 8 символ, әріп және сан")
        new2 = st.text_input("Жаңа құпия сөзді қайталаңыз", type="password")
        if st.form_submit_button("Құпия сөзді ауыстыру", type="primary"):
            if new != new2:
                st.error("Жаңа құпия сөздер сәйкес келмейді")
            else:
                err = auth.change_password(user, old, new)
                if err:
                    st.error(err)
                else:
                    st.session_state.flash = "✅ Құпия сөз ауыстырылды"
                    st.rerun()


if not st.session_state.get("user"):
    auth_screen()

# Әр жүктелген сайын қолданушы ДҚ-дан жаңартылады: әкімші рөлді өзгертсе/өшірсе, бірден күшіне енеді
USER = auth.refresh(st.session_state.user)
if USER is None:
    st.session_state.clear()
    st.session_state.auth_msg = "Аккаунтыңыз өшірілген немесе жойылған. Компания әкімшісіне хабарласыңыз."
    st.rerun()
st.session_state.user = USER
ROLE, WS = USER["role"], USER["workspace"]

with st.sidebar:
    st.markdown(f'<div class="dm-user">🏢 <b>{USER["company"]}</b><br>👤 {USER["full_name"]} {role_badge(ROLE)}<br>'
                f'<small>@{USER["login"]}</small></div>', unsafe_allow_html=True)
    if st.button("🚪 Шығу", width="stretch"):
        logout()

if USER["must_change_pw"]:
    change_password_form(USER, first=True)
    st.stop()

HAS_DATA = tenant.has_data(WS)
PAGES = (["📊 Басты бет", "🗂 Деректер"] if HAS_DATA else [])
if HAS_DATA and ROLE in ("admin", "analyst"):
    PAGES += ["🧠 Интеллект жүйесі"]
if ROLE == "admin":
    PAGES += ["🔌 Дерек көзі", "🔒 Құпиялылық", "👥 Қызметкерлер", "📜 Журнал"] if HAS_DATA else ["🔌 Дерек көзі", "👥 Қызметкерлер", "📜 Журнал"]
PAGES += ["👤 Профиль"]

goto = st.session_state.pop("goto", None)            # мысалы, дерек қосылғаннан кейін басты бетке өту
if goto in PAGES:
    st.session_state.page = goto
elif st.session_state.get("page") not in PAGES:
    st.session_state.pop("page", None)
with st.sidebar:
    st.divider()
    page = st.radio("Бөлім", PAGES, label_visibility="collapsed", key="page")

flash()

# ================================================================== 2) Деректер әлі жоқ
if not HAS_DATA and page not in ("👥 Қызметкерлер", "📜 Журнал", "👤 Профиль"):
    if ROLE == "admin":
        st.markdown(HERO.format(f"Қош келдіңіз, {USER['full_name']}! «{USER['company']}» компаниясының деректерін қосайық."), unsafe_allow_html=True)
        admin.page_source(USER, WS, first_time=True)
    else:
        st.markdown(HERO.format(f"Қош келдіңіз, {USER['full_name']}!"), unsafe_allow_html=True)
        st.info("Компания әкімшісі әлі деректерді қоспаған. Деректер қосылғаннан кейін осы жерде дашборд пен агент пайда болады.")
    st.stop()

if page == "👥 Қызметкерлер":
    admin.page_users(USER)
    st.stop()
if page == "📜 Журнал":
    admin.page_journal(USER)
    st.stop()
if page == "👤 Профиль":
    st.subheader("👤 Профиль")
    st.markdown(f'<div class="dm-src"><b>{USER["full_name"]}</b> {role_badge(ROLE)}<br>Логин: @{USER["login"]}<br>Компания: {USER["company"]}'
                + (f'<br>Email: {USER["email"]}' if USER.get("email") else "") + f'<br><small>{sysdb.ROLES[ROLE][1]}</small></div>', unsafe_allow_html=True)
    st.markdown("**Құпия сөзді ауыстыру**")
    change_password_form(USER, first=False)
    st.stop()
if page == "🔌 Дерек көзі":
    admin.page_source(USER, WS, first_time=False)
    st.stop()
if page == "🔒 Құпиялылық":
    admin.page_privacy(USER, WS)
    st.stop()
if page == "🧠 Интеллект жүйесі":
    intel.page_intel(USER, WS, ROLE)
    st.stop()

# ================================================================== 3) Деректер бар: дашборд, деректер, агент
FULL = tenant.load_meta(WS)
prof = tenant.view_profile(FULL, ROLE)
is_demo = FULL["source"].startswith("Демо")
n_secret = len(FULL.get("confidential", []))

with st.sidebar:
    st.divider()
    st.caption("Дерек көзі")
    st.markdown(f"**{FULL['source']}**")
    st.caption(f"{FULL['rows']:,} жол · кесте: {FULL['table']}".replace(",", " "))
    if prof.get("date_from"):
        st.caption(f"Кезең: {prof['date_from']} — {prof['date_to']}")
    if ROLE != "admin" and n_secret:
        st.caption(f"🔒 {n_secret} баған сізге жабық (құпия)")
    max_rows = st.slider("Кестедегі жол саны", 5, 200, 20)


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
if ROLE != "admin" and FULL.get("confidential"):
    SUGGEST.append(f"Покажи {FULL['confidential'][0].replace('_', ' ')}")   # құпия деректі сұрап көру: бұғатталуы керек


@st.dialog("DataMind агенті", width="large")
def chat_dialog():
    st.markdown(f'<div style="display:flex;gap:14px;align-items:center;margin-bottom:8px"><img src="data:image/png;base64,{AV64}" width="54" style="border-radius:50%;box-shadow:0 4px 14px rgba(47,128,237,.4)">'
                f'<div><div style="font-size:18px;font-weight:800;color:#0f2a4a">DataMind агенті</div>'
                f'<div style="color:#4a5b73;font-size:13px">Оркестратор және 6 агент · тек оқу режимі · сіздің рөліңіз: {sysdb.ROLES[ROLE][0]}</div></div></div>',
                unsafe_allow_html=True)
    chat = st.session_state.setdefault("chat", [])
    if not chat:
        st.markdown("**Сәлем! Мен сіздің компанияңыздың деректеріндегі аналитикпін.** Сұрақты қазақша, орысша немесе ағылшынша қойыңыз немесе мына нұсқалардың бірін басыңыз:")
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
            res = agents.run(WS, q, max_rows=max_rows, role=ROLE)
        sysdb.audit("question", USER, q, decision=res["decision"])
        chat.append({"q": q, "res": res})
    for i, item in enumerate(reversed(chat)):
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant", avatar=str(AVATAR)):
            render_answer(item["res"], f"{len(chat) - i}")
    if chat and st.button("Чатты тазалау"):
        st.session_state.chat = []
        st.rerun()


# ------------------------------------------------------------------ Басты бет
if page == "📊 Басты бет":
    try:
        ov = dashboard.overview(WS, ROLE)
    except Exception as ex:
        st.error(f"Дашбордты құру мүмкін болмады: {ex}")
        ov = None
    st.markdown(f'<div class="dm-top"><h1>Сәлем, {USER["full_name"]} 👋</h1>'
                f'<p>«{USER["company"]}» деректерінің қысқаша шолуы. Қосымша сұрақ болса, оң жақ төменгі бұрыштағы агентті басыңыз.</p>'
                f'<span class="dm-pill">{FULL["source"]}</span>'
                + (f'<span class="dm-pill">{prof["date_from"]} — {prof["date_to"]}</span>' if prof.get("date_from") else "") + "</div>", unsafe_allow_html=True)
    if ROLE != "admin" and n_secret:
        st.markdown(f'<div class="dm-secret">🔒 Компанияда {n_secret} баған құпия деп белгіленген. Сіздің рөліңізде ({sysdb.ROLES[ROLE][0]}) '
                    f'олар дашбордта да, агент жауаптарында да көрсетілмейді.</div>', unsafe_allow_html=True)
    if ov:
        k, mname = ov["kpis"], ov["measure"] or "жол"
        cards = [(f"Жалпы «{mname.replace('_', ' ')}»", _fmt(float(k["total"] or 0)), "")]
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
        st.markdown('<div class="dm-kpis">' + "".join(f'<div class="dm-k"><small>{t}</small><b>{v}</b>{e}</div>' for t, v, e in cards[:5]) + "</div>",
                    unsafe_allow_html=True)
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
            st.markdown(f'<div class="dm-pill">Деректер сапасы: {ov["quality"]["score"]}/100</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ Деректер беті
elif page == "🗂 Деректер":
    k = f'<div class="dm-kpis"><div class="dm-k"><small>Жолдар</small><b>{_fmt(float(FULL["rows"]))}</b></div><div class="dm-k"><small>Сізге ашық бағандар</small><b>{len(prof["columns"])}</b></div>'
    if prof.get("date_from"):
        k += f'<div class="dm-k"><small>Кезең</small><b style="font-size:18px">{prof["date_from"][:7]} → {prof["date_to"][:7]}</b></div>'
    if n_secret:
        k += f'<div class="dm-k"><small>Құпия бағандар</small><b>🔒 {n_secret}</b></div>'
    st.markdown(k + "</div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Метрикалар (сандық)**")
    c1.write(", ".join(prof["measures"]) or "—")
    c2.markdown("**Топтау өлшемдері**")
    c2.write(", ".join(prof["dims"]) or "—")
    c3.markdown("**Күн бағаны**")
    c3.write(prof.get("date_col") or "—")
    if ROLE == "employee":
        st.markdown('<div class="dm-note">Қызметкер рөлінде жеке жолдар (шикі кесте) көрсетілмейді, тек жиынтық сандар қолжетімді. '
                    'Сұрақты агентке қойыңыз: ол сізге рұқсат етілген деректер бойынша есептеп береді.</div>', unsafe_allow_html=True)
    else:
        st.caption("Алғашқы 20 жол" + (" (🔒 белгісі бар бағандар — құпия, оларды тек әкімші көреді)" if ROLE == "admin" and n_secret else ""))
        df = tenant.preview(WS, 20, role=ROLE)
        if ROLE == "admin":
            df = df.rename(columns={c: f"🔒 {c}" for c in FULL.get("confidential", [])})
        st.dataframe(df, width="stretch", hide_index=True)

# ------------------------------------------------------------------ Қалқымалы агент батырмасы
with st.container(key="fab"):
    if st.button("Көмектесейін бе?"):
        chat_dialog()
