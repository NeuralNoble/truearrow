"""python -m unittest from the project folder. Each test tries to get something false or messy past the harness."""
import re
import tempfile
import unittest
from pathlib import Path

from truearrow import critics, words
from truearrow.check import Checker
from truearrow.cli import alone, cited, loose, merge, unsaid
from truearrow.coverage import coverage
from truearrow.forks import Forks
from truearrow.index import Index, hide, repo_name
from truearrow.kinds import ICONS, KINDS
from truearrow.lint import measure
from truearrow.render import heading
from truearrow.services import found, scan

F = "app.py"


def block(i, code=None, **k):
    return {"id": i, "title": i, "code": [f"{F}:{code}"] if code else [], **k}


class Truth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")

    def errors(self, blocks, *arrows):
        b = {"id": "x", "title": "t", "says": "s", "blocks": blocks, "arrows": list(arrows)}
        return Checker(self.ix, {"boards": [b]}).board(b)

    r_, b_, a_ = block("run", "Agent.run"), block("build", "Agent.build"), block("answer", "Agent.answer")

    def test_callback_is_found(self):
        e, _, p = self.errors([self.r_, self.b_], {"from": "run", "to": "build", "kind": "call"})
        self.assertEqual(e, [])
        self.assertIn("callback", p[0]["evidence"][0]["note"])

    def test_same_named_variable_is_not_a_use(self):
        e, _, _ = self.errors([block("s", "Agent.shadow"), block("h", "helper")], {"from": "s", "to": "h", "kind": "call"})
        self.assertIn("no chain of calls", e[0])

    def test_invented_arrow_is_refused(self):
        e, _, _ = self.errors([self.b_, self.a_], {"from": "build", "to": "answer", "kind": "call"})
        self.assertIn("no chain of calls", e[0])

    def test_invented_code_is_refused(self):
        e, _, _ = self.errors([block("a", "Agent.think")])
        self.assertIn("does not exist", e[0])

    def test_order(self):
        a = {"from": "build", "to": "answer", "kind": "next", "at": f"{F}:22", "to_at": f"{F}:23"}
        self.assertEqual(self.errors([self.b_, self.a_], a)[0], [])
        back = {"from": "answer", "to": "build", "kind": "next", "at": f"{F}:23", "to_at": f"{F}:22"}
        e, _, p = self.errors([self.b_, self.a_], back)
        self.assertEqual(e, [])  # legal only because a loop holds both lines
        self.assertTrue(p[0]["loop"])
        wrong = {**a, "at": f"{F}:21"}
        self.assertIn("does not run build", self.errors([self.b_, self.a_], wrong)[0][0])

    def test_condition_must_be_a_branch(self):
        a = {"from": "run", "to": "answer", "kind": "call", "when": "always", "when_at": f"{F}:23"}
        self.assertIn("not the first line of a branch", self.errors([self.r_, self.a_], a)[0][0])

    def test_shared_queue(self):
        w, r = block("w", "Bus.publish"), block("r", "Bus.consume")
        a = {"from": "w", "to": "r", "kind": "shares", "via": "inbound", "at": f"{F}:9", "to_at": f"{F}:12"}
        self.assertEqual(self.errors([w, r], a)[0], [])
        self.assertIn("does not mention", self.errors([w, r], {**a, "via": "outbound"})[0][0])

    def test_long_chains_need_names(self):
        a = {"from": "run", "to": "answer", "kind": "call"}
        self.assertIn("at most", self.errors([self.r_, self.a_], {**a, "hops": 9})[0][0])
        self.assertIn("no chain of calls", self.errors([self.r_, self.a_], {**a, "through": [f"{F}:Bus.publish"]})[0][0])

    def test_guess_refused_when_provable(self):
        a = {"from": "run", "to": "answer", "kind": "inferred", "at": f"{F}:23", "why": "it looks like it does this"}
        self.assertIn("graph can prove", self.errors([self.r_, self.a_], a)[0][0])


def repo(files):
    """An index over a few files written on the spot."""
    d = Path(tempfile.mkdtemp())
    for name, text in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    return Index.build(d, Path(tempfile.mkdtemp()) / "i.json")


def tried(ix, blocks, *arrows):
    """What the harness says about one board: (errors, proofs)."""
    b = {"id": "x", "title": "t", "says": "s", "blocks": blocks, "arrows": [{"from": blocks[0]["id"], "to": blocks[-1]["id"], **a} for a in arrows]}
    e, _, p = Checker(ix, {"boards": [b]}).board(b)
    return e, p


class SmallRepos(unittest.TestCase):
    """Mistakes that real repos brought out (TinyDB, ofetch, hey), each cut down to a few lines."""

    @classmethod
    def setUpClass(cls):
        cls.py = repo({"db.py": """from typing import overload

class Table:
    def __init__(self, store):
        self.store = store

    @overload
    def get(self, key: int) -> dict: ...

    @overload
    def get(self, key: str) -> list: ...

    def get(self, key):
        return self.store.read()

    def add(self, doc):
        if doc:
            def change(rows):
                rows.append(doc)
        else:
            def change(rows):
                rows.clear()
        self.save(change)
        return doc

    def drop(self, doc):
        def change(rows):
            rows.remove(doc)
        self.save(change)

    def save(self, change):
        rows = self.store.read()
        change(rows)
        self.store.write(rows)

class Store:
    def read(self):
        raise NotImplementedError

    def write(self, rows):
        raise NotImplementedError

class Disk(Store):
    def read(self):
        return []

    def write(self, rows):
        flush_all(rows)

class Memory(Store):
    def read(self):
        return [1]

    def write(self, rows):
        pass

def flush_all(rows):
    print(rows)

def make():
    return Table(Disk())

def use(s: Store, handle):
    s.write([])
    handle.truncate_all()

class Other:
    def truncate_all(self):
        pass
"""})
        cls.go = repo({"go.mod": "module x\n\ngo 1.21\n", "main.go": """package main

import (
	"net/http"
	"os"

	"x/work"
)

type list []string

func (l *list) Set(v string) error { return nil }

func quit(msg string) {
	println(msg)
	os.Exit(1)
}

func main() {
	header := make(http.Header)
	header.Set("a", "b")
	if len(os.Args) < 2 {
		quit("no URL")
	}
	w := &work.Job{N: 1}
	w.Run()
}
""", "work/job.go": """package work

type Job struct {
	N int
}

func (j *Job) Run() {
	if j.N == 0 {
		return
	}
	j.send()
}
""", "work/send.go": """package work

func (j *Job) send() {
	println(j.N)
}
"""})
        cls.ts = repo({"package.json": "{}", "fetch.ts": """export function build(send: (x: string) => string) {
  const ask = async function ask(x: string, how: string) {
    if (x === "") {
      return stop(x);
    }
    switch (how) {
      case "json": {
        toJson(x);
        break;
      }
      case "text": {
        toText(x);
        break;
      }
    }
    return done(send(x));
  } as (x: string, how: string) => Promise<string>;
  ask.toString = () => "ask";
  return ask;
}
export function stop(x: string) { return x; }
export function toJson(x: string) { return JSON.parse(x); }
export function toText(x: string) { return x; }
export function done(x: string) { return x; }
""", "index.ts": """import { build } from "./fetch";
export const ask = build(String);
"""})

    def uses(self, ix, a, b):
        return {how for d, how, _ in ix.out.get(ix.find(a)[0], ()) for t in ix.find(b) if d == t}

    def test_functions_of_one_name(self):
        add = [i for i in self.py.sym if ".add.change" in i]
        got = {(d.split(":")[1], how) for d, how, _ in self.py.out["db.py:Table.add"] if "change" in d}
        self.assertEqual(got, {(i.split(":")[1], "passed-as-value") for i in add})
        self.assertEqual({d for d, how, _ in self.py.out["db.py:Table.drop"] if "change" in d}, {"db.py:Table.drop.change"})
        self.assertFalse(any(how != "runs-handed" for d, how, _ in self.py.out["db.py:Table.save"] if "change" in d))

    def test_stubs_are_no_functions(self):
        self.assertEqual([i for i in self.py.sym if "Table.get" in i], ["db.py:Table.get"])

    def test_making_an_object_runs_its_constructor(self):
        self.assertIn("call", self.uses(self.py, "make", "Table.__init__"))

    def test_base_class_could_be_any_of_its_children(self):
        self.assertEqual(self.uses(self.py, "use", "Disk.write"), {"one-of"})
        e, _ = tried(self.py, [{**block("a"), "code": ["db.py:use"]}, {**block("b"), "code": ["db.py:Disk.write"]}], {"kind": "call"})
        self.assertIn("settled at run time", e[0])
        guess = {"kind": "inferred", "at": "db.py:%d" % (1 + self.py.text("db.py").index("    s.write([])")), "why": "the default store is the one on disk"}
        self.assertEqual(tried(self.py, [{**block("a"), "code": ["db.py:use"]}, {**block("b"), "code": ["db.py:Disk.write"]}], guess)[0], [])
        self.assertIn("none of them is in", tried(self.py, [{**block("a"), "code": ["db.py:use"]}, {**block("b"), "code": ["db.py:Disk.read"]}], guess)[0][0])

    def test_a_name_alone_proves_nothing(self):
        e, _ = tried(self.py, [{**block("a"), "code": ["db.py:use"]}, {**block("b"), "code": ["db.py:Other.truncate_all"]}], {"kind": "call"})
        self.assertIn("only the name fits", e[0])

    def test_function_handed_in_runs_there(self):
        a, b = {**block("a"), "code": ["db.py:Table.save"]}, {**block("b"), "code": ["db.py:Table.drop.change"]}
        self.assertEqual(tried(self.py, [a, b], {"kind": "call"})[0], [])
        self.assertIn("which only runs when it is called", tried(self.py, [{**block("a"), "code": ["db.py:Table.drop"]}, b], {"kind": "next", "at": "db.py:29", "to_at": "db.py:28"})[0][0])

    def test_work_that_is_only_handed_over_says_when_it_runs(self):
        a, b = {**block("a"), "code": ["db.py:Table.drop"]}, {**block("b"), "code": ["db.py:Table.save"]}
        self.assertIn("doesn't run there", tried(self.py, [a, b], {"kind": "call"})[0][0])
        self.assertEqual(tried(self.py, [a, b], {"kind": "call", "label": "runs during the save"})[0], [])

    def test_function_written_inside_the_one_that_hands_it_over(self):
        a, b = {**block("a"), "code": ["db.py:Table.drop"]}, {**block("b"), "code": ["db.py:Table.drop.change", "db.py:flush_all"]}
        self.assertEqual(tried(self.py, [a, b], {"kind": "call", "label": "runs during the save"})[0], [])
        self.assertIn("same code", tried(self.py, [a, {**b, "code": ["db.py:Table.drop"]}], {"kind": "call"})[0][0])

    def test_return_to_a_later_piece_of_the_caller(self):
        a, b = {**block("a"), "code": ["db.py:Table.save"]}, {**block("b"), "code": ["db.py:Table.add"], "lines": [24, 24]}
        self.assertEqual(tried(self.py, [a, b], {"kind": "return"})[0], [])
        self.assertTrue(tried(self.py, [a, {**b, "lines": [17, 18]}], {"kind": "return"})[0])

    def test_go_methods_of_another_package(self):
        self.assertEqual(self.uses(self.go, "main.go:main", "Job.Run"), {"call-by-receiver"})
        self.assertTrue(self.uses(self.go, "Job.Run", "Job.send") & {"call", "call-by-receiver"})  # the type stands in another file
        self.assertEqual(self.uses(self.go, "main.go:main", "list.Set"), set())  # http.Header has a Set of its own

    def test_go_ways_out(self):
        ends = {rel: {x[0]: x[3] for x in s} for rel, s in self.go.splits.items()}
        self.assertEqual((ends["main.go"][22], ends["work/job.go"][8]), ("raises", "returns"))  # quit() always ends the program

    def test_typescript_function_with_a_cast(self):
        self.assertTrue(self.ts.find("build.ask"))
        self.assertIn("call", {how for d, how, _ in self.ts.out["index.ts:"] if d == "fetch.ts:build"})  # code that runs when the file loads
        self.assertEqual(self.uses(self.ts, "fetch.ts:build", "build.ask"), {"passed-as-value"})  # `ask.toString = ` runs nothing
        self.assertIn(16, self.ts.blind["fetch.ts:build.ask"])  # send(x) was handed in

    def test_an_arrow_to_a_picture_not_drawn_yet(self):
        b = {"id": "x", "title": "t", "says": "s", "blocks": [{**block("a"), "code": ["fetch.ts:build.ask"], "lines": [3, 3], "kind": "decision"}],
             "arrows": [{"from": "a", "to": "y.b", "kind": "next", "when": "yes", "when_at": "fetch.ts:3"}]}
        ck = Checker(self.ts, {"boards": [b], "plan": [{"id": "x"}, {"id": "y"}]})
        e, _, p = ck.board(b)
        self.assertEqual((e, p[0]["status"], ck.side(b["arrows"][0], p[0])), ([], "pending", None))

    def test_lines_that_never_both_run(self):
        k = lambda i, n: {**block(i), "code": [f"fetch.ts:{n}"]}
        go = lambda a, b: tried(self.ts, [k("a", a[0]), k("b", b[0])], {"kind": "next", "at": f"fetch.ts:{a[1]}", "to_at": f"fetch.ts:{b[1]}"})[0]
        self.assertIn("never both run", go(("stop", 4), ("done", 16))[0])
        self.assertIn("never both run", go(("toJson", 8), ("toText", 12))[0])
        self.assertEqual(go(("toJson", 8), ("done", 16)), [])

    def test_yes_and_no_can_be_compared(self):
        ask = {**block("a"), "code": ["fetch.ts:build.ask"], "lines": [3, 3], "kind": "decision"}
        a = {"from": "a", "to": "b", "kind": "next", "at": "fetch.ts:3", "when": "yes", "when_at": "fetch.ts:3"}
        for name, line, want in (("stop", 4, True), ("done", 16, False)):
            a["to_at"] = f"fetch.ts:{line}"
            e, p = tried(self.ts, [ask, {**block("b"), "code": [f"fetch.ts:{name}"]}], a)
            self.assertEqual((e, Checker(self.ts, {"boards": []}).side(a, p[0])), ([], (want, 'if (x === "") {')))


class OwnSource(unittest.TestCase):
    """Mistakes that came up when truearrow drew itself."""

    @classmethod
    def setUpClass(cls):
        cls.ix = repo({"src/tool/book.py": """class Book:
    def links(self):
        def find(x):
            return x
        return [find]

    def find(self, name):
        return name

    def fail(self):
        raise NotImplementedError

    def pop(self):
        raise TypeError("read only")
""", "src/tool/main.py": """import logging
from .book import Book

log = logging.getLogger()

def die(msg):
    print(msg)
    raise SystemExit(1)

def error(msg):
    raise ValueError(msg)

class Page:
    def __init__(self):
        self.book = Book()
        self.steps = {"a": self.one}

    def one(self):
        return 1

    def two(self, k):
        if k:
            k.pop()
        return self.steps[k]()

def look(w: Page, name):
    if not name:
        die("no name")
    if name == "x":
        log.error("odd")
    return w.book.find(name)
"""})

    def test_a_method_and_an_inner_function_of_one_name(self):
        self.assertEqual({d for d, how, _ in self.ix.out["src/tool/main.py:look"] if "find" in d}, {"src/tool/book.py:Book.find"})

    def test_a_function_that_never_comes_back(self):
        self.assertEqual(self.ix.stops, {"die", "error", "pop"})
        self.assertEqual([x[3] for x in self.ix.splits["src/tool/main.py"]], [None, "raises", None])  # log.error() and k.pop() are others
        b = {**block("a"), "code": ["src/tool/main.py:look"]}
        end = lambda n: tried(self.ix, [b], {"to": "end", "ends": "stops", "kind": "end", "at": f"src/tool/main.py:{n}"})[0]
        self.assertEqual(end(28), [])
        self.assertIn("does not stop", end(27)[0])

    def test_a_table_needs_a_name_of_its_own(self):
        a, b = {**block("a"), "code": ["src/tool/main.py:Page.two"]}, {**block("b"), "code": ["src/tool/main.py:Page.one"]}
        go = lambda via: tried(self.ix, [a, b], {"kind": "registry", "via": via, "at": "src/tool/main.py:24", "to_at": "src/tool/main.py:16"})[0]
        self.assertEqual(go("self.steps"), [])
        self.assertIn("name the table itself", go("self")[0])

    def test_a_file_by_its_name_alone(self):
        self.assertEqual(self.ix.find("book.py"), self.ix.find("src/tool/book.py"))


class Critics(unittest.TestCase):
    spec = {"title": "t", "plan": [{"id": "p", "title": "p"}], "boards": [{"id": "p", "title": "Save", "says": "s", "arrows": [{"from": "a", "to": "b", "kind": "call"}],
            "blocks": [{"id": "a", "title": "Read"}, {"id": "b", "title": "Write"}]}]}

    def test_findings_stay_until_settled(self):
        ix, s = Truth.ix if hasattr(Truth, "ix") else Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json"), __import__("copy").deepcopy(self.spec)
        f = {"at": "p.a -> p.b", "says": "x", "code": "y", "proof": f"{F}:9", "bad": "low"}
        self.assertTrue(critics.take(ix, s, {"by": "arrows", "findings": [{**f, "at": "p.zzz"}]})[0])
        self.assertTrue(critics.take(ix, s, {"by": "arrows", "findings": [{**f, "bad": "awful"}]})[0])
        err, out = critics.take(ix, s, {"by": "arrows", "findings": [f, {**f, "bad": "high"}, {**f, "proof": "nowhere.py:3"}]})
        self.assertEqual((err, len(out)), (None, 1))  # a line that doesn't exist proves nothing
        self.assertEqual([x["bad"] for x in critics.standing(s)], ["high", "low"])
        s["findings"][0]["done"] = "drew it"
        self.assertEqual(len(critics.standing(s)), 1)
        self.assertEqual((critics.changed(s, "arrows"), critics.changed(s, "missing")), ([], ["p"]))
        s["boards"][0]["blocks"][0]["title"] = "Read it all"
        self.assertEqual(critics.changed(s, "arrows"), ["p"])


class Signposts(unittest.TestCase):
    def test_many_ways_in_become_one(self):
        from truearrow.layout import scene
        k = lambda i: {"id": i, "title": i, "code": [f"{F}:x"]}
        boards = [{"id": "save", "title": "Save", "blocks": [k("a")], "arrows": []}] + [
            {"id": f"b{n}", "title": f"Way {n}", "blocks": [k("c")], "arrows": [{"from": "c", "to": "save.a", "kind": "call"}]} for n in range(4)]
        s = {"boards": boards, "plan": [{"id": b["id"], "title": b["title"]} for b in boards]}
        self.assertEqual(sum(n["kind"] == "portal" for n in scene(s, boards[0], [])["nodes"].values()), 1)
        self.assertEqual(sum(n["kind"] == "portal" for n in scene(s, boards[0], [], fold=False)["nodes"].values()), 4)

    def test_main_path_may_come_back_to_a_block(self):
        from truearrow.layout import route
        go = [("in", "wait"), ("wait", "head"), ("head", "wait"), ("wait", "body"), ("body", "out")]
        b = {"id": "p", "blocks": [], "arrows": [{"from": f, "to": t, "main": True} for f, t in go]}
        s = {"boards": [b], "plan": [{"id": "sum"}, {"id": "p"}], "path": {"from": "p.in", "to": "p.out"}}
        self.assertEqual(route(s), (["p.in", "p.wait", "p.head", "p.body", "p.out"], True))

    def test_numbers_of_same_named_functions_stay_inside(self):
        from truearrow.layout import short_code
        self.assertEqual(short_code({"code": [f"{F}:add.change#2"]}, 170), ["add.change"])

    def test_board_that_begins_outside_is_not_alone(self):
        b = {"id": "two", "title": "t", "blocks": [{"id": "you", "title": "Your code", "kind": "external"}, {"id": "k", "title": "k"}], "arrows": [{"from": "you", "to": "k", "kind": "outside"}]}
        one = {"id": "one", "title": "o", "blocks": [{"id": "k", "title": "k"}], "arrows": []}
        s = {"plan": [{"id": "one"}, {"id": "two"}], "boards": [one, b], "path": {"from": "one.k", "to": "one.k"}}
        self.assertEqual(alone(s), [])

    def test_a_longer_term_is_not_also_the_shorter_one(self):
        b = {"id": "p", "title": "Look in the query cache", "says": "", "arrows": [], "blocks": []}
        s = {"boards": [b], "terms": {"query": "a test on one document", "query cache": "results kept in memory"}}
        self.assertEqual([k for k, _ in words.terms_on(s, b)], ["query cache"])
        b["title"], s["terms"]["h11"] = "Parse it with h11", "a parser for HTTP/1.1"
        self.assertEqual([k for k, _ in words.terms_on(s, b)], ["h11"])


class Tables(unittest.TestCase):
    """Functions that are looked up in a table and not called by name."""
    F = "registry.py"

    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")

    def errors(self, *fns, **a):
        blocks = [{"id": f, "title": f, "code": [f"{self.F}:{f}"]} for f in fns]
        a = {"from": fns[0], "to": fns[1], **a, "at": f"{self.F}:{a['at']}", "to_at": f"{self.F}:{a['to_at']}"}
        b = {"id": "x", "title": "t", "says": "s", "blocks": blocks, "arrows": [a]}
        return Checker(self.ix, {"boards": [b]}).board(b)[0]

    def test_table_filled_by_decorator_or_call(self):
        self.assertEqual(self.errors("dispatch", "ticked", kind="registry", via="HANDLERS", at=32, to_at=15), [])
        self.assertEqual(self.errors("run_tool", "unrelated", kind="registry", via="TOOLS", at=37, to_at=24), [])

    def test_wrong_table_or_function_is_refused(self):
        self.assertIn("neither stands above", self.errors("dispatch", "unrelated", kind="registry", via="HANDLERS", at=32, to_at=15)[0])
        self.assertIn("puts anything in", self.errors("run_tool", "ticked", kind="registry", via="TOOLS", at=37, to_at=15)[0])
        self.assertIn("that reads HANDLERS", self.errors("dispatch", "ticked", kind="registry", via="HANDLERS", at=33, to_at=15)[0])

    def test_decorator_belongs_to_its_function(self):
        self.assertEqual(self.errors("push", "ticked", kind="shares", via="tick", at=28, to_at=15), [])
        self.assertEqual([self.ix.sym[i]["qual"] for i in self.ix.find("@on")], ["ticked"])

    def test_calls_that_cannot_be_followed_are_listed(self):
        self.assertEqual({k.split(":")[1]: v for k, v in self.ix.blind.items() if k.startswith(self.F)}, {"dispatch": [33], "run_tool": [37]})


class Coverage(unittest.TestCase):
    def test_order_of_the_blocks_changes_nothing(self):
        ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")
        long = [i for i, s in ix.sym.items() if s["kind"] == "func"]
        for i in long:  # every function counts, however short
            ix.sym[i] = {**ix.sym[i], "b": ix.sym[i]["a"] + 20}
        blocks = [{"id": f"b{n}", "title": "x", "code": [i]} for n, i in enumerate(long)]
        got = [coverage(ix, {"boards": [{"id": "x", "blocks": bs}]})["functions"] for bs in (blocks, blocks[::-1], blocks[1::2] + blocks[::2])]
        self.assertEqual(len(set(got)), 1, got)


class Names(unittest.TestCase):
    def test_files_carry_the_name_of_the_repo(self):
        for origin, folder, name in (("https://github.com/someone/My.App.git\n", "/x/y", "My.App"), ("git@github.com:someone/tool", "/x/y", "tool"),
                                     ("", "/x/my code (new)", "my-code-new"), ("", "/", "repo"), ("https://host/a/..", "/x/y", "y")):
            self.assertEqual(repo_name(origin, folder), name)


class Words(unittest.TestCase):
    def test_newer_words_win_line_by_line(self):
        had = [{"says": "one", "at": ["a:1", "a:2"]}, {"says": "two", "at": ["a:3"]}]
        new = [{"says": "three", "at": ["a:2"]}, {"says": "", "at": ["a:3"]}, {"says": "one", "at": ["a:4"]}]
        self.assertEqual(merge(had, new), [{"says": "one", "at": ["a:1", "a:4"]}, {"says": "three", "at": ["a:2"]}])

    def test_lines_under_a_sentence_are_remembered(self):
        ix = repo({"a.py": "def f(x):\n    if x:\n        return 1\n    return 2\n"})
        b = {"blocks": [{"id": "f", "code": ["a.py:f"], "forks": [{"says": "Stops early", "at": ["a.py:2"]}]}, {"id": "g"}]}
        self.assertEqual(cited(Checker(ix, {"boards": []}), b), {"a.py:2": "if x:"})

    def test_a_sentence_said_again_moves_to_its_new_lines(self):
        had = [{"says": "one", "at": ["a:1"]}, {"says": "two", "at": ["a:3"]}]
        self.assertEqual(unsaid(had, [{"says": "one", "at": ["a:2"]}]), had[1:])
        self.assertEqual(unsaid(had, None), had)

    def test_picture_without_a_way_in(self):
        b = lambda i, *a: {"id": i, "blocks": [], "arrows": [{"from": f, "to": t} for f, t in a]}
        spec = {"plan": [{"id": "all"}], "path": {"from": "in.x"}, "boards": [b("all"), b("in", ("x", "out.y")), b("out"), b("lost", ("z", "out.y"))]}
        self.assertEqual([x.split("'")[1] for x in alone(spec)], ["lost"])


class Wording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")

    @staticmethod
    def spec(*blocks, arrows=(), **more):
        first = {"id": "trip", "title": "The trip", "says": "From the message to the reply", "blocks": [], "arrows": []}
        board = {"id": "x", "title": "One turn", "says": "How a turn runs", "blocks": list(blocks), "arrows": list(arrows)}
        return {"about": "mini is a small agent for tests", "plan": [{"id": "trip"}, {"id": "x"}], "boards": [first, board], **more}

    def said(self, *blocks, **k):
        return [f"{ref} {what}" for ref, what, _ in words.findings(self.ix, self.spec(*blocks, **k))]

    def test_plain_words_pass(self):
        self.assertEqual(self.said(block("a", title="Send the request to the model", text="Retries up to 3 times after a timeout. Then it raises an exception"),
                                   block("b", title="Save the result", text="Writes the refused requests to the log file, the oldest first")), [])

    def test_word_of_the_repo_must_be_explained(self):
        a = block("a", title="Run the sprocket", text="Loads each sprocket from the folder")
        self.ix.sym["app.py:Sprocket"] = {**next(iter(self.ix.sym.values())), "kind": "class", "qual": "Sprocket", "name": "Sprocket"}
        self.addCleanup(self.ix.sym.pop, "app.py:Sprocket")
        self.assertIn("sprocket", " ".join(self.said(a)))
        self.assertEqual(self.said(a, terms={"sprocket": "a file with one plug-in"}), [])
        self.assertEqual(self.said(a, terms={"sprocket": ""}), [])  # declared an ordinary word

    def test_short_forms_and_it_are_named(self):
        self.assertTrue(self.said(block("a", title="Load the QZX file")))
        self.assertTrue(self.said(block("a", title="Check it and save it")))
        self.assertTrue(self.said(block("a", title="Handle the stuff")))

    def test_decision_needs_two_answers(self):
        d, b = block("d", title="Is the user allowed?", kind="decision"), block("b", title="Save the message")
        one = [{"from": "d", "to": "b", "kind": "call", "when": "yes"}]
        self.assertTrue(self.said(d, b, arrows=one))
        self.assertEqual(self.said(d, b, arrows=one + [{"from": "d", "to": "end", "kind": "end", "ends": "ignored", "when": "no"}]), [])
        self.assertTrue(self.said(block("s", title="Is the user allowed?")))  # a question on a step

    def test_one_title_for_two_things(self):
        self.assertTrue(self.said(block("a", "helper", title="Save the message"), block("b", "Agent.run", title="Save the message")))

    def test_explanation_stands_on_the_pictures_that_use_the_word(self):
        s = self.spec(block("a", title="Open the session"), terms={"session": "the stored messages of one chat", "goal": "a long task"})
        self.assertEqual([k for k, _ in words.terms_on(s, s["boards"][1])], ["session"])
        self.assertEqual(words.terms_on(s, s["boards"][0]), [])
        svg = heading(s, s["boards"][1], 900)
        svg = svg if isinstance(svg, str) else " ".join(map(str, svg))
        for part in ("mini is a small agent", "One turn", "the stored messages of one chat"):
            self.assertIn(part, re.sub(r"<[^>]+>", " ", svg).replace("  ", " "))

    def test_readers_are_asked_again_only_about_what_changed(self):
        s = self.spec(block("a", title="Save the message"), block("b", title="Send the reply"),
                      arrows=[{"from": "a", "to": "b", "kind": "call", "label": "text"}])
        out, pictures = Path(tempfile.mkdtemp()), {"trip": "1.png", "x": "2.png"}
        self.assertEqual(words.briefs(self.ix, s, out, pictures), {"reader": 2, "checker": 5})  # 2 blocks, the sentence on the program, 2 subtitles
        seen = (out / "reader.md").read_text()
        self.assertIn("2.png", seen)
        self.assertNotIn(str(self.ix.repo), seen)  # the reader is not led to the code
        self.assertIsNone(words.take(s, {"by": "reader", "blocks": {"x.a": {"does": "saves", "clear": 2}, "x.b": {"does": "sends", "clear": 5}}}))
        self.assertIsNone(words.take(s, {"by": "checker", "blocks": {r: {"verdict": "true"} for r in ("x.a", "x.b", "about", "trip:says", "x:says")}}))
        self.assertEqual([r for r, _ in words.reviewed(s)["reader"][1]], ["x.a"])
        s["boards"][1]["blocks"][0]["title"] = "Save the message to the log"
        self.assertEqual(words.briefs(self.ix, s, out, pictures), {"reader": 1, "checker": 1})
        s["boards"][1]["arrows"][0]["label"] = "reply"  # words on an arrow belong to the block that it leaves
        s["boards"][1]["says"] = "How one turn runs"
        self.assertEqual(words.briefs(self.ix, s, out, pictures), {"reader": 1, "checker": 2})

    def test_bad_answers_are_refused(self):
        s = self.spec(block("a", title="Save the message"))
        for by, row in (("reader", {"clear": 5}), ("reader", {"does": "x", "clear": 9}), ("checker", {"verdict": "loose"}), ("someone", {})):
            self.assertTrue(words.take(s, {"by": by, "blocks": {"x.a": row}}))
        self.assertTrue(words.take(s, {"by": "checker", "blocks": {"x.nope": {"verdict": "true"}}}))


class Branches(unittest.TestCase):
    """Every place the path splits has to be shown."""
    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")

    @staticmethod
    def one(i, fn, **k):
        return {"id": i, "title": i, "code": [f"flow.py:{fn}"], **k}

    def spec(self, *arrows, handle={}, skip=(), send="database", **k):
        b = {"id": "x", "title": "t", "says": "s", "arrows": list(arrows),
             "blocks": [self.one("handle", "handle", **handle), self.one("ask", "ask"), self.one("send", "send", kind=send)]}
        return {"boards": [b], "skip": list(skip), "plan": [{"id": "first"}, {"id": "x"}], **k}

    def rows(self, spec):
        n, rows = Forks(self.ix, spec).report()
        return n, {int(r["at"].split(":")[1]): r for r in rows}

    def errors(self, spec):
        return Checker(self.ix, spec).board(spec["boards"][0])[0]

    def test_sorted_by_what_they_change(self):
        n, rows = self.rows(self.spec())
        self.assertEqual({k: r["what"] for k, r in rows.items()}, {
            5: "if so, stops here", 9: "an error is caught", 12: "if so, goes on", 14: "goes round again"})
        self.assertEqual((n["open"], n["inside"], n["small"]), (4, 1, 1))  # trimming in `ask` picks a helper; line 11 a value

    def test_each_way_to_show_one(self):
        a = {"from": "handle", "to": "send", "kind": "call", "when": "an answer", "when_at": "flow.py:12"}
        spec = self.spec(a, handle={"forks": [{"says": "An empty message is ignored", "at": ["flow.py:5"]}]},
                         skip=[{"code": "flow.py:9", "why": "only a test"}])
        self.assertEqual(self.errors(spec), [])
        self.assertEqual([self.rows(spec)[1][k]["state"] for k in (5, 9, 12, 14)], ["told", "left out", "drawn", "open"])

    def test_a_note_can_be_about_any_line(self):
        said = self.spec(handle={"forks": [{"says": "An empty message is ignored", "at": ["flow.py:13"]}]})
        self.assertEqual(self.errors(said), [])
        self.assertEqual(self.rows(said)[1][13]["words"], "An empty message is ignored")
        self.assertIn("no line of code", self.errors(self.spec(handle={"forks": [{"says": "Something happens here", "at": ["flow.py:999"]}]}))[0])

    def test_kind_needs_evidence(self):
        self.assertEqual(self.errors(self.spec()), [])
        self.assertIn("shows a queue", self.errors(self.spec(send="queue"))[0])

    def test_path_can_stop(self):
        stop = {"from": "handle", "to": "end", "kind": "end", "at": "flow.py:6", "ends": "ignored", "when": "empty", "when_at": "flow.py:5"}
        self.assertEqual(self.errors(self.spec(stop)), [])
        self.assertTrue(self.errors(self.spec({**stop, "at": "flow.py:8"})))

    def test_main_path_must_arrive(self):
        a = {"from": "handle", "to": "ask", "kind": "call", "main": True}
        path = {"from": "x.handle", "to": "x.send"}
        self.assertIn("does not reach", loose(self.spec(a, path=path))[0])
        b = {"from": "ask", "to": "send", "kind": "next", "at": "flow.py:8", "to_at": "flow.py:13", "main": True}
        self.assertEqual(loose(self.spec(a, b, path=path)), [])


class Cloud(unittest.TestCase):
    """Storage, queues, logins and so on, inside the code or outside it with their real name."""

    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini_cloud", Path(tempfile.mkdtemp()) / "i.json")

    def errors(self, far, at, fn="store.py:save"):
        board = {"id": "x", "title": "t", "says": "s", "blocks": [{"id": "a", "title": "a", "code": [fn]}, {"id": "b", "title": "b", **far}],
                 "arrows": [{"from": "a", "to": "b", "kind": "outside", "at": at}]}
        e, _, p = Checker(self.ix, {"boards": [board]}).board(board)
        return e, p

    def test_named_service_shows_where_it_is_set_up(self):
        e, p = self.errors({"kind": "storage", "name": "S3: uploads"}, "store.py:15")
        self.assertEqual(e, [])
        self.assertIn('client("s3")', p[0]["evidence"][1]["code"])

    def test_service_the_code_does_not_use_is_refused(self):
        self.assertIn("speaks of 'SQS'", self.errors({"kind": "queue", "name": "SQS: orders"}, "store.py:15")[0][0])
        self.assertIn("speaks of 'S3'", self.errors({"kind": "storage", "name": "S3: uploads"}, "sums.py:6", "sums.py:words")[0][0])

    def test_name_or_code(self):
        self.assertIn("real name", self.errors({"kind": "storage"}, "store.py:15")[0][0])
        self.assertTrue(any("outside the code" in x for x in self.errors({"kind": "storage", "name": "S3", "code": ["store.py:notify"]}, "store.py:15")[0]))

    def test_entry_without_a_client(self):
        board = {"id": "x", "title": "t", "says": "s", "blocks": [{"id": "g", "title": "g", "kind": "service"}, {"id": "h", "title": "h", "kind": "function", "code": ["store.py:lambda_handler"]}],
                 "arrows": [{"from": "g", "to": "h", "kind": "outside", "at": "store.py:8"}]}
        self.assertEqual(Checker(self.ix, {"boards": [board]}).board(board)[0], [])

    def test_found_by_the_line_that_sets_it_up(self):
        self.assertEqual({n: k for n, (k, _) in found(self.ix).items()}, {"S3": "storage", "Lambda": "function"})
        self.assertEqual(scan('import { SQSClient } from "@aws-sdk/client-sqs"'), [("SQS", 1)])
        self.assertEqual(scan("cards = words  # RDS and s3 are only spoken of here\nx = 's3'"), [])

    def test_keys_never_reach_a_picture(self):
        self.assertNotIn("0123456789", hide(self.ix.line("store.py", 4)))
        self.assertNotIn("hunter2", hide(self.ix.line("store.py", 16)))
        self.assertNotIn("pw", hide('db = connect("postgres://me:pw@host/x")'))
        for plain in ('token = "abc"', "password = read()", 'url = "https://a.b/c"', "secret = os.environ['MY_SECRET_NAME']"):
            self.assertEqual(hide(plain), plain)

    def test_every_icon_is_used(self):
        self.assertEqual({k[2] for k in KINDS.values() if k[2]}, set(ICONS))


class Pictures(unittest.TestCase):
    def scene(self, *blocks, arrows=()):
        from truearrow.layout import scene
        b = {"id": "x", "title": "t", "says": "s", "blocks": list(blocks), "arrows": list(arrows)}
        return scene({"boards": [b], "plan": [{"id": "x"}]}, b, [])

    def test_icons_and_stops_get_room(self):
        n = self.scene(block("a"), block("d", kind="database"), arrows=[
            {"from": "a", "to": "end", "kind": "end", "ends": "gives up"}, {"from": "d", "to": "end", "kind": "end", "ends": "gives up"}])["nodes"]
        self.assertGreater(n["d"]["h"], n["a"]["h"])
        self.assertEqual([v["kind"] for v in n.values()].count("end"), 1)  # two paths that stop the same way share one

    def test_key_has_only_what_is_there(self):
        from truearrow.render import key
        p = {**self.scene(block("a"), block("q", kind="queue")), "edges": []}
        self.assertIn("queue", key(p, 500)[0])
        self.assertNotIn("database", key(p, 500)[0])


class Canvas(unittest.TestCase):
    """All pictures on one plane, joined up."""
    @staticmethod
    def spec(n=5):
        b = [{"id": f"p{i}", "title": f"Picture number {i}", "says": "s", "_proofs": [{"arrow": j, "status": "proven"} for j in range(3)],
              "blocks": [block("a"), block("b"), block("c")],
              "arrows": [{"from": "a", "to": "b", "kind": "call", "main": True}, {"from": "b", "to": "c", "kind": "call", "main": True},
                         {"from": "c", "to": f"p{(i + 1) % n}.a", "kind": "call", "main": i < n - 1}]} for i in range(n)]
        return {"title": "t", "boards": b, "plan": [{"id": "p0"}]}

    def test_joined_and_tidy_both_ways(self):
        from truearrow.canvas import canvas
        for across in (False, True):
            p, frames, joins, m = canvas(self.spec(), across)
            self.assertEqual((m["hard"], m["arrow_through_block"]), (0, []))
            self.assertEqual((len(frames), len(joins)), (5, 5))
            for j in joins:  # each line starts and ends on its own two signposts
                for end, spot in (("s", j["pts"][0]), ("t", j["pts"][-1])):
                    n = p["nodes"][j[end]]
                    self.assertTrue(n["x"] - 1 <= spot[0] <= n["x"] + n["w"] + 1 and n["y"] - 1 <= spot[1] <= n["y"] + n["h"] + 1)

    def test_flow_runs_the_way_asked(self):
        from truearrow.layout import place, scene
        s = self.spec()
        for across, k in ((False, "y"), (True, "x")):
            n = place([scene(s, s["boards"][0], [])], across)[0][0]["nodes"]
            self.assertTrue(n["a"][k] < n["b"][k] < n["c"][k])

    def test_page_is_whole(self):
        from truearrow.canvas import canvas_page
        text, _ = canvas_page(self.spec(), None, None, (None, []))
        self.assertNotIn("@@", text)

    def test_light_until_asked(self):
        from collections import Counter
        from truearrow.canvas import canvas_page
        from truearrow.coverage import coverage
        from truearrow.render import page
        s = {**self.spec(), "skip": [], "entries": []}
        ix = Index.build(Path(__file__).parent / "mini", Path(tempfile.mkdtemp()) / "i.json")
        for text in (canvas_page(s, None, None, (None, []))[0], page(s, [], coverage(ix, s), None, None, (Counter(), []))):
            self.assertIn('id="look"', text)
            for x in ("prefers-color-scheme", "data-theme"):
                self.assertNotIn(x, text)


class TypeScript(unittest.TestCase):
    """What a TypeScript repo has that the Python one does not."""
    @classmethod
    def setUpClass(cls):
        cls.ix = Index.build(Path(__file__).parent / "mini_ts", Path(tempfile.mkdtemp()) / "i.json")
        cls.links = {(s, d): how for s, d, how, _ in cls.ix.edges}

    def link(self, a, b):
        return self.links.get((a, b))

    def test_calls_across_files(self):
        self.assertEqual(self.link("app.ts:answer", "lib/wire.ts:transmit"), "call")      # re-exported and renamed twice
        self.assertEqual(self.link("app.ts:handle", "lib/queue.ts:makeQueue.push"), "call")   # object returned by a function
        self.assertEqual(self.link("app.ts:handle", "lib/queue.ts:makeQueue.drain"), "call")  # taken out of it first
        self.assertEqual(self.link("app.ts:handle", "lib/late.ts:late"), "call")          # await import(), behind a wrapper
        self.assertEqual(self.link("app.ts:handle", "app.ts:lazy"), "call")

    def test_functions_handed_over(self):
        self.assertEqual(self.link("app.ts:handle", "app.ts:answer"), "passed-as-value")

    def test_interface(self):
        self.assertEqual(self.link("lib/wire.ts:transmit", "lib/wire.ts:Phone.write"), "call")
        for c in ("Phone", "Radio"):  # two classes fit, so neither is proven
            self.assertEqual(self.link("lib/wire.ts:transmit", f"lib/wire.ts:{c}.close"), "one-of")
        board = {"id": "x", "title": "t", "says": "s", "arrows": [{"from": "a", "to": "b", "kind": "call"}], "blocks": [
            {"id": "a", "title": "a", "code": ["lib/wire.ts:transmit"]}, {"id": "b", "title": "b", "code": ["lib/wire.ts:Radio.close"]}]}
        self.assertIn("settled at run time", Checker(self.ix, {"boards": [board]}).board(board)[0][0])

    def test_no_false_links(self):
        self.assertIsNone(self.link("app.ts:onlyTypes", "app.ts:handle"))   # named in a type only
        self.assertIsNone(self.link("app.ts:handle", "lib/late.ts:add"))    # Set.add is not our add
        self.assertFalse([i for i in self.ix.sym if "late.check" in i])     # a test file with an ordinary name


class Mess(unittest.TestCase):
    @staticmethod
    def node(i, x, y, title="ok"):
        return {"id": i, "kind": "step", "x": x, "y": y, "w": 100, "h": 40, "inner": 80, "title": [title], "text": [], "code": []}

    def run_lint(self, nodes, edges=()):
        return measure({"nodes": {n["id"]: n for n in nodes}, "edges": list(edges), "w": 500, "h": 500})

    @staticmethod
    def edge(s, t, *pts, box=None):
        return {"s": s, "t": t, "pts": list(pts), "box": box, "label": ["l"]}

    def test_faults_are_counted(self):
        n = self.node
        self.assertTrue(self.run_lint([n("a", 0, 0), n("b", 50, 20)])["blocks_overlap"])
        self.assertTrue(self.run_lint([n("a", 0, 0, "a title far too long for its box")])["text_spills"])
        three = [n("a", 0, 0), n("b", 0, 200), n("c", 0, 100)]
        self.assertTrue(self.run_lint(three, [self.edge("a", "b", (50, 40), (50, 200))])["arrow_through_block"])
        x = [self.edge("a", "b", (200, 0), (200, 300)), self.edge("a", "b", (150, 90), (300, 90))]
        self.assertEqual(len(self.run_lint(three[:2], x)["crossings"]), 1)
        same = [self.edge("a", "b", (200, 0), (200, 300)), self.edge("a", "b", (200, 50), (200, 90))]
        self.assertTrue(self.run_lint(three[:2], same)["arrows_share_line"])
        self.assertTrue(self.run_lint(three, [self.edge("a", "b", (300, 0), (300, 9), box=(80, 110, 40, 15))])["label_on_block"])

    def test_clean_board_is_clean(self):
        m = self.run_lint([self.node("a", 0, 0), self.node("b", 0, 100)], [self.edge("a", "b", (50, 40), (50, 100))])
        self.assertEqual((m["hard"], len(m["crossings"])), (0, 0))

    def test_widest_row_is_named(self):
        m = self.run_lint([self.node("a", 0, 0, "left"), self.node("b", 200, 0, "right"), self.node("c", 0, 100, "below")])
        self.assertEqual(m["row"], "left | right")


if __name__ == "__main__":
    unittest.main()
