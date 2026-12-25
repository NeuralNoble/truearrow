"""python -m unittest from the project folder. Each test tries to get something false or messy past the harness."""
import tempfile
import unittest
from pathlib import Path

from truearrow.check import Checker
from truearrow.cli import alone, loose, merge
from truearrow.forks import Forks
from truearrow.index import Index, hide, repo_name
from truearrow.kinds import ICONS, KINDS
from truearrow.lint import measure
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

    def test_picture_without_a_way_in(self):
        b = lambda i, *a: {"id": i, "blocks": [], "arrows": [{"from": f, "to": t} for f, t in a]}
        spec = {"plan": [{"id": "all"}], "path": {"from": "in.x"}, "boards": [b("all"), b("in", ("x", "out.y")), b("out"), b("lost", ("z", "out.y"))]}
        self.assertEqual([x.split("'")[1] for x in alone(spec)], ["lost"])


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

    def test_words_need_a_branch(self):
        e = self.errors(self.spec(handle={"forks": [{"says": "Something happens here", "at": ["flow.py:13"]}]}))
        self.assertIn("not the first line of a branch", e[0])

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
