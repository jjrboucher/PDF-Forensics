"""
The graph's Documents pane (1.4.0, build 2026-12-08d): what the graph
covers and what it leaves out, from graph.coverage.

Four tabs, each searchable by name or path:
  Graphed        click a document to centre and select its node
  No images      documents in scope with nothing to show in this scope
  Copies         files counted under the document they are identical to
  Not graphed    files with no document, each with its reason
Names are shown; the full path appears on hover. The same sections are
added to the end of reports made from the graph ("What this graph does not
show", and the documents graphed), so an exhibit states its own scope.

Plain strings (not f-strings): the coverage JSON replaces __COVERAGE__.
"""
import json

CSS = """
    <style>
      #docs-panel {
        position: fixed; top: 48px; right: 0; bottom: 0; width: 380px;
        background: #252525; border-left: 1px solid #3D3D3D;
        color: #F0F0F0; font-family: "Segoe UI", sans-serif;
        z-index: 1000; display: none; flex-direction: column;
      }
      #docs-panel.open { display: flex; }
      #docs-panel .panel-header {
        padding: 14px 16px; border-bottom: 1px solid #3D3D3D;
        display: flex; align-items: center; justify-content: space-between;
      }
      #docs-panel .panel-header h3 {
        margin: 0; font-size: 14px; text-transform: uppercase;
        letter-spacing: 0.5px;
      }
      #docs-panel .close-btn {
        background: none; border: none; color: #A8A8A8;
        font-size: 20px; cursor: pointer; padding: 0;
      }
      #docs-panel .close-btn:hover { color: #ED1C24; }
      #docs-summary { padding: 8px 16px; font-size: 11px; color: #A8A8A8;
                      border-bottom: 1px solid #3D3D3D; }
      .cov-tabs { display: flex; background: #1F1F1F;
                  border-bottom: 1px solid #3D3D3D; }
      .cov-tab {
        flex: 1; background: transparent; border: none; color: #A8A8A8;
        font-family: "Segoe UI", sans-serif; font-size: 11px;
        padding: 9px 4px; cursor: pointer; text-transform: uppercase;
        border-bottom: 2px solid transparent;
      }
      .cov-tab:hover { color: #F0F0F0; }
      .cov-tab.active { color: #F0F0F0; border-bottom-color: #ED1C24; }
      .cov-tab .n { display: inline-block; background: #444; color: #fff;
                    padding: 1px 5px; border-radius: 8px; font-size: 10px;
                    margin-left: 3px; }
      .cov-tab.active .n { background: #ED1C24; }
      #docs-search {
        margin: 8px 12px; padding: 6px 8px; background: #1B1B1B;
        border: 1px solid #3D3D3D; color: #F0F0F0; font-size: 12px;
      }
      #docs-list { flex: 1; overflow-y: auto; padding: 0 8px 8px; }
      .cov-item { background: #363636; margin-bottom: 6px; padding: 8px 10px;
                  border-radius: 3px; border: 1px solid #3D3D3D;
                  font-size: 12px; }
      .cov-item.clickable { cursor: pointer; }
      .cov-item.clickable:hover { border-color: #ED1C24; }
      .cov-item .nm { font-weight: bold; word-break: break-all; }
      mark.sm { background: #F2C94C; color: #000; padding: 0 1px;
                border-radius: 2px; }
      .inpath { font-weight: normal; font-size: 10px; color: #000;
                background: #8FB8E8; padding: 0 4px; border-radius: 6px;
                white-space: nowrap; }
      .cov-item .mt { font-size: 11px; color: #A8A8A8; margin-top: 3px; }
      .cov-item .why { font-size: 11px; color: #FF6B6B; margin-top: 3px; }
      .cov-item .cp { font-size: 11px; color: #F2C94C; margin-top: 3px; }
      .cov-note { text-align: center; color: #7A7A7A; padding: 16px;
                  font-size: 11px; }
    </style>
"""

BUTTON = ('<button id="docs-btn" class="rail-btn" data-pane="docs-panel" '
          'title="What this graph covers and what it leaves out">Documents '
          '<span class="count" id="docs-count">0</span></button>\n      ')

PANEL = """
    <div id="docs-panel">
      <div class="panel-header">
        <h3>Documents</h3>
        <button class="close-btn" id="docs-close">&times;</button>
      </div>
      <div id="docs-summary"></div>
      <div class="cov-tabs">
        <button class="cov-tab active" data-cov="graphed"
          title="Documents with nodes in this graph. Click one to centre it.">
          Graphed<span class="n" id="cov-n-graphed">0</span></button>
        <button class="cov-tab" data-cov="no_images"
          title="Documents in scope with no image reused under this scope's rule, so they have no node.">
          No images<span class="n" id="cov-n-no_images">0</span></button>
        <button class="cov-tab" data-cov="copies"
          title="Files identical to a graphed document (or listed again), counted under that document.">
          Copies<span class="n" id="cov-n-copies">0</span></button>
        <button class="cov-tab" data-cov="not_graphed"
          title="Files with no document in this graph, each with the reason.">
          Not graphed<span class="n" id="cov-n-not_graphed">0</span></button>
      </div>
      <input id="docs-search" type="search"
             placeholder="Search by name or path">
      <div id="docs-list"></div>
    </div>
"""

JS = r"""
    <script>
    const COVERAGE = __COVERAGE__;
    const COV_SHOW = 500;
    let covTab = "graphed";

    function covEsc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      })[c]);
    }

    // Search matches marked (build 2026-12-09g): the match highlighted in
    // the name; "matched in path" when only the full path matched.
    function covMark(s, q) {
      s = String(s == null ? "" : s);
      if (!q) return covEsc(s);
      const lo = s.toLowerCase();
      let out = "", i = 0, j;
      while ((j = lo.indexOf(q, i)) >= 0) {
        out += covEsc(s.slice(i, j)) + '<mark class="sm">'
          + covEsc(s.slice(j, j + q.length)) + "</mark>";
        i = j + q.length;
      }
      return out + covEsc(s.slice(i));
    }
    function covNameHtml(e, q) {
      const name = String(e.name || "");
      let h = covMark(name, q);
      if (q && !name.toLowerCase().includes(q)
          && String(e.path || "").toLowerCase().includes(q)) {
        h += ' <span class="inpath">matched in path</span>';
      }
      return h;
    }

    // one graph of a grouped set (build 2026-12-10b): the set's lists are
    // on its index page; the tabs give the set's counts
    const COV_GROUP = COVERAGE.mode === "group";
    function covCount(k) {
      if (COV_GROUP && k !== "graphed") {
        return (COVERAGE.totals || {})[k] || 0;
      }
      return (COVERAGE[k] || []).length;
    }

    function covSummaryText() {
      if (!COVERAGE.graphed) return "";
      if (COV_GROUP) return BRANDING.coverage_text || "";
      const scope = COVERAGE.mode === "list" ? "the chosen list"
                                             : "the whole case";
      return `Covers ${scope}: ${covCount("graphed")} document(s) graphed; `
        + `${covCount("no_images")} with nothing to show in this scope; `
        + `${covCount("copies")} identical cop(ies) counted under their `
        + `document; ${covCount("not_graphed")} not graphed.`;
    }

    function covItemHtml(tab, e, i, q) {
      const path = covEsc(e.path || "");
      if (tab === "graphed" || tab === "no_images") {
        const ver = e.version != null
          ? ` &middot; prior version ${covEsc(e.version)}`
            + (e.of ? ` of ${covEsc(e.of)}` : "") : "";
        const md5 = e.md5 ? `MD5 ${covEsc(e.md5.slice(0, 12))}&hellip;` : "";
        const shown = tab === "graphed"
          ? ` &middot; ${e.images} image(s) on ${e.pages} page(s)`
          : ` &middot; ${e.why ? covEsc(e.why)
                                : "no image reused under this scope's rule"}`;
        const cls = tab === "graphed" ? "cov-item clickable" : "cov-item";
        return `<div class="${cls}" data-i="${i}" title="${path}">`
          + `<div class="nm">${covNameHtml(e, q)}</div>`
          + `<div class="mt">${md5}${ver}${shown}</div></div>`;
      }
      if (tab === "copies") {
        const what = e.kind === "listed again"
          ? "Listed again (the same file)"
          : `Identical copy of <span title="${covEsc(e.of_path || "")}">`
            + `${covEsc(e.of)}</span>, counted under it`;
        return `<div class="cov-item" title="${path}">`
          + `<div class="nm">${covNameHtml(e, q)}</div>`
          + `<div class="cp">${what}</div></div>`;
      }
      return `<div class="cov-item" title="${path}">`
        + `<div class="nm">${covNameHtml(e, q)}</div>`
        + `<div class="why">${covEsc(e.reason)}</div></div>`;
    }

    function covRender() {
      const q = (document.getElementById("docs-search").value || "")
        .trim().toLowerCase();
      const all = COVERAGE[covTab] || [];
      const hits = [];
      all.forEach((e, i) => {
        if (!q || String(e.name || "").toLowerCase().includes(q)
            || String(e.path || "").toLowerCase().includes(q)) hits.push(i);
      });
      let html = "";
      hits.slice(0, COV_SHOW).forEach(i => {
        html += covItemHtml(covTab, all[i], i, q);
      });
      if (COV_GROUP && covTab !== "graphed") {
        const n = covCount(covTab);
        const g = COVERAGE.group || {};
        document.getElementById("docs-list").innerHTML =
          `<div class="cov-note">${n} for the whole set of group graphs. `
          + `They are listed, with the reasons, on the `
          + `<a href="${covEsc(g.index || "")}" target="_blank" rel="noopener">index page</a> (opens in a new tab), where any `
          + `document can also be found by name or path.</div>`;
        return;
      }
      if (!hits.length) {
        html = `<div class="cov-note">${all.length ? "No match."
                                                    : "None."}</div>`;
      } else if (hits.length > COV_SHOW) {
        html += `<div class="cov-note">Showing ${COV_SHOW} of `
          + `${hits.length}: search to narrow the list.</div>`;
      }
      const list = document.getElementById("docs-list");
      list.innerHTML = html;
      if (covTab === "graphed") {
        list.querySelectorAll(".cov-item.clickable").forEach(el => {
          el.addEventListener("click", () =>
            covFocus(all[+el.getAttribute("data-i")]));
        });
      }
    }

    function covFocus(e) {
      const id = "doc_" + e.id;
      if (typeof nodes !== "undefined" && nodes.get(id)) {
        network.focus(id, { scale: 1.0, animation: { duration: 500 } });
        network.selectNodes([id]);
      } else {
        // replaced by the explained message (graph/notdrawn_ui.py, 1.4.1)
        if (typeof ndOpen === "function") ndOpen(e.id);
      }
    }

    function covSetup() {
      ["graphed", "no_images", "copies", "not_graphed"].forEach(k => {
        const el = document.getElementById("cov-n-" + k);
        if (el) el.textContent = covCount(k);
      });
      document.getElementById("docs-count").textContent =
        covCount("graphed");
      document.getElementById("docs-summary").textContent =
        covSummaryText();
      document.getElementById("docs-btn").addEventListener("click", () => {
        const p = document.getElementById("docs-panel");
        const ex = document.getElementById("excluded-panel");
        if (ex) ex.classList.remove("open");
        p.classList.toggle("open");
        if (p.classList.contains("open")) covRender();
      });
      document.getElementById("excluded-btn").addEventListener("click",
        () => document.getElementById("docs-panel").classList.remove("open"));
      document.getElementById("docs-close").addEventListener("click", () =>
        document.getElementById("docs-panel").classList.remove("open"));
      document.querySelectorAll(".cov-tab").forEach(b => {
        b.addEventListener("click", () => {
          document.querySelectorAll(".cov-tab").forEach(
            x => x.classList.remove("active"));
          b.classList.add("active");
          covTab = b.getAttribute("data-cov");
          covRender();
        });
      });
      document.getElementById("docs-search").addEventListener("input",
                                                              covRender);
    }

    // Report section (called by generateReport): the documents graphed and
    // what the graph does not show, with reasons, so the report states its
    // own scope.
    function coverageReportHtml() {
      if (!COVERAGE.graphed) return "";
      const rows = (list, cols) => list.map(e => "<tr>" + cols.map(
        c => `<td>${covEsc(c(e))}</td>`).join("") + "</tr>").join("");
      const table = (title, note, list, heads, cols) => list.length
        ? `<h3 class="section-heading">${title} (${list.length})</h3>`
          + (note ? `<p>${note}</p>` : "")
          + `<table class="appearances-table"><thead><tr>`
          + heads.map(h => `<th>${h}</th>`).join("")
          + `</tr></thead><tbody>${rows(list, cols)}</tbody></table>`
        : "";
      let h = `<div class="report-item"><h2>What this graph covers</h2>`
        + `<p>${covEsc(covSummaryText())}</p>`;
      if (COV_GROUP) {
        h += table("Documents in this graph", "", COVERAGE.graphed || [],
                   ["Document", "Path", "MD5", "Images"],
                   [e => e.name + (e.version != null
                      ? ` (prior version ${e.version})` : ""),
                    e => e.path, e => e.md5, e => e.images]);
        if (typeof wideReportHtml === "function") h += wideReportHtml();
        return h + "</div>";
      }
      h += table("Not graphed", "Files with no document in this graph.",
                 COVERAGE.not_graphed || [], ["File", "Path", "Reason"],
                 [e => e.name, e => e.path, e => e.reason]);
      h += table("Identical copies",
                 "Counted under the document they are identical to.",
                 COVERAGE.copies || [],
                 ["File", "Path", "Counted under", "Path"],
                 [e => e.name, e => e.path,
                  e => e.kind === "listed again" ? "(listed again)" : e.of,
                  e => e.kind === "listed again" ? "" : (e.of_path || "")]);
      h += table("Nothing to show in this scope",
                 "In scope, but no image reused under this scope's rule, "
                 + "or only images left out as widely shared.",
                 COVERAGE.no_images || [], ["Document", "Path", "MD5",
                                            "Reason"],
                 [e => e.name + (e.version != null
                    ? ` (prior version ${e.version})` : ""),
                  e => e.path, e => e.md5,
                  e => e.why || "no image reused under this scope's rule"]);
      if (typeof wideReportHtml === "function") h += wideReportHtml();
      h += table("Documents graphed", "", COVERAGE.graphed || [],
                 ["Document", "Path", "MD5", "Images"],
                 [e => e.name + (e.version != null
                    ? ` (prior version ${e.version})` : ""),
                  e => e.path, e => e.md5, e => e.images]);
      return h + "</div>";
    }

    covSetup();
    </script>
"""


def inject(html, coverage, toolbar_html):
    """Returns (css, toolbar_html, script) additions for the page."""
    data = json.dumps(coverage or {}).replace("</", "<\\/")
    tb = toolbar_html.replace('<button id="excluded-btn"',
                              BUTTON + '<button id="excluded-btn"', 1)
    tb = tb.replace('<div id="excluded-panel">',
                    PANEL + '    <div id="excluded-panel">', 1)
    return CSS, tb, JS.replace("__COVERAGE__", data)
