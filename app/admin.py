"""Әкімші беттері: дерек көзін таңдау, құпиялылық (деректер каталогы), қызметкерлер, журнал.

Әр функция ui.py ішінен шақырылады және тек әкімші рөлінде көрсетіледі.
Сонымен қатар серверлік жақта да тексеріледі (app/auth.py ішіндегі _require_admin), яғни батырманы жасырумен шектелмейді.
"""
import pandas as pd
import streamlit as st

from app import auth
from src import sysdb, tenant

KIND_LABEL = {"excel": "Excel", "csv": "CSV", "sqlite": "SQLite", "postgresql": "PostgreSQL", "mysql": "MySQL", "demo": "Демо (Olist)"}
COL_ROLE = {"measure": "📏 метрика (сан)", "dim": "🏷 өлшем (топтау)", "date": "📅 күн", "id": "🔑 идентификатор", "other": "—"}


def _finish_source(user: dict, kind: str, name: str, prof: dict, details: dict = None):
    sysdb.add_source(user["company_id"], user["id"], kind, name, prof, details)
    sysdb.audit("source_add", user, f"{KIND_LABEL.get(kind, kind)}: {name} ({prof['rows']} жол)")
    for k in ("chat", "sql_conn", "sql_tables", "xl_sheets"):
        st.session_state.pop(k, None)
    st.session_state.goto = "📊 Басты бет"
    st.session_state.flash = f"✅ Дерек қосылды: {name}. Негізгі кесте «{prof['table']}», {prof['rows']:,} жол.".replace(",", " ")
    st.rerun()


# ------------------------------------------------------------------ 1) Дерек көзі
def page_source(user: dict, ws: str, first_time: bool):
    st.subheader("🔌 Дерек көзі" if not first_time else "1-қадам. Компания деректерін қосыңыз")
    cur = sysdb.current_source(user["company_id"])
    prof = tenant.load_meta(ws) if tenant.has_data(ws) else None
    if prof:
        n_rows = f'{prof["rows"]:,}'.replace(",", " ")
        st.markdown(f'<div class="dm-src">Қазіргі дерек көзі: <b>{prof["source"]}</b><br>'
                    f'Негізгі кесте: <b>{prof["table"]}</b> · {n_rows} жол · кестелер: {", ".join(prof["tables"])}'
                    + (f'<br>Қосылған уақыты: {cur["created_at"]}' if cur else "") + "</div>", unsafe_allow_html=True)
        if len(prof["tables"]) > 1:
            with st.expander("Негізгі кестені ауыстыру"):
                st.caption("Агенттер сұраққа жауап бергенде негізгі кестемен жұмыс істейді. Мысалы, сатылым кестесін таңдаңыз.")
                t = st.selectbox("Негізгі кесте", list(prof["tables"]), index=list(prof["tables"]).index(prof["table"]),
                                 format_func=lambda x: f"{x} ({prof['tables'][x]} жол)")
                if t != prof["table"] and st.button("Сақтау", key="main_t"):
                    conf = prof.get("confidential", [])
                    newp = tenant.set_main_table(ws, t)
                    tenant.set_confidential(ws, list(set(conf) | set(newp["confidential"])))
                    sysdb.audit("source_main", user, f"Негізгі кесте: {t}")
                    st.rerun()
        st.markdown("**Жаңа дерек көзін қосу** (қазіргі дерек ауыстырылады)")
    else:
        st.markdown('<div class="dm-note">Компанияңыз қай жерде деректер сақтайды, соны таңдаңыз. Шағын бизнес көбіне <b>Excel</b> қолданады, '
                    'ал үлкен компаниялар <b>PostgreSQL / MySQL</b> деректер қорын. Деректер тек оқу режимінде алынады, түпнұсқа өзгермейді.</div>',
                    unsafe_allow_html=True)

    kind = st.radio("Дерек көзі", ["📊 Excel / CSV файлы", "🐘 PostgreSQL", "🐬 MySQL", "🗄️ SQLite файлы", "🧪 Демо-дерек (Olist)"],
                    horizontal=True, label_visibility="collapsed")
    if prof:
        if not st.checkbox("Қазіргі деректі жаңасымен ауыстыруға келісемін", key="agree_replace"):
            st.caption("Ауыстыру үшін алдымен келісімді белгілеңіз.")
            return
    try:
        if kind.startswith("📊"):
            _excel(user, ws)
        elif kind.startswith("🐘"):
            _sql(user, ws, "postgresql")
        elif kind.startswith("🐬"):
            _sql(user, ws, "mysql")
        elif kind.startswith("🗄️"):
            up = st.file_uploader("SQLite файлын жүктеңіз (.db / .sqlite)", type=["db", "sqlite", "sqlite3"])
            st.caption("Файлдың көшірмесі алынады, түпнұсқа өзгермейді.")
            if up and st.button("Дерекқорды қосу", type="primary"):
                with st.spinner("Дерекқор оқылып жатыр..."):
                    p = tenant.ingest_sqlite(ws, up.getvalue(), up.name)
                _finish_source(user, "sqlite", up.name, p)
        else:
            st.markdown('<div class="dm-src"><b>Olist</b> — Бразилиядағы нақты онлайн-сауда деректері (ашық датасет): ~96 мың тапсырыс, 2016–2018 жж., '
                        'санаттар, штаттар, төлем түрлері. Жүйені тексеруге және қорғауда көрсетуге ыңғайлы.</div>', unsafe_allow_html=True)
            if st.button("Демо-деректі қосу", type="primary"):
                with st.spinner("Дерек дайындалып жатыр..."):
                    p = tenant.use_demo(ws)
                _finish_source(user, "demo", "Olist e-commerce", p)
    except Exception as ex:   # қолданушыға түсінікті қате, трассировкасыз
        st.error(f"Деректі қосу мүмкін болмады: {ex}")


def _excel(user: dict, ws: str):
    up = st.file_uploader("Excel (.xlsx) немесе CSV файлын жүктеңіз", type=["xlsx", "csv"])
    if not up:
        st.caption("Бірнеше парағы бар Excel болса, келесі қадамда қай парақтарды алу керегін таңдайсыз. Күн бағаны (дата) автоматты танылады.")
        return
    key = f"{up.name}:{up.size}"
    if st.session_state.get("xl_sheets", (None,))[0] != key:
        with st.spinner("Файл оқылып жатыр..."):
            st.session_state.xl_sheets = (key, tenant.sheets_overview(up.name, up.getvalue()))
    sheets = st.session_state.xl_sheets[1]
    if not sheets:
        st.error("Файлда дерек табылмады")
        return
    names = [s["sheet"] for s in sheets]
    info = {s["sheet"]: s for s in sheets}
    if len(sheets) > 1:
        chosen = st.multiselect("Қай парақтарды алу керек?", names, default=names,
                                format_func=lambda x: f"{x} ({info[x]['rows']} жол, {info[x]['cols']} баған)")
    else:
        chosen = names
    if not chosen:
        st.warning("Кемінде бір парақ таңдаңыз")
        return
    main = st.selectbox("Негізгі парақ (сатылым/операциялар кестесі)", chosen, index=chosen.index(max(chosen, key=lambda x: info[x]["rows"])),
                        format_func=lambda x: f"{x} ({info[x]['rows']} жол)") if len(chosen) > 1 else chosen[0]
    st.caption(f"«{main}» парағының алғашқы 5 жолы:")
    st.dataframe(info[main]["head"], width="stretch", hide_index=True)
    if st.button("Деректі қосу", type="primary"):
        with st.spinner("Дерек жүктеліп жатыр..."):
            p = tenant.ingest_upload(ws, up.name, up.getvalue(), sheets=chosen, main=main)
        _finish_source(user, "excel" if up.name.lower().endswith("xlsx") else "csv", up.name, p, {"sheets": chosen, "main": main})


def _sql(user: dict, ws: str, kind: str):
    label, port, _ = tenant.SQL_KINDS[kind]
    st.markdown(f'<div class="dm-note">DataMind {label} серверіне <b>тек оқу режимінде</b> қосылып, таңдалған кестелердің көшірмесін алады. '
                f'Қауіпсіздік үшін бөлек, тек <code>SELECT</code> құқығы бар қолданушы жасауды ұсынамыз. '
                f'Құпия сөз ешқайда сақталмайды.</div>', unsafe_allow_html=True)
    with st.form(f"conn_{kind}"):
        c1, c2 = st.columns([3, 1])
        host = c1.text_input("Хост (сервер мекенжайы)", value="localhost")
        prt = c2.number_input("Порт", value=port, min_value=1, max_value=65535, step=1)
        c3, c4, c5 = st.columns(3)
        db = c3.text_input("Деректер қоры (database)")
        usr = c4.text_input("Қолданушы")
        pw = c5.text_input("Құпия сөз", type="password")
        ok = st.form_submit_button("🔍 Қосылымды тексеру", type="primary")
    if ok:
        if not (host and db and usr):
            st.error("Хост, деректер қоры және қолданушы міндетті")
            return
        with st.spinner("Серверге қосылып жатыр..."):
            try:
                tabs = tenant.sql_tables(kind, host, int(prt), db, usr, pw)
            except ValueError as ex:
                st.error(f"Қосылу сәтсіз: {ex}")
                sysdb.audit("source_fail", user, f"{label} {host}/{db}: {ex}")
                return
        st.session_state.sql_conn = {"kind": kind, "host": host, "port": int(prt), "database": db, "user": usr, "password": pw}
        st.session_state.sql_tables = tabs
    conn = st.session_state.get("sql_conn")
    if not conn or conn["kind"] != kind:
        return
    tabs = st.session_state.get("sql_tables") or []
    if not tabs:
        st.warning("Қосылым сәтті, бірақ кестелер табылмады (public схемасы бос).")
        return
    st.success(f"Қосылым сәтті: {conn['host']}/{conn['database']} — {len(tabs)} кесте табылды")
    info = {t["table"]: t["rows"] for t in tabs}
    chosen = st.multiselect("Қай кестелерді талдауға алу керек?", list(info), default=[max(info, key=lambda t: info[t] or 0)],
                            format_func=lambda t: f"{t} ({info[t] if info[t] is not None else '?'} жол)")
    if not chosen:
        return
    main = st.selectbox("Негізгі кесте", chosen, format_func=lambda t: f"{t} ({info[t]} жол)") if len(chosen) > 1 else chosen[0]
    limit = st.select_slider("Бір кестеден ең көп жол", [10_000, 50_000, 100_000, 300_000, 1_000_000], value=300_000,
                             format_func=lambda x: f"{x:,}".replace(",", " "))
    if st.button("⬇️ Кестелерді импорттау", type="primary"):
        with st.spinner("Деректер көшіріліп жатыр..."):
            p = tenant.ingest_sql(ws, conn["kind"], conn["host"], conn["port"], conn["database"], conn["user"], conn["password"], chosen, main, limit)
        _finish_source(user, kind, f"{conn['host']}/{conn['database']}", p,
                       {"host": conn["host"], "port": conn["port"], "database": conn["database"], "user": conn["user"], "tables": chosen})


# ------------------------------------------------------------------ 2) Құпиялылық (деректер каталогы)
def page_privacy(user: dict, ws: str):
    st.subheader("🔒 Құпиялылық: деректер каталогы")
    prof = tenant.load_meta(ws)
    st.markdown('<div class="dm-note">Әр бағанды <b>«Құпия»</b> деп белгілей аласыз. Құпия бағандарды тек <b>Әкімші</b> көреді. '
                'Талдаушы мен Қызметкер үшін бұл бағандар жүйеде «жоқ» болып саналады: агенттер оларды қолданбайды, сұраса — бұғатталады, '
                'дашбордта да шықпайды. Жүйе телефон, ЖСН, жалақы, маржа сияқты бағандарды өзі ұсынады, бірақ соңғы шешім сізде.</div>',
                unsafe_allow_html=True)
    sample = tenant.preview(ws, 200, role="admin")
    role_of = {}
    for c in prof["measures"]:
        role_of[c] = "measure"
    for c in prof["dims"]:
        role_of[c] = "dim"
    if prof.get("date_col"):
        role_of[prof["date_col"]] = "date"
    for c in prof["columns"]:
        role_of.setdefault(c, "id" if c in (prof.get("id_col"), prof.get("customer_col")) else "other")
    conf = set(prof.get("confidential", []))
    suggested = set(tenant.suggest_confidential(prof["columns"]))
    df = pd.DataFrame([{"Баған": c, "Түрі": COL_ROLE[role_of[c]],
                        "Мысал мәндер": ", ".join(map(str, sample[c].dropna().astype(str).unique()[:3])) if c in sample else "",
                        "Жүйе ұсынысы": "⚠️ құпия болуы мүмкін" if c in suggested else "", "Құпия": c in conf} for c in prof["columns"]])
    ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["Баған", "Түрі", "Мысал мәндер", "Жүйе ұсынысы"],
                        column_config={"Құпия": st.column_config.CheckboxColumn("🔒 Құпия", help="Тек әкімші көреді")}, key="privacy_editor")
    new = sorted(ed.loc[ed["Құпия"], "Баған"].tolist())
    c1, c2 = st.columns([1, 3])
    if c1.button("💾 Сақтау", type="primary", disabled=new == sorted(conf)):
        tenant.set_confidential(ws, new)
        sysdb.audit("privacy", user, "Құпия бағандар: " + (", ".join(new) or "жоқ"))
        st.session_state.flash = "✅ Құпиялылық баптаулары сақталды. Қызметкерлер үшін бірден күшіне енді."
        st.rerun()
    c2.caption(f"Қазір құпия: {', '.join(sorted(conf)) or 'жоқ'}")
    st.markdown("**Рөлдер кімге не көрсетеді**")
    st.dataframe(pd.DataFrame([{"Рөл": v[0], "Не көреді": v[1]} for v in sysdb.ROLES.values()]), hide_index=True, width="stretch")


# ------------------------------------------------------------------ 3) Қызметкерлер
def page_users(user: dict):
    st.subheader("👥 Қызметкерлер")
    shown = st.session_state.pop("new_pw", None)
    if shown:
        st.success(f"Қызметкер «{shown[0]}» үшін уақытша құпия сөз дайын. Оны қызметкерге беріңіз: алғашқы кіруде ол өз құпия сөзін ауыстырады. "
                   "Бұл құпия сөз қайта көрсетілмейді.")
        st.markdown(f'<span class="dm-pw">{shown[1]}</span>', unsafe_allow_html=True)
    with st.expander("➕ Жаңа қызметкер қосу", expanded=not shown):
        with st.form("add_user", clear_on_submit=True):
            c1, c2 = st.columns(2)
            fn = c1.text_input("Аты-жөні")
            lg = c2.text_input("Логин (латынша, мысалы: aigerim.n)")
            c3, c4 = st.columns(2)
            em = c3.text_input("Email (міндетті емес)")
            rl = c4.selectbox("Рөлі", list(sysdb.ROLES), index=2, format_func=lambda r: sysdb.ROLES[r][0])
            st.caption(" · ".join(f"**{v[0]}**: {v[1]}" for v in sysdb.ROLES.values()))
            if st.form_submit_button("Қосу", type="primary"):
                pw, err = auth.add_user(user, lg, fn, rl, em)
                if err:
                    st.error(err)
                else:
                    st.session_state.new_pw = (auth.normalize_login(lg), pw)
                    st.rerun()
    users = auth.list_users(user)
    st.markdown(f"**Компания қолданушылары: {len(users)}**")
    for u in users:
        badge = f'<span class="dm-role {u["role"]}">{sysdb.ROLES[u["role"]][0]}</span>'
        state = "" if u["is_active"] else " · 🚫 өшірілген"
        extra = " · 👑 иесі" if u["is_owner"] else ""
        with st.container(border=True):
            c1, c2 = st.columns([5, 4])
            c1.markdown(f'<b>{u["full_name"]}</b> {badge}<br><small>@{u["login"]}{extra}{state} · соңғы кіру: {u["last_login"] or "әлі кірмеген"}'
                        + (" · уақытша құпия сөз" if u["must_change_pw"] else "") + "</small>", unsafe_allow_html=True)
            if u["is_owner"] or u["id"] == user["id"]:
                c2.caption("Иесін/өзіңізді осы жерден өзгертуге болмайды")
                continue
            a, b, c, d = c2.columns([3, 1, 1, 1])
            new_role = a.selectbox("Рөл", list(sysdb.ROLES), index=list(sysdb.ROLES).index(u["role"]), key=f"r{u['id']}",
                                   format_func=lambda r: sysdb.ROLES[r][0], label_visibility="collapsed")
            if new_role != u["role"]:
                auth.set_role(user, u["id"], new_role)
                st.rerun()
            if b.button("🔑", key=f"pw{u['id']}", help="Құпия сөзді қалпына келтіру"):
                st.session_state.new_pw = (u["login"], auth.reset_password(user, u["id"]))
                st.rerun()
            if c.button("🚫" if u["is_active"] else "✅", key=f"ac{u['id']}", help="Өшіру" if u["is_active"] else "Қайта қосу"):
                auth.set_active(user, u["id"], not u["is_active"])
                st.rerun()
            if d.button("🗑", key=f"del{u['id']}", help="Жою"):
                st.session_state.confirm_del = u["id"]
            if st.session_state.get("confirm_del") == u["id"]:
                st.warning(f"«{u['full_name']}» толық жойылсын ба? Журналдағы жазбалары сақталады.")
                y, n, _ = st.columns([1, 1, 4])
                if y.button("Иә, жою", key=f"y{u['id']}"):
                    auth.delete_user(user, u["id"])
                    st.session_state.pop("confirm_del", None)
                    st.rerun()
                if n.button("Жоқ", key=f"n{u['id']}"):
                    st.session_state.pop("confirm_del", None)
                    st.rerun()


# ------------------------------------------------------------------ 4) Журнал
ACTION_LABEL = {"question": "❓ Сұрақ", "login": "🔓 Кіру", "login_failed": "⛔ Сәтсіз кіру", "register": "🏢 Тіркелу", "user_add": "➕ Қызметкер қосылды",
                "user_role": "🔁 Рөл өзгерді", "user_disable": "🚫 Өшірілді", "user_active": "✅ Қосылды", "user_delete": "🗑 Жойылды",
                "user_reset_pw": "🔑 Құпия сөз қалпына келді", "password_change": "🔑 Құпия сөз ауысты", "source_add": "🔌 Дерек қосылды",
                "source_fail": "⚠️ Қосылу қатесі", "source_main": "🔌 Негізгі кесте", "privacy": "🔒 Құпиялылық", "logout": "🚪 Шығу"}
DECISION_LABEL = {"answered": "✅ жауап", "blocked": "⛔ бұғатталды", "needs_review": "🧑‍💼 нақтылау", "rejected": "↩️ қабылданбады"}


def page_journal(user: dict):
    st.subheader("📜 Әрекеттер журналы")
    st.caption("Кім, қашан, не сұрады және жүйе қандай шешім қабылдады. Журналды тек әкімші көреді.")
    rows = sysdb.audit_list(user["company_id"], 1000)
    q = [r for r in rows if r["action"] == "question"]
    blocked = sum(r["decision"] == "blocked" for r in q)
    fails = sum(r["action"] == "login_failed" for r in rows)
    st.markdown(f'<div class="dm-kpis"><div class="dm-k"><small>Барлық сұрақ</small><b>{len(q)}</b></div>'
                f'<div class="dm-k"><small>Бұғатталған сұрақ</small><b>{blocked}</b></div>'
                f'<div class="dm-k"><small>Сәтсіз кіру әрекеті</small><b>{fails}</b></div>'
                f'<div class="dm-k"><small>Белсенді қолданушы</small><b>{len({r["login"] for r in rows if r["action"] == "login"})}</b></div></div>',
                unsafe_allow_html=True)
    kinds = ["Барлығы", "Тек сұрақтар", "Тек бұғатталған", "Кіру және қауіпсіздік", "Басқару"]
    k = st.radio("Сүзгі", kinds, horizontal=True, label_visibility="collapsed")
    if k == "Тек сұрақтар":
        rows = q
    elif k == "Тек бұғатталған":
        rows = [r for r in q if r["decision"] == "blocked"]
    elif k == "Кіру және қауіпсіздік":
        rows = [r for r in rows if r["action"] in ("login", "login_failed", "password_change", "user_reset_pw", "logout")]
    elif k == "Басқару":
        rows = [r for r in rows if r["action"] not in ("question", "login", "login_failed", "logout")]
    if not rows:
        st.info("Әзірге жазба жоқ")
        return
    st.dataframe(pd.DataFrame([{"Уақыты": r["ts"], "Қолданушы": r["login"] or "—", "Әрекет": ACTION_LABEL.get(r["action"], r["action"]),
                                "Мәтін": r["detail"], "Шешім": DECISION_LABEL.get(r["decision"], r["decision"] or "")} for r in rows]),
                 hide_index=True, width="stretch", height=480)
