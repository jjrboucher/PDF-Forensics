"""
Document facts for the graph's filters pane (1.4.0, build 2026-12-09e).

For each document of a graph: Author, Producer and Creator from the Info
dictionary and from XMP (a document matches a value if either source has
it), its name, and its creation and modification dates from both sources,
each read into one of:

  utc         a date and time with a time zone, converted to UTC
  no_tz       a date and time without a time zone (the PDF specification
              treats the zone as unknown); compared as if UTC only when the
              examiner asks
  date_only   a day without a time (some XMP dates); can match a range of
              whole days but not a time-of-day range
  unreadable  malformed (e.g. an offset of +24'00, 30 February) or
              incomplete (a year or a month only); never guessed at

Every value keeps the text as recorded in the PDF, so the pane can show
both.
"""
import calendar
import re
from datetime import datetime, timedelta

FIELDS = {
    "author":   (("info_dict", "Author"),
                 ("xmp", "{http://purl.org/dc/elements/1.1/}creator")),
    "producer": (("info_dict", "Producer"),
                 ("xmp", "{http://ns.adobe.com/pdf/1.3/}Producer")),
    "creator":  (("info_dict", "Creator"),
                 ("xmp", "{http://ns.adobe.com/xap/1.0/}CreatorTool")),
}
DATES = {
    "created":  (("info_dict", "CreationDate"),
                 ("xmp", "{http://ns.adobe.com/xap/1.0/}CreateDate")),
    "modified": (("info_dict", "ModDate"),
                 ("xmp", "{http://ns.adobe.com/xap/1.0/}ModifyDate")),
}
SOURCE_LABEL = {"info_dict": "Info", "xmp": "XMP"}
# PDF version (build 2026-12-10f): the header, the Catalog /Version and
# XMP pdf:PDFVersion, as stored by analysis/metadata.py
VERSION_KEYS = {("catalog", "pdf_version_header"): "header",
                ("catalog", "Version"): "catalog",
                ("xmp", "{http://ns.adobe.com/pdf/1.3/}PDFVersion"): "xmp"}
_VER = re.compile(r"(\d+)\.(\d+)")


def _version_text(raw):
    """'PDF 1.7', '/1.7', '1.7' -> '1.7'; anything else as recorded."""
    s = str(raw or "").strip().lstrip("/")
    if s.upper().startswith("PDF"):
        s = s[3:].strip(" -")
    return s


def version_in_effect(header, catalog):
    """ISO 32000: the Catalog /Version applies when it is later than the
    header's version; otherwise the header's. None when neither is
    recorded."""
    h, c = _version_text(header), _version_text(catalog)
    if not c:
        return h or None
    if not h:
        return c
    mh, mc = _VER.fullmatch(h), _VER.fullmatch(c)
    if mh and mc:
        return c if (int(mc[1]), int(mc[2])) > (int(mh[1]), int(mh[2])) \
            else h
    return h

_PDF_DATE = re.compile(
    r"^(?:D:)?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?"
    r"(?:(Z|[+-])(?:(\d{2})(?:'?(\d{2})'?)?)?)?\s*$")
_XMP_DATE = re.compile(
    r"^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})"
    r"(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?)?)?\s*$")


def _valid_day(y, mo, d):
    return 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]


def _result(kind, recorded, value=None, why=None):
    r = {"kind": kind, "rec": recorded}
    if value is not None:
        r["v"] = value
    if why:
        r["why"] = why
    return r


def _iso(dt):
    """YYYY-MM-DDTHH:MM:SS with a four-digit year (strftime does not pad
    years below 1000 on every platform)."""
    return (f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d}T{dt.hour:02d}:"
            f"{dt.minute:02d}:{dt.second:02d}")


def _finish(recorded, y, mo, d, hh, mi, ss, sign, oh, om):
    """y..ss ints or None; sign None (no zone), 'Z', '+' or '-'.
    A year outside 1-9999 (such as D:0000...), or a time zone that would
    carry the date past either end, is unreadable rather than an error
    (1.4.1, build 2026-12-21: a triage of a large case stopped on a year
    0 date)."""
    if mo is None or d is None:
        return _result("unreadable", recorded, why="incomplete date")
    if y is None or not 1 <= y <= 9999:
        return _result("unreadable", recorded, why="no such year")
    if not _valid_day(y, mo, d):
        return _result("unreadable", recorded, why="no such day")
    if hh is None:
        return _result("date_only", recorded, f"{y:04d}-{mo:02d}-{d:02d}")
    mi = mi or 0
    ss = ss or 0
    if hh > 23 or mi > 59 or ss > 59:
        return _result("unreadable", recorded, why="no such time")
    try:
        local = datetime(y, mo, d, hh, mi, ss)
    except (ValueError, OverflowError):
        return _result("unreadable", recorded, why="out of range")
    if sign is None:
        return _result("no_tz", recorded, _iso(local))
    if sign == "Z":
        utc = local
    else:
        oh = oh or 0
        om = om or 0
        if oh > 23 or om > 59:
            return _result("unreadable", recorded,
                           why="no such time zone offset")
        off = timedelta(hours=oh, minutes=om)
        try:
            utc = local - off if sign == "+" else local + off
        except (ValueError, OverflowError):
            return _result("unreadable", recorded,
                           why="out of range in UTC")
    return _result("utc", recorded, _iso(utc))


def parse_pdf_date(text):
    """A PDF date string (D:YYYYMMDDHHmmSSOHH'mm')."""
    s = (text or "").strip()
    m = _PDF_DATE.match(s)
    if not m:
        return _result("unreadable", s, why="not a PDF date")
    g = m.groups()
    nums = [int(x) if x is not None else None for x in g[:6]]
    y, mo, d, hh, mi, ss = nums
    sign = g[6]
    oh = int(g[7]) if g[7] else None
    om = int(g[8]) if g[8] else None
    if sign in ("+", "-") and oh is None:
        return _result("unreadable", s, why="incomplete time zone offset")
    return _finish(s, y, mo, d, hh, mi, ss, sign, oh, om)


def parse_xmp_date(text):
    """An XMP (ISO 8601) date."""
    s = (text or "").strip()
    m = _XMP_DATE.match(s)
    if not m:
        return _result("unreadable", s, why="not an ISO 8601 date")
    y, mo, d, hh, mi, ss, tz = m.groups()
    nums = [int(x) if x is not None else None for x in (y, mo, d, hh, mi, ss)]
    sign = oh = om = None
    if tz:
        if tz == "Z":
            sign = "Z"
        else:
            sign, oh, om = tz[0], int(tz[1:3]), int(tz[4:6])
    return _finish(s, *nums, sign, oh, om)


def document_facets(conn, doc_ids):
    """{analysis id: facts} for the documents of a graph."""
    ids = sorted(set(doc_ids))
    out = {i: {"author": [], "producer": [], "creator": [],
               "created": [], "modified": [], "pdfver": [],
               "versions": {}} for i in ids}
    if not ids:
        return out
    wanted = {}
    for field, pairs in list(FIELDS.items()) + list(DATES.items()):
        for src, key in pairs:
            wanted[(src, key)] = field
    for k in range(0, len(ids), 900):
        part = ids[k:k + 900]
        q = ",".join("?" * len(part))
        for aid, src, key, value in conn.execute(
                f"SELECT analysis_id, source, key, value FROM pdf_metadata "
                f"WHERE analysis_id IN ({q})", part):
            vk = VERSION_KEYS.get((src, key))
            if vk is not None:
                v = _version_text(value)
                if v:
                    out[aid]["versions"][vk] = v
                continue
            field = wanted.get((src, key))
            if field is None:
                continue
            value = "" if value is None else str(value).strip()
            if field in FIELDS:
                if value and value not in out[aid][field]:
                    out[aid][field].append(value)
            elif value:
                d = (parse_pdf_date(value) if src == "info_dict"
                     else parse_xmp_date(value))
                d["src"] = SOURCE_LABEL.get(src, src)
                out[aid][field].append(d)
    for aid in ids:
        v = out[aid]["versions"]
        eff = version_in_effect(v.get("header"), v.get("catalog"))
        if eff:
            out[aid]["pdfver"] = [eff]
    return out
