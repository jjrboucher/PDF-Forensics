"""Graphing a chosen list of documents (1.4.0). A list of full paths, as for
"From list" on the analysis screen, is looked up in the case database: an
analysed file, an identical copy of one, a failed file and a path the case
never saw are told apart; prior versions come with their document; and reuse
is counted among the listed documents alone. All data is synthetic."""
import io
import os
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pdf_forensics.database import init_db                      # noqa: E402
from pdf_forensics.graph import selection as S                  # noqa: E402
from pdf_forensics.graph.data import (load_data,                 # noqa: E402
                                      load_findings_for_md5s)
from pdf_forensics.graph.visualization import selection_text    # noqa: E402

try:
    import pyvis.network  # noqa: F401
    REAL_PYVIS = True
except ImportError:
    REAL_PYVIS = False
try:
    import networkx  # noqa: F401
    HAVE_NX = True
except ImportError:
    HAVE_NX = False
FAKE = os.path.join(HERE, "fake_pyvis")

CASE = "C:\\Case 7\\Exhibits\\"


def _png(colour):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (16, 16), colour).save(b, "PNG")
    return b.getvalue()


def make_case(path):
    """Documents A, B, C (current) and A's prior version. Images:
    logo in A, B and C; shared in A and B; bc in B and C; ver in A and its
    own prior version only. A finding on the logo in C."""
    conn = init_db(path)
    ids = {}

    def doc(name, source=None, ver=None):
        aid = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at, source_analysis_id, "
            "version_number) VALUES (?,?,?,?,?,?,?,?)",
            (f"{name}.pdf", CASE + f"{name}.pdf", 1, f"{len(ids):032d}", 1,
             "2026-01-01", source, ver)).lastrowid
        ids[name if ver is None else name + "_v1"] = aid
        return aid

    imgs = {"logo": _png("red"), "shared": _png("blue"),
            "bc": _png("green"), "ver": _png("white")}
    import hashlib
    placed = {}

    def place(aid, names):
        pid = conn.execute("INSERT INTO pages (analysis_id, page_number) "
                           "VALUES (?,1)", (aid,)).lastrowid
        for x, n in enumerate(names, 1):
            data = imgs[n]
            did = conn.execute(
                "INSERT INTO image_data (analysis_id, xref, format_ext, "
                "width_px, height_px, image_bytes, byte_size, md5_hash) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (aid, x, "png", 16, 16, data, len(data),
                 hashlib.md5(data).hexdigest())).lastrowid
            placed[(aid, n)] = conn.execute(
                "INSERT INTO images (page_id, image_data_id, label) "
                "VALUES (?,?,?)", (pid, did, f"Im{x}")).lastrowid

    a = doc("A")
    place(a, ["logo", "shared", "ver"])
    b = doc("B")
    place(b, ["logo", "shared", "bc"])
    c = doc("C")
    place(c, ["logo", "bc"])
    av = doc("A", source=a, ver=1)
    place(av, ["ver"])
    # a finding on C's logo
    conn.execute("INSERT OR IGNORE INTO finding_types (code, label, "
                 "severity) VALUES ('TEST_FINDING', 'Test', 'high')")
    ft = conn.execute("SELECT id FROM finding_types WHERE code = "
                      "'TEST_FINDING'").fetchone()[0]
    c_page = conn.execute("SELECT id FROM pages WHERE analysis_id = ?",
                          (c,)).fetchone()[0]
    fid = conn.execute(
        "INSERT INTO findings (page_id, finding_type_id, detail) "
        "VALUES (?,?,?)", (c_page, ft, "synthetic")).lastrowid
    conn.execute("INSERT INTO finding_images (finding_id, image_id, role) "
                 "VALUES (?,?,?)", (fid, placed[(c, "logo")], "subject"))
    # Submissions as recorded on the examiner's Windows machine (written
    # directly: record_submission makes paths absolute on this one).
    def submit(path, outcome, aid=None):
        conn.execute(
            "INSERT INTO submissions (submitted_at, pdf_path, pdf_filename, "
            "pdf_md5, is_version, outcome, analysis_id) "
            "VALUES ('2026-01-01', ?, ?, 'x', 0, ?, ?)",
            (path, path.rsplit("\\", 1)[-1], outcome, aid))
    for name, aid in (("A", a), ("B", b), ("C", c)):
        submit(CASE + f"{name}.pdf", "analysed", aid)
    # D is an identical copy of B; E failed; A was later re-submitted and
    # failed (the earlier analysis stands)
    submit(CASE + "copies\\D.pdf", "duplicate", b)
    submit(CASE + "E.pdf", "failed")
    submit(CASE + "A.pdf", "failed")
    conn.commit()
    return conn, ids, hashlib.md5(imgs["logo"]).hexdigest()


class GraphListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "case.db")
        self.conn, self.ids, self.logo = make_case(self.db)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def write_list(self, text, encoding="utf-8"):
        p = os.path.join(self.tmp.name, "group 1.txt")
        with open(p, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        return p

    def test_resolve(self):
        p = self.write_list(
            "# chosen from triage\r\n"
            f"\"{CASE.lower().replace(chr(92), '/')}a.pdf\"\r\n"   # case, /
            f"{CASE}copies\\D.pdf\r\n"            # identical copy of B
            f"B.pdf\tCurrent\t{CASE}B.pdf\r\n"    # triage row, B again
            f"{CASE}A.pdf\r\n"                    # A again
            f"{CASE}E.pdf\r\n"                    # failed
            f"{CASE}F.pdf\r\n"                    # never in the case
            "\r\n")
        sel = S.resolve_list(self.conn, p)
        self.assertEqual(sel["entries"], 6)
        self.assertEqual(sel["documents"], 2)               # A and B
        self.assertEqual(sel["ids"], {self.ids["A"], self.ids["A_v1"],
                                      self.ids["B"]})
        self.assertEqual(sel["versions"], 1)
        # D is a copy of B (B's own row after it adds nothing); A again
        self.assertEqual(sel["copy_lines"], [
            (CASE + "copies\\D.pdf", self.ids["B"], "identical copy"),
            (CASE + "A.pdf", self.ids["A"], "listed again")])
        self.assertEqual(sel["copies"], 2)
        self.assertEqual(sel["not_analysed"],
                         [(CASE + "E.pdf", "analysis failed")])
        self.assertEqual(sel["not_in_case"], [CASE + "F.pdf"])
        self.assertEqual(sel["case_documents"], 3)
        self.assertEqual(sel["list_name"], "group 1.txt")
        text = S.summary(sel)
        self.assertIn("2 of the case's 3 document(s)", text)
        self.assertIn("1 not in this case", text)
        pl = S.payload(sel)
        self.assertNotIn("ids", pl)
        self.assertEqual(pl["not_in_case"], 1)

    def test_utf16_list(self):
        p = self.write_list(f"{CASE}C.pdf\r\n", encoding="utf-16")
        sel = S.resolve_list(self.conn, p)
        self.assertEqual(sel["ids"], {self.ids["C"]})

    def test_scope_within_list(self):
        ids = {self.ids["A"], self.ids["A_v1"], self.ids["B"]}
        md5s = lambda rows: {r[6] for r in rows}            # noqa: E731
        whole = load_data(self.conn, "cross_document", True)
        part = load_data(self.conn, "cross_document", True,
                         analysis_ids=ids)
        self.assertEqual(len(md5s(whole)), 3)       # logo, shared, bc
        self.assertEqual(len(md5s(part)), 2)        # bc is B's alone here
        self.assertTrue({r[0] for r in part} <= ids)
        # no placements of C come along with the logo
        self.assertNotIn(self.ids["C"], {r[0] for r in part})
        allp = load_data(self.conn, "all_placements", True,
                         analysis_ids=ids)
        self.assertEqual(len(md5s(allp)), 3)        # + ver (A and A v1)
        # an empty selection graphs nothing
        self.assertEqual(load_data(self.conn, "cross_document", True,
                                   analysis_ids=[]), [])
        # and the whole case is unchanged afterwards
        self.assertEqual(load_data(self.conn, "cross_document", True),
                         whole)

    def test_findings_within_list(self):
        allf = load_findings_for_md5s(self.conn, {self.logo})
        self.assertEqual(len(allf[self.logo]), 1)           # in C
        part = load_findings_for_md5s(
            self.conn, {self.logo},
            analysis_ids={self.ids["A"], self.ids["B"]})
        self.assertEqual(part[self.logo], [])

    def test_texts(self):
        self.assertEqual(selection_text(None), "")
        t = selection_text({"list_name": "group 1.txt", "list_md5": "ab",
                            "documents": 2, "case_documents": 3,
                            "versions": 1, "not_in_case": 1,
                            "not_analysed": 0})
        self.assertIn("group 1.txt (MD5 ab): 2 of the case's 3 documents",
                      t)
        self.assertIn("1 listed path(s) are not in this case", t)
        self.assertEqual(S.file_label("Group 1 (Smith).txt"),
                         "list-Group_1__Smith")
        self.assertEqual(S.file_label("###.txt"), "list")

    def test_coverage_list(self):
        from pdf_forensics.graph.coverage import graph_coverage, counts
        p = self.write_list(f"{CASE}A.pdf\n{CASE}copies\\D.pdf\n"
                            f"{CASE}E.pdf\n{CASE}F.pdf\n")
        sel = S.resolve_list(self.conn, p)
        rows = load_data(self.conn, "cross_document", True,
                         analysis_ids=sel["ids"])
        cov = graph_coverage(self.conn, rows, S.detail(sel))
        self.assertEqual(cov["mode"], "list")
        self.assertEqual({e["id"] for e in cov["graphed"]},
                         {self.ids["A"], self.ids["B"]})
        # A's prior version shares only its own image: no node here
        self.assertEqual([e["id"] for e in cov["no_images"]],
                         [self.ids["A_v1"]])
        self.assertEqual(cov["no_images"][0]["version"], 1)
        self.assertEqual(cov["no_images"][0]["of"], "A.pdf")
        self.assertEqual([(c["name"], c["of"], c["kind"])
                          for c in cov["copies"]],
                         [("D.pdf", "B.pdf", "identical copy")])
        self.assertEqual(cov["copies"][0]["of_path"], CASE + "B.pdf")
        self.assertEqual(sorted((n["name"], n["reason"])
                                for n in cov["not_graphed"]),
                         [("E.pdf", "analysis failed"),
                          ("F.pdf", "not in this case")])
        self.assertEqual(counts(cov), {"graphed": 2, "no_images": 1,
                                       "copies": 1, "not_graphed": 2})
        g = {e["id"]: e for e in cov["graphed"]}[self.ids["B"]]
        self.assertEqual((g["images"], g["pages"]), (2, 1))
        self.assertEqual(g["path"], CASE + "B.pdf")

    def test_coverage_whole_case(self):
        from pdf_forensics.graph.coverage import graph_coverage
        rows = load_data(self.conn, "cross_document", True)
        cov = graph_coverage(self.conn, rows, None)
        self.assertEqual(cov["mode"], "case")
        self.assertEqual({e["id"] for e in cov["graphed"]},
                         {self.ids["A"], self.ids["B"], self.ids["C"]})
        self.assertEqual([e["id"] for e in cov["no_images"]],
                         [self.ids["A_v1"]])
        self.assertEqual([(c["name"], c["of"]) for c in cov["copies"]],
                         [("D.pdf", "B.pdf")])
        # A failed when submitted again, but its analysis stands
        self.assertEqual([(n["name"], n["reason"])
                          for n in cov["not_graphed"]],
                         [("E.pdf", "analysis failed")])

    @unittest.skipUnless(HAVE_NX, "networkx not installed")
    def test_generated_graph_states_the_list(self):
        from pdf_forensics.graph import visualization as V
        from pdf_forensics.graph.generate import generate_scope
        saved = V.__dict__.get("Network")
        if not REAL_PYVIS:
            sys.path.insert(0, FAKE)
        try:
            from pyvis.network import Network
            V.Network = Network
            p = self.write_list(f"{CASE}A.pdf\n{CASE}B.pdf\n")
            sel = S.resolve_list(self.conn, p)
            out = os.path.join(self.tmp.name, "g.html")
            res = generate_scope({
                "db": self.db, "scope": "cross_document",
                "group_versions": True, "out_path": out,
                "case_number": None, "analysis_ids": sorted(sel["ids"]),
                "selection": S.payload(sel),
                "selection_detail": S.detail(sel)})
            self.assertEqual(res["unique_images"], 2)
            with open(out, encoding="utf-8") as fh:
                html = fh.read()
            self.assertIn("List: group 1.txt", html)
            # the Documents pane and its report section
            self.assertIn('id="docs-panel"', html)
            self.assertIn('id="docs-btn"', html)
            self.assertIn("const COVERAGE = {", html)
            self.assertIn("coverageReportHtml()", html)
            # the layout (build 2026-12-08e): View menu, tab strip with
            # Documents, Excluded and Report, Report pane with Generate
            self.assertIn('id="view-dropdown"', html)
            for bid in ("fit-btn", "physics-btn", "exclude-all-btn",
                        "include-all-btn"):
                self.assertEqual(html.count(f'id="{bid}"'), 1, bid)
            rail = html[html.index('id="side-rail"'):]
            rail = rail[:rail.index('id="report-panel"')]
            self.assertLess(rail.index('id="docs-btn"'),
                            rail.index('id="excluded-btn"'))
            self.assertLess(rail.index('id="excluded-btn"'),
                            rail.index('id="report-btn"'))
            self.assertIn('id="report-generate"', html)
            self.assertEqual(res["coverage"], {"graphed": 2,
                                               "no_images": 1, "copies": 0,
                                               "not_graphed": 0})
            self.assertIn("2 of the case&#x27;s 3 documents", html.replace(
                "'", "&#x27;"))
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
