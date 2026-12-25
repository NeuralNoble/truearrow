"""Measure a placed board: overlaps, spills, crossings. Plain geometry, no opinion."""
from __future__ import annotations

from .fonts import width
from .layout import B, C, L, PHONE, T

HARD = ("blocks_overlap", "text_spills", "arrow_through_block", "label_on_block", "labels_overlap", "arrows_share_line", "off_canvas")


def _hit(a, b, gap=0.0):
    return a[0] < b[0] + b[2] - gap and b[0] < a[0] + a[2] - gap and a[1] < b[1] + b[3] - gap and b[1] < a[1] + a[3] - gap


def _seg_box(p, q, b, gap=1.0):
    x1, x2, y1, y2 = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
    return x1 < b[0] + b[2] - gap and x2 > b[0] + gap and y1 < b[1] + b[3] - gap and y2 > b[1] + gap


def _segs(e):
    return list(zip(e["pts"], e["pts"][1:]))


def measure(p, across=False):
    """`across`: the flow runs left to right, so height is what must stay small."""
    out = {k: [] for k in HARD}
    ns, es = list(p["nodes"].values()), p["edges"]
    boxes = {n["id"]: (n["x"], n["y"], n["w"], n["h"]) for n in ns}
    for i, a in enumerate(ns):
        x, y, w, h = boxes[a["id"]]
        if x < 0 or y < 0 or x + w > p["w"] + 1 or y + h > p["h"] + 1:
            out["off_canvas"].append(a["id"])
        portal = a["kind"] in ("portal", "end")
        need = a.get("top", 0) + sum(len(a[k]) * v for k, v in (("title", 15 if portal else 18), ("text", 16), ("code", 13)))
        if need > a["h"]:
            out["text_spills"].append(f"{a['id']}: {need} high in a block of {a['h']}")
        size = {"title": L if portal else T, "text": B, "code": C}
        for part, lines in (("title", a["title"]), ("text", a["text"]), ("code", a["code"])):
            for l in lines:
                if width(l, size[part], 600 if part == "title" else 400) > a["inner"] + 0.5:
                    out["text_spills"].append(f"{a['id']}: {l}")
        for b in ns[i + 1:]:
            if _hit(boxes[a["id"]], boxes[b["id"]]):
                out["blocks_overlap"].append(f"{a['id']} / {b['id']}")
    labels = [(e, e["box"]) for e in es if e["box"]]
    for e in es:
        for p1, p2 in _segs(e):
            for n in ns:
                if n["id"] not in (e["s"], e["t"]) and _seg_box(p1, p2, boxes[n["id"]]):
                    out["arrow_through_block"].append(f"{e['s']}->{e['t']} through {n['id']}")
    for i, (e, b) in enumerate(labels):
        for n in ns:
            if _hit(b, boxes[n["id"]], 1):
                out["label_on_block"].append(f"{' '.join(e['label'])} on {n['id']}")
        for f, c in labels[i + 1:]:
            if _hit(b, c, 1):
                out["labels_overlap"].append(f"{' '.join(e['label'])} / {' '.join(f['label'])}")
    for n in ns:  # the step number sits on the block's top left corner
        if n.get("no"):
            badge = (n["x"] - 7, n["y"] - 7, 18, 18)
            for e in es:
                if any(_seg_box(p1, p2, badge) for p1, p2 in _segs(e)):
                    out["arrow_through_block"].append(f"{e['s']}->{e['t']} through the number of {n['id']}")
                if e["box"] and _hit(e["box"], badge, 1):
                    out["label_on_block"].append(f"{' '.join(e['label'])} on the number of {n['id']}")
    crossings, struck, bends = [], [], 0
    for i, e in enumerate(es):
        bends += max(0, len(e["pts"]) - 2)
        for f in es[i + 1:]:
            for a, b in _segs(e):
                for c, d in _segs(f):
                    r = _cross(a, b, c, d)
                    if r == "cross":
                        crossings.append(f"{e['s']}->{e['t']} x {f['s']}->{f['t']}")
                    elif r == "share":
                        out["arrows_share_line"].append(f"{e['s']}->{e['t']} & {f['s']}->{f['t']}")
        for f, b in labels:
            if f is not e and any(_seg_box(x, y, b) for x, y in _segs(e)):
                struck.append(f"{e['s']}->{e['t']} over '{' '.join(f['label'])}'")
    hard = sum(len(set(out[k])) for k in HARD)
    wide = max(0, (p["h"] if across else p["w"]) - PHONE)
    mine = [n for n in ns if n["kind"] not in ("portal", "end")]
    way, k = ("x", 0) if across else ("y", 1)
    low_start = bool(mine) and mine[0][way] > min(n[way] for n in mine) + 1  # the first block listed should come first
    uphill = sum(e.get("main", False) and e["pts"][-1][k] < e["pts"][0][k] for e in es)
    cost = hard * 1000 + len(struck) * 60 + len(crossings) * 40 + wide * 0.8 + bends * 2 + p["w" if across else "h"] * 0.03 + low_start * 70 + uphill * 30
    rows = [[b["title"] for b in ns if b["y"] < a["y"] + a["h"] / 2 < b["y"] + b["h"]] for a in ns]
    row = " | ".join(" ".join(t) for t in max(rows, key=len, default=[]))
    return {**{k: sorted(set(v)) for k, v in out.items()}, "hard": hard, "row": row, "crossings": crossings, "label_struck": sorted(set(struck)),
            "bends": bends, "w": round(p["w"]), "h": round(p["h"]), "too_wide": wide > 0, "blocks": len(ns), "cost": round(cost, 1)}


def _cross(a, b, c, d):
    """Two straight horizontal/vertical pieces: crossing, sharing a stretch, or neither."""
    av, cv = abs(a[0] - b[0]) < 0.5, abs(c[0] - d[0]) < 0.5
    if av != cv:
        (v1, v2), (h1, h2) = ((a, b), (c, d)) if av else ((c, d), (a, b))
        ok = min(h1[0], h2[0]) + 1 < v1[0] < max(h1[0], h2[0]) - 1 and min(v1[1], v2[1]) + 1 < h1[1] < max(v1[1], v2[1]) - 1
        return "cross" if ok else None
    k, m = (0, 1) if av else (1, 0)
    if abs(a[k] - c[k]) < 2 and min(max(a[m], b[m]), max(c[m], d[m])) - max(min(a[m], b[m]), min(c[m], d[m])) > 3:
        return "share"
    return None
