"""
Pre-built forensic SQL queries for report generation.

Each report is a dict with:
  - id:          unique identifier
  - name:        display name
  - description: what the report shows
  - query:       SQL query (for simple tabular reports)
  - query_fn:    callable(conn) -> (columns, data) for pivoted reports, or
                 (columns, data, notice) to add a notice at the top
  - columns:     list of column defs (for SQL-based reports)
  - sticky_cols: number of leftmost columns to freeze on scroll

col_type is one of:
  - "text"    : string, filtered by substring match
  - "numeric" : number, filtered by expressions (>5, >=10, <3, 5-10)
  - "date"    : ISO date string, filtered as text
  - "hash"    : hash string, displayed monospace, prefix-match filter
  - "image"   : a data: URI thumbnail, shown as a picture, no filter
"""

import re
from collections import OrderedDict


# ===================================================================
# Pivot functions for metadata reports
# ===================================================================

# Common metadata keys in preferred display order
_META_KEY_ORDER = [
    "Title", "Author", "Subject", "Creator", "Producer",
    "CreationDate", "ModDate", "Keywords",
    "pdf_version_header", "encrypted", "needs_password",
    "PageMode", "PageLayout", "Lang", "Version",
]


def _dates_match(a_raw, b_raw):
    """'TRUE' when two date strings (PDF or XMP format) denote the same
    moment within 60 seconds after conversion to UTC, 'FALSE' when they
    do not, '' when either is missing or unparseable. Values with no
    timezone are taken as UTC, as in the METADATA_MISMATCH check."""
    from pdf_forensics.analysis.doc_checks import parse_pdf_date
    if not a_raw or not b_raw:
        return ""
    a, b = parse_pdf_date(a_raw), parse_pdf_date(b_raw)
    if a is None or b is None:
        return ""
    return "TRUE" if abs((a - b).total_seconds()) <= 60 else "FALSE"


def _info_xmp_pair(values, info_key, xmp_suffix):
    """values: {(source, key): value}. Info value by exact key, XMP value
    by case-insensitive key suffix."""
    info = values.get(("info_dict", info_key))
    xmp = next((v for (src, k), v in values.items()
                if src == "xmp" and str(k).lower().endswith(xmp_suffix)
                and v), None)
    return info, xmp


def _query_metadata_pivoted(conn):
    """
    Pivot pdf_metadata into one row per PDF, one column per
    metadata key. Missing fields show 'nil'.
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT
            a.id, a.pdf_filename, a.pdf_md5, a.total_pages,
            a.pdf_size_bytes, a.analyzed_at,
            m.source, m.key, m.value
        FROM analyses a
        LEFT JOIN pdf_metadata m ON m.analysis_id = a.id
        ORDER BY a.pdf_filename, a.id
    """)
    rows = cur.fetchall()

    # Collect all unique keys and build per-PDF data
    all_keys = OrderedDict()  # (source, key) -> display_label
    pdf_data = OrderedDict()  # analysis_id -> {display_label: value}
    pdf_info = {}             # analysis_id -> (filename, md5, ...)
    pdf_raw = {}              # analysis_id -> {(source, key): value}

    for row in rows:
        aid = row[0]
        if aid not in pdf_info:
            pdf_info[aid] = {
                "Filename": row[1],
                "PDF MD5": row[2],
                "Pages": row[3],
                "Size (bytes)": row[4],
                "Analyzed": row[5],
            }
            pdf_data[aid] = {}

        source = row[6]
        key = row[7]
        value = row[8]

        if source and key:
            # Use source prefix only for non-info_dict to keep
            # common keys clean: "Creator" not "info_dict: Creator"
            if source == "info_dict":
                display = key
            else:
                display = f"{source}: {key}"

            all_keys[(source, key)] = display
            pdf_data[aid][display] = value or ""
            pdf_raw.setdefault(aid, {})[(source, key)] = value

    # Sort keys: preferred order first, then alphabetical
    def key_sort(item):
        sk, dk = item
        source, key = sk
        try:
            idx = _META_KEY_ORDER.index(key)
        except ValueError:
            idx = 999
        return (idx, source, key)

    sorted_keys = sorted(all_keys.items(), key=key_sort)

    # Build columns
    columns = [
        {"name": "Filename",     "label": "Filename",     "col_type": "text"},
        {"name": "Pages",        "label": "Pages",        "col_type": "numeric"},
        {"name": "Size (bytes)", "label": "Size (bytes)", "col_type": "numeric"},
        {"name": "PDF MD5",      "label": "PDF MD5",      "col_type": "hash"},
        {"name": "Analyzed",     "label": "Analyzed",     "col_type": "date"},
        {"name": "CreationDate: Info = XMP",
         "label": "CreationDate: Info = XMP", "col_type": "text"},
        {"name": "ModDate: Info = XMP",
         "label": "ModDate: Info = XMP", "col_type": "text"},
    ]
    meta_col_names = []
    for (source, key), display in sorted_keys:
        columns.append({
            "name": display, "label": display, "col_type": "text"
        })
        meta_col_names.append(display)

    # Build data rows
    data = []
    for aid in pdf_data:
        record = dict(pdf_info[aid])
        raw = pdf_raw.get(aid, {})
        record["CreationDate: Info = XMP"] = _dates_match(
            *_info_xmp_pair(raw, "CreationDate", "createdate"))
        record["ModDate: Info = XMP"] = _dates_match(
            *_info_xmp_pair(raw, "ModDate", "modifydate"))
        for col_name in meta_col_names:
            record[col_name] = pdf_data[aid].get(col_name, "")
        data.append(record)

    return columns, data


def _query_encrypted_files(conn):
    """
    Encrypted files and how they were handled, from the encryption table
    (schema rev 9). One row per encrypted file (the latest record for it).
    Files that were not encrypted are not listed. The successful password
    is shown verbatim: it is part of the forensic record and lets another
    examiner repeat the step. A database analysed before encryption was
    recorded returns an explanatory row rather than an empty table.
    """
    columns = [
        {"name": "Filename",   "label": "Filename",            "col_type": "text"},
        {"name": "Status",     "label": "Status",              "col_type": "text"},
        {"name": "Password",   "label": "Password Used",       "col_type": "text"},
        {"name": "Source",     "label": "Password Source",     "col_type": "text"},
        {"name": "Scheme",     "label": "Encryption",          "col_type": "text"},
        {"name": "Attempts",   "label": "Passwords Tried",     "col_type": "numeric"},
        {"name": "PDF MD5",    "label": "PDF MD5",             "col_type": "hash"},
        {"name": "Copies",     "label": "Files with this MD5", "col_type": "numeric"},
        {"name": "Path",       "label": "Path",                "col_type": "text"},
    ]
    blank = {c["name"]: "" for c in columns}
    has = conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                       "AND name='encryption'").fetchone()
    if not has:
        r = dict(blank); r["Filename"] = "Not available"
        r["Status"] = ("This database was analysed before encrypted files "
                       "were recorded (build 2026-10-13). Re-run the "
                       "analysis with a password list to produce this "
                       "report.")
        return columns, [r]
    rows = conn.execute("""
        SELECT e.pdf_filename, e.pdf_path, e.pdf_md5, e.opened, e.password,
               e.password_source, e.scheme, e.attempts
        FROM encryption e
        JOIN (SELECT pdf_path, MAX(id) AS mid FROM encryption
              WHERE is_encrypted = 1 GROUP BY pdf_path) last
          ON last.mid = e.id
        ORDER BY e.opened ASC, e.pdf_md5, e.pdf_filename
    """).fetchall()
    if not rows:
        r = dict(blank); r["Filename"] = "None"
        r["Status"] = ("No encrypted files are recorded in this database.")
        return columns, [r]
    # Identical copies are grouped (build 2026-11-23): rows of one MD5 are
    # together, each says how many files share it, and the notice gives
    # the number of distinct documents.
    from collections import Counter
    copies = Counter(r[2] for r in rows if r[2])
    data = []
    for fn_, path, md5, opened, pw, src, scheme, attempts in rows:
        row = dict(blank)
        if not opened:
            if src and "no password list" in src:
                status = ("NOT OPENED \u2014 password required; no password "
                          "list was supplied")
            else:
                status = ("NOT OPENED \u2014 no supplied password worked"
                          + (f" ({src})" if src else ""))
            pw_disp, src_disp = "", (src or "")
        elif pw == "":
            status = "Opened with no password (permissions-only encryption)"
            pw_disp, src_disp = "(none required)", "empty password"
        else:
            status = "Opened with a supplied password"
            pw_disp, src_disp = pw, (src or "")
        row.update({"Filename": fn_, "Status": status, "Password": pw_disp,
                    "Source": src_disp, "Scheme": scheme or "",
                    "Attempts": attempts if attempts is not None else "",
                    "PDF MD5": md5 or "",
                    "Copies": copies.get(md5, "") if md5 else "",
                    "Path": path})
        data.append(row)
    locked = [r for r in rows if not r[3]]
    opened = [r for r in rows if r[3]]

    def _distinct(rs):
        known = {r[2] for r in rs if r[2]}
        return len(known) + sum(1 for r in rs if not r[2])
    notice = (f"{len(rows)} encrypted file(s), {_distinct(rows)} distinct "
              f"document(s) by MD5: {len(opened)} opened "
              f"({_distinct(opened)} distinct), {len(locked)} not opened "
              f"({_distinct(locked)} distinct).")
    return columns, data, notice


def _query_removed_between_versions(conn):
    """Images in a prior version of a document that are not in its current
    version (1.4.0, build 2026-12-08f). Every placement in the database is
    read, so the report covers every document, whatever any graph shows.
    One row per document and image. "The same image" means identical image
    data (MD5): a picture re-saved between versions counts as removed and
    replaced."""
    columns = [
        {"name": "Thumbnail", "label": "Image",                "col_type": "image"},
        {"name": "Document",  "label": "Document",             "col_type": "text"},
        {"name": "Versions",  "label": "In prior version(s)",  "col_type": "text"},
        {"name": "Pages",     "label": "Pages (version: page)", "col_type": "text"},
        {"name": "Image MD5", "label": "Image MD5",            "col_type": "hash"},
        {"name": "Format",    "label": "Format",               "col_type": "text"},
        {"name": "Size",      "label": "Dimensions",           "col_type": "text"},
        {"name": "Elsewhere", "label": "Other documents with this image", "col_type": "numeric"},
        {"name": "PDF MD5",   "label": "Document MD5",         "col_type": "hash"},
        {"name": "Path",      "label": "Path",                 "col_type": "text"},
    ]
    blank = {c["name"]: "" for c in columns}
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    if "source_analysis_id" not in cols or not conn.execute(
            "SELECT 1 FROM analyses WHERE source_analysis_id IS NOT NULL "
            "LIMIT 1").fetchone():
        r = dict(blank); r["Document"] = "None"
        r["Versions"] = ("No prior versions are recorded in this database "
                         "(analyse with prior versions extracted to produce "
                         "this report).")
        return columns, [r]
    # every (document, image) placement, with the current document of its
    # lineage and its version number (None for the current version)
    rows = conn.execute("""
        SELECT COALESCE(a.source_analysis_id, a.id) AS root,
               a.version_number, idata.md5_hash, p.page_number
        FROM images i
        JOIN image_data idata ON idata.id = i.image_data_id
        JOIN pages p          ON p.id = i.page_id
        JOIN analyses a       ON a.id = p.analysis_id
    """).fetchall()
    current, prior, lineages = {}, {}, {}
    for root, ver, md5, page in rows:
        lineages.setdefault(md5, set()).add(root)
        if ver is None:
            current.setdefault(root, set()).add(md5)
        else:
            prior.setdefault((root, md5), []).append((ver, page))
    found = [(root, md5, places) for (root, md5), places in prior.items()
             if md5 not in current.get(root, set())]
    if not found:
        r = dict(blank); r["Document"] = "None"
        r["Versions"] = ("No image in a prior version is missing from the "
                         "current version of its document.")
        return columns, [r], ("Checked every prior version recorded in "
                              "this database.")
    roots = sorted({f[0] for f in found})
    docs = {}
    for k in range(0, len(roots), 900):
        part = roots[k:k + 900]
        q = ",".join("?" * len(part))
        for aid, name, md5, path in conn.execute(
                f"SELECT id, pdf_filename, pdf_md5, pdf_path FROM analyses "
                f"WHERE id IN ({q})", part):
            docs[aid] = (name, md5, path)
    from pdf_forensics.graph.thumbnails import make_thumbnail_data_uri
    img_cache = {}

    def _image(md5):
        if md5 not in img_cache:
            r = conn.execute(
                "SELECT image_bytes, format_ext, width_px, height_px "
                "FROM image_data WHERE md5_hash = ? AND image_bytes IS NOT "
                "NULL LIMIT 1", (md5,)).fetchone()
            if r is None:
                r = conn.execute(
                    "SELECT NULL, format_ext, width_px, height_px FROM "
                    "image_data WHERE md5_hash = ? LIMIT 1", (md5,)).fetchone()
            thumb = ""
            if r and r[0]:
                try:
                    t = make_thumbnail_data_uri(r[0], r[1], r[2], r[3])
                    thumb = t[0] if t else ""
                except Exception:
                    thumb = ""
            img_cache[md5] = (thumb, (r[1] or "") if r else "",
                              f"{r[2]} \u00d7 {r[3]}" if r and r[2] else "")
        return img_cache[md5]

    found.sort(key=lambda f: ((docs.get(f[0], ("",))[0] or "").lower(),
                              f[0], f[1]))
    data = []
    for root, md5, places in found:
        name, dmd5, path = docs.get(root, ("", "", ""))
        vers = sorted({v for v, _ in places})
        pages = "; ".join(f"v{v}: p.{pg}" for v, pg in sorted(set(places)))
        thumb, fmt, size = _image(md5)
        row = dict(blank)
        row.update({"Thumbnail": thumb, "Document": name,
                    "Versions": ", ".join(str(v) for v in vers),
                    "Pages": pages, "Image MD5": md5, "Format": fmt,
                    "Size": size,
                    "Elsewhere": len(lineages.get(md5, set()) - {root}),
                    "PDF MD5": dmd5 or "", "Path": path or ""})
        data.append(row)
    notice = (f"{len(found)} image(s) in {len(roots)} document(s) are in a "
              f"prior version but not in the current version. The same "
              f"image means identical image data (MD5): a picture re-saved "
              f"between versions is listed as removed (and its replacement "
              f"is new in the current version). Prior versions and current "
              f"versions are compared as recorded in this database.")
    return columns, data, notice


DOC_COMPARISON_MAX_ROWS = 10000


def _query_doc_comparison(conn, max_rows=None):
    """Pairs of documents that share images, most shared first (build
    2026-11-20b).

    The SQL before this paired every placement of an image with every
    other placement of it, which grows with the square of how often an
    image is used; it now pairs documents (each document's distinct
    images once): the same rows, 15 to 20 times faster on a synthetic
    test. With many documents, one image they all carry (a letterhead
    logo, say) makes every pair of them share it: 12,746 documents would
    give about 81 million pairs, too many for a report. So the pairs are
    read in one pass, keeping only the max_rows sharing the most images
    (ties: in document order); the report lists those and states the
    total. Returns (columns, data, notice)."""
    import heapq
    if max_rows is None:
        max_rows = DOC_COMPARISON_MAX_ROWS
    cur = conn.cursor()
    cur.execute("""
        WITH placed AS (
            SELECT DISTINCT p.analysis_id AS aid, d.md5_hash AS md5
            FROM images i
            JOIN pages p      ON p.id = i.page_id
            JOIN image_data d ON d.id = i.image_data_id
        )
        SELECT x1.aid, x2.aid, COUNT(*)
        FROM placed x1
        JOIN placed x2 ON x2.md5 = x1.md5 AND x2.aid > x1.aid
        GROUP BY x1.aid, x2.aid
    """)
    total = 0
    top = []            # heap of (count, -a1, -a2): the smallest is first
    while True:
        chunk = cur.fetchmany(50000)
        if not chunk:
            break
        for a1, a2, n in chunk:
            total += 1
            key = (n, -a1, -a2)
            if len(top) < max_rows:
                heapq.heappush(top, key)
            elif key > top[0]:
                heapq.heapreplace(top, key)
    best = sorted(top, reverse=True)
    names = {}
    ids = {-k[1] for k in best} | {-k[2] for k in best}
    for aid, name in conn.execute(
            "SELECT id, pdf_filename FROM analyses").fetchall():
        if aid in ids:
            names[aid] = name
    columns = [
        {"name": "Document A", "label": "Document A", "col_type": "text"},
        {"name": "Document B", "label": "Document B", "col_type": "text"},
        {"name": "Shared Images", "label": "Shared Images",
         "col_type": "numeric"},
    ]
    data = [{"Document A": names.get(-a1, ""),
             "Document B": names.get(-a2, ""),
             "Shared Images": n} for n, a1, a2 in best]
    notice = None
    if total > len(data):
        notice = (f"Showing the {len(data):,} pairs of documents that share "
                  f"the most images, of {total:,} pairs that share at least "
                  f"one. The rest are not listed: with this many documents, "
                  f"images they nearly all carry (such as a logo) make "
                  f"almost every pair share something. The Cross-Document "
                  f"report lists every shared image and the documents it "
                  f"appears in.")
    return columns, data, notice


def _query_duplicate_submissions(conn):
    """
    Files submitted more than once, from the submissions record:
      * Same content, different name: byte-identical files (same MD5)
        submitted under two or more different filenames.
      * Same name, different content: files whose names match once a
        leading reference such as "[001.2]" is ignored, but whose content
        differs (different MD5).
    Prior versions extracted by the tool are excluded (they are not
    submissions). A database analysed before submissions were recorded
    returns an explanatory row rather than an empty (misleading) table.
    """
    columns = [
        {"name": "Pattern",      "label": "Pattern",      "col_type": "text"},
        {"name": "Group",        "label": "Group",        "col_type": "text"},
        {"name": "Filename",     "label": "Filename",     "col_type": "text"},
        {"name": "Outcome",      "label": "Outcome",      "col_type": "text"},
        {"name": "Identical To", "label": "Identical To", "col_type": "text"},
        {"name": "PDF MD5",      "label": "PDF MD5",      "col_type": "hash"},
        {"name": "Size",         "label": "Size (bytes)", "col_type": "numeric"},
        {"name": "Path",         "label": "Path",         "col_type": "text"},
    ]
    blank = {c["name"]: "" for c in columns}

    def note(msg):
        row = dict(blank)
        row["Pattern"] = "Not available"
        row["Group"] = msg
        return columns, [row]

    has = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name='submissions'").fetchone()
    if not has:
        return note("This database was analysed before submitted files "
                    "were recorded (build 2026-10-08). Re-run the analysis "
                    "to produce this report.")
    rows = conn.execute("""
        SELECT pdf_filename, pdf_path, name_key, pdf_md5, pdf_size,
               outcome, duplicate_of
        FROM submissions
        WHERE is_version = 0 AND pdf_md5 IS NOT NULL
          AND outcome IN ('analysed', 'duplicate')
        ORDER BY id
    """).fetchall()
    if not rows:
        return note("No submitted files are recorded in this database "
                    "(it was analysed before submitted files were "
                    "recorded). Re-run the analysis to produce this "
                    "report.")

    # One entry per distinct (filename, MD5): re-running the same file
    # is not a duplicate submission.
    seen = {}
    for r in rows:
        key = (r[0], r[3])
        if key not in seen:
            seen[key] = {"Filename": r[0], "Path": r[1], "name_key": r[2],
                         "PDF MD5": r[3], "Size": r[4], "outcome": r[5],
                         "Identical To": r[6] or ""}
    files = list(seen.values())

    def outcome_label(f):
        return ("Analysed" if f["outcome"] == "analysed"
                else "Not re-analysed (identical copy)")

    data = []
    by_md5 = {}
    for f in files:
        by_md5.setdefault(f["PDF MD5"], []).append(f)
    for md5, grp in sorted(by_md5.items(),
                           key=lambda kv: sorted(x["Filename"]
                                                 for x in kv[1])[0]):
        if len({f["Filename"] for f in grp}) < 2:
            continue
        label = f"{len(grp)} files, MD5 {md5[:12]}\u2026"
        for f in sorted(grp, key=lambda x: x["Filename"]):
            row = dict(blank)
            row.update({"Pattern": "Same content, different name",
                        "Group": label, "Filename": f["Filename"],
                        "Outcome": outcome_label(f),
                        "Identical To": f["Identical To"],
                        "PDF MD5": f["PDF MD5"], "Size": f["Size"],
                        "Path": f["Path"]})
            data.append(row)

    by_name = {}
    for f in files:
        by_name.setdefault(f["name_key"], []).append(f)
    for nk, grp in sorted(by_name.items()):
        if len({f["PDF MD5"] for f in grp}) < 2:
            continue
        variants = len({f["PDF MD5"] for f in grp})
        label = f"\u201c{nk}\u201d \u2014 {variants} different contents"
        for f in sorted(grp, key=lambda x: (x["PDF MD5"], x["Filename"])):
            row = dict(blank)
            row.update({"Pattern": "Same name, different content",
                        "Group": label, "Filename": f["Filename"],
                        "Outcome": outcome_label(f),
                        "Identical To": f["Identical To"],
                        "PDF MD5": f["PDF MD5"], "Size": f["Size"],
                        "Path": f["Path"]})
            data.append(row)
    return columns, data


def _query_exif_pivoted(conn):
    """
    Pivot image_metadata into one row per unique image, one column
    per metadata key. Missing fields show 'nil'.
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id_tbl.md5_hash,
            id_tbl.format_ext,
            id_tbl.width_px,
            id_tbl.height_px,
            GROUP_CONCAT(DISTINCT a.pdf_filename) AS filenames,
            im.source,
            im.key,
            im.value
        FROM image_metadata im
        JOIN image_data id_tbl ON id_tbl.id = im.image_data_id
        JOIN analyses a        ON a.id = id_tbl.analysis_id
        GROUP BY id_tbl.md5_hash, im.source, im.key
        ORDER BY id_tbl.md5_hash, im.source, im.key
    """)
    rows = cur.fetchall()

    if not rows:
        columns = [
            {"name": "Image MD5", "label": "Image MD5", "col_type": "hash"},
            {"name": "Format",    "label": "Format",    "col_type": "text"},
            {"name": "Found In",  "label": "Found In",  "col_type": "text"},
        ]
        return columns, []

    # Collect unique keys and per-image data
    all_keys = OrderedDict()
    img_data = OrderedDict()
    img_info = {}

    for row in rows:
        md5 = row[0]
        if md5 not in img_info:
            img_info[md5] = {
                "Image MD5": md5,
                "Format": row[1] or "",
                "Width": row[2] or "",
                "Height": row[3] or "",
                "Found In": row[4] or "",
            }
            img_data[md5] = {}

        source = row[5]
        key = row[6]
        value = row[7]

        if source and key:
            if source == "exif":
                display = key
            else:
                display = f"{source}: {key}"
            all_keys[(source, key)] = display
            img_data[md5][display] = value or ""

    sorted_keys = sorted(all_keys.items(),
                         key=lambda x: (x[0][0], x[0][1]))

    columns = [
        {"name": "Image MD5", "label": "Image MD5", "col_type": "hash"},
        {"name": "Format",    "label": "Format",    "col_type": "text"},
        {"name": "Width",     "label": "Width",     "col_type": "numeric"},
        {"name": "Height",    "label": "Height",    "col_type": "numeric"},
        {"name": "Found In",  "label": "Found In",  "col_type": "text"},
    ]
    meta_col_names = []
    for (source, key), display in sorted_keys:
        columns.append({
            "name": display, "label": display, "col_type": "text"
        })
        meta_col_names.append(display)

    data = []
    for md5 in img_data:
        record = dict(img_info[md5])
        for col_name in meta_col_names:
            record[col_name] = img_data[md5].get(col_name, "")
        data.append(record)

    return columns, data


# ===================================================================
# Report definitions
# ===================================================================

def _rev_number(label):
    m = re.match(r"revision (\d+)", label or "")
    return int(m.group(1)) if m else None


def _span_includes(span, n):
    """Whether a revision label or a 1.1.0-style span ("revision 2 to
    current", "revision 2 to revision 3") includes revision n."""
    span = span or ""
    if " to " not in span:
        return _rev_number(span) == n
    a, b = span.split(" to ", 1)
    lo = _rev_number(a)
    hi = None if b.strip() == "current" else _rev_number(b)
    if lo is None:
        return False
    return lo <= n and (hi is None or n <= hi)


def _query_timeline(conn):
    """Timeline Analysis: for each submitted document, a SUMMARY row (the
    verdict and the revisions examined) followed by every timestamp of
    every revision in chronological (UTC) order. Each prior version gets
    its own section listing the timestamps of its revision, as checked
    within its parent's timeline."""
    cur = conn.cursor()
    docs = cur.execute("""
        SELECT a.id, a.pdf_filename, a.pdf_md5, a.version_number,
               a.source_analysis_id
        FROM analyses a ORDER BY a.pdf_filename, a.id
    """).fetchall()
    have_table = cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name='timeline_events'").fetchone() is not None
    by_id = {d[0]: d for d in docs}
    # Prior-version filenames by (parent id, version number).
    vname = {(d[4], d[3]): d[1] for d in docs if d[3] is not None}
    columns = [
        {"name": "Filename", "label": "Filename", "col_type": "text"},
        {"name": "#", "label": "#", "col_type": "numeric"},
        {"name": "Status", "label": "Status", "col_type": "text"},
        # The raw value sits immediately before its decoded UTC value, so
        # each conversion can be checked at a glance.
        {"name": "Raw value", "label": "Raw value", "col_type": "text"},
        {"name": "UTC", "label": "UTC (normalised)", "col_type": "text"},
        {"name": "Revision", "label": "Revision", "col_type": "text"},
        {"name": "Timezone", "label": "Timezone in source", "col_type": "text"},
        {"name": "Category", "label": "Category", "col_type": "text"},
        {"name": "Source", "label": "Source", "col_type": "text"},
        {"name": "Field", "label": "Field", "col_type": "text"},
        {"name": "Issue", "label": "Issue", "col_type": "text"},
        # v1.4.1: what flagged it, how far apart the two dates are, and
        # whether a missing timezone could explain it
        {"name": "Check", "label": "Check", "col_type": "text"},
        {"name": "Gap", "label": "Gap (hours)", "col_type": "numeric"},
        {"name": "Offset", "label": "Time zone could explain",
         "col_type": "text"},
        {"name": "Object", "label": "Object (for validation)", "col_type": "text"},
        {"name": "PDF MD5", "label": "PDF MD5", "col_type": "hash"},
    ]
    tl_cols = ({r[1] for r in cur.execute("PRAGMA table_info(timeline_events)")}
               if have_table else set())
    has_checks = "check_codes" in tl_cols

    def rows_for(aid):
        if not have_table:
            return None, []
        extra = (", check_codes, gap_hours, possible_offset" if has_checks
                 else ", NULL, NULL, NULL")
        rows = cur.execute(f"""
            SELECT seq, revisions, category, source, field, obj_ref,
                   raw_value, timezone, utc, status, issue{extra}
            FROM timeline_events WHERE analysis_id = ? ORDER BY seq
        """, (aid,)).fetchall()
        meta = next((r for r in rows if r[9] == "META"), None)
        return meta, [r for r in rows if r[9] != "META"]

    def rev_label(parent_id, label):
        n = _rev_number(label)
        if n is not None and (parent_id, n) in vname and " to " not in label:
            return re.sub(r"^(revision \d+)",
                          lambda m: f"{m.group(1)} ({vname[(parent_id, n)]})",
                          label, count=1)
        return label

    def summary(fname, md5, status, msg):
        return {"Filename": fname, "#": 0, "Status": status, "UTC": "",
                "Revision": "", "Timezone": "", "Raw value": "",
                "Category": "", "Source": "SUMMARY", "Field": "",
                "Issue": msg, "Check": "", "Gap": "", "Offset": "",
                "Object": "", "PDF MD5": md5}

    from pdf_forensics.analysis.timeline import CHECKS as _CHECKS
    from pdf_forensics.analysis.timeline import REVIEW_CHECKS as _REVIEW

    def review_only(r):
        """A FLAGGED row whose every check is for review only (1.4.1,
        build 2026-12-18c): listed, but not counted in the verdict."""
        return (r[9] == "FLAGGED" and r[11] is not None
                and all(c in _REVIEW for c in r[11].split("; ")))

    def review_note(rs):
        n = sum(1 for r in rs if review_only(r))
        return (f" {n} timestamp(s) flagged for review only (a photo taken "
                f"after the document was created, before its last "
                f"modification); these do not make the timeline "
                f"inconsistent." if n else "")

    def check_cols(st, codes, gap, offset):
        """Check, Gap and Offset cells of a flagged timestamp."""
        if st != "FLAGGED":
            return "", "", ""
        if codes is None:
            return ("not recorded (analysed before v1.4.1)", "", "")
        names = "; ".join(_CHECKS.get(c, c) for c in codes.split("; "))
        g = "" if gap is None else round(float(gap), 2)
        o = "" if offset is None else ("Yes" if offset else "No")
        return names, g, o

    def row(fname, md5, parent_id, r, seq=None):
        (s_, revisions, cat, src, field, obj, raw, tz, utc, st, issue,
         codes, gap, offset) = r
        ck, g, o = check_cols(st, codes, gap, offset)
        return {"Filename": fname, "#": seq if seq is not None else s_,
                "Status": st, "UTC": utc or "",
                "Revision": rev_label(parent_id, revisions),
                "Timezone": tz, "Raw value": raw or "", "Category": cat,
                "Source": src, "Field": field, "Issue": issue or "",
                "Check": ck, "Gap": g, "Offset": o,
                "Object": obj or "", "PDF MD5": md5}

    def notes(rows):
        assumed = sum(1 for r in rows if r[7] == "none (assumed UTC)")
        unparse = sum(1 for r in rows if r[9] == "UNPARSEABLE")
        extra = []
        if assumed:
            extra.append(f"{assumed} carry no timezone and were assumed to "
                         f"be UTC")
        if unparse:
            extra.append(f"{unparse} could not be parsed and are listed last")
        return (" " + "; ".join(extra).capitalize() + ".") if extra else ""

    data = []
    for aid, fname, md5, vnum, parent_id in docs:
        if vnum is not None:
            pmeta, prow = rows_for(parent_id) if parent_id else (None, [])
            pname = by_id[parent_id][1] if parent_id in by_id else "its submitted file"
            mine = [r for r in prow if _span_includes(r[1], vnum)]
            if not mine:
                data.append(summary(fname, md5, "NOT AVAILABLE",
                    f"Prior version {vnum} of {pname}: no timestamps were "
                    f"recorded for revision {vnum} (it could not be opened, "
                    f"or the parent was analysed before version 1.1.0)."))
                continue
            flagged = [r for r in mine if r[9] == "FLAGGED"
                       and not review_only(r)]
            st = "INCONSISTENT" if flagged else "CONSISTENT"
            msg = (f"Prior version {vnum} of {pname} (revision {vnum} in "
                   f"its timeline): {len(mine)} timestamp(s), checked "
                   f"within the parent's timeline; "
                   + (f"{len(flagged)} flagged." if flagged
                      else "all in chronological order.")
                   + review_note(mine) + notes(mine)
                   + " The parent's section shows the full timeline.")
            data.append(summary(fname, md5, st, msg))
            for k, r in enumerate(mine, 1):
                data.append(row(fname, md5, parent_id, r, seq=k))
            continue
        meta, rows = rows_for(aid)
        if not rows:
            data.append(summary(fname, md5, "NOT AVAILABLE",
                "No timeline was recorded for this document. Documents "
                "analysed before version 1.1.0 have none; re-analyse to "
                "build it."))
            continue
        flagged = [r for r in rows if r[9] == "FLAGGED"
                   and not review_only(r)]
        unparse = sum(1 for r in rows if r[9] == "UNPARSEABLE")
        revs = [x.strip() for x in (meta[1] if meta else "").split(",") if x.strip()]
        cover = (f" across {len(revs)} revision(s): "
                 + ", ".join(rev_label(aid, x) for x in revs) + "."
                 if revs else ".")
        if flagged:
            st = "INCONSISTENT"
            msg = (f"{len(flagged)} of {len(rows)} timestamp(s) are out of "
                   f"chronological order (marked FLAGGED){cover}")
        else:
            st = "CONSISTENT"
            msg = (f"All {len(rows) - unparse} timestamp(s) are in "
                   f"chronological order{cover}")
        msg += review_note(rows) + notes(rows)
        if meta and meta[10]:
            msg += " " + " ".join(n.rstrip(".") + "." for n in meta[10].split("\n"))
        data.append(summary(fname, md5, st, msg))
        for r in rows:
            data.append(row(fname, md5, aid, r))
    return columns, data


REPORTS = [

    # -----------------------------------------------------------------
    # 1. Metadata Report (pivoted — one row per PDF)
    # -----------------------------------------------------------------
    {
        "id": "metadata",
        "name": "PDF Metadata",
        "description":
            "One row per analyzed PDF with all metadata fields as "
            "columns. Missing fields show 'nil'. Scroll right to "
            "see all columns; the Filename column stays visible.",
        "query_fn": _query_metadata_pivoted,
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 2. Cross-Document Image Reuse
    # -----------------------------------------------------------------
    {
        "id": "cross_document",
        "name": "Cross-Document Image Reuse",
        "description":
            "Images that appear in more than one analyzed document. "
            "Each row is a unique image with the list of documents "
            "and pages where it was found.",
        "query": """
            SELECT
                id_tbl.md5_hash           AS "Image MD5",
                id_tbl.format_ext         AS "Format",
                id_tbl.width_px           AS "Width",
                id_tbl.height_px          AS "Height",
                COUNT(DISTINCT a.id)      AS "Documents",
                COUNT(DISTINCT p.id)      AS "Pages",
                COUNT(*)                  AS "Placements",
                GROUP_CONCAT(DISTINCT a.pdf_filename)
                                          AS "Found In",
                MAX(i.risk_score)         AS "Max Risk"
            FROM images i
            JOIN pages p        ON p.id = i.page_id
            JOIN analyses a     ON a.id = p.analysis_id
            JOIN image_data id_tbl ON id_tbl.id = i.image_data_id
            GROUP BY id_tbl.md5_hash
            HAVING COUNT(DISTINCT a.id) > 1
            ORDER BY COUNT(DISTINCT a.id) DESC, MAX(i.risk_score) DESC
        """,
        "columns": [
            {"name": "Image MD5",  "label": "Image MD5",  "col_type": "hash"},
            {"name": "Format",     "label": "Format",     "col_type": "text"},
            {"name": "Width",      "label": "Width (px)", "col_type": "numeric"},
            {"name": "Height",     "label": "Height (px)","col_type": "numeric"},
            {"name": "Documents",  "label": "Documents",  "col_type": "numeric"},
            {"name": "Pages",      "label": "Pages",      "col_type": "numeric"},
            {"name": "Placements", "label": "Placements", "col_type": "numeric"},
            {"name": "Found In",   "label": "Found In",   "col_type": "text"},
            {"name": "Max Risk",   "label": "Max Risk",   "col_type": "numeric"},
        ],
    },

    # -----------------------------------------------------------------
    # 3. High-Risk Images
    # -----------------------------------------------------------------
    {
        "id": "high_risk",
        "name": "High-Risk Images",
        "description":
            "All image placements with a non-zero risk score, "
            "sorted by score descending. Shows which specific "
            "findings contributed to each image's risk rating.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                i.label              AS "Label",
                i.risk_score         AS "Risk Score",
                id_tbl.md5_hash      AS "Image MD5",
                id_tbl.format_ext    AS "Format",
                id_tbl.width_px      AS "Width",
                id_tbl.height_px     AS "Height",
                COALESCE(
                    GROUP_CONCAT(DISTINCT ft.code), ''
                )                    AS "Finding Types"
            FROM images i
            JOIN pages p        ON p.id = i.page_id
            JOIN analyses a     ON a.id = p.analysis_id
            LEFT JOIN image_data id_tbl ON id_tbl.id = i.image_data_id
            LEFT JOIN finding_images fi ON fi.image_id = i.id
            LEFT JOIN findings f        ON f.id = fi.finding_id
            LEFT JOIN finding_types ft  ON ft.id = f.finding_type_id
            WHERE i.risk_score > 0
            GROUP BY i.id
            ORDER BY i.risk_score DESC, a.pdf_filename, p.page_number
        """,
        "columns": [
            {"name": "Filename",      "label": "Filename",      "col_type": "text"},
            {"name": "Page",          "label": "Page",          "col_type": "numeric"},
            {"name": "Label",         "label": "Label",         "col_type": "text"},
            {"name": "Risk Score",    "label": "Risk Score",    "col_type": "numeric"},
            {"name": "Image MD5",     "label": "Image MD5",     "col_type": "hash"},
            {"name": "Format",        "label": "Format",        "col_type": "text"},
            {"name": "Width",         "label": "Width (px)",    "col_type": "numeric"},
            {"name": "Height",        "label": "Height (px)",   "col_type": "numeric"},
            {"name": "Finding Types", "label": "Finding Types", "col_type": "text"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 4. Manipulation Detail
    # -----------------------------------------------------------------
    {
        "id": "manipulation_detail",
        "name": "Manipulation Detail",
        "description":
            "Every finding detected across all analyzed documents, "
            "with full detail text. Group or filter by finding type "
            "to focus on specific manipulation indicators.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                ft.code              AS "Type",
                ft.severity          AS "Severity",
                f.detail             AS "Detail",
                COALESCE(
                    GROUP_CONCAT(DISTINCT i.label), ''
                )                    AS "Images",
                COALESCE(f.obj_locator, '') AS "Object / Stream",
                a.pdf_md5            AS "PDF MD5"
            FROM findings f
            JOIN finding_types ft  ON ft.id = f.finding_type_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            LEFT JOIN finding_images fi ON fi.finding_id = f.id
            LEFT JOIN images i          ON i.id = fi.image_id
            GROUP BY f.id
            ORDER BY a.pdf_filename, p.page_number, ft.severity DESC
        """,
        "columns": [
            {"name": "Filename",  "label": "Filename",  "col_type": "text"},
            {"name": "Page",      "label": "Page",      "col_type": "numeric"},
            {"name": "Type",      "label": "Type",      "col_type": "text"},
            {"name": "Severity",  "label": "Severity",  "col_type": "text"},
            {"name": "Detail",    "label": "Detail",    "col_type": "text"},
            {"name": "Images",    "label": "Images",    "col_type": "text"},
            {"name": "Object / Stream", "label": "Object / Stream (for validation)", "col_type": "text"},
            {"name": "PDF MD5",   "label": "PDF MD5",   "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 5. Incremental Updates
    # -----------------------------------------------------------------
    {
        "id": "incremental_updates",
        "name": "Incremental Updates (%%EOF Analysis)",
        "description":
            "Documents with multiple %%EOF markers, indicating "
            "post-creation modifications via incremental save. "
            "Linearized (web-optimized) files carry two markers by "
            "specification, so linearized files appear here only with "
            "three or more; the Linearized column shows each file's "
            "detected state ('indeterminate' if the file head could "
            "not be read). The Editing Tool Identified column names a "
            "tool that marks its own updates: ExifTool ends each update "
            "with a %EndExifToolUpdate comment (see the EXIFTOOL_EDIT "
            "finding for the original file length).",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                a.pdf_size_bytes     AS "File Size",
                COUNT(v.id)          AS "Versions",
                COALESCE((
                    SELECT m.value FROM pdf_metadata m
                    WHERE m.analysis_id = a.id
                      AND m.source = 'catalog'
                      AND m.key = 'linearized'
                ), 'unknown')        AS "Linearized",
                MIN(v.eof_offset)    AS "First EOF Offset",
                MAX(v.eof_offset)    AS "Last EOF Offset",
                COALESCE((
                    SELECT 'ExifTool (update marker present)'
                    FROM findings f
                    JOIN finding_types ft ON ft.id = f.finding_type_id
                    JOIN pages p ON p.id = f.page_id
                    WHERE p.analysis_id = a.id AND ft.code = 'EXIFTOOL_EDIT'
                    LIMIT 1), '') AS "Editing Tool",
                a.pdf_md5            AS "PDF MD5",
                a.analyzed_at        AS "Analyzed"
            FROM pdf_versions v
            JOIN analyses a ON a.id = v.analysis_id
            GROUP BY a.id
            HAVING COUNT(v.id) > 1
               AND NOT (COUNT(v.id) = 2 AND COALESCE((
                    SELECT m.value FROM pdf_metadata m
                    WHERE m.analysis_id = a.id
                      AND m.source = 'catalog'
                      AND m.key = 'linearized'
                ), '') = 'True')
            ORDER BY COUNT(v.id) DESC
        """,
        "columns": [
            {"name": "Filename",         "label": "Filename",         "col_type": "text"},
            {"name": "File Size",        "label": "File Size (bytes)","col_type": "numeric"},
            {"name": "Versions",         "label": "Versions",         "col_type": "numeric"},
            {"name": "Linearized",       "label": "Linearized",       "col_type": "text"},
            {"name": "First EOF Offset", "label": "First EOF",        "col_type": "numeric"},
            {"name": "Last EOF Offset",  "label": "Last EOF",         "col_type": "numeric"},
            {"name": "Editing Tool",     "label": "Editing Tool Identified", "col_type": "text"},
            {"name": "PDF MD5",          "label": "PDF MD5",          "col_type": "hash"},
            {"name": "Analyzed",         "label": "Analyzed",         "col_type": "date"},
        ],
    },

    # -----------------------------------------------------------------
    # 6. EXIF & GPS (pivoted — one row per image)
    # -----------------------------------------------------------------
    {
        "id": "exif_gps",
        "name": "EXIF & GPS Data",
        "description":
            "One row per unique image with all EXIF/GPS metadata "
            "as columns. Missing fields show 'nil'. GPS data in a "
            "supposedly scanned document or mismatched camera models "
            "are forensic indicators. Scroll right for all fields.",
        "query_fn": _query_exif_pivoted,
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 7. Creator / Producer Analysis
    # -----------------------------------------------------------------
    {
        "id": "creator_producer",
        "name": "Creator / Producer Analysis",
        "description":
            "One row per document showing Creator, Producer, and "
            "dates. Mismatches within related documents suggest "
            "different software was used.",
        "query": """
            SELECT
                a.pdf_filename   AS "Filename",
                MAX(CASE WHEN m.key = 'Creator'  THEN m.value END)
                                 AS "Creator",
                MAX(CASE WHEN m.key = 'Producer' THEN m.value END)
                                 AS "Producer",
                MAX(CASE WHEN m.key = 'CreationDate' THEN m.value END)
                                 AS "Created",
                MAX(CASE WHEN m.key = 'ModDate' THEN m.value END)
                                 AS "Modified",
                a.total_pages    AS "Pages",
                a.pdf_md5        AS "PDF MD5"
            FROM analyses a
            LEFT JOIN pdf_metadata m
                ON m.analysis_id = a.id AND m.source = 'info_dict'
            GROUP BY a.id
            ORDER BY
                MAX(CASE WHEN m.key = 'Creator' THEN m.value END),
                MAX(CASE WHEN m.key = 'Producer' THEN m.value END)
        """,
        "columns": [
            {"name": "Filename",  "label": "Filename",  "col_type": "text"},
            {"name": "Creator",   "label": "Creator",   "col_type": "text"},
            {"name": "Producer",  "label": "Producer",  "col_type": "text"},
            {"name": "Created",   "label": "Created",   "col_type": "text"},
            {"name": "Modified",  "label": "Modified",  "col_type": "text"},
            {"name": "Pages",     "label": "Pages",     "col_type": "numeric"},
            {"name": "PDF MD5",   "label": "PDF MD5",   "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 8. Document Comparison Matrix
    # -----------------------------------------------------------------
    {
        "id": "doc_comparison",
        "name": "Document Comparison Matrix",
        "description":
            "Pairs of documents that share one or more images.",
        # Build 2026-11-20b: computed by _query_doc_comparison (pairs of
        # documents, not of placements; at most DOC_COMPARISON_MAX_ROWS
        # listed, with the total stated).
        "query_fn": _query_doc_comparison,
        "columns": [
            {"name": "Document A",    "label": "Document A",    "col_type": "text"},
            {"name": "Document B",    "label": "Document B",    "col_type": "text"},
            {"name": "Shared Images", "label": "Shared Images", "col_type": "numeric"},
        ],
    },

    # -----------------------------------------------------------------
    # 9. Off-Page Images
    # -----------------------------------------------------------------
    {
        "id": "offpage",
        "name": "Off-Page Images",
        "description":
            "Images that extend beyond the visible page boundary.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                i.label              AS "Label",
                i.risk_score         AS "Risk Score",
                f.detail             AS "Detail",
                id_tbl.md5_hash      AS "Image MD5",
                id_tbl.format_ext    AS "Format",
                id_tbl.width_px      AS "Width",
                id_tbl.height_px     AS "Height"
            FROM findings f
            JOIN finding_types ft  ON ft.id = f.finding_type_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            JOIN finding_images fi ON fi.finding_id = f.id
            JOIN images i          ON i.id = fi.image_id
            LEFT JOIN image_data id_tbl ON id_tbl.id = i.image_data_id
            WHERE ft.code = 'OFFPAGE'
            ORDER BY a.pdf_filename, p.page_number
        """,
        "columns": [
            {"name": "Filename",   "label": "Filename",    "col_type": "text"},
            {"name": "Page",       "label": "Page",        "col_type": "numeric"},
            {"name": "Label",      "label": "Label",       "col_type": "text"},
            {"name": "Risk Score", "label": "Risk Score",  "col_type": "numeric"},
            {"name": "Detail",     "label": "Detail",      "col_type": "text"},
            {"name": "Image MD5",  "label": "Image MD5",   "col_type": "hash"},
            {"name": "Format",     "label": "Format",      "col_type": "text"},
            {"name": "Width",      "label": "Width (px)",  "col_type": "numeric"},
            {"name": "Height",     "label": "Height (px)", "col_type": "numeric"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 10. Overlap / Concealment Detail
    # -----------------------------------------------------------------
    {
        "id": "overlap_concealment",
        "name": "Overlap & Concealment Detail",
        "description":
            "Detailed overlap findings with concealment assessment.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                i_front.label        AS "Front Image",
                i_back.label         AS "Back Image",
                od.overlap_area_sqpts  AS "Overlap Area",
                ROUND(od.overlap_pct, 1) AS "Overlap %",
                od.front_opacity     AS "Front Opacity",
                od.front_blend_mode  AS "Blend Mode",
                od.concealment_assessment AS "Concealment",
                i_back.risk_score    AS "Back Risk"
            FROM overlap_details od
            JOIN findings f        ON f.id = od.finding_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            JOIN images i_front    ON i_front.id = od.front_image_id
            JOIN images i_back     ON i_back.id = od.back_image_id
            ORDER BY
                od.concealment_assessment DESC,
                od.overlap_pct DESC
        """,
        "columns": [
            {"name": "Filename",      "label": "Filename",      "col_type": "text"},
            {"name": "Page",          "label": "Page",          "col_type": "numeric"},
            {"name": "Front Image",   "label": "Front Image",   "col_type": "text"},
            {"name": "Back Image",    "label": "Back Image",    "col_type": "text"},
            {"name": "Overlap Area",  "label": "Overlap Area",  "col_type": "numeric"},
            {"name": "Overlap %",     "label": "Overlap %",     "col_type": "numeric"},
            {"name": "Front Opacity", "label": "Opacity",       "col_type": "numeric"},
            {"name": "Blend Mode",    "label": "Blend Mode",    "col_type": "text"},
            {"name": "Concealment",   "label": "Concealment",   "col_type": "text"},
            {"name": "Back Risk",     "label": "Back Risk",     "col_type": "numeric"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 11. Stamp / Signature Reuse Candidates
    # -----------------------------------------------------------------
    {
        "id": "stamp_reuse",
        "name": "Stamp / Signature Reuse Candidates",
        "description":
            "Small images that appear on multiple pages — likely "
            "stamps, signatures, or initials.",
        "query": """
            SELECT
                id_tbl.md5_hash          AS "Image MD5",
                id_tbl.format_ext        AS "Format",
                id_tbl.width_px          AS "Width",
                id_tbl.height_px         AS "Height",
                COUNT(DISTINCT p.id)     AS "Pages",
                COUNT(DISTINCT a.id)     AS "Documents",
                GROUP_CONCAT(DISTINCT a.pdf_filename)
                                         AS "Found In",
                MAX(i.risk_score)        AS "Max Risk"
            FROM images i
            JOIN pages p         ON p.id = i.page_id
            JOIN analyses a      ON a.id = p.analysis_id
            JOIN image_data id_tbl ON id_tbl.id = i.image_data_id
            WHERE id_tbl.width_px < 500
              AND id_tbl.height_px < 500
            GROUP BY id_tbl.md5_hash
            HAVING COUNT(DISTINCT p.id) > 1
            ORDER BY COUNT(DISTINCT p.id) DESC
        """,
        "columns": [
            {"name": "Image MD5",  "label": "Image MD5",  "col_type": "hash"},
            {"name": "Format",     "label": "Format",     "col_type": "text"},
            {"name": "Width",      "label": "Width (px)", "col_type": "numeric"},
            {"name": "Height",     "label": "Height (px)","col_type": "numeric"},
            {"name": "Pages",      "label": "Pages",      "col_type": "numeric"},
            {"name": "Documents",  "label": "Documents",  "col_type": "numeric"},
            {"name": "Found In",   "label": "Found In",   "col_type": "text"},
            {"name": "Max Risk",   "label": "Max Risk",   "col_type": "numeric"},
        ],
    },

    # -----------------------------------------------------------------
    # 12. DPI / Resolution Analysis
    # -----------------------------------------------------------------
    {
        "id": "dpi_analysis",
        "name": "DPI / Resolution Analysis",
        "description":
            "Effective DPI of every image placement, computed from "
            "pixel dimensions and the PDF transformation matrix. "
            "Mixed DPIs within a document suggest images from "
            "different sources (scanner, camera, screenshot). "
            "Stretched images (X ≠ Y DPI) indicate manual resizing.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                i.label              AS "Label",
                id_tbl.md5_hash      AS "Image MD5",
                id_tbl.width_px      AS "Pixel W",
                id_tbl.height_px     AS "Pixel H",
                ROUND(i.display_w_pts, 1) AS "Display W (pts)",
                ROUND(i.display_h_pts, 1) AS "Display H (pts)",
                ROUND(i.display_w_pts / 72.0, 2) AS "Display W (in)",
                ROUND(i.display_h_pts / 72.0, 2) AS "Display H (in)",
                ROUND(i.dpi_x, 1)   AS "DPI X",
                ROUND(i.dpi_y, 1)   AS "DPI Y",
                CASE
                    WHEN i.dpi_x IS NULL THEN ''
                    WHEN ABS(i.dpi_x - i.dpi_y) >
                         (i.dpi_x + i.dpi_y) * 0.05
                    THEN 'STRETCHED'
                    ELSE ''
                END                  AS "Stretched",
                CASE
                    WHEN i.dpi_x IS NULL THEN ''
                    WHEN (i.dpi_x + i.dpi_y) / 2.0 < 100
                    THEN 'Screenshot / Web'
                    WHEN (i.dpi_x + i.dpi_y) / 2.0 < 200
                    THEN 'Low-res / Resized'
                    WHEN (i.dpi_x + i.dpi_y) / 2.0 < 350
                    THEN 'Standard scan'
                    ELSE 'High-res photo/scan'
                END                  AS "Likely Source",
                i.risk_score         AS "Risk Score",
                id_tbl.format_ext    AS "Format"
            FROM images i
            JOIN pages p        ON p.id = i.page_id
            JOIN analyses a     ON a.id = p.analysis_id
            LEFT JOIN image_data id_tbl ON id_tbl.id = i.image_data_id
            WHERE i.dpi_x IS NOT NULL
            ORDER BY a.pdf_filename, p.page_number, i.label
        """,
        "columns": [
            {"name": "Filename",         "label": "Filename",         "col_type": "text"},
            {"name": "Page",             "label": "Page",             "col_type": "numeric"},
            {"name": "Label",            "label": "Label",            "col_type": "text"},
            {"name": "Image MD5",        "label": "Image MD5",        "col_type": "hash"},
            {"name": "Pixel W",          "label": "Pixel W",          "col_type": "numeric"},
            {"name": "Pixel H",          "label": "Pixel H",          "col_type": "numeric"},
            {"name": "Display W (pts)",  "label": "Display W (pts)",  "col_type": "numeric"},
            {"name": "Display H (pts)",  "label": "Display H (pts)",  "col_type": "numeric"},
            {"name": "Display W (in)",   "label": "Display W (in)",   "col_type": "numeric"},
            {"name": "Display H (in)",   "label": "Display H (in)",   "col_type": "numeric"},
            {"name": "DPI X",            "label": "DPI X",            "col_type": "numeric"},
            {"name": "DPI Y",            "label": "DPI Y",            "col_type": "numeric"},
            {"name": "Stretched",        "label": "Stretched",        "col_type": "text"},
            {"name": "Likely Source",    "label": "Likely Source",    "col_type": "text"},
            {"name": "Risk Score",       "label": "Risk Score",       "col_type": "numeric"},
            {"name": "Format",           "label": "Format",           "col_type": "text"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 13. Text Overlay Detection
    # -----------------------------------------------------------------
    {
        "id": "text_overlay",
        "name": "Text Overlay Detection",
        "description":
            "Overlays that change what a page appears to say without "
            "removing the original content, which stays in the file "
            "underneath. Three kinds: annotations (text boxes, form fields, "
            "rectangles, stamps) placed over page text, including a "
            "covering box stacked with a replacement-text annotation; a "
            "white box drawn in the page content with new text painted on "
            "it (reported once per box, however many lines it covers); and "
            "text drawn directly over other text. Open the Visual Overlay "
            "Report to see each overlay on the page.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                ft.code              AS "Type",
                f.detail             AS "Detail",
                COALESCE(f.obj_locator, '') AS "Object / Stream",
                a.pdf_md5            AS "PDF MD5"
            FROM findings f
            JOIN finding_types ft  ON ft.id = f.finding_type_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            WHERE ft.code = 'TEXT_OVERLAY'
            ORDER BY a.pdf_filename, p.page_number
        """,
        "columns": [
            {"name": "Filename", "label": "Filename", "col_type": "text"},
            {"name": "Page",     "label": "Page",     "col_type": "numeric"},
            {"name": "Type",     "label": "Type",     "col_type": "text"},
            {"name": "Detail",   "label": "Detail",   "col_type": "text"},
            {"name": "Object / Stream", "label": "Object / Stream (for validation)", "col_type": "text"},
            {"name": "PDF MD5",  "label": "PDF MD5",  "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 14. Document Comments
    # -----------------------------------------------------------------
    {
        "id": "removed_between_versions",
        "name": "Images Removed Between Versions",
        "description":
            "Images found in a prior version of a document (an earlier "
            "revision kept inside the file) that are not in its current "
            "version: an image removed or replaced in a later edit. One "
            "row per document and image, with a thumbnail, the prior "
            "versions and pages it appears on, and how many other "
            "documents contain it. Covers every document in the database, "
            "whether or not it appears in a graph. Compared by image data "
            "(MD5).",
        "query_fn": _query_removed_between_versions,
        "sticky_cols": 0,
    },

    {
        "id": "encrypted_files",
        "name": "Encrypted Files",
        "description":
            "Every password-encrypted PDF and how it was handled: opened "
            "with no password (permissions-only encryption), opened with "
            "a password from the supplied list (the password is shown, as "
            "part of the forensic record and the repeatable procedure), "
            "or not opened because no supplied password worked. Files that "
            "are not encrypted are not listed. Requires a run with a "
            "password list; a database analysed without one shows an "
            "explanatory row.",
        "query_fn": _query_encrypted_files,
        "notice": ("This report contains passwords. Handle and share it "
                   "with the same care as the password list itself."),
        "sticky_cols": 1,
    },

    {
        "id": "document_comments",
        "name": "Document Comments",
        "description":
            "Reviewer comments and markup annotations (sticky notes, "
            "text boxes, highlights, etc.) embedded in the analyzed "
            "documents, with author, timestamps, and the PDF object "
            "number for validation.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                a.pdf_path           AS "Path",
                c.page_number        AS "Page",
                c.annot_subtype      AS "Type",
                c.author             AS "Author",
                c.contents           AS "Comment",
                COALESCE(c.modified_date, c.created_date) AS "Date/Time",
                c.created_date       AS "Created",
                c.modified_date      AS "Modified",
                CASE
                    WHEN c.obj_num IS NOT NULL
                    THEN c.obj_num || ' ' || COALESCE(c.obj_gen, 0) || ' R'
                    ELSE ''
                END                  AS "Object",
                a.pdf_md5            AS "PDF MD5"
            FROM comments c
            JOIN analyses a ON a.id = c.analysis_id
            ORDER BY a.pdf_filename, c.page_number, c.id
        """,
        "columns": [
            {"name": "Filename",  "label": "Filename",  "col_type": "text"},
            {"name": "Path",      "label": "Path",      "col_type": "text"},
            {"name": "Page",      "label": "Page",      "col_type": "numeric"},
            {"name": "Type",      "label": "Type",      "col_type": "text"},
            {"name": "Author",    "label": "Author",    "col_type": "text"},
            {"name": "Comment",   "label": "Comment",   "col_type": "text"},
            {"name": "Date/Time", "label": "Date/Time", "col_type": "date"},
            {"name": "Created",   "label": "Created",   "col_type": "date"},
            {"name": "Modified",  "label": "Modified",  "col_type": "date"},
            {"name": "Object",    "label": "Object (for validation)", "col_type": "text"},
            {"name": "PDF MD5",   "label": "PDF MD5",   "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # Font Consistency Analysis (ANAL-03)
    # -----------------------------------------------------------------
    {
        "id": "font_anomaly",
        "name": "Font Consistency Analysis",
        "description":
            "Text spans whose font is inconsistent with the document's "
            "dominant body font. Text inserted by a different application "
            "during an alteration commonly uses a different font, subset, "
            "or encoding than the surrounding text, so an out-of-place "
            "font is an independent indicator of an in-place edit.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                p.page_number        AS "Page",
                f.detail             AS "Detail",
                a.pdf_md5            AS "PDF MD5"
            FROM findings f
            JOIN finding_types ft  ON ft.id = f.finding_type_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            WHERE ft.code = 'FONT_ANOMALY'
            ORDER BY a.pdf_filename, p.page_number
        """,
        "columns": [
            {"name": "Filename", "label": "Filename", "col_type": "text"},
            {"name": "Page",     "label": "Page",     "col_type": "numeric"},
            {"name": "Detail",   "label": "Detail",   "col_type": "text"},
            {"name": "PDF MD5",  "label": "PDF MD5",  "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 16. Document Risk Summary
    # -----------------------------------------------------------------
    {
        "id": "document_risk",
        "name": "Document Risk Summary",
        "description":
            "One row per analyzed PDF, ranked by document risk score. "
            "The document score aggregates page/document-level signals "
            "(text overlays, font anomalies, unapplied redactions, "
            "metadata anomalies, post-signature modification, mixed "
            "capture devices, structural warnings) not tied to any "
            "single image, plus the presence of reviewer comments, so "
            "these signals are visible in a ranked view rather than only "
            "in their own detail reports. The highest page risk and the "
            "contributing finding types are shown alongside.",
        "query": """
            SELECT
                a.pdf_filename                  AS "Filename",
                a.doc_risk_score                AS "Document Risk",
                COALESCE(MAX(p.risk_score), 0)  AS "Highest Page Risk",
                COALESCE((
                    SELECT GROUP_CONCAT(DISTINCT ft.code)
                    FROM findings f
                    JOIN pages p2         ON p2.id = f.page_id
                    JOIN finding_types ft ON ft.id = f.finding_type_id
                    WHERE p2.analysis_id = a.id
                      AND ft.code IN ('TEXT_OVERLAY', 'FONT_ANOMALY',
                                    'REDACT_UNAPPLIED', 'SIGNED_THEN_MODIFIED',
                                    'METADATA_DATE_ANOMALY', 'METADATA_MISMATCH',
                                    'MIXED_CAMERA', 'VERSION_MISMATCH',
                                    'VERSION_INVALID', 'VERSION_CONFLICT',
                                    'TIMELINE_INCONSISTENT', 'METADATA_REVISED',
                                    'EXIFTOOL_EDIT',
                                    'XMP_ID_ANOMALY', 'STRUCTURAL_WARNING')
                ), '')                          AS "Contributing Findings",
                (SELECT COUNT(*) FROM comments c
                 WHERE c.analysis_id = a.id)    AS "Comments",
                a.total_pages                   AS "Pages",
                a.pdf_md5                       AS "PDF MD5"
            FROM analyses a
            LEFT JOIN pages p ON p.analysis_id = a.id
            GROUP BY a.id
            ORDER BY a.doc_risk_score DESC, a.pdf_filename
        """,
        "columns": [
            {"name": "Filename",              "label": "Filename",
             "col_type": "text"},
            {"name": "Document Risk",         "label": "Document Risk",
             "col_type": "numeric"},
            {"name": "Highest Page Risk",     "label": "Highest Page Risk",
             "col_type": "numeric"},
            {"name": "Contributing Findings", "label": "Contributing Findings",
             "col_type": "text"},
            {"name": "Comments",              "label": "Comments",
             "col_type": "numeric"},
            {"name": "Pages",                 "label": "Pages",
             "col_type": "numeric"},
            {"name": "PDF MD5",               "label": "PDF MD5",
             "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # Timeline Analysis
    # -----------------------------------------------------------------
    {
        "id": "timeline",
        "name": "Timeline Analysis",
        "description":
            "Every timestamp of every revision of each document (each prior "
            "version recovered from an incremental update, and the current "
            "file), listed revision by revision even when a value is "
            "unchanged, in chronological order: Info dictionary and XMP dates, XMP edit "
            "history, comments and other annotations, digital signatures, "
            "embedded files, and photo EXIF capture dates. ALL TIMES ARE "
            "NORMALISED TO UTC for comparison; the raw value and whether it "
            "carried a timezone are shown beside each one. Values with no "
            "timezone are assumed to be UTC, so an ordering problem "
            "involving one of them may reflect an unknown local offset (up "
            "to 14 hours). Each document starts with a SUMMARY row: "
            "CONSISTENT when every timestamp is in order (or flagged for "
            "review only), INCONSISTENT when any is not, with the revisions "
            "examined. Each prior version "
            "also has its own section listing the timestamps of its "
            "revision, as checked within its parent's timeline. Rows marked FLAGGED break an expected order: a "
            "modified date before its created date; a creation date changed "
            "by a later update; a modification date that goes backwards "
            "from one revision to the next; XMP history out of order or "
            "after the last save; a comment or signature dated before the "
            "document was created, or a comment dated after the revision "
            "that added it was saved; a revision saved after a signature but "
            "dated before it; a photograph taken after the document's last "
            "modification; a date in the future, or before the PDF format "
            "existed (1993). A photograph taken after the document was "
            "created but not after its last modification is flagged for "
            "review only: it does not make the timeline inconsistent or add "
            "to the risk score. Comparisons between different sources allow "
            "60 seconds. Inconsistencies add to the document risk score "
            "(TIMELINE_INCONSISTENT).",
        "query_fn": _query_timeline,
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 17. Version Anachronism
    # -----------------------------------------------------------------
    {
        "id": "version_anachronism",
        "name": "Version Anachronism",
        "description":
            "Every problem with a document's PDF version, one row per "
            "finding. Type VERSION_INVALID: a declared version (header, "
            "Catalog /Version or XMP pdf:PDFVersion) that does not exist "
            "(the published versions are 1.0 to 1.7 and 2.0). Type "
            "VERSION_CONFLICT: the XMP version disagrees with the version "
            "in effect, or a version declaration was added, changed or "
            "removed by a later incremental update (the typical trace of "
            "a metadata tool such as ExifTool); the Detail lists each "
            "revision's values. Type VERSION_ANACHRONISM: documents that "
            "use PDF features requiring a newer version than they declare. The declared version (header, Catalog "
            "/Version, XMP) is trivially editable; the structural "
            "features present cannot be lowered without re-authoring the "
            "file, so they set a hard minimum version and, via each "
            "feature's publication year, an earliest-possible date. The "
            "Detail gives the declared versions, the effective minimum, "
            "the feature(s) forcing it with their reliability, any "
            "temporal contradiction with the claimed creation date, and "
            "the benign-cause caveat. A version gap alone is not proof "
            "of tampering (see the Detail); it is strongest when large, "
            "declared in more than one place, or contradicted by the "
            "creation date.",
        "query": """
            SELECT
                a.pdf_filename       AS "Filename",
                ft.code              AS "Type",
                ft.severity          AS "Severity",
                f.detail             AS "Detail",
                a.pdf_md5            AS "PDF MD5"
            FROM findings f
            JOIN finding_types ft  ON ft.id = f.finding_type_id
            JOIN pages p           ON p.id = f.page_id
            JOIN analyses a        ON a.id = p.analysis_id
            WHERE ft.code IN ('VERSION_INVALID', 'VERSION_CONFLICT',
                              'VERSION_ANACHRONISM')
            ORDER BY a.pdf_filename,
                     CASE ft.code WHEN 'VERSION_INVALID' THEN 0
                                  WHEN 'VERSION_CONFLICT' THEN 1 ELSE 2 END
        """,
        "columns": [
            {"name": "Filename", "label": "Filename", "col_type": "text"},
            {"name": "Type",     "label": "Type",     "col_type": "text"},
            {"name": "Severity", "label": "Severity", "col_type": "text"},
            {"name": "Detail",   "label": "Detail",   "col_type": "text"},
            {"name": "PDF MD5",  "label": "PDF MD5",  "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # 18. Document Risk Dossier (aggregate)
    # -----------------------------------------------------------------
    {
        "id": "risk_dossier",
        "name": "Document Risk Dossier",
        "description":
            "One row per analyzed document composing every document-level "
            "signal behind its risk score into a single view, so the "
            "score is legible as the sum of named, independently-detected "
            "contributions rather than an opaque number. Each column "
            "counts findings of one category; the Document Risk column is "
            "the composed score (see the Risk Scoring reference, section "
            "4.4). No single signal is proof on its own \u2014 the value "
            "is in the combination, and each category's caveats apply "
            "(read the dedicated detail reports for specifics). "
            "Cross-document and version-reuse image signals are scope-"
            "dependent and are shown in the graph reports rather than "
            "counted here.",
        "query": """
            SELECT
                a.pdf_filename   AS "Filename",
                a.doc_risk_score AS "Document Risk",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id AND ft.code IN
                     ('METADATA_DATE_ANOMALY','METADATA_MISMATCH',
                      'TIMELINE_INCONSISTENT','METADATA_REVISED','EXIFTOOL_EDIT',
                      'XMP_ID_ANOMALY'))                AS "Metadata",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id AND ft.code IN
                     ('VERSION_MISMATCH','VERSION_ANACHRONISM',
                      'VERSION_INVALID','VERSION_CONFLICT'))  AS "Version",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'SIGNED_THEN_MODIFIED')  AS "Signature",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'STRUCTURAL_WARNING')    AS "Structural",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'NONSTANDARD_ENTRY')     AS "Non-standard Entries",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'MIXED_CAMERA')          AS "Mixed Camera",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'REDACT_UNAPPLIED')      AS "Redaction",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'TEXT_OVERLAY')          AS "Text Overlay",
                (SELECT COUNT(*) FROM findings f
                   JOIN finding_types ft ON ft.id = f.finding_type_id
                   JOIN pages p ON p.id = f.page_id
                   WHERE p.analysis_id = a.id
                     AND ft.code = 'FONT_ANOMALY')          AS "Font",
                (SELECT COUNT(*) FROM comments c
                   WHERE c.analysis_id = a.id)              AS "Comments",
                (SELECT COUNT(*) FROM pdf_versions v
                   WHERE v.analysis_id = a.id)              AS "EOF Markers",
                (SELECT COUNT(*) FROM images i
                   JOIN pages p ON p.id = i.page_id
                   WHERE p.analysis_id = a.id
                     AND i.risk_score > 0)                  AS "High-Risk Images",
                a.pdf_md5        AS "PDF MD5"
            FROM analyses a
            ORDER BY a.doc_risk_score DESC, a.pdf_filename
        """,
        "columns": [
            {"name": "Filename",         "label": "Filename",       "col_type": "text"},
            {"name": "Document Risk",    "label": "Document Risk",  "col_type": "numeric"},
            {"name": "Metadata",         "label": "Metadata",       "col_type": "numeric"},
            {"name": "Version",          "label": "Version",        "col_type": "numeric"},
            {"name": "Signature",        "label": "Signature",      "col_type": "numeric"},
            {"name": "Structural",       "label": "Structural",     "col_type": "numeric"},
            {"name": "Non-standard Entries", "label": "Non-standard Entries", "col_type": "numeric"},
            {"name": "Mixed Camera",     "label": "Mixed Camera",   "col_type": "numeric"},
            {"name": "Redaction",        "label": "Redaction",      "col_type": "numeric"},
            {"name": "Text Overlay",     "label": "Text Overlay",   "col_type": "numeric"},
            {"name": "Font",             "label": "Font",           "col_type": "numeric"},
            {"name": "Comments",         "label": "Comments",       "col_type": "numeric"},
            {"name": "EOF Markers",      "label": "EOF Markers",    "col_type": "numeric"},
            {"name": "High-Risk Images", "label": "High-Risk Images","col_type": "numeric"},
            {"name": "PDF MD5",          "label": "PDF MD5",        "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # Concealment Overview (aggregate; summarize-and-link)
    # -----------------------------------------------------------------
    {
        "id": "concealment_overview",
        "name": "Concealment Overview",
        "description":
            "One row per document summarising ALL ways content is "
            "hidden in the file, across two different mechanisms: "
            "image-over-image overlaps (one image drawn on top of "
            "another) and annotation/box-over-content overlays "
            "(opaque boxes or text annotations placed over existing "
            "page content). Use this as the single starting point for "
            "concealment; open the component detail reports "
            "(Overlap & Concealment Detail, Text Overlay) for the "
            "specific findings behind each count.",
        "query": """
            SELECT
                a.pdf_filename AS "Filename",
                COALESCE((
                    SELECT COUNT(*) FROM overlap_details od
                    JOIN findings f2 ON f2.id = od.finding_id
                    JOIN pages p2    ON p2.id = f2.page_id
                    WHERE p2.analysis_id = a.id
                ), 0) AS "Image Overlaps",
                COALESCE((
                    SELECT COUNT(*) FROM overlap_details od
                    JOIN findings f2 ON f2.id = od.finding_id
                    JOIN pages p2    ON p2.id = f2.page_id
                    WHERE p2.analysis_id = a.id
                      AND od.concealment_assessment LIKE 'FULL%'
                ), 0) AS "Full-Concealment Overlaps",
                COALESCE((
                    SELECT COUNT(*) FROM findings f3
                    JOIN pages p3         ON p3.id = f3.page_id
                    JOIN finding_types ft ON ft.id = f3.finding_type_id
                    WHERE p3.analysis_id = a.id
                      AND ft.code = 'TEXT_OVERLAY'
                ), 0) AS "Annotation/Box Overlays",
                COALESCE((
                    SELECT COUNT(*) FROM findings f4
                    JOIN pages p4         ON p4.id = f4.page_id
                    JOIN finding_types ft4 ON ft4.id = f4.finding_type_id
                    WHERE p4.analysis_id = a.id
                      AND ft4.code = 'REDACT_UNAPPLIED'
                ), 0) AS "Unapplied Redactions",
                a.doc_risk_score AS "Document Risk",
                a.pdf_md5        AS "PDF MD5"
            FROM analyses a
            GROUP BY a.id
            HAVING ("Image Overlaps" + "Annotation/Box Overlays"
                    + "Unapplied Redactions") > 0
            ORDER BY ("Full-Concealment Overlaps" * 2
                      + "Image Overlaps" + "Annotation/Box Overlays"
                      + "Unapplied Redactions") DESC,
                     a.pdf_filename
        """,
        "columns": [
            {"name": "Filename",                 "label": "Filename",
             "col_type": "text"},
            {"name": "Image Overlaps",           "label": "Image Overlaps",
             "col_type": "numeric"},
            {"name": "Full-Concealment Overlaps","label": "Full-Concealment",
             "col_type": "numeric"},
            {"name": "Annotation/Box Overlays",  "label": "Annotation/Box Overlays",
             "col_type": "numeric"},
            {"name": "Unapplied Redactions",     "label": "Unapplied Redactions",
             "col_type": "numeric"},
            {"name": "Document Risk",            "label": "Document Risk",
             "col_type": "numeric"},
            {"name": "PDF MD5",                  "label": "PDF MD5",
             "col_type": "hash"},
        ],
        "sticky_cols": 1,
    },

    # -----------------------------------------------------------------
    # Duplicate Submissions
    # -----------------------------------------------------------------
    {
        "id": "duplicate_submissions",
        "name": "Duplicate Submissions",
        "description":
            "Files submitted more than once. Same content, different "
            "name: byte-identical files (same MD5) submitted under "
            "different filenames; only the first is analysed, the others "
            "are recorded as identical copies. Same name, different "
            "content: files whose names match once a leading reference "
            "such as [001.2] is ignored, but whose content differs. Both "
            "patterns can matter: the same document resubmitted under "
            "different references, or different documents presented "
            "under the same name. Prior versions extracted by the tool "
            "are not included.",
        "query_fn": _query_duplicate_submissions,
        "sticky_cols": 1,
    },

]


# ---------------------------------------------------------------------
# Report relationships (many-to-many): which detail reports an aggregate
# report is COMPOSED OF. part_of is derived as the inverse. Keyed by
# stable report id so adding/removing reports never renumbers anything.
# A detail report may feed more than one aggregate.
# ---------------------------------------------------------------------
REPORT_COMPOSED_OF = {
    "concealment_overview": [
        "overlap_concealment",   # image-over-image overlaps
        "text_overlay",          # annotation / box over page content
        "manipulation_detail",   # per-finding detail incl. redactions
    ],
    "risk_dossier": [
        "metadata", "creator_producer", "exif_gps",
        "incremental_updates", "version_anachronism",
        "text_overlay", "font_anomaly", "manipulation_detail",
    ],
}


def report_composed_of(report_id):
    """Detail report ids that make up the given aggregate (or [])."""
    return list(REPORT_COMPOSED_OF.get(report_id, []))


def report_part_of(report_id):
    """Aggregate report ids that the given detail report feeds into."""
    return [agg for agg, parts in REPORT_COMPOSED_OF.items()
            if report_id in parts]


def is_aggregate_report(report_id):
    return report_id in REPORT_COMPOSED_OF


def get_report_by_id(report_id):
    """Look up a report definition by its id."""
    for r in REPORTS:
        if r["id"] == report_id:
            return r
    return None


# Canonical grouping / ordering of reports, arranged to follow an
# examiner's workflow: document provenance first, then signs of
# alteration, then image-specific findings, then cross-document / review.
# Each entry is (group_label, [report_id, ...]).
REPORT_GROUPS = [
    ("Document Overview & Provenance", [
        "encrypted_files",
        "document_risk",
        "risk_dossier",
        "metadata",
        "creator_producer",
        "exif_gps",
        "incremental_updates",
        "version_anachronism",
        "timeline",
    ]),
    ("Manipulation & Alteration", [
        "concealment_overview",
        "manipulation_detail",
        "text_overlay",
        "font_anomaly",
        "overlap_concealment",
        "dpi_analysis",
    ]),
    ("Image Analysis", [
        "removed_between_versions",
        "high_risk",
        "offpage",
        "stamp_reuse",
    ]),
    ("Cross-Document & Review", [
        "duplicate_submissions",
        "cross_document",
        "doc_comparison",
        "document_comments",
    ]),
]


def _ordered_report_ids():
    """Report ids in canonical (grouped) order, with any report not listed
    in REPORT_GROUPS appended at the end so nothing is ever dropped."""
    ordered = [rid for _label, ids in REPORT_GROUPS for rid in ids]
    known = set(ordered)
    for r in REPORTS:
        if r["id"] not in known:
            ordered.append(r["id"])
    return ordered


def list_reports():
    """Return a list of (id, name, description) tuples in canonical order."""
    by_id = {r["id"]: r for r in REPORTS}
    out = []
    for rid in _ordered_report_ids():
        r = by_id.get(rid)
        if r:
            out.append((r["id"], r["name"], r["description"]))
    return out


def list_report_groups():
    """Return [(group_label, [(id, name, description), ...]), ...] in
    canonical order, for grouped display in the UI."""
    by_id = {r["id"]: r for r in REPORTS}
    groups = []
    placed = set()
    for label, ids in REPORT_GROUPS:
        items = []
        for rid in ids:
            r = by_id.get(rid)
            if r:
                items.append((r["id"], r["name"], r["description"]))
                placed.add(rid)
        if items:
            groups.append((label, items))
    # Any reports not assigned to a group go in a trailing "Other" group.
    leftovers = [(r["id"], r["name"], r["description"])
                 for r in REPORTS if r["id"] not in placed]
    if leftovers:
        groups.append(("Other", leftovers))
    return groups
