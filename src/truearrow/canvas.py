"""One page with every picture on it, joined up where one goes on in another. Drag to move, scroll or pinch to zoom.

The pictures are placed as usual, with their signposts on the rim. They stand in rows, and a line runs from each "see picture"
signpost through the gaps between the pictures to the matching "from" signpost. No line runs through a picture.
"""
from __future__ import annotations

import json
from itertools import pairwise
from math import log

from .fonts import css_faces, width, wrap
from .layout import place, route, scene
from .lint import _cross, _segs, measure
from .render import LOOK, SHEET, SHEET_CSS, _detail, css, draw, esc, key, looks, numbered
from .words import terms_on

RIM, BAND, TRACK, EDGE = 14, 46, 13, 26      # space inside a frame, its title strip, between two lines, beside a frame


def canvas(spec, across=False):
    """Everything placed on one plane: nodes, edges, joins between pictures and frames, plus its measurements."""
    boards = spec["boards"]
    placed = [p for p, _ in place([scene(spec, b, b.get("_proofs", []), fold=False) for b in boards], across, pin=True)]
    frames = [{"id": b["id"], "n": n, "title": f"{n}. {b['title']}", "p": p, "w": p["w"] + 2 * RIM, "h": p["h"] + 2 * RIM + BAND, "tx": RIM + 6}
              for (n, b), p in zip(numbered(spec), placed)]
    joins = _joins(spec, frames, across)
    if not across:
        _titles(frames, joins)
    _arrange(frames, joins, across)
    nodes, edges = {}, []
    for f in frames:
        dx, dy = f["x"] + RIM, f["y"] + RIM + BAND
        for k, n in f["p"]["nodes"].items():
            nodes[f"{f['id']}/{k}"] = {**n, "id": f"{f['id']}/{k}", "name": n.get("target") or f"{f['id']}.{k}", "x": n["x"] + dx, "y": n["y"] + dy}
        for e in f["p"]["edges"]:
            edges.append({**e, "s": f"{f['id']}/{e['s']}", "t": f"{f['id']}/{e['t']}", "pts": [(x + dx, y + dy) for x, y in e["pts"]],
                          "box": (e["box"][0] + dx, e["box"][1] + dy, *e["box"][2:]) if e["box"] else None})
    edges += [{"id": j["id"], "s": j["s"], "t": j["t"], "main": j["main"], "status": j["status"], "label": [], "box": None, "pts": j["pts"]} for j in joins]
    p = {"nodes": nodes, "edges": edges, "w": max(f["x"] + f["w"] for f in frames) + EDGE, "h": max(f["y"] + f["h"] for f in frames) + EDGE}
    for j in joins:  # a line may run outside the last frame
        p["w"] = max(p["w"], *(x + EDGE for x, _ in j["pts"]))
        p["h"] = max(p["h"], *(y + EDGE for _, y in j["pts"]))
    m = measure(p, across)
    for j in joins:
        for f in frames:
            inner = (f["x"] + 1, f["y"] + 1, f["w"] - 2, f["h"] - 2)
            if f["id"] not in (j["s"].split("/")[0], j["t"].split("/")[0]) and any(_through(a, b, inner) for a, b in pairwise(j["pts"])):
                m["arrow_through_block"].append(f"{j['s']}->{j['t']} through picture {f['id']}")
    return p, frames, joins, m


def _through(a, b, r):
    return min(a[0], b[0]) < r[0] + r[2] and max(a[0], b[0]) > r[0] and min(a[1], b[1]) < r[1] + r[3] and max(a[1], b[1]) > r[1]


def _joins(spec, frames, across):
    """One line per pair of blocks linked across two pictures, with the spot on each signpost where it starts and ends."""
    by, pairs = {f["id"]: f for f in frames}, {}
    for b in spec["boards"]:
        st = {p["arrow"]: p["status"] for p in b.get("_proofs", [])}
        for i, a in enumerate(b.get("arrows", [])):
            f, t = (x if "." in x or x == "end" else f"{b['id']}.{x}" for x in (a["from"], a["to"]))
            fb, tb = f.split(".")[0], t.split(".")[0]
            if t != "end" and fb != tb and fb in by and tb in by:
                s, d = f"out:{t}", f"in:{f}"
                if s in by[fb]["p"]["nodes"] and d in by[tb]["p"]["nodes"]:
                    j = pairs.setdefault((f, t), {"id": f"{b['id']}/{i}", "a": by[fb], "b": by[tb], "s": f"{fb}/{s}", "t": f"{tb}/{d}", "main": False, "status": "inferred"})
                    j["main"] |= bool(a.get("main"))
                    j["status"] = "proven" if st.get(i) == "proven" else j["status"]
    joins = list(pairs.values())
    pos, size = ("y", "h") if across else ("x", "w")
    for end, side in (("s", "a"), ("t", "b")):  # several lines on one signpost are spread over its side
        share = {}
        for j in joins:
            share.setdefault(j[end], []).append(j)
        for name, js in share.items():
            for i, j in enumerate(js, 1):
                n = j[side]["p"]["nodes"][name.split("/", 1)[1]]
                j[side + "at"] = n[pos] + n[size] * i / (len(js) + 1) + RIM + (BAND if across else 0)
                j[side + "in"] = (n["x"] + (n["w"] if end == "s" else 0) + RIM if across else n["y"] + (n["h"] if end == "s" else 0) + RIM + BAND)
    return joins


def _titles(frames, joins):
    """Lines come in through the title strip, so the title takes a gap between them."""
    for f in frames:
        w = width(f["title"], 20, 600) + 8
        xs = sorted(j["bat"] for j in joins if j["b"] is f)
        for lo, hi in pairwise([RIM - 4, *xs, f["w"] if not xs or f["w"] - xs[-1] > w + 16 else xs[-1] + w + 24]):
            if hi - lo > w + 14:
                f["tx"], f["w"] = lo + 10, max(f["w"], hi)
                break


def _arrange(frames, joins, across):
    """Rows of pictures (columns when the flow runs across) and a track of its own for every line in the gaps between."""
    u, v = ("h", "w") if across else ("w", "h")  # u: along a row, v: along the flow
    def shape(n):
        rows = [frames[i:i + n] for i in range(0, len(frames), n)]
        a = sum(max(r[i][u] for r in rows if i < len(r)) + 90 for i in range(n))
        b = sum(max(f[v] for f in r) + 160 for r in rows)
        return abs(log((b / a if across else a / b) / 1.6)) + (len(rows) * n - len(frames)) / (len(rows) * n)  # screen shape, and few empty places
    per = min(range(1, len(frames) + 1), key=shape)
    for i, f in enumerate(frames):
        f["row"], f["col"] = divmod(i, per)
    rows = max(f["row"] for f in frames) + 1
    wide = [max(f[u] for f in frames if f["col"] == c) for c in range(per)]
    tall = [max(f[v] for f in frames if f["row"] == r) for r in range(rows)]
    # which gaps each line uses: below its picture, along a gap between columns, above the picture it goes to
    for j in joins:
        j["leave"], j["enter"] = j["a"]["row"] + 1, j["b"]["row"]
        j["lane"] = None if j["leave"] == j["enter"] else min(range(per + 1), key=lambda c: abs(c - j["a"]["col"] - .5) + abs(c - j["b"]["col"] - .5))
    gaps = {("h", r): [j for j in joins for g in ("leave", "enter") if j[g] == r and not (g == "enter" and j["lane"] is None)] for r in range(rows + 1)}
    gaps |= {("v", c): [j for j in joins if j["lane"] == c] for c in range(per + 1)}
    uses = {g: [(id(j), k) for j, k in _slots(g, js)] for g, js in gaps.items()}
    order = {g: list(x) for g, x in uses.items()}

    def lay():
        room = {g: 2 * EDGE + TRACK * max(0, len(o) - 1) for g, o in order.items()}
        us, vs = [], []
        at = 0
        for c in range(per + 1):
            us.append(at); at += room[("v", c)] + (wide[c] if c < per else 0)
        at = 0
        for r in range(rows + 1):
            vs.append(at); at += room[("h", r)] + (tall[r] if r < rows else 0)
        for f in frames:
            f["u"], f["v"] = us[f["col"]] + room[("v", f["col"])], vs[f["row"]] + room[("h", f["row"])]
        track = {(g, k): (us if g[0] == "v" else vs)[g[1]] + EDGE + TRACK * i for g, o in order.items() for i, k in enumerate(o)}
        for j in joins:
            a, b, k = j["a"], j["b"], id(j)
            u1, u2 = a["u"] + j["aat"], b["u"] + j["bat"]
            v1, v2 = a["v"] + j["ain"], b["v"] + j["bin"]
            t1 = track[(("h", j["leave"]), (k, "leave"))]
            if j["lane"] is None:
                pts = [(u1, v1), (u1, t1), (u2, t1), (u2, v2)]
            else:
                l, t2 = track[(("v", j["lane"]), (k, "lane"))], track[(("h", j["enter"]), (k, "enter"))]
                pts = [(u1, v1), (u1, t1), (l, t1), (l, t2), (u2, t2), (u2, v2)]
            j["pts"] = pts

    def tangle():
        cross = share = 0
        for i, x in enumerate(joins):
            for y in joins[i + 1:]:
                for a, b in _segs(x):
                    for c, d in _segs(y):
                        got = _cross(a, b, c, d)
                        cross += got == "cross"
                        share += got == "share"
        return share * 50 + cross
    lay()
    best = tangle()
    for _ in range(4):  # swap neighbouring tracks as long as that untangles something
        before = best
        for g, o in order.items():
            for i in range(len(o) - 1):
                o[i], o[i + 1] = o[i + 1], o[i]
                lay()
                now = tangle()
                if now < best:
                    best = now
                else:
                    o[i], o[i + 1] = o[i + 1], o[i]
        if best == before:
            break
    for _ in range(12):  # two lines may meet on the same spot from opposite sides of a gap: move one aside
        lay()
        clash = [(x, y) for i, x in enumerate(joins) for y in joins[i + 1:] if any(_cross(a, b, c, d) == "share" for a, b in _segs(x) for c, d in _segs(y))]
        if not clash:
            break
        for x, y in clash:
            y["bat"] += 5
    lay()
    for f in frames:
        f["x"], f["y"] = (f["v"], f["u"]) if across else (f["u"], f["v"])
    for j in joins:
        j["pts"] = _tidy([(b, a) if across else (a, b) for a, b in j["pts"]])


def _slots(g, js):
    seen = set()
    for j in js:
        for k in ("lane",) if g[0] == "v" else ("leave", "enter"):
            if k == "enter" and j["lane"] is None:
                continue
            if (k == "lane" or j[k] == g[1]) and (id(j), k) not in seen:
                seen.add((id(j), k))
                yield j, k


def _tidy(pts):
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > .5:
            out.append(p)
    return [p for i, p in enumerate(out) if i in (0, len(out) - 1) or not (
        abs(out[i - 1][0] - p[0]) < .5 and abs(p[0] - out[i + 1][0]) < .5 or abs(out[i - 1][1] - p[1]) < .5 and abs(p[1] - out[i + 1][1]) < .5)]


def canvas_page(spec, repo_url, commit, forks, across=False):
    p, frames, joins, m = canvas(spec, across)
    det = _detail(spec, forks[1])
    trail, done = route(spec) if spec.get("path") else ([], False)
    under, over = [], []
    for f in frames:
        big = min(96, f["w"] / 7)
        lines = wrap(f["title"], big, 600, f["w"] - 60)
        mid = f["y"] + f["h"] / 2 - big * 1.15 * len(lines) / 2
        under.append(f'<rect class="frame" x="{f["x"]:.0f}" y="{f["y"]:.0f}" width="{f["w"]:.0f}" height="{f["h"]:.0f}" rx="14"/>'
                     f'<text class="ft" x="{f["x"] + f["tx"]:.0f}" y="{f["y"] + 32:.0f}">{esc(f["title"])}</text>')
        over.append(f'<g class="far" data-f="{esc(f["id"])}"><rect x="{f["x"]:.0f}" y="{f["y"]:.0f}" width="{f["w"]:.0f}" height="{f["h"]:.0f}" rx="14"/>'
                    + "".join(f'<text x="{f["x"] + f["w"] / 2:.0f}" y="{mid + big * (1.15 * i + .9):.0f}" font-size="{big:.0f}" text-anchor="middle">{esc(l)}</text>'
                              for i, l in enumerate(lines)) + "</g>")
    legend, tall = key(p, 300)
    terms = dict(x for b in spec["boards"] for x in terms_on(spec, b))
    words = (f'<div class="words"><p>{esc(spec.get("about", ""))}</p>' + "".join(f"<p><b>{esc(k)}:</b> {esc(v)}</p>" for k, v in sorted(terms.items(), key=lambda x: x[0].lower())) + "</div>"
             if terms or spec.get("about") else "")
    data = json.dumps({**det, "url": f"{repo_url}/blob/{commit}/" if repo_url and commit else "", "size": [round(p["w"]), round(p["h"])],
                       "trail": trail if done else [], "frames": {f["id"]: [round(f[k]) for k in "xywh"] for f in frames}}).replace("</", "<\\/")
    small = "".join(f'<rect x="{f["x"]:.0f}" y="{f["y"]:.0f}" width="{f["w"]:.0f}" height="{f["h"]:.0f}" rx="20"/>' for f in frames)
    page = PAGE
    for k, v in {"TITLE": esc(spec["title"]), "FACES": css_faces(), "LOOKS": looks(), "LOOK": LOOK, "CSS": css(lambda k: f"var(--{k})"),
                 "SHEETCSS": SHEET_CSS, "MENU": "".join(f'<option value="{esc(f["id"])}">{esc(f["title"])}</option>' for f in frames),
                 "UNDER": "".join(under), "PICTURES": draw(p, lambda n: n["name"]), "OVER": "".join(over), "SMALL": small,
                 "W": f'{p["w"]:.0f}', "H": f'{p["h"]:.0f}', "KEYH": str(tall), "KEY": legend, "WORDS": words, "SHEET": SHEET, "DATA": data}.items():
        page = page.replace(f"@@{k}@@", v)
    return page, m


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>@@TITLE@@</title><meta name="claude:search" content="A map of how a codebase works: all diagrams joined on one board. Drag and zoom, tap a block for the code behind it."><style>@@FACES@@
@@LOOKS@@
@@CSS@@
*{box-sizing:border-box} html,body{margin:0;height:100%;overflow:hidden;overscroll-behavior:none;background:color-mix(in srgb,var(--edge) 50%,var(--paper));color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif}
#map{position:fixed;inset:0;width:100%;height:100%;cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none} #map.drag{cursor:grabbing}
.frame{fill:var(--paper);stroke:var(--line);stroke-opacity:.6;stroke-width:1.5} .ft{font-size:20px;font-weight:600;fill:var(--ink)}
.far{visibility:hidden;cursor:zoom-in} .far rect{fill:var(--paper);fill-opacity:.8;stroke:var(--line);stroke-width:3} .far text{font-weight:600;fill:var(--ink)} .away .far{visibility:visible}
.away .main .e{stroke-width:7} .node,.arrow{cursor:pointer} .on .box{stroke:var(--accent);stroke-width:3} .arrow.on .e{stroke:var(--accent);stroke-width:3.4} .arrow.on .h{fill:var(--accent)}
.node:focus{outline:none} .node:focus-visible .box{stroke:var(--accent);stroke-width:3}
.ui{position:fixed;z-index:2;display:flex;gap:4px;align-items:center;background:var(--card);border:1px solid var(--edge);border-radius:10px;padding:4px}
.ui button,.ui select,.ui summary{min-width:44px;height:44px;border:0;border-radius:7px;background:none;color:var(--ink);font:inherit;font-weight:600;cursor:pointer;padding:0 10px}
.ui button:hover,.ui select:hover{background:var(--paper)} .ui :focus-visible{outline:2px solid var(--accent)} .ui option{background:var(--card);color:var(--ink)}
#top{top:calc(12px + env(safe-area-inset-top,0px));left:12px;max-width:calc(100vw - 24px)} #top select{max-width:min(330px,calc(100vw - 104px));text-overflow:ellipsis}
#zoom{right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px))} #zoom button{padding:0;font-size:20px} #zoom #fit{font-size:15px;padding:0 10px}
#walk{left:50%;transform:translateX(-50%);bottom:calc(12px + env(safe-area-inset-bottom,0px));white-space:nowrap} #walk span{min-width:104px;text-align:center;font-size:14px;color:var(--soft)}
#key{left:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));display:block} #key summary{list-style:none;display:grid;place-items:center} #key summary::-webkit-details-marker{display:none} #key svg{display:block;width:300px;height:auto} #key[open]{max-height:70vh;overflow:auto;overscroll-behavior:contain} #key .words{width:300px;box-sizing:border-box;padding:4px 14px 12px;font-size:13px;line-height:1.4} #key .words p{margin:6px 0}
#mini{position:fixed;right:12px;top:12px;z-index:1;width:190px;background:var(--card);border:1px solid var(--edge);border-radius:10px;padding:6px;cursor:pointer} #mini svg{display:block;width:100%;height:auto;max-height:190px}
#mini[hidden]{display:none} #mini rect{fill:var(--edge)} #mini #seen{fill:var(--accent);fill-opacity:.14;stroke:var(--accent);stroke-width:26}
@@SHEETCSS@@
#sheet{z-index:4} h4{margin:12px 0 2px} li{margin:6px 0;color:var(--soft)} ul{padding-left:18px} p{margin:4px 0 12px;color:var(--soft)} summary{cursor:pointer} code{font-family:ui-monospace,Menlo,monospace;font-size:.82em;overflow-wrap:anywhere;color:var(--ink)}
@media(min-width:800px){#sheet{left:auto;top:0;bottom:0;width:390px;max-height:none;border-top:0;border-left:1px solid var(--line)} .open #zoom{right:402px} .open #mini{display:none}}
@media(max-width:799px){#mini{display:none} #walk{left:12px;transform:none} #walk span{min-width:84px} #key{bottom:calc(72px + env(safe-area-inset-bottom,0px))} #zoom #out,#zoom #in{display:none} .open #key,.open #zoom{visibility:hidden} .open #walk{bottom:calc(46vh + 8px)}}
</style>@@LOOK@@</head><body>
<svg id="map" role="application" aria-label="@@TITLE@@. Arrow keys move, plus and minus zoom, 0 shows everything."><g id="world">@@UNDER@@@@PICTURES@@@@OVER@@</g></svg>
<div class="ui" id="top"><select aria-label="Go to a picture"><option value="">@@TITLE@@</option>@@MENU@@</select><button id="look">Dark</button></div>
<div id="mini" aria-hidden="true"><svg viewBox="0 0 @@W@@ @@H@@">@@SMALL@@<rect id="seen"/></svg></div>
<details class="ui" id="key"><summary>Key and words</summary><svg viewBox="0 0 300 @@KEYH@@" role="img" aria-label="What the lines, colours and shapes mean">@@KEY@@</svg>@@WORDS@@</details>
<div class="ui" id="walk" role="group" aria-label="Follow the main path"><button id="prev" aria-label="Previous step">‹</button><span aria-live="polite">Follow the path</span><button id="next" aria-label="Next step">›</button></div>
<div class="ui" id="zoom" role="group" aria-label="Zoom"><button id="out" aria-label="Zoom out">−</button><button id="in" aria-label="Zoom in">+</button><button id="fit">Fit</button></div>
<aside id="sheet" hidden aria-live="polite"></aside>
<script>const D=@@DATA@@;
@@SHEET@@
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)],map=$('#map'),world=$('#world'),seen=$('#seen'),body=document.body;
const calm=matchMedia('(prefers-reduced-motion:reduce)').matches,[W,H]=D.size;let x=0,y=0,k=1,run=0;
const low=()=>Math.min(innerWidth/W,innerHeight/H)*.6;
function paint(){world.setAttribute('transform',`translate(${x} ${y}) scale(${k})`);map.classList.toggle('away',k<.34);$('#mini').hidden=x>=0&&y>=0&&x+W*k<=innerWidth&&y+H*k<=innerHeight;
 for(const[a,v]of[['x',-x/k],['y',-y/k],['width',innerWidth/k],['height',innerHeight/k]])seen.setAttribute(a,v)}
function hold(){const m=80;x=Math.min(innerWidth-m,Math.max(m-W*k,x));y=Math.min(innerHeight-m,Math.max(m-H*k,y))}
function zoom(f,px=innerWidth/2,py=innerHeight/2){cancelAnimationFrame(run);const n=Math.min(3,Math.max(low(),k*f));x=px-(px-x)*n/k;y=py-(py-y)*n/k;k=n;hold();paint()}
function fly(cx,cy,n){cancelAnimationFrame(run);const side=innerWidth>=800&&!S.hidden?390:0,down=innerWidth<800&&!S.hidden?innerHeight*.46:0,a=[x,y,k],b=[(innerWidth-side)/2-cx*n,(innerHeight-down)/2-cy*n,n],t0=performance.now();
 if(calm){[x,y,k]=b;return paint()}
 const mid=(p,q,t)=>p+(q-p)*t;(function go(now){const t=Math.min(1,Math.max(0,(now-t0)/420)),e=1-(1-t)**3;k=a[2]*(b[2]/a[2])**e;
  const w0=(innerWidth/2-a[0])/a[2],h0=(innerHeight/2-a[1])/a[2],w1=(innerWidth/2-b[0])/b[2],h1=(innerHeight/2-b[1])/b[2];x=innerWidth/2-mid(w0,w1,e)*k;y=innerHeight/2-mid(h0,h1,e)*k;paint();if(t<1)run=requestAnimationFrame(go)})(t0)}
function fit(b,pad=24){const[bx,by,bw,bh]=b;fly(bx+bw/2,by+bh/2,Math.min(1.4,(innerWidth-2*pad)/bw,(innerHeight-2*pad-120)/bh))}
const all=()=>fit([0,0,W,H],14);
const real=new Map($$('#world .node:not(.portal):not(.end)').map(g=>[g.dataset.n,g]));
const mark=els=>{$$('.on').forEach(e=>e.classList.remove('on'));els.forEach(e=>e.classList.add('on'))};
function open(html){show(html);body.classList.add('open');const b=S.querySelector('button');b.onclick=()=>{S.hidden=true;body.classList.remove('open');mark([])}}
function visit(ref,near){const g=real.get(ref);if(!g)return;const m=g.transform.baseVal.getItem(0).matrix,b=g.querySelector('.box').getBBox();mark([g]);open(about(D.n[ref]));fly(m.e+b.width/2,m.f+b.height/2,near?Math.max(k,.9):Math.max(.9,Math.min(k,1.3)));
 const i=D.trail.indexOf(ref);if(i>=0){step=i;say()}}
let step=-1;const say=()=>$('#walk span').textContent=step<0?'Follow the path':`Step ${step+1} of ${D.trail.length}`;
if(!D.trail.length)$('#walk').remove();else{$('#next').onclick=()=>visit(D.trail[(step+1)%D.trail.length]);$('#prev').onclick=()=>visit(D.trail[(step<1?D.trail.length:step)-1])}
const pts=new Map();let moved=false,gap=0;
map.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button)return;cancelAnimationFrame(run);pts.set(e.pointerId,[e.clientX,e.clientY]);if(pts.size===1)moved=false;gap=0});
addEventListener('pointermove',e=>{const p=pts.get(e.pointerId);if(!p)return;const dx=e.clientX-p[0],dy=e.clientY-p[1];
 if(pts.size===1){if(!moved&&Math.hypot(dx,dy)<5)return;moved=true;map.classList.add('drag');x+=dx;y+=dy;hold();paint()}
 pts.set(e.pointerId,[e.clientX,e.clientY]);
 if(pts.size===2){moved=true;const[a,b]=[...pts.values()],g=Math.hypot(a[0]-b[0],a[1]-b[1]),c=[(a[0]+b[0])/2,(a[1]+b[1])/2];if(gap){x+=c[0]-mid2[0];y+=c[1]-mid2[1];zoom(g/gap,...c)}gap=g;mid2=c}});
let mid2=[0,0];for(const t of['pointerup','pointercancel'])addEventListener(t,e=>{pts.delete(e.pointerId);gap=0;if(!pts.size)map.classList.remove('drag')});
map.addEventListener('wheel',e=>{e.preventDefault();if(e.shiftKey){cancelAnimationFrame(run);x-=e.deltaX||e.deltaY;hold();return paint()}const d=e.deltaY*(e.deltaMode===1?18:e.deltaMode===2?300:1);zoom(Math.exp(-Math.max(-160,Math.min(160,d))*(e.ctrlKey?.01:.0022)),e.clientX,e.clientY)},{passive:false});
for(const t of['gesturestart','gesturechange'])addEventListener(t,e=>e.preventDefault());
map.addEventListener('click',e=>{if(moved)return;const far=e.target.closest('.far');if(far)return fit(D.frames[far.dataset.f]);
 const n=e.target.closest('.node');if(n){const ref=n.dataset.n;if(n.classList.contains('portal'))return visit(ref);if(n.classList.contains('end'))return;return tap(n)}
 const a=e.target.closest('[data-e]');if(a&&D.e[a.dataset.e]){mark($$(`.arrow[data-e="${CSS.escape(a.dataset.e)}"]`));open(proof(D.e[a.dataset.e]))}});
function tap(n){const ref=n.dataset.n;if(innerWidth<800)return visit(ref,true);mark([n]);open(about(D.n[ref]));const i=D.trail.indexOf(ref);if(i>=0){step=i;say()}
 const r=n.getBoundingClientRect();if(r.right>innerWidth-400)visit(ref,true)}
map.addEventListener('dblclick',e=>{if(!e.target.closest('.node,.far,[data-e]'))zoom(1.8,e.clientX,e.clientY)});
real.forEach(g=>{g.setAttribute('tabindex',0);g.setAttribute('role','button');g.setAttribute('aria-label',D.n[g.dataset.n]?.title||'');g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();visit(g.dataset.n)}};g.onfocus=()=>{if(g.matches(':focus-visible')){const m=g.transform.baseVal.getItem(0).matrix;fly(m.e+98,m.f+50,Math.max(k,.7))}}});
$('#in').onclick=()=>zoom(1.4);$('#out').onclick=()=>zoom(1/1.4);$('#fit').onclick=all;$('#top select').onchange=e=>{const b=D.frames[e.target.value];b?fit(b):all();e.target.selectedIndex=0;e.target.blur()};
$('#mini').addEventListener('pointerdown',e=>{const r=$('#mini svg').getBoundingClientRect(),s=Math.min(r.width/W,r.height/H);fly((e.clientX-r.left-(r.width-W*s)/2)/s,(e.clientY-r.top-(r.height-H*s)/2)/s,Math.max(k,.35))});
addEventListener('keydown',e=>{if(e.target.closest('input,select,aside,button,summary')&&e.key!=='Escape')return;const m={ArrowLeft:[90,0],ArrowRight:[-90,0],ArrowUp:[0,90],ArrowDown:[0,-90]}[e.key];
 if(m){e.preventDefault();cancelAnimationFrame(run);x+=m[0];y+=m[1];hold();paint()}else if(e.key==='+'||e.key==='=')zoom(1.3);else if(e.key==='-')zoom(1/1.3);else if(e.key==='0')all();else if(e.key==='Escape'&&!S.hidden)S.querySelector('button').click()});
addEventListener('resize',()=>{hold();paint()});
x=0;y=0;k=Math.min((innerWidth-28)/W,(innerHeight-148)/H);x=(innerWidth-W*k)/2;y=(innerHeight-H*k)/2;paint();if(k<.1)fit(Object.values(D.frames)[0]);
</script></body></html>"""
