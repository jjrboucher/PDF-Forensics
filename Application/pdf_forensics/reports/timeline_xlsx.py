"""
Timeline Analysis spreadsheet (Excel).

The same content as the Timeline Analysis HTML report (one source of
truth: reports.queries._query_timeline), as a workbook for sorting,
filtering and annotation:

  timeline      : every timestamp of every revision of each document, in
                  chronological order, with a SUMMARY row per document and
                  a section per prior version. An Excel table (v1.4.1):
                  Row type (Summary / Timestamp), Check, Gap (hours) and
                  Time zone could explain, Review and Examiner notes.
  summary       : one row per document: verdict, timestamps, flagged, the
                  revisions examined, and timestamps assumed to be UTC
  Triage views  : counts by check, by category, by document and by
                  time-zone doubt (v1.4.1)
  How to filter : filter and PivotTable recipes (v1.4.1)
  Glossary      : what each column and value means (v1.4.1)

Rows 1-3 of the data sheets carry the title, the provenance stamp (case,
generation time, version and build, source database; read by the case
index) and the UTC normalisation note. The timeline sheet stays the
active (first) sheet.
"""

import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime

# The UTC column is written as a real Excel date-time (not text), so it
# sorts, filters and calculates as a date; shown as e.g. 02-Nov-2026 14:07:59.
UTC_FORMAT = "dd-mmm-yyyy HH:mm:ss"

from pdf_forensics import __version__, __tool_name__, BUILD_DATE
from pdf_forensics.reports.queries import _query_timeline
from pdf_forensics.reports import xlsx_help as X

UTC_NOTE = ("All timestamps are normalised to UTC for comparison. Values "
            "with no timezone are assumed to be UTC (Timezone in source: "
            "none (assumed UTC)); an ordering problem involving one of them "
            "may reflect an unknown local offset of up to 14 hours.")


from pdf_forensics.perf import timed as _timed


def _row_type(rec):
    return "Summary" if rec.get("Source") == "SUMMARY" else "Timestamp"


@_timed("spreadsheet", "timeline")
def generate_timeline_xlsx(db_path, output_path, session=None,
                           case_number=None):
    """Write the workbook. Returns the number of documents listed."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    conn = sqlite3.connect(db_path)
    try:
        columns, data = _query_timeline(conn)
    finally:
        conn.close()

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill("solid", fgColor="1F3864")
    header_align = Alignment(horizontal="center", vertical="center",
                             wrap_text=True)
    cell_font = Font(size=10)
    bold = Font(size=10, bold=True)
    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    top = Alignment(vertical="top")
    fills = {
        "FLAGGED": PatternFill("solid", fgColor="FDE2E1"),
        "INCONSISTENT": PatternFill("solid", fgColor="F8CBAD"),
        "CONSISTENT": PatternFill("solid", fgColor="E2EFDA"),
        "SUMMARY": PatternFill("solid", fgColor="EDEDED"),
    }
    stamp = (f"Case: {case_number or '-'}  |  Generated: "
             f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  "
             f"v{__version__} (build {BUILD_DATE})  |  "
             f"Source DB: {os.path.basename(db_path)}")

    def style_head(c):
        c.font, c.fill, c.alignment, c.border = \
            header_font, header_fill, header_align, border

    def head(ws, title, labels, widths):
        ws.cell(row=1, column=1,
                value=f"{__tool_name__} \u2014 {title}").font = \
            Font(bold=True, size=13)
        ws.cell(row=2, column=1, value=stamp).font = Font(size=9, italic=True)
        ws.cell(row=3, column=1, value=UTC_NOTE).font = \
            Font(size=9, italic=True, color="7F1D1D")
        for col, (lbl, w) in enumerate(zip(labels, widths), 1):
            style_head(ws.cell(row=5, column=col, value=lbl))
            ws.column_dimensions[get_column_letter(col)].width = w
        ws.freeze_panes = "B6"

    wb = Workbook()
    ws = wb.active
    ws.title = "timeline"
    # v1.4.1: Row type after Filename, so one filter leaves out the
    # SUMMARY rows (for counting and PivotTables)
    names = [c["name"] for c in columns]
    labels = [c["label"] for c in columns]
    names.insert(1, "RowType")
    labels.insert(1, "Row type")
    widths = {"Filename": 42, "RowType": 11, "#": 6, "Status": 15, "UTC": 21,
              "Revision": 34, "Timezone": 20, "Raw value": 28,
              "Category": 13, "Source": 34, "Field": 22, "Issue": 70,
              "Check": 28, "Gap": 11, "Offset": 18,
              "Object": 14, "PDF MD5": 34}
    head(ws, "Timeline Analysis", labels, [widths.get(n, 16) for n in names])
    r = 6
    for rec in data:
        is_summary = rec.get("Source") == "SUMMARY"
        status = rec.get("Status", "")
        for col, n in enumerate(names, 1):
            v = _row_type(rec) if n == "RowType" else rec.get(n, "")
            if n == "#" and is_summary:
                v = None
            if n == "Gap" and v == "":
                v = None
            if n == "UTC":
                try:
                    dv = (datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
                          if v else None)
                    # Excel cannot hold a date before 1900: such a date
                    # stays as text (build 2026-12-21)
                    v = dv if dv is None or dv.year >= 1900 else v
                except (TypeError, ValueError):
                    pass   # leave anything unexpected as it was
            c = ws.cell(row=r, column=col, value=v)
            if n == "UTC" and isinstance(v, datetime):
                c.number_format = UTC_FORMAT
            if n == "Gap" and isinstance(v, (int, float)):
                c.number_format = "0.00"
            c.font = bold if is_summary else cell_font
            c.border = border
            c.alignment = wrap if n in ("Issue", "Source", "Revision",
                                        "Raw value", "Check") else top
            if is_summary:
                c.fill = fills.get(status, fills["SUMMARY"])
            elif status == "FLAGGED":
                c.fill = fills["FLAGGED"]
        r += 1
    n_rows = r - 6
    last = X.add_review_columns(ws, 5, len(names) + 1, n_rows, style_head)
    X.make_table(ws, 5, last, n_rows, "Timeline")
    X.print_setup(ws, 5, "Timeline Analysis")

    # Summary sheet: one row per document.
    ws2 = wb.create_sheet("summary")
    s_labels = ["Filename", "Kind", "Verdict", "Timestamps", "Flagged",
                "Assumed UTC", "Detail", "PDF MD5"]
    head(ws2, "Timeline Analysis \u2014 summary", s_labels,
         [42, 22, 16, 12, 10, 12, 90, 34])
    docs = []
    for rec in data:
        if rec.get("Source") == "SUMMARY":
            docs.append({"rec": rec, "rows": []})
        elif docs:
            docs[-1]["rows"].append(rec)
    r = 6
    for d in docs:
        rec, rows = d["rec"], d["rows"]
        kind = ("Prior version" if rec["Issue"].startswith("Prior version")
                else "Submitted document")
        d["kind"] = kind
        vals = [rec["Filename"], kind, rec["Status"], len(rows),
                sum(1 for x in rows if x.get("Status") == "FLAGGED"),
                sum(1 for x in rows
                    if x.get("Timezone") == "none (assumed UTC)"),
                rec["Issue"], rec["PDF MD5"]]
        for col, v in enumerate(vals, 1):
            c = ws2.cell(row=r, column=col, value=v)
            c.font, c.border = cell_font, border
            c.alignment = wrap if col == 7 else top
            if col == 3:
                c.fill = fills.get(rec["Status"], fills["SUMMARY"])
                c.font = bold
        r += 1
    last2 = X.add_review_columns(ws2, 5, 9, r - 6, style_head)
    X.make_table(ws2, 5, last2, r - 6, "Documents")
    X.print_setup(ws2, 5, "Timeline Analysis - summary")

    _views(wb, data, docs)
    _how_to(wb)
    _glossary(wb)
    wb.active = 0

    wb.save(output_path)
    if session:
        session.log(f"Timeline Analysis spreadsheet: {len(docs)} document(s) "
                    f"-> {output_path}")
    return len(docs)


# -- Triage views ---------------------------------------------------------------

def _views(wb, data, docs):
    stamps = [d for d in data if d.get("Source") != "SUMMARY"]
    flagged = [d for d in stamps if d.get("Status") == "FLAGGED"]
    not_recorded = sum(1 for d in flagged
                       if str(d.get("Check", "")).startswith("not recorded"))

    by_check = defaultdict(lambda: {"n": 0, "docs": set(), "yes": 0,
                                    "no": 0})
    for d in flagged:
        for ck in [c.strip() for c in str(d.get("Check") or "").split(";")
                   if c.strip()]:
            e = by_check[ck]
            e["n"] += 1
            e["docs"].add((d["Filename"], d["PDF MD5"]))
            if d.get("Offset") == "Yes":
                e["yes"] += 1
            elif d.get("Offset") == "No":
                e["no"] += 1
    rows1 = sorted(([k, v["n"], len(v["docs"]), v["no"], v["yes"]]
                    for k, v in by_check.items()),
                   key=lambda x: (-x[1], x[0]))

    by_cat = defaultdict(lambda: [0, 0, set()])
    for d in stamps:
        e = by_cat[d.get("Category") or "(none)"]
        e[0] += 1
        if d.get("Status") == "FLAGGED":
            e[1] += 1
            e[2].add((d["Filename"], d["PDF MD5"]))
    rows2 = sorted(([k, v[0], v[1], len(v[2])] for k, v in by_cat.items()),
                   key=lambda x: (-x[2], -x[1], x[0]))

    rows3 = []
    for d in docs:
        fl = [x for x in d["rows"] if x.get("Status") == "FLAGGED"]
        if not fl:
            continue
        cks = sorted({c.strip() for x in fl
                      for c in str(x.get("Check") or "").split(";")
                      if c.strip() and not c.strip().startswith("not rec")})
        rows3.append([d["rec"]["Filename"], d["kind"], len(fl),
                      "; ".join(cks) or "(not recorded)",
                      sum(1 for x in fl if x.get("Offset") == "No"),
                      d["rec"]["PDF MD5"]])
    rows3.sort(key=lambda x: (-x[2], x[0]))

    tz = Counter()
    for d in flagged:
        o = d.get("Offset") or ""
        tz["Yes: a missing timezone could explain it (within 14 h)"
           if o == "Yes" else
           "No: a timezone cannot explain it" if o == "No" else
           "Not recorded (analysed before v1.4.1)"
           if str(d.get("Check", "")).startswith("not recorded") else
           "Not applicable (the check looks at one date)"] += 1
    rows4 = [[k, v] for k, v in sorted(tz.items(), key=lambda x: -x[1])]

    note_nr = (f" {not_recorded} flagged timestamp(s) were analysed before "
               f"v1.4.1 and have no check recorded: re-analyse to fill it."
               if not_recorded else "")
    X.add_views_sheet(wb, "Triage views \u2014 Timeline Analysis",
        "Counted from the timeline sheet when this workbook was made. They "
        "do not change when you filter that sheet; see How to filter for "
        "PivotTables that do." + note_nr, [
        ("Flagged timestamps by check",
         "Which kinds of chronological problem the case has. A timestamp "
         "flagged by two checks counts under each.",
         ["Check", "Flagged timestamps", "Documents",
          "Timezone cannot explain", "Timezone could explain"],
         rows1, [36, 18, 12, 22, 22]),
        ("Timestamps by category",
         "Where the dates come from, and which sources break the order.",
         ["Category", "Timestamps", "Flagged", "Documents with flags"],
         rows2, None),
        ("Documents ranked by flagged timestamps",
         "Documents (and prior versions) with at least one flagged "
         "timestamp, most first. \"Timezone cannot explain\" counts the "
         "flags a missing timezone could not account for.",
         ["Filename", "Kind", "Flagged", "Checks",
          "Timezone cannot explain", "PDF MD5"],
         rows3, [42, 20, 10, 40, 22, 34]),
        ("Flagged timestamps: could a missing timezone explain them?",
         "A value with no timezone is compared as if it were UTC. When it "
         "is within 14 hours of the date it conflicts with, the flag may be "
         "only a local offset: check the raw values before relying on it.",
         ["Answer", "Flagged timestamps"], rows4, None),
    ])


# -- How to filter --------------------------------------------------------------

def _how_to(wb):
    X.add_text_sheet(wb, "How to filter",
        "How to filter the Timeline Analysis workbook", [
        ("Start here", [
            "The timeline sheet holds every timestamp of every revision of "
            "each document, in time order, with a SUMMARY row first for "
            "each document. Each column has a filter arrow; the Glossary "
            "sheet explains the columns and their values.",
        ] + X.FILTER_BASICS),
        ("Recipes: common questions", [
            ("Photos dated after their document",
             "Check: tick \"Photo taken after last modification\". (Before "
             "v1.4.1: Status = FLAGGED and Category = photo EXIF.) The Issue "
             "column names the photo's date and the document date it is "
             "later than; Gap (hours) is how far apart they are."),
            ("Photos dated between creation and last modification",
             "Check: tick \"Photo taken after creation, before last "
             "modification\". Flagged for review only: these do not make a "
             "document INCONSISTENT or add to its risk score."),
            ("Only the real conflicts",
             "Status = FLAGGED and \"Time zone could explain\" = No. These "
             "cannot be explained by a missing timezone."),
            ("Possible time-zone artefacts",
             "\"Time zone could explain\" = Yes: one of the two dates had no "
             "timezone and they are within 14 hours. Compare the Raw value "
             "and Timezone in source of the dates named in Issue."),
            ("Large gaps first",
             "Status = FLAGGED, then sort Gap (hours) Largest to Smallest. "
             "Number Filters > Greater Than 720 shows gaps over 30 days."),
            ("Timestamps only (no summary rows)",
             "Row type = Timestamp. Do this before counting rows or making "
             "a PivotTable."),
            ("One document",
             "Filename: search for the name, or filter PDF MD5 for the "
             "exact file (two files can share a name)."),
            ("Dates within a period",
             "UTC (normalised): Date Filters > Between. Dates are in UTC, "
             "so a period in local time needs converting first."),
            ("Changes made by ExifTool",
             "Revision: Text Filters > Contains \"ExifTool\" (revisions "
             "written by ExifTool according to its update marker; anything "
             "can ultimately be manipulated)."),
            ("Metadata edited without changing the dates",
             "Check: \"Metadata changed, dates kept\"."),
            ("Dates that could not be read",
             "Status = UNPARSEABLE (listed last in each document)."),
            ("Inconsistent documents",
             "Row type = Summary and Status = INCONSISTENT, or use the "
             "summary sheet: Verdict = INCONSISTENT."),
            ("What you marked of concern",
             "Review = Of concern; print it for the file (see Print a "
             "filtered view)."),
        ]),
        ("PivotTables: how to make one", X.PIVOT_HOW),
        ("PivotTable recipes", [
            ("Checks by document",
             "Filters: Row type = Timestamp, Status = FLAGGED. Rows: "
             "Filename. Columns: Check. Values: Count of #. Shows which "
             "documents have which kinds of problem; sort by the total to "
             "rank them."),
            ("Activity by month",
             "Filters: Row type = Timestamp. Rows: UTC (normalised), "
             "grouped by Years and Months (right-click a date > Group). "
             "Columns: Category. Values: Count of #. Shows when documents "
             "were created, edited, signed and commented on; months outside "
             "the period in question stand out."),
            ("Timezone quality",
             "Filters: Row type = Timestamp. Rows: Timezone in source. "
             "Columns: Status. Values: Count of #. Shows how many dates had "
             "no timezone and how many of those were flagged."),
            ("What each revision changed",
             "Filters: one Filename. Rows: Revision. Columns: Category. "
             "Values: Count of #. Shows which revisions carry which kinds "
             "of date, for example comments added by a later update."),
            ("Size of the gaps",
             "Filters: Status = FLAGGED. Rows: Gap (hours), grouped by 24 "
             "(right-click > Group, By: 24) so each row is a day. Values: "
             "Count of #. Separates offsets of hours from gaps of days or "
             "years."),
            ("Your review",
             "Rows: Review. Values: Count of #. Filters: Status = FLAGGED. "
             "Tracks how much of the flagged material has been reviewed."),
        ]),
    ])


# -- Glossary -------------------------------------------------------------------

def _glossary(wb):
    from pdf_forensics.analysis.timeline import CHECKS
    check_text = {
        "created_after_modified": "Within one revision, a modification "
            "date (Info ModDate, XMP ModifyDate or MetadataDate, or an "
            "annotation's /M) is earlier than its creation date.",
        "photo_digitised_before_taken": "A photo's EXIF DateTimeDigitized "
            "is earlier than its DateTimeOriginal.",
        "creation_changed": "A creation date differs from the one in the "
            "revision before: a creation date does not change when a "
            "document is updated.",
        "modification_backwards": "A later revision records an earlier "
            "modification date than the revision before it.",
        "silent_metadata_edit": "A revision changed the document's metadata "
            "but kept the previous revision's modification dates, as "
            "metadata editors such as ExifTool can do.",
        "history_out_of_order": "XMP history events (xmpMM:History) are not "
            "in time order.",
        "history_after_modification": "An XMP history event is dated after "
            "the revision's last recorded modification.",
        "before_document_created": "A comment, annotation or signature is "
            "dated before the document was created.",
        "after_revision_saved": "A comment first appears in a revision but "
            "is dated after that revision's last recorded modification.",
        "modified_before_signature": "A revision saved after a signature "
            "records a modification before the signing time.",
        "photo_after_document": "A photo's EXIF capture date is later than "
            "the document's last recorded modification (the latest of Info "
            "ModDate, XMP ModifyDate and MetadataDate in the current file; "
            "the creation date when no modification date is recorded). The "
            "Issue column names the date it is later than.",
        "photo_after_creation": "A photo's EXIF capture date is later than "
            "the document's creation date (the earliest Info CreationDate or "
            "XMP CreateDate) but not later than its last recorded "
            "modification. Flagged for review only: it does not make the "
            "document INCONSISTENT or add to its risk score.",
        "in_future": "A date is later than the time of the analysis.",
        "before_pdf_existed": "A date is before 1993, when PDF was "
            "published.",
    }
    entries = [
        ("timeline", "Sheet", "Every timestamp of every revision of each "
         "document in time order (UTC), with a SUMMARY row first for each "
         "document and a section for each prior version."),
        ("summary", "Sheet", "One row per document or prior version: its "
         "verdict and counts."),
        ("Triage views", "Sheet", "Counts made when the workbook was "
         "written; they do not follow your filters."),
        ("Filename", "timeline, summary", "The submitted file, or the file "
         "name given to an extracted prior version."),
        ("Row type", "timeline", "Summary (the first row of each document) "
         "or Timestamp. Filter to Timestamp before counting."),
        ("#", "timeline", "Position in the document's timeline, in time "
         "order (unparseable values last)."),
        ("Status", "timeline", "For a timestamp: OK, FLAGGED (breaks an "
         "expected order; see Issue and Check) or UNPARSEABLE (could not be "
         "read). For a Summary row: CONSISTENT (no flags, or only flags "
         "for review), INCONSISTENT (at least one flag that is not for "
         "review only) or NOT AVAILABLE (no timeline recorded)."),
        ("Raw value", "timeline", "The date exactly as written in the PDF "
         "or the photo."),
        ("UTC (normalised)", "timeline", "The date converted to UTC from its "
         "own timezone, as a real date-time, so it sorts and filters as a "
         "date."),
        ("Revision", "timeline", "Which revisions of the file carry the "
         "value, for example \"revision 2 to current\". A revision is the "
         "file as it was saved before an incremental update; "
         "\"[written by ExifTool per its update marker]\" marks one that "
         "ExifTool's marker attributes to it."),
        ("Timezone in source", "timeline", "explicit (the value states its "
         "offset), none (assumed UTC) (no offset: compared as if UTC, so a "
         "conflict may be up to 14 hours of local offset), or unparseable."),
        ("Category", "timeline", "document (Info dictionary and XMP dates), "
         "history (XMP history events), annotation (comments and markup), "
         "signature (signing time), embedded file, photo EXIF (capture dates "
         "of photos in the current file)."),
        ("Source", "timeline", "Where the value was read, for example "
         "\"Info dictionary\", \"XMP\", \"Photo EXIF, image Im3 (page "
         "2)\"; SUMMARY on summary rows."),
        ("Field", "timeline", "The field, for example CreationDate, "
         "xmp:ModifyDate, DateTimeOriginal, /M."),
        ("Issue", "timeline", "Why the timestamp is flagged, with both "
         "dates; on a Summary row, the document's verdict and counts."),
        ("Check", "timeline", "The check that flagged it (v1.4.1); several "
         "are separated by \";\". \"not recorded\" for documents analysed "
         "before v1.4.1."),
        ("Gap (hours)", "timeline", "For a check that compares two dates: "
         "how far apart they are, in hours (the largest, if several checks "
         "flagged it). Blank for checks on one date."),
        ("Time zone could explain", "timeline", "Yes: one of the two dates "
         "had no timezone and they are no more than 14 hours apart, so the "
         "flag may be only a local offset. No: a timezone cannot explain "
         "it. Blank: the check looks at one date, or not recorded."),
        ("Object (for validation)", "timeline", "The PDF object holding the "
         "value (for example \"12 0 R\"), to check it in the file with a "
         "PDF tool."),
        ("PDF MD5", "timeline, summary", "MD5 of the file: identifies it "
         "exactly, whatever its name."),
        ("Review / Examiner notes", "timeline, summary", "Yours to fill in: "
         "Not reviewed, Explained, Of concern, Needs follow-up; and notes."),
        ("Kind", "summary", "Submitted document, or Prior version (a "
         "version recovered from an incremental update)."),
        ("Verdict", "summary", "CONSISTENT, INCONSISTENT or NOT AVAILABLE, "
         "as on the Summary row."),
        ("Timestamps / Flagged / Assumed UTC", "summary", "How many "
         "timestamps the document has, how many are flagged, and how many "
         "had no timezone."),
        ("Detail", "summary", "The Summary row's text: revisions examined, "
         "notes on markers that are not revisions."),
    ] + [(CHECKS[k], "Check value", v) for k, v in check_text.items()] + [
        ("Prior version", "Term", "An earlier state of a document, "
         "recovered from an incremental update (a later save appended to "
         "the file). Its timestamps are listed in its own section and "
         "checked within its parent's timeline."),
        ("Comparisons allow 60 seconds", "Term", "Dates from different "
         "sources are taken as in order when within 60 seconds of each "
         "other; the same field across revisions is compared exactly."),
        ("UTC", "Term", "Coordinated Universal Time. All dates are "
         "converted to it so that dates from different timezones compare "
         "correctly."),
    ]
    X.add_glossary(wb, entries, "Columns, values and terms of the Timeline "
                   "Analysis workbook.")
