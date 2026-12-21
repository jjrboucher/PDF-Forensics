"""
What a graph covers and what it leaves out (1.4.0, build 2026-12-08d).

Every graph, of a chosen list or of the whole case, carries this in its
Documents pane and on the cover of reports made from it:

  graphed       documents (and prior versions) with nodes in the graph
  no_images     documents in scope that have nothing to show in this scope
                (no image reused under its rule), so they have no node
  copies        files counted under a document they are identical to:
                identical copies, or the same file listed again
  not_graphed   files with no document: not in this case (lists only), or
                submitted but not analysed (failed, encrypted, not found),
                each with its reason

Names are shown with the full path on hover, so two files of the same name
in different folders are told apart.
"""

from pdf_forensics.graph import selection as _sel


def _analyses(conn, ids):
    """{id: row dict} for analysis ids (in chunks: lists can be long)."""
    out, ids = {}, list(ids)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    ver = "version_number" if "version_number" in cols else "NULL"
    src = "source_analysis_id" if "source_analysis_id" in cols else "NULL"
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        q = ",".join("?" * len(part))
        for r in conn.execute(
                f"SELECT id, pdf_filename, pdf_path, pdf_md5, {ver}, {src} "
                f"FROM analyses WHERE id IN ({q})", part):
            out[r[0]] = {"id": r[0], "name": r[1], "path": r[2],
                         "md5": r[3], "version": r[4], "source": r[5]}
    return out


def _doc_entry(a, images=None, pages=None, names=None):
    e = {"id": a["id"], "name": a["name"], "path": a["path"],
         "md5": a["md5"]}
    if a.get("version") is not None:
        e["version"] = a["version"]
        parent = (names or {}).get(a.get("source"))
        if parent:
            e["of"] = parent
    if images is not None:
        e["images"] = images
        e["pages"] = pages
    return e


def graph_coverage(conn, rows, sel=None, wide_only=None, wide_over=None):
    """The coverage dict for a graph built from rows (load_data rows) with
    sel the resolved list (selection.resolve_list) or None for the whole
    case. wide_only (build 2026-12-10): documents whose every image in
    scope was left out as shared by more than wide_over documents; they
    are listed with no images, with that reason."""
    imgs, pages = {}, {}
    for r in rows:
        imgs.setdefault(r[0], set()).add(r[6])
        pages.setdefault(r[0], set()).add(r[2])
    in_graph = set(imgs)
    if sel is not None:
        scope = set(sel["ids"])
    else:
        scope = {r[0] for r in conn.execute("SELECT id FROM analyses")}
    info = _analyses(conn, scope | in_graph)
    names = {i: a["name"] for i, a in info.items()}

    graphed = [_doc_entry(info[i], len(imgs[i]), len(pages[i]), names)
               for i in sorted(in_graph, key=lambda i: (
                   (info[i]["name"] or "").lower(), i)) if i in info]
    no_images = [_doc_entry(info[i], names=names)
                 for i in sorted(scope - in_graph, key=lambda i: (
                     (info[i]["name"] or "").lower(), i)) if i in info]
    for e in no_images:
        if wide_only and e["id"] in wide_only:
            e["why"] = (f"only images shared by more than {wide_over} "
                        f"documents, left out of this graph")

    copies, not_graphed = [], []
    if sel is not None:
        for path, aid, kind in sel.get("copy_lines", []):
            copies.append({"path": path, "name": _base(path), "kind": kind,
                           "of_id": aid, "of": names.get(aid, ""),
                           "of_path": (info.get(aid) or {}).get("path")})
        for path, why in sel.get("not_analysed", []):
            not_graphed.append({"path": path, "name": _base(path),
                                "reason": why})
        for path in sel.get("not_in_case", []):
            not_graphed.append({"path": path, "name": _base(path),
                                "reason": "not in this case"})
    else:
        own = _sel.own_path_keys(conn)
        seen = set()
        try:
            dup_rows = conn.execute(
                "SELECT pdf_path, analysis_id FROM submissions "
                "WHERE is_version = 0 AND outcome = 'duplicate' "
                "AND analysis_id IS NOT NULL ORDER BY id").fetchall()
        except Exception:
            dup_rows = []
        for path, aid in dup_rows:
            k = _sel._key(path)
            # the file itself submitted again is not a copy of it
            if k in seen or own.get(aid) == k or aid not in info:
                continue
            seen.add(k)
            copies.append({"path": path, "name": _base(path),
                           "kind": "identical copy", "of_id": aid,
                           "of": names.get(aid, ""),
                           "of_path": info[aid]["path"]})
        for k, v in _sel._case_paths(conn).items():
            if v["aid"] is None:
                not_graphed.append({
                    "path": v["path"], "name": _base(v["path"]),
                    "reason": _sel.reason_text(v["outcome"], v["reason"])})
    copies.sort(key=lambda c: (c["name"].lower(), c["path"]))
    not_graphed.sort(key=lambda c: (c["name"].lower(), c["path"]))
    return {"mode": "list" if sel is not None else "case",
            "graphed": graphed, "no_images": no_images,
            "copies": copies, "not_graphed": not_graphed}


def _base(path):
    """The file name of a path written on Windows or elsewhere."""
    p = str(path).rstrip("\\/")
    return p.replace("\\", "/").rsplit("/", 1)[-1] or str(path)


def counts(cov):
    """Section sizes, for headers, reports and the performance log."""
    if not cov:
        return {}
    return {k: len(cov.get(k) or []) for k in
            ("graphed", "no_images", "copies", "not_graphed")}


def summary_text(cov):
    """One sentence for the report cover and the header tooltip."""
    if not cov:
        return ""
    if cov.get("mode") == "group":       # one graph of a grouped set
        g, t = cov.get("group") or {}, cov.get("totals") or {}
        n = len(cov.get("graphed") or [])
        head = (f"{g.get('label')}: {n} document(s) linked by shared images"
                if not g.get("singles") else
                f"{g.get('label')}: {n} document(s) that share no image with "
                f"another document")
        return (f"{head}. The set as a whole: {t.get('graphed', 0)} "
                f"document(s) graphed in {g.get('of', 0)} group(s)"
                f"{' and one graph of documents on their own' if g.get('set_singles') else ''}; "
                f"{t.get('no_images', 0)} with nothing to show in this "
                f"scope; {t.get('copies', 0)} identical cop(ies) counted "
                f"under their document; {t.get('not_graphed', 0)} not "
                f"graphed. Each is listed, with the reason, on the index "
                f"page of the set.")
    c = counts(cov)
    s = (f"{c['graphed']} document(s) graphed; {c['no_images']} with "
         f"nothing to show in this scope; {c['copies']} identical cop(ies) "
         f"counted under their document; {c['not_graphed']} not graphed.")
    return s + (" Each is listed, with the reason, in the graph's Documents "
                "pane and at the end of reports made from it.")
