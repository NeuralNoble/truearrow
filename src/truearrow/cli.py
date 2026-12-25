"""truearrow: draw a codebase one checked picture at a time. See SKILL.md for the workflow."""
from __future__ import annotations

import argparse
import copy
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

from .check import Checker
from .coverage import coverage
from .forks import Forks
from .index import Index, hide, last
from .kinds import KEEPS, outside
from .services import found
from .lint import HARD

MAX_BLOCKS, MAX_WIDTH, MAX_CROSS, MAX_MISSING, MAX_SKIPPED = 12, 760, 3, 5, 15
MANY_SIGNS, WIDER = 3, 960       # signposts to other pictures are small, so a picture with several may be wider


class Work:
    def __init__(self, d):
        self.dir = Path(d)
        self.specfile, self.log = self.dir / "spec.json", self.dir / "log.jsonl"
        self.index = Index.open(self.dir / "index.json")
        self.spec = json.loads(self.specfile.read_text()) if self.specfile.exists() else None

    def save(self, spec):
        self.specfile.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
        self.spec = spec

    def note(self, **k):
        with self.log.open("a") as f:
            f.write(json.dumps({"time": time.strftime("%H:%M:%S"), **k}) + "\n")


def die(msg):
    print(msg)
    raise SystemExit(1)


def load(path):
    try:
        return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text())
    except json.JSONDecodeError as e:
        die(f"not valid JSON: {e}")


def cmd_index(a):
    out = Path(a.work) / "index.json"
    ix = Index.build(a.repo, out, include=a.include, tests=a.tests, graph=a.graph)
    print(f"{ix.stats['files']} files, {len(ix.sym)} functions and classes, {len(ix.edges)} links, graph by {ix.stats['graph']} -> {out}")
    for f in ix.stats["failed"]:
        print("could not parse", f)


def cmd_find(a, w: Work):
    q = a.name.lower()
    hits = [(i, w.index.sym[i]) for i in w.index.find(a.name)] if q.startswith("@") else [(i, s) for i, s in w.index.sym.items() if q in i.lower() and s["kind"] != "file"]
    hits.sort(key=lambda x: (q != last(x[1]["qual"]).lower(), -(x[1]["b"] - x[1]["a"])))
    for i, s in hits[:a.limit]:
        print(f"{i}  lines {s['a']}-{s['b']}  used by {len(w.index.inn.get(i, []))}")
    if len(hits) > a.limit:
        print(f"... and {len(hits) - a.limit} more, see them with --limit {len(hits)}")
    if not hits:
        print("nothing matches")


def cmd_show(a, w: Work):
    ids = w.index.find(a.name)
    if not ids:
        die(f"no '{a.name}'; try: find {a.name.split('.')[-1]}")
    for i in ids[:4]:
        s = w.index.sym[i]
        print(f"== {i}  lines {s['a']}-{s['b']}")
        if a.source:
            for n in range(s.get("d", s["a"]), min(s["b"], s["a"] + 220) + 1):
                print(f"{n:5} {hide(w.index.line(s['file'], n))}")
        for word, rows in (("uses", w.index.out.get(i, [])), ("used by", w.index.inn.get(i, []))):
            print(f"-- {word}")
            for o, how, lines in sorted(rows, key=lambda r: r[2]):
                if how != "inherits":
                    print(f"   {o}  [{how}] line {', '.join(map(str, lines[:6]))}")
            if word == "uses" and w.index.blind.get(i):
                print("-- calls that can't be followed: which function runs is looked up or handed in while the program runs. Read these lines, then use 'registry', 'shares' or 'inferred'")
                for n in w.index.blind[i][:8]:
                    print(f"   line {n}: {hide(w.index.line(s['file'], n).strip())[:120]}")


def cmd_services(a, w: Work):
    """Outside services that the code sets up, and whether a picture shows them."""
    shown = " ".join(k.get("name", "") + " " + k["title"] + " " + k.get("text", "") for b in (w.spec or {"boards": []})["boards"] for k in b["blocks"]).lower()
    got = found(w.index)
    for name, (kind, at) in sorted(got.items(), key=lambda x: (x[1][0], x[0])):
        files = sorted({f for f, _ in at})
        print(f"{kind:9} {name:22} {f'{at[0][0]}:{at[0][1]}'}" + (f" and {len(at) - 1} more lines in {len(files)} file{'s' * (len(files) > 1)}" if len(at) > 1 else "")
              + ("  (in a picture)" if name.lower() in shown else ""))
    if not got:
        print("none that truearrow knows. An outside service it doesn't know is a block of kind 'service'")


def cmd_trace(a, w: Work):
    f, t = w.index.find(a.a), w.index.find(a.b)
    if not f or not t:
        die("unknown: " + (a.a if not f else a.b))
    p = w.index.path({m for x in f for m in w.index.members(x)}, {m for x in t for m in w.index.members(x)}, hops=a.hops)
    if not p:
        die(f"no chain of calls within {a.hops} steps. The link may be made at run time.")
    for s, d, how, line in p:
        sy = w.index.sym[s]
        print(f"{sy['file']}:{line}  {sy['qual']} -> {w.index.sym[d]['qual']} [{how}]\n      {w.index.line(sy['file'], line).strip()[:140]}")


def cmd_plan(a, w: Work):
    p = load(a.file)
    errs = [k for k in ("title", "says", "entries", "plan") if not p.get(k)]
    if errs:
        die(f"plan needs: {', '.join(errs)}")
    bad = [e for e in p["entries"] if not w.index.find(e)]
    if bad:
        die(f"entries not in the repo: {bad}")
    if not 2 <= len(p["plan"]) <= 24:
        die("plan 2 to 24 boards")
    if not {"from", "to"} <= set(p.get("path") or {}):
        die("plan needs 'path': {\"from\": \"board.block\", \"to\": \"board.block\"}, the first input and the final output")
    old = w.spec or {"boards": [], "skip": []}
    w.save({**old, **{k: p[k] for k in ("title", "says", "entries", "plan", "path")}, "repo_url": p.get("repo_url") or old.get("repo_url")})
    w.note(event="plan", boards=[b["id"] for b in p["plan"]])
    print("plan saved:", ", ".join(b["id"] for b in p["plan"]))


def budget(m, blocks, across=False, signs=0):
    limit = WIDER if signs >= MANY_SIGNS else MAX_WIDTH
    out = [f"{k.replace('_', ' ')}: {'; '.join(m[k][:5])}" for k in HARD if m[k]]
    if blocks > MAX_BLOCKS:
        out.append(f"{blocks} blocks, limit {MAX_BLOCKS}: merge some or move a part to another board")
    if not across and m["w"] > limit:
        out.append(f"{m['w']} wide, limit {limit}: too many side by side, chain them or merge. Links to other pictures take room too. Widest row: {m['row']}")
    if across and m["h"] > limit:
        out.append(f"{m['h']} high, limit {limit}: too many above each other")
    if len(m["crossings"]) > MAX_CROSS:
        out.append(f"{len(m['crossings'])} arrows cross, limit {MAX_CROSS}: {'; '.join(m['crossings'][:5])}")
    return out


def signposts(placed):
    return sum(n["kind"] == "portal" for n in placed["nodes"].values())


def merge(had, new):
    """Sentences about branches: the newer words win, line by line. Empty words take a line's sentence away."""
    now, out = {x for f in new for x in f["at"]}, []
    for f in had:
        left = [x for x in f["at"] if x not in now]
        out += [{**f, "at": left}] if left else []
    for f in new:
        same = next((x for x in out if x["says"] == f["says"]), None)
        if same:
            same["at"] = same["at"] + f["at"]
        elif f["says"]:
            out.append(dict(f))
    return out


def cmd_tell(a, w: Work):
    """Put words on the smaller branches inside blocks: {"board.block": [{"says", "at": [FILE:LINE, ...]}]}"""
    todo = {}
    for ref, forks in load(a.file).items():
        b, _, k = ref.partition(".")
        board = todo.get(b) or copy.deepcopy(next((x for x in w.spec["boards"] if x["id"] == b), None))
        blk = next((x for x in (board or {"blocks": []})["blocks"] if x["id"] == k), None)
        if not blk:
            die(f"no block {ref} yet")
        if any(not isinstance(f, dict) or not isinstance(f.get("says"), str) or not isinstance(f.get("at"), list) for f in forks):
            die(f'{ref}: each entry looks like {{"says": "...", "at": ["file.py:12", ...]}}')
        blk["forks"] = merge(blk.get("forks", []), forks)
        blk["forks_whole"] = True
        todo[b] = board
    put(a, w, [{k: v for k, v in board.items() if not k.startswith("_")} for board in todo.values()])


def cmd_put(a, w: Work):
    got = load(a.file)
    put(a, w, got if isinstance(got, list) else [got])


def put(a, w, boards):
    """All of the given boards or none, so blocks can move from one to another."""
    from .layout import place, scene
    ids = {b.get("id") for b in boards}
    if not ids <= {b["id"] for b in w.spec["plan"]} or len(ids) != len(boards):
        die(f"board id must be in the plan: {[b['id'] for b in w.spec['plan']]}")
    who, olds = ", ".join(sorted(ids)), {b["id"]: b for b in w.spec["boards"]}
    lost_words = []
    for b in boards:  # words given earlier stay, except about lines that the new board has its own words for
        had = {k["id"]: k["forks"] for k in olds.get(b["id"], {"blocks": []})["blocks"] if k.get("forks")}
        for k in b.get("blocks", []):
            if k.pop("forks_whole", False) or k.get("id") not in had:
                continue
            fits = Checker(w.index, {"boards": []})
            scope = [fits.scope({"code": k.get(x) or []})[1] for x in ("code", "covers")]
            kept = []
            for f in had[k["id"]]:
                at = [x for x in f["at"] if any(own(*fits.cite(x)) for own in scope)]
                lost_words += [x for x in f["at"] if x not in at]
                kept += [{**f, "at": at}] if at else []
            if isinstance(k.get("forks", []), list) and all(isinstance(f, dict) and f.get("says") and isinstance(f.get("at"), list) for f in k.get("forks", [])):
                k["forks"] = merge(kept, k.get("forks", []))
    new = copy.deepcopy(w.spec)
    order = [b["id"] for b in new["plan"]]
    new["boards"] = sorted([b for b in new["boards"] if b["id"] not in ids] + boards, key=lambda b: order.index(b["id"]))
    ck = Checker(w.index, new)
    problems, warns = [], []
    for b in new["boards"]:  # a new board can also settle or break arrows on earlier ones
        e, wn, proofs = ck.board(b)
        was_so = set(Checker(w.index, w.spec).board(olds[b["id"]])[0]) if e and b["id"] not in ids else set()
        if was_so and set(e) <= was_so:  # untrue before this change (the code moved on): fix boards one at a time
            warns.append(f"[{b['id']}] also needs work, run 'recheck'")
        else:
            b["_proofs"] = proofs
            problems += [f"[{b['id']}] {x}" for x in e]
        warns += [f"[{b['id']}] {x}" for x in wn if b["id"] in ids]
    if problems:
        w.note(event="rejected", board=who, why="code", problems=problems)
        die("REJECTED, nothing was changed. The code does not support this:\n - " + "\n - ".join(problems))
    was_drawn = {b["id"]: json.dumps(scene(w.spec, b, b.get("_proofs", []))) for b in w.spec["boards"] if b.get("_m")}
    drawn = {b["id"]: scene(new, b, b["_proofs"]) for b in new["boards"]}
    todo = [b for b in new["boards"] if b["id"] in ids or was_drawn.get(b["id"]) != json.dumps(drawn[b["id"]])]
    for b, (p, m) in zip(todo, place([drawn[b["id"]] for b in todo])):
        note = "" if b["id"] in ids else " (your change put a signpost on this other picture; end the path with 'end' or link a different block)"
        problems += [f"[{b['id']}] {x}{note}" for x in budget(m, len(b["blocks"]), signs=signposts(p))]
        b["_m"] = {k: m[k] for k in ("hard", "cost", "w", "h", "bends")} | {"cross": len(m["crossings"])}
    if problems:
        w.note(event="rejected", board=who, why="layout", problems=problems)
        die("REJECTED, nothing was changed. The picture would be messy:\n - " + "\n - ".join(problems))
    was, now = coverage(w.index, w.spec), coverage(w.index, new)
    shape = lambda b: json.dumps([[(k["id"], k.get("kind"), k.get("code"), k.get("lines")) for k in b["blocks"]],
                                  [(x["from"], x["to"], x["kind"]) for x in b["arrows"]]])
    size = lambda b: len(b["blocks"]) + len(b["arrows"])
    pairs = lambda b, st: {(b["arrows"][p["arrow"]]["from"], b["arrows"][p["arrow"]]["to"]) for p in b["_proofs"] if p["status"] == st}
    worse = []
    for mine in boards:
        old = olds.get(mine["id"])
        if not old or shape(old) == shape(mine):  # rewording is always allowed
            continue
        if now["missing"] > was["missing"] and size(mine) < size(old):
            worse.append(f"[{mine['id']}] more of the flow would be missing ({was['missing']}% -> {now['missing']}%)")
        lost = pairs(old, "proven") & pairs(mine, "inferred")
        if lost:
            worse.append(f"[{mine['id']}] a proven arrow would become a guess: {sorted(lost)[0]}")
        if size(mine) <= size(old) and now["missing"] >= was["missing"] and mine["_m"]["cost"] > old["_m"]["cost"] * 1.02:
            worse.append(f"[{mine['id']}] the layout would get worse (cost {old['_m']['cost']} -> {mine['_m']['cost']}) with nothing gained")
    if worse and not a.force:
        w.note(event="reverted", board=who, why=worse)
        die("REVERTED, the earlier version is kept: " + "; ".join(worse) + "\nUse --force \"reason\" if the change fixes a mistake.")
    w.save(new)
    for mine in boards:
        st = [p["status"] for p in mine["_proofs"]]
        w.note(event="accepted", board=mine["id"], replaced=mine["id"] in olds, force=a.force, blocks=len(mine["blocks"]), arrows=len(st),
               inferred=st.count("inferred"), pending=st.count("pending"), missing=now["missing"], **mine["_m"])
        print(f"ACCEPTED {mine['id']}: {len(mine['blocks'])} blocks, {st.count('proven')} arrows proven, {st.count('inferred')} inferred, "
              f"{st.count('pending')} waiting for another board. Crossings {mine['_m']['cross']}, size {mine['_m']['w']}x{mine['_m']['h']}.")
        for p in mine["_proofs"]:  # what the harness understood, so a wrong match can be spotted
            if p["status"] == "proven" and p.get("through"):
                ar = mine["arrows"][p["arrow"]]
                print(f"   {ar['from']} -> {ar['to']} goes through {', '.join(p['through'])}" + (" (starting or ending in a covered helper)" if p.get("helper") else ""))
    if lost_words:
        print(f"   note: words about {', '.join(lost_words[:6])} are gone, those lines are no longer in their block")
    for x in warns:
        print("   note:", x)
    untold = [r for r in Forks(w.index, new).report()[1] if r["state"] == "open"]
    here = [r for r in untold if r["block"].split(".")[0] in ids]
    print(f"Flow missing so far: {now['missing']}%. Path splits not shown yet: {len(here)} on {'this picture' if len(ids) == 1 else 'these pictures'}, {len(untold)} in all. Run 'gaps' to see them.")


def cmd_gaps(a, w: Work):
    c = coverage(w.index, w.spec)
    if not a.board:
        print(f"{c['functions']} functions of note in this flow. By length: drawn {c['drawn']}%, inside a wider block {c['grouped']}%, "
              f"skipped {c['skipped']}%, missing {c['missing']}%")
        for g in c["gaps"][:a.limit]:
            print(f"  {g['lines']:4} lines  {g['code']}  (used by {', '.join(g['used_by']) or 'code not drawn yet'})")
        if len(c["gaps"]) > a.limit:
            print(f"  ... and {len(c['gaps']) - a.limit} more, see them with --limit {len(c['gaps'])}")
        if c["gaps"]:
            print("  This looks one call beyond the code that is drawn, so the list can grow with a new picture.")
    n, rows = Forks(w.index, w.spec).report()
    print(splits(n))
    full = lambda b, x: x if "." in x else f"{b['id']}.{x}"
    links = {(full(b, x["from"]), full(b, x["to"])) for b in w.spec["boards"] for x in b.get("arrows", [])}
    left = sorted((r for r in rows if r["state"] == "open" and (not a.board or r["block"].split(".")[0] == a.board)), key=lambda r: (r["block"], r["at"]))
    for r in left[:a.limit]:
        what = r["what"] + (", so it never gets to" if re.search("stops|fails", r["what"]) else ", past" if re.search("leaves|skips", r["what"]) else ":" if r["to"] else "")
        where = ", ".join(t + (" (has an arrow)" if (r["block"], t) in links else "") for t in r["to"][:3])
        print(f"  {r['block']}  {r['at']}  {what + ' ' + where if where else r['what']}\n      {r['code']}")
    if len(left) > a.limit:
        print(f"  ... and {len(left) - a.limit} more, see them with --limit {len(left)}")
    if left:
        print("  For each: draw it if a reader would end up somewhere else, or say it in words with 'tell'. The block named is where the code leads, not an arrow you must add.")
    for x in alone(w.spec) if not a.board else ():
        print("  " + x)
    for x in loose(w.spec):
        if not a.board or x.startswith((a.board + ".", "the main path")):
            print("  " + x)


def splits(n):
    return (f"{n['path'] + n['inside'] + n['small']} places where the code splits. {n['path']} change the path: {n['drawn']} drawn, {n['told']} told inside a block, "
            f"{n['left out']} left out with a reason, {n['listed']} in helpers (listed for readers, without words), {n['open']} not shown. "
            f"{n['inside']} only choose a helper and {n['small']} only a value."
            + (f" {n['in groups']} more sit in 'group' blocks and are not judged." if n["in groups"] else ""))


def alone(spec):
    """Pictures that no other picture leads to: on the map and the board a reader finds no way in."""
    ids = [b["id"] for b in spec["boards"]]
    into = {a["to"].split(".")[0] if "." in a["to"] else b["id"] for b in spec["boards"] for a in b.get("arrows", [])
            if ("." in a["to"] and a["to"].split(".")[0] != b["id"]) or ("." in a["from"] and a["from"].split(".")[0] != b["id"])}
    start = (spec.get("path") or {}).get("from", "").split(".")[0]
    first = (spec.get("plan") or [{}])[0].get("id")
    return [f"note: no other picture leads to '{x}', so readers find no way into it. Add an arrow from where it begins, unless it really starts by itself" for x in ids
            if x not in into | {start, first}] if len(ids) > 2 else []


def loose(spec):
    """Can a reader get from the first input to the final output, and does every path go somewhere?"""
    from .layout import route
    full = lambda b, x: x if "." in x else f"{b['id']}.{x}"
    arrows = [(full(b, a["from"]), full(b, a["to"])) for b in spec["boards"] for a in b.get("arrows", [])]
    out, inn = {f for f, _ in arrows}, {t for _, t in arrows}
    path, bad = spec.get("path") or {}, []
    if path:
        trail, done = route(spec)
        if not done:
            bad.append(f"the main path does not reach {path['to']} from {path['from']}: it gets as far as {trail[-1] if trail else 'nowhere'}. Mark the arrows of the usual case 'main'")
        first = spec["plan"][0]["id"]
        mains = [(full(b, x["from"]), full(b, x["to"])) for b in spec["boards"] for x in b.get("arrows", []) if x.get("main") and x["to"] != "end"]

        def leads(x, y, seen=()):  # a loop comes back
            return x == y or any(leads(t, y, (*seen, x)) for f, t in mains if f == x and t not in seen)
        for f, t in [(full(b, x["from"]), full(b, x["to"])) for b in spec["boards"] if b["id"] != first for x in b.get("arrows", [])
                     if x.get("main") and x["to"] != "end"]:
            if done and f in trail and t not in trail and not leads(t, f):
                bad.append(f"the main path forks at {f}: it goes on to {trail[trail.index(f) + 1]}, but {t} is marked 'main' too. Take 'main' off the one that is not the usual case")
    for b in spec["boards"]:
        for k in b["blocks"]:
            ref, kind = f"{b['id']}.{k['id']}", k.get("kind", "step")
            if ref not in out and not outside(k) and kind not in KEEPS and ref != path.get("to"):
                bad.append(f"{ref}: nothing says where the path goes from here. Add an arrow, or one to \"end\"")
            if ref not in inn and not outside(k) and kind not in KEEPS | {"timer"} and ref != path.get("from") and not k.get("start"):
                bad.append(f"{ref}: nothing leads here. Add the arrow, or \"start\": true if work begins here by itself")
    return bad


def cmd_skip(a, w: Work):
    if a.undo:
        s = copy.deepcopy(w.spec)
        s["skip"] = [x for x in s.get("skip", []) if x["code"] != a.code]
        gone = len(w.spec.get("skip", [])) - len(s["skip"])
        w.save(s)
        return print("no longer skipped" if gone else "it was not skipped")
    if len(a.why) < 12:
        die("say why in a few words; readers see it")
    s = copy.deepcopy(w.spec)
    for code in a.code.split(","):
        spot = Checker(w.index, w.spec).cite(code)
        if spot and spot[1] not in w.index.branches.get(spot[0], ()):
            die(f"{code} is not the first line of a branch{w.index.near_branch(*spot)}")
        if not spot and not w.index.find(code):
            die(f"no '{code}' in the repo")
        s["skip"] = [x for x in s.get("skip", []) if x["code"] != code] + [{"code": code, "why": a.why}]
    w.save(s)
    print("noted")


def cmd_render(a, w: Work):
    if not w.spec["boards"]:
        die("nothing drawn yet")
    from .render import everything
    rep = everything(w.spec, w.dir / "out", coverage(w.index, w.spec), w.spec.get("repo_url"), w.index.commit, a.only,
                     Forks(w.index, w.spec).report(), a.landscape, a.canvas, w.index.name)
    name, each = w.index.name, len(w.spec["boards"]) + 1
    no = {"overview": 0} | {b["id"]: n for n, b in enumerate(w.spec["plan"], 1)}
    for n, (b, p, m) in enumerate(rep):
        if b["id"] == "canvas":
            hard = [f"{k.replace('_', ' ')}: {'; '.join(m[k][:5])}" for k in HARD if m[k]]
            print(f"{name}-board.html  {m['w']}x{m['h']}  lines that cross {len(m['crossings'])}" + (f"  PROBLEM {hard}" if hard else ""))
            continue
        bad = budget(m, 0, n >= each, MANY_SIGNS if b["id"] == "overview" else signposts(p))
        print(f"{'landscape/' if n >= each else ''}{name}-{no[b['id']]}-{b['id']}.png  {m['w']}x{m['h']}  crossings {len(m['crossings'])}  labels crossed {len(m['label_struck'])}"
              + (f"  {'NOTE, does not stop you' if b['id'] == 'overview' else 'PROBLEM'} {bad}" if bad else ""))
    print(f"{name}-0-overview.png is made for you from the arrows between the pictures.")
    print("page:", w.dir / f"out/{name}-diagram.html")
    if a.canvas:
        print("board:", w.dir / f"out/{name}-board.html")


def cmd_recheck(a, w: Work):
    """After the code or the harness changed: is the saved diagram still true?"""
    ck, bad = Checker(w.index, w.spec), 0
    for b in w.spec["boards"]:
        e, _, b["_proofs"] = ck.board(b)
        bad += len(e)
        print(f"{b['id']}: " + ("still true" if not e else "\n - " + "\n - ".join(e)))
        for p in b["_proofs"]:
            if p.get("through"):
                x = b["arrows"][p["arrow"]]
                print(f"     {x['from']} -> {x['to']} through {', '.join(p['through'])}")
    if not bad:
        w.save(w.spec)
    raise SystemExit(bool(bad))


def cmd_finish(a, w: Work):
    c = coverage(w.index, w.spec)
    left = [b["id"] for b in w.spec["plan"] if b["id"] not in {x["id"] for x in w.spec["boards"]}]
    pend = [f"{b['id']}: {b['arrows'][p['arrow']]['from']} -> {b['arrows'][p['arrow']]['to']}" for b in w.spec["boards"] for p in b["_proofs"] if p["status"] == "pending"]
    bad = ([f"boards not drawn: {left}"] if left else []) + [f"arrow to a block that was never drawn: {x}" for x in pend]
    if c["missing"] > MAX_MISSING:
        bad.append(f"{c['missing']}% of the flow is missing, limit {MAX_MISSING}% (see 'gaps')")
    n, rows = Forks(w.index, w.spec).report()
    if n["open"]:
        bad.append(f"{n['open']} places where the path splits are not shown (see 'gaps')")
    bad += loose(w.spec)
    cmd_render(argparse.Namespace(only=None, landscape=a.landscape, canvas=a.canvas), w)
    print(splits(n))
    for x in alone(w.spec):
        print(x)
    if bad:
        die("NOT FINISHED\n - " + "\n - ".join(bad))
    n = [p["status"] for b in w.spec["boards"] for p in b["_proofs"]]
    print(f"FINISHED: {len(w.spec['boards'])} boards, {n.count('proven')} arrows proven, {n.count('inferred')} inferred. "
          f"Of the flow: {c['drawn']}% drawn, {c['grouped']}% inside wider blocks, {c['skipped']}% skipped on purpose, {c['missing']}% missing. "
          "Now look at the pictures.")
    if c["skipped"] > MAX_SKIPPED:
        print(f"Note: {c['skipped']}% was skipped on your word alone, so '{c['missing']}% missing' proves little. Read a sample of the skipped files "
              "and ask of each: does this run for an ordinary request, and does no block mention it? Then draw it, or name it in a block.")


def extras(x):
    x.add_argument("--landscape", action="store_true", help="also write every picture with the flow from left to right, in out/landscape/")
    x.add_argument("--canvas", action="store_true", help="also write out/REPO-board.html: all pictures on one board that you can drag and zoom")


def main():
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # so `show X | head` ends quietly
    p = argparse.ArgumentParser(prog="truearrow", description=__doc__)
    p.add_argument("-w", "--work", default="truearrow-work", help="folder for the index, the diagram and its history (truearrow-work)")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("setup", help="install the layout engine and font (npm)")
    x = s.add_parser("index", help="read a repo into a code graph")
    x.add_argument("repo"); x.add_argument("--include", nargs="*", help="only paths starting with these"); x.add_argument("--tests", action="store_true")
    x.add_argument("--graph", default="auto", help="auto (scip-python for Python, the TypeScript compiler for TypeScript and JavaScript, codegraph for the rest), any of those by name, graphify, or a JSON file of links")
    x = s.add_parser("find", help="search functions and classes by name; @name lists all with that decorator"); x.add_argument("name"); x.add_argument("--limit", type=int, default=25, help="how many to list (25)")
    x = s.add_parser("show", help="what a function uses and what uses it"); x.add_argument("name"); x.add_argument("-s", "--source", action="store_true")
    s.add_parser("services", help="outside services the code sets up: storage, databases, queues, logins and so on")
    x = s.add_parser("trace", help="chain of calls from A to B"); x.add_argument("a"); x.add_argument("b"); x.add_argument("--hops", type=int, default=12)
    x = s.add_parser("plan", help="save title, entries and list of boards"); x.add_argument("file")
    x = s.add_parser("put", help="add or replace one board, if it passes"); x.add_argument("file"); x.add_argument("--force", metavar="REASON")
    x = s.add_parser("tell", help="say in words what smaller branches inside a block do"); x.add_argument("file"); x.add_argument("--force", metavar="REASON")
    x = s.add_parser("gaps", help="what the flow uses that is not drawn"); x.add_argument("--limit", type=int, default=30, help="how many to list of each (30)"); x.add_argument("--board", help="only this picture's branches")
    x = s.add_parser("skip", help="leave code or one branch (FILE:LINE) out, with a reason"); x.add_argument("code"); x.add_argument("why", nargs="?", default=""); x.add_argument("--undo", action="store_true")
    x = s.add_parser("render", help="write the pictures"); x.add_argument("--only", nargs="*"); extras(x)
    s.add_parser("recheck", help="test the saved diagram again, after the code changed")
    extras(s.add_parser("finish", help="final gate, then write everything"))
    a = p.parse_args()
    if a.cmd == "setup":
        from .fonts import NODE
        raise SystemExit(subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=NODE).returncode)
    if a.cmd == "index":
        return cmd_index(a)
    if not (Path(a.work) / "index.json").exists():
        die(f"no index in {a.work}; run: truearrow -w {a.work} index <repo>")
    if a.cmd in ("plan", "put", "tell", "skip", "recheck") and fcntl:  # one writer at a time
        lock = open(Path(a.work) / ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
    w = Work(a.work)
    if a.cmd in ("put", "tell", "gaps", "skip", "render", "recheck", "finish") and not w.spec:
        die("save a plan first")
    globals()["cmd_" + a.cmd](a, w)
