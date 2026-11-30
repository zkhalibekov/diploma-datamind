"""ER және C4 диаграммаларын бір спецификациядан жасайды: .png (Graphviz) және .drawio (draw.io XML)."""
import html
import re
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path("out"); OUT.mkdir(exist_ok=True)
FONT = "DejaVu Sans"

# ------------------------------------------------------------------ ER спецификациясы
T = {
 "roles": [("PK", "id", "INTEGER"), ("", "code", "VARCHAR(20) UQ"), ("", "name", "VARCHAR(60)")],
 "companies": [("PK", "id", "INTEGER"), ("", "name", "VARCHAR(120)"), ("", "created_at", "DATE")],
 "users": [("PK", "id", "INTEGER"), ("FK", "company_id", "INTEGER"), ("FK", "role_id", "INTEGER"), ("", "login", "VARCHAR(32) UQ"),
           ("", "password_hash", "VARCHAR(200)"), ("", "full_name", "VARCHAR(100)"), ("", "created_at", "DATE")],
 "data_sources": [("PK", "id", "INTEGER"), ("FK", "company_id", "INTEGER"), ("FK", "created_by", "INTEGER"), ("", "kind", "VARCHAR(10)"),
                  ("", "name", "VARCHAR(120)"), ("", "row_count", "INTEGER"), ("", "date_from", "DATE"), ("", "date_to", "DATE"), ("", "created_at", "DATE")],
 "dataset_columns": [("PK", "id", "INTEGER"), ("FK", "data_source_id", "INTEGER"), ("", "name", "VARCHAR(60)"), ("", "data_type", "VARCHAR(20)"), ("", "col_role", "VARCHAR(10)")],
 "intents": [("PK", "id", "INTEGER"), ("", "code", "VARCHAR(20) UQ"), ("", "name_kk", "VARCHAR(60)")],
 "questions": [("PK", "id", "INTEGER"), ("FK", "user_id", "INTEGER"), ("FK", "data_source_id", "INTEGER"), ("", "text", "VARCHAR(500)"),
               ("", "language", "CHAR(2)"), ("", "asked_at", "DATETIME")],
 "decisions": [("PK", "id", "INTEGER"), ("FK", "question_id", "INTEGER UQ"), ("FK", "intent_id", "INTEGER"), ("", "decision", "VARCHAR(12)"),
               ("", "confidence", "REAL"), ("", "source", "VARCHAR(10)"), ("", "generated_sql", "TEXT"), ("", "n_rows", "INTEGER"), ("", "latency_ms", "REAL")],
 "rules": [("PK", "id", "INTEGER"), ("", "code", "VARCHAR(4) UQ"), ("", "grp", "VARCHAR(10)"), ("", "action", "VARCHAR(10)"), ("", "description", "VARCHAR(300)")],
 "decision_rules": [("PK,FK", "decision_id", "INTEGER"), ("PK,FK", "rule_id", "INTEGER")],
 "feedback": [("PK", "id", "INTEGER"), ("FK", "decision_id", "INTEGER"), ("FK", "user_id", "INTEGER"), ("", "agree", "INTEGER"), ("", "comment", "VARCHAR(300)"), ("", "created_at", "DATETIME")],
 "agent_runs": [("PK", "id", "INTEGER"), ("FK", "decision_id", "INTEGER"), ("", "agent", "VARCHAR(30)"), ("", "step_no", "INTEGER"), ("", "status", "VARCHAR(10)"), ("", "duration_ms", "REAL")],
}
# (ата, бала, ата-еселік, бала-еселік, белгі)
R = [("companies", "users", "1", "N", "қызметкерлері"), ("roles", "users", "1", "N", "рөлі"), ("companies", "data_sources", "1", "N", "деректер көздері"),
     ("users", "data_sources", "1", "N", "қосқан"), ("data_sources", "dataset_columns", "1", "N", "бағандары"), ("users", "questions", "1", "N", "қояды"),
     ("data_sources", "questions", "1", "N", "бойынша"), ("questions", "decisions", "1", "1", "шешімі"), ("intents", "decisions", "1", "N", "ниеті"),
     ("decisions", "agent_runs", "1", "N", "қадамдары"), ("decisions", "feedback", "1", "N", "бағасы"), ("users", "feedback", "1", "N", "береді"),
     ("decisions", "decision_rules", "1", "N", ""), ("rules", "decision_rules", "1", "N", "")]
ROWH, HEADH, CHW = 22, 28, 7.2  # px


def er_size(name):
    cols = T[name]
    w = max(len(name) * 9 + 30, max(len(c[1]) + len(c[2]) for c in cols) * CHW + 70)
    return round(w), HEADH + ROWH * len(cols)


def er_dot():
    g = ['digraph ER {', f'graph [rankdir=LR, nodesep=0.6, ranksep=1.2, fontname="{FONT}", pad=0.3]', f'node [shape=box, fontname="{FONT}", margin=0]',
         f'edge [fontname="{FONT}", fontsize=10, color="#3b4a63", dir=both]']
    for n, cols in T.items():
        rows = "".join(f'<TR><TD ALIGN="LEFT" WIDTH="34"><FONT POINT-SIZE="9" COLOR="{"#b42318" if "FK" in k else "#1d4f91"}"><B>{k or ' '}</B></FONT></TD>'
                       f'<TD ALIGN="LEFT">{c}</TD><TD ALIGN="LEFT"><FONT COLOR="#5b6b82">{t}</FONT></TD></TR>' for k, c, t in cols)
        g.append(f'{n} [shape=plain, label=<<TABLE BORDER="1" COLOR="#1d4f91" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" BGCOLOR="white">'
                 f'<TR><TD COLSPAN="3" BGCOLOR="#1d4f91" CELLPADDING="5"><FONT COLOR="white"><B>{n}</B></FONT></TD></TR>{rows}</TABLE>>]')
    for a, b, ca, cb, lab in R:
        head = "teetee" if cb == "1" else "crowodot" if False else "crow"
        g.append(f'{a} -> {b} [arrowtail=teetee, arrowhead={head}, taillabel="{ca}", headlabel="{cb}", labeldistance=1.6, label="{lab}"]')
    g.append("}")
    return "\n".join(g)


# ------------------------------------------------------------------ C4 спецификациясы
C4 = {
 "ctx": {
  "nodes": [("analyst", "person", "Компания қызметкері", "[Person]", "Excel/CSV/SQLite деректерін жүктейді, сұрақ қояды, жауап пен график көреді"),
            ("admin", "person", "Әкімші", "[Person]", "Қолданушыларды және жүйе күйін басқарады"),
            ("dm", "system", "DataMind", "[Software System]", "Деректерді табиғи тілде талдайтын көпагентті жүйе (kk/ru/en), тек оқу режимі"),
            ("corp", "external", "Корпоративтік дерекқор", "[External System: PostgreSQL / MySQL]", "Компанияның өз ДҚ-сы (жоспарда)"),
            ("llm", "external", "LLM провайдері", "[External System: LLM API]", "SQL агентін жақсарту үшін (жоспарда)")],
  "edges": [("analyst", "dm", "Сұрақ қояды, деректі жүктейді"), ("admin", "dm", "Қолданушыны қосады, күйді қарайды"),
            ("dm", "corp", "Деректі оқиды (SQL, тек SELECT)"), ("dm", "llm", "SQL жасауға сұрау (HTTPS/JSON)")]},
 "con": {
  "nodes": [("analyst", "person", "Компания қызметкері", "[Person]", "Сұрақ қояды, дашборд көреді"),
            ("admin", "person", "Әкімші", "[Person]", "Қолданушыларды басқарады"),
            ("web", "container", "Web App", "[Container: Python, Streamlit]", "Логин, дашборд, агент-чат"),
            ("api", "container", "REST API", "[Container: Python, FastAPI]", "/predict /explain /health /stats /feedback"),
            ("eng", "container", "Decision Engine", "[Container: Python, scikit-learn]", "Ережелер R1–R22 → ML → NLU → SQL агент → SQL guard → талдау → есеп"),
            ("cdb", "db", "Company DB", "[Container: SQLite, data.db]", "Әр компанияның өз деректері (тек оқу, mode=ro)"),
            ("sdb", "db", "System DB", "[Container: SQLite, schema.sql]", "users, companies, questions, decisions, feedback, rules")],
  "edges": [("analyst", "web", "Қолданады (HTTPS)"), ("admin", "web", "Қолданады (HTTPS)"), ("web", "eng", "Сұрақ жібереді (Python call)"),
            ("web", "api", "Сыртқы клиенттерге ашық (HTTPS/JSON)"), ("api", "eng", "Python call"), ("eng", "cdb", "SQL (тек SELECT)"), ("eng", "sdb", "SQL (журнал)"), ("web", "sdb", "SQL (логин)")]},
}
COL = {"person": ("#08427B", "white"), "system": ("#1168BD", "white"), "external": ("#8a8f98", "white"), "container": ("#438DD5", "white"), "db": ("#2b6cb0", "white")}


def wrap(s, n=34):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    return lines + [cur]


def c4_dot(key):
    g = ['digraph C4 {', f'graph [rankdir=TB, nodesep=1.0, ranksep=1.3, fontname="{FONT}", pad=0.3]', f'node [fontname="{FONT}", margin=0]',
         f'edge [fontname="{FONT}", fontsize=10, color="#3b4a63", penwidth=1.4]']
    for nid, kind, title, tech, desc in C4[key]["nodes"]:
        bg, fg = COL[kind]
        body = "".join(f'<BR/><FONT POINT-SIZE="10">{html.escape(l)}</FONT>' for l in wrap(desc))
        shape = "cylinder" if kind == "db" else "box"
        style = 'style="rounded,filled,dashed"' if (kind == "external" and "жоспарда" in desc) else ('style="filled"' if kind == "db" else 'style="rounded,filled"')
        g.append(f'{nid} [shape={shape}, {style}, fillcolor="{bg}", color="{bg}", fontcolor="{fg}", label=<<B>{html.escape(title)}</B><BR/><FONT POINT-SIZE="9">{html.escape(tech)}</FONT>{body}>, width=3.2, height=1.3]')
    for a, b, lab in C4[key]["edges"]:
        g.append(f'{a} -> {b} [label="  {lab}  "]')
    g.append("}")
    return "\n".join(g)


# ------------------------------------------------------------------ drawio
def plain(dot_src):
    p = subprocess.run(["dot", "-Tplain"], input=dot_src, capture_output=True, text=True, check=True).stdout
    nodes, gh = {}, 0
    for ln in p.splitlines():
        parts = ln.split()
        if parts[0] == "graph":
            gh = float(parts[3])
        elif parts[0] == "node":
            nodes[parts[1]] = tuple(float(x) * 72 for x in parts[2:6])  # cx, cy, w, h (pt)
    return nodes, gh * 72


def mx(cells):
    return ('<mxfile host="app.diagrams.net"><diagram name="Page-1"><mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
            'pageScale="1" pageWidth="1654" pageHeight="1169" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')


def drawio_er(dot_src):
    nodes, gh = plain(dot_src)
    cells, scale = [], 1.0
    for n, cols in T.items():
        cx, cy, w, h = nodes[n]
        W, H = er_size(n)
        W, H = max(W, round(w)), HEADH + ROWH * len(cols)
        x, y = cx - W / 2, gh - cy - H / 2
        cells.append(f'<mxCell id="t_{n}" value="{n}" style="swimlane;fontStyle=1;childLayout=stackLayout;horizontal=1;startSize={HEADH};horizontalStack=0;resizeParent=1;resizeParentMax=0;'
                     f'resizeLast=0;collapsible=0;marginBottom=0;fillColor=#1d4f91;fontColor=#FFFFFF;strokeColor=#1d4f91;fontSize=13;" vertex="1" parent="1">'
                     f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{W}" height="{H}" as="geometry"/></mxCell>')
        for i, (k, c, t) in enumerate(cols):
            cells.append(f'<mxCell id="r_{n}_{i}" value="{escape((k + "  " if k else "     ") + c + " : " + t)}" style="text;strokeColor=none;fillColor=#FFFFFF;align=left;verticalAlign=middle;'
                         f'spacingLeft=6;spacingRight=4;overflow=hidden;rotatable=0;fontSize=11;fontStyle={1 if "PK" in k else 0};fontColor={"#b42318" if k == "FK" else "#14202e"};" vertex="1" parent="t_{n}">'
                         f'<mxGeometry y="{HEADH + i * ROWH}" width="{W}" height="{ROWH}" as="geometry"/></mxCell>')
    for i, (a, b, ca, cb, lab) in enumerate(R):
        end = "ERmandOne" if cb == "1" else "ERmany"
        cells.append(f'<mxCell id="e{i}" value="{escape(lab)}" style="edgeStyle=entityRelationEdgeStyle;html=1;startArrow=ERmandOne;startFill=0;endArrow={end};endFill=0;endSize=14;startSize=14;fontSize=10;strokeWidth=1.5;strokeColor=#3b4a63;" '
                     f'edge="1" parent="1" source="t_{a}" target="t_{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    return mx(cells)


def drawio_c4(key, dot_src):
    nodes, gh = plain(dot_src)
    cells = []
    for nid, kind, title, tech, desc in C4[key]["nodes"]:
        cx, cy, w, h = nodes[nid]
        bg, fg = COL[kind]
        x, y = cx - w / 2, gh - cy - h / 2
        val = escape(f"<b>{title}</b><br><font style='font-size:10px'>{tech}</font><br><font style='font-size:11px'>{desc}</font>")
        dash = "dashed=1;" if (kind == "external" and "жоспарда" in desc) else ""
        shape = "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=15;" if kind == "db" else "rounded=1;arcSize=10;"
        cells.append(f'<mxCell id="n_{nid}" value="{val}" style="{shape}whiteSpace=wrap;html=1;fillColor={bg};strokeColor={bg};fontColor={fg};{dash}fontSize=13;" vertex="1" parent="1">'
                     f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{max(w, 230):.0f}" height="{max(h, 100):.0f}" as="geometry"/></mxCell>')
    for i, (a, b, lab) in enumerate(C4[key]["edges"]):
        cells.append(f'<mxCell id="e{i}" value="{escape(lab)}" style="endArrow=block;endFill=1;html=1;rounded=0;strokeWidth=1.6;strokeColor=#3b4a63;fontSize=11;labelBackgroundColor=#FFFFFF;" '
                     f'edge="1" parent="1" source="n_{a}" target="n_{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    return mx(cells)


def png(dot_src, name, dpi=130):
    subprocess.run(["dot", "-Tpng", f"-Gdpi={dpi}", "-o", str(OUT / f"{name}.png")], input=dot_src, text=True, check=True)


if __name__ == "__main__":
    d = er_dot(); png(d, "05-er"); (OUT / "05-er.drawio").write_text(drawio_er(d), encoding="utf-8")
    for key, nm in (("ctx", "05-c4-context"), ("con", "05-c4-container")):
        d = c4_dot(key); png(d, nm); (OUT / f"{nm}.drawio").write_text(drawio_c4(key, d), encoding="utf-8")
    print(sorted(p.name for p in OUT.iterdir()))
