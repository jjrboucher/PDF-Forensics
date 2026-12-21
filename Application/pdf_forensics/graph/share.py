"""
Export a graph for sharing (1.4.1, build 2026-12-18e).

A graph page made by the Suite relies on two things outside itself:

  * the drawing library (vis-network 9.1.2), loaded from the web when the
    page opens, so the page cannot draw without an internet connection;
  * the full-size images for "Open image in new tab", linked from the
    examiner's extracted-images folder (and "_viewing" conversions), so on
    another computer only the 200-pixel preview can be shown.

export_for_sharing() makes a self-contained copy for an investigator, in a
new folder (and, by default, a zip of it), without touching the original:

  <name>_shared/
    <graph>.html               the page, with the library built in when a
                               local copy is found (pyvis ships one), and
                               the image links pointing into the package
    (for a set of group graphs: the index page and its group pages, in the
    same folders as the original, so the index's links still work)
    images/<MD5>.<ext>         each full-size image the pages link to, as
                               extracted (the original file)
    images/viewing/<MD5>.png   conversions for viewing (JPEG 2000, JBIG2,
                               TIFF, CMYK JPEG, ...), as made with the graph
    views/                     saved views added by the examiner
    reports/                   reports or other files added by the examiner
    README.txt                 what is inside and how to open it
    MANIFEST.txt               MD5 and SHA-256 of every file in the package

The examiner's own folder paths are not carried into the copy: the viewer
names the file inside the package instead. Only counts are logged.
"""
import base64
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from urllib.parse import unquote, urlparse

VIS_JS_RE = re.compile(
    r'<script[^>]*src="https?://[^"]*vis-network[^"]*\.js"[^>]*>\s*</script>',
    re.I)
VIS_CSS_RE = re.compile(
    r'<link[^>]*href="https?://[^"]*vis-network[^"]*\.css"[^>]*/?>', re.I)
NODE_MODULES_RE = re.compile(
    r'<(?:script|link)[^>]*(?:src|href)="\.\./node_modules/[^"]*"[^>]*>'
    r'(?:\s*</script>)?', re.I)
BOOTSTRAP_CSS_RE = re.compile(
    r'<link[^>]*href="https?://[^"]*bootstrap[^"]*\.css"[^>]*/?>', re.I | re.S)
# The Bootstrap 5 "reboot" rules that change layout or text in the graph
# page (box sizing, body text, headings, paragraphs, lists, form controls,
# tables).
REBOOT_CSS = (
    "*,::after,::before{box-sizing:border-box}"
    "body{margin:0;font-family:system-ui,-apple-system,\"Segoe UI\",Roboto,"
    "\"Helvetica Neue\",Arial,sans-serif;font-size:1rem;font-weight:400;"
    "line-height:1.5;color:#212529;background-color:#fff;"
    "-webkit-text-size-adjust:100%}"
    "h1,h2,h3,h4,h5,h6{margin-top:0;margin-bottom:.5rem;font-weight:500;"
    "line-height:1.2}"
    "p{margin-top:0;margin-bottom:1rem}"
    "ol,ul{padding-left:2rem;margin-top:0;margin-bottom:1rem}"
    "ol ol,ol ul,ul ol,ul ul{margin-bottom:0}"
    "b,strong{font-weight:bolder}small{font-size:.875em}"
    "a{color:#0d6efd;text-decoration:underline}"
    "img,svg{vertical-align:middle}"
    "table{caption-side:bottom;border-collapse:collapse}"
    "th{text-align:inherit}label{display:inline-block}"
    "button{border-radius:0}"
    "button,input,optgroup,select,textarea{margin:0;font-family:inherit;"
    "font-size:inherit;line-height:inherit}"
    "button,select{text-transform:none}"
    "[type=button],[type=reset],[type=submit],button{-webkit-appearance:"
    "button}"
    "[type=button]:not(:disabled),[type=reset]:not(:disabled),"
    "[type=submit]:not(:disabled),button:not(:disabled){cursor:pointer}"
    "textarea{resize:vertical}[hidden]{display:none!important}")
INTEGRITY_RE = re.compile(r'integrity="(sha\d+)-([^"]+)"')
IMAGE_FILES_RE = re.compile(r"const IMAGE_FILES = ")
IMAGE_NOTE_RE = re.compile(r"const IMAGE_FILES_NOTE = ")
GROUPS_RE = re.compile(r"const GROUPS = ")


def find_vis_library(extra_dirs=()):
    """(js_path, css_path) of a local vis-network copy, or (None, None).
    Looked for in graph/vendor, then in the installed pyvis package (which
    ships vis-network 9.1.2; also inside a PyInstaller build)."""
    dirs = list(extra_dirs)
    dirs.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "vendor"))
    try:
        import pyvis
        dirs.append(os.path.dirname(os.path.abspath(pyvis.__file__)))
    except Exception:
        pass
    mei = getattr(sys, "_MEIPASS", None)
    if mei:
        dirs.append(os.path.join(mei, "pyvis"))
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        js = css = None
        for root, _dirs, files in os.walk(d):
            for f in files:
                low = f.lower()
                if low == "vis-network.min.js" and not js:
                    js = os.path.join(root, f)
                elif low in ("vis-network.min.css",
                             "vis-network.css") and not css:
                    css = os.path.join(root, f)
        if js:
            return js, css
    return None, None


def _sri(data, algo):
    h = hashlib.new(algo, data).digest()
    return base64.b64encode(h).decode("ascii")


def _json_at(text, m):
    """(value, start, end) of the JSON value following match m."""
    dec = json.JSONDecoder()
    value, end = dec.raw_decode(text, m.end())
    return value, m.end(), end


def _js_json(value):
    return json.dumps(value).replace("</", "<\\/")


def _local_path(entry_rel, entry_abs, page_dir):
    """The file an IMAGE_FILES link points to, on this computer."""
    if entry_rel:
        p = os.path.normpath(os.path.join(page_dir, unquote(entry_rel)))
        if os.path.isfile(p):
            return p
    if entry_abs:
        try:
            u = urlparse(entry_abs)
            p = unquote(u.path)
            if re.match(r"^/[A-Za-z]:/", p):
                p = p[1:]
            p = os.path.normpath(p)
            if os.path.isfile(p):
                return p
        except Exception:
            pass
    return None


def _hash_file(path):
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def _unique_dir(base):
    if not os.path.exists(base):
        return base
    n = 2
    while os.path.exists(f"{base}_{n}"):
        n += 1
    return f"{base}_{n}"


def pages_of(src_html):
    """[(source path, path relative to the package root)] for a graph, or
    for a group index page and every group page it links to."""
    src_html = os.path.abspath(src_html)
    root = os.path.dirname(src_html)
    out = [(src_html, os.path.basename(src_html))]
    with open(src_html, encoding="utf-8") as f:
        text = f.read()
    m = GROUPS_RE.search(text)
    if m:
        try:
            groups, _s, _e = _json_at(text, m)
        except ValueError:
            groups = []
        for g in groups:
            rel = (g or {}).get("file")
            if not rel:
                continue
            p = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(p):
                out.append((p, os.path.relpath(p, root)))
    return out


def _rewrite_page(text, page_rel, pkg, image_map, include_images, vis,
                  stats):
    """The page's text for the package."""
    page_dir_pkg = os.path.dirname(os.path.join(pkg, page_rel))

    def rel_to(target):
        return os.path.relpath(target, page_dir_pkg).replace(os.sep, "/")

    # 1. image links
    m = IMAGE_FILES_RE.search(text)
    if m:
        try:
            files, s, e = _json_at(text, m)
        except ValueError:
            files, s, e = None, None, None
        if isinstance(files, dict):
            new = {}
            if include_images:
                for md5, ent in files.items():
                    got = image_map.get(md5)
                    if not got:
                        continue
                    orig_pkg, view_pkg = got
                    ent = dict(ent)
                    if orig_pkg:
                        ent["orig_rel"] = rel_to(orig_pkg)
                        ent["orig_path"] = (os.path.relpath(orig_pkg, pkg)
                                            .replace(os.sep, "/")
                                            + " (in this package)")
                    else:
                        ent["orig_rel"] = None
                        ent["orig_path"] = "not included in this package"
                    ent["orig_abs"] = None
                    ent["abs"] = None
                    if ent.get("converted") is True:
                        ent["rel"] = rel_to(view_pkg) if view_pkg else None
                    elif ent.get("converted") is False:
                        ent["rel"] = None
                    else:
                        ent["rel"] = ent["orig_rel"]
                    new[md5] = ent
            text = text[:s] + _js_json(new) + text[e:]
            n = IMAGE_NOTE_RE.search(text)
            if n:
                try:
                    _v, ns, ne = _json_at(text, n)
                    note = ("This image's full-size file was not included "
                            "when the graph was exported for sharing."
                            if include_images else
                            "Full-size images were not included when this "
                            "graph was exported for sharing.")
                    text = text[:ns] + _js_json(note) + text[ne:]
                except ValueError:
                    pass
    # 2. the drawing library built in
    js_path, css_path = vis
    if js_path:
        with open(js_path, "rb") as f:
            js = f.read()
        tag = VIS_JS_RE.search(text)
        if tag:
            im = INTEGRITY_RE.search(tag.group(0))
            if im:
                same = _sri(js, im.group(1)) == im.group(2)
                stats["library_matches_web"] = (
                    stats.get("library_matches_web", True) and same)
            body = js.decode("utf-8", "replace").replace("</script",
                                                         "<\\/script")
            text = (text[:tag.start()]
                    + "<script>/* vis-network, built in for offline use */"
                    + body + "</script>" + text[tag.end():])
        if css_path:
            with open(css_path, encoding="utf-8", errors="replace") as f:
                css = f.read()
            ctag = VIS_CSS_RE.search(text)
            if ctag:
                text = (text[:ctag.start()] + "<style>" + css
                        .replace("</style", "<\\/style") + "</style>"
                        + text[ctag.end():])
    elif VIS_JS_RE.search(text):
        stats["offline"] = False
    text = NODE_MODULES_RE.sub("", text)
    # Bootstrap: the page template loads its style sheet and script from
    # the web. The graph uses neither its components nor its script, only
    # the base rules its style sheet sets (its "reboot"). Those rules are
    # written into the copy before the link, so the page looks the same
    # offline; online, the style sheet still loads and sets the same rules.
    bs = BOOTSTRAP_CSS_RE.search(text)
    if bs:
        text = (text[:bs.start()] + "<style>/* offline equivalent of the "
                "Bootstrap 5 base rules */" + REBOOT_CSS + "</style>\n"
                + text[bs.start():])
        stats["bootstrap_fallback"] = True
    # 3. a note at the top of the page source
    from pdf_forensics import __version__, BUILD_DATE
    stamp = (f"<!-- Exported for sharing by PDF Forensics Suite "
             f"{__version__} (build {BUILD_DATE}) on "
             f"{datetime.datetime.now():%Y-%m-%d %H:%M}. -->\n")
    return stamp + text


def _is_view(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("format") == "pdf-forensics-graph-view"
    except Exception:
        return False


def export_for_sharing(src_html, out_dir, extras=(), include_images=True,
                       make_zip=True, vis_dirs=(), progress=None):
    """Make the package; return a stats dict (counts, paths, hashes)."""
    say = progress or (lambda m: None)
    pages = pages_of(src_html)
    stem = os.path.splitext(os.path.basename(src_html))[0]
    pkg = _unique_dir(os.path.join(os.path.abspath(out_dir),
                                   stem + "_shared"))
    os.makedirs(pkg)
    vis = find_vis_library(vis_dirs)
    stats = {"package": pkg, "pages": len(pages), "images": 0,
             "conversions": 0, "images_missing": 0, "extras": 0,
             "views": 0, "offline": bool(vis[0]),
             "library_matches_web": None if not vis[0] else True,
             "include_images": include_images}

    # every full-size file the pages link to, copied once
    image_map = {}
    if include_images:
        img_dir = os.path.join(pkg, "images")
        view_dir = os.path.join(img_dir, "viewing")
        missing = set()
        for src, _rel in pages:
            with open(src, encoding="utf-8") as f:
                text = f.read()
            m = IMAGE_FILES_RE.search(text)
            if not m:
                continue
            try:
                files, _s, _e = _json_at(text, m)
            except ValueError:
                continue
            page_dir = os.path.dirname(src)
            for md5, ent in (files or {}).items():
                if md5 in image_map:
                    continue
                orig = _local_path(ent.get("orig_rel"), ent.get("orig_abs"),
                                   page_dir)
                view = None
                if ent.get("converted") is True:
                    view = _local_path(ent.get("rel"), ent.get("abs"),
                                       page_dir)
                if not orig and not view:
                    missing.add(md5)
                    continue
                o_pkg = v_pkg = None
                if orig:
                    ext = (ent.get("ext") or os.path.splitext(orig)[1][1:]
                           or "bin").lower()
                    os.makedirs(img_dir, exist_ok=True)
                    o_pkg = os.path.join(img_dir, f"{md5}.{ext}")
                    shutil.copy2(orig, o_pkg)
                    stats["images"] += 1
                if view:
                    os.makedirs(view_dir, exist_ok=True)
                    v_pkg = os.path.join(view_dir, f"{md5}.png")
                    shutil.copy2(view, v_pkg)
                    stats["conversions"] += 1
                image_map[md5] = (o_pkg, v_pkg)
        stats["images_missing"] = len(missing)
        say(f"Images copied: {stats['images']}"
            + (f", {stats['conversions']} conversion(s) for viewing"
               if stats["conversions"] else "")
            + (f"; {len(missing)} not found on this computer"
               if missing else ""))

    # the pages
    for src, rel in pages:
        with open(src, encoding="utf-8") as f:
            text = f.read()
        out = os.path.join(pkg, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        text = _rewrite_page(text, rel, pkg, image_map, include_images, vis,
                             stats)
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    say(f"Graph page(s): {len(pages)}; drawing library "
        + ("built in (opens offline)" if stats["offline"]
           else "not found on this computer: the pages need an internet "
                "connection to draw"))

    # views and reports the examiner adds
    for p in extras or ():
        if not os.path.isfile(p):
            continue
        sub = "views" if _is_view(p) else "reports"
        d = os.path.join(pkg, sub)
        os.makedirs(d, exist_ok=True)
        dest = os.path.join(d, os.path.basename(p))
        if os.path.exists(dest):
            b, e = os.path.splitext(dest)
            k = 2
            while os.path.exists(f"{b}_{k}{e}"):
                k += 1
            dest = f"{b}_{k}{e}"
        shutil.copy2(p, dest)
        stats["extras"] += 1
        if sub == "views":
            stats["views"] += 1

    _write_readme(pkg, pages, stats)
    _write_manifest(pkg)
    if make_zip:
        zpath = pkg + ".zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _d, files in os.walk(pkg):
                for fn in sorted(files):
                    full = os.path.join(root, fn)
                    z.write(full, os.path.relpath(full,
                                                  os.path.dirname(pkg)))
        stats["zip"] = zpath
        stats["zip_md5"], stats["zip_sha256"] = _hash_file(zpath)
        say(f"Zip: MD5 {stats['zip_md5']}, SHA-256 {stats['zip_sha256']}")
    return stats


def _write_readme(pkg, pages, stats):
    from pdf_forensics import __version__, BUILD_DATE
    first = pages[0][1]
    lines = [
        "PDF Forensics Suite: graph exported for sharing",
        "=" * 47,
        "",
        f"Exported {datetime.datetime.now():%Y-%m-%d %H:%M} with PDF "
        f"Forensics Suite {__version__} (build {BUILD_DATE}).",
        "",
        "HOW TO OPEN",
        f"  Open {first} in a web browser (Chrome, Edge or Firefox)."
        + (" It is the index of a set of group graphs: each group opens "
           "from it." if len(pages) > 1 else ""),
        "  Keep the folder together: the pages link to the images beside "
        "them.",
        "  " + ("The drawing library is built into the pages, so they open "
                "without an internet connection."
                if stats["offline"] else
                "The pages load their drawing library from the internet "
                "(cdnjs.cloudflare.com), so they need a connection to "
                "draw."),
        "",
        "WHAT IS INSIDE",
        f"  Graph pages: {stats['pages']}",
    ]
    if stats["include_images"]:
        lines.append(
            f"  Full-size images (images/): {stats['images']}"
            + (f", with {stats['conversions']} conversion(s) to PNG for "
               f"viewing (images/viewing/)" if stats["conversions"] else "")
            + ". Right-click an image in a graph, then Open image in new "
              "tab.")
        if stats["images_missing"]:
            lines.append(f"  {stats['images_missing']} image(s) had no "
                         f"full-size file on the examiner's computer; for "
                         f"those the graph shows its preview.")
    else:
        lines.append("  Full-size images: not included; Open image in new "
                     "tab shows the graph's preview (at most 200 pixels).")
    if stats["views"]:
        lines += [
            f"  Saved views (views/): {stats['views']}. To see the graph as "
            "the examiner left it, open the graph, then View > Load view... "
            "and choose the file. Reports made after loading a view name "
            "the file and its SHA-256."]
    other = stats["extras"] - stats["views"]
    if other:
        lines.append(f"  Reports and other files (reports/): {other}")
    lines += [
        "  MANIFEST.txt: MD5 and SHA-256 of every file, to confirm nothing "
        "has changed since export.",
        "",
        "PLEASE NOTE",
        "  The graphs, views and reports hold case information (document "
        "names, authors, images). Handle them as case material.",
        "  Findings are leads, not determinations: each should be verified "
        "independently before it is relied upon.",
    ]
    with open(os.path.join(pkg, "README.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _write_manifest(pkg):
    rows = []
    for root, _d, files in os.walk(pkg):
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, pkg).replace(os.sep, "/")
            if rel == "MANIFEST.txt":
                continue
            md5, sha = _hash_file(full)
            rows.append((rel, md5, sha))
    rows.sort()
    out = ["MD5                               SHA-256"
           "                                                           File"]
    out += [f"{m}  {s}  {r}" for r, m, s in rows]
    with open(os.path.join(pkg, "MANIFEST.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
