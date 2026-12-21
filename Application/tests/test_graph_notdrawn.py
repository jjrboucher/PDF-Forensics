"""1.4.1 (build 2026-12-18): a document listed but not drawn says why, in
the page (no browser alert); the Excluded pane lists documents not drawn
because all their images are excluded; Copy details holds counts, IDs and
the last actions only. Synthetic case; pyvis stand-in where missing."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests.test_graph_versions import make                     # noqa: E402


class NotDrawnPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import networkx  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("networkx not installed")
        from pdf_forensics.graph import visualization as Vz
        from pdf_forensics.graph.generate import generate_scope
        try:
            import pyvis.network  # noqa: F401
            real = True
        except ImportError:
            real = False
        cls._saved = Vz.__dict__.get("Network")
        if not real:
            sys.path.insert(0, os.path.join(HERE, "fake_pyvis"))
        from pyvis.network import Network
        Vz.Network = Network
        cls.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(cls.tmp.name, "c.db")
        conn, _ids = make(db)
        conn.close()
        out = os.path.join(cls.tmp.name, "g.html")
        generate_scope({"db": db, "scope": "all_placements",
                        "group_versions": True, "out_path": out,
                        "case_number": None})
        with open(out, encoding="utf-8") as fh:
            cls.html = fh.read()

    @classmethod
    def tearDownClass(cls):
        from pdf_forensics.graph import visualization as Vz
        if cls._saved is not None:
            Vz.Network = cls._saved
        cls.tmp.cleanup()

    def test_message_replaces_alert(self):
        h = self.html
        self.assertIn('id="nd-modal"', h)
        self.assertIn("window.ndOpen = open", h)
        self.assertIn("window.covFocus = e => open(e.id)", h)
        self.assertNotIn("This document is excluded from the view. ", h)
        for kind in ("Not drawn: all its images are excluded",
                     "Not drawn, with no record of why",
                     "Hidden by the filters"):
            self.assertIn(kind, h)

    def test_excluded_pane_and_report(self):
        h = self.html
        self.assertIn("excluded themselves</div>", h)
        self.assertIn("ndCopyDetails", h)
        self.assertIn("drawn because all their images are excluded", h)
        self.assertNotIn("{{", re.search(
            r"documents not drawn without being excluded.*?\}\n", h,
            re.S).group(0))

    def test_details_hold_no_names(self):
        js = re.search(r"function details\(\) \{.*?\n      \}\n", self.html,
                       re.S).group(0)
        for bad in ("pdf_filename", ".path", "case_number", "info_pairs"):
            self.assertNotIn(bad, js)

    def test_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        from pdf_forensics.graph import notdrawn_ui
        body = re.search(r"<script>(.*)</script>", notdrawn_ui.JS,
                         re.S).group(1)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                         encoding="utf-8") as fh:
            fh.write(body)
            path = fh.name
        try:
            r = subprocess.run([node, "--check", path], capture_output=True,
                               text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
