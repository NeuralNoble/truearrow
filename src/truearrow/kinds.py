"""What a block can be, how it looks, and what the code must show before it may look like that."""
from __future__ import annotations

import re

# kind: (words for the key, look, icon, pattern the block's own code must contain)
KINDS = {
    "step": ("step", "step", None, None),
    "decision": ("decision", "decision", None, None),
    "tool": ("tool", "step", "tool", r"tool"),
    "timer": ("timer or schedule", "step", "timer", r"cron|sched|timer|timeout|interval|sleep|heartbeat|every_|next_run|nextRun"),
    "group": ("group of similar parts", "group", None, None),
    "function": ("cloud function", "step", "function", r"lambda_handler|functions_framework|\bon(Request|Call|Schedule|ObjectFinalized|DocumentCreated)\b|APIGateway\w*(Event|Handler)|\bhandler\b.*\bevent\b|\bevent, ?context\b"),
    "server": ("server or container", "step", "server", r"\blisten\(|\bserve\b|serve_forever|uvicorn|HTTPServer|createServer|\bexpress\(|FastAPI\(|Flask\(|docker|container|kubernetes|\bk8s\b"),
    "database": ("database", "database", "database", r"sqlite|\bsql\b|\bselect\b.+\bfrom\b|insert\s+into|\bdb\b|_db\b|\bDb\b|database|postgres|mysql|mongo|redis|prisma|kysely|dynamo|\b[Tt]able\b.*\.(get|put|update|delete|query)"),
    "storage": ("file storage", "store", "storage", r"\bs3\b|\bs3_|bucket|blob|object_?storage|(put|get|upload|download)_?(object|file)"),
    "file": ("file", "file", "file", r"\bopen\(|read_text|write_text|read_bytes|write_bytes|\bfs\b|readFile|writeFile|appendFile|\.jsonl?\b|\.md\b|\.ya?ml\b|\.toml\b|atomic_write"),
    "queue": ("queue", "store", "queue", r"queue|mailbox|deque|enqueue|put_nowait|\bsqs\b|\bsns\b|pubsub|kafka"),
    "store": ("stored data", "store", None, None),
    "api": ("API, takes requests", "step", "api", r"\broutes?\b|router|endpoint|\.(get|post|put|delete|patch)\(\s*[\"'`]/|gateway|do_(GET|POST)|requestContext|\bevent(\.|\[[\"'])(body|headers|httpMethod|pathParameters|queryStringParameters)\b"),
    "login": ("login", "step", "login", r"log_?in|sign_?in|auth(?!or)|oauth|\bjwt\b|password|session_token|cognito"),
    "secrets": ("secrets", "store", "secrets", r"secret|credential|keyring|key_?vault|\bvault\b|api_?key|parameter_?store"),
    "person": ("person", "external", "person", None),
    "model": ("AI model", "external", "model", r"model|\bllm|_llm|stream|provider|completion|\bchat\b|\binfer(ence)?\b|prompt"),
    "service": ("outside service", "external", "service", None),
    "external": ("outside the program", "external", None, None),
}
OUTSIDE = {"external", "person", "model", "service"}      # stands outside the code
# These stand for code of the repo if the block names some, and for a service outside it if not. Such a service needs its real name.
EITHER = {"function", "server", "database", "storage", "queue", "api", "timer", "login", "secrets"}
KEEPS = {"store", "database", "file", "queue", "storage", "secrets"}            # holds data, so nothing has to follow it


def outside(block):
    kind = block.get("kind", "step")
    return kind in OUTSIDE or kind in EITHER and not block.get("code")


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
        a, b = (lines if s in syms else None) or (y.get("d", y["a"]), min(y["b"], y["a"] + 1500))
        for n in range(a, b + 1):
            t = index.line(y["file"], n)
            if pat.search(t) and not re.match(r"\s*(#|//|\*|/\*)", t):
                return y["file"], n
    return None


def _p(d, **k):
    return f'<path d="{d}" ' + " ".join(f'{a.replace("_", "-")}="{v}"' for a, v in k.items()) + "/>"


# drawn for this project on a 24 x 24 grid: plain signs for a kind of thing, never the logo of a company
ICONS = {
    "function": _p("M13.2 2.8L5 13.6h5.6l-1.2 7.6L18.6 10H12.5z"),
    "server": _p("M5.5 3.8h13a1.7 1.7 0 0 1 1.7 1.7v3.6a1.7 1.7 0 0 1-1.7 1.7h-13a1.7 1.7 0 0 1-1.7-1.7V5.5a1.7 1.7 0 0 1 1.7-1.7zM5.5 13.2h13a1.7 1.7 0 0 1 1.7 1.7v3.6a1.7 1.7 0 0 1-1.7 1.7h-13a1.7 1.7 0 0 1-1.7-1.7v-3.6a1.7 1.7 0 0 1 1.7-1.7zM7.4 7.3h.01M7.4 16.7h.01M11.5 7.3h5.2M11.5 16.7h5.2"),
    "storage": _p("M4 6.6l2 12.1c.2 1.2 2.9 2.1 6 2.1s5.8-.9 6-2.1l2-12.1M4 6.4a8 2.8 0 1 0 16 0a8 2.8 0 1 0-16 0z"),
    "database": _p("M4.8 5.8a7.2 2.8 0 1 0 14.4 0a7.2 2.8 0 1 0-14.4 0V18.2a7.2 2.8 0 0 0 14.4 0V5.8M4.8 12a7.2 2.8 0 0 0 14.4 0"),
    "file": _p("M6 2.8h8l4.5 4.5v13.9H6zM14 2.8v4.5h4.5M9 12h6.5M9 16h6.5"),
    "queue": _p("M2.4 8h5v8h-5zM9.5 8h5v8h-5zM16.6 8h5v8h-5z"),
    "api": _p("M3.6 20.6V11.2a8.4 8.4 0 0 1 16.8 0v9.4M1.8 20.6h20.4M8 14.6h8M12.9 11.4l3.2 3.2l-3.2 3.2"),
    "timer": _p("M12 21.2a9.2 9.2 0 1 0 0-18.4a9.2 9.2 0 0 0 0 18.4zM12 7v5l3.6 2.3"),
    "login": _p("M6.8 2.8h10.4a1.8 1.8 0 0 1 1.8 1.8v14.8a1.8 1.8 0 0 1-1.8 1.8H6.8a1.8 1.8 0 0 1-1.8-1.8V4.6a1.8 1.8 0 0 1 1.8-1.8zM10 5.6h4M12 13.2a2.2 2.2 0 1 0 0-4.4a2.2 2.2 0 0 0 0 4.4zM8 18.2c.3-2 1.9-3 4-3s3.7 1 4 3"),
    "secrets": _p("M7.4 16.2a4.2 4.2 0 1 0 0-8.4a4.2 4.2 0 0 0 0 8.4zM11.6 12h10M17.2 12v3.6M20.8 12v2.6"),
    "person": _p("M12 11.8a4.4 4.4 0 1 0 0-8.8a4.4 4.4 0 0 0 0 8.8zM3.8 21c0-4.4 3.6-7 8.2-7s8.2 2.6 8.2 7"),
    "model": _p("M6 6h12v12H6zM9.7 9.7h4.6v4.6H9.7zM9 6V2.6M15 6V2.6M9 21.4V18M15 21.4V18M6 9H2.6M6 15H2.6M21.4 9H18M21.4 15H18"),
    "service": _p("M7 18.8h10.4a4.2 4.2 0 0 0 .7-8.3a6 6 0 0 0-11.5-.9A4.7 4.7 0 0 0 7 18.8z"),
    "tool": _p("M20.7 6.3l-3.4 3.4l-3-3l3.4-3.4a5.7 5.7 0 0 0-7.5 7.2L3.3 17.4a2.4 2.4 0 0 0 3.3 3.3l6.9-6.9a5.7 5.7 0 0 0 7.2-7.5z"),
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
    return (28 if KINDS.get(kind, KINDS["step"])[2] else 0) + (8 if kind == "database" else 0), 4 if kind == "database" else 0
