"""
Shared parts of the examiner workbooks (v1.4.1): the Timeline Analysis
spreadsheet, the Document Risk Overview and the triage spreadsheet.

  * data sheets become Excel tables (sortable, filterable, and picked up
    whole by a PivotTable), with Review and Examiner notes columns and a
    print layout (landscape, one page wide, the header row on every page);
  * "Triage views": summaries counted when the workbook is made, as a
    PivotTable would show them (openpyxl cannot write live PivotTables);
  * "How to filter": filter recipes for common questions, and PivotTable
    recipes with the value each gives;
  * "Glossary": what each sheet, column and value means.

Nothing here reads the database: each workbook passes its own rows.
"""
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

REVIEW_VALUES = ["Not reviewed", "Explained", "Of concern",
                 "Needs follow-up"]
REVIEW_HEADERS = ["Review", "Examiner notes"]

_TITLE = Font(bold=True, size=13)
_H2 = Font(bold=True, size=11, color="1F3864")
_BODY = Font(size=10)
_BOLD = Font(size=10, bold=True)
_NOTE = Font(size=9, italic=True, color="595959")
_HEAD_FONT = Font(bold=True, color="FFFFFF", size=10)
_HEAD_FILL = PatternFill("solid", fgColor="1F3864")
_THIN = Side(style="thin", color="CCCCCC")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WRAP = Alignment(wrap_text=True, vertical="top")


def table_name(name):
    """A valid Excel table name."""
    out = "".join(c if c.isalnum() else "_" for c in name)
    return out if out[:1].isalpha() else "T_" + out


def add_review_columns(ws, header_row, first_col, n_rows, head_style=None,
                       default="Not reviewed"):
    """Review (a dropdown) and Examiner notes, from first_col, for n_rows
    data rows under header_row. Returns the last column used."""
    for k, h in enumerate(REVIEW_HEADERS):
        c = ws.cell(row=header_row, column=first_col + k, value=h)
        if head_style:
            head_style(c)
    col = get_column_letter(first_col)
    if n_rows:
        dv = DataValidation(type="list",
                            formula1='"' + ",".join(REVIEW_VALUES) + '"',
                            allow_blank=True, showDropDown=False)
        dv.error = "Choose a value from the list."
        dv.prompt = ("Not reviewed / Explained / Of concern / "
                     "Needs follow-up")
        dv.add(f"{col}{header_row + 1}:{col}{header_row + n_rows}")
        ws.add_data_validation(dv)
        for r in range(header_row + 1, header_row + n_rows + 1):
            ws.cell(row=r, column=first_col, value=default).font = _BODY
            n = ws.cell(row=r, column=first_col + 1)
            n.alignment = _WRAP
    ws.column_dimensions[col].width = 16
    ws.column_dimensions[get_column_letter(first_col + 1)].width = 40
    return first_col + 1


def make_table(ws, header_row, last_col, n_rows, name):
    """An Excel table over the header and its rows (none: a filter on the
    header row only). Plain style, so the sheet's own fills show."""
    ref = (f"A{header_row}:{get_column_letter(last_col)}"
           f"{header_row + max(n_rows, 1)}")
    if n_rows == 0:
        ws.auto_filter.ref = ref
        return None
    ws.auto_filter.ref = None
    t = Table(displayName=table_name(name), ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1",
                                      showRowStripes=False,
                                      showColumnStripes=False)
    ws.add_table(t)
    return t


def print_setup(ws, header_row, title=None):
    """Landscape, one page wide, the header row repeated on every page,
    page numbers in the footer."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{header_row}:{header_row}"
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.6
    if title:
        ws.oddHeader.center.text = title
    ws.oddFooter.center.text = "Page &P of &N"
    ws.oddFooter.right.text = "&D"


def _head(cell):
    cell.font, cell.fill, cell.border = _HEAD_FONT, _HEAD_FILL, _BORDER
    cell.alignment = Alignment(horizontal="center", vertical="center",
                               wrap_text=True)


def head_style(cell):
    """The header look of these sheets."""
    _head(cell)


def write_block(ws, row, title, note, headers, rows, widths=None):
    """A titled table of counts on a summary sheet. Returns the next free
    row (one blank row after the block)."""
    ws.cell(row=row, column=1, value=title).font = _H2
    row += 1
    if note:
        c = ws.cell(row=row, column=1, value=note)
        c.font = _NOTE
        row += 1
    for k, h in enumerate(headers, 1):
        _head(ws.cell(row=row, column=k, value=h))
    for r in rows or [["(none)"] + [""] * (len(headers) - 1)]:
        row += 1
        for k, v in enumerate(r, 1):
            c = ws.cell(row=row, column=k, value=v)
            c.font, c.border, c.alignment = _BODY, _BORDER, _WRAP
    if widths:
        for k, w in enumerate(widths, 1):
            cur = ws.column_dimensions[get_column_letter(k)].width or 0
            ws.column_dimensions[get_column_letter(k)].width = max(cur, w)
    return row + 2


def add_views_sheet(wb, title, intro, blocks):
    """'Triage views': blocks = [(title, note, headers, rows, widths)]."""
    ws = wb.create_sheet("Triage views")
    ws.cell(row=1, column=1, value=title).font = _TITLE
    c = ws.cell(row=2, column=1, value=intro)
    c.font = _NOTE
    row = 4
    for b in blocks:
        row = write_block(ws, row, *b)
    ws.sheet_view.showGridLines = False
    print_setup(ws, 1)
    ws.print_title_rows = None
    return ws


def add_text_sheet(wb, name, title, sections):
    """A sheet of guidance. sections = [(heading, [paragraph | (label,
    text) | ("steps", [step, ...])])]: a paragraph is a string; a pair is
    a recipe (bold label in column A, text in column B)."""
    ws = wb.create_sheet(name)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 110
    ws.cell(row=1, column=1, value=title).font = _TITLE
    row = 3
    for heading, items in sections:
        ws.cell(row=row, column=1, value=heading).font = _H2
        row += 1
        for it in items:
            if isinstance(it, str):
                ws.merge_cells(start_row=row, start_column=1, end_row=row,
                               end_column=2)
                c = ws.cell(row=row, column=1, value=it)
                c.font, c.alignment = _BODY, _WRAP
                ws.row_dimensions[row].height = max(15, 15 * (
                    len(it) // 135 + 1))
            elif it[0] == "steps":
                for k, step in enumerate(it[1], 1):
                    n = ws.cell(row=row, column=1, value=f"{k}.")
                    n.font = _BODY
                    n.alignment = Alignment(horizontal="right",
                                            vertical="top")
                    c = ws.cell(row=row, column=2, value=step)
                    c.font, c.alignment = _BODY, _WRAP
                    ws.row_dimensions[row].height = max(15, 15 * (
                        len(step) // 105 + 1))
                    row += 1
                continue
            else:
                label, text = it
                a = ws.cell(row=row, column=1, value=label)
                a.font, a.alignment = _BOLD, _WRAP
                b = ws.cell(row=row, column=2, value=text)
                b.font, b.alignment = _BODY, _WRAP
                ws.row_dimensions[row].height = max(15, 15 * (
                    max(len(text) // 105, len(label) // 30) + 1))
            row += 1
        row += 1
    ws.sheet_view.showGridLines = False
    print_setup(ws, 1)
    ws.print_title_rows = None
    return ws


def add_glossary(wb, entries, intro=None):
    """'Glossary': entries = [(term, where, meaning)], as an Excel table."""
    ws = wb.create_sheet("Glossary")
    ws.cell(row=1, column=1, value="Glossary").font = _TITLE
    if intro:
        ws.cell(row=2, column=1, value=intro).font = _NOTE
    hdr = 4
    for k, h in enumerate(["Term", "Where", "Meaning"], 1):
        _head(ws.cell(row=hdr, column=k, value=h))
    for i, (term, where, meaning) in enumerate(entries, hdr + 1):
        for k, v in enumerate((term, where, meaning), 1):
            c = ws.cell(row=i, column=k, value=v)
            c.font = _BOLD if k == 1 else _BODY
            c.alignment, c.border = _WRAP, _BORDER
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 100
    make_table(ws, hdr, 3, len(entries), "Glossary")
    ws.freeze_panes = f"A{hdr + 1}"
    print_setup(ws, hdr, "Glossary")
    return ws


# Common text for every workbook ----------------------------------------------

FILTER_BASICS = [
    ("Filter arrows", "Each column heading of a data sheet has an arrow. "
     "Click it to tick the values to show, or choose Text Filters, Number "
     "Filters or Date Filters for conditions such as \"contains\", "
     "\"greater than\" or \"between\". Filters on several columns combine: "
     "a row shows only if it passes all of them."),
    ("Search in a filter", "The box at the top of a filter list finds "
     "values as you type; tick \"Select All Search Results\" to keep only "
     "those."),
    ("Clear filters", "Data > Clear (or the arrow > Clear Filter From …) "
     "removes filters; the rows were only hidden, never deleted."),
    ("Sort", "The same arrow sorts A to Z, Z to A, or by number or date. "
     "Sorting a table moves whole rows, so nothing gets out of line."),
    ("Count what is shown", "Select a column: the status bar at the bottom "
     "of Excel shows the count (and sum and average for numbers) of the "
     "rows shown. Or type =SUBTOTAL(3, Table[Column]) in an empty cell "
     "outside the table: it counts only the rows the filters show."),
    ("Review and notes", "Use the Review column (Not reviewed, Explained, "
     "Of concern, Needs follow-up) and Examiner notes to record your "
     "decisions as you go, then filter on Review to list what is of "
     "concern."),
    ("Print a filtered view", "Filter, then File > Print: the sheet prints "
     "landscape, one page wide, with the column headings on every page and "
     "only the rows shown. Add the filter in force to your notes, so the "
     "exhibit says how it was made."),
    ("Keep the original", "Work in a copy of the workbook. It was written "
     "by the application at a stated time, and a copy keeps the generated "
     "file as it was made, for comparison and disclosure."),
]

PIVOT_HOW = [
    ("steps", [
        "Click any cell in the data table.",
        "Insert > PivotTable > From Table/Range. The table's name is "
        "already filled in; choose New Worksheet and OK.",
        "Drag fields from the field list into Rows, Columns, Values and "
        "Filters as the recipe says. A text field dropped in Values is "
        "counted (Count of …).",
        "To sort by the count, right-click a number > Sort > Largest to "
        "Smallest. To see the rows behind a number, double-click it: Excel "
        "lists them on a new sheet.",
        "A PivotTable does not update by itself: after changing the data, "
        "right-click it > Refresh.",
    ]),
]
