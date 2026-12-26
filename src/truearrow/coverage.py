"""What does the diagram leave out?

Walk the calls outward from the code already drawn. Any sizeable function that
drawn code uses, and that is neither drawn, covered nor skipped with a reason, is
a gap. Weight is the function's own length, so big missing pieces come first.
"""
from __future__ import annotations

from .check import Checker
from .index import WEAK

MIN_LINES, HUB = 12, 14


def coverage(index, spec):
    ck = Checker(index, spec)
    drawn, grouped = {}, {}
    for b in spec["boards"]:
        for k in b["blocks"]:
            syms, _, _ = ck.scope({"code": k.get("code", [])})
            for s in syms:
                (grouped if k.get("kind") == "group" else drawn).setdefault(s, f"{b['id']}.{k['id']}")
            for ref in k.get("covers", []):
                for h in index.find(ref):
                    for m in index.members(h):
                        grouped.setdefault(m, f"{b['id']}.{k['id']}")
    skipped = {}
    for s in spec.get("skip", []):
        for h in index.find(s["code"]):
            for m in index.members(h):
                skipped.setdefault(m, s["why"])
    entries = {m for e in spec.get("entries", []) for h in index.find(e) for m in index.members(h)}
    seen, need, queue = set(), {}, [s for s in list(drawn) + list(grouped) + list(entries)]
    while queue:
        s = queue.pop()
        if s in seen or s in skipped:
            continue
        seen.add(s)
        for d, how, _ in index.out.get(s, ()):
            if how in WEAK:
                continue
            y = index.sym[d]
            n = y["b"] - y["a"] + 1
            if y["kind"] != "func" or n < MIN_LINES:
                continue
            callers = {x for x, h, _ in index.inn.get(d, ()) if h != "inherits"}
            if len(callers) >= HUB and d not in drawn and d not in grouped:
                continue  # a helper used everywhere is not a step of this flow
            need[d] = n
            if (d in drawn or d in grouped) and d not in seen:
                queue.append(d)
    for e in entries:
        y = index.sym[e]
        if y["kind"] == "func":
            need[e] = y["b"] - y["a"] + 1
    tot = sum(need.values()) or 1
    part = lambda f: sum(w for s, w in need.items() if f(s))
    gaps = []
    for s, w in sorted(need.items(), key=lambda x: -x[1]):
        if s not in drawn and s not in grouped and s not in skipped:
            by = sorted({index.sym[x]["qual"] for x, h, _ in index.inn.get(s, ()) if x in drawn or x in grouped or x in entries})
            gaps.append({"code": s, "lines": w, "used_by": by[:3], "at": f"{index.sym[s]['file']}:{index.sym[s]['a']}"})
    return {
        "drawn": round(100 * part(lambda s: s in drawn) / tot),
        "grouped": round(100 * part(lambda s: s not in drawn and s in grouped) / tot),
        "skipped": round(100 * part(lambda s: s not in drawn and s not in grouped and s in skipped) / tot),
        "missing": round(100 * sum(g["lines"] for g in gaps) / tot),
        "functions": len(need), "gaps": gaps,
        "skips": spec.get("skip", []),
    }
