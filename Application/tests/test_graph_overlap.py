"""1.4.1 (build 2026-12-21b): nodes are not left hidden behind one another.
After each layout settles, overlapping dots are moved apart (completely up
to 1,000 visible nodes, fanned above that), and each pile that remains
carries a "+N" badge. Static checks; the behaviour was checked in headless
Chrome with a stand-in graph library."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pdf_forensics.graph import overlap_ui                     # noqa: E402


class Overlap(unittest.TestCase):
    def test_limit_and_script(self):
        self.assertEqual(overlap_ui.FULL_LIMIT, 1000)
        js = overlap_ui.inject()
        self.assertIn("const FULL_LIMIT = 1000;", js)
        self.assertNotIn("__FULL_LIMIT__", js)
        for needle in ("network.setOptions = function", '"dragEnd"',
                       '"afterDrawing"', "pile(s) hiding", "ovSeparate"):
            self.assertIn(needle, js)

    def test_in_the_page(self):
        from pdf_forensics.graph import visualization
        src = open(visualization.__file__, encoding="utf-8").read()
        self.assertIn("_ov_ui.inject()", src)

    def test_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        body = re.search(r"<script>(.*)</script>", overlap_ui.inject(),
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
