"""One graph per group of documents that share images (1.4.0, build
2026-12-10b). Groups are found after the scope and the widely-shared
threshold; documents on their own go together in one graph; the counted
group sizes equal the graphs written; the index page lists the groups and
what the set leaves out. Synthetic data only: test_graph_list's case (A, B,
C and A's prior version) plus D (only the logo), E and F (sharing an image
of their own) and G (one image twice on its page)."""
import io
import hashlib
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_graph_list import make_case, HAVE_NX, REAL_PYVIS, FAKE  # noqa
from pdf_forensics.graph import sizing as Z                      # noqa: E402
from pdf_forensics.graph.groups import components                # noqa: E402
from pdf_forensics.graph.data import load_data                   # noqa: E402


def _png(colour):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (16, 16), colour).save(b, "PNG")
    return b.getvalue()


def add_doc(conn, name, images):
    aid = conn.execute(
        "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
        "pdf_md5, total_pages, analyzed_at) VALUES (?,?,1,?,1,'2026-01-01')",
        (f"{name}.pdf", f"C:\\Case 7\\{name}.pdf", name * 8)).lastrowid
    pid = conn.execute("INSERT INTO pages (analysis_id, page_number) "
                       "VALUES (?,1)", (aid,)).lastrowid
    for x, data in enumerate(images, 1):
        did = conn.execute(
            "INSERT INTO image_data (analysis_id, xref, format_ext, width_px,"
            " height_px, image_bytes, byte_size, md5_hash) VALUES "
            "(?,?,'png',16,16,?,?,?)", (aid, x, data, len(data),
                                       hashlib.md5(data).hexdigest())
        ).lastrowid
        conn.execute("INSERT INTO images (page_id, image_data_id, label) "
                     "VALUES (?,?,?)", (pid, did, f"Im{x}"))
    return aid


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "case.db")
        self.conn, self.ids, self.logo = make_case(self.db)
        c = self.conn
        logo = c.execute("SELECT image_bytes FROM image_data WHERE md5_hash"
                         " = ? LIMIT 1", (self.logo,)).fetchone()[0]
        ef, g = _png("purple"), _png("orange")
        self.d = add_doc(c, "D", [logo])
        self.e = add_doc(c, "E", [ef])
        self.f = add_doc(c, "F", [ef])
        self.g = add_doc(c, "G", [g, g])
        c.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_components(self):
        rows = load_data(self.conn, scope="cross_document")
        comps = components(Z.leave_out_wide(rows, 3, True)[0], True)
        self.assertEqual([sorted(c["docs"]) for c in comps],
                         [sorted([self.ids["A"], self.ids["B"],
                                  self.ids["C"]]), sorted([self.e, self.f])])
        # without the threshold the logo joins D to A, B, C
        comps = components(rows, True)
        self.assertEqual(len(comps), 2)
        self.assertIn(self.d, comps[0]["docs"])
        # all placements: A's prior version joins A (lineage); G on its own
        rows = load_data(self.conn, scope="all_placements")
        comps = components(rows, True)
        self.assertIn(self.ids["A_v1"], comps[0]["docs"])
        self.assertEqual([c["docs"] for c in comps if len(c["keys"]) == 1],
                         [{self.g}])

    @unittest.skipUnless(HAVE_NX, "networkx not installed")
    def test_generated_set(self):
        from pdf_forensics.graph import visualization as V
        from pdf_forensics.graph.generate import generate_scope
        saved = V.__dict__.get("Network")
        if not REAL_PYVIS:
            sys.path.insert(0, FAKE)
        try:
            from pyvis.network import Network
            V.Network = Network
            out = os.path.join(self.tmp.name, "graph-all.html")
            res = generate_scope({
                "db": self.db, "scope": "all_placements",
                "group_versions": True, "out_path": out,
                "case_number": "7", "leave_out_over": 3, "groups": True})
            gr = res["groups"]
            self.assertEqual((gr["count"], gr["singles"], gr["files"]),
                             (2, 1, 3))
            folder = os.path.join(self.tmp.name, "graph-all_groups")
            self.assertEqual(sorted(os.listdir(folder)),
                             ["group-001.html", "group-002.html",
                              "group-singles.html"])
            # counted sizes = the graphs written
            cc = Z.CaseCounts(self.conn)
            multi, singles = cc.groups("all_placements", True, False, 3)
            self.assertEqual([m["nodes"] for m in multi]
                             + [singles["nodes"]],
                             [int(re.search(r"(\d+) nodes", x).group(1))
                              for x in self._node_counts(folder)])
            self.assertEqual(gr["largest_nodes"], multi[0]["nodes"])
            with open(out, encoding="utf-8") as fh:
                idx = fh.read()
            self.assertIn("Graph groups", idx)
            self.assertIn('"file": "graph-all_groups/group-001.html"', idx)
            self.assertIn("Left out as widely shared (1)", idx)
            self.assertIn("Nothing to show in this scope", idx)
            self.assertIn("D.pdf", idx)            # only the logo: listed
            with open(os.path.join(folder, "group-002.html"),
                      encoding="utf-8") as fh:
                g2 = fh.read()
            # the index opens in a new tab (build 2026-12-21h)
            self.assertTrue('id="group-badge" target="_blank" '
                            'rel="noopener" href="../graph-all.html"' in g2)
            self.assertTrue("Group 2 of 2 \u00b7 index" in g2)
            import json
            i = g2.index("const COVERAGE = ") + len("const COVERAGE = ")
            cov, _ = json.JSONDecoder().raw_decode(g2, i)
            self.assertEqual(cov["mode"], "group")
            self.assertEqual([e["name"] for e in cov["graphed"]],
                             ["E.pdf", "F.pdf"])
            self.assertEqual(cov["totals"]["no_images"], 1)    # D
            with open(os.path.join(folder, "group-singles.html"),
                      encoding="utf-8") as fh:
                self.assertTrue("Documents on their own" in fh.read())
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

    def _node_counts(self, folder):
        """'N nodes' of each group graph, from the nodes it holds."""
        import json
        out = []
        for name in ("group-001.html", "group-002.html",
                     "group-singles.html"):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                h = fh.read()
            i = h.index("var nodes = ") + len("var nodes = ")
            nodes, _ = json.JSONDecoder().raw_decode(h, i)
            out.append(f"{len(nodes)} nodes")
        return out


if __name__ == "__main__":
    unittest.main()
