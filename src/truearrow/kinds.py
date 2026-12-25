"""What a block can be, how it looks, and what the code must show before it may look like that."""
from __future__ import annotations

import re

# kind: (words for the key, look, icon, pattern the block's own code must contain)
KINDS = {
    "step": ("step", "step", None, None),
    "decision": ("choice", "decision", None, None),
    "tool": ("tool", "step", "tool", r"tool"),
    "timer": ("runs on a clock", "step", "timer", r"cron|sched|timer|timeout|interval|sleep|heartbeat|every_|next_run|nextRun"),
    "group": ("several similar things", "group", None, None),
    "database": ("database", "database", None, r"sqlite|\bsql\b|\bselect\b.+\bfrom\b|insert\s+into|\bdb\b|_db\b|\bDb\b|database|postgres|mysql|mongo|redis|prisma|kysely"),
    "file": ("file", "file", None, r"\bopen\(|read_text|write_text|read_bytes|write_bytes|\bfs\b|readFile|writeFile|appendFile|\.jsonl?\b|\.md\b|\.ya?ml\b|\.toml\b|atomic_write"),
    "queue": ("queue", "store", "queue", r"queue|mailbox|deque|enqueue|put_nowait"),
    "store": ("kept data", "store", None, None),
    "person": ("person", "external", "person", None),
    "model": ("AI model", "external", "model", r"model|\bllm|_llm|stream|provider|completion|\bchat\b|\binfer(ence)?\b|prompt"),
    "service": ("outside service", "external", "service", None),
    "external": ("outside the program", "external", None, None),
}
OUTSIDE = {"external", "person", "model", "service"}      # stands outside the code
KEEPS = {"store", "database", "file", "queue"}            # holds data, so nothing has to follow it
LEAVES = re.compile(r"\b(return|raise|throw|break|continue|exit|abort|reject)\b")


def look(kind):
    return KINDS.get(kind, KINDS["step"])[1]


def shown(index, syms, lines, kind):
    """The line that shows a block really is a database, a queue and so on, or None."""
    pat = KINDS[kind][3]
    if not pat:
        return True
    pat = re.compile(pat, re.I)
    near = sorted(d for s in syms for d, how, at in index.out.get(s, ()) if how not in ("inherits", "unsure", "one-of")
                  and index.sym[d]["kind"] == "func" and (not lines or any(lines[0] <= l <= lines[1] for l in at)))
    for s in sorted(syms) + near:  # its own lines first, then the functions it calls
        y = index.sym[s]
        a, b = (lines if s in syms else None) or (y["a"], min(y["b"], y["a"] + 1500))
        for n in range(a, b + 1):
            t = index.line(y["file"], n)
            if pat.search(t) and not re.match(r"\s*(#|//|\*|/\*)", t):
                return y["file"], n
    return None


def _p(d, **k):
    return f'<path d="{d}" ' + " ".join(f'{a.replace("_", "-")}="{v}"' for a, v in k.items()) + "/>"


# drawn for this project on a 16 x 16 grid, plain outlines
ICONS = {
    "person": _p("M8 8a3 3 0 1 0 0-6a3 3 0 0 0 0 6zM2.5 14.5c0-3 2.4-5 5.5-5s5.5 2 5.5 5"),
    "model": _p("M4 4h8v8H4zM6.5 6.5h3v3h-3zM6 4V1.5M10 4V1.5M6 14.5V12M10 14.5V12M4 6H1.5M4 10H1.5M14.5 6H12M14.5 10H12"),
    "service": _p("M4.5 12.5h7a2.8 2.8 0 0 0 .5-5.5a4 4 0 0 0-7.7-.6A3.1 3.1 0 0 0 4.5 12.5z"),
    "tool": _p("M13.8 4.2l-2.3 2.3l-2-2l2.3-2.3a3.8 3.8 0 0 0-5 4.8L2.2 11.6a1.6 1.6 0 0 0 2.2 2.2L9 9.2a3.8 3.8 0 0 0 4.8-5z"),
    "timer": _p("M8 14.2A6.2 6.2 0 1 0 8 1.8a6.2 6.2 0 0 0 0 12.4zM8 4.6V8l2.4 1.6"),
    "queue": _p("M1.2 5.5h3.4v5H1.2zM6.3 5.5h3.4v5H6.3zM11.4 5.5h3.4v5h-3.4z"),
}


def outline(kind, w, h):
    """The shape of a block, as SVG with class box."""
    k = look(kind)
    if k == "decision":
        return f'<path class="box" d="M10 0H{w - 10}L{w} 10V{h - 10}L{w - 10} {h}H10L0 {h - 10}V10Z"/>'
    if k == "database":
        r = 6
        return (f'<path class="box" d="M0 {r}A{w / 2} {r} 0 0 1 {w} {r}V{h - r}A{w / 2} {r} 0 0 1 0 {h - r}Z"/>'
                f'<path class="lid" d="M0 {r}A{w / 2} {r} 0 0 0 {w} {r}"/>')
    if k == "file":
        c = 13
        return (f'<path class="box" d="M4 0H{w - c}L{w} {c}V{h - 4}Q{w} {h} {w - 4} {h}H4Q0 {h} 0 {h - 4}V4Q0 0 4 0Z"/>'
                f'<path class="lid" d="M{w - c} 0V{c}H{w}"/>')
    if k == "end":
        return f'<rect class="box" width="{w}" height="{h}" rx="{h / 2}"/>'
    return f'<rect class="box" width="{w}" height="{h}" rx="7"/>' + (f'<path class="lid" d="M0 6H{w}"/>' if kind == "store" else "")


def above(kind):
    """Room a shape or its icon needs above the title, and below the last line."""
    return (18 if KINDS.get(kind, KINDS["step"])[2] else 0) + (8 if kind == "database" else 0), 4 if kind == "database" else 0
