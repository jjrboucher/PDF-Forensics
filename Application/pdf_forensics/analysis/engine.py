"""
Main analysis orchestrator — analyze_pdf and process_pdfs.
"""

import os
import copy
import hashlib
from datetime import datetime, timezone

import io
import pymupdf
import pikepdf
from pikepdf import Name

from pdf_forensics.database import (
    init_db, FINDING_TYPE_DEFS, save_to_db, record_submission,
    check_pdf_already_analyzed,
)
from pdf_forensics.analysis.metadata import (
    extract_pdf_metadata, detect_pdf_versions, detect_linearization,
)
from pdf_forensics.analysis.images import (
    find_image_placements, build_image_map,
)
from pdf_forensics.analysis.transparency import (
    enrich_image_transparency,
    get_zorder_and_graphics_state,
)
from pdf_forensics.analysis.detectors import (
    extract_page_text, merge_text_over_white_box,
    analyze_form_xobject, check_overlapping_images,
    check_image_smasks, check_offpage_images,
    check_dpi_anomalies, check_text_overlays,
    check_content_stream_text_overlay, check_text_over_text,
    collect_page_fonts, check_font_anomalies,
)
from pdf_forensics.analysis.risk import (
    compute_risk_scores, compute_document_risk,
)
from pdf_forensics.analysis.doc_checks import (
    check_metadata_consistency, check_signature_coverage,
    check_structural_integrity, check_mixed_cameras,
    check_unapplied_redactions, extract_camera_info,
    check_version_anachronism, check_metadata_history,
    check_nonstandard_entries,
    missing_resource_refs, missing_refs_finding, check_byte_structure,
)
from pdf_forensics.analysis.timeline import (
    build_timeline, timeline_findings, timeline_rows, exif_dates,
)
from pdf_forensics.database import save_timeline
from pdf_forensics.analysis.commit import commit_analysis


def print_report(all_findings):
    """Print findings to console."""
    print()
    print("=" * 60)
    print("FINDINGS")
    print("=" * 60)
    print()

    findings = []
    for page_findings in all_findings.values():
        findings.extend(page_findings)

    if not findings:
        print("No image manipulation indicators detected.")
        return

    type_counts = {}
    for f in findings:
        type_counts[f["type"]] = type_counts.get(f["type"], 0) + 1

    print(f"{len(findings)} finding(s) across "
          f"{len(type_counts)} category/categories:\n")
    for t, count in type_counts.items():
        label = FINDING_TYPE_DEFS.get(t, (t, ""))[0]
        print(f"  [{t}] {label}: {count}")
    print()

    high_severity = {"BBOX_CROP", "EXPLICIT_CLIP", "OVERLAP", "OFFPAGE"}
    idx = 0
    for page_num in sorted(all_findings.keys()):
        for f in all_findings[page_num]:
            idx += 1
            severity = "!!!" if f["type"] in high_severity else " ! "
            print(f"--- Finding {idx} [{severity}] ---")
            print(f"  Page:    {page_num}")
            print(f"  Image:   {f['image']}")
            print(f"  Type:    {f['type']} - "
                  f"{FINDING_TYPE_DEFS.get(f['type'], ('',''))[0]}")
            print(f"  Detail:  {f['detail']}")
            print()



def _plain_error(e, pdf_path):
    """An exception's message without the file's path or name."""
    msg = str(e) or type(e).__name__
    for x in (os.path.abspath(pdf_path), str(pdf_path),
              os.path.basename(str(pdf_path))):
        if x:
            msg = msg.replace(x + ": ", "").replace(x, "the file")
    return msg.strip()



def page_pairs(doc_mu, doc_pk):
    """
    [(MuPDF page index, pikepdf page index)] for the pages both readers
    have (build 2026-11-24b). When they count the same pages, the pages
    pair in order, as always. When they do not (a damaged page tree), the
    pages are paired by object number, in MuPDF's order, so that each of
    MuPDF's pages is examined with the same page from pikepdf; pages only
    one reader lists are left out. Pairing by position could put one
    page's text beside another page's content when the extra page is not
    the last.
    """
    n_mu, n_pk = len(doc_mu), len(doc_pk.pages)
    if n_mu == n_pk:
        return [(i, i) for i in range(n_mu)]
    pk_index = {}
    for j, pg in enumerate(doc_pk.pages):
        try:
            obj = pg.obj if hasattr(pg, "obj") else pg
            pk_index.setdefault(obj.objgen[0], j)
        except Exception:
            continue
    pairs = []
    for i in range(n_mu):
        try:
            x = (doc_mu.page_xref(i) if hasattr(doc_mu, "page_xref")
                 else doc_mu[i].xref)
        except Exception:
            continue
        j = pk_index.get(x)
        if j is not None:
            pairs.append((i, j))
    return pairs


def _pairs_text(doc_mu, doc_pk):
    """How many pages both readers have, and which of MuPDF's are not
    examined, for the structural warning."""
    pairs = page_pairs(doc_mu, doc_pk)
    have = {i for i, _ in pairs}
    left = [i + 1 for i in range(len(doc_mu)) if i not in have]
    text = (f"the {len(pairs)} page(s) both readers find (matched by "
            f"object number) were examined" + (" (none)" if not pairs
                                               else ""))
    if left:
        shown = ", ".join(str(n) for n in left[:10])
        more = f" and {len(left) - 10} more" if len(left) > 10 else ""
        text += (f"; MuPDF's page(s) {shown}{more} could not be paired "
                 f"with a page pikepdf reads and were not examined")
    return text


def open_documents(pdf_path, password=None):
    """
    Open a PDF with both readers: (doc_mu, doc_pk, repair_findings).

    Build 2026-11-23. In a 12,745-file case, 88 documents were not
    analysed because pikepdf could not read their page tree ("root of
    pages tree has no /Kids array", 71) or found fewer pages than MuPDF
    (an IndexError, 16), although MuPDF opened them after repairing
    them. Now, when pikepdf cannot open the file, cannot read its pages,
    or counts a different number of pages from MuPDF, the document is
    analysed from a copy that MuPDF has repaired (and, if encrypted,
    decrypted), opened by both readers, so that their object numbers
    agree. A structural warning says so, and gives both page counts
    when they differ: pages that one reader finds and the other does
    not can be pages hidden from some viewers, or a damaged page tree.
    Byte-level checks (revisions, metadata history) still read the
    original file.

    Build 2026-11-23b: before saving the copy, MuPDF rewrites its page
    tree from MuPDF's page list (select), and the copy is used only if
    both readers then count the same pages. If no such copy can be made
    but pikepdf read the original, the original is analysed for the pages
    both readers have, with a structural warning saying how many.

    A wrong password still raises pikepdf.PasswordError, and a file
    neither reader can read raises RuntimeError with both reasons.
    """
    doc_mu = pymupdf.open(pdf_path)
    if password is not None and doc_mu.needs_pass:
        doc_mu.authenticate(password)
    pk_err, pk_pages, doc_pk = None, None, None
    try:
        doc_pk = (pikepdf.open(pdf_path, password=password)
                  if password is not None else pikepdf.open(pdf_path))
        pk_pages = len(doc_pk.pages)
    except pikepdf.PasswordError:
        doc_mu.close()
        raise
    except Exception as e:
        pk_err = e
    mu_pages = len(doc_mu)
    if pk_err is None and pk_pages == mu_pages:
        return doc_mu, doc_pk, []

    was_repaired = bool(getattr(doc_mu, "is_repaired", False))
    try:
        encrypted = bool((doc_mu.metadata or {}).get("encryption"))
    except Exception:
        encrypted = False
    copy, repair_err = None, None
    if mu_pages == 0:
        repair_err = RuntimeError("MuPDF finds no pages")
    else:
        copy_mu = copy_pk = None
        try:
            # Build 2026-11-23b: MuPDF's repair can find pages that the
            # file's page tree does not list; a copy saved as it stands
            # kept the broken tree, and pikepdf read fewer pages from it
            # (26 documents in a 12,745-file case). select() rewrites the
            # page tree from MuPDF's own page list (inherited page
            # attributes are copied onto the pages) before saving.
            try:
                doc_mu.select(list(range(mu_pages)))
            except Exception:
                pass
            data = doc_mu.tobytes(
                garbage=0,
                encryption=getattr(pymupdf, "PDF_ENCRYPT_NONE", 1))
            copy_mu = pymupdf.open(stream=data, filetype="pdf")
            copy_pk = pikepdf.open(io.BytesIO(data))
            copy_pages = len(copy_pk.pages)
            # Build 2026-11-24b: a copy whose readers still disagree is
            # used for the pages they share (see page_pairs) rather than
            # rejected; one 100-page file failed outright that way.
            copy = (copy_mu, copy_pk, copy_pages)
        except Exception as e:
            repair_err = e
            for d in (copy_mu, copy_pk):
                try:
                    if d is not None:
                        d.close()
                except Exception:
                    pass

    how = ("repaired" + (" and decrypted" if encrypted else "")
           + " by MuPDF")
    if pk_err is not None:
        why = (f"pikepdf could not read this file as it stands "
               f"({_plain_error(pk_err, pdf_path)})")
    else:
        why = (f"the two PDF readers disagree on the number of pages: "
               f"MuPDF finds {mu_pages}, pikepdf finds {pk_pages}. Pages "
               f"that one reader finds and the other does not can be "
               f"pages hidden from some viewers, or a damaged page tree")

    if copy is not None:
        doc_mu.close()
        if doc_pk is not None:
            try:
                doc_pk.close()
            except Exception:
                pass
        copy_mu, copy_pk, copy_pages = copy
        if copy_pages != len(copy_mu):
            return copy_mu, copy_pk, [{
                "image": None,
                "type": "STRUCTURAL_WARNING",
                "detail": (
                    f"Pages not fully analysed: {why}. The analysis used a "
                    f"copy {how}, in which MuPDF still finds "
                    f"{len(copy_mu)} page(s) and pikepdf {copy_pages}; "
                    f"{_pairs_text(copy_mu, copy_pk)}. Findings refer to "
                    f"that copy. A file that can only be read after repair "
                    f"has a damaged structure, which can come from faulty "
                    f"software or from changes made to the file's bytes "
                    f"directly; examine the original with other tools "
                    f"before relying on its structure."),
            }]
        return copy_mu, copy_pk, [{
            "image": None,
            "type": "STRUCTURAL_WARNING",
            "detail": (
                f"Document analysed from a repaired copy: {why}. "
                f"MuPDF opened the file"
                + (" after repairing its structure" if was_repaired else "")
                + f" ({mu_pages} page(s)); the analysis used a copy {how} "
                f"({copy_pages} page(s)). Findings refer to that copy: "
                f"object numbers are those MuPDF recovered, and anything "
                f"it reconstructed may differ from what other software "
                f"shows. A file that can only be read after repair has a "
                f"damaged structure, which can come from faulty software "
                f"or from changes made to the file's bytes directly; "
                f"examine the original with other tools before relying on "
                f"its structure."),
        }]

    why_copy = _plain_error(repair_err, pdf_path)
    if pk_err is None:
        # pikepdf read the original but no consistent copy could be made:
        # the original is analysed, as far as both readers have pages
        # (analyze_pdf analyses min(MuPDF, pikepdf) pages).
        doc_mu.close()
        doc_mu = pymupdf.open(pdf_path)
        if password is not None and doc_mu.needs_pass:
            doc_mu.authenticate(password)
        return doc_mu, doc_pk, [{
            "image": None,
            "type": "STRUCTURAL_WARNING",
            "detail": (
                f"Pages not fully analysed: {why}. A repaired copy could "
                f"not be made ({why_copy}), so the file was analysed as it "
                f"stands, and {_pairs_text(doc_mu, doc_pk)}. Examine the "
                f"file with other tools; its page tree is damaged or was "
                f"altered."),
        }]
    doc_mu.close()
    raise RuntimeError(
        f"Damaged file that neither PDF reader can read: pikepdf: "
        f"{_plain_error(pk_err, pdf_path)}; MuPDF: {why_copy}") from None


def analyze_pdf(pdf_path, db_path, extract_dir=None,
                store_images=True, conn=None, session=None,
                skip_duplicates=True, force=False,
                quiet=False, progress_callback=None,
                source_analysis_id=None, version_number=None,
                password=None, image_callback=None, defer=False):
    """
    Analyze a single PDF.

    Parameters:
      pdf_path          : path to the PDF file
      db_path           : SQLite database file (created if missing)
      extract_dir       : directory to write extracted image files to;
                          None means do not write images to disk
      store_images      : whether to store image bytes inside the database
      conn              : optional pre-opened sqlite connection (for batch
                          processing); if None, one is opened and closed
      session           : optional Session for forensic logging
      skip_duplicates   : if True, skip PDFs already in the database
                          (by MD5 match) unless force is True
      force             : if True, process even if already analyzed
      quiet             : if True, suppress all terminal output
      progress_callback : callable(page_num, total_pages) called after
                          each page is processed (for GUI progress)
      defer             : if True, analyse without touching the database
                          and return {"deferred": payload, ...}; the
                          payload is written later, in order, by
                          commit_analysis() (parallel analysis, see
                          analysis/parallel.py). conn and duplicate
                          checks are not used.

    Returns a dict summarising the run, or None if skipped/failed.
    """
    def _out(*args, **kwargs):
        if not quiet:
            print(*args, **kwargs)

    if not os.path.isfile(pdf_path):
        msg = f"File not found: {pdf_path}"
        _out(f"Error: {msg}")
        if session:
            session.log(msg, "error")
        return None

    _out("PDF Forensics")
    _out("=" * 60)
    _out(f"  File:     {os.path.basename(pdf_path)}")
    _out(f"  Path:     {os.path.abspath(pdf_path)}")
    _out(f"  Size:     {os.path.getsize(pdf_path):,} bytes")
    _out(f"  Database: {os.path.abspath(db_path)}")
    _out(f"  Store images in DB: {'yes' if store_images else 'no'}")

    # Performance log (no names or paths: the file is identified by MD5).
    from pdf_forensics import perf as _perf
    pf = _perf.get(session)
    lap = pf.lap
    pf.lap_reset()

    if session:
        pdf_md5 = hashlib.md5()
        with open(pdf_path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                pdf_md5.update(chunk)
        session.log_pdf_start(pdf_path, pdf_md5.hexdigest(),
                              os.path.getsize(pdf_path))
        pf.set("md5", pdf_md5.hexdigest())
        pf.set("size_mb", round(os.path.getsize(pdf_path) / 1048576, 2))

    if extract_dir:
        os.makedirs(extract_dir, exist_ok=True)
        _out(f"  Extract:  {os.path.abspath(extract_dir)}")
    else:
        _out(f"  Extract:  (disk extraction disabled)")

    own_conn = False
    if conn is None and not defer:
        conn = init_db(db_path, session=session)
        own_conn = True

    # Duplicate detection
    if skip_duplicates and not force and not defer:
        already, info = check_pdf_already_analyzed(conn, pdf_path)
        if already:
            msg = (f"Already analyzed: {info['pdf_filename']} "
                   f"on {info['analyzed_at']}")
            _out(f"  SKIPPED — {msg}")
            if session:
                session.log(
                    f"  Skipped: {os.path.basename(pdf_path)} is "
                    f"byte-identical to {info['pdf_filename']} (already "
                    f"analysed {info['analyzed_at']}); not re-analysed")
            record_submission(conn, pdf_path, "duplicate", session=session,
                              analysis_id=info.get("id"),
                              duplicate_of=info.get("pdf_filename"),
                              is_version=version_number is not None)
            if own_conn:
                conn.close()
            return {"pdf": pdf_path, "skipped": True,
                    "reason": msg, "duplicate_of": info.get("pdf_filename")}

    # password is the empty/real password that opens an encrypted file
    # (found by process_pdfs). pikepdf takes it directly; PyMuPDF opens
    # then authenticates. Harmless for unencrypted files.
    from pdf_forensics import _mupdf as _mu
    _mu.silence()
    doc_mu, doc_pk, repair_findings = open_documents(pdf_path, password)
    if repair_findings and session:
        for _rf in repair_findings:
            session.log(f"  {_rf['detail']}", "warning")

    _mu.drain(session, os.path.basename(pdf_path))
    # The pages both readers have (they agree unless the file is damaged;
    # see open_documents and page_pairs). Pages are numbered as MuPDF
    # numbers them.
    pairs = page_pairs(doc_mu, doc_pk)
    total_pages = len(pairs)
    page_pad = len(str(max(total_pages, len(doc_mu))))
    _out(f"  Pages:    {total_pages}")

    # Extract PDF metadata and detect prior versions
    pdf_metadata = extract_pdf_metadata(doc_pk, doc_mu)
    pdf_versions = detect_pdf_versions(pdf_path)
    # Linearized (web-optimized) files legitimately carry two %%EOF
    # markers; record the linearization state so the %%EOF count can be
    # interpreted correctly downstream. If the file head could not be
    # read the state is recorded as 'indeterminate' rather than guessed.
    linearized = detect_linearization(pdf_path)
    pf.set("pages", len(doc_mu))
    pf.set("revisions", len(pdf_versions or []))
    pdf_metadata.append(("catalog", "linearized",
                         "indeterminate" if linearized is None
                         else str(linearized)))
    _out(f"  Metadata: {len(pdf_metadata)} entries")
    _out(f"  Versions: {len(pdf_versions)} %%EOF marker(s)"
         + (" — incremental updates present!"
            if len(pdf_versions) > 1 else ""))
    _out()

    all_findings = {}
    page_data = {}
    total_extracted = 0
    doc_font_spans = []   # accumulated across pages for font analysis (ANAL-03)
    doc_cameras = {}      # {label: (make, model)} for mixed-camera check
    doc_exif_dates = []   # photo capture dates for the timeline
    # One extraction per image per document (an image placed on every page
    # is extracted, and its EXIF read, once): see analysis/images.py.
    _img_cb_last = [0.0]  # last image_callback time (throttle)
    doc_image_cache = {}  # xref -> extraction result
    _reused_images = {}   # xref -> bytes, images seen only on reused pages
    _form_results = {}    # form XObject objgen -> its findings (template)
    exif_done = set()     # xrefs whose camera / capture dates were read
    img_stats = {}        # cache_hits across documents (prior versions)
    from pdf_forensics.analysis import detectors as _det
    _rects0 = dict(_det.RECT_STATS)
    lap("open")

    # Reuse of unchanged pages in prior versions (analysis/page_reuse.py).
    from pdf_forensics.analysis import page_reuse as _pr
    if version_number is None:
        _pr.clear()                      # a new lineage starts
    _reuse_on = _pr.enabled()
    _verify = _pr.verify_mode()
    _fp_memo = {}

    def _write_page_images(label_to_info):
        """Write a page's images to the document's folder (both paths)."""
        nonlocal total_extracted
        for label in sorted(label_to_info.keys()):
            info = label_to_info[label]
            _out(f"    {label}.{info['ext']}")
            if extract_dir and info.get("image_bytes"):
                filename = f"{label}.{info['ext']}"
                filepath = os.path.join(extract_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(info["image_bytes"])
                total_extracted += 1
                # Live count for the GUI (throttled to ~4 updates a second)
                if image_callback is not None:
                    _now = __import__("time").monotonic()
                    if _now - _img_cb_last[0] >= 0.25:
                        _img_cb_last[0] = _now
                        try:
                            image_callback(total_extracted)
                        except Exception:
                            pass
        # Exact count at the end of the page's images.
        if image_callback is not None and total_extracted:
            try:
                image_callback(total_extracted)
            except Exception:
                pass

    def _camera_and_dates(label_to_info):
        """Camera and capture dates, once per unique image."""
        for label in sorted(label_to_info):
            xref = label_to_info[label].get("xref")
            if xref in exif_done:
                continue
            exif_done.add(xref)
            cam = extract_camera_info(
                label_to_info[label].get("image_bytes"),
                label_to_info[label].get("ext"))
            if cam:
                doc_cameras[label] = cam
            doc_exif_dates.extend(exif_dates(
                label, label_to_info[label].get("image_bytes"),
                label_to_info[label].get("ext")))

    for page_pos, (page_idx, pk_idx) in enumerate(pairs, 1):
        page_num = page_idx + 1
        page_mu = doc_mu[page_idx]
        page_pk = doc_pk.pages[pk_idx]

        # Unchanged page of a prior version: reuse its results.
        _key = None
        _hit = None
        if _reuse_on:
            _fp = _pr.fingerprint(page_pk, _fp_memo)
            _key = (page_num, page_pad, _fp) if _fp else None
            if version_number is not None and _key is not None:
                _hit = _pr.get(_key)
            lap("page_fingerprint")
        if _hit is not None and not _verify:
            (label_to_info, transparency, findings, risk_scores,
             page_fonts) = _hit
            pf.add("pages_reused")
            pf.add("image_placements", len(label_to_info))
            # Statistics only. The reused page must NOT write into
            # doc_image_cache: a stripped entry there (bytes without format
            # or size) made a later, changed page that uses the same image
            # drop it (1.2.0, fixed in build 2026-11-05).
            for _info in label_to_info.values():
                _reused_images.setdefault(
                    _info.get("xref"), len(_info.get("image_bytes") or b""))
            _write_page_images(label_to_info)
            _camera_and_dates(label_to_info)
            doc_font_spans.extend(page_fonts)
            all_findings[page_num] = findings
            page_data[page_num] = {
                "label_to_info": label_to_info,
                "transparency": transparency,
                "findings": findings,
                "risk_scores": risk_scores,
            }
            if progress_callback:
                progress_callback(page_pos, total_pages)
            lap("page_reused")
            continue

        # Parse the page content stream ONCE and extract page text
        # ONCE; both are shared by every consumer below instead of
        # each detector re-doing the work (previously 3 parses and
        # 3 text extractions per page). On failure the shared value
        # is None and each consumer falls back to its own
        # extraction, preserving its original error behaviour.
        try:
            page_ops = list(pikepdf.parse_content_stream(page_pk))
            pf.add("operators", len(page_ops))
        except Exception:
            page_ops = None
        page_text = extract_page_text(page_mu)

        # Build image map from content stream
        placements, label_to_info, xref_to_labels, \
            form_xref_to_labels = \
            build_image_map(page_pk, page_num, page_pad, doc_mu,
                            content_ops=page_ops,
                            doc_cache=doc_image_cache, stats=img_stats)
        pf.add("image_placements", len(label_to_info))
        lap("image_map")

        img_count = len(label_to_info)
        _write_page_images(label_to_info)
        lap("image_files")

        # Z-order and graphics state
        gstate_per_do = get_zorder_and_graphics_state(
            page_pk, content_ops=page_ops)
        transparency = enrich_image_transparency(
            label_to_info, placements, gstate_per_do, page_pk
        )
        lap("transparency")

        # Print transparency info
        for label, t in sorted(transparency.items()):
            parts = [f"z={t['z_order']}"]
            if t["opacity"] < 1.0:
                parts.append(f"opacity={t['opacity']:.0%}")
            if t["blend_mode"] != "/Normal":
                parts.append(f"blend={t['blend_mode']}")
            if t["has_smask"]:
                parts.append("SMask")
            if t["in_transparency_group"]:
                parts.append("TransparencyGroup")
            if len(parts) > 1 or t["opacity"] < 1.0 or t["has_smask"]:
                _out(f"      {label}: {', '.join(parts)}")

        findings = []
        _missing = missing_resource_refs(page_pk)
        if _missing:
            findings.append(missing_refs_finding(page_num, _missing))

        # Analyze Form XObjects for cropping / clipping
        xobjects = page_pk.get("/Resources", {}).get("/XObject", {})
        analyzed_forms = set()
        for xobj_name, xobj_ref in xobjects.items():
            try:
                resolved = (xobj_ref.resolve()
                            if hasattr(xobj_ref, "resolve")
                            else xobj_ref)
            except Exception:
                continue
            if not hasattr(resolved, "get"):          # missing object
                continue
            if resolved.get("/Subtype") != Name("/Form"):
                continue

            form_objnum = (xobj_ref.objgen[0]
                           if hasattr(xobj_ref, "objgen") else None)

            if form_objnum in analyzed_forms:
                continue
            analyzed_forms.add(form_objnum)

            image_labels = form_xref_to_labels.get(form_objnum, [])
            # A form used on many pages (a letterhead, a page template) is
            # analysed once per document. Its findings depend only on the
            # form's content and on the page's image labels, which appear
            # only in the "image" field; later pages reuse the findings
            # with their own labels (as analyze_form_xobject would set
            # them). In verification mode it is analysed every time and
            # compared.
            _label_str = (", ".join(image_labels) if image_labels
                          else str(xobj_name))
            _fkey = getattr(xobj_ref, "objgen", None)
            _tmpl = _form_results.get(_fkey) if _fkey else None
            if _tmpl is not None and not _verify:
                for _f in _tmpl:
                    _g = copy.deepcopy(_f)
                    _g["image"] = _label_str
                    findings.append(_g)
                pf.add("forms_reused")
            else:
                _fresh = []
                analyze_form_xobject(resolved, xobj_name, page_num,
                                     _fresh, image_labels)
                if _verify:
                    # The fast path for image-less forms against the full
                    # walk (analysis/detectors.py analyze_form_xobject).
                    _full = []
                    analyze_form_xobject(resolved, xobj_name, page_num,
                                         _full, image_labels, fast=False)
                    if _pr.same_findings(_full, _fresh):
                        pf.add("forms_fast_verified")
                    else:
                        pf.add("forms_fast_mismatch")
                        if session:
                            session.log(f"  Form fast-path check: form "
                                        f"{xobj_name} on page {page_num} "
                                        f"differs from the full analysis "
                                        f"(full results used)", "warning")
                        _fresh = _full
                if _tmpl is not None:
                    _cmp = []
                    for _f in _tmpl:
                        _g = copy.deepcopy(_f)
                        _g["image"] = _label_str
                        _cmp.append(_g)
                    if _pr.same_findings(_cmp, _fresh):
                        pf.add("forms_verified")
                    else:
                        pf.add("forms_mismatch")
                        if session:
                            session.log(f"  Form reuse check: form "
                                        f"{xobj_name} on page {page_num} "
                                        f"differs from its reused "
                                        f"findings (full results used)",
                                        "warning")
                elif _fkey:
                    try:
                        _form_results[_fkey] = copy.deepcopy(_fresh)
                    except Exception:
                        pass
                findings.extend(_fresh)
        lap("det_forms")

        check_overlapping_images(page_mu, page_num, findings,
                                 label_to_info, transparency)
        lap("det_overlap")
        check_image_smasks(page_pk, page_num, findings, label_to_info)
        check_offpage_images(page_mu, page_num, findings, label_to_info)
        lap("det_smask_offpage")
        check_text_overlays(page_pk, page_mu, page_num, findings,
                            text_page=page_text)
        lap("det_text_overlay")
        _n_before = len(findings)
        check_content_stream_text_overlay(
            page_pk, page_mu, page_num, findings,
            content_ops=page_ops)
        if _verify:
            # The grid-indexed detector against the original.
            from pdf_forensics.analysis.detectors import (
                _check_content_stream_text_overlay_reference as _cs_ref)
            _ref = []
            _cs_ref(page_pk, page_mu, page_num, _ref, content_ops=page_ops)
            if _pr.same_findings(_ref, findings[_n_before:]):
                pf.add("cs_overlay_verified")
            else:
                pf.add("cs_overlay_mismatch")
                if session:
                    session.log(f"  Overlay detector check: page {page_num} "
                                f"differs from the original detector "
                                f"(original results used)", "warning")
                del findings[_n_before:]
                findings.extend(_ref)
        lap("det_cs_overlay")
        check_text_over_text(page_mu, page_num, findings,
                             page_pk=page_pk, text_page=page_text)
        lap("det_text_over_text")
        # One white box with text painted on it is ONE alteration; the
        # text-over-text detector also fires on that text (the hidden
        # original glyphs are still extractable). Fold those into the
        # white-box finding so counts and risk reflect one edit.
        _merged_list, _n_merged = merge_text_over_white_box(findings)
        if _n_merged:
            findings[:] = _merged_list
            if session:
                session.log(f"  Page {page_num}: {_n_merged} "
                            f"text-over-text detection(s) consolidated "
                            f"into a white-box alteration")
        findings.extend(check_unapplied_redactions(page_pk, page_num))
        lap("det_redactions")

        # Collect EXIF capture-device info for the document-level
        # mixed-camera check (cheap: reads only Make/Model tags).
        _camera_and_dates(label_to_info)
        page_fonts = collect_page_fonts(
            page_mu, page_num, text_page=page_text)
        doc_font_spans.extend(page_fonts)

        # Compute per-image risk scores from the findings on this page
        risk_scores = compute_risk_scores(findings, label_to_info)

        all_findings[page_num] = findings
        page_data[page_num] = {
            "label_to_info": label_to_info,
            "transparency": transparency,
            "findings": findings,
            "risk_scores": risk_scores,
        }

        # Snapshot for reuse by later prior versions; in verification mode,
        # compare with the reused results this page would have had.
        if _key is not None:
            _now_results = (label_to_info, transparency, findings,
                            risk_scores, page_fonts)
            if _hit is not None:
                if _pr.same(_hit, _now_results):
                    pf.add("reuse_verified")
                else:
                    pf.add("reuse_mismatch")
                    if session:
                        session.log(f"  Page reuse check: page {page_num} "
                                    f"of this prior version differs from "
                                    f"the reused results (full results "
                                    f"used)", "warning")
            _pr.put(_key, _now_results)

        if progress_callback:
            progress_callback(page_pos, total_pages)
        lap("page_other")

    _all_imgs = {x: len(v.get("image") or b"")
                 for x, v in doc_image_cache.items() if v}
    for _x, _n in _reused_images.items():
        _all_imgs.setdefault(_x, _n)
    pf.set("unique_images", len(_all_imgs))
    pf.set("cache_hits", img_stats.get("cache_hits", 0))
    pf.set("image_mb", round(sum(_all_imgs.values()) / 1048576, 2))

    # Document-level DPI anomaly detection (runs after all pages)
    dpi_findings = check_dpi_anomalies(page_data)
    if dpi_findings:
        for df in dpi_findings:
            pg = df["page_num"]
            if pg in page_data:
                page_data[pg]["findings"].append(df)
                if pg in all_findings:
                    all_findings[pg].append(df)
                else:
                    all_findings[pg] = [df]
                # Recompute risk scores for affected pages
                page_data[pg]["risk_scores"] = compute_risk_scores(
                    page_data[pg]["findings"],
                    page_data[pg]["label_to_info"])

    # Document-level font consistency analysis (ANAL-03), runs after all
    # pages so the dominant body font can be established document-wide.
    font_findings = check_font_anomalies(doc_font_spans)
    if font_findings:
        for ff in font_findings:
            pg = ff["page_num"]
            if pg in page_data:
                page_data[pg]["findings"].append(ff)
                if pg in all_findings:
                    all_findings[pg].append(ff)
                else:
                    all_findings[pg] = [ff]
                page_data[pg]["risk_scores"] = compute_risk_scores(
                    page_data[pg]["findings"],
                    page_data[pg]["label_to_info"])

    lap("font_dpi")
    # Extract reviewer comments / markup annotations before closing.
    try:
        from pdf_forensics.analysis.comments import extract_comments
        pdf_comments = extract_comments(doc_pk)
    except Exception:
        pdf_comments = []

    # Document-level checks (analysis/doc_checks.py): metadata
    # consistency, signature ByteRange coverage, structural integrity,
    # and cross-image capture-device consistency. Run before the
    # documents close (signature/structural checks need doc_pk).
    doc_findings = list(repair_findings)
    lap("comments")
    doc_findings.extend(check_metadata_consistency(pdf_metadata))
    doc_findings.extend(check_signature_coverage(doc_pk, pdf_path))
    # Metadata changed by later revisions, and ExifTool's update marker:
    # submitted files only (a prior version is a subset of that history).
    lap("doc_checks")
    if version_number is None:
        doc_findings.extend(check_metadata_history(pdf_path,
                                                   password=password))
    lap("metadata_history")
    # Non-standard entries (1.4.2); which revision added each key is
    # traced for submitted files only, like the metadata history.
    doc_findings.extend(check_nonstandard_entries(
        doc_pk, pdf_path if version_number is None else None, password))
    doc_findings.extend(check_structural_integrity(doc_pk))
    if version_number is None:
        doc_findings.extend(check_byte_structure(pdf_path))
    doc_findings.extend(check_mixed_cameras(doc_cameras))
    # Revision history is examined on the submitted file only; a prior
    # version analysed in its own right is a subset of that history.
    doc_findings.extend(check_version_anachronism(
        doc_pk, pdf_path, pdf_metadata, password=password,
        history=(version_number is None)))
    # Timeline: every timestamp in every revision, normalised to UTC.
    # Built for submitted files only; a prior version analysed in its own
    # right is already part of its parent's timeline.
    lap("version_checks")
    timeline = None
    if version_number is None:
        try:
            timeline = build_timeline(pdf_path, password=password,
                                      exif=doc_exif_dates)
            doc_findings.extend(timeline_findings(timeline))
            if session:
                session.log(
                    f"  Timeline: {len(timeline['occurrences'])} timestamp(s) "
                    f"in {len(timeline['revisions'])} revision(s) "
                    f"({', '.join(timeline['revisions'])}), "
                    f"{len(timeline['issues'])} inconsistency(ies), "
                    f"{timeline['assumed_utc']} with no timezone "
                    f"(assumed UTC)")
        except Exception as e:
            timeline = None
            if session:
                session.log(f"  Timeline analysis failed: {e}", "warning")

    if doc_findings and session:
        for df in doc_findings:
            session.log(f"  Document-level finding: {df['type']}")
            for w in df.get("_all_warnings", []):
                session.log(f"    qpdf: {w}")

    lap("timeline")
    _mu.drain(session, os.path.basename(pdf_path))
    doc_mu.close()
    doc_pk.close()

    # Document-level risk: aggregate page/document-level findings (text
    # overlays, font anomalies, unapplied redactions) and document-wide
    # findings (metadata anomalies, signature coverage, mixed cameras,
    # structural warnings) plus the presence of reviewer comments into a
    # per-page and a document-wide score. Kept separate from the
    # per-image scores so document-level signals draw the examiner's eye
    # in ranked views instead of being detected but invisible.
    page_risk_scores, doc_risk = compute_document_risk(
        all_findings, pdf_comments, doc_findings)
    for pg, pd in page_data.items():
        pd["page_risk"] = page_risk_scores.get(pg, 0)

    # Document-level findings carry no page of their own; they are
    # stored attached to page 1 (their detail text identifies them as
    # document-level) so they appear in the findings reports. They are
    # deliberately merged AFTER risk computation so they never count
    # toward page 1's page-level score.
    if doc_findings:
        first_page = min(page_data.keys(), default=None)
        if first_page is not None:
            for df in doc_findings:
                df.pop("_all_warnings", None)
                df.pop("_temporal", None)
            page_data[first_page]["findings"].extend(doc_findings)
            all_findings.setdefault(first_page, []).extend(doc_findings)
        elif session:
            session.log("  Warning: document-level findings could not "
                        "be stored (document has no pages).")

    if not quiet:
        print_report(all_findings)
        if doc_risk:
            _out(f"  Document risk score: {doc_risk} "
                 f"(highest page: {max(page_risk_scores.values(), default=0)})")

    lap("risk")
    for _k in ("verified", "mismatch"):
        _n = _det.RECT_STATS[_k] - _rects0[_k]
        if _n:
            pf.add("rects_" + _k, _n)
    if (_det.RECT_STATS["mismatch"] > _rects0["mismatch"]) and session:
        session.log("  Image positions: the one-pass reading differed from "
                    "get_image_rects on a page of this document; "
                    "get_image_rects is used for the rest of the run "
                    "(results unaffected)", "warning")
    # Converted here so a failure stays limited to the timeline, as when it
    # was stored directly ("Timeline could not be stored", logged on commit).
    _tl_rows, _tl_err = None, None
    if timeline is not None:
        try:
            _tl_rows = timeline_rows(timeline)
        except Exception as e:
            _tl_err = str(e)
    payload = {
        "pdf_path": pdf_path,
        "db_path": db_path,
        "total_pages": total_pages,
        "page_data": page_data,
        "pdf_metadata": pdf_metadata,
        "pdf_versions": pdf_versions,
        "store_images": store_images,
        "comments": pdf_comments,
        "doc_risk": doc_risk,
        "source_analysis_id": source_analysis_id,
        "version_number": version_number,
        "timeline_rows": _tl_rows,
        "timeline_error": _tl_err,
        "total_findings": sum(len(f) for f in all_findings.values()),
        "total_extracted": total_extracted,
        "extract_dir": extract_dir,
    }
    if defer:
        return {"deferred": payload, "pdf": pdf_path,
                "total_pages": total_pages,
                "total_findings": payload["total_findings"],
                "total_extracted": total_extracted}
    summary = commit_analysis(conn, payload, session=session, quiet=quiet)
    if own_conn:
        conn.close()
    return summary


def process_pdfs(pdf_paths, db_path, output_dir=None,
                 store_images=True, extract_to_disk=True,
                 session=None, skip_duplicates=True, force=False,
                 quiet=False, progress_callback=None,
                 password_manager=None):
    """
    Process one or more PDFs in a single batch.

    For each PDF, an extraction subfolder is created under
    output_dir (named after the PDF basename without extension).
    If output_dir is None and extract_to_disk is True, defaults to
    a per-PDF folder in the current working directory.
    """
    conn = init_db(db_path, session=session)
    summaries = []
    skipped = 0
    # Performance log for the run (flags and counts only, no names).
    from pdf_forensics import perf as _perf
    from pdf_forensics.analysis.images import clear_image_cache
    clear_image_cache()
    pf = _perf.get(session)
    pf.run_begin("analysis", len(pdf_paths), interface="command line",
                 store_images=bool(store_images),
                 extract_to_disk=bool(extract_to_disk),
                 skip_duplicates=bool(skip_duplicates),
                 password_list=password_manager is not None,
                 prior_versions="not extracted (command line)")

    failed = 0
    not_found = 0
    encrypted_unopened = 0
    for pdf_path in pdf_paths:
        if not os.path.isfile(pdf_path):
            msg = f"Skipping (not found): {pdf_path}"
            if not quiet:
                print(msg)
            if session:
                session.log(msg, "warning")
            record_submission(conn, pdf_path, "not_found", session=session)
            not_found += 1
            continue

        if extract_to_disk:
            base = os.path.splitext(os.path.basename(pdf_path))[0]
            # A name Windows can create as given (see pathutil.safe_name)
            from pdf_forensics.pathutil import safe_name
            if output_dir:
                pdf_extract_dir = os.path.join(output_dir,
                                               safe_name(base, output_dir))
            else:
                pdf_extract_dir = safe_name(base + "_images", ".")
        else:
            pdf_extract_dir = None

        # Encryption: find a password that opens the file (empty first,
        # then known-good, then the supplied list). Always run, so
        # permissions-only files open and genuinely locked files are
        # recorded even when no list was supplied; a locked file no
        # password opens is recorded and skipped, not analysed.
        pf.file_begin("submitted")
        from pdf_forensics import passwords as _pw
        enc = _pw.resolve_file_password(conn, pdf_path, password_manager,
                                        session=session, quiet=quiet)
        pf.lap("encryption")
        if enc["skip"]:
            encrypted_unopened += 1
            pf.file_end("encrypted, not opened")
            continue
        file_password = enc["password"]
        try:
            summary = analyze_pdf(
                pdf_path, db_path,
                extract_dir=pdf_extract_dir,
                store_images=store_images,
                conn=conn,
                session=session,
                skip_duplicates=skip_duplicates,
                force=force,
                quiet=quiet,
                progress_callback=progress_callback,
                password=file_password,
            )
            if summary:
                if summary.get("skipped"):
                    skipped += 1
                    pf.file_end("skipped (identical copy)")
                else:
                    summaries.append(summary)
                    pf.file_end("ok")
                    if password_manager is not None and summary.get("analysis_id"):
                        try:
                            conn.execute(
                                "UPDATE encryption SET analysis_id=? WHERE "
                                "id=(SELECT MAX(id) FROM encryption WHERE "
                                "pdf_path=?)",
                                (summary["analysis_id"],
                                 os.path.abspath(pdf_path)))
                            conn.commit()
                        except Exception:
                            pass
        except Exception as e:
            if not quiet:
                print(f"Error processing {pdf_path}: {e}")
            if session:
                session.log_pdf_error(pdf_path, e)
            record_submission(conn, pdf_path, "failed", session=session,
                              reason=e)
            failed += 1
            pf.file_end(f"failed ({_perf.error_label(e)})")
        if not quiet:
            print()

    # Planner statistics for the new indexes (see database.refresh_statistics).
    _t_stats = __import__("time").perf_counter()
    from pdf_forensics.database import refresh_statistics
    refresh_statistics(conn)
    pf.event("database", "statistics",
             __import__("time").perf_counter() - _t_stats)
    conn.close()
    pf.run_end()

    line = (f"{len(pdf_paths)} submitted: {len(summaries)} analysed, "
            f"{skipped} skipped as identical copies of files already "
            f"analysed, {failed} failed"
            + (f", {encrypted_unopened} encrypted and not opened"
               if encrypted_unopened else "")
            + (f", {not_found} not found" if not_found else ""))
    if not quiet:
        print(f"  {line}")
    if session:
        session.log(f"Run summary: {line}")

    return summaries


def extract_prior_versions(pdf_path, output_dir, session=None,
                           password=None, name=None, written=None):
    """
    Extract prior versions of a PDF from incremental updates.

    Each %%EOF marker in the file delimits a version. The first
    %%EOF is version 1 (original), the second is version 2, etc.
    The full file is the final version.

    Only extracts if 2+ %%EOF markers are found. Extracted files
    are saved as {basename}_version1.pdf, {basename}_version2.pdf, etc.
    The final version is not extracted (it's the original file).

    Parameters:
      pdf_path   : path to the PDF file
      output_dir : directory to write extracted versions into
      session    : optional Session for logging
      name       : the name to base the version folder and files on, when
                   it must differ from the PDF's own name (two submitted
                   files with the same name get separate folders; see
                   analysis/parallel.unique_stems)
      written    : optional list; each written version path is appended
                   as (path, existed_before) so a caller can undo the
                   extraction if the file turns out to be a duplicate

    Returns a list of extracted file paths (empty if no prior versions).
    """
    from pdf_forensics.analysis.metadata import detect_pdf_versions

    versions = detect_pdf_versions(pdf_path)
    if len(versions) <= 1:
        return []

    try:
        with open(pdf_path, "rb") as f:
            data = f.read()
    except Exception as e:
        if session:
            session.log(f"  Could not read {pdf_path}: {e}", "error")
        return []

    output_dir = os.path.normpath(output_dir)
    basename = os.path.splitext(os.path.basename(pdf_path))[0]
    stem = name or basename

    # Only extract %%EOF markers that end a genuine, usable earlier version.
    # A linearized file's first %%EOF (end of the first-page section) and
    # markers whose bytes do not form a usable PDF are recorded and skipped;
    # extracting them produced small non-PDF fragments that were then
    # mis-reported (e.g. as password-protected). password is the parent's,
    # tried first because a genuine earlier version shares its encryption.
    from pdf_forensics.analysis.metadata import classify_prior_versions
    checks = classify_prior_versions(data, password=password)
    usable = {c["version_number"] for c in checks
              if c["status"] in ("valid", "encrypted")}
    for c in checks:
        if c["version_number"] in usable:
            continue
        if session:
            if c["status"] == "linearization":
                session.log(f"  Not a prior version: %%EOF {c['version_number']}"
                            f" at byte {c['eof_offset']:,} in "
                            f"{os.path.basename(pdf_path)} ends the "
                            f"linearization first-page section (the file is "
                            f"linearized for fast web view).")
            else:
                session.log(f"  Not extracted: the {c['size']:,} bytes up to "
                            f"%%EOF {c['version_number']} (byte "
                            f"{c['eof_offset']:,}) of "
                            f"{os.path.basename(pdf_path)} are not a usable "
                            f"PDF: {c['reason']}.")
    versions = [v for v in versions if v[0] in usable] + [versions[-1]]
    if len(versions) <= 1:
        return []

    # Keep the extracted-version paths within Windows' 260-character limit.
    # The document name would otherwise appear twice (the "_versions"
    # folder and each "_versionN.pdf" file) on top of a possibly deep
    # case path, and a path over 260 characters cannot be reopened by the
    # PDF libraries (pikepdf / PyMuPDF), so analysis of the extracted
    # version fails with "No such file or directory" and the folder looks
    # empty. When the full name does not fit, it is shortened and a short
    # hash of the original name is appended so it stays unique and the
    # "_versionN.pdf" suffix (used to identify the version) is preserved.
    max_vnum = max(v for v, _ in versions[:-1])
    suffix_len = len(f"_version{max_vnum}.pdf")           # longest filename tail
    # Budget: output_dir \ {base}_versions \ {base}{suffix}; keep margin.
    fixed = len(os.path.abspath(output_dir)) + 2 + len("_versions") + suffix_len
    allow = 255 - fixed
    safe_base = stem
    if allow < len(stem) * 2:
        per_name = max(8, allow // 2 - 8)                 # room for a hash tag
        tag = "~" + hashlib.md5(stem.encode("utf-8", "replace")
                                ).hexdigest()[:6]
        safe_base = stem[:per_name].rstrip(" .") + tag
        if session:
            session.log(
                f"  Note: shortening extracted-version names for "
                f"{basename!r} to stay within the Windows path limit "
                f"(using {safe_base!r}).")

    version_dir = os.path.join(output_dir, safe_base + "_versions")
    try:
        os.makedirs(version_dir, exist_ok=True)
    except OSError as e:
        if session:
            session.log(f"  Could not create version folder for "
                        f"{basename!r}: {e}", "error")
        return []

    extracted = []
    for version_num, eof_offset in versions[:-1]:
        end_pos = eof_offset + 5  # len(b"%%EOF")
        while end_pos < len(data) and data[end_pos:end_pos+1] in (
                b"\r", b"\n", b" "):
            end_pos += 1

        version_data = data[:end_pos]
        version_filename = f"{safe_base}_version{version_num}.pdf"
        version_path = os.path.join(version_dir, version_filename)

        existed = os.path.exists(version_path)
        try:
            with open(version_path, "wb") as f:
                f.write(version_data)
        except OSError as e:
            # Do not queue a path that was not written: that would be
            # recorded as a failed analysis of a non-existent file.
            if session:
                session.log(
                    f"  Could not write version {version_num} of "
                    f"{basename!r}: {e}", "error")
            continue

        extracted.append(version_path)
        if written is not None:
            written.append((version_path, existed))
        if session:
            session.log(
                f"  Extracted version {version_num}: "
                f"{version_filename} ({len(version_data):,} bytes)")

    return extracted
