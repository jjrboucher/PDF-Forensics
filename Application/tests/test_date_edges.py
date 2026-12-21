"""Dates at or past the ends of the calendar (1.4.1, build 2026-12-21).
A triage of a 12,000-file case stopped writing its workbook on a document
dated in year 0 ("year must be in 1..9999, not 0"). Such dates, and dates
a time zone would carry past year 1 or 9999, are now unreadable, never an
error; Excel's lower limit (1900) is respected in the workbooks."""
import os
import sys
import types
import unittest
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pdf_forensics.graph.filters import parse_pdf_date, parse_xmp_date  # noqa
from pdf_forensics.analysis.timeline import _parse, _exif_with_offset  # noqa

EDGES = ["D:00000101000000Z", "D:00000101000000", "D:00001231",
         "D:99991231235959-05'00'", "D:00010101000000+05'00'"]


class Parsers(unittest.TestCase):
    def test_pdf_dates(self):
        for raw in EDGES:
            d = parse_pdf_date(raw)
            self.assertEqual(d["kind"], "unreadable", raw)
        self.assertEqual(parse_pdf_date("D:00000101000000Z")["why"],
                         "no such year")
        # still read: the first and last representable instants
        self.assertEqual(parse_pdf_date("D:00010101000000Z")["v"],
                         "0001-01-01T00:00:00")
        self.assertEqual(parse_pdf_date("D:09990101120000Z")["v"],
                         "0999-01-01T12:00:00")     # four-digit year

    def test_xmp_dates(self):
        for raw in ("0000-01-01T00:00:00Z", "0001-01-01T00:00:00+05:00",
                    "9999-12-31T23:59:59-05:00"):
            self.assertEqual(parse_xmp_date(raw)["kind"], "unreadable", raw)

    def test_timeline_parser(self):
        for raw in EDGES + ["9999-12-31T23:59:59-05:00"]:
            self.assertEqual(_parse(raw), (None, False), raw)
        self.assertIsNone(_exif_with_offset("0001:01:01 00:00:00",
                                            "+05:00")[0])


class TriageDates(unittest.TestCase):
    def test_utc_dates(self):
        stubbed = False
        try:
            import pymupdf  # noqa: F401
        except ImportError:
            sys.modules["pymupdf"] = types.ModuleType("pymupdf")
            stubbed = True
        try:
            from pdf_forensics.analysis.triage import _utc_dates
            c, m, tz = _utc_dates({"created": "D:00000101000000Z",
                                   "modified": "D:20240105101500+02'00'"})
            self.assertIsNone(c)
            self.assertEqual(m, datetime(2024, 1, 5, 8, 15))
            self.assertEqual(tz, "mixed")
            c, m, tz = _utc_dates({"created": "D:16010101000000Z",
                                   "modified": "D:16010101000000Z"})
            self.assertEqual((c, m), (None, None))
            self.assertEqual(tz, "before 1900 (Excel cannot show it)")
        finally:
            if stubbed:
                sys.modules.pop("pymupdf", None)
                sys.modules.pop("pdf_forensics.analysis.triage", None)


if __name__ == "__main__":
    unittest.main()
