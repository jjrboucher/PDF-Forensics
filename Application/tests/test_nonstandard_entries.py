"""Non-standard entries (1.4.2). A key added to the Catalog with three
lines of PyMuPDF (doc.xref_set_key(catalog, "Secretive",
get_pdf_str("CYBER SECURITY")); doc.save(...)) was recorded nowhere: only
six Catalog keys were read. Keys that ISO 32000-2 does not define in the
Catalog, the trailer or a page are now recorded as metadata (source
'nonstandard'), reported as a NONSTANDARD_ENTRY review flag (no risk
weight) and shown in the triage workbook. Synthetic PDFs only."""
import io
import os
import re
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import pikepdf                                                     # noqa: E402

from pdf_forensics.analysis import metadata as M                  # noqa: E402
from pdf_forensics.analysis.doc_checks import (                   # noqa: E402
    check_nonstandard_entries)
from pdf_forensics.analysis.risk import DOC_RISK_WEIGHTS           # noqa: E402
from pdf_forensics.database import FINDING_TYPE_DEFS as FINDING_TYPES  # noqa: E402


class _MU:
    """Stand-in for the PyMuPDF document (PyMuPDF is not needed here)."""
    metadata = {"format": "PDF 1.4"}
    is_encrypted = False
    needs_pass = False


def _pdf(pages=1, catalog=None, trailer=None, page_keys=None):
    pdf = pikepdf.new()
    for _ in range(pages):
        pdf.add_blank_page()
    pdf.docinfo["/Producer"] = "Synthetic"
    for k, v in (catalog or {}).items():
        pdf.Root[k] = v
    for k, v in (trailer or {}).items():
        pdf.trailer[k] = v
    for n, items in (page_keys or {}).items():
        for k, v in items.items():
            pdf.pages[n].obj[k] = v
    buf = io.BytesIO()
    pdf.save(buf, object_stream_mode=pikepdf.ObjectStreamMode.disable)
    return buf.getvalue()


def _incremental_catalog_key(data, key, value):
    """Append an incremental update that rewrites the Catalog with one more
    key, as doc.saveIncr() would: the original bytes stay as they are."""
    with pikepdf.open(io.BytesIO(data)) as p:
        num = p.Root.objgen[0]
        body = ["/" + str(k).lstrip("/") + " " + p.Root[k].unparse().decode()
                for k in p.Root.keys()]
        size = int(p.trailer.Size)
    prev = int(re.findall(rb"startxref\s+(\d+)", data)[-1])
    out = bytearray(data)
    if not out.endswith(b"\n"):
        out += b"\n"
    off = len(out)
    out += (f"{num} 0 obj\n<< " + " ".join(body)
            + f" /{key} ({value}) >>\nendobj\n").encode()
    xref = len(out)
    out += (f"xref\n{num} 1\n{off:010d} 00000 n \ntrailer\n"
            f"<< /Size {size} /Root {num} 0 R /Prev {prev} >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


def _rows(data):
    with pikepdf.open(io.BytesIO(data)) as p:
        return [(s, k, v) for s, k, v in M.extract_pdf_metadata(p, _MU())
                if s == "nonstandard"]


def _finding(data, with_path=True):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "f.pdf")
        with open(path, "wb") as fh:
            fh.write(data)
        with pikepdf.open(path) as p:
            return check_nonstandard_entries(p, path if with_path else None)


class NonStandard(unittest.TestCase):
    def test_clean_file_reports_nothing(self):
        data = _pdf(pages=2, catalog={"/PageMode": pikepdf.Name.UseOutlines,
                                      "/Lang": pikepdf.String("en-CA")})
        self.assertEqual(_rows(data), [])
        self.assertEqual(_finding(data), [])

    def test_catalog_key_as_in_the_script(self):
        data = _pdf(catalog={"/Secretive": pikepdf.String("CYBER SECURITY")})
        rows = _rows(data)
        self.assertEqual(len(rows), 1)
        src, key, val = rows[0]
        self.assertEqual(key, "Catalog")
        self.assertIn("/Secretive = (CYBER SECURITY)", val)
        self.assertIn("not defined in ISO 32000-2", val)
        f = _finding(data)
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["type"], "NONSTANDARD_ENTRY")
        self.assertIn("Catalog /Secretive = (CYBER SECURITY)", f[0]["detail"])
        self.assertIn("1 not marked as an extension", f[0]["detail"])
        self.assertIn("not counted in the risk score", f[0]["detail"])

    def test_trailer_and_pages(self):
        data = _pdf(pages=4,
                    trailer={"/Note": pikepdf.String("hidden")},
                    page_keys={0: {"/Tag": pikepdf.Name.X},
                               1: {"/Tag": pikepdf.Name.X},
                               2: {"/Tag": pikepdf.Name.X}})
        by = {k: v for _, k, v in _rows(data)}
        self.assertIn("/Note = (hidden)", by["Trailer"])
        self.assertIn("/Tag on page(s) 1\u20133 = /X", by["Pages"])

    def test_extension_classes(self):
        data = _pdf(catalog={"/ADBE_Thing": pikepdf.Integer(1),
                             "/XXPrivate": pikepdf.Dictionary(A=1, B=2)})
        val = _rows(data)[0][2]
        self.assertIn("/ADBE_Thing = 1 [a developer extension", val)
        self.assertIn("/XXPrivate = dictionary (/A, /B) [private data", val)
        f = _finding(data)[0]["detail"]
        self.assertNotIn("not marked as an extension)", f)
        self.assertEqual(M._name_class("Secretive"), "undefined")
        self.assertEqual(M._name_class("pdfa_NewFeature"), "developer")
        self.assertEqual(M._name_class("PTEX.Fullbanner"), "undefined")

    def test_added_by_an_incremental_update(self):
        base = _pdf()
        data = _incremental_catalog_key(base, "Secretive", "CYBER SECURITY")
        self.assertEqual(data.count(b"%%EOF"), 2)
        f = _finding(data)[0]["detail"]
        self.assertIn("Catalog /Secretive = (CYBER SECURITY)", f)
        self.assertIn("ADDED BY THE LAST INCREMENTAL UPDATE", f)
        # a key present from the start says which revision held it
        base2 = _pdf(catalog={"/Old": pikepdf.String("x")})
        data2 = _incremental_catalog_key(base2, "Secretive", "y")
        f2 = _finding(data2)[0]["detail"]
        self.assertRegex(f2, r"Catalog /Old = \(x\) .*already in revision 1")
        self.assertIn("/Secretive = (y) [not defined in ISO 32000-2 and not "
                      "marked as an extension] (ADDED BY THE LAST", f2)
        # prior versions are not traced (no path given)
        self.assertNotIn("ADDED BY", _finding(data, with_path=False)[0]
                         ["detail"])

    def test_long_and_odd_values_are_safe(self):
        data = _pdf(catalog={"/Big": pikepdf.String("A" * 1000),
                             "/Bin": pikepdf.String(b"\x00\x01\xff")})
        val = _rows(data)[0][2]
        self.assertIn("\u2026", val)
        self.assertLess(len(val), 1000)

    def test_registered_without_weight(self):
        self.assertIn("NONSTANDARD_ENTRY", FINDING_TYPES)
        self.assertEqual(FINDING_TYPES["NONSTANDARD_ENTRY"][1], "INFO")
        self.assertNotIn("NONSTANDARD_ENTRY", DOC_RISK_WEIGHTS)

    def test_reports_and_triage_wiring(self):
        root = os.path.dirname(HERE)
        q = open(os.path.join(root, "pdf_forensics", "reports",
                              "queries.py"), encoding="utf-8").read()
        self.assertIn("AND ft.code = 'NONSTANDARD_ENTRY')     AS "
                      "\"Non-standard Entries\"", q)
        e = open(os.path.join(root, "pdf_forensics", "analysis",
                              "engine.py"), encoding="utf-8").read()
        self.assertIn("check_nonstandard_entries(", e)

    def test_triage_row_and_metadata(self):
        stubbed = "pymupdf" not in sys.modules
        if stubbed:
            try:
                import pymupdf  # noqa: F401
                stubbed = False
            except ImportError:
                sys.modules["pymupdf"] = types.ModuleType("pymupdf")
        try:
            import pdf_forensics.analysis.triage as T
            data = _pdf(catalog={"/Secretive":
                                 pikepdf.String("CYBER SECURITY")})
            r = T.triage_pdf_bytes(data, "x.pdf", "/tmp/x.pdf")
            self.assertEqual(r["nonstandard"], "1: Catalog /Secretive")
            self.assertIn("/Secretive = (CYBER SECURITY)",
                          r["metadata"]["nonstandard:Catalog"])
            clean = T.triage_pdf_bytes(_pdf(), "y.pdf", "/tmp/y.pdf")
            self.assertEqual(clean["nonstandard"], "")
        finally:
            if stubbed:
                sys.modules.pop("pymupdf", None)
                sys.modules.pop("pdf_forensics.analysis.triage", None)


if __name__ == "__main__":
    unittest.main()
