"""Build 2026-12-21h: a Share button in the graph opens the steps to send
it (save the view; Export a graph for sharing in the application; add the
view; the recipient loads it), and the group badge and the index link in
the Documents pane open the index in a new tab, so the graph keeps its
filters, exclusions and report images (user report: they were lost
without warning). Checked in headless Chrome on a synthetic group graph:
the badge opened the index in a new tab and the graph tab stayed; Share
listed this graph's file and folder and the set's index page; Save view
now downloaded the view file named in step 1; Escape closed the steps."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pdf_forensics.graph import share_ui                          # noqa: E402

G = os.path.join(os.path.dirname(HERE), "pdf_forensics", "graph")


def src(name):
    return open(os.path.join(G, name), encoding="utf-8").read()


class ShareSteps(unittest.TestCase):
    def test_button_before_view_menu(self):
        tb = '<div id="toolbar"><div id="view-menu">x</div></div>'
        css, out, js = share_ui.inject(tb)
        self.assertLess(out.index('id="share-btn"'),
                        out.index('id="view-menu"'))
        self.assertIn('id="share-modal"', out)
        self.assertIn("#share-modal.open", css)

    def test_steps_name_the_app_and_the_view(self):
        js = share_ui.JS
        for s in ("Export a graph for sharing&hellip;", "Save view now",
                  "Load view&hellip;", "Copy the full-size images",
                  "zip of the package", "window.viewFileName",
                  'getElementById("save-view-btn")', 'getElementById("group-badge")'):
            self.assertIn(s, js)

    def test_copy_path_buttons(self):
        """Build 2026-12-21i: buttons copy this graph's full path and, for a
        group graph, the set's index page, to paste into the export
        window. Checked in headless Chrome: each copied the full path;
        C:/ paths come out as C:\\... with backslashes."""
        js = share_ui.JS
        for s in ("Copy this graph's path", "Copy the set's path",
                  "sh-copy-path", "data-path", "function copyText(",
                  "x.folder + x.sep + x.file"):
            self.assertIn(s, js)

    def test_export_window_takes_pasted_path(self):
        app = open(os.path.join(os.path.dirname(HERE), "pdf_forensics", "gui",
                                "app.py"), encoding="utf-8").read()
        self.assertIn("paste the path copied from Share", app)
        self.assertIn(""".strip().strip('"').strip("'"))""", app)

    def test_view_file_name_shared(self):
        v = src("views_ui.py")
        self.assertIn("window.viewFileName = viewFileName;", v)
        self.assertIn("const name = viewFileName(st.saved_at.slice(0, 10));", v)

    def test_injected(self):
        self.assertIn("_sh_ui.inject(toolbar_html)", src("visualization.py"))


class IndexInNewTab(unittest.TestCase):
    def test_group_badge(self):
        v = src("visualization.py")
        self.assertRegex(v, r'id="group-badge" \'\s*\'target="_blank" '
                            r'rel="noopener" href="')

    def test_documents_pane_link(self):
        c = src("coverage_ui.py")
        link = re.search(r'<a href="\$\{covEsc\(g\.index[^>]*>', c).group(0)
        self.assertIn('target="_blank"', link)


if __name__ == "__main__":
    unittest.main()
