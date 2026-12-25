"""python -m unittest from the project folder. Each test tries to get something false or messy past the harness."""
import tempfile
import unittest
from pathlib import Path

from truearrow.check import Checker
from truearrow.index import Index
from truearrow.lint import measure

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


if __name__ == "__main__":
    unittest.main()
