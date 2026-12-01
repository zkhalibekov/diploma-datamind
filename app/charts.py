"""Графиктер (Altair): ай сайынғы динамика, бағаналы, дөңгелек, корреляция. Визуализация агентінің сызу бөлігі."""
import altair as alt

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

