"""Facts behind the graph's Filters pane (1.4.0, build 2026-12-09e): dates
read into UTC without guessing, values from Info and XMP. Synthetic data."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_forensics.graph.filters import (parse_pdf_date, parse_xmp_date,  # noqa
                                         document_facets)
from pdf_forensics.database import init_db                     # noqa: E402

XMP = "{http://ns.adobe.com/xap/1.0/}"


class DateTests(unittest.TestCase):
    def test_pdf_dates(self):
        cases = {
            "D:20190301150000+09'00'": ("utc", "2019-03-01T06:00:00"),
            "D:20190301233000-05'00'": ("utc", "2019-03-02T04:30:00"),
            "D:20190301150000Z": ("utc", "2019-03-01T15:00:00"),
            "D:20190301150000Z00'00'": ("utc", "2019-03-01T15:00:00"),
            "20190301150000+01'30": ("utc", "2019-03-01T13:30:00"),
            "D:20190301150000": ("no_tz", "2019-03-01T15:00:00"),
            "D:20190302": ("date_only", "2019-03-02"),
        }
        for s, (kind, v) in cases.items():
            d = parse_pdf_date(s)
            self.assertEqual((d["kind"], d.get("v")), (kind, v), s)
            self.assertEqual(d["rec"], s.strip())

    def test_never_guessed(self):
        for s, why in (("D:2019", "incomplete date"),
                       ("D:201903", "incomplete date"),
                       ("D:20190230", "no such day"),
                       ("D:20190301250000Z", "no such time"),
                       ("D:20190301150000+24'00'", "no such time zone offset"),
                       ("D:20190301150000+", "incomplete time zone offset"),
                       ("1 March 2019", "not a PDF date")):
            d = parse_pdf_date(s)
            self.assertEqual((d["kind"], d.get("why")), ("unreadable", why), s)
            self.assertNotIn("v", d)

    def test_xmp_dates(self):
        self.assertEqual(parse_xmp_date("2019-03-01T15:00:00+09:00")["v"],
                         "2019-03-01T06:00:00")
        self.assertEqual(parse_xmp_date("2019-03-01T15:00:00.25Z")["kind"],
                         "utc")
        self.assertEqual(parse_xmp_date("2019-03-01T15:00")["kind"], "no_tz")
        self.assertEqual(parse_xmp_date("2019-03-02")["kind"], "date_only")
        self.assertEqual(parse_xmp_date("2019-03")["kind"], "unreadable")
        self.assertEqual(parse_xmp_date("2019-02-29")["kind"], "unreadable")


class FacetTests(unittest.TestCase):
    def test_document_facets(self):
        tmp = tempfile.TemporaryDirectory()
        conn = init_db(os.path.join(tmp.name, "c.db"))
        a = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at) VALUES "
            "('A.pdf','C:\\\\A.pdf',1,'a',1,'t')").lastrowid
        b = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at) VALUES "
            "('B.pdf','C:\\\\B.pdf',1,'b',1,'t')").lastrowid
        rows = [(a, "info_dict", "Author", "Jane Example"),
                (a, "xmp", "{http://purl.org/dc/elements/1.1/}creator",
                 "J. Example"),
                (a, "info_dict", "Producer", "Acrobat"),
                (a, "xmp", "{http://ns.adobe.com/pdf/1.3/}Producer", "Acrobat"),
                (a, "info_dict", "Creator", "Word"),
                (a, "info_dict", "CreationDate", "D:20190301150000+09'00'"),
                (a, "xmp", XMP + "CreateDate", "2019-03-01T06:00:00Z"),
                (a, "info_dict", "ModDate", "D:20190302"),
                (a, "info_dict", "Title", "ignored"),
                (a, "catalog", "pdf_version_header", "PDF 1.4"),
                (a, "catalog", "Version", "/1.7"),
                (a, "xmp", "{http://ns.adobe.com/pdf/1.3/}PDFVersion", "1.4"),
                (b, "catalog", "pdf_version_header", "PDF 1.6"),
                (b, "catalog", "Version", "/1.3"),
                (b, "info_dict", "Author", ""),
                (b, "xmp", XMP + "ModifyDate", "garbage")]
        conn.executemany("INSERT INTO pdf_metadata (analysis_id, source, key,"
                         " value) VALUES (?,?,?,?)", rows)
        conn.commit()
        f = document_facets(conn, [a, b])
        conn.close()
        tmp.cleanup()
        self.assertEqual(f[a]["author"], ["Jane Example", "J. Example"])
        self.assertEqual(f[a]["producer"], ["Acrobat"])       # once
        self.assertEqual(f[a]["creator"], ["Word"])
        self.assertEqual([(d["src"], d["kind"], d["v"]) for d in
                          f[a]["created"]],
                         [("Info", "utc", "2019-03-01T06:00:00"),
                          ("XMP", "utc", "2019-03-01T06:00:00")])
        self.assertEqual(f[a]["modified"][0]["kind"], "date_only")
        self.assertEqual(f[b]["author"], [])                  # empty = blank
        self.assertEqual(f[b]["modified"][0]["kind"], "unreadable")
        self.assertEqual(f[b]["created"], [])
        # PDF version (build 2026-12-10f): the Catalog /Version applies
        # only when later than the header's
        self.assertEqual(f[a]["pdfver"], ["1.7"])
        self.assertEqual(f[a]["versions"], {"header": "1.4", "catalog": "1.7",
                                            "xmp": "1.4"})
        self.assertEqual(f[b]["pdfver"], ["1.6"])

    def test_version_in_effect(self):
        from pdf_forensics.graph.filters import version_in_effect as v
        self.assertEqual(v("PDF 1.4", "/1.7"), "1.7")
        self.assertEqual(v("PDF 1.7", "/1.4"), "1.7")
        self.assertEqual(v(None, "/1.5"), "1.5")
        self.assertEqual(v("PDF 2.0", None), "2.0")
        self.assertIsNone(v(None, None))
        self.assertEqual(v("PDF 1.4", "/odd"), "1.4")


if __name__ == "__main__":
    unittest.main()
