"""Code-graph tools the index can stand on. All of them give the same thing back:

    [source file, line in the source function, target file, line of the target's definition, line of use, sure?, target name (optional), name as written on that line (optional)]

"sure?" is true, false (a good guess), or "one-of" (one of several that could run here, which proves nothing by itself).

To plug in another tool, add a function here, or write that list to a JSON file and pass its path to --graph.
Every tool works on a copy of the chosen source files, so nothing is written into the repo.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

NODE = Path(__file__).parent / "node" / "node_modules" / ".bin"


def _run(cmd, cwd, home):
    gone = [str(c) for c in cmd if isinstance(c, Path) and str(c).startswith(str(NODE)) and not c.exists()]
    if gone or not NODE.exists():
        raise SystemExit(f"{gone[0] if gone else NODE} is missing. Run 'truearrow setup' for this copy of truearrow.")
    env = {**os.environ, "HOME": str(home), "DO_NOT_TRACK": "1"}  # tools keep their caches and settings out of yours
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True)
    return r.stdout + r.stderr


def codegraph(root, home, files):
    """github.com/colbymchenry/codegraph (MIT). Many languages, finds most callbacks."""
    log = _run([NODE / "codegraph", "init", root], root, home)
    db = Path(root) / ".codegraph/codegraph.db"
    if not db.exists():
        raise SystemExit("codegraph made no graph (run 'truearrow setup'?):\n" + log[-800:])
    q = """select s.file_path, s.start_line, t.file_path, t.start_line, e.line, e.metadata from edges e
           join nodes s on s.id = e.source join nodes t on t.id = e.target where e.kind in ('calls', 'references')"""
    con = sqlite3.connect(db)
    rows = [[a, b, c, d, n or b, json.loads(m or "{}").get("confidence", 1) >= 0.7] for a, b, c, d, n, m in con.execute(q)]
    con.close()
    return rows


def graphify(root, home, files):
    """github.com/Graphify-Labs/graphify (Apache-2.0). Many languages, misses calls on objects of unclear type."""
    exe = Path(sys.executable).with_name("graphify")
    log = _run([exe if exe.exists() else "graphify", "extract", root, "--code-only", "--out", home], root, home)
    found = list(Path(home).rglob("graph.json"))
    if not found:
        raise SystemExit("graphify made no graph (pip install graphifyy?):\n" + log[-800:])
    g = json.loads(found[0].read_text())
    line = lambda x: int((re.match(r"L(\d+)", str(x.get("source_location") or "")) or [0, 0])[1])
    nodes, rows = {n["id"]: n for n in g["nodes"]}, []
    for e in g.get("links") or g.get("edges"):
        s, t = nodes.get(e["source"], {}), nodes.get(e["target"], {})
        if e["relation"] in ("calls", "indirect_call") and s.get("source_file") and t.get("source_file"):
            for at in [e] + list(e.get("also_seen") or []):
                rows.append([s["source_file"], line(s), t["source_file"], line(t), line(at), e.get("confidence") == "EXTRACTED"])
    return rows


def _scip(path, root):
    """Read a SCIP index: which name on which line means which definition."""
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
    F = descriptor_pb2.FieldDescriptorProto
    f = descriptor_pb2.FileDescriptorProto(name="scip_part.proto", package="truearrow", syntax="proto3")
    for msg, fields in (("Occ", [("range", 1, F.TYPE_INT32, 3, None), ("symbol", 2, F.TYPE_STRING, 1, None), ("roles", 3, F.TYPE_INT32, 1, None)]),
                        ("Doc", [("path", 1, F.TYPE_STRING, 1, None), ("occ", 2, F.TYPE_MESSAGE, 3, ".truearrow.Occ")]),
                        ("Index", [("docs", 2, F.TYPE_MESSAGE, 3, ".truearrow.Doc")])):
        m = f.message_type.add(name=msg)
        for name, num, typ, label, tn in fields:
            m.field.add(name=name, number=num, type=typ, label=label, type_name=tn)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(f)
    index = message_factory.GetMessageClass(pool.FindMessageTypeByName("truearrow.Index"))()
    index.ParseFromString(Path(path).read_bytes())
    defs, col = {}, {}
    for doc in index.docs:
        text = None
        for o in doc.occ:
            if o.roles & 1:
                if text is None:
                    text = (Path(root) / doc.path).read_text(errors="replace").split("\n")
                key = (doc.path, o.symbol) if o.symbol.startswith("local ") else o.symbol
                if o.range[1] < col.get(key, 10 ** 9):  # a function written inside a method shares its symbol with a method of that name: the outer one is meant
                    col[key], defs[key] = o.range[1], (doc.path, o.range[0] + 1, text[o.range[0]][o.range[1]:o.range[-1]])
    rows = []
    for doc in index.docs:
        text = (Path(root) / doc.path).read_text(errors="replace").split("\n") if doc.occ else []
        for o in doc.occ:
            d = defs.get((doc.path, o.symbol) if o.symbol.startswith("local ") else o.symbol)
            if d and not o.roles & 1:
                rows.append([doc.path, o.range[0] + 1, d[0], d[1], o.range[0] + 1, True, d[2], text[o.range[0]][o.range[1]:o.range[-1]]])
    return rows


def scip_python(root, home, files):
    """github.com/sourcegraph/scip-python (MIT). Python only, a full type checker: slowest and most exact."""
    env, out = Path(home) / "env.json", Path(home) / "index.scip"
    env.write_text("[]")
    log = _run([NODE / "scip-python", "index", ".", "--project-name", "p", "--project-version", "1", "--environment", env, "--output", out], root, home)
    if not out.exists():
        raise SystemExit("scip-python made no index (npm install @sourcegraph/scip-python in truearrow/node):\n" + log[-800:])
    return _scip(out, root)


def _jsonc(path):
    """tsconfig files may hold comments and trailing commas."""
    t = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", path.read_text(), flags=re.S)
    try:
        return json.loads(re.sub(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', lambda m: m[1] or "", t))
    except json.JSONDecodeError:
        return {}


def _ts_project(root, folder, files):
    """One project over everything in a folder, keeping the repo's own path names and adding its workspace packages."""
    base = folder / "tsconfig.json"
    cfg, seen, paths = {}, base, {}
    while seen.exists():  # paths may sit in a config this one extends
        cfg = _jsonc(seen)
        opts = cfg.get("compilerOptions", {})
        if "paths" in opts:
            at = (seen.parent / opts.get("baseUrl", ".")).resolve()
            paths = {k: [os.path.relpath(at / x, folder) for x in v] for k, v in opts["paths"].items()}
            break
        up = cfg.get("extends")
        if not isinstance(up, str) or not up.startswith("."):
            break
        seen = (seen.parent / up).with_suffix(".json") if not up.endswith(".json") else seen.parent / up
    for pkg in root.rglob("package.json"):  # packages that import each other by name, with nothing installed
        try:
            name = json.loads(pkg.read_text()).get("name")
        except (json.JSONDecodeError, AttributeError):
            continue
        if name and pkg.parent != root:
            d = os.path.relpath(pkg.parent, folder)
            paths.setdefault(name, [f"{d}/src/index.ts", f"{d}/index.ts", f"{d}/src/index.tsx"])
            paths.setdefault(name + "/*", [f"{d}/src/*", f"{d}/*", f"{d}/src/*/index.ts"])
    paths = {k: [x if x.startswith(".") else "./" + x for x in v] for k, v in paths.items()}
    mine = folder / "tsconfig.truearrow.json"
    mine.write_text(json.dumps({
        **({"extends": "./tsconfig.json"} if base.exists() else {}),
        "compilerOptions": {"allowJs": True, "checkJs": False, "skipLibCheck": True, "types": [], "composite": False, "incremental": False,
                            "noEmit": True, "paths": paths, **({} if base.exists() else {"target": "esnext", "module": "nodenext", "jsx": "preserve"})},
        "files": [os.path.relpath(root / f, folder) for f in files if (root / f).is_relative_to(folder)], "references": [], "include": []}))
    return mine


def _ts_projects(root, files):
    """The outermost folders with a tsconfig, or the whole repo."""
    tops = [root] if (root / "tsconfig.json").exists() else sorted({p.parent for p in root.rglob("tsconfig.json")})
    tops = [d for d in tops if not any(o != d and o in d.parents for o in tops)]
    if any(not any((root / f).is_relative_to(d) for d in tops) for f in files):
        tops = [root]  # some file sits outside them all
    return [_ts_project(root, d, files) for d in tops if any((root / f).is_relative_to(d) for f in files)]


def _big():
    """Large repos need more memory than Node's default: allow three quarters of the machine."""
    gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    return f"--max-old-space-size={int(gb * 768)}"


def typescript(root, home, files):
    """The TypeScript compiler itself (Apache-2.0), asked by node/tslinks.mjs. Follows calls through objects and interfaces."""
    out = Path(home) / "links.jsonl"
    log = _run(["node", _big(), NODE.parent.parent / "tslinks.mjs", root, out, *_ts_projects(root, files)], root, home)
    rows = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    if not rows and "Error" in log:
        raise SystemExit("the TypeScript reader failed (run 'truearrow setup'?):\n" + log[-800:])
    return rows


def scip_typescript(root, home, files):
    """github.com/sourcegraph/scip-typescript (Apache-2.0). Same compiler, loses calls on objects whose type has no name."""
    out = Path(home) / "index.scip"
    log = _run(["node", _big(), NODE / "scip-typescript", "index", *_ts_projects(root, files), "--no-progress-bar", "--output", out], root, home)
    if not out.exists():
        raise SystemExit("scip-typescript made no index (run 'truearrow setup'?):\n" + log[-800:])
    return _scip(out, root)


TOOLS = {"codegraph": codegraph, "graphify": graphify, "scip-python": scip_python, "typescript": typescript, "scip-typescript": scip_typescript}
JS = {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"}
KNOWS_TYPES = {"scip-python", "typescript", "scip-typescript"}  # their answer beats the harness's own reading of types
KNOWS_ALL = {"typescript"}  # and where they see no link, the harness doesn't look for one


def pick(tool, files):
    """Which tool reads which files. auto: a type checker where there is one, codegraph for the rest."""
    if tool != "auto":
        return {tool: files}
    out = {}
    for f in files:
        ext = Path(f).suffix
        t = "scip-python" if ext == ".py" else "typescript" if ext in JS else "codegraph"
        out.setdefault(t, []).append(f)
    return out


def links(tool, repo, files, around=()):
    """`around`: other source files of the repo, there to be imported, not reported on."""
    if tool not in TOOLS:
        if Path(tool).is_file():
            return json.loads(Path(tool).read_text())
        raise SystemExit(f"--graph must be one of {', '.join(TOOLS)}, or a JSON file of links")
    with tempfile.TemporaryDirectory() as tmp:
        root, home = Path(tmp) / "src", Path(tmp) / "home"
        home.mkdir()
        ts = tool in ("typescript", "scip-typescript")
        for f in set(files) | {f for f in around if ts and Path(f).suffix in JS}:
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(repo) / f, root / f)
        if ts:  # how imports find their files
            for d, dirs, names in os.walk(repo):
                dirs[:] = [x for x in dirs if x != "node_modules" and not x.startswith(".")]
                for n in names:
                    if n == "package.json" or re.match(r"[tj]sconfig.*\.json$", n):
                        to = root / os.path.relpath(d, repo) / n
                        to.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(Path(d) / n, to)
        return TOOLS[tool](root.resolve(), home.resolve(), files)
