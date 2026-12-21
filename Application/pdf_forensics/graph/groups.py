"""
One graph per group of documents that share images, with an index page
(1.4.0, build 2026-12-10b).

A group is a set of documents linked by shared images: two documents are in
the same group when an image in scope links them, directly or through other
documents of the group. With prior versions grouped, a document and its
versions are always in the same group. Groups are found after the scope and
the widely-shared threshold are applied, so leaving out a logo shared by
everything splits a case into the groups that matter.

Files: the index page is written where the single graph would have been
(graph-<scope>….html), so the case index lists it like any graph; the group
graphs go in a folder beside it (…_groups/group-001.html, numbered from the
largest group). Documents that share no image with another document
(possible in the all-placements and cross-page scopes) are put together in
one graph, group-singles.html.

Each group graph states which group it is ("Group 3 of 45", a link back to
the index), lists its own documents in the Documents pane, and gives the
set's counts of documents with nothing to show, copies and files not
graphed, which the index lists in full with reasons. The index page lists
the groups by size, finds the group of any document by name or path, and
states what the set leaves out and why.
"""
import html as _html
import json
import os
import time

from pdf_forensics.graph.builder import RISK_THRESHOLD_HIGH


def components(rows, grouped):
    """[(keys, docs, rows)] of the documents linked by shared images,
    largest first; keys are lineages (grouped) or documents."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def key(r):
        return r[13] if (grouped and len(r) > 13) else r[0]

    first = {}
    for r in rows:
        k = key(r)
        find(k)
        m = r[6]
        if m in first:
            a, b = find(first[m]), find(k)
            if a != b:
                parent[a] = b
        else:
            first[m] = k
    comp = {}
    for r in rows:
        c = comp.setdefault(find(key(r)), {"keys": set(), "docs": set(),
                                            "rows": []})
        c["keys"].add(key(r))
        c["docs"].add(r[0])
        c["rows"].append(r)
    out = list(comp.values())
    out.sort(key=lambda c: (-len(c["keys"]), -len({r[6] for r in c["rows"]}),
                            min(c["docs"])))
    return out


def _stats(rows, grouped):
    imgs = {}
    for r in rows:
        e = imgs.setdefault(r[6], {"lin": set(), "risk": 0})
        e["lin"].add(r[13] if (grouped and len(r) > 13) else r[0])
        e["risk"] = max(e["risk"], int(r[10] or 0))
    return {"images": len(imgs), "placements": len(rows),
            "cross_doc": sum(1 for e in imgs.values() if len(e["lin"]) > 1),
            "high_risk": sum(1 for e in imgs.values()
                             if e["risk"] >= RISK_THRESHOLD_HIGH)}


def generate_groups(conn, spec, rows, image_bytes, findings_by_md5, coverage,
                    wide, wide_bytes, out, report, t0, timings, render):
    from pdf_forensics.graph.coverage import counts
    from pdf_forensics.graph.generate import full_size_files
    grouped = bool(spec["group_versions"])
    index_path = spec["out_path"]
    folder = os.path.splitext(index_path)[0] + "_groups"
    os.makedirs(folder, exist_ok=True)
    index_name = os.path.basename(index_path)
    folder_name = os.path.basename(folder)

    comps = components(rows, grouped)
    multi = [c for c in comps if len(c["keys"]) > 1]
    singles = [c for c in comps if len(c["keys"]) == 1]
    jobs = []
    for i, c in enumerate(multi, 1):
        jobs.append({"n": i, "file": f"group-{i:03d}.html",
                     "label": f"Group {i} of {len(multi)}",
                     "rows": c["rows"], "docs": c["docs"],
                     "keys": len(c["keys"])})
    if singles:
        srows = [r for c in singles for r in c["rows"]]
        jobs.append({"n": None, "file": "group-singles.html",
                     "label": "Documents on their own",
                     "rows": srows,
                     "docs": set().union(*(c["docs"] for c in singles)),
                     "keys": len(singles)})

    # full-size images once for the set (one conversions folder)
    tf0 = time.perf_counter()
    md5_all = {r[6] for r in rows} | {e["md5"] for e in (wide or {}).get(
        "images", [])}
    allb = dict(wide_bytes)
    allb.update(image_bytes)
    image_files, fs_stats = full_size_files(
        conn, spec, md5_all, allb, graph_path=os.path.join(folder, "g.html"),
        view_dir=os.path.join(folder, "_viewing"))
    out["fullsize"] = fs_stats
    timings["t_fullsize"] = time.perf_counter() - tf0

    totals = counts(coverage)
    by_id = {e["id"]: e for e in coverage.get("graphed", [])}
    report("groups", done=0, total=len(jobs))
    summary = []
    for k, job in enumerate(jobs, 1):
        cov = {"mode": "group",
               "set_mode": coverage.get("mode"),
               "group": {"n": job["n"], "of": len(multi),
                         "label": job["label"],
                         "index": "../" + index_name,
                         "singles": job["n"] is None,
                         "set_singles": bool(singles)},
               "graphed": [by_id[i] for i in sorted(
                   job["docs"], key=lambda i: ((by_id.get(i) or {}).get(
                       "name") or "").lower()) if i in by_id],
               "no_images": [], "copies": [], "not_graphed": [],
               "totals": totals}
        path = os.path.join(folder, job["file"])
        r = render(conn, spec, job["rows"], image_bytes, findings_by_md5,
                   cov, wide, image_files, path, cov["group"], report,
                   timings)
        st = _stats(job["rows"], grouped)
        # current documents first, then prior versions (build 2026-12-10c)
        names = sorted(({"name": e["name"], "path": e["path"],
                         "version": e.get("version")}
                        for e in cov["graphed"]),
                       key=lambda d: d["version"] is not None)
        prior = sum(1 for d in names if d["version"] is not None)
        summary.append({"n": job["n"], "label": job["label"],
                        "file": folder_name + "/" + job["file"],
                        "documents": len(names) - prior, "prior": prior,
                        "total": len(names),
                        "nodes": r["nodes"], "links": r["edges"], **st,
                        "names": names})
        report("groups", done=k, total=len(jobs))

    write_index(index_path, spec, summary, coverage, wide, len(multi),
                len(singles))
    big = max(summary, key=lambda g: g["nodes"]) if summary else {}
    out["groups"] = {"count": len(multi), "singles": len(singles),
                     "files": len(summary),
                     "largest_nodes": big.get("nodes", 0),
                     "largest_links": big.get("links", 0),
                     "folder": folder}
    out["nodes"] = sum(g["nodes"] for g in summary)
    out["edges"] = sum(g["links"] for g in summary)
    out["t_thumb"] = timings.get("t_thumbnails", 0)
    out["thumb_images"] = len(image_bytes)
    out["thumbnails"] = len(image_bytes)
    out["elapsed"] = time.perf_counter() - t0
    return out


# -- the index page ----------------------------------------------------------

def _e(s):
    return _html.escape("" if s is None else str(s), quote=True)


def write_index(path, spec, summary, coverage, wide, n_groups, n_singles):
    from pdf_forensics import __version__, BUILD_DATE, __tool_name__
    from pdf_forensics.graph.coverage import summary_text
    from pdf_forensics.graph.visualization import selection_text
    scope_labels = {"all_placements": "All Placements",
                    "cross_page": "Cross-Page",
                    "cross_document": "Cross-Document"}
    scope = scope_labels.get(spec["scope"], spec["scope"])
    sel = spec.get("selection")
    multi = [g for g in summary if g["n"] is not None]
    lines = []

    def docs_txt(d, p):
        return f"{d:,} document(s)" + (f" and {p:,} prior version(s)"
                                       if p else "")
    if multi:
        b = multi[0]
        lines.append(
            f"{docs_txt(sum(g['documents'] for g in multi), sum(g['prior'] for g in multi))} "
            f"in {n_groups:,} group(s) of documents that share images "
            f"(largest: group 1, {docs_txt(b['documents'], b['prior'])}, "
            f"{b['nodes']:,} nodes, {b['links']:,} links).")
    if n_singles:
        lines.append(f"{n_singles:,} document(s) share no image with "
                     f"another document; they are together in one graph, "
                     f"Documents on their own.")
    if spec["group_versions"]:
        lines.append("A document and its prior versions are always in the "
                     "same group.")
    lines.append(summary_text(coverage).replace(
        "in the graph's Documents pane and at the end of reports made from "
        "it", "below"))
    if wide:
        lines.append(
            f"Images shared by more than {wide['over']} documents were left "
            f"out before the groups were formed: {len(wide['images'])} "
            f"image(s), listed below.")
    data = json.dumps(summary).replace("</", "<\\/")
    gen = time.strftime("%Y-%m-%d %H:%M:%S")

    def table(title, note, items, heads, cols):
        if not items:
            return ""
        body = "".join("<tr>" + "".join(f"<td>{_e(c(x))}</td>" for c in cols)
                       + "</tr>" for x in items)
        return (f"<h2>{_e(title)} ({len(items)})</h2><p class=note>"
                f"{_e(note)}</p><table><thead><tr>"
                + "".join(f"<th>{_e(h)}</th>" for h in heads)
                + f"</tr></thead><tbody>{body}</tbody></table>")

    ver = lambda x: (f" (prior version {x['version']})"
                     if x.get("version") is not None else "")
    left = ""
    if wide and wide.get("images"):
        rows = "".join(
            f"<tr><td>{('<img src=' + chr(34) + e['thumbnail'] + chr(34) + '>') if e.get('thumbnail') else ''}"
            f"</td><td class=mono>{_e(e['md5'])}</td><td>{e['documents']}</td>"
            f"<td>{e['placements']}</td><td>{e['pages']}</td></tr>"
            for e in wide["images"])
        left = (f"<h2>Left out as widely shared ({len(wide['images'])})</h2>"
                f"<p class=note>Images shared by more than {wide['over']} "
                f"documents, left out of every group.</p><table><thead><tr>"
                f"<th></th><th>MD5</th><th>Documents</th><th>Placements</th>"
                f"<th>Pages</th></tr></thead><tbody>{rows}</tbody></table>")
    sections = (
        left
        + table("Not graphed", "Files with no document in these graphs.",
                coverage.get("not_graphed", []), ["File", "Path", "Reason"],
                [lambda x: x["name"], lambda x: x["path"],
                 lambda x: x["reason"]])
        + table("Identical copies",
                "Counted under the document they are identical to.",
                coverage.get("copies", []),
                ["File", "Path", "Counted under"],
                [lambda x: x["name"], lambda x: x["path"],
                 lambda x: "(listed again)" if x.get("kind") == "listed again"
                 else x.get("of", "")])
        + table("Nothing to show in this scope",
                "In scope, but no image reused under this scope's rule, or "
                "only images left out as widely shared.",
                coverage.get("no_images", []),
                ["Document", "Path", "MD5", "Reason"],
                [lambda x: x["name"] + ver(x), lambda x: x["path"],
                 lambda x: x["md5"],
                 lambda x: x.get("why") or "no image reused under this "
                                           "scope's rule"]))
    badge = (f'<span class=badge>{_e(scope)}</span>'
             + (f' <span class=badge title="{_e(selection_text(sel))}">List: '
                f'{_e(sel.get("list_name", ""))}</span>' if sel else ""))
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Graph groups — {_e(scope)}</title>
<style>
 body {{ margin: 0; background: #1B1B1B; color: #E8E8E8;
        font: 13px "Segoe UI", sans-serif; }}
 header {{ background: #252525; border-bottom: 2px solid #ED1C24;
          padding: 12px 20px; }}
 header h1 {{ margin: 0; font-size: 18px; }}
 header h1 .a {{ color: #ED1C24; }}
 .badge {{ display: inline-block; margin-left: 8px; padding: 1px 8px;
          border: 1px solid #E24B4A; border-radius: 3px; font-size: 11px; }}
 .meta {{ color: #A8A8A8; font-size: 12px; margin-top: 4px; }}
 main {{ padding: 16px 20px 40px; max-width: 1400px; }}
 p {{ line-height: 1.5; }}
 .note {{ color: #A8A8A8; }}
 #find {{ width: 420px; padding: 6px 8px; background: #252525;
         color: #F0F0F0; border: 1px solid #3D3D3D; font-size: 13px; }}
 table {{ border-collapse: collapse; width: 100%; margin: 8px 0 20px; }}
 th, td {{ border-bottom: 1px solid #333; padding: 6px 8px; text-align: left;
          vertical-align: top; }}
 th {{ color: #A8A8A8; font-weight: 600; background: #222; position: sticky;
      top: 0; }}
 td.num, th.num {{ text-align: right; }}
 td.num, th.num, tr.g td:first-child {{ white-space: nowrap; }}
 tr.g:hover {{ background: #262626; }}
 a {{ color: #7FB2FF; }}
 .docs {{ color: #C8C8C8; font-size: 12px; }}
 .hit {{ color: #F7C873; }}
 mark {{ background: #F2C94C; color: #000; }}
 .mono {{ font-family: Consolas, monospace; font-size: 12px; }}
 td img {{ max-width: 60px; max-height: 60px; }}
 h2 {{ font-size: 15px; margin-top: 28px; }}
</style></head><body>
<header><h1><span class=a>PDF</span> FORENSICS — Graph groups{badge}</h1>
<div class=meta>Case {_e(spec.get("case_number") or "—")} · generated {gen}
 · {_e(__tool_name__)} {__version__} (build {BUILD_DATE})</div></header>
<main>
<p>{"<br>".join(_e(x) for x in lines)}</p>
<p><input id=find type=search placeholder="Find a document by name or path">
 <span id=found class=note></span></p>
<table><thead><tr><th>Group</th><th class=num title="Documents in the group, not counting prior versions">Documents</th>
<th class=num title="Prior versions extracted from documents, in the group">Prior versions</th>
<th class=num title="Documents and prior versions: the document nodes of the group graph">Total</th>
<th class=num>Images</th><th class=num>Cross-doc images</th>
<th class=num>High-risk images</th><th class=num>Nodes</th>
<th class=num>Links</th><th>Documents in the group</th></tr></thead>
<tbody id=groups></tbody></table>
{sections}
</main>
<script>
const GROUPS = {data};
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}})[c]);
function mark(s, q) {{
  s = String(s || ""); if (!q) return esc(s);
  const i = s.toLowerCase().indexOf(q); if (i < 0) return esc(s);
  return esc(s.slice(0, i)) + "<mark>" + esc(s.slice(i, i + q.length))
    + "</mark>" + esc(s.slice(i + q.length));
}}
function render() {{
  const q = (document.getElementById("find").value || "").trim().toLowerCase();
  let shown = 0, docs = 0;
  const rows = GROUPS.map(g => {{
    const hits = q ? g.names.filter(d => (d.name || "").toLowerCase()
      .includes(q) || (d.path || "").toLowerCase().includes(q)) : [];
    if (q && !hits.length) return "";
    shown += 1; docs += hits.length;
    const label = g.n == null ? "On their own" : "Group " + g.n;
    const list = q
      ? hits.slice(0, 20).map(d => `<div class=hit title="${{esc(d.path)}}">`
          + `${{mark(d.name, q)}}${{d.version != null ? " (prior version "
          + d.version + ")" : ""}}${{!(d.name || "").toLowerCase().includes(q)
          ? " <span class=note>(matched in path)</span>" : ""}}</div>`).join("")
        + (hits.length > 20 ? `<div class=note>… and ${{hits.length - 20}} more</div>` : "")
      : g.names.slice(0, 3).map(d => `<span title="${{esc(d.path)}}">`
          + `${{esc(d.name)}}${{d.version != null ? " (prior version "
          + d.version + ")" : ""}}</span>`).join(", ")
        + (g.names.length > 3 ? ", …" : "");
    const n = x => Number(x).toLocaleString("en-US");
    // each group graph opens in a new tab (build 2026-12-10d)
    return `<tr class=g><td><a href="${{esc(g.file)}}" target="_blank" `
      + `rel="noopener" title="Open in a new tab">${{label}}</a></td>`
      + `<td class=num>${{n(g.documents)}}</td><td class=num>${{n(g.prior)}}</td>`
      + `<td class=num>${{n(g.total)}}</td><td class=num>${{n(g.images)}}</td>`
      + `<td class=num>${{n(g.cross_doc)}}</td><td class=num>${{n(g.high_risk)}}</td>`
      + `<td class=num>${{n(g.nodes)}}</td><td class=num>${{n(g.links)}}</td>`
      + `<td class=docs>${{list}}</td></tr>`;
  }}).join("");
  document.getElementById("groups").innerHTML = rows
    || `<tr><td colspan=10 class=note>No document matches.</td></tr>`;
  document.getElementById("found").textContent = q
    ? `${{docs}} document(s) in ${{shown}} group(s)` : `${{GROUPS.length}} graph(s)`;
}}
document.getElementById("find").addEventListener("input", render);
render();
</script></body></html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
