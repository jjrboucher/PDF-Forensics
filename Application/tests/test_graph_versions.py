"""Prior versions in graphs (1.4.0, build 2026-12-08f): which prior versions
add nothing (every image also in the current version), and which images
were removed later (in a prior version, not in the current one). Read from
every placement in the database, not only the reused images a graph draws.
Synthetic data only."""
import hashlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_forensics.database import init_db                     # noqa: E402
from pdf_forensics.graph.data import load_data                 # noqa: E402
from pdf_forensics.graph import versions as V                  # noqa: E402


def _png(c):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (8, 8), c).save(b, "PNG")
    return b.getvalue()


IMG = {k: _png(c) for k, c in (("p", "red"), ("q", "blue"),
                               ("r", "green"), ("s", "white"))}
MD5 = {k: hashlib.md5(v).hexdigest() for k, v in IMG.items()}


def make(path):
    """X (current): p, q. X v1: p, r (r gone from X). X v2: p (adds nothing
    ). Y: q, r."""
    conn = init_db(path)

    def doc(name, src=None, ver=None, imgs=()):
        aid = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at, source_analysis_id, "
            "version_number) VALUES (?,?,?,?,1,'t',?,?)",
            (name, "C:\\C\\" + name, 1, name, src, ver)).lastrowid
        pid = conn.execute("INSERT INTO pages (analysis_id, page_number) "
                           "VALUES (?,1)", (aid,)).lastrowid
        for x, k in enumerate(imgs, 1):
            did = conn.execute(
                "INSERT INTO image_data (analysis_id, xref, format_ext, "
                "image_bytes, byte_size, md5_hash) VALUES (?,?,?,?,?,?)",
                (aid, x, "png", IMG[k], len(IMG[k]), MD5[k])).lastrowid
            conn.execute("INSERT INTO images (page_id, image_data_id, label)"
                         " VALUES (?,?,?)", (pid, did, f"Im{x}"))
        return aid
    x = doc("X.pdf", imgs="pq")
    v1 = doc("X.pdf", src=x, ver=1, imgs="pr")
    v2 = doc("X.pdf", src=x, ver=2, imgs="p")
    y = doc("Y.pdf", imgs="qr")
    conn.commit()
    return conn, {"X": x, "v1": v1, "v2": v2, "Y": y}


class VersionFactsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn, self.ids = make(os.path.join(self.tmp.name, "c.db"))

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_facts_all_placements(self):
        rows = load_data(self.conn, "all_placements", True)
        adds, removed = V.version_facts(self.conn, rows)
        self.assertFalse(adds[self.ids["v1"]])     # holds r, gone from X
        self.assertTrue(adds[self.ids["v2"]])      # only p, also in X
        self.assertEqual(removed, {MD5["r"]: [
            {"doc": "X.pdf", "doc_id": self.ids["X"], "versions": [1]}]})

    def test_facts_versions_separate(self):
        rows = load_data(self.conn, "all_placements", False)
        adds, removed = V.version_facts(self.conn, rows)
        self.assertEqual(adds, {self.ids["v1"]: False,
                                self.ids["v2"]: True})
        self.assertIn(MD5["r"], removed)

    def test_apply_marks_graph(self):
        import networkx as nx
        rows = load_data(self.conn, "all_placements", True)
        adds, removed = V.version_facts(self.conn, rows)
        G = nx.Graph()
        G.add_node(f"img_{MD5['r']}")
        G.add_node(f"img_{MD5['p']}")
        im = {MD5["r"]: {}, MD5["p"]: {}}
        dm = {self.ids["v1"]: {}, self.ids["v2"]: {}}
        V.apply(G, im, dm, adds, removed)
        self.assertTrue(G.nodes[f"img_{MD5['r']}"]["removed_later"])
        self.assertNotIn("removed_later", G.nodes[f"img_{MD5['p']}"])
        # no halo, no extra label (build 2026-12-08h: inner dot instead)
        self.assertNotIn("shadow", G.nodes[f"img_{MD5['r']}"])
        self.assertNotIn("label", G.nodes[f"img_{MD5['r']}"])
        self.assertEqual(im[MD5["r"]]["removed_later"][0]["versions"], [1])
        self.assertEqual(dm[self.ids["v1"]]["adds_nothing"], False)
        self.assertEqual(dm[self.ids["v2"]]["adds_nothing"], True)

    def test_no_versions(self):
        self.assertEqual(V.version_facts(self.conn, []), ({}, {}))

    def test_legend_markup(self):
        tb = ('<div class="legend">'
              '<span class="legend-item" title="Within-lineage reuse: x">'
              '<span class="dot version-ring"></span>Version reuse</span>'
              '<span class="legend-item" title="A placement that lives in a '
              'prior version">'
              '<span class="dash"></span>Prior version</span></div>')
        css, out, js = V.inject(tb)
        self.assertIn('data-risk="versionreuse"', out)
        self.assertIn('data-risk="prior"', out)
        self.assertLess(out.index("Prior version"),
                        out.index("Removed later"))
        self.assertIn("hidePriorVersionsAddingNothing", js)


class GeneratedPageTests(unittest.TestCase):
    """The marks reach the generated page (pyvis stand-in where missing)."""

    def test_page(self):
        try:
            import networkx  # noqa: F401
        except ImportError:
            self.skipTest("networkx not installed")
        import json
        import re
        from pdf_forensics.graph import visualization as Vz
        from pdf_forensics.graph.generate import generate_scope
        here = os.path.dirname(os.path.abspath(__file__))
        fake = os.path.join(here, "fake_pyvis")
        try:
            import pyvis.network  # noqa: F401
            real = True
        except ImportError:
            real = False
        saved = Vz.__dict__.get("Network")
        if not real:
            sys.path.insert(0, fake)
        tmp = tempfile.TemporaryDirectory()
        try:
            from pyvis.network import Network
            Vz.Network = Network
            db = os.path.join(tmp.name, "c.db")
            conn, ids = make(db)
            conn.close()
            out = os.path.join(tmp.name, "g.html")
            generate_scope({"db": db, "scope": "all_placements",
                            "group_versions": True, "out_path": out,
                            "case_number": None})
            html = open(out, encoding="utf-8").read()
            meta = json.loads(re.search(r"const IMAGE_META = (\{.*?\});\n",
                                        html, re.S).group(1))
            self.assertEqual(meta[MD5["r"]]["removed_later"][0]["versions"],
                             [1])
            self.assertEqual(meta[MD5["p"]]["removed_later"], [])
            self.assertTrue(meta[MD5["p"]]["is_version_reuse"])
            dmeta = json.loads(re.search(r"const DOC_META = (\{.*?\});\n",
                                         html, re.S).group(1))
            self.assertIs(dmeta[str(ids["v2"])]["adds_nothing"], True)
            self.assertIs(dmeta[str(ids["v1"])]["adds_nothing"], False)
            self.assertIn('data-risk="prior"', html)
            self.assertIn("Removed later <b>(1)</b>", html)
            self.assertNotIn("REMOVED LATER", html)
            self.assertIn("bullseyeRenderer", html)
            # build 2026-12-09b: node counter; bulk actions batched
            self.assertIn('id="graph-counter"', html)
            self.assertIn("function origEdgesOf", html)
            self.assertNotIn("ORIGINAL_EDGES.forEach(e => {\n        if (nodes",
                             html)
            # build 2026-12-09c: bulk actions in one batch
            self.assertIn("excludeImagesBatch(list)", html)
            self.assertIn("function batchDataSets", html)
            self.assertIn('"removed_later": true', html)
            # build 2026-12-09e: Filters pane and Clear all exclusions
            facets = json.loads(re.search(r"const DOC_FACETS = (\{.*?\});\n",
                                          html, re.S).group(1))
            self.assertEqual(set(facets), {str(i) for i in dmeta})
            self.assertIn('data-pane="filters-panel"', html)
            self.assertLess(html.index('id="filters-btn"'),
                            html.index('id="excluded-btn"'))
            self.assertIn('id="clear-excl-btn"', html)
            self.assertIn('id="filter-indicator"', html)
            self.assertIn("filtersReapply()", html)
            # build 2026-12-09g: open image in new tab, saved views, the
            # view behind each report item, search matches marked
            self.assertIn("const IMAGE_FILES = {", html)
            self.assertIn("function openImageTab", html)
            self.assertIn('id="save-view-btn"', html)
            self.assertIn('id="load-view-btn"', html)
            self.assertIn('VIEW_FORMAT = "pdf-forensics-graph-view"', html)
            self.assertIn("reportItemViewHtml(md5)", html)
            self.assertIn("reportViewSetsHtml()", html)
            self.assertIn("matched in path", html)
        finally:
            tmp.cleanup()
            if saved is None:
                Vz.__dict__.pop("Network", None)
            else:
                Vz.Network = saved
            if not real:
                sys.path.remove(fake)
                for m in [m for m in sys.modules
                          if m == "pyvis" or m.startswith("pyvis.")]:
                    del sys.modules[m]


class RemovedReportTests(unittest.TestCase):
    """The forensic report "Images Removed Between Versions"."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "c.db")
        self.conn, self.ids = make(self.db)
        self.conn.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_rows_and_html(self):
        from pdf_forensics.reports.queries import get_report_by_id as get_report
        from pdf_forensics.reports.renderer import generate_report
        import sqlite3
        rep = get_report("removed_between_versions")
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        cols, data, notice = rep["query_fn"](conn)
        conn.close()
        self.assertEqual(len(data), 1)
        row = data[0]
        self.assertEqual((row["Document"], row["Versions"], row["Pages"],
                          row["Image MD5"], row["Elsewhere"]),
                         ("X.pdf", "1", "v1: p.1", MD5["r"], 1))
        self.assertTrue(row["Thumbnail"].startswith("data:image/"))
        self.assertIn("1 image(s) in 1 document(s)", notice)
        out = os.path.join(self.tmp.name, "r.html")
        n = generate_report(self.db, rep, out)
        self.assertEqual(n, 1)
        html = open(out, encoding="utf-8").read()
        self.assertIn('<img src="data:image/', html)
        self.assertIn("Images Removed Between Versions", html)

    def test_no_versions(self):
        import sqlite3
        from pdf_forensics.reports.queries import get_report_by_id as get_report
        db = os.path.join(self.tmp.name, "empty.db")
        init_db(db).close()
        conn = sqlite3.connect(db)
        got = get_report("removed_between_versions")["query_fn"](conn)
        conn.close()
        self.assertEqual(got[1][0]["Document"], "None")

    def test_listed_in_image_analysis(self):
        from pdf_forensics.reports.queries import REPORT_GROUPS
        groups = dict(REPORT_GROUPS)
        self.assertEqual(groups["Image Analysis"][0],
                         "removed_between_versions")


if __name__ == "__main__":
    unittest.main()
