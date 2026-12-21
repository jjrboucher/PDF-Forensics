"""1.4.1 (build 2026-12-18e): Export a graph for sharing. The copy draws
offline (library built in), links the full-size images inside the package,
carries no path of the examiner's, and lists every file's MD5 and SHA-256.
The original is not changed. Synthetic pages; a stand-in library."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)

from pdf_forensics.graph import share                          # noqa: E402

LIB_JS = b"window.vis={DataSet:function(){},Network:function(){}};"
LIB_CSS = b".vis-network{outline:none}"


def sri(data):
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()


def page(image_files, extra=""):
    return f"""<html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/vis-network/9.1.2/dist/dist/vis-network.min.css" integrity="sha512-x" crossorigin="anonymous" referrerpolicy="no-referrer" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis-network/9.1.2/dist/vis-network.min.js" integrity="{sri(LIB_JS)}" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
</head><body>
        <link
          href="https://cdn.jsdelivr.net/npm/bootstrap@5.0.0-beta3/dist/css/bootstrap.min.css"
          rel="stylesheet"
          crossorigin="anonymous"
        />
<div id="mynetwork"></div>
<script>
    const IMAGE_FILES = {json.dumps(image_files)};
    const IMAGE_FILES_NOTE = "The full-size file was not found.";
{extra}
</script></body></html>"""


def md5f(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


class Share(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.lib = os.path.join(t, "pyvis_like", "lib", "vis-9.1.2")
        os.makedirs(self.lib)
        Path(self.lib, "vis-network.min.js").write_bytes(LIB_JS)
        Path(self.lib, "vis-network.css").write_bytes(LIB_CSS)
        case = os.path.join(t, "Case 1")
        ex = os.path.join(case, "extracted_images", "Doc A")
        os.makedirs(ex)
        graphs = os.path.join(case, "graphs")
        os.makedirs(graphs)
        self.jpg = os.path.join(ex, "p1_img1.jpg")
        Path(self.jpg).write_bytes(b"\xff\xd8jpegdata")
        self.jp2 = os.path.join(ex, "p2_img1.jp2")
        Path(self.jp2).write_bytes(b"jp2data")
        vdir = os.path.join(graphs, "g_viewing")
        os.makedirs(vdir)
        self.png = os.path.join(vdir, "b" * 32 + ".png")
        Path(self.png).write_bytes(b"\x89PNGdata")
        rel = lambda p: os.path.relpath(p, graphs).replace(os.sep, "/")
        files = {
            "a" * 32: {"ext": "jpeg", "format": "JPEG",
                       "orig_rel": rel(self.jpg),
                       "orig_abs": Path(self.jpg).as_uri(),
                       "orig_path": self.jpg, "rel": rel(self.jpg),
                       "abs": Path(self.jpg).as_uri()},
            "b" * 32: {"ext": "jpx", "format": "JPEG 2000",
                       "orig_rel": rel(self.jp2),
                       "orig_abs": Path(self.jp2).as_uri(),
                       "orig_path": self.jp2, "converted": True,
                       "rel": rel(self.png), "abs": Path(self.png).as_uri()},
            "c" * 32: {"ext": "png", "format": "PNG",
                       "orig_rel": "../extracted_images/gone.png",
                       "orig_abs": None, "orig_path": "/nowhere/gone.png",
                       "rel": "../extracted_images/gone.png", "abs": None},
        }
        self.graph = os.path.join(graphs, "g.html")
        Path(self.graph).write_text(page(files), encoding="utf-8")
        # a set of group graphs: index + two pages in a folder
        gdir = os.path.join(graphs, "set_groups")
        os.makedirs(gdir)
        rel2 = lambda p: os.path.relpath(p, gdir).replace(os.sep, "/")
        f1 = {"a" * 32: dict(files["a" * 32], orig_rel=rel2(self.jpg),
                             rel=rel2(self.jpg))}
        for n in (1, 2):
            Path(gdir, f"group-00{n}.html").write_text(page(f1),
                                                       encoding="utf-8")
        groups = [{"n": n, "file": f"set_groups/group-00{n}.html"}
                  for n in (1, 2)]
        self.index = os.path.join(graphs, "set.html")
        Path(self.index).write_text(
            "<html><body><script>const GROUPS = " + json.dumps(groups)
            + ";</script></body></html>", encoding="utf-8")
        self.view = os.path.join(t, "view.json")
        Path(self.view).write_text(json.dumps(
            {"format": "pdf-forensics-graph-view", "filters": {}}))
        self.report = os.path.join(t, "graph_report.html")
        Path(self.report).write_text("<html>report</html>")
        self.out = os.path.join(t, "out")
        os.makedirs(self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def files_of(self, html_path):
        text = Path(html_path).read_text(encoding="utf-8")
        m = re.search(r"const IMAGE_FILES = ", text)
        return json.JSONDecoder().raw_decode(text, m.end())[0], text

    def test_single_graph(self):
        before = {p: md5f(p) for p in (self.graph, self.jpg, self.png)}
        st = share.export_for_sharing(
            self.graph, self.out, extras=[self.view, self.report],
            vis_dirs=[os.path.dirname(os.path.dirname(self.lib))])
        pkg = st["package"]
        self.assertTrue(pkg.endswith("g_shared"))
        self.assertEqual((st["images"], st["conversions"],
                          st["images_missing"]), (2, 1, 1))
        self.assertTrue(st["offline"])
        self.assertTrue(st["library_matches_web"])
        self.assertEqual((st["extras"], st["views"]), (2, 1))
        files, text = self.files_of(os.path.join(pkg, "g.html"))
        # the library is built in, the web links to it gone
        self.assertNotIn("cdnjs.cloudflare.com", text)
        self.assertIn(LIB_JS.decode(), text)
        self.assertIn(LIB_CSS.decode(), text)
        self.assertIn("box-sizing:border-box", text)   # Bootstrap fallback
        # no path of the examiner's
        self.assertNotIn(self.tmp.name, text)
        self.assertNotIn("file://", text)
        # every link resolves inside the package
        self.assertEqual(set(files), {"a" * 32, "b" * 32})
        for ent in files.values():
            for k in ("rel", "orig_rel"):
                p = os.path.join(pkg, ent[k])
                self.assertTrue(os.path.isfile(p), ent[k])
            self.assertIsNone(ent["abs"])
            self.assertTrue(ent["orig_path"].endswith("(in this package)"))
        self.assertTrue(files["b" * 32]["rel"].startswith("images/viewing/"))
        self.assertTrue(os.path.isfile(os.path.join(pkg, "views",
                                                    "view.json")))
        self.assertTrue(os.path.isfile(os.path.join(pkg, "reports",
                                                    "graph_report.html")))
        # manifest: every file, with the right hashes
        man = Path(pkg, "MANIFEST.txt").read_text().splitlines()[1:]
        listed = {line.split("  ", 2)[2]: line.split("  ")[:2]
                  for line in man}
        on_disk = {os.path.relpath(os.path.join(r, f), pkg)
                   .replace(os.sep, "/") for r, _d, fs in os.walk(pkg)
                   for f in fs} - {"MANIFEST.txt"}
        self.assertEqual(set(listed), on_disk)
        for rel, (m, s) in listed.items():
            data = Path(pkg, rel).read_bytes()
            self.assertEqual(m, hashlib.md5(data).hexdigest())
            self.assertEqual(s, hashlib.sha256(data).hexdigest())
        # zip holds the package
        with zipfile.ZipFile(st["zip"]) as z:
            names = {n.split("/", 1)[1] for n in z.namelist()}
        self.assertEqual(names, on_disk | {"MANIFEST.txt"})
        self.assertIn("open without an internet connection",
                      Path(pkg, "README.txt").read_text())
        # the original is untouched
        for p, h in before.items():
            self.assertEqual(md5f(p), h)
        # a second export does not overwrite the first
        st2 = share.export_for_sharing(self.graph, self.out, make_zip=False,
                                       vis_dirs=[self.lib])
        self.assertTrue(st2["package"].endswith("g_shared_2"))

    def test_group_set_keeps_its_folders(self):
        st = share.export_for_sharing(self.index, self.out,
                                      vis_dirs=[self.lib], make_zip=False)
        pkg = st["package"]
        self.assertEqual(st["pages"], 3)
        self.assertEqual(st["images"], 1)
        for n in (1, 2):
            gp = os.path.join(pkg, "set_groups", f"group-00{n}.html")
            files, _t = self.files_of(gp)
            ent = files["a" * 32]
            self.assertTrue(ent["rel"].startswith("../images/"))
            self.assertTrue(os.path.isfile(os.path.normpath(
                os.path.join(os.path.dirname(gp), ent["rel"]))))

    def test_no_images_and_no_library(self):
        st = share.export_for_sharing(self.graph, self.out,
                                      include_images=False, make_zip=False,
                                      vis_dirs=[os.path.join(self.tmp.name,
                                                             "none")])
        if st["offline"]:
            self.skipTest("a real vis-network copy is installed here")
        files, text = self.files_of(os.path.join(st["package"], "g.html"))
        self.assertEqual(files, {})
        self.assertIn("not included when this graph was exported", text)
        self.assertIn("cdnjs.cloudflare.com", text)
        self.assertIn("need a connection to draw",
                      Path(st["package"], "README.txt").read_text())

    def test_cli(self):
        r = subprocess.run(
            [sys.executable, os.path.join(APP, "pdf_forensics.py"),
             "share-graph", self.graph, "-o", self.out, "--no-zip",
             "--add", self.view],
            capture_output=True, text=True, cwd=self.tmp.name)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("Package:", r.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "g_shared",
                                                    "views", "view.json")))


if __name__ == "__main__":
    unittest.main()
