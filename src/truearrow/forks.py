"""Where does the path split, and does the diagram say so?

Code asks thousands of small questions, and most only pick a value. So each one is put in one of three groups, by this rule:

  path    the answer changes which block comes next. One arm runs code of another block or reaches something outside, or
          leaves early (return, raise, break, continue) past that, or it is a loop around it, or it catches an error
          from it. In a block's own code (not the helpers it covers) an arm that raises an error, that leaves early past
          any work of this repo, and a `while` around such work count too.
  inside  the answer changes which helper runs, but the path stays in the same block.
  small   the answer changes a value and nothing else.

Code in a 'group' block (many similar things drawn as one, like a folder of tools) is not judged: no single path runs there.

What this cannot see: a branch that only sets a flag or picks a return value which other code acts on later.

Every path split must be drawn (an arrow whose `when_at` is that line, or that goes round that loop), told (listed in a
block's `forks`, which readers see), or left out with a reason (`skip FILE:LINE "why"`). The other two are counted and shown.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .check import Checker
from .kinds import KEEPS

SMALL_FUNCTION = 12


class Forks:
    def __init__(self, index, spec):
        self.ix, self.spec, self.ck = index, spec, Checker(index, spec)
        first = (spec.get("plan") or [{}])[0].get("id")
        self.blocks = defaultdict(set)      # function -> blocks it belongs to
        self.own = defaultdict(set)         # function -> blocks that name it in `code`
        self.parts = defaultdict(list)      # file -> (block, first line, last line) for blocks that are part of a function
        self.groups, self.quiet, self.overview = set(), set(), {f"{b['id']}.{k['id']}" for b in spec["boards"] if b["id"] == first for k in b["blocks"]}
        for b in spec["boards"]:
            for k in b["blocks"]:
                name = f"{b['id']}.{k['id']}"
                if k.get("kind") == "group":
                    self.groups.add(name)
                if b["id"] == first and k.get("kind") in KEEPS:
                    self.quiet.add(name)     # a data block on the overview is used by nearly everything, so reaching it says nothing
                for key in ("code", "covers"):
                    for ref in k.get(key, []):
                        for h in index.find(ref):
                            for m in index.members(h):
                                self.blocks[m].add(name)
                                if key == "code":
                                    self.own[m].add(name)
                                    if k.get("lines"):
                                        self.parts[index.sym[m]["file"]].append((name, *k["lines"]))
        self.skipped, self.left = set(), {}
        for s in spec.get("skip", []):
            if self.ck.loc(s["code"]):
                self.left[self.ck.cite(s["code"])] = s["why"]
            else:
                self.skipped |= {m for h in index.find(s["code"]) for m in index.members(h)}
        self.told, self.drawn, self.rounds, self.leaves = {}, {}, defaultdict(set), defaultdict(list)
        for b in spec["boards"]:
            for k in b["blocks"]:
                for f in k.get("forks", []):
                    for at in f["at"]:
                        if self.ck.cite(at):
                            self.told[self.ck.cite(at)] = (f"{b['id']}.{k['id']}", f["says"])
            for a in b.get("arrows", []):
                if a["kind"] == "outside" and self.ck.cite(a.get("at")):
                    f, l = self.ck.cite(a["at"])
                    self.leaves[f].append((l, a["to"] if "." in a["to"] else f"{b['id']}.{a['to']}"))
                c, d = self.ck.cite(a.get("at")), self.ck.cite(a.get("to_at"))
                for w in a["when_at"] if isinstance(a.get("when_at"), list) else [a.get("when_at")]:
                    if self.ck.cite(w):
                        self.drawn[self.ck.cite(w)] = f"{b['id']}: {a['from']} -> {a['to']}"
                if c and d and a["kind"] == "next" and c[1] > d[1]:
                    self.rounds[c[0]].add((d[1], c[1]))
        self._reach, self._lines = {}, {}

    def reach(self, f, depth=0):
        """Blocks a call to f leads into, straight or through small functions nobody drew."""
        if f in self.blocks:
            return self.own.get(f, set())    # a helper folded into a block is shared by many; running it is not going there
        y = self.ix.sym[f]
        if depth > 2 or f in self.skipped or y["kind"] != "func" or y["b"] - y["a"] >= SMALL_FUNCTION:
            return set()
        if f not in self._reach:
            self._reach[f] = set()
            self._reach[f] = {b for d, how, _ in self.ix.out.get(f, ()) if how not in ("inherits", "unsure") for b in self.reach(d, depth + 1)}
        return self._reach[f]

    def runs(self, rel):
        """line -> (blocks entered there, does it call anything in the repo)"""
        if rel not in self._lines:
            u = defaultdict(set)
            for s in self.ix.byfile.get(rel, ()):
                for d, how, lines in self.ix.out.get(s, ()):
                    if how not in ("inherits", "unsure") and d != s and (d in self.own or d not in self.skipped) and self.ix.sym[d]["kind"] == "func":
                        for l in lines:
                            u[l] |= self.reach(d) - self.groups - self.quiet
            for name, a, _ in self.parts.get(rel, ()):
                u[a].add(name)
            for l, to in self.leaves.get(rel, ()):
                u[l].add(to)
            self._lines[rel] = dict(u)
        return self._lines[rel]

    def here(self, rel, line):
        """Blocks a line belongs to: those of its function, but a block that is only part of it must hold the line."""
        o = self.ix.owner(rel, line)
        part = {n for n, a, b in self.parts.get(rel, ()) if not a <= line <= b}
        return self.blocks.get(o, set()) - part or self.blocks.get(o, set())  # between the parts: still the reader's business

    def judge(self, rel, split):
        """('path' | 'inside' | 'small', what happens, blocks it leads to)"""
        line, kind, yes, yes_ends, no, no_ends, fn, loop, tried = split
        near, runs = self.here(rel, line), self.runs(rel)
        if kind == "case" and yes_ends == "breaks" and not rel.endswith(".py"):
            yes_ends = None  # it only leaves the switch

        def to(r, arm=False):
            out = set()
            for l, blocks in runs.items():
                if r and r[0] <= l <= r[1] and not (arm and l == line and kind != "choice") and not blocks & near:
                    out |= blocks
            return out
        if kind == "error" and to(tried):
            return "path", "an error is caught", to(tried)
        if kind == "loop" and to(yes, True):
            return "path", "goes round again", to(yes, True)
        if kind not in ("error", "loop"):
            for arm, word in ((yes, "if so"), (no, "if not")):
                if to(arm, True):
                    return "path", f"{word}, goes on", to(arm, True)
            end = max(r[1] for r in (yes, no) if r)
            for ends, word in ((yes_ends, "if so"), (no_ends, "if not")):
                if ends in ("returns", "raises") and to([end + 1, fn[1]]):
                    return "path", f"{word}, {'stops here' if ends == 'returns' else 'fails here'}", to([end + 1, fn[1]])
                if ends in ("breaks", "continues") and to(loop):
                    return "path", f"{word}, {'leaves the loop' if ends == 'breaks' else 'skips to the next round'}", to(loop)
        if self.ix.owner(rel, line) in self.own:  # in a block's own code, giving up or going round is news too
            calls = lambda a, b: any(a <= l <= b for l in runs)
            if kind == "loop" and re.search(r"\bwhile\b|\bfor\s*\(\s*;\s*;", self.ix.line(rel, line)) and calls(*yes):
                return "path", "goes round again", set()
            for ends, word in ((yes_ends, "if so"), (no_ends, "if not")) if kind != "loop" else ():
                end = max(r[1] for r in (yes, no) if r)
                if ends == "raises":
                    return "path", f"{word}, fails here", set()
                if ends == "returns" and calls(end + 1, fn[1]):
                    return "path", f"{word}, stops here", set()
                if ends in ("breaks", "continues") and loop and calls(end + 1, loop[1]):
                    return "path", f"{word}, {'leaves the loop' if ends == 'breaks' else 'skips to the next round'}", set()
        rows = [r for r in (yes, no) if r]
        if any(l != line and any(r[0] <= l <= r[1] for r in rows) for l in runs) or yes_ends or no_ends:
            return "inside", "", set()
        return "small", "", set()

    def report(self):
        """How many splits of each group, and one row for every path split: where, whose, what happens, how it is shown."""
        n, rows = Counter(), {}
        for rel in sorted({self.ix.sym[s]["file"] for s in self.blocks}):
            best = {}
            for split in self.ix.splits.get(rel, ()):  # a line can ask two questions; the weightier one counts
                got = (*self.judge(rel, split), split)
                if ("small", "inside", "path").index(got[0]) >= ("small", "inside", "path").index(best.get(split[0], got)[0]):
                    best[split[0]] = got
            for line, (group, what, to, split) in sorted(best.items()):
                at, near = (rel, line), self.here(rel, line)
                if not near:
                    continue
                if near <= self.groups:
                    n["in groups"] += 1
                    continue
                loop = split[1] == "loop" and any(line <= d and c <= split[2][1] for d, c in self.rounds.get(rel, ()))
                state = "told" if at in self.told else "drawn" if at in self.drawn or loop else "left out" if at in self.left else "open"
                if state != "open":
                    group = "path"           # the author saw a reason to show it
                n[group] += 1
                if group != "path":
                    continue
                o = self.ix.owner(*at)
                part = {b for b, a, z in self.parts.get(rel, ()) if a <= line <= z}
                named = sorted((part or self.own.get(o, set()) & near) - self.groups, key=lambda b: (b in self.overview, b))
                mine = named or sorted(near - self.groups, key=lambda b: (b in self.overview, b))
                if state == "open" and not named:
                    state = "listed"         # in a helper folded into the block: readers see it listed, without words
                n[state] += 1
                rows[at] = {"at": f"{rel}:{line}", "block": self.told[at][0] if state == "told" else mine[0], "state": state, "what": what,
                            "to": sorted(to - self.overview, key=lambda b: (b.split(".")[0] != mine[0].split(".")[0], b)) or sorted(to), "code": self.ix.asks(*at),
                            "words": self.told.get(at, (0, ""))[1] or self.left.get(at, "") or self.drawn.get(at, "")}
        for at, (block, says) in self.told.items():  # a sentence about a line that is no branch is shown all the same
            if at not in rows and at[0] in self.ix.byfile:
                rows[at] = {"at": f"{at[0]}:{at[1]}", "block": block, "state": "told", "what": "", "to": [], "code": self.ix.asks(*at), "words": says}
        return n, list(rows.values())
