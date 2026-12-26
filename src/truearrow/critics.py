"""Two fresh critics who look at the whole set with the code beside it: one at the arrows and their order, one at what is missing.

truearrow proves that a link exists. It can't tell that the link stands in the wrong place, or that a step nobody drew is needed. A critic
can be wrong too, so every finding cites a line, and the agent settles each one: by a change, or by saying why not.
"""
from __future__ import annotations

import hashlib
import json

from .check import Checker

ANGLES = {
    "arrows": """**arrows and order.** Take every arrow. Does the control or the data really go from the one to the other, in this direction, at this point? Is
the condition or the data on it right, and are yes and no not swapped? Do the steps run in the order that the picture suggests, also across pictures: does
something that only gets handed over look as if it runs there? When several places lead into a picture, is the way back right for all of them? When a box
lists the ways on (methods, kinds, cases), is one left out? Does the thick main path tell one story that really happens, or does it join two separate calls?""",
    "missing": """**what is missing.** First read the code of this flow and write down for yourself what a developer must know: steps, branches, failures, early
returns, side effects, limits, defaults, what is written and what is lost when it fails. Then hold the pictures against your list. Report what a reader would
get wrong or not find. Skip what hardly matters: the pictures are a map, not the code.""",
}
BRIEF = """# Find what is wrong with these pictures

A coding agent drew how a code repo works. You are a critic: find what is wrong. Don't score and don't praise. Another developer will rely on these pictures.

- The pictures: open every PNG named `{name}-*.png` in `{pictures}`
- The same as text, with the code behind each box and arrow, and the notes that stand under each picture: `{text}`
- The code: `{repo}`. Read only. Never run or install it

Open nothing else. Your angle is {angle}
{changed}
- Check each point in the code before you report it, and cite the line that proves it. No line, no finding.
- Report only real faults: something false, misleading, or missing and needed. No matters of taste.
- A bug or a rare case of the program about which the pictures claim nothing is at most "low".
- `bad`: "high" (a developer would believe something false about the program), "medium" (misled in a detail, or a needed step is missing) or "low"
- If you find nothing, an empty list is a fine answer. Don't invent.

Write your answer to `{answer}` as JSON. `at` is a name from the text file: a picture (`{board}`), a box (`{block}`) or an arrow (`{arrow}`):

    {{"by": "{by}", "findings": [{{"at": "{block}", "says": "what the picture says", "code": "what the code does", "proof": "path/file.py:123", "bad": "medium"}}]}}
"""


def _full(b, x):
    return x if "." in x or x == "end" else f"{b['id']}.{x}"


def text(index, spec):
    """The whole set as plain text, for someone who checks it against the code."""
    ck = Checker(index, spec)
    title = {f"{b['id']}.{k['id']}": k["title"] for b in spec["boards"] for k in b["blocks"]}
    o = [spec["title"], spec.get("about", ""), "", "Explained words, shown above the pictures that use them:"]
    o += [f"- {k}: {v}" for k, v in (spec.get("terms") or {}).items() if v]
    for n, b in enumerate(spec["plan"], 1):
        b = next((x for x in spec["boards"] if x["id"] == b["id"]), None)
        if not b:
            continue
        st = {p["arrow"]: p for p in b.get("_proofs", [])}
        o += ["", f"# Picture {n}, {b['id']}: {b['title']}", b.get("says", ""), "", "Boxes:"]
        for k in b["blocks"]:
            at = ", ".join(k.get("code") or ["outside the program"]) + (f", lines {k['lines'][0]}-{k['lines'][1]}" if k.get("lines") else "")
            o.append(f"- {b['id']}.{k['id']} ({k.get('kind', 'step')}): \"{k['title']}\" {k.get('text', '')} [{at}]")
            o += [f"    note under the picture: \"{f['says']}\" [{', '.join(f['at'])}]" for f in k.get("forks", [])]
        o.append("Arrows:")
        for i, a in enumerate(b.get("arrows", [])):
            f, t, p = _full(b, a["from"]), _full(b, a["to"]), st.get(i, {})
            word = a.get("when") or a.get("label")
            o.append(f"- {f} -> {t}: from \"{title.get(f, f)}\" to " + (f"the end, \"{a['ends']}\"" if t == "end" else f"\"{title.get(t, t)}\"") + (f", labelled \"{word}\"" if word else "")
                     + (f" [the test on {a['when_at'] if isinstance(a['when_at'], str) else ', '.join(a['when_at'])}]" if a.get("when") else "")
                     + (f", needs this to be {str(side[0]).lower()}: {side[1]}" if (side := ck.side(a, p)) else "")
                     + (", main path" if a.get("main") else "") + (f", dotted because it is inferred: {a.get('why', '')}" if p.get("status") == "inferred" else "")
                     + (f" [{p['evidence'][0]['file']}:{p['evidence'][0]['line']}]" if p.get("evidence") else ""))
    return "\n".join(o) + "\n"


def stamps(spec):
    """One stamp for each picture, which changes with anything a critic would look at."""
    out = {}
    for b in spec["boards"]:
        said = [b["title"], b.get("says"), [[k["id"], k["title"], k.get("text"), k.get("lines"), k.get("code"), k.get("forks")] for k in b["blocks"]],
                [[a["from"], a["to"], a["kind"], a.get("when"), a.get("label"), a.get("ends"), bool(a.get("main"))] for a in b.get("arrows", [])]]
        out[b["id"]] = hashlib.sha1(json.dumps(said).encode()).hexdigest()[:10]
    return out


def changed(spec, by):
    """Pictures this critic never saw as they stand now."""
    had = (spec.get("critics") or {}).get(by) or {}
    return [b for b, s in stamps(spec).items() if had.get(b) != s]


def briefs(index, spec, folder, pictures):
    """Write a brief for each critic who has something new to see. Returns how many pictures each one gets."""
    (folder / "diagram.txt").write_text(text(index, spec))
    arrow = next((f"{_full(b, a['from'])} -> {_full(b, a['to'])}" for b in spec["boards"] for a in b.get("arrows", []) if a["to"] != "end"), "a.b -> a.c")
    n = {}
    for by, angle in ANGLES.items():
        new, path = changed(spec, by), folder / f"{by}.md"
        n[by] = len(new)
        if not new:
            path.unlink(missing_ok=True)
            continue
        had = (spec.get("critics") or {}).get(by)
        again = "" if not had else "\nThese pictures were criticised before and changed since.\n" if len(new) == len(spec["boards"]) else \
            f"\nThese pictures were criticised before and changed since. Look only at: {', '.join(new)}. The others are there to read along.\n"
        old = [f for f in spec.get("findings", []) if f.get("done") and f["at"].split(" ")[0].split(".")[0] in new]
        if old:
            again += "\nAlready settled. Bring one up again only if the pictures still say something false about it:\n\n" + "".join(f"- {f['at']}: {f['code'][:110]}... Settled: {f['done'][:110]}\n" for f in old)
        path.write_text(BRIEF.format(name=index.name, pictures=pictures, text=folder / "diagram.txt", repo=index.repo, angle=angle, changed=again, answer=folder / f"{by}.json",
                                     board=spec["boards"][0]["id"], block=f"{spec['boards'][0]['id']}.{spec['boards'][0]['blocks'][0]['id']}", arrow=arrow, by=by))
    return n


def take(index, spec, answer):
    """Add one critic's findings. Returns (error or None, findings left out because their proof is no line of the repo)."""
    by, rows = answer.get("by"), answer.get("findings")
    if by not in ANGLES or not isinstance(rows, list):
        return f'a critic\'s answer looks like {{"by": "{next(iter(ANGLES))}", "findings": [...]}}', []
    refs = {b["id"] for b in spec["boards"]} | {f"{b['id']}.{k['id']}" for b in spec["boards"] for k in b["blocks"]}
    for r in rows:
        if not isinstance(r, dict) or any(not r.get(k) for k in ("at", "says", "code", "proof")) or r.get("bad") not in ("high", "medium", "low"):
            return 'each finding needs "at", "says", "code", "proof" and "bad" (high, medium or low)', []
        if r["at"].split(" ")[0].rstrip(":,") not in refs:
            return f"no picture or box is called {r['at'].split(' ')[0]!r}", []
    out, all_ = [], spec.setdefault("findings", [])
    for r in rows:
        c = Checker(index, {"boards": []}).cite(str(r["proof"]).split(",")[0].split(" ")[0].split("-")[0])
        if not c or not index.line(*c).strip() and c[1] > len(index.text(c[0])):
            out.append(r)
            continue
        all_.append({"n": len(all_) + 1, "by": by, **{k: r[k] for k in ("at", "says", "code", "proof", "bad")}})
    spec.setdefault("critics", {})[by] = stamps(spec)
    return None, out


def standing(spec):
    """Findings nobody settled, the worst first."""
    return sorted((f for f in spec.get("findings", []) if not f.get("done")), key=lambda f: (("high", "medium", "low").index(f["bad"]), f["at"], f["n"]))


def show(f):
    return f"{f['n']}. [{f['bad']}] {f['at']}\n    the picture: {f['says']}\n    the code: {f['code']} ({f['proof']})"
