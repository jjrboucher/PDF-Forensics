"""v1.4.1: the Timeline Analysis, Document Risk Overview and triage
workbooks carry an Excel table with Review and Examiner notes, a print
layout, and the sheets Triage views, How to filter and Glossary; the data
sheet stays first with its stamp, so the case index still reads it.
Synthetic data only."""
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from openpyxl import load_workbook                              # noqa: E402

from tests.synthetic import simple_pdf                          # noqa: E402
from pdf_forensics.analysis.timeline import (                   # noqa: E402
    build_timeline, timeline_rows)
from pdf_forensics.reports.xlsx_help import REVIEW_VALUES       # noqa: E402

EXTRA = ["Triage views", "How to filter", "Glossary"]


def _case_db(tmp):
    """A case database with two synthetic documents and their timelines."""
    from pdf_forensics.database import init_db, save_timeline
    conn = init_db(os.path.join(tmp, "case.db"))
    for name, info in (
            ("A.pdf", {"CreationDate": "D:20250601120000",
                       "ModDate": "D:20250601050000"}),
            ("B.pdf", {"CreationDate": "D:20250101120000Z",
                       "ModDate": "D:20250201120000Z"})):
        p = os.path.join(tmp, name)
        with open(p, "wb") as fh:
            fh.write(simple_pdf(info=info))
        aid = conn.execute(
            "INSERT INTO analyses (pdf_filename, pdf_path, pdf_size_bytes, "
            "pdf_md5, total_pages, analyzed_at) VALUES (?,?,?,?,?,?)",
            (name, p, 1, name[0] * 32, 1, "2026-12-18 10:00:00")).lastrowid
        save_timeline(conn, aid, timeline_rows(build_timeline(p)))
    conn.commit()
    conn.close()
    return os.path.join(tmp, "case.db")


def _headers(ws, row):
    return [c.value for c in ws[row]]


def _review_ok(test, ws, header_row, n_rows):
    hd = _headers(ws, header_row)
    test.assertIn("Review", hd)
    test.assertIn("Examiner notes", hd)
    col = hd.index("Review") + 1
    for r in range(header_row + 1, header_row + 1 + n_rows):
        test.assertEqual(ws.cell(row=r, column=col).value, "Not reviewed")
    dvs = ws.data_validations.dataValidation
    test.assertTrue(dvs)
    test.assertIn(",".join(REVIEW_VALUES), dvs[0].formula1)
    test.assertEqual(ws.page_setup.orientation, "landscape")
    test.assertTrue(ws.print_title_rows)


class TimelineWorkbook(unittest.TestCase):
    def test_sheets_table_and_review(self):
        from pdf_forensics.reports.timeline_xlsx import generate_timeline_xlsx
        from pdf_forensics.reports.case_index import _xlsx_db_and_build
        with tempfile.TemporaryDirectory() as tmp:
            db = _case_db(tmp)
            out = os.path.join(tmp, "timeline.xlsx")
            generate_timeline_xlsx(db, out)
            self.assertEqual(_xlsx_db_and_build(out)[0], "case.db")
            wb = load_workbook(out)
            self.assertEqual(wb.active.title, wb.sheetnames[0])
            for s in EXTRA:
                self.assertIn(s, wb.sheetnames)
            ws = wb.active
            self.assertIn("Timeline", ws.tables)
            ref = ws.tables["Timeline"].ref
            header_row = int(ref.split(":")[0][1:])
            hd = _headers(ws, header_row)
            for h in ("Row type", "Check", "Gap (hours)",
                      "Time zone could explain"):
                self.assertIn(h, hd)
            n = int(ref.split(":")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) \
                - header_row
            _review_ok(self, ws, header_row, n)
            rows = list(ws.iter_rows(min_row=header_row + 1,
                                     max_row=header_row + n,
                                     values_only=True))
            types_ = {r[hd.index("Row type")] for r in rows}
            self.assertEqual(types_, {"Summary", "Timestamp"})
            flagged = [r for r in rows if r[hd.index("Check")]]
            self.assertTrue(any(r[hd.index("Check")] ==
                                "Modified before created" for r in flagged))
            gloss = [r[0] for r in wb["Glossary"].iter_rows(values_only=True)]
            self.assertIn("Photo taken after last modification", gloss)
            self.assertIn("Photo taken after creation, before last modification", gloss)
            wb.close()


class RiskOverviewWorkbook(unittest.TestCase):
    def test_signal_rule(self):
        from pdf_forensics.reports.risk_overview import has_signal
        self.assertFalse(has_signal("EOF Markers", 1))
        self.assertTrue(has_signal("EOF Markers", 2))
        self.assertTrue(has_signal("Metadata", 1))
        self.assertFalse(has_signal("Metadata", None))

    def test_sheets_table_and_review(self):
        from pdf_forensics.reports.risk_overview import (
            generate_risk_overview_xlsx)
        from pdf_forensics.reports.case_index import _xlsx_db_and_build
        with tempfile.TemporaryDirectory() as tmp:
            db = _case_db(tmp)
            out = os.path.join(tmp, "risk.xlsx")
            generate_risk_overview_xlsx(db, out)
            self.assertEqual(_xlsx_db_and_build(out)[0], "case.db")
            wb = load_workbook(out)
            self.assertEqual(wb.sheetnames[0], "document-risk")
            self.assertEqual(wb.active.title, "document-risk")
            for s in EXTRA:
                self.assertIn(s, wb.sheetnames)
            ws = wb.active
            self.assertIn("DocumentRisk", ws.tables)
            self.assertTrue(ws.tables["DocumentRisk"].ref.startswith("A4:"))
            hd = _headers(ws, 4)
            self.assertIn("Categories with findings", hd)
            _review_ok(self, ws, 4, 2)
            wb.close()


class TriageWorkbook(unittest.TestCase):
    """The workbook writer, fed synthetic rows (PyMuPDF not needed)."""

    def _row(self, i, **kw):
        r = {"path": f"/case/f{i}/s{i}.pdf", "filename": f"s{i}.pdf",
             "source": "Current", "version_number": None,
             "size_bytes": 10, "pages": 1, "image_count": 0,
             "font_count": 1, "version_count": 1, "dpi_min": "",
             "dpi_max": "", "dpi_mixed": "", "created": "", "modified": "",
             "author": "", "creator": "Synthetic Creator",
             "producer": "Synthetic Writer", "title": "", "subject": "",
             "pdf_version": "1.7", "encrypted": False, "enc_status": "",
             "enc_password": "", "enc_opened": True, "version_check": "",
             "md5": f"{i:032x}", "metadata": {"info:Producer": "x"}}
        r.update(kw)
        return r

    def test_sheets_table_dates_and_review(self):
        stubbed = "pymupdf" not in sys.modules
        if stubbed:
            try:
                import pymupdf  # noqa: F401
                stubbed = False
            except ImportError:
                sys.modules["pymupdf"] = types.ModuleType("pymupdf")
        try:
            import pdf_forensics.analysis.triage as T
            rows = [
                self._row(0, created="D:20240105101500+02'00'",
                          modified="D:20240301120000Z", version_count=2),
                self._row(0, source="Version 1", version_number=1,
                          created="D:20240105101500+02'00'"),
                self._row(1, created="D:20230611080000",
                          modified="D:20230611090000"),
            ]
            by = {}
            for r in rows:
                by.setdefault(r["path"], []).append(r)
            saved = T._triage_one
            T._triage_one = lambda p, inc, pm, s, pf: {
                "rows": by[p], "comments": [], "skipped": False,
                "locked": None, "status": "ok"}
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    out = os.path.join(tmp, "t_triage.xlsx")
                    T.run_triage(sorted(by), out)
                    wb = load_workbook(out)
                    self.assertEqual(wb.active.title, "pdf-triage")
                    for s in EXTRA:
                        self.assertIn(s, wb.sheetnames)
                    ws = wb["pdf-triage"]
                    self.assertIn("Triage", ws.tables)
                    # pdf-metadata stays a plain filter (too wide for a table)
                    self.assertFalse(wb["pdf-metadata"].tables)
                    self.assertTrue(wb["pdf-metadata"].auto_filter.ref)
                    hd = _headers(ws, 1)
                    data = list(ws.iter_rows(min_row=2, values_only=True))
                    first = data[0]
                    self.assertEqual(
                        first[hd.index("Created (UTC)")].isoformat(),
                        "2024-01-05T08:15:00")
                    self.assertEqual(first[hd.index("Date timezone")],
                                     "explicit")
                    third = data[2]
                    self.assertEqual(third[hd.index("Date timezone")],
                                     "none (assumed UTC)")
                    _review_ok(self, ws, 1, 3)
                    views = [r[0] for r in
                             wb["Triage views"].iter_rows(values_only=True)]
                    self.assertIn("By producer", views)
                    wb.close()
            finally:
                T._triage_one = saved
        finally:
            if stubbed:
                sys.modules.pop("pymupdf", None)
                sys.modules.pop("pdf_forensics.analysis.triage", None)


if __name__ == "__main__":
    unittest.main()
