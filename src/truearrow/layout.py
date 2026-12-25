"""Place a board. The author never gives coordinates; ELK computes them.

Several settings are tried for each board and the one that measures best wins.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .fonts import NODE, width, wrap

W, PAD = 196, 12
T, B, C, L = 14, 12, 10, 11      # title, body, code and label sizes
PHONE = 560                      # board width at which text stays readable on a phone


def short_code(block, inner):
    ref = (block.get("code") or [""])[0]
    f, _, q = ref.partition(":")
    name = ".".join(q.split(".")[-2:]) if q else f.rstrip("/").split("/")[-1]
    more = len(block.get("code") or []) - 1
    rows = wrap(name + (f" +{more}" if more > 0 else ""), C, 400, inner)[:2]
    if q and block.get("lines"):
        rows.append(f"lines {block['lines'][0]}-{block['lines'][1]}")
    return rows


def box(block):
    inner = W - 2 * PAD - (8 if block.get("kind") == "decision" else 0)
    title = wrap(block["title"], T, 600, inner)
    text = wrap(block.get("text", ""), B, 400, inner) if block.get("text") else []
    code = short_code(block, inner) if block.get("code") else []
    h = 2 * PAD - 3 + len(title) * 18 + (3 + len(text) * 16 if text else 0) + (4 + len(code) * 13 if code else 0)
    return {"title": title, "text": text, "code": code, "w": W, "h": h, "inner": inner}


def portal(name, title):
    t = wrap(title, L, 600, 150)
    return {"title": t, "text": [], "code": wrap(name, C, 400, 150), "h": 14 + 15 * len(t) + 13 * len(wrap(name, C, 400, 150)),
            "w": 170, "inner": 150}


def scene(spec, board, proofs):
    """Nodes and edges for one board, including small signposts to other boards."""
    boards = {b["id"]: b for b in spec["boards"]}
    plan = {b["id"]: b for b in spec.get("plan", [])} | boards
    order = [b["id"] for b in spec.get("plan", [])] or list(boards)
    nodes = {b["id"]: {"id": b["id"], "block": b, "kind": b.get("kind", "step"), **box(b)} for b in board["blocks"]}
    edges = []

    def sign(ref, way):
        bid, _, kid = ref.partition(".")
        blk = next((k for k in boards.get(bid, {}).get("blocks", []) if k["id"] == kid), None)
        num = order.index(bid) + 1 if bid in order else "?"
        nid = f"{way}:{ref}"
        if nid not in nodes:
            nodes[nid] = {"id": nid, "kind": "portal", "way": way, "target": ref,
                          **portal(f"{'from' if way == 'in' else 'go to'} {num}. {plan[bid]['title']}", blk["title"] if blk else kid.replace("_", " "))}
        return nid
    status = {p["arrow"]: p for p in proofs}

    def add(owner, i, a, st):
        f = a["from"] if "." in a["from"] else f"{owner['id']}.{a['from']}"
        t = a["to"] if "." in a["to"] else f"{owner['id']}.{a['to']}"
        fb, tb = f.split(".")[0], t.split(".")[0]
        s = f.split(".")[1] if fb == board["id"] else sign(f, "in")
        d = t.split(".")[1] if tb == board["id"] else sign(t, "out")
        label = a.get("when") or a.get("label") or ""
        edges.append({"id": f"{owner['id']}/{i}", "s": s, "t": d, "label": wrap(label, L, 400, 110) if label else [],
                      "arrow": a, "status": st, "main": bool(a.get("main"))})
    for i, a in enumerate(board.get("arrows", [])):
        add(board, i, a, status.get(i, {}).get("status", "pending"))
    for o in spec["boards"]:
        if o["id"] == board["id"]:
            continue
        for i, a in enumerate(o.get("arrows", [])):
            ks = [x.split(".")[0] if "." in x else o["id"] for x in (a["from"], a["to"])]
            if board["id"] in ks:
                ref = a["to"] if ks[1] == board["id"] else a["from"]
                if ref.split(".")[1] in nodes:
                    st = next((p["status"] for p in o.get("_proofs", []) if p["arrow"] == i), "proven")
                    add(o, i, a, st)
    # incoming signposts first, outgoing last: ELK reads list order when it has to break a loop
    rank = {k: (0 if v.get("way") == "in" else 2 if v["kind"] == "portal" else 1) for k, v in nodes.items()}
    return {"nodes": dict(sorted(nodes.items(), key=lambda kv: rank[kv[0]])), "edges": edges}


BASE = {
    "elk.algorithm": "layered", "elk.direction": "DOWN", "elk.edgeRouting": "ORTHOGONAL",
    "elk.spacing.nodeNode": "26", "elk.layered.spacing.nodeNodeBetweenLayers": "34",
    "elk.spacing.edgeNode": "16", "elk.spacing.edgeEdge": "12", "elk.spacing.edgeLabel": "4", "elk.spacing.labelNode": "8",
    "elk.layered.spacing.edgeNodeBetweenLayers": "16", "elk.layered.spacing.edgeEdgeBetweenLayers": "12",
    "elk.padding": "[top=18,left=18,bottom=18,right=18]", "elk.layered.thoroughness": "40",
    "elk.edgeLabels.inline": "false", "elk.layered.edgeLabels.sideSelection": "SMART_DOWN",
    "elk.layered.unnecessaryBendpoints": "true",
}


def options():
    for place in ("NETWORK_SIMPLEX", "BRANDES_KOEPF"):
        for cyc in ("MODEL_ORDER", "DEPTH_FIRST", "GREEDY"):
            for order in ("NODES_AND_EDGES", "NONE"):
                yield {"elk.layered.nodePlacement.strategy": place, "elk.layered.cycleBreaking.strategy": cyc,
                       "elk.layered.considerModelOrder.strategy": order}
    yield {"elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX", "elk.layered.layering.strategy": "COFFMAN_GRAHAM",
           "elk.layered.layering.coffmanGraham.layerBound": "3", "elk.layered.cycleBreaking.strategy": "MODEL_ORDER"}
    yield {"elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX", "elk.layered.layering.strategy": "COFFMAN_GRAHAM",
           "elk.layered.layering.coffmanGraham.layerBound": "2", "elk.layered.cycleBreaking.strategy": "MODEL_ORDER"}


def elk(graphs):
    r = subprocess.run(["node", str(NODE / "elk.cjs")], input=json.dumps(graphs), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("layout engine failed (run 'truearrow setup' first?):\n" + r.stderr[-600:])
    return json.loads(r.stdout)


def place(scenes):
    """Lay out many scenes at once. Returns, for each, the best placed version and its measurements."""
    from .lint import measure  # lint reads the sizes defined above
    jobs, where = [], []
    for n, sc in enumerate(scenes):
        for opt in options():
            jobs.append({
                "id": "root", "layoutOptions": {**BASE, **opt},
                "children": [{"id": k, "width": v["w"], "height": v["h"]} for k, v in sc["nodes"].items()],
                "edges": [{"id": e["id"], "sources": [e["s"]], "targets": [e["t"]],
                           "labels": [{"id": "l" + e["id"], "text": " ".join(e["label"]), "width": max(width(x, L) for x in e["label"]) + 8,
                                       "height": 13 * len(e["label"]) + 4}] if e["label"] else []} for e in sc["edges"]],
            })
            where.append(n)
    best = [None] * len(scenes)
    for n, g in zip(where, elk(jobs)):
        if "error" in g:
            continue
        p = _read(scenes[n], g)
        m = measure(p)
        if best[n] is None or m["cost"] < best[n][1]["cost"]:
            best[n] = (p, m)
    if None in best:
        raise SystemExit("the layout engine could not place a board")
    return best


def _read(sc, g):
    nodes = {c["id"]: {**sc["nodes"][c["id"]], "x": c["x"], "y": c["y"]} for c in g["children"]}
    edges = []
    for e, r in zip(sc["edges"], g["edges"]):
        pts = []
        for s in r.get("sections", []):
            pts += [s["startPoint"], *s.get("bendPoints", []), s["endPoint"]]
        lab = (r.get("labels") or [None])[0]
        edges.append({**e, "pts": [(p["x"], p["y"]) for p in pts],
                      "box": (lab["x"], lab["y"], lab["width"], lab["height"]) if lab else None})
    return {"nodes": nodes, "edges": edges, "w": g["width"], "h": g["height"]}
