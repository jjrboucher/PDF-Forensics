"""
Widely shared images left out of a graph (1.4.0, build 2026-12-10).

When the graph was made with "Leave out images shared by more than N
documents", the top bar carries an amber badge ("Left out: 6 widely
shared"), which opens a pane listing those images with thumbnails, how
many documents and placements each has, and "Open image" (the same new
tab as the right-click menu). Reports state the threshold on the cover and
list the images at the end.

Plain strings (not f-strings): the JSON replaces __WIDE__.
"""
import json

CSS = """
    <style>
      #toolbar .scope-badge.wide { border-color: #F2A93B; cursor: pointer; }
      #toolbar .scope-badge.wide:hover { background: #3A2E14; }
      #wide-panel {
        position: fixed; top: 48px; bottom: 0; width: 380px;
        background: #252525; border-left: 1px solid #3D3D3D;
        color: #F0F0F0; font-family: "Segoe UI", sans-serif; font-size: 12px;
        z-index: 1000; display: none; flex-direction: column;
      }
      #wide-panel.open { display: flex; }
      #wide-panel .panel-header {
        padding: 14px 16px; border-bottom: 1px solid #3D3D3D;
        display: flex; align-items: center; justify-content: space-between;
      }
      #wide-panel .panel-header h3 { margin: 0; font-size: 14px;
        text-transform: uppercase; letter-spacing: 0.5px; }
      #wide-panel .close-btn { background: none; border: none;
        color: #A8A8A8; font-size: 20px; cursor: pointer; padding: 0; }
      #wide-panel .close-btn:hover { color: #ED1C24; }
      #wide-note { padding: 10px 14px; color: #A8A8A8; font-size: 11px;
                   border-bottom: 1px solid #3D3D3D; line-height: 1.45; }
      #wide-list { flex: 1; overflow-y: auto; padding: 6px 10px; }
      .wide-item { display: flex; gap: 10px; padding: 8px 4px;
                   border-bottom: 1px solid #333; align-items: center; }
      .wide-item .th { width: 64px; height: 64px; flex: none;
        display: flex; align-items: center; justify-content: center;
        background: repeating-conic-gradient(#3A3A3A 0% 25%, #2A2A2A 0% 50%)
                    50% / 12px 12px; }
      .wide-item .th img { max-width: 64px; max-height: 64px; }
      .wide-item .tx { flex: 1; min-width: 0; }
      .wide-item .md { font-family: Consolas, monospace; font-size: 11px;
                       color: #F0F0F0; }
      .wide-item .ct { color: #C8C8C8; margin-top: 2px; }
      .wide-item button { background: #363636; color: #F0F0F0;
        border: 1px solid #3D3D3D; padding: 4px 8px; cursor: pointer;
        font-size: 11px; margin-top: 4px; }
      .wide-item button:hover { border-color: #ED1C24; }
    </style>
"""

PANEL = """
    <div id="wide-panel">
      <div class="panel-header">
        <h3>Left out: widely shared</h3>
        <button class="close-btn" id="wide-close">&times;</button>
      </div>
      <div id="wide-note"></div>
      <div id="wide-list"></div>
    </div>
"""

JS = r"""
    <script>
    const WIDE = __WIDE__;
    const WIDE_META = {};
    (WIDE && WIDE.images || []).forEach(e => { WIDE_META[e.md5] = e; });
    window.WIDE_META = WIDE_META;
    const WIDE_SHOW = 300;
    const wideEsc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
      c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
              "'": "&#39;" })[c]);

    function wideRuleText() {
      if (!WIDE) return "";
      return `Images shared by more than ${WIDE.over} documents`
        + (WIDE.grouped ? " (a document and its prior versions count as one)"
                        : " (each prior version counts as a document)")
        + " were left out when this graph was made";
    }
    // documents counted as on the graph screen (a document with its prior
    // versions as one when grouped), and each version separately
    function wideDocsText() {
      const n = WIDE.documents_only, a = WIDE.analyses_only;
      return `${n} document(s)` + (a != null && a !== n
        ? ` (${a} counting each prior version separately)` : "");
    }
    // a line for the report cover
    window.wideCoverLine = () => WIDE
      ? `<br>${wideEsc(wideRuleText())}: ${WIDE.images.length} image(s), `
        + `listed at the end of this report.`
        + (WIDE.documents_only ? ` ${wideDocsText()} had no other image `
           + `in scope; they are listed with nothing to show.` : "")
      : "";
    // a section at the end of reports
    window.wideReportHtml = () => {
      if (!WIDE || !WIDE.images.length) return "";
      const rows = WIDE.images.map(e => `<tr><td>${e.thumbnail
          ? `<img src="${e.thumbnail}" style="max-width:60px;max-height:60px">`
          : ""}</td><td><code>${wideEsc(e.md5)}</code></td>`
        + `<td>${e.documents}</td><td>${e.placements}</td>`
        + `<td>${e.pages}</td></tr>`).join("");
      return `<h3 class="section-heading">Left out as widely shared `
        + `(${WIDE.images.length})</h3><p>${wideEsc(wideRuleText())}. `
        + `They are not in the graph, its filters or its counts.</p>`
        + `<table class="appearances-table"><thead><tr><th></th><th>MD5</th>`
        + `<th>Documents</th><th>Placements</th><th>Pages</th></tr></thead>`
        + `<tbody>${rows}</tbody></table>`;
    };

    function wideRender() {
      if (!WIDE) return;
      document.getElementById("wide-note").textContent = wideRuleText()
        + (WIDE.set_total != null
           ? `: ${WIDE.set_total} image(s) in the set of group graphs, `
             + `${WIDE.images.length} of them in this group's documents `
             + `(listed here; the index page lists them all).`
           : `: ${WIDE.images.length} image(s).`)
        + ` They are not in the graph, its filters or its counts.` + (WIDE.documents_only
          ? ` ${wideDocsText()} had no other image in scope; they are `
            + `listed in Documents → No images.` : "");
      const list = document.getElementById("wide-list");
      list.innerHTML = WIDE.images.slice(0, WIDE_SHOW).map((e, i) =>
        `<div class="wide-item"><div class="th">${e.thumbnail
           ? `<img src="${e.thumbnail}" alt="">` : ""}</div>`
        + `<div class="tx"><div class="md">${wideEsc(e.md5)}</div>`
        + `<div class="ct">In ${e.documents} documents · `
        + `${e.placements} placements on ${e.pages} pages</div>`
        + `<button data-i="${i}">Open image</button></div></div>`).join("")
        + (WIDE.images.length > WIDE_SHOW ? `<div class="wide-item">… `
           + `and ${WIDE.images.length - WIDE_SHOW} more (all are listed in `
           + `reports)</div>` : "");
      list.querySelectorAll("button[data-i]").forEach(b =>
        b.addEventListener("click", () => {
          const e = WIDE.images[+b.getAttribute("data-i")];
          if (typeof openImageTab === "function") openImageTab(e.md5);
        }));
    }

    (function wideSetup() {
      const badge = document.getElementById("wide-badge");
      if (!badge) return;
      const panel = document.getElementById("wide-panel");
      badge.addEventListener("click", () => {
        const opening = !panel.classList.contains("open");
        ["docs-panel", "filters-panel", "excluded-panel", "report-panel"]
          .forEach(id => { const p = document.getElementById(id);
                           if (p) p.classList.remove("open"); });
        panel.classList.toggle("open", opening);
        if (opening) wideRender();
        if (typeof layoutMarkActive === "function") setTimeout(layoutMarkActive, 0);
      });
      document.getElementById("wide-close").addEventListener("click", () =>
        panel.classList.remove("open"));
    })();
    </script>
"""


def badge_html(wide):
    if not wide:
        return ""
    n = len(wide.get("images") or [])
    if n == 0 and wide.get("set_total") is not None:
        return ""            # a group graph none of whose images was left out
    tip = (f"{n} image(s) shared by more than {wide['over']} documents were "
           f"left out of this graph. Click to see them.")
    if wide.get("set_total") is not None:          # a group graph
        tip = (f"{n} of the {wide['set_total']} image(s) left out of this "
               f"set of group graphs as shared by more than {wide['over']} "
               f"documents are in this group's documents. Click to see "
               f"them; the index page lists them all.")
    return (f' <span class="scope-badge wide" id="wide-badge" title="{tip}">'
            f'Images left out: {n} widely shared</span>')


def inject(toolbar_html, wide):
    """Returns (css, toolbar_html, script)."""
    data = json.dumps(wide or None).replace("</", "<\\/")
    tb = toolbar_html.replace('<div id="report-panel">',
                              PANEL + '    <div id="report-panel">', 1)
    return CSS, tb, JS.replace("__WIDE__", data)
