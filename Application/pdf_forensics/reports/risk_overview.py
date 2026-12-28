"""
Document Risk Overview spreadsheet.

Writes one row per analyzed document with its document-level risk score
and the per-category signal counts, in an Excel workbook built for
sorting and filtering (auto-filter + frozen header). This is the
spreadsheet counterpart of the Document Risk Dossier report, generated
from the database at report time.

Deliberately a NEW artifact rather than an edit of the triage sheet:
triage is a pre-analysis scan written before risk scores exist, and
rewriting a previously-saved spreadsheet after the fact would create an
artifact whose contents changed after its stated creation time. This
file is written once, at report time, from the current database state,
and carries its own generation stamp.
"""

import os
import sqlite3
from datetime import datetime

from pdf_forensics import __version__, __tool_name__, BUILD_DATE
from pdf_forensics.reports.queries import get_report_by_id
from pdf_forensics.reports import xlsx_help as X


from pdf_forensics.perf import timed as _timed


@_timed("spreadsheet", "risk_overview")
def generate_risk_overview_xlsx(db_path, output_path, session=None,
                                case_number=None):
    """
    Build the Document Risk Overview workbook from the risk_dossier
    query (single source of truth for the per-category columns).

    Returns the number of document rows written.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    rpt = get_report_by_id("risk_dossier")
    if rpt is None:
        return 0

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(rpt["query"])
        headers = [d[0] for d in cur.description]
        rows = cur.fetchall()
    finally:
        conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "document-risk"

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill("solid", fgColor="1F3864")
    header_align = Alignment(horizontal="center", vertical="center",
                             wrap_text=True)
    cell_font = Font(size=10)
    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Title / provenance rows above the table.
    ws.cell(row=1, column=1,
            value=f"{__tool_name__} \u2014 Document Risk Overview").font = \
        Font(bold=True, size=13)
    stamp = (f"Case: {case_number or '-'}  |  Generated: "
             f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  "
             f"v{__version__} (build {BUILD_DATE})  |  "
             f"Source DB: {os.path.basename(db_path)}")
    ws.cell(row=2, column=1, value=stamp).font = Font(size=9, italic=True)

    header_row = 4
    for col, hdr in enumerate(headers, 1):
        c = ws.cell(row=header_row, column=col, value=hdr)
        c.font = header_font
        c.fill = header_fill
        c.alignment = header_align
        c.border = border

    for ri, row in enumerate(rows, header_row + 1):
        for col, val in enumerate(row, 1):
            c = ws.cell(row=ri, column=col, value=val)
            c.font = cell_font
            c.border = border

    # v1.4.1: how many categories have findings (the value is in the
    # combination), Review and Examiner notes, an Excel table, printing.
    cats = [h for h in headers if h not in ("Filename", "Document Risk",
                                            "PDF MD5")]
    has = has_signal
    cat_idx = [headers.index(h) for h in cats]
    sig_col = len(headers) + 1
    c = ws.cell(row=header_row, column=sig_col,
                value="Categories with findings")
    c.font, c.fill, c.alignment, c.border = (header_font, header_fill,
                                             header_align, border)
    for ri, row in enumerate(rows, header_row + 1):
        n = sum(1 for i in cat_idx
                if headers[i] != "Comments" and has(headers[i], row[i]))
        cc = ws.cell(row=ri, column=sig_col, value=n)
        cc.font, cc.border = cell_font, border

    def style_head(cell):
        cell.font, cell.fill, cell.alignment, cell.border = (
            header_font, header_fill, header_align, border)
    last = X.add_review_columns(ws, header_row, sig_col + 1, len(rows),
                                style_head)

    # Column widths.
    for col, hdr in enumerate(headers + ["Categories with findings"], 1):
        width = max(12, min(40, len(str(hdr)) + 4))
        if str(hdr).lower() == "filename":
            width = 36
        elif "md5" in str(hdr).lower():
            width = 34
        ws.column_dimensions[get_column_letter(col)].width = width

    # An Excel table over the header and data (its own filter), frozen
    # header, Filename frozen.
    X.make_table(ws, header_row, last, len(rows), "DocumentRisk")
    ws.freeze_panes = f"B{header_row + 1}"
    X.print_setup(ws, header_row, "Document Risk Overview")

    _views(wb, headers, rows, cats)
    _how_to(wb)
    _glossary(wb)
    wb.active = 0

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    wb.save(output_path)
    if session:
        session.log(f"  Document Risk Overview written: "
                    f"{os.path.basename(output_path)} ({len(rows)} documents)")
    return len(rows)


# -- v1.4.1: Triage views, How to filter, Glossary ------------------------------

def has_signal(category, value):
    """Whether a category's count is a signal: any finding, but for EOF
    Markers more than one (every PDF has one)."""
    v = value or 0
    return v > 1 if category == "EOF Markers" else v > 0


RANGES = [("0", 0, 0), ("1-14", 1, 14), ("15-34", 15, 34),
          ("35-69", 35, 69), ("70-100", 70, 100)]


def _views(wb, headers, rows, cats):
    i_score = headers.index("Document Risk")
    i_name = headers.index("Filename")
    i_md5 = headers.index("PDF MD5")
    ci = {h: headers.index(h) for h in cats}
    signal = [h for h in cats if h != "Comments"]

    def score(r):
        return r[i_score] or 0

    b1 = [[lab, sum(1 for r in rows if lo <= score(r) <= hi)]
          for lab, lo, hi in RANGES]
    b2 = []
    for h in cats:
        with_ = [r for r in rows if has_signal(h, r[ci[h]])]
        b2.append([h, len(with_), sum(r[ci[h]] or 0 for r in rows)])
    b2.sort(key=lambda x: (-x[1], x[0]))
    combos = {}
    for r in rows:
        key = " + ".join(h for h in signal if has_signal(h, r[ci[h]]))
        if key and " + " in key:
            e = combos.setdefault(key, [0, 0])
            e[0] += 1
            e[1] = max(e[1], score(r))
    b3 = sorted(([k, v[0], v[1]] for k, v in combos.items()),
                key=lambda x: (-x[1], -x[2], x[0]))[:40]
    b4 = []
    for r in sorted(rows, key=lambda r: -score(r))[:25]:
        b4.append([r[i_name], score(r),
                   ", ".join(f"{h} {r[ci[h]]}" for h in cats
                             if (r[ci[h]] or 0) > 0) or "-",
                   r[i_md5]])
    X.add_views_sheet(wb, "Triage views \u2014 Document Risk Overview",
        "Counted from the document-risk sheet when this workbook was made. "
        "They do not change when you filter that sheet; see How to filter "
        "for PivotTables that do. Score ranges are for sorting only: the "
        "score is a sum of weighted signals, not a probability.", [
        ("Documents by risk score", "How the case's documents spread over "
         "the score.", ["Score range", "Documents"], b1, [26, 14]),
        ("Findings by category", "How many documents have at least one "
         "finding of each category (for EOF Markers: more than one marker), "
         "and the findings in all.",
         ["Category", "Documents", "Findings"], b2, [26, 14, 12]),
        ("Combinations of categories", "Documents with findings in two or "
         "more categories (comments not counted), by combination: the "
         "value is in the combination. The 40 most common.",
         ["Categories", "Documents", "Highest score"], b3, [60, 14, 14]),
        ("Highest-scoring documents", "The 25 highest scores and what "
         "makes them up.", ["Filename", "Document Risk", "Findings",
                            "PDF MD5"], b4, [42, 14, 60, 34]),
    ])


def _how_to(wb):
    X.add_text_sheet(wb, "How to filter",
        "How to filter the Document Risk Overview", [
        ("Start here", [
            "The document-risk sheet has one row per analysed document "
            "(prior versions included) with its document risk score and "
            "the number of findings in each category. Each column has a "
            "filter arrow; the Glossary sheet explains the columns. The "
            "detail behind each count is in the HTML report of the same "
            "name (Forensic Reports).",
        ] + X.FILTER_BASICS),
        ("Recipes: common questions", [
            ("Highest scores first",
             "Document Risk: Sort Largest to Smallest."),
            ("Several kinds of signal at once",
             "Categories with findings: Number Filters > Greater Than or "
             "Equal To 2. No single signal is proof; a combination is "
             "stronger."),
            ("Altered after signing",
             "Signature: Number Filters > Greater Than 0. Then open the "
             "Signatures detail for those documents."),
            ("Recoverable redactions",
             "Redaction > 0 (content marked for redaction that is still in "
             "the file)."),
            ("Text placed over the page",
             "Text Overlay > 0, then the Text Overlay report for where."),
            ("Metadata and timeline problems",
             "Metadata > 0; the Timeline Analysis workbook lists every "
             "date for those documents."),
            ("Edited after creation",
             "EOF Markers: Greater Than 1 (more than one %%EOF can mean "
             "incremental updates; see the Incremental Updates report)."),
            ("Images to look at",
             "High-Risk Images > 0, then the High-Risk Images report or the "
             "graphs."),
            ("Clean documents",
             "Document Risk = 0 (no signal found; not proof of "
             "authenticity)."),
            ("One document",
             "Filename: search the name, or PDF MD5 for the exact file."),
            ("What you marked of concern",
             "Review = Of concern; print it for the file."),
        ]),
        ("PivotTables: how to make one", X.PIVOT_HOW),
        ("PivotTable recipes", [
            ("Score spread",
             "Rows: Document Risk (right-click > Group, By: 10). Values: "
             "Count of Filename. Shows how many documents fall in each band "
             "of 10 points."),
            ("Categories against score",
             "Rows: Categories with findings. Values: Count of Filename, and "
             "Average of Document Risk. Shows how scores rise as signals "
             "combine."),
            ("Totals by category",
             "Values: Sum of Metadata, Sum of Version, Sum of Signature … "
             "(one per category). Switch Values to rows (drag \u03a3 Values "
             "into Rows) for a list of totals."),
            ("Your review",
             "Rows: Review. Values: Count of Filename, Average of Document "
             "Risk. Tracks the review and where the attention went."),
        ]),
    ])


def _glossary(wb):
    entries = [
        ("document-risk", "Sheet", "One row per analysed document (prior "
         "versions included), highest score first."),
        ("Triage views", "Sheet", "Counts made when the workbook was "
         "written; they do not follow your filters."),
        ("Filename", "document-risk", "The submitted file, or an extracted "
         "prior version's file name."),
        ("Document Risk", "document-risk", "The document's score, 0 to 100: "
         "the most suspicious page's score plus the weights of document-"
         "level findings, plus 5 if it has comments, capped at 100. See the "
         "Risk Scoring reference. A sum of signals, not a probability."),
        ("Metadata", "document-risk", "Findings: ModDate before "
         "CreationDate, Info and XMP disagreeing, timestamps out of order "
         "(Timeline), metadata changed by a later revision, ExifTool's "
         "update marker, XMP DocumentID equal to InstanceID."),
        ("Version", "document-risk", "Findings: header and Catalog versions "
         "differ, features newer than the declared version, a version that "
         "does not exist, XMP version in conflict or changed by an update."),
        ("Signature", "document-risk", "Bytes added after the last "
         "signature (signed, then modified)."),
        ("Structural", "document-risk", "qpdf reported structural "
         "warnings."),
        ("Non-standard Entries", "document-risk", "Keys that ISO 32000-2 "
         "does not define in the Catalog, trailer or pages, which viewers "
         "ignore and can carry hidden data (1.4.2). A review flag: adds "
         "nothing to the score. The PDF Metadata report and Manipulation "
         "Detail give the keys and values."),
        ("Mixed Camera", "document-risk", "Images from two or more capture "
         "devices."),
        ("Redaction", "document-risk", "Content marked for redaction that is "
         "still recoverable."),
        ("Text Overlay", "document-risk", "Text or an annotation placed "
         "over the page's content."),
        ("Font", "document-risk", "A font out of place for the document."),
        ("Comments", "document-risk", "Reviewer comments and markup in the "
         "file (informational; adds 5 to the score)."),
        ("EOF Markers", "document-risk", "Number of %%EOF markers: more than "
         "one usually means incremental updates (later saves appended)."),
        ("High-Risk Images", "document-risk", "Image placements with an "
         "image risk score above 0."),
        ("PDF MD5", "document-risk", "MD5 of the file: identifies it "
         "exactly, whatever its name."),
        ("Categories with findings", "document-risk", "How many of the "
         "categories above have at least one finding (v1.4.1). Comments are "
         "not counted, and EOF Markers counts only when there is more than "
         "one marker."),
        ("Review / Examiner notes", "document-risk", "Yours to fill in: "
         "Not reviewed, Explained, Of concern, Needs follow-up; and notes."),
        ("Score range", "Triage views", "Bands for sorting only, not "
         "verdicts."),
    ]
    X.add_glossary(wb, entries, "Columns and terms of the Document Risk "
                   "Overview.")
