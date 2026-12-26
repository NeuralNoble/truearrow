"""Prove a board against the code. No model is involved here.

A board is plain JSON (see SKILL.md). Every block names code that must exist and
every arrow must be shown true by the code graph or by lines the author cites.
Problems come back with the nearest real alternatives, so the author can fix them.
"""
from __future__ import annotations

import re

from .index import WEAK, hide, last
from .kinds import EITHER, KEEPS, KINDS, LEAVES, OUTSIDE, outside, shown
from .services import named

ARROWS = {"call", "return", "next", "shares", "registry", "outside", "inferred", "end"}
HOW = {"call": "called directly", "call-by-receiver": "called on an object whose type was worked out",
       "call-by-unique-name": "called by a name only one function has", "passed-as-value": "handed over as a callback, to run later",
       "runs-handed": "handed in from outside, and this line runs it"}
MAX_HOPS = 6
LIMITS = {"title": 34, "text": 110, "label": 30, "board": 40, "says": 120, "ends": 40, "forks": 90, "name": 40}


class Checker:
    def __init__(self, index, spec):
        self.ix, self.spec = index, spec

    # -- blocks -----------------------------------------------------------
    def scope(self, block, covers=False):
        """Symbols a block stands for, and a test for the lines it owns."""
        syms, bad = set(), []
        for ref in block.get("code", []) + (block.get("covers", []) if covers else []):
            hit = self.ix.find(ref)
            if not hit:
                bad.append(f"'{ref}' does not exist in the repo{self._near(ref)}")
            elif len(hit) > 1 and not re.search("[:/@]", ref):
                bad.append(f"'{ref}' is ambiguous: {', '.join(hit[:5])}")
            else:
                for h in hit:
                    syms |= self.ix.members(h)
        rng = block.get("lines")
        files = {self.ix.sym[s]["file"] for s in syms}

        def owns(rel, line):
            if rng:
                return rel in files and rng[0] <= line <= rng[1]
            return any(self.ix.sym[s]["file"] == rel and self.ix.sym[s].get("d", self.ix.sym[s]["a"]) <= line <= self.ix.sym[s]["b"] for s in syms)
        if rng and syms:
            f = next(iter(files))
            if len(files) != 1 or not any(self.ix.sym[s]["a"] <= rng[0] <= rng[1] <= self.ix.sym[s]["b"] for s in syms):
                bad.append(f"lines {rng} are not inside {block['code']} ({f})")
        return syms, owns, bad

    def _near(self, ref):
        end = re.split(r"[.:/]", ref)[-1].lower().strip("_")
        near = [i for n, ids in self.ix.byname.items() if end and (end in n.lower() or (len(n) > 4 and n.lower().strip("_") in end)) for i in ids]
        return f". Did you mean: {', '.join(sorted(near, key=len)[:4])}" if near else ""

    def blocks(self):
        return {f"{b['id']}.{k['id']}": (b, k) for b in self.spec["boards"] for k in b.get("blocks", [])}

    def key(self, board, ref):
        return ref if "." in ref else f"{board['id']}.{ref}"

    # -- one board --------------------------------------------------------
    def board(self, board):
        err, warn = [], []
        planned = {b["id"] for b in self.spec.get("plan", [])} | {b["id"] for b in self.spec["boards"]}
        all_blocks = self.blocks()
        ids = [b["id"] for b in board["blocks"]]
        if len(set(ids)) != len(ids) or "end" in ids:
            err.append("two blocks share an id, or one is called 'end'")
        for k, lim in (("title", LIMITS["board"]), ("says", LIMITS["says"])):
            if len(board.get(k, "")) > lim or not board.get(k):
                err.append(f"board {k} must be 1 to {lim} characters")
        for b in board["blocks"]:
            w = f"block {b['id']}"
            if b.get("kind", "step") not in KINDS:
                err.append(f"{w}: kind must be one of {sorted(KINDS)}")
            for k in ("title", "text", "name"):
                if len(b.get(k, "")) > LIMITS[k]:
                    err.append(f"{w}: {k} is {len(b[k])} characters, limit {LIMITS[k]}")
            if not b.get("title"):
                err.append(f"{w}: needs a title")
            if b.get("name") and b.get("code"):
                err.append(f"{w}: 'name' is for a service outside the code; a block with 'code' shows the name of that code")
            if outside(b):
                if b.get("code"):
                    err.append(f"{w}: a block of kind '{b['kind']}' stands outside the code, so it has no 'code'")
                if b["kind"] in EITHER and not b.get("name"):
                    err.append(f"{w}: name the code it stands for in 'code'. If it is a service outside the code, give its real name: \"name\": \"S3: uploads\"")
                continue
            if not b.get("code"):
                err.append(f"{w}: name the code it stands for in 'code', or make it kind 'external'")
                continue
            syms, _, bad = self.scope(b)
            bad += [x for x in self.scope({"code": b.get("covers", [])})[2]]
            err += [f"{w}: {x}" for x in bad]
            if b.get("kind") == "decision":
                rng, f = b.get("lines"), None
                if not rng:
                    err.append(f"{w}: a decision needs 'lines': [first, last] around the branch it shows")
                elif syms:
                    f = self.ix.sym[next(iter(syms))]["file"]
                    if not any(l in self.ix.branches.get(f, ()) for l in range(rng[0], rng[1] + 1)):
                        err.append(f"{w}: no branch starts in {f} lines {rng[0]}-{rng[1]}")
            elif syms and not bad and b.get("kind", "step") in KINDS and not shown(self.ix, syms, b.get("lines"), b.get("kind", "step")):
                err.append(f"{w}: nothing in {b['code']} shows a {b['kind']}. Name the code that does, or use kind 'store' or 'step'")
            for f in b.get("forks", []):
                if not isinstance(f, dict) or not f.get("at") or not isinstance(f["at"], list):
                    err.append(f'{w}: each of \'forks\' looks like {{"says": "...", "at": ["file.py:12", ...]}}')
                    continue
                for at in f["at"]:
                    c = self.cite(at)
                    if not c or not self.ix.line(*c).strip():
                        err.append(f"{w}: forks: {at} is no line of code")
                    elif not any(self.ix.sym[x]["file"] == c[0] and self.ix.sym[x]["a"] <= c[1] <= self.ix.sym[x]["b"]
                                 for x in syms | self.scope({"code": b.get("covers", [])})[0]):
                        err.append(f"{w}: forks: {at} is not in the block's code")
                if not 8 <= len(f.get("says", "")) <= LIMITS["forks"]:
                    err.append(f"{w}: forks: {f['at'][0]}: 'says' is {len(f.get('says', ''))} characters, not 8 to {LIMITS['forks']}")
            if len(syms) > 60 and b.get("kind") != "group":
                warn.append(f"{w}: stands for {len(syms)} functions; name fewer or make it kind 'group'")
        proofs, seen = [], set()
        for i, a in enumerate(board.get("arrows", [])):
            w = f"arrow {a.get('from')} -> {a.get('to')}"
            ends = []
            if (a.get("kind") == "end") != (a.get("to") == "end"):
                err.append(f"{w}: a path that stops goes \"to\": \"end\" and has kind 'end'")
                continue
            if a["to"] == "end":
                b = all_blocks.get(self.key(board, a["from"]))
                p, e = self.arrow(a, b[1], None) if b and b[0] is board else (None, "it must start at a block of this board")
                if not 3 <= len(a.get("ends", "")) <= LIMITS["ends"]:
                    e = f"say in 'ends' how it stops, in 3 to {LIMITS['ends']} characters"
                err.append(f"{w}: {e}") if e else proofs.append({"arrow": i, **p})
                continue
            for side in ("from", "to"):
                k = self.key(board, str(a.get(side, "")))
                if k in all_blocks:
                    ends.append(all_blocks[k][1])
                elif k.split(".")[0] in planned and k.split(".")[0] != board["id"]:
                    ends.append(None)
                else:
                    err.append(f"{w}: no block '{a.get(side)}'")
            if len(ends) < 2:
                continue
            k = (self.key(board, a["from"]), self.key(board, a["to"]))
            if k[0] == k[1]:
                err.append(f"{w}: starts and ends at the same block")
            if k in seen:
                err.append(f"{w}: drawn twice; use one arrow and one label")
            seen.add(k)
            if not any(x.split(".")[0] == board["id"] for x in k):
                err.append(f"{w}: neither end is on this board")
            if len(a.get("label", "")) > LIMITS["label"]:
                err.append(f"{w}: label is {len(a['label'])} characters, limit {LIMITS['label']}")
            if None in ends:
                proofs.append({"arrow": i, "status": "pending", "why": "the other board is not drawn yet"})
                continue
            p, e = self.arrow(a, *ends)
            if not e and a["kind"] == "call" and not (a.get("when") or a.get("label")):
                e = self.later(p, *ends)
            if e:
                err.append(f"{w}: {e}")
            else:
                proofs.append({"arrow": i, **p})
        used = {x for a in board.get("arrows", []) for x in (a.get("from"), a.get("to"))}
        used |= {k.split(".")[1] for o in self.spec["boards"] for a in o.get("arrows", []) for k in (self.key(o, a["from"]), self.key(o, a["to"])) if k.split(".")[0] == board["id"]}
        for b in ids:
            if b not in used:
                warn.append(f"block {b}: nothing leads to it or from it")
        return err, warn, proofs

    # -- one arrow --------------------------------------------------------
    @staticmethod
    def loc(v):
        m = re.match(r"^(.+):(\d+)$", str(v or ""))
        return (m[1], int(m[2])) if m else None

    def _file(self, rel):
        hits = [f for f in self.ix.byfile if f == rel or f.endswith("/" + rel)]
        return hits[0] if len(hits) == 1 else rel

    def cite(self, v):
        l = self.loc(v)
        return (self._file(l[0]), l[1]) if l else None

    def names_at(self, rel, line):
        """Symbols that really are used on a line, taken from the graph."""
        o = self.ix.owner(rel, line) or f"{rel}:"
        out = set()
        for s in {o, f"{rel}:"} | {i for i in self.ix.byfile.get(rel, ()) if self.ix.sym[i]["a"] <= line <= self.ix.sym[i]["b"]}:
            out |= {d for d, how, lines in self.ix.out.get(s, ()) if line in lines and how not in WEAK}
        return out

    def _ev(self, rel, line, note):
        return {"file": rel, "line": line, "code": hide(self.ix.line(rel, line).strip())[:160], "note": note}

    def arrow(self, a, A, B):
        kind = a.get("kind")
        if kind not in ARROWS:
            return None, f"kind must be one of {sorted(ARROWS)}"
        ea, eb = outside(A), bool(B) and outside(B)
        if (ea or eb) != (kind == "outside"):
            return None, f"arrows to or from a block outside the code ({', '.join(sorted(OUTSIDE))}, or a service with 'name' and no 'code'), and only those, are kind 'outside'"
        proof, e = self._try(a, A, B, ea, eb, kind, False)
        if e and any((x or {}).get("covers") for x in (A, B)):  # only fall back on folded-in helpers, and say so
            p2, e2 = self._try(a, A, B, ea, eb, kind, True)
            if not e2:
                proof, e = p2, None
                proof["helper"] = True
            elif re.search(r"is outside|are not inside|is not a line of", e):  # that end was fine through 'covers', so name what is left
                e = e2
        if e:
            return None, e
        when = []
        for at in a["when_at"] if isinstance(a.get("when_at"), list) else [a["when_at"]] if a.get("when_at") else []:
            c = self.cite(at)
            if not c:
                return None, "when_at must look like path/file.py:123"
            if c[1] not in self.ix.branches.get(c[0], ()):
                return None, f"when_at {at} is not the first line of a branch: {self.ix.line(*c).strip()[:80]!r}{self.ix.near_branch(*c)}"
            when.append(self._ev(*c, "the condition"))
        if a.get("when") and not when:
            return None, "'when' needs 'when_at' (the line of the if / while / except that decides it)"
        proof["status"] = "inferred" if kind == "inferred" else "proven"
        proof["evidence"] += when
        return proof, None

    def later(self, p, A, B):
        """A block that holds a function written in place shows work which doesn't run there, if it only hands that function over."""
        _, own, _ = self.scope(A)
        f, line = p["evidence"][0]["file"], p["evidence"][0]["line"]
        for d, how, lines in self.ix.out.get(self.ix.owner(f, line), ()):
            y = self.ix.sym[d]
            ran = [f"{self.ix.sym[s]['file']}:{l}" for s, h, ls in self.ix.inn.get(d, ()) for l in ls if h == "runs-handed"]
            if how == "passed-as-value" and ran and any(abs(l - line) < 4 for l in lines) and own(y["file"], y["a"]) and y["qual"].startswith(self.ix.sym[self.ix.owner(f, line)]["qual"] + "."):
                return (f"{A['id']} holds the code of {y['qual']}, which doesn't run there: this arrow only hands it over, and {ran[0]} runs it. A reader would think that "
                        f"the work of {A['id']} is done before {B['id']} starts. Either point {A['id']} at the line that hands it over and give {y['qual']} a block of its own, "
                        "reached by a 'call' arrow with a label such as \"runs during the save\", or put such a label on this arrow")
        return None

    def side(self, a, p):
        """For an arrow with a condition: must the test on that line hold (True) or fail (False) for it? Returns (True or False, the test),
        or None if the lines don't tell. Of several tests, the one whose own arm the arrow stands in says most."""
        if not p.get("evidence") or not a.get("when_at"):
            return None
        ev = p["evidence"][1 if a["kind"] == "next" and len(p["evidence"]) > 1 else 0]
        inside, got = lambda r: r and r[0] <= ev["line"] <= r[1], []
        for c in map(self.cite, a["when_at"] if isinstance(a["when_at"], list) else [a["when_at"]]):
            for line, kind, yes, yes_ends, no, no_ends, fn, loop, _ in self.ix.splits.get(c[0], ()) if c and c[0] == ev["file"] else ():
                if line == c[1] and kind == "if" and inside(fn) and ev["line"] > line:
                    arm = inside(yes) or inside(no)
                    if arm or yes_ends in ("returns", "raises") or no_ends in ("returns", "raises"):
                        got.append((not arm, bool(inside(yes)) if arm else yes_ends not in ("returns", "raises"), self.ix.asks(*c)))
        return min(got, key=lambda x: x[0])[1:] if got else None

    def _try(self, a, A, B, ea, eb, kind, covers):
        ends = []
        for blk, ext in ((A, ea), (B, eb or B is None)):
            syms, own, _ = self.scope(blk) if not ext else (set(), None, None)
            if not ext and not syms:
                return None, "one end has no valid code yet"
            if covers and blk and blk.get("covers"):
                s2, o2, _ = self.scope({"code": blk["covers"]})
                syms, own = syms | s2, (lambda f, l, p=own, q=o2: p(f, l) or q(f, l))
            ends += [syms, own]
        return getattr(self, "_" + kind)(a, A, B, *ends)

    def _hops(self, srcs, dsts, first, a, hops=4):
        p, at = [], srcs
        for ref in a.get("through", []) + [None]:  # named steps on the way, each reached from the one before
            goal = {m for h in self.ix.find(ref) for m in self.ix.members(h)} if ref else dsts
            leg = self.ix.path(at, goal, hops=hops, first=first)
            if not leg:
                return None
            p, at, first = p + leg, goal, None
        ev = [self._ev(self.ix.sym[s]["file"], l, f"{self.ix.sym[d]['qual']} is {HOW.get(how, how)}") for s, d, how, l in p]
        return {"evidence": ev, "through": [self.ix.sym[d]["qual"] for _, d, _, _ in p[:-1]]}

    def _call(self, a, A, B, fs, fown, ts, town):
        tops = {h for ref in A.get("code", []) for h in self.ix.find(ref)}
        inner_ = {t for t in fs & ts if t not in tops}  # B is written inside A's function: A hands it over or calls it
        if inner_ and not B.get("lines") and not tops & ts:
            fs = fs - inner_
        if fs & ts and not A.get("lines") and not B.get("lines"):
            return None, ("both blocks stand for the same code. Link the block that goes into detail from where this one is reached, "
                          "or narrow one of the two with 'lines'")
        at = self.cite(a.get("at"))
        if B.get("lines"):  # a piece of a function is reached when the function is
            inner = self.ix.owner(self.ix.sym[next(iter(ts))]["file"], B["lines"][0])
            outer = self.ix.owner(self.ix.sym[next(iter(fs))]["file"], (A.get("lines") or [at[1] if at else 0])[0])
            if inner in fs and outer in fs and inner != outer and self.ix.sym[inner]["kind"] == "func":
                fs, ts = {outer}, {inner}  # a function written inside the other one: the outer one hands it over or calls it
            elif inner in fs:
                return None, "both ends are inside one function: use kind 'next'"
        first = (lambda f, l: (f, l) == at) if at else (lambda f, l: fown(f, l)) if A.get("lines") else None
        if at and not fown(*at):
            return None, f"'at' {a['at']} is outside {A['id']}"
        if int(a.get("hops", 3)) > MAX_HOPS:
            return None, f"'hops' is at most {MAX_HOPS}: a longer chain is often a side route. Name the functions in between with 'through': [code, ...]"
        p = self._hops(fs, ts - fs or ts, first, a, 1 + int(a.get("hops", 3)))
        if p:
            return p, None
        for t in sorted(ts):  # a parameter is called here, and what was handed in for it is the other end
            for s, how, lines in self.ix.inn.get(t, ()):
                here = [l for l in lines if fown(self.ix.sym[s]["file"], l) and (not at or at == (self.ix.sym[s]["file"], l))] if how == "runs-handed" and s in fs else []
                if here:
                    by = [(self.ix.sym[x]["file"], ls[0], self.ix.sym[x]["qual"]) for x, h, ls in self.ix.inn.get(t, ()) if h == "passed-as-value"]
                    return {"evidence": [self._ev(self.ix.sym[s]["file"], here[0], f"runs {self.ix.sym[t]['qual']}, which was handed in")]
                            + [self._ev(f, l, f"{q} hands it over") for f, l, q in by[:1]], "through": []}, None
        if at and self.ix.path(fs, ts - fs or ts, hops=4):
            q = self.ix.path(fs, ts - fs or ts, hops=4)[0]
            return None, (f"nothing on {a['at']} leads to {B['id']}. The chain the graph sees starts at "
                          f"{self.ix.sym[q[0]]['file']}:{q[3]} ({self.ix.sym[q[1]]['qual']}); cite that if it is the one you mean, or use 'inferred'")
        for t in ts:
            for s, how, lines in self.ix.inn.get(t, ()):
                if s in fs and how == "one-of":
                    return None, (f"{self.ix.sym[s]['file']}:{lines[0]} calls {self.ix.sym[t]['qual']} or another function that fits the same type; "
                                  "which one is settled at run time. Use 'inferred', cite that line, and say in 'why' what makes it this one")
                if s in fs and how == "call-by-unique-name":
                    return None, (f"{self.ix.sym[s]['file']}:{lines[0]} calls something named {last(self.ix.sym[t]['qual'])}, but on what kind of object isn't known: only the "
                                  "name fits, and it may be a method from outside the repo. Read the line. If it is this one, use 'inferred' and say how you know")
        for ref in a.get("through", []):
            if not self.ix.find(ref):
                return None, f"'through' names '{ref}', which does not exist{self._near(ref)}"
        frm = sorted({self.ix.sym[s]["qual"] for t in ts for s, how, _ in self.ix.inn.get(t, ()) if s not in ts})[:6]
        to = sorted({self.ix.sym[d]["qual"] for s in fs for d, how, _ in self.ix.out.get(s, ()) if d not in fs})[:14]
        back = self.ix.path(ts, fs, hops=3)
        return None, (f"no chain of calls leads from {A['code']} to {B['code']}."
                      + (f" Only lines {A['lines'][0]}-{A['lines'][1]} were searched, because {A['id']} has 'lines'." if A.get("lines") else "")
                      + (" The call runs the other way: use kind 'return' or swap the ends." if back else "")
                      + f" {B['id']} is used by: {', '.join(frm) or 'nothing the graph can see'}."
                      + f" {A['id']} uses: {', '.join(to) or 'nothing'}."
                      + f" If the code looks {B['id']} up in a table (handlers, tools, plug-ins), use 'registry'. If both name an event, queue or file, use 'shares'. Else 'inferred'.")

    def _return(self, a, A, B, fs, fown, ts, town):
        p, e = self._call(a, B, A, ts, town, fs, fown)
        if e and B.get("lines"):  # it may also land on a later piece of the caller: the call stands above that piece, in the same function
            f = self.ix.sym[next(iter(ts))]["file"]
            o = self.ix.owner(f, B["lines"][0])
            top = self.ix.sym[o]["a"] if o else 0
            q, e2 = self._call(a, {**B, "lines": [top, B["lines"][0] - 1]}, A, ts, lambda x, l: x == f and top <= l < B["lines"][0] and self.ix.owner(x, l) == o, fs, fown) if o in ts and top < B["lines"][0] else (None, e)
            if not e2:
                p, e = q, None
                p["evidence"].append(self._ev(f, B["lines"][0], "goes on here after the call"))
        if e:
            return None, "a 'return' arrow runs from the code that was called back to its caller, and " + e
        for x in p["evidence"][:1]:
            x["note"] += "; the arrow shows what comes back"
        return p, None

    def _next(self, a, A, B, fs, fown, ts, town):
        c1, c2 = self.cite(a.get("at")), self.cite(a.get("to_at"))
        if not c1 or not c2:
            return None, "'next' needs 'at' and 'to_at': the two lines, in one function, where each step happens"
        o1, o2 = self.ix.owner(*c1), self.ix.owner(*c2)
        common = None
        if c1[0] == c2[0]:
            holds = [i for i in self.ix.byfile.get(c1[0], ()) if self.ix.sym[i]["kind"] == "func"
                     and self.ix.sym[i]["a"] <= min(c1[1], c2[1]) and max(c1[1], c2[1]) <= self.ix.sym[i]["b"]]
            common = min(holds, key=lambda i: self.ix.sym[i]["b"] - self.ix.sym[i]["a"]) if holds else None
        if not common:
            return None, f"at ({o1}) and to_at ({o2}) are not inside one function"

        def runs_in(c):  # the function whose run reaches this line. A line that starts `def f` is run by the function around it
            o = self.ix.owner(*c)
            while o and self.ix.sym[o]["kind"] == "func" and self.ix.sym[o].get("d", self.ix.sym[o]["a"]) <= c[1] <= self.ix.sym[o]["n"] and o != common:
                o = min((i for i in self.ix.byfile[c[0]] if i != o and self.ix.sym[i]["a"] <= self.ix.sym[o]["a"] and self.ix.sym[o]["b"] <= self.ix.sym[i]["b"]),
                        key=lambda i: self.ix.sym[i]["b"] - self.ix.sym[i]["a"], default=None)
            return o
        r1, r2 = runs_in(c1), runs_in(c2)
        if common and self.ix.sym[common]["n"] in (c1[1], c2[1]) and c1[1] != c2[1]:  # from the line `def f` into f
            r1, r2 = (None, common) if c1[1] == self.ix.sym[common]["n"] else (common, None)
        if r1 != r2:
            deep = r2 if r2 and r2 != common or r1 is None else r1
            who = self.ix.sym[deep]["qual"]
            ran = [f"{self.ix.sym[s]['file']}:{l}" for s, how, ls in self.ix.inn.get(deep, ()) for l in ls if how in ("runs-handed", "call", "call-by-receiver")]
            return None, (f"the two lines don't run one after the other: one of them is inside {who}, which only runs when it is called"
                          + (f" (on {', '.join(ran[:3])})" if ran else "") + ". Draw a 'call' arrow from the block that hands it over or runs it, "
                          "labelled with when that is, and a 'return' arrow from it to where the caller goes on")
        for who, c, syms, owns in ((A, c1, fs, fown), (B, c2, ts, town)):
            if who.get("lines") and owns(*c):
                continue
            named = self.names_at(*c)
            inside = common not in syms and any(self.ix.path({n}, syms, hops=3) for n in named)
            if not (named & syms or inside or (owns(*c) and common in syms)):
                return None, (f"{c[0]}:{c[1]} does not run {who['id']} ({who['code']}); that line uses: "
                              f"{', '.join(self.ix.sym[n]['qual'] for n in named) or 'nothing known'}: {self.ix.line(*c).strip()[:90]!r}")
        fwd = c1[1] <= c2[1]
        if not fwd:
            loops = [l for l in self.ix.loops.get(c1[0], ()) if l[0] <= c2[1] and c1[1] <= l[1]]
            if not loops:
                return None, "to_at comes before at and no loop holds both lines, so B does not follow A"
        for line, what, yes, yes_ends, no, no_ends, fn, loop, _ in self.ix.splits.get(c1[0], ()) if fwd and c1[1] != c2[1] else ():
            in_ = lambda r, c: bool(r) and r[0] <= c[1] <= r[1] and c[1] > line
            for arm, stops in ((yes, yes_ends), (no, no_ends)):
                again = loop and loop[0] < c1[1] and c2[1] <= loop[1]
                if in_(arm, c1) and not in_(arm, c2) and (stops in ("returns", "raises") or stops in ("breaks", "continues") and what != "case" and loop and c2[1] <= loop[1]):
                    return None, (f"the two lines never both run: {c1[0]}:{c1[1]} is in the arm of line {line} ({self.ix.line(c1[0], line).strip()[:60]!r}), which leaves with a "
                                  f"{stops[:-1]} before {c2[0]}:{c2[1]}. Start the arrow at the block that decides, with 'when'")
                if what == "if" and arm is yes and in_(yes, c1) and in_(no, c2) and not again:
                    return None, f"the two lines never both run: they are the two arms of line {line} ({self.ix.line(c1[0], line).strip()[:60]!r}). Start the arrow at the block that decides, with 'when'"
            if what == "case" and in_(yes, c1) and not again:
                for l2, w2, y2, *_ in self.ix.splits.get(c1[0], ()):
                    if w2 == "case" and l2 == yes[1] + 1 and in_(y2, c2) and (yes_ends or not c1[0].endswith((".js", ".ts", ".tsx", ".jsx", ".mjs", ".c", ".cpp", ".cc", ".java"))):
                        return None, f"the two lines never both run: line {line} and line {l2} start two cases of one choice. Start the arrow at the block that decides, with 'when'"
        q = self.ix.sym[common]["qual"]
        ev = [self._ev(*c1, f"step 1, in {q}"), self._ev(*c2, "step 2, later in the same function" if fwd else "step 2, on the next time round the loop")]
        return {"evidence": ev, "through": [], "loop": not fwd}, None

    def _shares(self, a, A, B, fs, fown, ts, town):
        c1, c2, v = self.cite(a.get("at")), self.cite(a.get("to_at")), a.get("via", "")
        if not c1 or not c2 or not v:
            return None, "'shares' needs 'via' (the queue, file, field or event both sides name), 'at' (writer) and 'to_at' (reader)"
        for who, c, owns in ((A, c1, fown), (B, c2, town)):
            if not owns(*c):
                return None, f"{c[0]}:{c[1]} is outside {who['id']} ({who['code']})"
            if not re.search(rf"(?<![A-Za-z0-9]){re.escape(v)}(?![A-Za-z0-9])", self.ix.line(*c)):
                return None, f"{c[0]}:{c[1]} does not mention '{v}': {self.ix.line(*c).strip()[:90]!r}"
        return {"evidence": [self._ev(*c1, f"writes {v}"), self._ev(*c2, f"reads {v}")], "through": [v]}, None

    def _registry(self, a, A, B, fs, fown, ts, town):
        c1, c2, v = self.cite(a.get("at")), self.cite(a.get("to_at")), a.get("via", "")
        if not c1 or not c2 or not v:
            return None, ("'registry' needs 'via' (the table's name), 'at' (the line in A that reads it) and 'to_at' (the line that puts B in it: "
                          "the decorator above B, or the call that registers it)")
        if v in ("self", "this", "cls"):
            return None, f"'via' must name the table itself, such as {v}.handlers: '{v}' stands on almost every line of a class"
        has = lambda text: re.search(rf"(?<![A-Za-z0-9_]){re.escape(v)}(?![A-Za-z0-9_])", text)
        if not fown(*c1) or not has(self.ix.line(*c1)):
            return None, f"{c1[0]}:{c1[1]} is not a line of {A['id']} that reads {v}: {self.ix.line(*c1).strip()[:90]!r}"
        text, names = self.ix.line(*c2), set(re.findall(r"[A-Za-z_]\w*", self.ix.line(*c2)))
        above = [s for s in ts if self.ix.sym[s]["file"] == c2[0] and self.ix.sym[s].get("d", 0) <= c2[1] <= self.ix.sym[s]["n"] and "d" in self.ix.sym[s]]
        mine = above or [s for s in ts if last(self.ix.sym[s]["qual"]) in names
                         or last(self.ix.sym[s]["qual"]) in ("__init__", "constructor") and self.ix.sym[s]["qual"].split(".")[-2] in names]
        if not mine:
            return None, f"{c2[0]}:{c2[1]} neither stands above {B['id']} nor names it: {text.strip()[:90]!r}"
        by, n = None, c2[1]
        while n > 0 and not has(self.ix.line(c2[0], n)) and self.ix.line(c2[0], n)[:1] in " \t})]":  # an entry of a table written over several lines
            n -= 1
        if not has(self.ix.line(c2[0], n)):  # or a helper puts it there
            by = next((s for x in sorted(names) for s in self.ix.byname.get(x, ()) if s not in ts and
                       any(has(self.ix.line(self.ix.sym[s]["file"], l)) for l in range(self.ix.sym[s]["a"], self.ix.sym[s]["b"] + 1))), None)
            if not by:
                return None, f"nothing on {c2[0]}:{c2[1]} puts anything in {v}: {text.strip()[:90]!r}"
        ev = [self._ev(*c1, f"looks it up in {v}")] + ([self._ev(self.ix.sym[by]["file"], next(l for l in range(self.ix.sym[by]["a"], self.ix.sym[by]["b"] + 1)
              if has(self.ix.line(self.ix.sym[by]["file"], l))), f"{self.ix.sym[by]['qual']} fills {v}")] if by else [])
        return {"evidence": ev + [self._ev(*c2, f"puts {self.ix.sym[sorted(mine)[0]]['qual']} in {v}")], "through": [v]}, None

    def _outside(self, a, A, B, fs, fown, ts, town):
        c = self.cite(a.get("at"))
        own = fown or town
        if not own:
            return None, "both ends stand outside the code, so nothing here can prove it. Start from the block that the code talks to"
        if not c or not own(*c):
            return None, "'outside' needs 'at': the line, inside the code end, where data leaves or enters the program"
        far = B if outside(B) else A
        kind, words = far["kind"], far.get("name", "")
        ev = [self._ev(*c, "where it leaves or enters the program")]
        if words:
            hit = named(self.ix, words, kind)
            here = [x for x in hit[1] if x[0] == c[0]] if hit else []
            near = kind not in EITHER or any(self.ix.line(c[0], n) and re.search(KINDS[kind][3], self.ix.line(c[0], n), re.I) for n in range(max(1, c[1] - 6), c[1] + 7))
            if hit and (here or near):  # the service is set up in this file, or elsewhere and this line shows one of its kind
                ev.append(self._ev(*(here or hit[1])[0], f"{hit[0]} is set up here"))
            elif not any(re.search(rf"(?<![A-Za-z0-9]){re.escape(x)}(?![A-Za-z0-9])", "\n".join(self.ix.text(c[0])), re.I)
                         for x in re.findall(r"\w{2,}", words.split(":")[0])):
                return None, (f"nothing in {c[0]} speaks of '{words.split(':')[0]}'. Run 'services' to see which ones the code sets up, "
                              "or use kind 'service' without 'name'")
            elif not near:
                return None, f"nothing near {a['at']} shows that '{words}' is a {kind}: cite the line that does, or use kind 'service'"
            return {"evidence": ev, "through": []}, None
        near = [i for i in self.ix.byfile.get(c[0], ()) if self.ix.sym[i]["a"] <= c[1] <= self.ix.sym[i]["b"]]
        if KINDS[kind][3] and not shown(self.ix, near[:1], [max(1, c[1] - 6), c[1] + 6], kind):
            return None, f"nothing near {a['at']} shows a {kind}: cite the line that does, or use kind 'service' or 'external'"
        return {"evidence": ev, "through": []}, None

    def _end(self, a, A, B, fs, fown, ts, town):
        c = self.cite(a.get("at"))
        if not c or not fown(*c):
            return None, "'end' needs 'at': the line, inside the block, where the path stops"
        o = self.ix.sym[self.ix.owner(*c)]
        if not LEAVES.search(self.ix.line(*c)) and c[1] < o["b"] - 1 and not self.ix.halts(*c):
            return None, f"the path does not stop at {a['at']}: {self.ix.line(*c).strip()[:80]!r}. Cite the return, raise, break or last line"
        return {"evidence": [self._ev(*c, "the path stops here")], "through": []}, None

    def _inferred(self, a, A, B, fs, fown, ts, town):
        c = self.cite(a.get("at"))
        if not c or not (fown(*c) or town(*c)):
            return None, "'inferred' needs 'at': the closest real line, inside one of the two ends"
        if len(a.get("why", "")) < 20:
            return None, "'inferred' needs 'why': one sentence on what the code cannot show and why you believe the link"
        if B is not None and B.get("kind") not in KEEPS and fown(*c):  # the graph knows what could run on that line: is it one of those?
            could = {d for s in fs for d, how, lines in self.ix.out.get(s, ()) if how == "one-of" and c[1] in lines and self.ix.sym[s]["file"] == c[0]}
            names = {last(self.ix.sym[d]["qual"]) for d in could}
            if could and not could & ts and not any(last(self.ix.sym[t]["qual"]) in names for t in ts):
                return None, f"{a['at']} runs one of {', '.join(sorted(self.ix.sym[d]['qual'] for d in could)[:5])}, and none of them is in {B['id']} ({B['code']})"
        if self.ix.path(fs, ts, hops=1):
            return None, "the graph can prove this one: use kind 'call'"
        return {"evidence": [self._ev(*c, "closest line")], "through": [], "why": a["why"]}, None
