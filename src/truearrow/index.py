"""Code graph: which functions exist, where they live, and what each one uses.

A code-graph tool (see graphs.py, any of them runs locally without a model) supplies
the call edges. This module adds what a flow diagram needs on top:
  * the exact line span of every function and class, and where branches and loops start
  * every line on which one function names another, not just one line per pair
  * functions handed over as a value (callbacks, stage tables, registries)
  * whose method `obj.run()` is, where the tool did not know or guessed
Every edge keeps the lines it was read from, so an arrow can be checked later.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import graphs
from .services import scan

GRAMMARS = {
    ".py": ("python", "language"), ".js": ("javascript", "language"), ".jsx": ("javascript", "language"),
    ".mjs": ("javascript", "language"), ".cjs": ("javascript", "language"),
    ".mts": ("typescript", "language_typescript"), ".cts": ("typescript", "language_typescript"),
    ".ts": ("typescript", "language_typescript"), ".tsx": ("typescript", "language_tsx"),
    ".go": ("go", "language"), ".rs": ("rust", "language"), ".java": ("java", "language"),
    ".rb": ("ruby", "language"), ".php": ("php", "language_php"), ".cs": ("c_sharp", "language"),
    ".kt": ("kotlin", "language"), ".swift": ("swift", "language"), ".scala": ("scala", "language"),
    ".c": ("c", "language"), ".h": ("c", "language"), ".cpp": ("cpp", "language"), ".cc": ("cpp", "language"),
    ".hpp": ("cpp", "language"), ".lua": ("lua", "language"), ".ex": ("elixir", "language"),
}
SKIP = {".git", "node_modules", "venv", ".venv", "dist", "build", "__pycache__", "vendor", "graphify-out", "target"}
TEST = re.compile(r"(^|/)(tests?|__tests__|__mocks__|spec|e2e|fixtures|testing|test[-_](utils?|helpers?|support|fixtures?))(/|$)"
                  r"|(^|/)(test_[^/]*|conftest)\.py$|[._-](test|spec|e2e|mocks?|fixtures?|stories)(-[\w-]+)?\.\w+$"
                  r"|[._-](test|e2e)[._-][^/]*$|\.d\.[cm]?ts$|(^|/)test-(utils?|helpers?|support|fixtures?)[^/]*$")
TESTING = re.compile(rb"""(from|require\()\s*["'](vitest|@jest/globals|node:test|@playwright/test|mocha|chai)["']|^import pytest\b""", re.M)
FUNCY = ("arrow_function", "function_expression", "function", "generator_function")
DEF = re.compile(r"(function|method|class|struct|interface|trait|impl|enum|constructor|module)\w*_?(definition|declaration|item|specifier)$"
                 r"|^(method|class|module|singleton_method|function_definition)$")
CLASSY = re.compile(r"class|struct|interface|trait|impl|enum|module")
CALLY = re.compile(r"call|invocation|new_expression|object_creation|macro_invocation")
NAMEY = re.compile(r"identifier$|^constant$|^simple_identifier$|^name$")
BRANCH = re.compile(r"^(if|elif|else|unless|while|until|for|foreach|match|switch|case|when|conditional|ternary|except|catch|try|guard|select|loop|do)(_|$)"
                    r"|(_case|_arm|_clause|conditional_expression|ternary_expression)$")
WEAK = {"inherits", "unsure", "one-of", "call-by-unique-name", "runs-handed"}  # links that prove no chain of calls. "runs-handed" proves one arrow by itself
CALLS = ("call", "call-by-receiver")
EXIT = {"return": "returns", "raise": "raises", "throw": "raises", "break": "breaks", "continue": "continues"}
ANYFUNC = re.compile(r"^(function|method|arrow|lambda|closure|generator|constructor|func_literal)\w*$")
QUITS = re.compile(r"^((os|sys|process|syscall|runtime|std::process)(\.|::))?_?([eE]xit|abort|Goexit)$|^panic!?$|^(log|glog|klog|logger|logrus)\.(Fatal|Panic)(f|ln|w)?$|^(unreachable|unimplemented|todo)!$")
LOOP = re.compile(r"^(while|for|foreach|loop|until|do)(_|$)")


def last(qual):
    """The bare name: Agent.run#2 -> run."""
    return re.sub(r"#\d+$", "", qual).split(".")[-1]


KEYED = re.compile(r"""((?:pass(?:word|wd|phrase)?|pwd|secret|token|api_?key|access_?key|private_?key|credentials?)\w*["']?\s*(?::\s*\w+\s*)?[:=]\s*[brfu]{0,2}["'`])([^"'`\s]{6,})(?=["'`])""", re.I)
SHAPED = re.compile(r"\b(AKIA[0-9A-Z]{12,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{16,}|sk_(live|test)_\w{10,}|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{15,}\.[\w-]{10,}\.[\w-]+)|(?<=://)[^/\s:@\"']+:[^/\s@\"'{}$]+(?=@)")


def hide(text):
    """A line of code without passwords and keys that are written straight into it. Pages are passed on, so none may get in."""
    return SHAPED.sub("(hidden)", KEYED.sub(lambda m: m[1] + "(hidden)", text))


def repo_name(origin, folder):
    """What the repo is called, safe in a file name: from its git remote, or else its folder."""
    remote = re.search(r"[/:]([^/:]+?)(\.git)?/*$", origin.strip())
    for x in (remote[1] if remote else "", Path(folder).name):
        x = re.sub(r"[^\w.-]+", "-", x).strip("-.")[:60].strip("-.")
        if x:
            return x
    return "repo"


def _parser(ext):
    from tree_sitter import Language, Parser
    mod, fn = GRAMMARS[ext]
    m = importlib.import_module(f"tree_sitter_{mod}")
    return Parser(Language(getattr(m, fn)()))


def never(call, stops, inside):
    """Does this call end the path? `call` is written as in the code: die, self.fail, os.Exit."""
    owner, name = call.rpartition(".")[0], last(call)
    return bool(QUITS.match(call)) or name in stops and (owner in ("", "self", "this", "cls") or name not in inside and not re.search(r"(?i)log|console", owner))


class _File:
    """Definitions, names used, branches and loops of one source file."""

    def __init__(self, rel, src, parser):
        self.rel = rel
        self.defs, self.uses, self.branches, self.loops = [], [], set(), []
        self.splits = []                    # places where the path can go two ways, see _split
        self.handed = []                    # functions written straight into an object: (writer, function, line)
        self.blind = []                     # (scope, line) of calls to something held in a variable or a table
        self.typed = set()                  # (line, name) used only as a type
        self.kept = set()                   # names of fields that something is assigned to: self.x = ...
        self.part = set()                   # (line, name) used as the a of a.b
        self.brought = {}                   # name -> the module it says it comes from
        self.params = {}                    # (function, first line) -> its parameters in order, without self
        self.args = []                      # (scope, line, called name, call's line, name handed over, place, keyword)
        self.final = {}                     # (function, first line) -> what its last statement calls
        self.bases = {}                     # class -> names of its parents
        self.hints = defaultdict(set)       # (scope, variable) -> names of types it was given
        tree = parser.parse(src)
        self._walk(tree.root_node, [], None)

    def _name(self, node):
        n = node.child_by_field_name("name")
        if n is None and node.type == "impl_item":
            n = node.child_by_field_name("type")
        if n is None:
            d = node.child_by_field_name("declarator")
            while d is not None and d.child_by_field_name("declarator") is not None:
                d = d.child_by_field_name("declarator")
            n = d
        return n

    def _walk(self, root, *_):
        stack = [(root, (), False)]
        while stack:
            node, scope, _ = stack.pop()
            t, start = node.type, node.start_point.row + 1
            if BRANCH.search(t) and node.is_named:
                self.branches.add(start)
                if LOOP.search(t):
                    self.loops.append((start, node.end_point.row + 1))
                self._split(node)
            self._hint(node, scope)
            if t == "import_from_statement" and node.child_by_field_name("module_name") is not None:  # Python
                for c in node.children_by_field_name("name"):
                    if c.type == "dotted_name":
                        self.brought[c.text.decode("utf8", "replace")] = node.child_by_field_name("module_name").text.decode("utf8", "replace")
            if CALLY.search(t) and node.is_named and (f := node.child_by_field_name("function")) is not None and re.search(r"subscript", f.type):
                self.blind.append((".".join(scope), start))
            if CALLY.search(t) and node.is_named:
                self._args(node, scope)
            name, fn = None, node
            struct = t == "type_spec" and node.child_by_field_name("type") is not None and node.child_by_field_name("type").type in ("struct_type", "interface_type")  # Go
            if struct or DEF.search(t):
                name = self._name(node)
            elif t in ("variable_declarator", "public_field_definition", "field_definition", "pair", "assignment_expression"):
                v = node.child_by_field_name("value") or node.child_by_field_name("right")
                while v is not None and re.match(r"(as|satisfies|parenthesized|non_null)_expression$", v.type) and v.named_children:  # f = (() => ...) as Type
                    v = v.named_children[0]
                if v is not None and (v.type in FUNCY or t != "pair" and self._wraps(v)):
                    fn = v
                    name = next((c for c in map(node.child_by_field_name, ("name", "property", "key", "left")) if c is not None), None)
                    if name is not None and name.type == "member_expression":
                        name = name.child_by_field_name("property")
                    if name is not None and not re.match(r"#?[\w$]+$", name.text.decode("utf8", "replace")):
                        name = None  # a destructured or computed name
            if name is not None:
                text = name.text.decode("utf8", "replace").split("::")[-1].split("<")[0]
                if text.startswith("["):  # [Symbol.dispose]() has a name too, but dots separate names here
                    text = text.replace(".", ":")
                if scope and t == "pair" or t == "method_definition" and node.parent.type == "object":
                    self.handed.append((".".join(scope), ".".join(scope + (text,)), start))
                if t == "method_declaration" and node.child_by_field_name("receiver") is not None:  # Go
                    m = re.search(rb"\*?\s*(\w+)\s*(\[.*\])?\)$", node.child_by_field_name("receiver").text)
                    if m:
                        scope = (m.group(1).decode(),)
                scope = scope + (text,)
                self.defs.append((".".join(scope), start, node.end_point.row + 1,
                                  "class" if struct or CLASSY.search(t) and "method" not in t else "func",
                                  name.start_point.row + 1, *self._decorators(node)))
                def_name = name.id
                self.params[(".".join(scope), start)] = self._params(fn)
                self.final[(".".join(scope), start)] = self._never(fn.child_by_field_name("body"))
                if CLASSY.search(t) and "method" not in t:
                    up = [c for c in node.children if re.search(r"superclass|heritage|base|implements|extends|delegation|argument_list", c.type)]
                    self.bases[".".join(scope)] = {n for c in up for n in re.findall(r"[A-Za-z_]\w*", c.text.decode("utf8", "replace"))}
            else:
                def_name = None
            if NAMEY.search(t) and node.child_count == 0:
                self._use(node, scope)
            for c in reversed(node.children):
                if c.id != def_name:
                    stack.append((c, scope, False))

    @staticmethod
    def _params(node):
        """Names of a function's parameters in order. One without a single name (a pattern) keeps its place."""
        box = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
        if box is None:
            return []
        out = []
        for c in [box] if NAMEY.search(box.type) else [c for c in box.named_children if c.type != "comment"]:
            many = c.children_by_field_name("name") if c.type == "parameter_declaration" else []  # Go: a, b func()
            p = c.child_by_field_name("pattern") or c.child_by_field_name("name") or c
            while p is not None and not NAMEY.search(p.type):
                p = p.named_children[0] if p.named_children and not re.search(r"pattern|splat", p.type) else None
            out += [m.text.decode("utf8", "replace") for m in many] or [p.text.decode("utf8", "replace") if p is not None else ""]
        return out[1:] if out[:1] in (["self"], ["cls"], ["this"]) else out

    def _args(self, node, scope):
        """Names handed over in a call, each with its place, to tell later which function a parameter stands for."""
        f, box = node.child_by_field_name("function") or node.child_by_field_name("constructor"), node.child_by_field_name("arguments")
        called = re.search(rb"(\w+)$", f.text) if f is not None else None
        if box is None or not called:
            return
        for n, c in enumerate(c for c in box.named_children if c.type != "comment"):
            key = c.child_by_field_name("name") if c.type == "keyword_argument" else None
            v = c.child_by_field_name("value") if key is not None else c
            m = re.search(rb"^(?:(?:self|this|cls)\.)?(\w+)$", v.text) if v is not None else None
            if m:
                self.args.append((".".join(scope), v.end_point.row + 1, called[1].decode(), f.end_point.row + 1, m[1].decode(), n, key.text.decode() if key is not None else None))

    @staticmethod
    def _quits(n):
        """What the last statement of a block calls, as written: the program may stop there, as with os.Exit(1)."""
        while n is not None and re.search(r"block|clause|body|suite|statement_list|expression_statement|macro_invocation", n.type):
            kids = [c for c in n.named_children if c.type != "comment"]
            if n.type == "macro_invocation" and kids:
                return kids[0].text.decode("utf8", "replace") + "!"
            n = kids[-1] if kids else None
        f = n.child_by_field_name("function") if n is not None and CALLY.search(n.type) else None
        return f.text.decode("utf8", "replace")[:60] if f is not None else None

    @staticmethod
    def _never(body):
        """What keeps a function from ever going back to its caller: the call it ends with, or "raise". None if it can return."""
        if body is None or re.search(rb"\b(return|yield)\b|(?i:not.?implemented)", body.text):  # the last one: a subclass has the real code
            return None
        kids = [c for c in body.named_children if c.type != "comment"]
        return "raise" if kids and re.match(r"raise|throw", kids[-1].type) else _File._quits(body)

    @staticmethod
    def _decorators(node):
        """First line of what stands above a function (@tool("send") and the like), and the names used there."""
        up, found = node.parent, [c for c in node.children if c.type == "decorator"]
        if up is not None and up.type == "decorated_definition":  # Python
            found += [c for c in up.children if c.type == "decorator"]
        elif up is not None:  # TypeScript puts them beside a method, or beside `export`
            c = node.prev_sibling
            while c is not None and c.type == "decorator":
                found.append(c)
                c = c.prev_sibling
        names = [re.match(r"@\s*([\w.]+)", c.text.decode("utf8", "replace")) for c in found]
        return min((c.start_point.row + 1 for c in found), default=None), sorted({m[1].split(".")[-1] for m in names if m})

    def _split(self, node):
        """One question the code asks: [line, kind, lines if yes, how yes ends, lines if no, how no ends, function lines, loop lines]."""
        t, line = node.type, node.start_point.row + 1
        rows = lambda n: [n.start_point.row + 1, max(n.start_point.row + 1, n.end_point.row + (n.end_point.column > 0))] if n is not None else None  # some grammars count the line break

        def ends(n):  # does this arm leave the function or the loop?
            while n is not None and not n.type.split("_")[0] in EXIT:
                kids = [c for c in n.named_children if c.type != "comment"]
                if not kids or not re.search(r"block|clause|body|suite|statement_list|case", n.type):
                    q = _File._quits(n)
                    return f"call {q}" if q else None  # settled once every function is known, see build
                n = kids[-1]
            return EXIT[n.type.split("_")[0]] if n is not None else None
        yes = no = None
        if re.match(r"(if|elif|unless|guard)(_|$)", t):
            kind, yes = "if", node.child_by_field_name("consequence") or node.child_by_field_name("body")
            others = node.children_by_field_name("alternative")
            if t == "elif_clause":  # Python: what follows an elif is the next clause of the same if
                sib = [c for c in node.parent.children if c.type in ("elif_clause", "else_clause") and c.start_byte > node.start_byte]
                others = sib
            if others:
                no = others[0]
                last_ = others[-1]
        elif re.search(r"ternary|conditional_expression", t):
            kind, yes, no = "choice", node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
            if yes is None and node.named_child_count == 3:  # Python: a if c else b
                yes, no = node.named_children[0], node.named_children[2]
            last_ = no
        elif re.search(r"^(switch_)?(case|default)(_clause|_statement|_arm)?$|_case$|_arm$|switch_default", t):
            kind, yes = "case", node
        elif re.match(r"(except|catch|rescue)", t):
            kind, yes = "error", node.child_by_field_name("body") or next((c for c in node.named_children if "block" in c.type), node)
        elif LOOP.search(t):
            kind, yes = "loop", node.child_by_field_name("body")
        else:
            return
        fn, loop, tried = node.parent, None, None
        while fn is not None and not ANYFUNC.match(fn.type):
            if loop is None and LOOP.search(fn.type) and fn.is_named:
                loop = rows(fn)
            if tried is None and fn.type.startswith("try") and kind == "error":
                tried = rows(fn.child_by_field_name("body"))
            fn = fn.parent
        if yes is None or fn is None:
            return  # code that runs once when the file loads
        a, b = rows(yes), None
        if no is not None:
            b = [no.start_point.row + 1, last_.end_point.row + 1]
        self.splits.append([line, kind, a, ends(yes), b, ends(no) if no is not None and kind == "if" and no.type == "else_clause" else None,
                            rows(fn), loop, tried])

    @staticmethod
    def _wraps(v):
        """x = wrap(() => ...): the wrapped function goes by the name x (lazy loaders, memo, debounce)."""
        if v.type != "call_expression" or v.child_by_field_name("arguments") is None \
                or v.child_by_field_name("function").type != "identifier":
            return False
        return any(c.type in FUNCY for c in v.child_by_field_name("arguments").children)

    def _hint(self, node, scope):
        """Remember `x: Thing`, `x = Thing(...)` and `x = Thing.make(...)`, to tell later whose method x.run() is."""
        t = node.type
        if re.match(r"for_(in_)?(statement|clause)$", t) and node.child_by_field_name("left") is not None:
            for v in re.findall(r"\w+", node.child_by_field_name("left").text.decode("utf8", "replace")):
                self.hints[(".".join(scope), v)].add("?")
            return
        if not re.search(r"parameter|assignment|field|property|variable_declarator|var_spec|let_declaration|short_var_declaration", t):
            return
        left = next((c for c in map(node.child_by_field_name, ("left", "name", "pattern", "declarator", "property")) if c is not None), None) \
            or next((c for c in node.children if c.type == "identifier"), None)
        if left is None:
            return
        var = re.search(r"(\w+)$", left.text.decode("utf8", "replace"))
        typ = node.child_by_field_name("type")
        val = node.child_by_field_name("right") or node.child_by_field_name("value")
        types = set(re.findall(r"[A-Za-z_]\w*", typ.text.decode("utf8", "replace"))) if typ is not None else set()
        if val is not None and not types:
            m = re.match(rb"\s*(?:await\s+|new\s+)?(?:make\()?&?(?:[a-z]\w*\.)?(_*[A-Z]\w*)\s*[(.{,)]" if t == "short_var_declaration" else rb"\s*(?:await\s+|new\s+)?&?(_*[A-Z]\w*)\s*[(.{]", val.text[:120])
            if m:
                types = {m[1].decode()}
        if var and "." in left.text.decode("utf8", "replace") and val is not None:
            self.kept.add(var[1])
        if var and (types or "." not in left.text.decode("utf8", "replace")):
            self.hints[(".".join(scope), var[1])] |= types or {"?"}  # a local of unknown type hides same-named ones elsewhere

    def _use(self, node, scope):
        """Record a name with how it is used: called, or handed over as a value."""
        p, top = node.parent, node
        owner = None
        if p is not None and re.search(r"attribute|member|selector|field|navigation|scoped", p.type):
            if p.children and p.children[-1].end_byte != node.end_byte and p.type != "call":
                self.part.add((node.start_point.row + 1, node.text.decode("utf8", "replace")))
                return  # the object part of a.b, not the b
            obj = p.children[0]
            owner = obj.text.decode("utf8", "replace")[:60] if obj.id != node.id else None
            top, p = p, p.parent
        called = False
        if p is not None and CALLY.search(p.type):
            f = p.child_by_field_name("function") or p.child_by_field_name("constructor") or p.child_by_field_name("name") \
                or p.child_by_field_name("method") or p.child_by_field_name("type") or (p.children[0] if p.children else None)
            called = f is not None and (f.id == top.id or f.id == node.id)
        up = p.parent if p is not None and p.type in ("dotted_name", "aliased_import") else p
        if up is not None and not called and re.search(r"import|parameter|type|decorator|annotation|package", up.type):
            self.typed.add((node.start_point.row + 1, node.text.decode("utf8", "replace")))
            return
        if p is not None and p.type == "keyword_argument" and p.children[0].id == node.id:
            return
        if p is not None and p.type in ("assignment", "variable_declarator") and p.children[0].id == top.id:
            return
        self.uses.append((".".join(scope), node.text.decode("utf8", "replace"), node.start_point.row + 1, called, owner))


def _read(job):
    """Parse one file. Runs in a worker process, so it returns plain data."""
    root, rel = job
    try:
        ext = Path(rel).suffix
        if ext not in _read.parsers:
            _read.parsers[ext] = _parser(ext)
        src = (Path(root) / rel).read_bytes()
        f = _File(rel, src, _read.parsers[ext])
        f.services = scan(src.decode("utf8", "replace"))
        f.hints = dict(f.hints)
        return rel, f, None
    except Exception as e:  # a file that cannot be parsed is reported, never hidden
        return rel, None, f"{rel}: {type(e).__name__}"


_read.parsers = {}


class Index:
    """Load with Index.open(path); see README for the stored layout."""

    def __init__(self, data):
        self.repo = data["repo"]
        self.name = data.get("name") or repo_name("", self.repo)  # goes on every file and page
        self.sym = data["symbols"]          # id -> {file, qual, a, b, kind}
        self.edges = data["edges"]          # [src, dst, how, [lines]]
        self.branches = {f: set(v) for f, v in data["branches"].items()}
        self.loops = data["loops"]
        self.splits = data.get("splits", {})
        self.stops, self.inside = set(data.get("stops", ())), set(data.get("inside", ()))  # functions that never go back to their caller
        self.services = data.get("services")
        self.blind = data.get("blind", {})  # id -> lines that call something held in a variable or a table
        self.commit = data.get("commit")
        self.stats = data.get("stats", {})
        self.out, self.inn = defaultdict(list), defaultdict(list)
        for s, d, how, lines in self.edges:
            self.out[s].append((d, how, lines))
            self.inn[d].append((s, how, lines))
        self.byname, self.byfile = defaultdict(list), defaultdict(list)
        for i, s in self.sym.items():
            self.byname[last(s["qual"])].append(i)
            self.byfile[s["file"]].append(i)
        self._text = {}

    # -- building ---------------------------------------------------------
    @classmethod
    def build(cls, repo, out, include=None, tests=False, graph="auto"):
        repo = Path(repo).resolve()
        files, around = [], []
        for d, dirs, names in os.walk(repo):
            dirs[:] = sorted(x for x in dirs if x not in SKIP and not x.startswith("."))
            for n in sorted(names):
                rel = os.path.relpath(os.path.join(d, n), repo)
                if Path(n).suffix in GRAMMARS and (tests or not TEST.search(rel) and not TESTING.search((repo / rel).read_bytes()[:8000])):
                    (files if not include or any(rel.startswith(p) for p in include) else around).append(rel)
        symbols, parsed, failed = {}, {}, []
        with ProcessPoolExecutor() as pool:
            for rel, f, problem in pool.map(_read, [(str(repo), rel) for rel in files], chunksize=32):
                if problem:
                    failed.append(problem)
                else:
                    parsed[rel] = f
        for rel, f in parsed.items():
            # the longest body keeps the plain name; overload stubs and same-named siblings get a number
            for qual, a, b, kind, nameline, above, deco in sorted(f.defs, key=lambda d: d[1] - d[2]):
                sid, n = f"{rel}:{qual}", 2
                while sid in symbols:
                    sid, n = f"{rel}:{qual}#{n}", n + 1
                symbols[sid] = {"file": rel, "qual": sid[len(rel) + 1:], "a": a, "b": b, "kind": kind, "n": nameline}
                if deco:
                    symbols[sid] |= {"d": above, "deco": deco}
        edges = defaultdict(lambda: defaultdict(set))
        stubs = {i: re.sub(r"#\d+$", "", i) for i, s in symbols.items() if "overload" in s.get("deco", ())}  # @overload: only a type, never runs
        stubs = {i: b for i, b in stubs.items() if b not in stubs}
        rows, typed_files, closed = [], set(), set()
        used = graphs.pick(graph, [f for f in files if f in parsed])
        for tool, part in used.items():
            rows += graphs.links(tool, repo, part, around)
            if tool in graphs.KNOWS_TYPES:
                typed_files |= set(part)
            if tool in graphs.KNOWS_ALL:
                closed |= set(part)
        known, alias = cls._merge(rows, symbols, edges, parsed, stubs)
        for i in stubs:
            del symbols[i]
        byname, same = defaultdict(list), defaultdict(list)
        for i, s in symbols.items():
            byname[last(s["qual"])].append(i)
            same[(s["file"], re.sub(r"#\d+", "", s["qual"]))].append(i)

        def around_(rel, scope, line):  # functions of one name in one scope: the one that holds this line
            got = [i for i in same.get((rel, scope), ()) if symbols[i]["a"] <= line <= symbols[i]["b"]]
            return min(got, key=lambda i: symbols[i]["b"] - symbols[i]["a"]) if got else f"{rel}:{scope}"

        def local(rel, scope, name, line):  # a function written inside the one that uses it hides others of that name
            for n in cls._scopes(scope):
                got = sorted(same.get((rel, f"{n}.{name}"), ()), key=lambda i: symbols[i]["a"])
                if got and symbols.get(around_(rel, n, line), {}).get("kind") == "func":
                    out = []
                    for i in reversed([i for i in got if symbols[i]["a"] <= line] or got[:1]):
                        out.append(i)  # one written in an arm that this line is not in may not be the one: go on to the one before it
                        if not any(r and r[0] <= symbols[i]["a"] and symbols[i]["b"] <= r[1] and not r[0] <= line <= r[1] for x in parsed[rel].splits for r in (x[2], x[4])):
                            break
                    return out
            return []

        def given(rel, scope, name, line):  # is it a parameter of a function around this line?
            f = parsed[rel]
            return any(name in f.params.get((n, symbols[i]["a"]), ()) for n in cls._scopes(scope) for i in [around_(rel, n, line)] if i in symbols)
        cls._inherits(parsed, symbols, edges, byname)
        whose = cls._receivers(parsed, symbols, edges, byname)
        fields = {v for f in parsed.values() for (s, v), t in f.hints.items() if v in f.kept and t <= {"?", "type", "Callable", "Any"} | set(re.findall(r"\w+", " ".join(t)))}
        slots = {v for f in parsed.values() for (_, v), t in f.hints.items() if "Callable" in t}
        blind = {f"{rel}:{scope}": {n for s, n in f.blind if s == scope} for rel, f in parsed.items() for scope, _ in f.blind}
        # second pass: every line a name is used on, plus names handed over as values
        for rel, f in parsed.items():
            bare = f.part - {(line, name) for _, name, line, _, _ in f.uses} if rel in closed else ()
            for src, got in known.items() if bare else ():
                for h, lines in got.items() if src.startswith(f"{rel}:") else ():
                    if symbols[h]["kind"] == "func":  # `f.raw = g` doesn't run f
                        edges[(src, h)]["call"] -= {l for l in lines if (l, last(symbols[h]["qual"])) in bare}
            for scope, name, line, called, owner in f.uses:
                if called and owner is None and scope and rel in closed and given(rel, scope, name, line):
                    blind.setdefault(around_(rel, scope, line), set()).add(line)
                src = around_(rel, scope, line) if scope else f"{rel}:"
                if src not in symbols:
                    src = f"{rel}:"
                    symbols.setdefault(src, {"file": rel, "qual": "", "a": 1, "b": 10 ** 9, "kind": "file", "n": 1})
                mine = local(rel, scope, name, line) if owner is None and scope and rel not in closed else []
                if not mine and owner is None and called and scope and rel not in closed and given(rel, scope, name, line):
                    blind.setdefault(src, set()).add(line)  # whatever was handed in runs here, not a function that has the same name
                    continue
                cands = byname.get(name)
                if called and scope and owner and rel not in closed and name in fields and not cands:
                    blind.setdefault(src, set()).add(line)  # a field that holds a class or a function
                if called and scope and rel not in closed and (name in slots and not any(line in known.get(src, {}).get(c, ()) for c in cands or ()) if owner else not cands and any((n, name) in f.hints for n in cls._scopes(scope))):
                    blind.setdefault(src, set()).add(line)
                if not cands:
                    if not called:  # `import { a as b }`: b handed over is a handed over
                        for h, lines in known.get(src, {}).items():
                            if line in lines and (rel, line, h) in alias and name in alias[(rel, line, h)]:
                                edges[(src, h)]["passed-as-value"].add(line)
                                edges[(src, h)]["call"].discard(line)
                    continue
                hit, how = [c for c in cands if line in known.get(src, {}).get(c, ())], "call"
                if len(mine) > 1:  # `def f` in both arms of an if: which one it is shows only in the run
                    for h in {*hit, *mine}:
                        for lines in edges[(src, h)].values():
                            lines.discard(line)
                    for h in mine:
                        edges[(src, h)]["one-of" if called else "passed-as-value"].add(line)
                    continue
                if mine and hit != mine:
                    for h in hit:
                        for lines in edges[(src, h)].values():
                            lines.discard(line)
                    hit = mine
                if not hit and rel in closed:
                    continue
                if owner not in (None, "self", "this", "cls") and not (rel in typed_files and hit):
                    t = whose(rel, scope, owner, name, near_only=not called)
                    if t is False and rel not in typed_files:  # an object of a type from outside the repo
                        for h in hit:
                            for lines in edges[(src, h)].values():
                                lines.discard(line)
                        continue
                    if t and t not in hit:
                        for h in hit:  # the tool picked a same-named method of another class
                            for lines in edges[(src, h)].values():
                                lines.discard(line)
                        hit, how = [t], "call-by-receiver"
                    elif hit and not t and len(cands) > 1 and line in edges[(src, hit[0])].get("call-by-receiver", ()):
                        for h in hit:
                            edges[(src, h)]["call-by-receiver"].discard(line)
                        how = "unsure"
                if owner is None and not called and not (hit and rel in typed_files) and any((n, name) in f.hints for n in cls._scopes(scope)):
                    continue  # a local variable that shares a function's name
                if hit and how == "call":
                    how = next((h for h in ("one-of", "call-by-receiver") if line in edges[(src, hit[0])].get(h, ())), how)
                if not hit:
                    cls_scope = scope.rsplit(".", 1)[0] if "." in scope else ""
                    if owner in ("self", "this", "cls"):
                        while cls_scope and f"{rel}:{cls_scope}.{name}" not in symbols and "." in cls_scope:
                            cls_scope = cls_scope.rsplit(".", 1)[0]
                        t = f"{rel}:{cls_scope}.{name}"
                        hit = [t] if t in symbols else []
                    elif owner is None:
                        t = f"{rel}:{name}"
                        hit = [t] if t in symbols else []
                        if not hit and name in f.brought:  # a path set up at deploy time: go by the name of the module's file
                            home = [c for c in cands if symbols[c]["file"].rsplit("/", 1)[-1] == f.brought[name].split(".")[-1] + ".py" and symbols[c]["qual"] == name]
                            hit = home if len(home) == 1 else []
                    if not hit and len(cands) == 1 and len(name) > 5 and owner is not None:
                        hit, how = cands, "call-by-unique-name"
                    if called and scope and owner and "." in owner and owner.split(".")[0] in ("self", "this") and (not hit or how == "call-by-unique-name"):
                        blind.setdefault(src, set()).add(line)  # a method of some object kept in a field, and which class that is isn't known
                    if not hit:
                        continue
                if not called:
                    if how in ("call-by-unique-name", "unsure", "one-of") or symbols[hit[0]]["kind"] == "class":
                        continue  # a type mention or a same-named attribute is not a hand-over
                    how = "passed-as-value"
                    for h in hit:  # one use, one kind: a hand-over is not also a call
                        edges[(src, h)]["call"].discard(line)
                        edges[(src, h)]["call-by-receiver"].discard(line)
                for h in hit:
                    if h != src or called:
                        edges[(src, h)][how].add(line)
                    if called and symbols[h]["kind"] == "class":  # making an object runs its constructor
                        for made in (f"{h}.__init__", f"{h}.constructor"):
                            if made in symbols:
                                edges[(src, made)][how].add(line)
            for scope, qual, line in f.handed:  # {run: () => ...}: whoever writes it hands it over
                a, b = f"{rel}:{scope}", f"{rel}:{qual}"
                if a in symbols and b in symbols and a != b:
                    edges[(a, b)]["passed-as-value"].add(line)
        stops = set()  # names of functions that never go back to their caller: they end the program or raise
        inside = {last(q) for f in parsed.values() for q, _ in f.final if "." in q}  # x.pop() may be the pop of any class
        halts = lambda c: bool(c) and (c == "raise" or never(c, stops, inside))
        while True:
            more = {last(q) for f in parsed.values() for (q, _), c in f.final.items() if halts(c)} - stops
            more = {n for n in more if all(halts(c) for f in parsed.values() for (q, _), c in f.final.items() if last(q) == n)}
            if not more:
                break
            stops |= more
        for f in parsed.values():
            for x in f.splits:
                for k in (3, 5):
                    if x[k] and x[k].startswith("call "):
                        x[k] = "raises" if halts(x[k][5:]) else None
        cls._overrides(symbols, edges, same, closed)
        cls._handed_in(parsed, symbols, edges, around_, local)
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        origin = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"], capture_output=True, text=True).stdout
        data = {
            "repo": str(repo), "name": repo_name(origin, repo), "commit": commit or None, "symbols": symbols,
            "edges": [[s, d, how, sorted(l)] for (s, d), hs in edges.items() for how, l in hs.items() if l],
            "branches": {r: sorted(f.branches) for r, f in parsed.items()},
            "loops": {r: f.loops for r, f in parsed.items()},
            "services": {r: f.services for r, f in parsed.items() if f.services},
            "blind": {i: sorted(l) for i, l in blind.items()},
            "stops": sorted(stops), "inside": sorted(stops & inside), "splits": {r: f.splits for r, f in parsed.items() if f.splits},
            "stats": {"files": len(files), "failed": failed, "graph": " + ".join(used)},
        }
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(data))
        return cls(data)

    @staticmethod
    def _overrides(symbols, edges, same, closed):
        """A call to a method of a base class may run the method of any class built on it."""
        kids = defaultdict(set)
        for (a, b), h in edges.items():
            if "inherits" in h:
                kids[b].add(a)
        for (s, d), h in list(edges.items()):
            lines = set().union(*(h[k] for k in CALLS if k in h))
            y = symbols.get(d, {})
            c, _, m = re.sub(r"#\d+$", "", y.get("qual", "")).rpartition(".")
            if not lines or not c or y["file"] in closed or m in ("__init__", "constructor"):
                continue
            todo, seen = list(kids.get(f"{y['file']}:{c}", ())), set()
            while todo and len(seen) < 40:
                k = todo.pop()
                if k not in seen:
                    seen.add(k)
                    todo += kids.get(k, ())
                    for t in same.get((symbols[k]["file"], f"{symbols[k]['qual']}.{m}"), ()) if k in symbols else ():
                        if t != s and not any(edges[(s, t)].get(x) for x in CALLS):
                            edges[(s, t)]["one-of"] |= lines

    @staticmethod
    def _handed_in(parsed, symbols, edges, around_, local):
        """`save(change)` hands `change` over, and somewhere in save its parameter is called: that line runs `change`."""
        runs = defaultdict(list)  # (file, name) -> (scope, line) of plain calls
        for rel, f in parsed.items():
            for scope, name, line, called, owner in f.uses:
                if called and owner is None and scope:
                    runs[(rel, name)].append((scope, line))
        out = defaultdict(list)
        for (s, d), h in edges.items():
            out[s].append((d, h))
        for rel, f in parsed.items():
            for scope, line, callee, at, name, place, key in f.args:
                got = out.get(around_(rel, scope, line) if scope else f"{rel}:", ())
                given = [d for d, h in got if line in h.get("passed-as-value", ()) and last(symbols[d]["qual"]) == name]
                for g, h in got if given else ():
                    if last(symbols[g]["qual"]) != callee or symbols[g]["kind"] != "func" or not any(at in h.get(k, ()) for k in CALLS):
                        continue
                    y = symbols[g]
                    names = parsed[y["file"]].params.get((re.sub(r"#\d+", "", y["qual"]), y["a"]), [])
                    p = key or (names[place] if place < len(names) else "")
                    for sc, l in runs.get((y["file"], p), ()) if p in names else ():
                        if y["a"] <= l <= y["b"] and not local(y["file"], sc, p, l):
                            for d in given:
                                edges[(around_(y["file"], sc, l), d)]["runs-handed"].add(l)

    @staticmethod
    def _scopes(scope):
        parts = scope.split(".") if scope else []
        return [".".join(parts[:n]) for n in range(len(parts), 0, -1)]

    @staticmethod
    def _receivers(parsed, symbols, edges, byname):
        """Work out whose method `obj.name` is, from annotations and constructors near the call, then further away."""
        methods, parents = defaultdict(dict), defaultdict(set)
        for i, s in symbols.items():
            c, _, m = re.sub(r"#\d+$", "", s["qual"]).rpartition(".")
            home = f"{s['file']}:{c}"
            if c and home not in symbols and s["file"].endswith(".go"):  # a method may stand in another file of the package
                home = next((x for x in byname.get(c, ()) if symbols[x]["kind"] == "class" and os.path.dirname(symbols[x]["file"]) == os.path.dirname(s["file"])), home)
            if c and symbols.get(home, {}).get("kind") == "class":
                methods[home][m] = i
        for (a, b), h in edges.items():
            if "inherits" in h:
                parents[a].add(b)
        near, wide = defaultdict(set), defaultdict(set)
        for rel, f in parsed.items():
            for (_, v), t in f.hints.items():
                near[(rel, v)] |= t
                wide[v] |= t

        def having(types, name):
            out = set()
            for t in types:
                todo, seen = [i for i in byname.get(t, ()) if symbols[i]["kind"] == "class"], set()
                while todo:
                    c = todo.pop()
                    if c in seen:
                        continue
                    seen.add(c)
                    if name in methods[c]:
                        out.add(methods[c][name])
                    else:
                        todo += parents[c]
            return out

        def find(rel, scope, owner, name, near_only=False):
            v = re.search(r"(\w+)$", owner)
            if not v:
                return None
            v, levels, parts = v[1], [], scope.split(".") if scope else []
            for n in range(len(parts), -1, -1):
                levels.append(parsed[rel].hints.get((".".join(parts[:n]), v), ()))
            if "." in owner and not near_only:  # a field may be typed in another method or file; a plain local may not
                levels += [near[(rel, v)] - {"?"}, wide[v] - {"?"}]
            for types in levels:
                got = having(types, name)
                if got:
                    return next(iter(got)) if len(got) == 1 else None
                if types and rel.endswith(".go") and "?" not in types and not any(byname.get(t) for t in types):
                    return False
                if "?" in types:
                    break
            if near_only:
                return None  # x.name without a call is more often a plain field
            key = v.replace("_", "").lower()
            got = {methods[c][name] for c in methods if name in methods[c] and len(key) > 2 and c.lower().endswith(key)}
            return next(iter(got)) if len(got) == 1 else None
        return find

    @staticmethod
    def _merge(rows, symbols, edges, parsed, stubs):
        """Fold a graph tool's links into the edges, matching functions by file and line."""
        at, spans = defaultdict(list), defaultdict(list)
        for i, s in symbols.items():
            for n in {s["a"], s["n"]}:
                at[(s["file"], n)].append(i)
            spans[s["file"]].append((s["a"], s["b"], i))
        holder = {}

        def holds(f, n):  # innermost function around a line
            if (f, n) not in holder:
                got = [x for x in spans.get(f, ()) if x[0] <= n <= x[1]]
                holder[(f, n)] = min(got, key=lambda x: x[1] - x[0])[2] if got else None
            return holder[(f, n)]
        known, alias = defaultdict(dict), defaultdict(set)
        named = defaultdict(set)  # where functions get their name: some tools count a second `def x` as a use of the first
        for s in symbols.values():
            named[(s["file"], s["n"])].add(last(s["qual"]))
        for sf, _, df, dl, line, sure, *name in rows:
            got = at.get((df, dl)) or at.get((df, dl + 1)) or ()  # some tools count the decorator line
            if name:
                got = [i for i in got if last(symbols[i]["qual"]) == name[0]]
            if not got:
                continue
            d = min(got, key=lambda i: symbols[i]["b"] - symbols[i]["a"]) if name else got[0]
            d, s = stubs.get(d, d), holds(sf, line)
            if s is None and sf in parsed:  # code that runs when the file loads
                s = f"{sf}:"
                symbols.setdefault(s, {"file": sf, "qual": "", "a": 1, "b": 10 ** 9, "kind": "file", "n": 1})
            if s in stubs or last(symbols[d]["qual"]) in named.get((sf, line), ()):
                continue
            if s and s != d and (line, last(symbols[d]["qual"])) not in parsed[sf].typed:
                edges[(s, d)][sure if isinstance(sure, str) else "call" if sure else "call-by-receiver"].add(line)
                known[s].setdefault(d, set()).add(line)
                if name[1:] and name[1] != name[0]:
                    alias[(sf, line, d)].add(name[1])
        return known, alias

    @staticmethod
    def _inherits(parsed, symbols, edges, byname):
        for rel, f in parsed.items():
            for cls_, bases in f.bases.items():
                me = f"{rel}:{cls_}"
                for b in bases:
                    c = [i for i in byname.get(b, ()) if symbols[i]["kind"] == "class" and i != me]
                    c = [i for i in c if symbols[i]["file"] == rel] or c
                    if len(c) == 1 and me in symbols:
                        edges[(me, c[0])]["inherits"].add(symbols[me]["a"])

    @classmethod
    def open(cls, path):
        return cls(json.loads(Path(path).read_text()))

    # -- reading ----------------------------------------------------------
    def asks(self, rel, line):
        """A question as written, joined up when it runs over several lines."""
        t = self.line(rel, line).strip()
        for n in range(line + 1, line + 8):
            if len(t) > 110 or t.count("(") <= t.count(")"):
                break
            t += " " + self.line(rel, n).strip()
        t = hide(t)
        return t if len(t) <= 120 else t[:117] + "..."

    def text(self, rel):
        if rel not in self._text:
            try:
                self._text[rel] = (Path(self.repo) / rel).read_text(errors="replace").splitlines()
            except OSError:
                self._text[rel] = []
        return self._text[rel]

    def halts(self, rel, n):
        """Is this line a call of a function that never comes back, such as die(...)?"""
        m = re.match(r"\s*(?:await\s+)?([\w.]+)\(", self.line(rel, n))
        return bool(m) and never(m[1], self.stops, self.inside)

    def line(self, rel, n):
        t = self.text(rel)
        return t[n - 1] if 0 < n <= len(t) else ""

    def find(self, ref):
        """Symbols a reference names: file:Qual.name, Qual.name, name, a file/folder, or @name for all with that decorator."""
        ref = ref.strip()
        if ref.startswith("@"):
            return [i for i, s in self.sym.items() if ref[1:] in s.get("deco", ())]
        if ref in self.sym:
            return [ref]
        if ":" in ref:
            f, q = ref.split(":", 1)
            return [i for i, s in self.sym.items() if s["qual"] == q and s["file"].endswith(f)]
        if ref in self.byfile:
            return list(self.byfile[ref])
        hits = [i for i, s in self.sym.items() if s["qual"] == ref or s["qual"].endswith("." + ref)]
        if hits:
            return hits
        if "/" in ref or "." in ref:
            named = [f for f in self.byfile if f.endswith("/" + ref)]
            if len(named) == 1:
                return list(self.byfile[named[0]])
            return [i for i, s in self.sym.items() if s["file"] == ref or s["file"].startswith(ref.rstrip("/") + "/")]
        return []

    def near_branch(self, rel, n):
        """Words that lead from a line which starts no branch to the closest one that does."""
        b = min(self.branches.get(rel, ()), key=lambda l: (abs(l - n), l), default=None)
        return f". The closest one starts on line {b}: {self.line(rel, b).strip()[:80]!r}" if b and abs(b - n) <= 12 else ""

    def members(self, sid):
        """A symbol plus everything defined inside it."""
        s = self.sym[sid]
        if s["kind"] == "file":
            return {sid}
        return {i for i in self.byfile[s["file"]] if i == sid or self.sym[i]["qual"].startswith(s["qual"] + ".")}

    def owner(self, rel, line):
        """Innermost symbol that holds a line."""
        best = None
        for i in self.byfile.get(rel, ()):
            s = self.sym[i]
            if s["a"] <= line <= s["b"] and (best is None or s["b"] - s["a"] < self.sym[best]["b"] - self.sym[best]["a"]):
                best = i
        return best

    def path(self, sources, targets, hops=4, first=None):
        """Shortest chain of real uses from any source to any target.

        `first` optionally limits the lines the chain may start from.
        Returns [(from, to, how, line), ...] or None.
        """
        seen, frontier = set(sources), [(s, []) for s in sorted(sources)]
        for depth in range(hops):
            nxt = []
            for node, trail in frontier:
                for d, how, lines in self.out.get(node, ()):
                    if how in WEAK:
                        continue
                    if depth == 0 and first is not None:
                        lines = [l for l in lines if first(self.sym[node]["file"], l)]
                        if not lines:
                            continue
                    step = trail + [(node, d, how, lines[0])]
                    if d in targets:
                        return step
                    if d not in seen:
                        seen.add(d)
                        nxt.append((d, step))
            frontier = nxt
        return None
