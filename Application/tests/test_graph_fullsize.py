"""Full-size images for "Open image in new tab" (build 2026-12-09g):
files found by MD5 in the extracted-images folder; formats a browser can't
show converted to PNG for viewing. Synthetic images only."""
import hashlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_forensics.database import init_db                     # noqa: E402
from pdf_forensics.graph import fullsize as fs                   # noqa: E402

try:
    from PIL import Image
except ImportError:                                             # pragma: no cover
    Image = None


def _img(fmt, mode="RGB", size=(40, 30)):
    buf = io.BytesIO()
    Image.new(mode, size, (10, 20, 30, 40)[:len(mode)] if mode != "L"
              else 128).save(buf, fmt)
    return buf.getvalue()


@unittest.skipIf(Image is None, "Pillow not installed")
class FullSizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.db = os.path.join(root, "case.db")
        conn = init_db(self.db)
        aid = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at) VALUES "
            "('A.pdf','C:\\\\A.pdf',1,'a',1,'t')").lastrowid
        self.data = {
            "png": (_img("PNG"), "png"),
            "cmyk": (_img("JPEG", "CMYK"), "jpeg"),
            "rgbjpg": (_img("JPEG"), "jpeg"),
            "tiff": (_img("TIFF"), "tiff"),
            "jb2": (b"\x97JB2 not really" * 3, "jb2"),
            "absent": (_img("PNG", size=(41, 30)), "png"),
        }
        self.md5 = {}
        for x, (k, (b, ext)) in enumerate(sorted(self.data.items()), 1):
            m = hashlib.md5(b).hexdigest()
            self.md5[k] = m
            conn.execute(
                "INSERT INTO image_data (analysis_id, xref, format_ext, "
                "byte_size, md5_hash, width_px, height_px, image_bytes) "
                "VALUES (?,?,?,?,?,40,30,?)", (aid, x, ext, len(b), m, b))
        conn.commit()
        self.conn = conn
        ex = os.path.join(root, "extracted_images")
        # names collide across documents: found by MD5, not by name
        os.makedirs(os.path.join(ex, "A"))
        os.makedirs(os.path.join(ex, "B"))
        for k, (b, ext) in self.data.items():
            if k == "absent":
                continue
            with open(os.path.join(ex, "A", f"{k}.{ext}"), "wb") as f:
                f.write(b)
        # same size as the PNG, different bytes: must not match
        b = bytearray(self.data["png"][0]); b[-5] ^= 0xFF
        with open(os.path.join(ex, "B", "001_1.png"), "wb") as f:
            f.write(bytes(b))
        self.ex = ex

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_index_and_prepare(self):
        self.assertEqual(fs.default_images_dir(self.db), self.ex)
        index, st = fs.index_folder(self.ex, fs.wanted_sizes(self.conn))
        self.assertTrue(st["folder_found"])
        self.assertEqual(set(index), {self.md5[k] for k in
                                      ("png", "cmyk", "rgbjpg", "tiff",
                                       "jb2")})
        self.assertTrue(index[self.md5["png"]].endswith(
            os.path.join("A", "png.png")))
        md5s = set(self.md5.values())
        formats = {self.md5[k]: e for k, (_, e) in self.data.items()}
        blobs = {self.md5[k]: (b, e, 40, 30)
                 for k, (b, e) in self.data.items()}
        graph = os.path.join(self.tmp.name, "graphs", "g.html")
        os.makedirs(os.path.dirname(graph))
        files, stats = fs.prepare(index, md5s, formats, blobs, graph)
        self.assertEqual((stats["images"], stats["found"], stats["converted"],
                          stats["not_converted"]), (6, 5, 2, 1))
        png = files[self.md5["png"]]
        self.assertNotIn("converted", png)
        self.assertEqual(png["rel"], "../extracted_images/A/png.png")
        self.assertTrue(png["abs"].startswith("file://"))
        self.assertNotIn("converted", files[self.md5["rgbjpg"]])
        for k in ("cmyk", "tiff"):
            e = files[self.md5[k]]
            self.assertIs(e["converted"], True)
            self.assertEqual(e["rel"], f"g_viewing/{self.md5[k]}.png")
            out = os.path.join(os.path.dirname(graph), "g_viewing",
                               self.md5[k] + ".png")
            with Image.open(out) as im:
                self.assertEqual(im.size, (40, 30))
        self.assertEqual(files[self.md5["cmyk"]]["format"], "JPEG (CMYK)")
        jb = files[self.md5["jb2"]]
        self.assertIs(jb["converted"], False)
        self.assertIn("JBIG2 could not be converted", jb["why"])
        self.assertNotIn(self.md5["absent"], files)
        self.assertIn("5 of 6 found", fs.summary_text(stats))

    def test_no_folder(self):
        index, st = fs.index_folder(os.path.join(self.tmp.name, "none"),
                                    fs.wanted_sizes(self.conn))
        self.assertEqual((index, st["folder_found"]), ({}, False))
        self.assertIn("not extracted", fs.summary_text({}, False))


if __name__ == "__main__":
    unittest.main()
