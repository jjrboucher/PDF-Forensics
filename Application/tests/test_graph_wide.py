"""Graph sizes before generating and widely shared images (1.4.0, build
2026-12-10). The counted size of every scope, page setting and threshold
equals the graph the builder makes; images shared by more than N documents
are left out and stated. Synthetic data only (test_graph_list's case plus a
document D that holds only the logo)."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_graph_list import make_case, HAVE_NX, REAL_PYVIS, FAKE  # noqa
from pdf_forensics.graph import sizing as Z                      # noqa: E402
from pdf_forensics.graph.data import load_data                   # noqa: E402

SCOPES = ("all_placements", "cross_page", "cross_document")


class WideTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "case.db")
        self.conn, self.ids = make_case(self.db)[:2]
        c = self.conn
        # D: only the logo (so it is linked to others only through it)
        d = c.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at) VALUES "
            "('D.pdf','C:\\\\Case 7\\\\D.pdf',1,'d',1,'2026-01-01')").lastrowid
        pid = c.execute("INSERT INTO pages (analysis_id, page_number) "
                        "VALUES (?,1)", (d,)).lastrowid
        logo = c.execute("SELECT id, md5_hash, image_bytes, byte_size FROM "
                         "image_data WHERE analysis_id = ? AND xref = 1",
                         (self.ids["A"],)).fetchone()
        did = c.execute(
            "INSERT INTO image_data (analysis_id, xref, format_ext, width_px,"
            " height_px, image_bytes, byte_size, md5_hash) VALUES "
            "(?,1,'png',16,16,?,?,?)", (d, logo[2], logo[3], logo[1])
        ).lastrowid
        c.execute("INSERT INTO images (page_id, image_data_id, label) "
                  "VALUES (?,?,'Im1')", (pid, did))
        c.commit()
        self.d, self.logo = d, logo[1]

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    @unittest.skipUnless(HAVE_NX, "networkx not installed")
    def test_sizes_match_the_builder(self):
        from pdf_forensics.graph.builder import build_graph
        cc = Z.CaseCounts(self.conn)
        for scope in SCOPES:
            for g in (True, False):
                for pages in (False, True):
                    for n in (None, 2, 3):
                        rows = load_data(self.conn, scope=scope,
                                         group_versions=g)
                        if n:
                            rows = Z.leave_out_wide(rows, n, g)[0]
                        G = build_graph(rows, {}, show_pages=pages)
                        s = cc.size(scope, g, pages, n)
                        self.assertEqual(
                            (s["nodes"], s["links"]),
                            (G.number_of_nodes(), G.number_of_edges()),
                            (scope, g, pages, n))

    def test_wide_count_and_leave_out(self):
        cc = Z.CaseCounts(self.conn)
        # the logo is in A, B, C and D: 4 documents
        txt, k, only = cc.wide_text(3, True)
        self.assertEqual((k, only), (1, 1))          # D only through it
        self.assertEqual(txt, "1 image(s); 1 document(s) linked to others "
                              "only through them")
        self.assertEqual(cc.wide_text(4, True)[1:], (0, 0))
        rows = load_data(self.conn, scope="cross_document")
        kept, left, only_docs = Z.leave_out_wide(rows, 3, True)
        self.assertEqual([(e["md5"], e["documents"], e["placements"])
                          for e in left], [(self.logo, 4, 4)])
        self.assertEqual(only_docs, {self.d})
        self.assertNotIn(self.logo, {r[6] for r in kept})
        tips = Z.suggestions(cc, "all_placements", True, True)
        self.assertTrue(tips[0].startswith("Cross-document scope"))
        self.assertTrue(any(t.startswith("Without page nodes") for t in tips))
        self.assertTrue(tips[-1].startswith("Graph a smaller set"))
        self.assertFalse(Z.is_large(cc.size("all_placements", True, True)))
        self.assertTrue(Z.is_large({"nodes": 3001, "links": 0}))
        self.assertTrue(Z.is_large({"nodes": 1, "links": 10001}))

    @unittest.skipUnless(HAVE_NX, "networkx not installed")
    def test_generated_graph_states_what_was_left_out(self):
        from pdf_forensics.graph import visualization as V
        from pdf_forensics.graph.generate import generate_scope
        saved = V.__dict__.get("Network")
        if not REAL_PYVIS:
            sys.path.insert(0, FAKE)
        try:
            from pyvis.network import Network
            V.Network = Network
            out = os.path.join(self.tmp.name, "g.html")
            res = generate_scope({
                "db": self.db, "scope": "cross_document",
                "group_versions": True, "out_path": out,
                "case_number": None, "leave_out_over": 3})
            self.assertEqual(res["left_out"], {"over": 3, "images": 1,
                                               "documents_only": 1,
                                               "analyses_only": 1})
            with open(out, encoding="utf-8") as fh:
                html = fh.read()
            self.assertIn('id="wide-badge"', html)
            self.assertIn("Images left out: 1 widely shared", html)
            self.assertIn('"over": 3', html)
            self.assertIn("only images shared by more than 3 documents",
                          html)
            self.assertIn("wideCoverLine()", html)
            self.assertIn("wideReportHtml()", html)
            self.assertNotIn(f'"img_{self.logo}"', html)
            # everything left out: nothing written
            out2 = os.path.join(self.tmp.name, "g2.html")
            res2 = generate_scope({
                "db": self.db, "scope": "cross_document",
                "group_versions": True, "out_path": out2,
                "case_number": None, "leave_out_over": 2})
            self.assertFalse(res2.get("left_out_all"))
            # without the option: no badge
            out3 = os.path.join(self.tmp.name, "g3.html")
            generate_scope({"db": self.db, "scope": "cross_document",
                            "group_versions": True, "out_path": out3,
                            "case_number": None})
            with open(out3, encoding="utf-8") as fh:
                self.assertNotIn('id="wide-badge"', fh.read())
        finally:
            if saved is None:
                V.__dict__.pop("Network", None)
            else:
                V.Network = saved
            if not REAL_PYVIS:
                sys.path.remove(FAKE)
                for m in [m for m in sys.modules
                          if m == "pyvis" or m.startswith("pyvis.")]:
                    del sys.modules[m]


if __name__ == "__main__":
    unittest.main()
