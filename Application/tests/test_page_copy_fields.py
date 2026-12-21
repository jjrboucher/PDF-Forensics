"""One-page copies of pages with form fields (1.4.0, build 2026-12-08b).
pikepdf 10.18 warns on the console (PageCopyWarning) when a copied page's
widgets are not reachable from the copy's /AcroForm. The copy now lists the
page's fields, and any pikepdf warning on saving goes to the library-message
buffer (and so the session log), never the console. Synthetic files only."""
import io
import os
import sys
import tempfile
import unittest
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pikepdf                                          # noqa: E402
from pdf_forensics import _mupdf as _mu                 # noqa: E402
from pdf_forensics.reports import reveal                # noqa: E402


def make_form(path, with_acroform=True, kids=False):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(200, 200))
    pdf.add_blank_page(page_size=(200, 200))
    p0 = pdf.pages[0]
    w1 = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Widget,
        Rect=[10, 10, 100, 30], P=p0.obj))
    w2 = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Widget,
        Rect=[10, 40, 100, 60], P=p0.obj))
    if kids:            # one field with two widgets on the page
        field = pdf.make_indirect(pikepdf.Dictionary(
            FT=pikepdf.Name.Tx, T=pikepdf.String("name"),
            Kids=pikepdf.Array([w1, w2])))
        w1.Parent = field
        w2.Parent = field
        roots = [field]
    else:
        for i, w in enumerate((w1, w2)):
            w.FT = pikepdf.Name.Tx
            w.T = pikepdf.String(f"f{i}")
        roots = [w1, w2]
    p0.obj.Annots = pikepdf.Array([w1, w2])
    if with_acroform:
        pdf.Root.AcroForm = pikepdf.Dictionary(
            Fields=pikepdf.Array(roots), NeedAppearances=True)
    with warnings.catch_warnings():     # the synthetic source itself
        warnings.simplefilter("ignore")
        pdf.save(path)


class PageCopyFieldsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        del _mu._PK_BUF[:]

    def tearDown(self):
        self.tmp.cleanup()
        del _mu._PK_BUF[:]

    def copy(self, **kw):
        path = os.path.join(self.tmp.name, "f.pdf")
        make_form(path, **kw)
        src = pikepdf.open(path)
        try:
            with warnings.catch_warnings(record=True) as ws:
                warnings.simplefilter("always")
                data = reveal._single_page_bytes_from(src, 0)
        finally:
            src.close()
        return data, ws

    def test_fields_listed_no_warning(self):
        data, ws = self.copy()
        self.assertEqual(ws, [])
        out = pikepdf.open(io.BytesIO(data))
        self.assertEqual(len(out.pages), 1)
        self.assertEqual(sorted(str(f.T) for f in out.Root.AcroForm.Fields),
                         ["f0", "f1"])
        self.assertTrue(bool(out.Root.AcroForm.NeedAppearances))

    def test_field_with_two_widgets_listed_once(self):
        data, ws = self.copy(kids=True)
        self.assertEqual(ws, [])
        out = pikepdf.open(io.BytesIO(data))
        self.assertEqual([str(f.T) for f in out.Root.AcroForm.Fields],
                         ["name"])

    def test_source_without_acroform_goes_to_log_buffer(self):
        data, ws = self.copy(with_acroform=False)
        self.assertEqual(ws, [])          # nothing reaches the console
        out = pikepdf.open(io.BytesIO(data))
        self.assertNotIn("/AcroForm", out.Root)   # not invented
        if _mu._PK_BUF:                   # pikepdf versions that warn
            self.assertTrue(any("Warning" in str(m) for m in _mu._PK_BUF))


if __name__ == "__main__":
    unittest.main()
