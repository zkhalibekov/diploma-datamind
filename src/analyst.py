"""Талдаушы агент: SQL нәтижесінен статистикалық қорытынды шығарады (тренд, рейтинг, үлес, аномалия)."""
from typing import Any, Dict, List
import numpy as np

from .schema import METRICS


def _num(x):
    return float(x) if x is not None else float("nan")


def robust_z(values: np.ndarray) -> np.ndarray:
    """Түзетілген z-ұпай (modified z-score, Iglewicz & Hoaglin, 1993): 0,6745*(x-медиана)/MAD."""
    med = np.median(values)
    mad = np.median(np.abs(values - med))
    if mad == 0:
        return np.zeros_like(values, dtype=float)
    return 0.6745 * (values - med) / mad


def analyze(intent: str, metric: str, columns: List[str], rows: List[tuple], plan_note: str = "", two_years=None) -> Dict[str, Any]:
    out: Dict[str, Any] = {"kind": intent, "n_rows": len(rows), "warnings": []}
    if not rows:
        out["empty"] = True
        return out
    out["empty"] = False
    cols = columns

    if plan_note == "share_part":
        part, total = _num(rows[0][0]), _num(rows[0][1])
        out.update(kind="share_part", part=part, total=total, share_pct=round(100 * part / total, 2) if total else float("nan"))
        return out

    if intent == "kpi":
        out["value"] = _num(rows[0][0])
        return out

    if "year" in cols and len(cols) == 3:  # екі жылды салыстыру (өлшем бойынша)
        dim = cols[0]
        data: Dict[str, Dict[str, float]] = {}
        for d, y, v in rows:
            data.setdefault(d, {})[str(y)] = _num(v)
        ys = sorted({y for v in data.values() for y in v})
        items = []
        for d, v in data.items():
            if len(ys) == 2 and v.get(ys[0]):
                a, b = v.get(ys[0], 0.0), v.get(ys[1], 0.0)
                items.append({"name": d, "v1": a, "v2": b, "change_pct": round(100 * (b - a) / a, 1)})
        items.sort(key=lambda r: r["change_pct"], reverse=True)
        out.update(kind="year_compare_dim", years=ys, items=items, dimension=dim)
        return out
    if cols == ["year", "value"]:
        vals = [(str(r[0]), _num(r[1])) for r in rows]
        out.update(kind="year_compare", items=[{"name": a, "value": b} for a, b in vals])
        if len(vals) == 2 and vals[0][1]:
            out["change_pct"] = round(100 * (vals[1][1] - vals[0][1]) / vals[0][1], 1)
        return out

    if intent == "trend" or cols == ["month", "value"] and intent != "anomaly":
        months = [r[0] for r in rows]
        vals = np.array([_num(r[1]) for r in rows])
        out.update(kind="trend", months=months, values=vals.tolist())
        if len(vals) >= 2:
            x = np.arange(len(vals))
            slope = float(np.polyfit(x, vals, 1)[0])
            out["slope_per_month"] = slope
            out["change_pct"] = round(100 * (vals[-1] - vals[0]) / vals[0], 1) if vals[0] else None
            out["peak"] = (months[int(vals.argmax())], float(vals.max()))
            out["trough"] = (months[int(vals.argmin())], float(vals.min()))
        if len(vals) < 6:
            out["warnings"].append("R21")
        return out

    if intent == "anomaly":
        pts = []
        if cols == ["month", "value"]:
            groups = {"барлығы": [(r[0], _num(r[1])) for r in rows]}
        else:
            dim = cols[0]
            groups = {}
            for d, m, v in rows:
                groups.setdefault(d, []).append((m, _num(v)))
        # Маусымдықты жою: қосындылануға жататын метрикада әр топтың мәні сол айдағы барлық топтардың қосындысына бөлінеді
        month_tot: Dict[str, float] = {}
        if METRICS[metric]["additive"] and len(groups) > 1:
            for series in groups.values():
                for m_, v_ in series:
                    month_tot[m_] = month_tot.get(m_, 0.0) + v_
        out["seasonality_removed"] = bool(month_tot)
        for g, series in groups.items():
            if len(series) < 6:
                continue
            arr = np.array([v for _, v in series])
            base = np.array([v / month_tot[m_] if month_tot else v for m_, v in series])
            z = robust_z(base)
            med = float(np.median(arr))
            for (m, v), zi, bi in zip(series, z, base):
                if abs(zi) > 3.5:
                    pts.append({"group": g, "month": m, "value": v, "z": round(float(zi), 1),
                                "ratio_to_median": round(float(bi / np.median(base)), 2) if np.median(base) else None})
        pts.sort(key=lambda p: -abs(p["z"]))
        n_pts = max(len(s) for s in groups.values())
        out.update(kind="anomaly", anomalies=pts[:15], n_groups=len(groups), n_points=n_pts, total_anomalies=len(pts))
        if n_pts < 6:
            out["warnings"].append("R21")
        return out

    # ranking / comparison / share (өлшем бойынша)
    dim = cols[0]
    names = [str(r[0]) for r in rows]
    vals = np.array([_num(r[1]) for r in rows])
    out.update(kind=intent, dimension=dim, names=names, values=vals.tolist())
    if "share_pct" in cols:
        shares = np.array([_num(r[cols.index("share_pct")]) for r in rows])
        out["shares"] = [round(float(s), 1) for s in shares]
        out["top_share_cum"] = round(float(shares.sum()), 1)
        if intent == "share":
            out["hhi"] = int(round(float((shares ** 2).sum())))
    if len(vals) >= 2:
        out["top_ratio"] = round(float(vals[0] / vals[1]), 2) if vals[1] else None
        out["spread_ratio"] = round(float(vals.max() / vals.min()), 2) if vals.min() > 0 else None
        out["cv"] = round(float(vals.std() / vals.mean()), 2) if vals.mean() else None
    if len(vals) < 3 and intent in ("share", "comparison"):
        out["warnings"].append("R21")
    return out
