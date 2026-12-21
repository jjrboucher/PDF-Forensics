"""v1.4.1: each flagged timestamp records which check flagged it, how far
apart the two dates compared are, and whether a missing timezone could
explain it; the Timeline Analysis report shows them. Synthetic PDFs only."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests.synthetic import simple_pdf, append_info_update     # noqa: E402
from pdf_forensics.analysis.timeline import (                  # noqa: E402
    build_timeline, timeline_rows, CHECKS)


def _timeline(data, exif=None):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.pdf")
        with open(p, "wb") as fh:
            fh.write(data)
        return build_timeline(p, exif=exif)


def _flagged(tl):
    return [r for r in timeline_rows(tl) if r[9] == "FLAGGED"]


class CheckColumns(unittest.TestCase):
    def test_explicit_timezones_far_apart(self):
        tl = _timeline(simple_pdf(info={"CreationDate": "D:20250601120000Z",
                                        "ModDate": "D:20250101120000Z"}))
        rows = _flagged(tl)
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(len(r), 14)
            self.assertIn("created_after_modified", r[11])
            self.assertAlmostEqual(r[12], 151 * 24, places=2)
            self.assertEqual(r[13], 0)            # a timezone can't explain

    def test_no_timezone_within_14_hours(self):
        tl = _timeline(simple_pdf(info={"CreationDate": "D:20250601120000",
                                        "ModDate": "D:20250601050000"}))
        rows = _flagged(tl)
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(r[11], "created_after_modified")
            self.assertAlmostEqual(r[12], 7.0)
            self.assertEqual(r[13], 1)            # may be a local offset

    def test_photo_after_document(self):
        data = simple_pdf(info={"CreationDate": "D:20250601120000Z",
                                "ModDate": "D:20250601130000Z"})
        later = datetime(2025, 6, 3, 9, 0, 0, tzinfo=timezone.utc)
        tl = _timeline(data, exif=[("Im1 (page 1)", "DateTimeOriginal",
                                    "2025:06:03 09:00:00", later, False)])
        rows = [r for r in _flagged(tl) if r[2] == "photo EXIF"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][11], "photo_after_document")
        self.assertAlmostEqual(rows[0][12], 44.0)
        self.assertEqual(rows[0][13], 0)          # 44 h: more than 14
        self.assertEqual(CHECKS["photo_after_document"],
                         "Photo taken after last modification")

    def test_single_date_check_has_no_gap(self):
        tl = _timeline(simple_pdf(info={"CreationDate": "D:19900101120000Z",
                                        "ModDate": "D:19900101120000Z"}))
        rows = [r for r in _flagged(tl) if "before_pdf_existed" in r[11]]
        self.assertTrue(rows)
        self.assertIsNone(rows[0][12])
        self.assertIsNone(rows[0][13])

    def test_stored_and_reported(self):
        from pdf_forensics.database import init_db, save_timeline
        from pdf_forensics.reports.queries import _query_timeline
        tl = _timeline(simple_pdf(info={"CreationDate": "D:20250601120000",
                                        "ModDate": "D:20250601050000"}))
        with tempfile.TemporaryDirectory() as tmp:
            conn = init_db(os.path.join(tmp, "c.db"))
            aid = conn.execute(
                "INSERT INTO analyses (pdf_filename, pdf_path, "
                "pdf_size_bytes, pdf_md5, total_pages, analyzed_at) VALUES "
                "('T.pdf','C:\\\\T.pdf',1,'t',1,'x')").lastrowid
            save_timeline(conn, aid, timeline_rows(tl))
            # an analysis from before v1.4.1: the old 11 columns only
            old = conn.execute(
                "INSERT INTO analyses (pdf_filename, pdf_path, "
                "pdf_size_bytes, pdf_md5, total_pages, analyzed_at) VALUES "
                "('O.pdf','C:\\\\O.pdf',1,'o',1,'x')").lastrowid
            save_timeline(conn, old, [r[:11] for r in timeline_rows(tl)])
            conn.commit()
            cols, data = _query_timeline(conn)
            conn.close()
        labels = [c["label"] for c in cols]
        for lab in ("Check", "Gap (hours)", "Time zone could explain"):
            self.assertIn(lab, labels)
        new = [d for d in data if d["Filename"] == "T.pdf"
               and d["Status"] == "FLAGGED"]
        self.assertTrue(new)
        self.assertEqual(new[0]["Check"], "Modified before created")
        self.assertEqual(new[0]["Gap"], 7.0)
        self.assertTrue(new[0]["Offset"].startswith("Yes"))
        olds = [d for d in data if d["Filename"] == "O.pdf"
                and d["Status"] == "FLAGGED"]
        self.assertTrue(olds[0]["Check"].startswith("not recorded"))


class PhotoChecks(unittest.TestCase):
    """1.4.1 build 2026-12-18c: a photo after the last modification is
    flagged and scored; one after the creation but not after the last
    modification is flagged for review only. Messages name the dates."""

    def _tl(self, when, tz=False):
        data = simple_pdf(info={"CreationDate": "D:20250110090000Z",
                                "ModDate": "D:20250601120000Z"})
        return _timeline(data, exif=[("Im1 (page 1)", "DateTimeOriginal",
                                      when.strftime("%Y:%m:%d %H:%M:%S"),
                                      when, tz)])

    def test_after_last_modification(self):
        from pdf_forensics.analysis.timeline import timeline_findings
        tl = self._tl(datetime(2025, 6, 3, 12, 0, tzinfo=timezone.utc))
        rows = [r for r in _flagged(tl) if r[2] == "photo EXIF"]
        self.assertEqual(rows[0][11], "photo_after_document")
        msg = rows[0][10]
        self.assertIn("last recorded modification, Info dictionary ModDate",
                      msg)
        self.assertIn("48.0 hours (2.0 days) later", msg)
        self.assertIn("also", msg)                 # and after creation
        self.assertEqual(len(timeline_findings(tl)), 1)

    def test_between_creation_and_modification(self):
        from pdf_forensics.analysis.timeline import (timeline_findings,
                                                     REVIEW_CHECKS)
        tl = self._tl(datetime(2025, 3, 15, 12, 0, tzinfo=timezone.utc))
        rows = [r for r in _flagged(tl) if r[2] == "photo EXIF"]
        self.assertEqual(rows[0][11], "photo_after_creation")
        self.assertIn("photo_after_creation", REVIEW_CHECKS)
        msg = rows[0][10]
        self.assertIn("creation date, Info dictionary CreationDate", msg)
        self.assertIn("earlier than the document's last recorded "
                      "modification", msg)
        self.assertEqual(tl["issues"][0]["review"], True)
        self.assertEqual(timeline_findings(tl), [])     # not scored
        self.assertEqual(CHECKS["photo_after_creation"],
                         "Photo taken after creation, before last "
                         "modification")

    def test_before_creation_not_flagged(self):
        tl = self._tl(datetime(2024, 12, 1, 12, 0, tzinfo=timezone.utc))
        self.assertFalse([r for r in _flagged(tl) if r[2] == "photo EXIF"])

    def test_report_verdict(self):
        from pdf_forensics.database import init_db, save_timeline
        from pdf_forensics.reports.queries import _query_timeline
        with tempfile.TemporaryDirectory() as tmp:
            conn = init_db(os.path.join(tmp, "c.db"))
            for name, when in (("R.pdf", datetime(2025, 3, 15, 12, 0,
                                                  tzinfo=timezone.utc)),
                               ("S.pdf", datetime(2025, 6, 3, 12, 0,
                                                  tzinfo=timezone.utc))):
                aid = conn.execute(
                    "INSERT INTO analyses (pdf_filename, pdf_path, "
                    "pdf_size_bytes, pdf_md5, total_pages, analyzed_at) "
                    "VALUES (?,?,1,?,1,'x')",
                    (name, "C:\\" + name, name[0])).lastrowid
                save_timeline(conn, aid, timeline_rows(self._tl(when)))
            conn.commit()
            _cols, data = _query_timeline(conn)
            conn.close()
        summ = {d["Filename"]: d for d in data if d["Source"] == "SUMMARY"}
        self.assertEqual(summ["R.pdf"]["Status"], "CONSISTENT")
        self.assertIn("flagged for review only", summ["R.pdf"]["Issue"])
        self.assertEqual(summ["S.pdf"]["Status"], "INCONSISTENT")


if __name__ == "__main__":
    unittest.main()
