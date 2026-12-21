"""
Graphing a chosen list of documents from a case database (1.4.0).

The list is the same kind of text file "From list" reads on the analysis
screen: one full path per line, quotation marks, comments, tab-separated
cells copied from the triage spreadsheet, and any of the usual encodings
(see pathlist). Here the files need not exist any more: each path is looked
up in the case database, not on disk.

A path is matched to the analysis its file was recorded under:
  * the submissions table, newest first: an analysed file, or an identical
    copy of one (outcome 'duplicate', which carries the analysis it matched);
  * otherwise the path an analysis was made from (older databases, or files
    analysed before submissions were recorded).
Prior versions of a matched document come with it.

Nothing is guessed: a path that is not in the case, or that was submitted
but not analysed (failed, encrypted, not found), is reported as such.
"""
import os
import hashlib

from pdf_forensics.pathlist import _decode, _clean, path_key


def _key(p):
    """path_key for paths recorded on another machine too: Windows paths
    compare without regard to case or slash direction on any platform."""
    if (len(p) > 2 and p[1] == ":") or p.startswith("\\\\"):
        return p.replace("/", "\\").lower()
    return path_key(p)


def read_list_lines(list_path):
    """The list's non-blank, non-comment lines as lists of cleaned cells,
    plus the list file's MD5, encoding and absolute path."""
    with open(list_path, "rb") as fh:
        raw = fh.read()
    text, enc = _decode(raw)
    lines = []
    for line in text.splitlines():
        s = line.strip().lstrip("﻿")
        if not s or s.startswith("#"):
            continue
        cells = [c for c in (_clean(x) for x in s.split("\t")) if c]
        if cells:
            lines.append((s, cells))
    return {"lines": lines, "encoding": enc,
            "md5": hashlib.md5(raw).hexdigest(),
            "list_path": os.path.abspath(list_path),
            "list_name": os.path.basename(list_path)}


def _case_paths(conn):
    """{path key: {"aid", "outcome", "path", "reason"}} for every path the
    case recorded, the newest submission of each path deciding (a later
    failure does not undo an earlier analysis); prior-version rows are left
    out (they carry their parent's path)."""
    known = {}
    try:
        live = {r[0] for r in conn.execute("SELECT id FROM analyses")}
        rows = conn.execute(
            "SELECT pdf_path, analysis_id, outcome, reason FROM submissions "
            "WHERE is_version = 0 ORDER BY id").fetchall()
    except Exception:
        live, rows = set(), []
    for path, aid, outcome, reason in rows:
        k = _key(path)
        if aid is not None and aid not in live:
            aid = None
        prev = known.get(k)
        if aid is None and prev and prev["aid"] is not None:
            continue
        known[k] = {"aid": aid, "outcome": outcome, "path": path,
                    "reason": reason}
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    where = "WHERE version_number IS NULL" if "version_number" in cols else ""
    for aid, path in conn.execute(
            f"SELECT id, pdf_path FROM analyses {where} ORDER BY id"):
        k = _key(path)
        if k not in known or known[k]["aid"] is None:
            known[k] = {"aid": aid, "outcome": "analysed", "path": path,
                        "reason": None}
    return known


def own_path_keys(conn):
    """{analysis id: path key of the file it was analysed from}."""
    return {aid: _key(path) for aid, path in
            conn.execute("SELECT id, pdf_path FROM analyses")}


OUTCOME_TEXT = {
    "failed": "analysis failed",
    "encrypted_unopened": "encrypted, not opened",
    "not_found": "file not found when its turn came",
}


def reason_text(outcome, reason=None):
    """Why a submitted file has no document in the case."""
    s = OUTCOME_TEXT.get(outcome, outcome or "not analysed")
    if reason:
        s += f": {reason}"
    return s


def with_versions(conn, ids):
    """ids plus every prior version that descends from them."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    out = set(ids)
    if "source_analysis_id" not in cols:
        return out
    frontier = set(ids)
    while frontier:
        q = ",".join("?" * len(frontier))
        nxt = {r[0] for r in conn.execute(
            f"SELECT id FROM analyses WHERE source_analysis_id IN ({q})",
            list(frontier))} - out
        out |= nxt
        frontier = nxt
    return out


def resolve_list(conn, list_path):
    """
    Returns a dict:
      ids          : analysis ids to graph (matched documents and their
                     prior versions)
      matched      : [(path as listed, analysis id)] for each document,
                     once, in list order
      documents    : len(matched)
      versions     : prior versions brought in with them
      entries      : list lines read
      copy_lines   : [(path as listed, analysis id, kind)] for lines that
                     gave a document already matched: kind "identical
                     copy" (another file with the same content) or "listed
                     again" (the same file)
      copies       : len(copy_lines)
      not_in_case  : [path as listed] not recorded in this case
      not_analysed : [(path as listed, reason)] submitted, not analysed
      case_documents : current (non-version) documents in the case
      list_name, list_path, md5, encoding : the list file
    Raises OSError if the list file cannot be read.
    """
    res = read_list_lines(list_path)
    known = _case_paths(conn)
    own = own_path_keys(conn)
    matched, copy_lines, not_in_case, not_analysed = [], [], [], []
    seen = {}
    for raw, cells in res["lines"]:
        hit_cell = next((c for c in cells if _key(c) in known), None)
        if hit_cell is None:
            pathish = [c for c in cells if ("\\" in c or "/" in c)]
            not_in_case.append(pathish[0] if pathish else
                               (cells[0] if len(cells) == 1 else raw))
            continue
        hit = known[_key(hit_cell)]
        aid = hit["aid"]
        if aid is None:
            not_analysed.append((hit_cell, reason_text(hit["outcome"],
                                                       hit["reason"])))
            continue
        k = _key(hit_cell)
        if aid in seen:
            if k in seen[aid]:
                copy_lines.append((hit_cell, aid, "listed again"))
            elif k != own.get(aid):
                copy_lines.append((hit_cell, aid, "identical copy"))
            # else: the document's own file, already graphed through an
            # identical copy listed before it
            seen[aid].add(k)
            continue
        if own.get(aid) not in (None, k):
            # the listed file is an identical copy of the analysed one:
            # the document is graphed under the analysed file's name
            copy_lines.append((hit_cell, aid, "identical copy"))
        seen[aid] = {k}
        matched.append((hit_cell, aid))
    docs = [aid for _, aid in matched]
    ids = with_versions(conn, docs)
    names = {}
    if docs:
        q = ",".join("?" * len(docs))
        names = dict(conn.execute(
            f"SELECT id, pdf_filename FROM analyses WHERE id IN ({q})",
            docs).fetchall())
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    where = "WHERE version_number IS NULL" if "version_number" in cols else ""
    case_docs = conn.execute(
        f"SELECT COUNT(*) FROM analyses {where}").fetchone()[0]
    res.update({"ids": ids, "matched": matched, "names": names,
                "documents": len(docs),
                "versions": len(ids) - len(docs), "entries": len(res["lines"]),
                "copy_lines": copy_lines, "copies": len(copy_lines),
                "not_in_case": not_in_case, "not_analysed": not_analysed,
                "case_documents": case_docs})
    del res["lines"]
    return res


def summary(sel):
    """One line for the screen and the session log."""
    s = (f"{sel['entries']} entr{'y' if sel['entries'] == 1 else 'ies'}: "
         f"{sel['documents']} of the case's {sel['case_documents']} "
         f"document(s)")
    if sel["versions"]:
        s += f" (with {sel['versions']} prior version(s))"
    if sel["copies"]:
        s += (f"; {sel['copies']} identical cop(ies) or repeated "
              f"line(s), each counted under its document")
    if sel["not_analysed"]:
        s += f"; {len(sel['not_analysed'])} submitted but not analysed"
    if sel["not_in_case"]:
        s += f"; {len(sel['not_in_case'])} not in this case"
    return s


def log_selection(session, sel):
    """Session log: the list file (with MD5), the outcome, and every line
    that did not match a document of the case."""
    if not session:
        return
    try:
        session.log(f"Graph document list: {sel['list_path']} (MD5 "
                    f"{sel['md5']}, {sel['encoding']}): {summary(sel)}")
        for line in detail_lines(sel, names=None):
            session.log(f"  {line[1]}", "warning" if line[0] == "error"
                        else "info")
    except Exception:
        pass


def detail_lines(sel, names=None):
    """[(kind, text)] for every list line that did not simply give its own
    document: kind "copy" (an identical copy, or the same file listed
    again: counted under the document named) or "error" (not graphed:
    not in this case, or submitted but not analysed). names maps analysis
    ids to file names (read from the database when None)."""
    out = []
    for path, aid, kind in sel.get("copy_lines", []):
        name = ((names or sel.get("names") or {}).get(aid)
                or f"document {aid}")
        out.append(("copy", f"{kind.capitalize()} of {name}: {path}"
                    if kind == "identical copy"
                    else f"Listed again: {path}"))
    for path, why in sel.get("not_analysed", []):
        out.append(("error", f"Not graphed ({why}): {path}"))
    for path in sel.get("not_in_case", []):
        out.append(("error", f"Not graphed (not in this case): {path}"))
    return out


def file_label(list_name, limit=40):
    """The list's name as it goes into a graph's file name: letters,
    digits, '-' and '_' only."""
    stem = os.path.splitext(list_name)[0]
    out = "".join(c if (c.isalnum() or c in "-_") else "_" for c in stem)
    return ("list-" + out.strip("_")[:limit]) if out.strip("_") else "list"


def detail(sel):
    """The parts of a resolved list the graph's Documents pane needs, in
    a form that can be sent to a worker process."""
    return {"ids": sorted(sel["ids"]), "copy_lines": sel["copy_lines"],
            "not_analysed": sel["not_analysed"],
            "not_in_case": sel["not_in_case"]}


def payload(sel):
    """What a graph records about the list it covers (header, report
    cover, performance log): file name and MD5, and counts only."""
    if not sel:
        return None
    return {"list_name": sel["list_name"], "list_md5": sel["md5"],
            "entries": sel["entries"], "documents": sel["documents"],
            "versions": sel["versions"],
            "case_documents": sel["case_documents"],
            "copies": sel.get("copies", 0),
            "not_in_case": len(sel["not_in_case"]),
            "not_analysed": len(sel["not_analysed"])}
