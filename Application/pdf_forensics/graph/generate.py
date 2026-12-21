"""
One image-relationship graph, from the database to its HTML file.

Used by the GUI and the command line, in the main process or, when several
graphs are made at once (1.3.0, build 2026-11-19), in a worker process each.
It reads the database and writes only its own output file; the caller logs,
registers the output and records the timings, in the order the graphs were
asked for, from the dict this returns.

Progress (build 2026-11-19b): generate_scope reports each stage through
progress(stage, info); generate_scopes passes these to the caller's
on_progress(scope, stage, info) on the caller's thread, from worker
processes too, and reports "finished" for a graph as soon as it ends (its
result is still handed back in the order listed). Every stage is timed
(t_load, t_thumbnails, t_build, t_network, t_write_html, t_custom_ui).
"""

import hashlib
import sqlite3
import time

THUMB_REPORT_EVERY = 250        # thumbnails between progress reports


def generate_scope(spec, progress=None):
    """
    spec: {"db": database path, "scope": scope name,
           "group_versions": bool, "out_path": output file,
           "case_number": str or None,
           "analysis_ids": ids of the documents to graph, or None for the
                           whole case (1.4.0: graph a list),
           "selection": selection.payload() of that list, or None,
           "selection_detail": the resolved list (ids, copy_lines,
                               not_analysed, not_in_case), or None}
    progress: optional callable(stage, info)

    Returns {"scope", "rows", "unique_images", "digest" (identifies the
    dataset, so two scopes that select the same data can be reported),
    "thumb_images", "t_thumb", "elapsed", "out_path", "thumbnails"
    (count), "timings" (seconds per stage), "nodes", "edges"};
    rows == 0 means no data (nothing written).
    """
    from pdf_forensics.graph.data import (load_data, load_image_bytes,
                                          load_findings_for_md5s)
    from pdf_forensics.graph.builder import (build_graph,
                                             build_image_metadata,
                                             build_document_metadata)
    from pdf_forensics.graph.thumbnails import make_thumbnail_data_uri

    def report(stage, **info):
        if progress:
            try:
                progress(stage, info)
            except Exception:
                pass

    t0 = time.perf_counter()
    timings = {}
    scope = spec["scope"]
    out = {"scope": scope, "rows": 0, "out_path": spec["out_path"],
           "timings": timings}
    report("loading")
    conn = sqlite3.connect(spec["db"])
    try:
        ids = spec.get("analysis_ids")
        rows = load_data(conn, scope=scope,
                         group_versions=spec["group_versions"],
                         analysis_ids=ids)
        if not rows:
            timings["t_load"] = time.perf_counter() - t0
            out["elapsed"] = time.perf_counter() - t0
            return out
        # Leave out widely shared images (build 2026-12-10)
        wide, wide_rows, only_wide = None, [], set()
        over = spec.get("leave_out_over")
        if over:
            from pdf_forensics.graph.sizing import leave_out_wide
            all_rows = rows
            rows, left, only_wide = leave_out_wide(
                rows, int(over), spec["group_versions"])
            from pdf_forensics.graph.sizing import lineages_only_wide
            n_lin = lineages_only_wide(all_rows, only_wide,
                                       bool(spec["group_versions"]))
            wide = {"over": int(over), "grouped": bool(spec["group_versions"]),
                    "images": left, "documents_only": n_lin,
                    "analyses_only": len(only_wide)}
            gone = {e["md5"] for e in left}
            wide_rows = [r for r in all_rows if r[6] in gone]
            out["left_out"] = {"over": int(over), "images": len(left),
                               "documents_only": n_lin,
                               "analyses_only": len(only_wide)}
            if not rows:
                out["left_out_all"] = True
                timings["t_load"] = time.perf_counter() - t0
                out["elapsed"] = time.perf_counter() - t0
                return out
        md5_set = {row[6] for row in rows}
        out["rows"] = len(rows)
        out["unique_images"] = len(md5_set)
        # rows are tuples of plain values: equal datasets, equal digests
        out["digest"] = hashlib.sha256(repr(rows).encode(
            "utf-8", "surrogatepass")).hexdigest()
        image_bytes = load_image_bytes(conn, md5_set)
        findings_by_md5 = load_findings_for_md5s(conn, md5_set,
                                                 analysis_ids=ids)
        from pdf_forensics.graph.coverage import graph_coverage, counts
        coverage = graph_coverage(conn, rows, spec.get("selection_detail"),
                                  wide_only=only_wide,
                                  wide_over=wide and wide["over"])
        out["coverage"] = counts(coverage)
        from pdf_forensics.graph.coverage import summary_text as _cst
        out["coverage_text"] = _cst(coverage)
        timings["t_load"] = time.perf_counter() - t0
        report("loaded", placements=len(rows), unique_images=len(md5_set))

        # the left-out images' pane: thumbnails, facts, where used
        wide_bytes = {}
        if wide:
            from pdf_forensics.graph.builder import build_image_metadata
            wide_bytes = load_image_bytes(conn, {e["md5"]
                                                 for e in wide["images"]})
            wmeta = build_image_metadata(wide_rows, {})
            wdocs = {}
            for r in wide_rows:
                wdocs.setdefault(r[6], set()).add(r[0])
            for e in wide["images"]:
                e["_docs"] = wdocs.get(e["md5"], set())
                m = wmeta.get(e["md5"], {})
                b = wide_bytes.get(e["md5"])
                if b:
                    t = make_thumbnail_data_uri(b[0], b[1], b[2], b[3])
                    if t:
                        e["thumbnail"] = t[0]
                for k in ("format", "width", "height", "usage"):
                    if k in m:
                        e[k] = m[k]

        if spec.get("groups"):
            # one graph per group of documents that share images, with an
            # index page (build 2026-12-10b)
            from pdf_forensics.graph import groups as _gg
            return _gg.generate_groups(
                conn, spec, rows, image_bytes, findings_by_md5, coverage,
                wide, wide_bytes, out, report, t0, timings, _render)

        md5_set_all = md5_set | {e["md5"] for e in (wide or {}).get(
            "images", [])}
        tf0 = time.perf_counter()
        image_bytes_all = dict(wide_bytes)
        image_bytes_all.update(image_bytes)
        image_files, fs_stats = full_size_files(conn, spec, md5_set_all,
                                                image_bytes_all)
        out["fullsize"] = fs_stats
        timings["t_fullsize"] = time.perf_counter() - tf0
        r = _render(conn, spec, rows, image_bytes, findings_by_md5, coverage,
                    wide, image_files, spec["out_path"], None, report,
                    timings)
        out.update({k: v for k, v in r.items() if not k.startswith("_")})
        if spec.get("keep_graph"):          # the command line's summary
            out["_rows"], out["_graph"] = rows, r["_graph"]
        out["elapsed"] = time.perf_counter() - t0
        return out
    finally:
        conn.close()


def _render(conn, spec, rows, image_bytes, findings_by_md5, coverage, wide,
            image_files, out_path, group, report, timings):
    """Thumbnails, graph, metadata and the HTML file for rows (one graph,
    or one group of a grouped set). Returns counts and timings."""
    from pdf_forensics.graph.builder import (build_graph,
                                             build_image_metadata,
                                             build_document_metadata)
    from pdf_forensics.graph.thumbnails import make_thumbnail_data_uri
    from pdf_forensics.graph.visualization import visualize_graph
    r = {}
    tt0 = time.perf_counter()
    thumbnails = {}
    md5s = {row[6] for row in rows}
    items = [(m, image_bytes[m]) for m in md5s if m in image_bytes]
    total = len(items)
    if group is None:
        report("thumbnails", done=0, total=total)
    for k, (md5, (blob, ext, w, h)) in enumerate(items, 1):
        thumb = make_thumbnail_data_uri(blob, ext, w, h)
        if thumb:
            thumbnails[md5] = thumb
        if group is None and k % THUMB_REPORT_EVERY == 0:
            report("thumbnails", done=k, total=total)
    r["t_thumb"] = time.perf_counter() - tt0
    timings["t_thumbnails"] = timings.get("t_thumbnails", 0) + r["t_thumb"]
    r["thumb_images"] = total
    r["thumbnails"] = len(thumbnails)

    tb0 = time.perf_counter()
    if group is None:
        report("building")
    G = build_graph(rows, thumbnails,
                    show_pages=bool(spec.get("show_pages", False)))
    image_meta = build_image_metadata(
        rows, {m: f for m, f in findings_by_md5.items() if m in md5s})
    doc_meta = build_document_metadata(rows)
    from pdf_forensics.graph import versions as _gv
    _gv.apply(G, image_meta, doc_meta, *_gv.version_facts(conn, rows))
    from pdf_forensics.graph.filters import document_facets
    facets = document_facets(conn, list(doc_meta))
    r["nodes"] = G.number_of_nodes()
    r["edges"] = G.number_of_edges()
    timings["t_build"] = timings.get("t_build", 0) + time.perf_counter() - tb0
    keep = md5s | {e["md5"] for e in (wide or {}).get("images", [])}
    files = {m: f for m, f in (image_files or {}).items() if m in keep}
    if wide:
        # what goes into the page: no document ids; in a group graph only
        # the left-out images in this group's documents, with their use
        # capped (build 2026-12-10b: a set of hundreds of group graphs must
        # not carry every left-out image hundreds of times)
        docs = {row[0] for row in rows}
        imgs = []
        for e in wide["images"]:
            if group is not None and not (e.get("_docs", set()) & docs):
                continue
            c = {k: v for k, v in e.items() if k != "_docs"}
            if group is not None and len(c.get("usage") or []) > 200:
                c["usage_total"] = len(c["usage"])
                c["usage"] = c["usage"][:200]
            imgs.append(c)
        total = len(wide["images"])
        wide = dict(wide, images=imgs)
        if group is not None:
            wide["set_total"] = total
    visualize_graph(G, image_meta, thumbnails, spec["db"],
                    doc_meta=doc_meta, output_path=out_path,
                    case_number=spec.get("case_number"),
                    scope=spec["scope"],
                    group_versions=spec["group_versions"],
                    selection=spec.get("selection"),
                    coverage=coverage, facets=facets, image_files=files,
                    wide=wide, group=group,
                    progress=(lambda st, info: report(st, **info))
                    if group is None else None,
                    timings=timings if group is None else {})
    r["_graph"] = G
    return r


def full_size_files(conn, spec, md5_set, image_bytes, graph_path=None,
                    view_dir=None):
    """Where each image's full-size view is (graph/fullsize.py). The
    folder index can be computed once for several graphs and passed in the
    spec as image_index ({md5: path}); else the folder (spec images_dir,
    default <database folder>/extracted_images) is indexed here."""
    from pdf_forensics.graph import fullsize as _fs
    index = spec.get("image_index")
    folder_found = True
    if index is None:
        folder = spec.get("images_dir") or _fs.default_images_dir(spec["db"])
        index, st = _fs.index_folder(folder, _fs.wanted_sizes(conn, md5_set))
        folder_found = st["folder_found"]
    else:
        folder_found = spec.get("image_folder_found", True)
    md5_list = list(md5_set)
    formats = {}
    if md5_list:
        for md5, ext in conn.execute(
                "SELECT md5_hash, MAX(format_ext) FROM image_data WHERE "
                f"md5_hash IN ({','.join('?' * len(md5_list))}) "
                "GROUP BY md5_hash", md5_list):
            formats[md5] = ext
    files, stats = _fs.prepare(index, md5_set, formats, image_bytes,
                               graph_path or spec["out_path"],
                               view_dir=view_dir)
    stats["folder_found"] = folder_found
    stats["text"] = _fs.summary_text(stats, folder_found)
    return files, stats


# -- worker side ----------------------------------------------------------

_EVENTS = None


def _init_worker(events):
    global _EVENTS
    _EVENTS = events


def _worker(spec):
    scope = spec["scope"]

    def progress(stage, info):
        if _EVENTS is not None:
            try:
                _EVENTS.put_nowait((scope, stage, info))
            except Exception:
                pass
    return generate_scope(spec, progress=progress)


# -- main side --------------------------------------------------------------

def generate_scopes(specs, workers=1, on_progress=None):
    """Generate several graphs, one process each when workers > 1.
    Yields (spec, result_or_exception) in the order of specs.
    on_progress(scope, stage, info), if given, is called on this thread for
    every stage of every graph, and with stage "finished" ({"elapsed"}) or
    "failed" as soon as a graph ends."""
    def notify(scope, stage, info):
        if on_progress:
            try:
                on_progress(scope, stage, info)
            except Exception:
                pass

    workers = max(1, min(int(workers or 1), len(specs)))
    if workers <= 1:
        for spec in specs:
            scope = spec["scope"]
            try:
                res = generate_scope(
                    spec, progress=lambda st, info, _s=scope:
                    notify(_s, st, info))
                notify(scope, "finished", {"elapsed": res.get("elapsed", 0),
                                           "rows": res["rows"]})
                yield spec, res
            except Exception as e:
                notify(scope, "failed", {"error": str(e)})
                yield spec, e
        return

    import multiprocessing as mp
    import queue as _queue
    from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
    ctx = mp.get_context("spawn")
    events = ctx.Queue()

    def drain():
        while True:
            try:
                scope, stage, info = events.get_nowait()
            except (_queue.Empty, OSError, ValueError, EOFError):
                return
            notify(scope, stage, info)

    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx,
                             initializer=_init_worker,
                             initargs=(events,)) as pool:
        futs = [pool.submit(_worker, s) for s in specs]
        announced = set()
        nxt = 0
        while nxt < len(futs):
            wait([f for f in futs[nxt:] if not f.done()] or futs[nxt:nxt + 1],
                 timeout=0.25, return_when=FIRST_COMPLETED)
            drain()
            for k, f in enumerate(futs):          # finished, any order
                if k in announced or not f.done():
                    continue
                announced.add(k)
                exc = f.exception()
                if exc is None:
                    r = f.result()
                    notify(specs[k]["scope"], "finished",
                           {"elapsed": r.get("elapsed", 0),
                            "rows": r["rows"]})
                else:
                    notify(specs[k]["scope"], "failed", {"error": str(exc)})
            while nxt < len(futs) and futs[nxt].done():   # in order
                f = futs[nxt]
                exc = f.exception()
                yield specs[nxt], (f.result() if exc is None else exc)
                nxt += 1
        drain()
