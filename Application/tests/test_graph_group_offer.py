"""One graph, or one per group? (1.4.1, builds 2026-12-21d and f). When the
per-group option was left alone and the whole-case graph would be large,
Generate asks. Build 2026-12-21f (user request): leaving out widely shared
images is a separate choice in the same question, starting as set on the
Graph screen, never made for the user. Synthetic data only
(test_graph_groups' case); the limits are lowered so the small case
counts as large. The dialog runs against a small fake of tkinter."""
import importlib
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from test_graph_groups import GroupTests                          # noqa
from pdf_forensics.graph import sizing as Z                      # noqa: E402

APP = os.path.join(ROOT, "pdf_forensics", "gui", "app.py")


class OfferTests(GroupTests):
    def cc(self):
        return Z.CaseCounts(self.conn)

    def test_not_large_no_question(self):
        self.assertIsNone(Z.group_offer(self.cc(), "all_placements", True,
                                        False))

    def test_offer_keeps_user_settings(self):
        with mock.patch.object(Z, "LARGE_NODES", 5):
            o = Z.group_offer(self.cc(), "all_placements", True, False)
            text = Z.offer_text(o)
        p = o["current"]
        self.assertIsNone(p["over"])               # nothing left out
        self.assertEqual(p["whole"]["nodes"], 14)
        self.assertEqual(p["graphs"], 3)
        self.assertEqual(p["largest"]["nodes"], 9)
        self.assertFalse(o["splits_only_with_threshold"])
        self.assertIn("With the current settings, the whole-case All Placements graph would have about 14 nodes and 13 links", text)
        self.assertIn("off (every image included)", text)
        self.assertIn("3 graphs: 2 group(s) of documents that share images "
                      "(the largest about 9 nodes", text)
        self.assertIn("one graph of the 1 document(s) that share no image "
                      "with another document (about 2 nodes", text)
        self.assertIn("The largest group graph would be large", text)
        self.assertIn("No image links two groups", text)
        self.assertIn("ONE GRAPH FOR THE WHOLE CASE", text)
        self.assertIn('and "Widely shared images" on the Graph', text)

    def test_parts_named_separately(self):
        """Build 2026-12-21g (user report): the documents-on-their-own
        graph can be larger than any group and grows as the threshold is
        lowered; it is no longer reported as the largest group graph."""
        one = lambda n, **k: dict({"nodes": n, "links": n, "documents": 1,
                                   "images": 1, "pages": 0}, **k)
        m, s1 = [one(4), one(2)], one(9, lineages=7)
        with mock.patch.object(Z, "LARGE_NODES", 5), \
                mock.patch.object(Z, "LARGE_LINKS", 5):
            t = Z.group_parts_text(m, s1)
            p = {"over": None, "multi": m, "singles": s1, "graphs": 3,
                 "splits": True, "group_large": Z.is_large(m[0]),
                 "singles_large": Z.is_large(s1)}
            g = Z.per_group_text(p)
        self.assertEqual(t, "largest group graph 4 nodes (1 documents, 1 "
                            "images), 4 links; documents on their own (7) 9 "
                            "nodes (1 documents, 1 images), 9 links (large)")
        self.assertIn("(the largest about 4 nodes and 4 links)", g)
        self.assertIn("(about 9 nodes and 9 links)", g)
        self.assertIn("The graph of documents on their own would be large; "
                      "the next message suggests ways to make it smaller.", g)
        self.assertNotIn("largest group graph would be large", g.lower())

    def test_plan_with_threshold(self):
        with mock.patch.object(Z, "LARGE_NODES", 8):
            p = Z.group_plan(self.cc(), "all_placements", True, False, 3)
            text = Z.per_group_text(p)
        self.assertEqual(p["over"], 3)
        self.assertEqual(p["wide_images"], 1)      # the logo
        self.assertEqual(p["largest"]["nodes"], 7)
        self.assertFalse(p["still_large"])
        self.assertIn("Apart from the images left out, no image links", text)

    def test_user_threshold_kept(self):
        with mock.patch.object(Z, "LARGE_NODES", 5):
            o = Z.group_offer(self.cc(), "all_placements", True, False, 3)
        self.assertEqual(o["current"]["over"], 3)
        self.assertEqual(o["suggest_over"], 3)

    def test_splits_only_with_threshold(self):
        cc = self.cc()
        one = {"nodes": 99, "links": 99, "documents": 9, "images": 9,
               "pages": 0, "lineages": 9}
        two = [dict(one, nodes=40), dict(one, nodes=30)]
        real = cc.groups

        def groups(scope, grouped, pages, over=None):
            return ([one], None) if over is None else (two, None)
        with mock.patch.object(Z, "LARGE_NODES", 5), \
                mock.patch.object(Z, "DEFAULT_WIDE", 3), \
                mock.patch.object(cc, "groups", side_effect=groups):
            o = Z.group_offer(cc, "all_placements", True, False)
            self.assertTrue(o["splits_only_with_threshold"])
            self.assertIsNone(o["current"]["over"])   # still not ticked
            self.assertIn("leaving them out below", Z.offer_intro(o))
            self.assertIn("Not available with these settings",
                          Z.per_group_text(o["current"]))
        # no threshold helps: no question
        with mock.patch.object(Z, "LARGE_NODES", 5), \
                mock.patch.object(cc, "groups", return_value=([one], None)):
            self.assertIsNone(Z.group_offer(cc, "all_placements", True,
                                            False))
        self.assertTrue(real)

    def test_text_and_log_have_no_names(self):
        cc = self.cc()
        with mock.patch.object(Z, "LARGE_NODES", 5):
            o = Z.group_offer(cc, "all_placements", True, False)
            p3 = Z.group_plan(cc, "all_placements", True, False, 3)
            lines = [Z.offer_text(o), Z.offer_text(o, p3),
                     Z.offer_log(o, o["current"], "one per group"),
                     Z.offer_log(o, p3, "whole case"),
                     Z.wide_line(cc, 3, True)]
        for s in lines:
            self.assertNotIn(".pdf", s)
            self.assertNotIn("Case 7", s)
        self.assertTrue(lines[2].startswith(
            "One graph or one per group: one per group. Every image "
            "included. Whole case 14 "))
        self.assertIn("Leaving out images shared by more than 3 documents "
                      "(1 image(s))", lines[3])
        self.assertIn("(asked with: 14 nodes", lines[3])

    def test_gui_wiring(self):
        src = open(APP, encoding="utf-8").read()
        self.assertIn('groups_var.trace_add("write", _groups_set_by_user)',
                      src)
        self.assertIn("_gsz.group_offer(cc, s, grouped, pages_on, wide_over)",
                      src)
        self.assertIn("start_on=wide_over is not None, start_n=_start_n",
                      src)
        self.assertIn('"groups": per_group,', src)
        self.assertIn("if large and asked_whole:", src)
        self.assertNotIn("auto_threshold", src)


# ---------------------------------------------------------------- dialog
class _Var:
    def __init__(self, value=None):
        self.v, self.cbs = value, []

    def get(self):
        return self.v

    def set(self, v):
        self.v = v
        for cb in list(self.cbs):
            cb()

    def trace_add(self, mode, cb):
        self.cbs.append(cb)


class _W:
    """Any widget: remembers its options; buttons keep their command and
    state; the toplevel's after() runs at once."""
    made = []

    def __init__(self, *a, **k):
        self.k, self.st = k, set()
        _W.made.append(self)

    def __getattr__(self, name):
        return lambda *a, **k: 0

    def pack(self, *a, **k):
        return self

    def state(self, s=None):
        if s:
            for x in s:
                (self.st.discard(x[1:]) if x.startswith("!")
                 else self.st.add(x))
        return self.st

    def after(self, ms, fn):
        fn()
        return "id"


def _fake_tk():
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    for n in ("Toplevel", "Frame", "Label"):
        setattr(tk, n, _W)
    for n in ("Checkbutton", "Spinbox", "Label", "Button"):
        setattr(ttk, n, _W)
    tk.BooleanVar = tk.StringVar = _Var
    tk.ttk = ttk
    return tk, ttk


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: sys.modules.get(k) for k in (
            "tkinter", "tkinter.ttk", "pdf_forensics.gui",
            "pdf_forensics.gui.theme", "pdf_forensics.gui.group_prompt")}
        tk, ttk = _fake_tk()
        sys.modules["tkinter"], sys.modules["tkinter.ttk"] = tk, ttk
        pkg = types.ModuleType("pdf_forensics.gui")
        pkg.__path__ = [os.path.join(ROOT, "pdf_forensics", "gui")]
        sys.modules["pdf_forensics.gui"] = pkg
        sys.modules.pop("pdf_forensics.gui.theme", None)
        sys.modules.pop("pdf_forensics.gui.group_prompt", None)
        self.gq = importlib.import_module("pdf_forensics.gui.group_prompt")
        _W.made = []

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def plan(self, n):
        self.asked.append(n)
        return {"over": n, "splits": n is not None or self.splits_without,
                "multi": [], "singles": None, "graphs": 2,
                "largest": {"nodes": 1, "links": 1}, "wide_images": 1,
                "whole": {"nodes": 9, "links": 9}, "whole_large": True,
                "still_large": False, "group_large": False,
                "singles_large": False}

    def run_dialog(self, press, start_on=False, start_n=20, setup=None,
                   splits_without=True):
        self.asked, self.splits_without = [], splits_without
        _W.made = []
        offer = {"scope": "all_placements",
                 "current": self.plan(20 if start_on else None),
                 "splits_only_with_threshold": not splits_without}
        self.asked = []
        parent = _W()

        def wait(win):
            vars_ = {"on": None, "n": None}
            for w in _W.made:
                if w.k.get("text") == "Leave out images shared by more than":
                    vars_["on"] = w.k["variable"]
                if "textvariable" in w.k and w.k.get("from_") == 2:
                    vars_["n"] = w.k["textvariable"]
            if setup:
                setup(vars_)
            for w in _W.made:
                if w.k.get("text") == press:
                    self.button = w
                    w.k["command"]()
                    return
        parent.wait_window = wait
        return self.gq.ask_group_choice(
            parent, offer, self.plan, lambda n: f"{n}", start_on=start_on,
            start_n=start_n)

    def test_per_group_alone_leaves_every_image(self):
        self.assertEqual(self.run_dialog("One graph per group"), (0, None))
        self.assertEqual(self.asked, [None])   # never planned with 20

    def test_both_chosen(self):
        def tick(v):
            v["n"].set("35")
            v["on"].set(True)
        self.assertEqual(self.run_dialog("One graph per group", setup=tick),
                         (0, 35))

    def test_starts_as_on_graph_screen_and_can_be_unticked(self):
        self.assertEqual(self.run_dialog("One graph for the whole case",
                                         start_on=True, start_n=12),
                         (1, 12))
        self.assertEqual(self.run_dialog(
            "One graph for the whole case", start_on=True, start_n=12,
            setup=lambda v: v["on"].set(False)), (1, None))

    def test_bad_number_blocks_answers(self):
        def bad(v):
            v["on"].set(True)
            v["n"].set("1")
        ans = self.run_dialog("One graph per group", setup=bad)
        self.assertEqual(ans, (2, None))       # not accepted; window open
        self.assertIn("disabled", self.button.st)

    def test_per_group_disabled_when_it_cannot_split(self):
        ans = self.run_dialog("One graph per group", splits_without=False)
        self.assertEqual(ans, (2, None))
        self.assertIn("disabled", self.button.st)
        self.assertEqual(self.run_dialog(
            "One graph per group", splits_without=False,
            setup=lambda v: v["on"].set(True)), (0, 20))


del GroupTests

if __name__ == "__main__":
    unittest.main()
