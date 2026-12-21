"""
Full-size images for the graph's "Open image in new tab" (1.4.0, build
2026-12-09g).

The graph file holds previews of at most 200 pixels. The full-size image is
taken from the analysis's extracted-images folder (the user's choice, so
nothing large is written when a graph is made):

  * Files are matched by MD5, not by name: extracted files are named by
    page and image number in a folder named after the document, so two
    documents with the same name, or a document and its prior versions,
    can write to the same names. Only files whose size equals that of an
    image in the database are hashed, and only a file whose MD5 matches is
    used.
  * Formats a browser cannot show (JPEG 2000, JBIG2, TIFF, PAM/PNM, CMYK
    JPEG, ...) are converted to PNG for viewing, into a folder beside the
    graph (<graph>_viewing/<MD5>.png). The viewer says it is a conversion
    and names the original, whose MD5 is the image's.

Links are written both relative to the graph (so a case folder can be moved
as a whole) and absolute. Only counts are logged.
"""
import hashlib
import io
import os
import time

BROWSER_FORMATS = {"jpeg", "jpg", "png", "gif", "webp", "bmp"}
FORMAT_NAMES = {"jpx": "JPEG 2000", "jp2": "JPEG 2000", "jb2": "JBIG2",
                "jbig2": "JBIG2", "tif": "TIFF", "tiff": "TIFF",
                "pam": "PAM", "pnm": "PNM", "pbm": "PBM", "pgm": "PGM",
                "ppm": "PPM", "jxr": "JPEG XR", "jpeg": "JPEG", "jpg": "JPEG",
                "png": "PNG", "gif": "GIF", "webp": "WebP", "bmp": "BMP"}
_CHUNK = 1 << 20


def default_images_dir(db_path):
    """The folder the GUI extracts into: <database folder>/extracted_images
    (Session.extracted_images_dir)."""
    if not db_path:
        return None
    return os.path.join(os.path.dirname(os.path.abspath(db_path)),
                        "extracted_images")


def wanted_sizes(conn, md5_set=None):
    """{byte_size: set(md5)} for the images in the database (or in
    md5_set)."""
    sizes = {}
    if md5_set is None:
        cur = conn.execute("SELECT md5_hash, byte_size FROM image_data "
                           "WHERE md5_hash IS NOT NULL")
    else:
        md5_list = list(md5_set)
        if not md5_list:
            return sizes
        cur = conn.execute(
            "SELECT md5_hash, byte_size FROM image_data WHERE md5_hash IN "
            f"({','.join('?' * len(md5_list))})", md5_list)
    for md5, size in cur:
        if size:
            sizes.setdefault(int(size), set()).add(md5)
    return sizes


def _md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(_CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def index_folder(images_dir, sizes, progress=None):
    """{md5: absolute path} for files under images_dir whose size and MD5
    match an image. Returns (index, stats)."""
    t0 = time.perf_counter()
    stats = {"files": 0, "hashed": 0, "matched": 0, "seconds": 0.0,
             "folder_found": bool(images_dir and os.path.isdir(images_dir))}
    index = {}
    if not stats["folder_found"]:
        return index, stats
    for root, dirs, files in os.walk(images_dir):
        dirs.sort()
        for name in sorted(files):
            stats["files"] += 1
            path = os.path.join(root, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            want = sizes.get(size)
            if not want or want.issubset(index.keys()):
                continue
            try:
                md5 = _md5_file(path)
            except OSError:
                continue
            stats["hashed"] += 1
            if md5 in want and md5 not in index:
                index[md5] = os.path.abspath(path)
            if progress and stats["hashed"] % 500 == 0:
                progress(stats["hashed"])
    stats["matched"] = len(index)
    stats["seconds"] = round(time.perf_counter() - t0, 2)
    return index, stats


def _is_cmyk_jpeg(data):
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            return im.mode == "CMYK"
    except Exception:
        return False


def _to_png(data, ext):
    """PNG bytes for viewing, or (None, reason)."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            if im.mode not in ("RGB", "RGBA", "L", "LA", "P", "1"):
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, "PNG")
            return buf.getvalue(), None
    except Exception as e:
        pil_err = type(e).__name__
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        pix = fitz.Pixmap(io.BytesIO(data))
        if pix.n - pix.alpha >= 4:          # CMYK
            pix = fitz.Pixmap(fitz.csRGB, pix)
        return pix.tobytes("png"), None
    except Exception:
        pass
    return None, (f"{FORMAT_NAMES.get(ext, ext.upper())} could not be "
                  f"converted for viewing here ({pil_err})")


def _url_rel(path, base_dir):
    try:
        rel = os.path.relpath(path, base_dir)
    except ValueError:                       # another drive (Windows)
        return None
    from urllib.parse import quote
    return quote(rel.replace(os.sep, "/"))


def _url_abs(path):
    from pathlib import Path
    try:
        return Path(os.path.abspath(path)).as_uri()
    except ValueError:
        return None


def prepare(index, md5_set, formats, blobs, graph_path, view_dir=None):
    """For each image of the graph: where its full-size view is.

    index   : {md5: extracted file} (index_folder)
    formats : {md5: format_ext}
    blobs   : {md5: (bytes, ext, w, h)} from the database (used for
              conversion when present; else the file is read)
    Returns (files, stats): files = {md5: {...}} for the page."""
    graph_dir = os.path.dirname(os.path.abspath(graph_path))
    stem = os.path.splitext(os.path.basename(graph_path))[0]
    # one folder for a set of group graphs (build 2026-12-10b)
    view_dir = view_dir or os.path.join(graph_dir, stem + "_viewing")
    files = {}
    stats = {"images": len(md5_set), "found": 0, "converted": 0,
             "not_converted": 0}
    for md5 in sorted(md5_set):
        path = index.get(md5)
        if not path:
            continue
        stats["found"] += 1
        ext = (formats.get(md5) or os.path.splitext(path)[1][1:]).lower()
        e = {"ext": ext, "format": FORMAT_NAMES.get(ext, ext.upper()),
             "orig_rel": _url_rel(path, graph_dir), "orig_abs": _url_abs(path),
             "orig_path": path}
        data = None
        needs = ext not in BROWSER_FORMATS
        if not needs and ext in ("jpeg", "jpg"):
            data = (blobs.get(md5) or (None,))[0]
            if data is None:
                try:
                    with open(path, "rb") as f:
                        data = f.read()
                except OSError:
                    data = b""
            needs = _is_cmyk_jpeg(data)
            if needs:
                e["format"] = "JPEG (CMYK)"
        if needs:
            if data is None:
                data = (blobs.get(md5) or (None,))[0]
            if data is None:
                try:
                    with open(path, "rb") as f:
                        data = f.read()
                except OSError:
                    data = b""
            png, why = _to_png(data, ext)
            if png:
                os.makedirs(view_dir, exist_ok=True)
                out = os.path.join(view_dir, md5 + ".png")
                with open(out, "wb") as f:
                    f.write(png)
                e["converted"] = True
                e["rel"] = _url_rel(out, graph_dir)
                e["abs"] = _url_abs(out)
                stats["converted"] += 1
            else:
                e["converted"] = False
                e["why"] = why
                stats["not_converted"] += 1
        else:
            e["rel"], e["abs"] = e["orig_rel"], e["orig_abs"]
        files[md5] = e
    return files, stats


def summary_text(stats, folder_found=True):
    """One line for the Generation Log (counts only)."""
    if not folder_found:
        return ("Full-size images: no extracted-images folder beside the "
                "database (images were not extracted to disk); "
                "'Open image in new tab' shows the preview only.")
    s = (f"Full-size images: {stats['found']} of {stats['images']} found in "
         f"the extracted-images folder (matched by MD5)")
    if stats.get("converted"):
        s += f"; {stats['converted']} converted to PNG for viewing"
    if stats.get("not_converted"):
        s += f"; {stats['not_converted']} could not be converted"
    return s + "."
