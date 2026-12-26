"""Draw placed boards as SVG, PNG and one self-contained page."""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .fonts import NODE, css_faces, ttf_paths, width, wrap
from .kinds import ICONS, KINDS, look, outline
from .layout import B, C, L, T, place, route, scene
from .words import terms_on

LIGHT = dict(paper="#fbfaf7", card="#ffffff", ink="#1c2430", soft="#566070", faint="#7b8494", line="#aab1bc", edge="#d9dce1",
             dec="#fdf3dc", decline="#d8ae55", store="#e6f0f7", storeline="#7fa9c6", storeink="#2f6388", ext="#1c2430", exttext="#ffffff",
             group="#eef3ea", groupline="#9db58a", guess="#b4540a", accent="#0f6b57")
DARK = dict(paper="#14181d", card="#1e242b", ink="#e9ecef", soft="#aeb6c0", faint="#8b95a1", line="#5d6875", edge="#36404b",
            dec="#33290f", decline="#a5822f", store="#152a38", storeline="#4b7d9e", storeink="#9cc8e3", ext="#e9ecef", exttext="#14181d",
            group="#202b1b", groupline="#617a4f", guess="#f0a05a", accent="#5cc5aa")


def css(value):
    v = value
    return f"""
.bg{{fill:{v('paper')}}} text{{font-family:Inter,sans-serif}}
.t{{font-size:{T}px;font-weight:600;fill:{v('ink')}}} .b{{font-size:{B}px;fill:{v('soft')}}} .c{{font-size:{C}px;fill:{v('faint')}}}
.box{{fill:{v('card')};stroke:{v('edge')};stroke-width:1.2}} .decision .box{{fill:{v('dec')};stroke:{v('decline')}}}
.store .box,.database .box,.file .box{{fill:{v('store')};stroke:{v('storeline')}}} .lid{{fill:none;stroke:{v('storeline')};stroke-width:1.2}}
.external .box{{fill:{v('ext')};stroke:{v('ext')}}} .external .t,.external .b{{fill:{v('exttext')}}}
.group .box{{fill:{v('group')};stroke:{v('groupline')}}} .portal .box{{fill:none;stroke:{v('line')};stroke-dasharray:3 3}}
.portal .t,.end .t{{font-size:{L}px;fill:{v('soft')}}} .end .box{{fill:{v('edge')};stroke:{v('line')}}} .end .t{{fill:{v('ink')}}}
.i{{fill:{v('edge')};fill-opacity:.55;stroke:{v('ink')};stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}} .store .i,.database .i,.file .i{{fill:{v('storeline')};fill-opacity:.25;stroke:{v('storeink')}}}
.external .i{{fill:{v('exttext')};fill-opacity:.16;stroke:{v('exttext')}}} .external .lid{{stroke:{v('exttext')};stroke-opacity:.55}} .external .c{{fill:{v('exttext')};fill-opacity:.8}}
.no{{fill:{v('accent')}}} .nt{{font-size:10px;font-weight:600;fill:{v('card')}}} .k{{font-size:10px;fill:{v('soft')}}}
.e{{fill:none;stroke:{v('faint')};stroke-width:1.3}} .main .e{{stroke:{v('ink')};stroke-width:2.4}}
.inferred .e{{stroke:{v('guess')};stroke-dasharray:2 4;stroke-linecap:round;stroke-width:1.8}}
.main.inferred .e{{stroke-width:3;stroke-dasharray:1 5}}
.pending .e{{stroke:{v('line')};stroke-dasharray:6 4}}
.h{{fill:{v('faint')}}} .main .h{{fill:{v('ink')}}} .inferred .h{{fill:{v('guess')}}} .pending .h{{fill:{v('line')}}}
.l{{font-size:{L}px;fill:{v('soft')}}} .inferred .l{{fill:{v('guess')}}} .lb{{fill:{v('paper')}}}
.hd{{font-size:18px;font-weight:600;fill:{v('ink')}}} .tm{{font-size:{L}px;fill:{v('soft')}}} .tw{{font-weight:600;fill:{v('ink')}}}
.hit{{fill:none;stroke:transparent;stroke-width:16}}"""


# Light unless the reader asks for dark. Neither the system setting nor the viewer around the page decides.
LOOK = r"""<script>(()=>{const r=document.documentElement,k='truearrow-look';let v='light';try{v=localStorage.getItem(k)||v}catch{}
const set=v=>{r.dataset.look=v;const b=document.getElementById('look');if(b){const o=v==='dark'?'Light':'Dark';b.textContent=o;b.setAttribute('aria-label','Switch to '+o.toLowerCase()+' colours')}};
set(v);addEventListener('DOMContentLoaded',()=>{set(v);document.getElementById('look').onclick=()=>{v=v==='dark'?'light':'dark';set(v);try{localStorage.setItem(k,v)}catch{}}})})()</script>"""


def looks():
    each = lambda t: "".join(f"--{k}:{v};" for k, v in t.items())
    return f":root{{{each(LIGHT)}color-scheme:light!important}}\n:root[data-look=dark]{{{each(DARK)}color-scheme:dark!important}}"


# what a tap shows, the same on the page and on the canvas
SHEET = r"""const S=document.getElementById('sheet'),h=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const src=(f,l)=>D.url?`<a href="${h(D.url+f+(l?'#L'+l:''))}" target="_blank" rel="noopener"><code>${h(f)}${l?':'+l:''}</code></a>`:`<code>${h(f)}${l?':'+l:''}</code>`;
const where=a=>{const i=a.lastIndexOf(':');return src(a.slice(0,i),a.slice(i+1))};
const branches=f=>{if(!f)return'';const g=new Map();f.forEach(r=>{const k=r.state==='told'?h(r.words):r.state==='left out'?'Left out: '+h(r.words):r.state==='drawn'?'Drawn as an arrow':'In helpers, as written in the code';g.set(k,[...(g.get(k)||[]),r])});
 return'<h4>Where the path splits in here</h4>'+[...g].map(([k,v])=>`<details><summary>${k}${v.length>1?' ('+v.length+')':''}</summary><ul>`+v.map(r=>`<li>${where(r.at)} <code>${h(r.code)}</code><br>${h(r.what)}${r.to.length?': '+h(r.to.join(', ')):''}</li>`).join('')+'</ul></details>').join('')};
let on;function pick(el){if(on)on.classList.remove('on');on=el;if(el)el.classList.add('on')}
function show(x){S.innerHTML='<div><button aria-label="Close">×</button>'+x+'</div>';S.hidden=false;S.scrollTop=0;S.querySelector('button').onclick=()=>{S.hidden=true;pick()}}
const about=n=>`<h3>${h(n.title)}</h3><p>${h(n.text)}</p>`+(n.code.length?'<ul>'+n.code.map((c,i)=>{const[f,q]=c.split(':');return`<li>${src(f)} ${q?'<code>'+h(q)+'</code>':''}${n.lines&&i<n.own?' lines '+n.lines.join(' to '):''}</li>`}).join('')+'</ul>':'<p>'+(n.name?h(n.name)+'. ':'')+'This stands outside the code.</p>')+branches(n.forks);
const proof=e=>`<h3>${h(e.title)}</h3><p><span class="tag ${e.status}">${e.status==='inferred'?'Inferred':'Found in the code'}</span>${e.label?' · '+h(e.label):''}</p>`+(e.why?`<p>${h(e.why)}</p>`:'')+(e.through.length&&e.kind!=='shares'?`<p>Passes through ${e.through.map(t=>'<code>'+h(t)+'</code>').join(', ')}.</p>`:'')+e.ev.map(v=>`${src(v.file,v.line)} ${h(v.note)}<pre>${h(v.code)}</pre>`).join('');
"""
SHEET_CSS = """#sheet{position:fixed;left:0;right:0;bottom:0;max-height:46vh;overflow:auto;background:var(--card);border-top:1px solid var(--line);padding:14px 16px calc(16px + env(safe-area-inset-bottom,0px));z-index:3}
#sheet{overflow-wrap:anywhere} #sheet[hidden]{display:none} #sheet>div{max-width:760px;margin:0 auto} #sheet h3{margin:0 44px 4px 0} #sheet button{position:absolute;right:8px;top:8px;width:44px;height:44px;border:0;background:none;color:var(--soft);font-size:22px;cursor:pointer}
#sheet pre{margin:2px 0 10px;padding:8px 10px;background:var(--paper);border-radius:6px;overflow-x:auto;font:12px/1.45 ui-monospace,Menlo,monospace} .tag{font-size:.85rem;color:var(--accent);font-weight:600} .tag.inferred{color:var(--guess)} #sheet a{color:var(--accent)}"""


def esc(s):
    return html.escape(str(s), quote=True)


def _path(pts, r=6):
    d = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        la = max(abs(b[0] - a[0]), abs(b[1] - a[1])) or 1
        lc = max(abs(c[0] - b[0]), abs(c[1] - b[1])) or 1
        k = min(r, la / 2, lc / 2)
        d.append(f"L{b[0] + (a[0] - b[0]) / la * k:.1f} {b[1] + (a[1] - b[1]) / la * k:.1f}"
                 f"Q{b[0]:.1f} {b[1]:.1f} {b[0] + (c[0] - b[0]) / lc * k:.1f} {b[1] + (c[1] - b[1]) / lc * k:.1f}")
    return "".join(d) + f"L{pts[-1][0]:.1f} {pts[-1][1]:.1f}"


def _head(p, q, s=8):
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = max(abs(dx), abs(dy)) or 1
    ux, uy = dx / n, dy / n
    bx, by = q[0] - ux * s, q[1] - uy * s
    return f"M{q[0]:.1f} {q[1]:.1f}L{bx - uy * s * .5:.1f} {by + ux * s * .5:.1f}L{bx + uy * s * .5:.1f} {by - ux * s * .5:.1f}Z"


def _node(n, name):
    x, y, w, h, k = n["x"], n["y"], n["w"], n["h"], n["kind"]
    small = k in ("portal", "end")
    o = [f'<g class="node {n["shape"]}" data-n="{esc(name)}" transform="translate({x:.1f} {y:.1f})">', outline(k, w, h)]
    icon = KINDS[k][2] if k in KINDS else None
    ty, cx = (4 if k == "end" else 6) if small else 11 + n["top"], w / 2
    if icon:
        o.append(f'<g class="i" transform="translate({cx - 12:.1f} {n["top"] - 18:.1f})">{ICONS[icon]}</g>')
    for lines, cls, step in ((n["title"], "t", 15 if small else 18), (n["text"], "b", 16), (n["code"], "c", 13)):
        if not lines:
            continue
        ty += {"b": 3, "c": 0 if small else 4}.get(cls, 0)
        for l in lines:
            ty += step
            o.append(f'<text class="{cls}" x="{cx:.1f}" y="{ty - 4:.1f}" text-anchor="middle">{esc(l)}</text>')
    if n.get("no"):
        o.append(f'<circle class="no" cx="2" cy="2" r="9"/><text class="nt" x="2" y="5.5" text-anchor="middle">{n["no"]}</text>')
    return "".join(o) + "</g>"


def key(p, wide, whole=False):
    """What the lines, colours and shapes on this one picture mean. Returns (SVG, height)."""
    items = []
    line = lambda c: f'<g class="{c}"><path class="e" d="M0 7H24"/></g>'
    es, ns = p["edges"], list(p["nodes"].values())
    if any(e["main"] and e["status"] == "proven" for e in es):
        items.append((line("main"), "main path"))
    if any(not e["main"] and e["status"] == "proven" for e in es):
        items.append((line(""), "other path" if any(e["main"] for e in es) else "path"))
    if any(e["status"] == "inferred" for e in es):
        items.append((line("inferred"), "inferred, not proven from the code"))
    for k, (words, shape, icon, _) in KINDS.items():
        shapes = sorted({n["shape"] for n in ns if n["kind"] == k}, key=len)
        for s in shapes:
            pic = f'<g class="node {s}"><g transform="scale(.5)">{outline(k, 48, 28)}</g>' if not icon else f'<g class="node {s}">{outline("step", 24, 16)}'
            pic += f'<g class="i" transform="translate(5 1) scale(.58)">{ICONS[icon]}</g>' if icon else ""
            items.append((pic + "</g>", "one picture" if whole else words + (", outside the program" if len(shapes) > 1 and "external" in s else "")))
    if any(n["kind"] == "portal" for n in ns):
        items.append(('<g class="node portal"><rect class="box" x=".5" y=".5" width="23" height="13" rx="3"/></g>', "continues in another picture"))
    if any(n["kind"] == "end" for n in ns):
        items.append(('<g class="node end"><rect class="box" x=".5" y="1" width="23" height="12" rx="6"/></g>', "path ends here"))
    if any(n.get("no") for n in ns):
        items.append(('<circle class="no" cx="12" cy="7" r="7"/><text class="nt" x="12" y="10.5" text-anchor="middle">1</text>', "step order on the main path"))
    o, x, y = [], 18, 12
    for pic, words in items:
        w = 32 + width(words, 10) + 16
        if x > 18 and x + w - 16 > wide - 12:
            x, y = 18, y + 21
        o.append(f'<g transform="translate({x:.1f} {y})">{pic}<text class="k" x="31" y="11">{esc(words)}</text></g>')
        x += w
    return "".join(o), y + 26


def heading(spec, board, wide):
    """What stands above a picture, so that it can be read on its own: what the program is, what this picture shows, and the
    words that only this repo uses. Returns (SVG, height)."""
    o, y, room = [], 14, min(wide - 36, 640)
    terms = [f"{k}: {v}" for k, v in terms_on(spec, board)]
    for cls, size, weight, step, texts in (("c", C, 400, 14, [spec.get("about", "")]), ("hd", 18, 600, 23, [board["title"]]), ("b", B, 400, 16, [board.get("says", "")]),
                                           ("tm", L, 400, 15, terms)):
        if cls == "tm" and terms:
            y += 5
        for t in filter(None, texts):
            for n, l in enumerate(wrap(t, size, weight, room - (10 if cls == "tm" else 0))):
                y += step
                x = 18 + (10 if cls == "tm" and n else 0)
                word = t.split(":")[0] + ":" if cls == "tm" and not n else ""
                body = f'<tspan class="tw">{esc(word)}</tspan>{esc(l[len(word):])}' if word and l.startswith(word) else esc(l)
                o.append(f'<text class="{cls}" x="{x}" y="{y - 4}">{body}</text>')
    return "".join(o), y + 8


def svg(p, board, style=None, faces="", legend=False, spec=None):
    wide, tall = max(p["w"], 260) if legend else p["w"], p["h"]
    if spec:
        wide = max(wide, 420)
    extra, more = key(p, wide, board["id"] == "overview") if legend else ("", 0)
    head, top = heading(spec, board, wide) if spec else ("", 0)
    left = (wide - p["w"]) / 2
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-left:.0f} {-top:.0f} {wide:.0f} {top + tall + more:.0f}" width="{wide:.0f}" height="{top + tall + more:.0f}" '
         f'role="img" aria-label="{esc(board["title"])}">']
    if style:
        o.append(f"<style>{faces}{style}</style>")
    o.append(f'<rect class="bg" x="{-left:.0f}" y="{-top:.0f}" width="{wide:.0f}" height="{top + tall + more:.0f}"/>')
    if head:
        o.append(f'<g transform="translate({-left:.1f} {-top:.1f})">{head}</g>')
    if legend:
        o.append(f'<g transform="translate({-left:.1f} {tall:.1f})"><path d="M18 2H{wide - 18:.0f}" class="e" style="stroke-width:.6"/>{extra}</g>')
    return "".join(o) + draw(p, lambda n: n.get("target") or board["id"] + "." + n["id"]) + "</svg>"


def draw(p, name):
    o = []
    for e in sorted(p["edges"], key=lambda e: e["main"]):
        c = f"{e['status']}{' main' if e['main'] and e['status'] in ('proven', 'inferred') else ''}"
        d = _path(e["pts"])
        o.append(f'<g class="arrow {c}" data-e="{esc(e["id"])}"><path class="e" d="{d}"/><path class="h" d="{_head(e["pts"][-2], e["pts"][-1])}"/>'
                 + (f'<path class="h" d="{_head(e["pts"][1], e["pts"][0])}"/>' if e.get("both") else "") + f'<path class="hit" d="{d}"/></g>')
    for n in p["nodes"].values():
        o.append(_node(n, name(n)))
    for e in p["edges"]:
        if e["box"]:
            x, y, w, h = e["box"]
            o.append(f'<g class="{e["status"]}" data-e="{esc(e["id"])}"><rect class="lb" x="{x + 1:.1f}" y="{y:.1f}" width="{w - 2:.1f}" height="{h:.1f}" rx="3"/>')
            for i, l in enumerate(e["label"]):
                o.append(f'<text class="l" x="{x + w / 2:.1f}" y="{y + 12 + 13 * i:.1f}" text-anchor="middle">{esc(l)}</text>')
            o.append("</g>")
    return "".join(o)


def numbered(spec):
    """Every drawn picture with its place in the plan, which stays the same while others are still missing."""
    order = [b["id"] for b in spec.get("plan", [])]
    return [(order.index(b["id"]) + 1 if b["id"] in order else n, b) for n, b in enumerate(spec["boards"], 1)]


def overview(spec):
    """One block per board. Its arrows are read off the proven arrows between boards, never written by hand."""
    ids = [b["id"] for b in spec["boards"]]
    links = {}
    for b in spec["boards"]:
        st = {p["arrow"]: p["status"] for p in b.get("_proofs", [])}
        for i, a in enumerate(b.get("arrows", [])):
            f, t = (x.split(".")[0] if "." in x else b["id"] for x in (a["from"], a["to"]))
            if f != t and f in ids and t in ids and st.get(i) != "pending":
                l = links.setdefault((f, t), {"main": False, "status": "inferred", "n": 0})
                l["n"] += 1
                l["main"] |= bool(a.get("main"))
                l["status"] = "proven" if st.get(i) == "proven" else l["status"]
    board = {"id": "overview", "title": "How the pictures connect", "says": "One block per picture. The number is the one in its file name.", "blocks": [], "arrows": []}
    linked, first = {x for k in links for x in k}, (spec.get("plan") or [{}])[0].get("id")
    for n, b in numbered(spec):
        if b["id"] not in linked and linked and b["id"] == first:
            board["says"] = f"One block per picture, except {n}, which sums up the whole trip. The number is the one in its file name."
            continue  # the summary of the whole trip stands on its own
        board["blocks"].append({"id": b["id"], "title": f"{n}. {b['title']}", "text": b["says"]})
    fake = {"boards": [board]}
    sc = scene(fake, board, [])
    done = set()
    for (f, t), l in sorted(links.items(), key=lambda x: (not x[1]["main"], ids.index(x[0][0]))):
        if (f, t) in done:
            continue
        both = (t, f) in links
        done |= {(f, t), (t, f)} if both else {(f, t)}
        m = l["main"] or (both and links[(t, f)]["main"])
        sc["edges"].append({"id": f"overview/{f}-{t}", "s": f, "t": t, "label": [], "arrow": {}, "main": m, "both": both,
                            "status": "proven" if "proven" in (l["status"], links.get((t, f), l)["status"]) else "inferred"})
    return board, sc


def png(svg_text, out, scale=2):
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as f:
        f.write(svg_text)
    subprocess.run(["node", str(NODE / "png.cjs"), f.name, str(out), str(scale), *ttf_paths()], check=True)
    Path(f.name).unlink()


def everything(spec, out, cov, repo_url=None, commit=None, only=None, forks=None, landscape=False, canvas=False, name="repo"):
    """Write all files, each with the name of the repo in front. Returns what was drawn and measured."""
    out, forks = Path(out), forks or (Counter(), [])
    if name.lower() not in spec["title"].lower():
        spec = {**spec, "title": f"{name}: {spec['title']}"}
    report = pictures(spec, out, name, only)
    (out / "diagram.html").unlink(missing_ok=True)  # its name before the repo's was put in front
    (out / f"{name}-diagram.html").write_text(page(spec, report, cov, repo_url, commit, forks))
    if landscape:
        report += pictures(spec, out / "landscape", name, only, True)
    if canvas:
        from .canvas import canvas_page
        text, m = canvas_page(spec, repo_url, commit, forks, landscape)
        (out / "canvas.html").unlink(missing_ok=True)
        (out / f"{name}-board.html").write_text(text)
        report.append(({"id": "canvas"}, None, m))
    return report


def pictures(spec, out, name, only=None, across=False):
    out.mkdir(parents=True, exist_ok=True)
    ov, ovs = overview(spec)
    boards, no = [ov] + spec["boards"], [0] + [n for n, _ in numbered(spec)]
    placed = place([ovs] + [scene(spec, b, b.get("_proofs", [])) for b in spec["boards"]], across)
    plain = css(lambda k: LIGHT[k])
    report = []
    names = {f"{name}-{n}-{b['id']}" for n, b in zip(no, boards)}
    for f in [*out.glob("*.svg"), *out.glob("*.png")]:  # pictures from before a board was added or renamed
        if re.fullmatch(rf"({re.escape(name)}-)?\d+-[\w-]+", f.stem) and f.stem not in names:
            f.unlink()
    for n, b, (p, m) in zip(no, boards, placed):
        s = svg(p, b, plain, css_faces(), True, spec)
        (out / f"{name}-{n}-{b['id']}.svg").write_text(s)
        if only is None or b["id"] in only:
            png(svg(p, b, plain, legend=True, spec=spec), out / f"{name}-{n}-{b['id']}.png")
        report.append((b, p, m))
    return report


def _detail(spec, rows=()):
    d = {}
    for b in spec["boards"]:
        for k in b["blocks"]:
            d[f"{b['id']}.{k['id']}"] = {"title": k["title"], "text": k.get("text", ""), "code": [re.sub(r"#\d+", "", x) for x in k.get("code", []) + k.get("covers", [])],
                                         "lines": k.get("lines"), "name": k.get("name", ""), "own": len(k.get("code", [])), "kind": k.get("kind", "step"), "board": b["id"]}
    e = {}
    names = {k: v["title"] for k, v in d.items()}
    for b in spec["boards"]:
        for p in b.get("_proofs", []):
            a = b["arrows"][p["arrow"]]
            f, t = (x if "." in x else f"{b['id']}.{x}" for x in (a["from"], a["to"]))
            e[f"{b['id']}/{p['arrow']}"] = {"title": f"{names.get(f, f)} → {names.get(t, t)}", "label": a.get("when") or a.get("label") or "",
                                            "status": p["status"], "kind": a["kind"], "ev": p.get("evidence", []), "through": p.get("through", []),
                                            "why": p.get("why", ""), "helper": p.get("helper", False)}
    for r in rows:
        d[r["block"]].setdefault("forks", []).append(
            {"at": r["at"], "state": r["state"], "words": r["words"], "code": r["code"], "what": r["what"],
             "to": [d[b]["title"] for b in r["to"][:3] if b in d]})
    return {"n": d, "e": e}


def inside(board, rows):
    """Under each picture: the branches that are told in words, block by block."""
    out, n = [], 0
    gone = {}
    for r in rows:
        if r["state"] == "left out" and r["block"].split(".")[0] == board["id"]:
            gone.setdefault(r["block"].split(".")[1], {}).setdefault(r["words"], []).append(r["at"])
    for k in board["blocks"]:
        told = [f"<li>{esc(f['says'])}</li>" for f in k.get("forks", [])] + [f"<li>Left out: {esc(w)}</li>" for w in gone.get(k["id"], {})]
        n += sum(len(f["at"]) for f in k.get("forks", [])) + sum(map(len, gone.get(k["id"], {}).values()))
        if told:
            out.append(f"<h4>{esc(k['title'])}</h4><ul>{''.join(told)}</ul>")
    return f"<details class='more'><summary>{n} more branches in these blocks, in words</summary>{''.join(out)}</details>" if out else ""


def read_by(spec):
    """Who has looked at the wording. truearrow itself can't judge it."""
    r, n = spec.get("review") or {}, sum(len(b["blocks"]) for b in spec["boards"])
    both = len(set(r.get("reader", {})) & set(r.get("checker", {})))
    if not both:
        return "The wording was written by the model. Nobody else has checked it."
    return (f"The wording was written by the model. {'All' if both >= n else both} of the {n} blocks were read by a second model that saw only the pictures, "
            "and compared with the code by a third.")


def glossary(spec, board):
    return "".join(f'<p class="term"><b>{esc(k)}:</b> {esc(v)}</p>' for k, v in terms_on(spec, board))


def page(spec, report, cov, repo_url, commit, forks):
    det = _detail(spec, forks[1])
    many, rows = forks
    c = Counter(e["status"] for e in det["e"].values())
    var = css(lambda k: f"var(--{k})")
    secs, nav = [], []
    for n, (b, p, m) in zip([0] + [n for n, _ in numbered(spec)], report):
        nav.append(f'<a href="#{b["id"]}">{n or "All"}</a>')
        secs.append(f'<section id="{b["id"]}"><h2>{f"{n}. " if n else ""}{esc(b["title"])}</h2><p>{esc(b["says"])}</p>{glossary(spec, b)}'
                    f'<div class="fig" style="max-width:{p["w"]:.0f}px">{svg(p, b)}</div>{inside(b, rows)}</section>')
    guesses = [e for e in det["e"].values() if e["status"] == "inferred"]
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>" if xs else "<p>None.</p>"
    code = lambda s: f"<code>{esc(s)}</code>"
    why = {}
    spots = {r["at"] for r in rows}
    for s in cov["skips"]:
        if s["code"] in spots:
            continue
        why.setdefault(s["why"], []).append(code(s["code"]))
    left = [f"{esc(w)}: {', '.join(x)}" if len(x) < 4 else f"<details><summary>{esc(w)} ({len(x)} pieces of code)</summary>{', '.join(x)}</details>"
            for w, x in sorted(why.items(), key=lambda i: -len(i[1]))]
    chk = (f"<section id='checked'><h2>What was checked</h2>"
           f"<p>{c['proven']} arrows were matched to lines in the code. {c['inferred']} are inferred and drawn dotted. "
           f"{read_by(spec)}</p>"
           f"<h3>Inferred links</h3>{li([f'{esc(e['title'])}: {esc(e['why'])}' for e in guesses])}"
           f"<h3>How much of the flow is here</h3><p>Of the code this flow uses, weighed by length: {cov['drawn']}% has its own block, "
           f"{cov['grouped']}% sits inside a wider block, {cov['skipped']}% was left out on purpose and {cov['missing']}% was missed. The reasons for leaving code out are the model's own.</p>"
           + (f"<h3>Where the path splits</h3><p>The code behind these pictures splits in {many['path'] + many['inside'] + many['small']} places. "
              f"{many['path']} change where the path goes: {many['drawn']} are drawn, {many['told']} are told inside a block, {many['left out']} are left out with a reason, "
              f"{many['listed']} sit in helpers and are listed as code when you tap the block, and {many['open']} are not shown. "
              f"The other {many['inside'] + many['small']} only choose a helper or a value. A branch that just sets a flag for later code can be missing from these counts.</p>"
              + li([f"{code(r['at'])} {esc(r['words'])}" for r in rows if r["state"] == "left out"]) if many["path"] else "") +
           f"<h3>Left out on purpose</h3>{li(left)}"
           f"<h3>Missed</h3>{li([code(g['code']) + f' {g['lines']} lines' for g in cov['gaps'][:30]])}</section>")
    ref = lambda r: f"<a href='#' data-go='{esc(r)}'>{esc(det['n'][r]['title'])}</a>"
    trail, done = route(spec) if spec.get("path") else ([], False)
    walk = "" if not done else ("<section id='walk'><h2>Follow the main path</h2><p>From the first input to the final output. The numbers match the ones on the blocks.</p><ol>"
                                + "".join(f"<li>{ref(r)} <span>{esc(next(b['title'] for b in spec['boards'] if b['id'] == r.split('.')[0]))}</span></li>" for r in trail) + "</ol></section>")
    every = {"edges": [e for _, p, _ in report for e in p["edges"]], "nodes": {(i, k): v for i, (_, p, _) in enumerate(report) for k, v in p["nodes"].items()}}
    legend, tall = key(every, 350)
    data = json.dumps({**det, "url": f"{repo_url}/blob/{commit}/" if repo_url and commit else ""}).replace("</", "<\\/")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(spec['title'])}</title><meta name="claude:search" content="Diagrams of how a codebase works, split into small linked pictures. Tap a block or arrow to see the file and line behind it. Lists what is proven, inferred and left out."><style>{css_faces()}
{looks()}
{var}
*{{box-sizing:border-box}} body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 Inter,system-ui,sans-serif;padding-bottom:40vh}}
header,section{{max-width:760px;margin:0 auto;padding:20px 16px 8px}} h1{{font-size:1.6rem;line-height:1.2;margin:8px 0;text-wrap:balance}}
h2{{font-size:1.2rem;margin:18px 0 2px}} h3{{font-size:1rem;margin:18px 0 4px}} p{{margin:4px 0 12px;color:var(--soft);max-width:62ch}}
nav{{position:sticky;top:env(safe-area-inset-top,0);z-index:2;background:var(--paper);border-bottom:1px solid var(--edge);display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;padding:4px 12px}}
nav a{{flex:none;min-width:44px;height:44px;display:grid;place-items:center;color:var(--ink);text-decoration:none;font-weight:600;border-radius:8px}}
#look{{position:sticky;right:-12px;flex:none;margin:0 -12px 0 auto;padding:0 16px;min-width:64px;height:44px;border:0;border-left:1px solid var(--edge);background:var(--paper);color:var(--ink);font:inherit;font-weight:600;cursor:pointer}}
nav a:focus-visible,#look:focus-visible,.node:focus-visible{{outline:2px solid var(--accent)}}
section{{scroll-margin-top:56px}} .fig{{margin:0 auto}} svg{{display:block;width:100%;height:auto}} .node,.arrow{{cursor:pointer}} .on .box{{stroke:var(--accent);stroke-width:2.6}} .arrow.on .e{{stroke:var(--accent);stroke-width:3}}
.legend{{max-width:350px;margin:4px 0 8px -18px}} #walk li{{margin:4px 0}} #walk a{{color:var(--accent)}} #walk span{{font-size:.85rem;color:var(--faint)}}
code{{font-family:ui-monospace,Menlo,monospace;font-size:.82em;overflow-wrap:anywhere;color:var(--ink)}} li{{margin:6px 0;color:var(--soft)}} ul{{padding-left:18px}} summary{{cursor:pointer;padding:6px 0}} h4{{margin:12px 0 2px;font-size:.95rem}} .more{{margin:8px 0 0;color:var(--soft)}} .more ul{{margin:2px 0}} .more li{{margin:2px 0}} .term{{margin:2px 0;font-size:.92rem}} .term b{{color:var(--ink)}} p:has(+.term){{margin-bottom:4px}}
{SHEET_CSS}
</style>{LOOK}</head><body><header><h1>{esc(spec['title'])}</h1><p>{esc(spec.get('about', ''))}</p><p>{esc(spec.get('says', ''))}</p>
<svg class="legend" viewBox="0 0 350 {tall}" width="350" height="{tall}" role="img" aria-label="What the lines, colours and shapes mean">{legend}</svg>
<p>Tap a block or an arrow to see the code behind it.</p></header><nav aria-label="Pictures">{''.join(nav)}<a href="#checked">Checks</a><button id="look">Dark</button></nav>
{''.join(secs[:1])}{walk}{''.join(secs[1:])}{chk}<aside id="sheet" hidden aria-live="polite"></aside>
<script>const D={data};
{SHEET}document.querySelectorAll('.node').forEach(g=>{{g.setAttribute('tabindex',0);g.onkeydown=e=>{{if(e.key==='Enter')g.onclick()}};g.onclick=()=>{{const k=g.dataset.n;
 if(k.startsWith('overview.')){{document.getElementById(k.slice(9)).scrollIntoView({{behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'}});return}}
 const n=D.n[k];if(!n)return;if(g.classList.contains('portal')){{const t=[...document.querySelectorAll('.node:not(.portal)')].find(x=>x.dataset.n===k);if(t){{t.scrollIntoView({{block:'center'}});pick(t)}}}}else pick(g);
 show(about(n))}}}});
document.querySelectorAll('[data-go]').forEach(a=>a.onclick=e=>{{e.preventDefault();const t=[...document.querySelectorAll('.node:not(.portal)')].find(x=>x.dataset.n===a.dataset.go);if(t){{t.scrollIntoView({{block:'center'}});t.onclick()}}}});
document.querySelectorAll('[data-e]').forEach(g=>g.onclick=()=>{{const e=D.e[g.dataset.e];if(!e)return;pick(document.querySelector('.arrow[data-e="'+CSS.escape(g.dataset.e)+'"]'));
 show(proof(e))}});
</script></body></html>"""
