"""
The graph page's layout (1.4.0, build 2026-12-08e): the top bar keeps what
identifies the graph (title, scope and list badges, legend) and a View menu
for occasional actions; the panes open from a tab strip down the right edge,
one at a time.

  View menu      Fit to screen, Reset layout, Exclude all images,
                 Include all images (the same buttons and handlers as
                 before, moved into a menu)
  Tab strip      Documents, Excluded, Report (Filters joins it later), each
                 with its count; the open pane's tab is highlighted
  Report pane    the images added to the report (thumbnail, MD5, documents),
                 each removable, and the Generate button: a report is
                 checked before it is produced

Plain strings (not f-strings).
"""

RAIL_W = 84

CSS = """
    <style>
      #mynetwork { right: %(w)dpx !important; }
      #excluded-panel, #docs-panel, #report-panel, #filters-panel,
      #wide-panel {
        right: %(w)dpx !important; }
      #view-menu { position: relative; margin-left: 12px; }
      #view-menu #view-btn { margin-left: 0; }
      #view-dropdown {
        display: none; position: absolute; right: 0; top: 36px;
        background: #252525; border: 1px solid #3D3D3D; min-width: 200px;
        box-shadow: 0 4px 14px rgba(0,0,0,0.5); z-index: 1100;
        padding: 4px 0;
      }
      #view-dropdown.open { display: block; }
      #toolbar #view-dropdown button {
        display: block; width: 100%%; text-align: left; margin: 0;
        border: none; background: transparent; padding: 8px 14px;
        border-radius: 0;
      }
      #toolbar #view-dropdown button:hover { background: #3A3A3A; }
      #view-dropdown .sep { border-top: 1px solid #3D3D3D; margin: 4px 0; }
      /* the toolbar, and so its View menu, above the side panes (1000) and
         the tab strip (1001); build 2026-12-09f */
      #toolbar { z-index: 1050 !important; }
      #side-rail {
        position: fixed; top: 48px; right: 0; bottom: 0; width: %(w)dpx;
        background: #1F1F1F; border-left: 1px solid #3D3D3D;
        display: flex; flex-direction: column; gap: 6px; padding: 8px 6px;
        box-sizing: border-box; z-index: 1001;
        font-family: "Segoe UI", sans-serif;
      }
      .rail-btn {
        background: #363636; color: #F0F0F0; border: 1px solid #3D3D3D;
        border-radius: 3px; cursor: pointer; padding: 10px 2px 8px;
        font-family: "Segoe UI", sans-serif; font-size: 12px;
        display: flex; flex-direction: column; align-items: center; gap: 5px;
      }
      .rail-btn:hover { border-color: #ED1C24; }
      .rail-btn.active { border-color: #ED1C24; background: #3A2A2A; }
      .rail-btn .count {
        background: #ED1C24; color: #fff; padding: 1px 7px;
        border-radius: 10px; font-size: 11px; margin: 0;
      }
      #report-panel {
        position: fixed; top: 48px; bottom: 0; width: 340px;
        background: #252525; border-left: 1px solid #3D3D3D;
        color: #F0F0F0; font-family: "Segoe UI", sans-serif;
        z-index: 1000; display: none; flex-direction: column;
      }
      #report-panel.open { display: flex; }
      #report-panel .panel-header {
        padding: 14px 16px; border-bottom: 1px solid #3D3D3D;
        display: flex; align-items: center; justify-content: space-between;
      }
      #report-panel .panel-header h3 {
        margin: 0; font-size: 14px; text-transform: uppercase;
        letter-spacing: 0.5px;
      }
      #report-panel .close-btn {
        background: none; border: none; color: #A8A8A8;
        font-size: 20px; cursor: pointer; padding: 0;
      }
      #report-panel .close-btn:hover { color: #ED1C24; }
      #report-note { padding: 8px 16px; font-size: 11px; color: #A8A8A8;
                     border-bottom: 1px solid #3D3D3D; }
      #report-list { flex: 1; overflow-y: auto; padding: 8px; }
      #report-list .item {
        background: #363636; margin-bottom: 8px; padding: 8px;
        border-radius: 3px; border: 1px solid #3D3D3D;
        display: flex; gap: 8px; align-items: center; font-size: 11px;
      }
      #report-list .item img {
        width: 56px; height: 56px; object-fit: contain; background: #fff;
        border: 1px solid #555; flex: none;
      }
      #report-list .item .info { flex: 1; min-width: 0; color: #A8A8A8; }
      #report-list .item .info code { color: #F0F0F0; word-break: break-all; }
      #report-list .item button {
        background: #363636; color: #F0F0F0; border: 1px solid #3D3D3D;
        padding: 4px 8px; cursor: pointer; font-size: 11px; flex: none;
      }
      #report-list .item button:hover { border-color: #ED1C24; }
      #report-list .empty { text-align: center; color: #7A7A7A;
                            padding: 30px 16px; font-size: 12px; }
      #report-generate {
        margin: 8px 12px 12px; background: #ED1C24; color: #fff;
        border: none; padding: 10px; font-size: 13px; cursor: pointer;
        border-radius: 2px;
      }
      #report-generate:disabled { background: #555; cursor: default; }
      #graph-counter {
        position: fixed; left: 10px; bottom: 8px; z-index: 900;
        background: rgba(27,27,27,0.85); border: 1px solid #3D3D3D;
        color: #A8A8A8; font: 11px "Segoe UI", sans-serif;
        padding: 4px 9px; border-radius: 3px; pointer-events: none;
      }
      #graph-counter b { color: #F0F0F0; font-weight: 600; }
    </style>
""" % {"w": RAIL_W}

VIEW_MENU = """
      <div id="view-menu">
        <button id="view-btn" title="Layout and bulk actions">View &#9662;</button>
        <div id="view-dropdown">
          <button id="fit-btn">Fit to screen</button>
          <button id="physics-btn" title="Let the nodes settle again (does not change what is shown or excluded)">Reset layout</button>
          <div class="sep"></div>
          <button id="exclude-all-btn">Exclude all images</button>
          <button id="include-all-btn">Include all images</button>
          <button id="clear-excl-btn" title="Bring back every excluded image and document; the report selection and filters stay as they are">Clear all exclusions</button>
          <div class="sep"></div>
          <button id="save-view-btn" title="Save filters, exclusions and the images added to the report to a file, to pick up this review later or in another graph">Save view&hellip;</button>
          <button id="load-view-btn" title="Load a saved view: it replaces the current filters, exclusions and report selection">Load view&hellip;</button>
        </div>
      </div>
"""

RAIL_OPEN = '\n    <div id="side-rail">\n      '
RAIL_BUTTONS = """<button id="excluded-btn" class="rail-btn" data-pane="excluded-panel"
        title="Images and documents you have excluded from the view">
        Excluded <span class="count" id="excluded-total-count">0</span>
      </button>
      <button id="report-btn" class="rail-btn" data-pane="report-panel"
        title="Images added to the report; check them, then generate">
        Report <span class="count" id="report-count">0</span>
      </button>
    </div>
    <div id="graph-counter"></div>
    <div id="report-panel">
      <div class="panel-header">
        <h3>Report</h3>
        <button class="close-btn" id="report-close">&times;</button>
      </div>
      <div id="report-note">Images added to the report, most significant
        first as they will appear. Right-click an image in the graph to add
        or remove it.</div>
      <div id="report-list"></div>
      <button id="report-generate">Generate report</button>
    </div>
"""

JS = r"""
    <script>
    (function () {
      const PANES = ["docs-panel", "filters-panel", "excluded-panel",
                     "report-panel", "wide-panel"];
      const rail = () => document.querySelectorAll("#side-rail .rail-btn");

      function markActive() {
        rail().forEach(b => {
          const p = document.getElementById(b.getAttribute("data-pane"));
          b.classList.toggle("active", !!(p && p.classList.contains("open")));
        });
      }
      window.layoutMarkActive = markActive;

      // One pane at a time: a tab closes the others (its own handler opens
      // or closes its pane), then the tabs show which one is open.
      rail().forEach(b => {
        b.addEventListener("click", () => {
          const mine = b.getAttribute("data-pane");
          PANES.forEach(id => {
            if (id !== mine) {
              const p = document.getElementById(id);
              if (p) p.classList.remove("open");
            }
          });
          setTimeout(markActive, 0);
        });
      });
      // the Excluded list is drawn when its pane opens (build 2026-12-09c)
      document.getElementById("excluded-btn").addEventListener("click", () =>
        setTimeout(() => {
          const p = document.getElementById("excluded-panel");
          if (p && p.classList.contains("open")
              && typeof updateExcludedPanel === "function") {
            updateExcludedPanel();
          }
        }, 0));
      ["close-panel", "docs-close", "report-close"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("click", () => setTimeout(markActive, 0));
      });

      // View menu
      const menu = document.getElementById("view-dropdown");
      document.getElementById("view-btn").addEventListener("click", e => {
        e.stopPropagation();
        menu.classList.toggle("open");
      });
      menu.querySelectorAll("button").forEach(b =>
        b.addEventListener("click", () => menu.classList.remove("open")));
      document.addEventListener("click", e => {
        if (!document.getElementById("view-menu").contains(e.target))
          menu.classList.remove("open");
      });
      // Typing in a box never reaches the graph's keyboard navigation
      // (build 2026-12-21e). vis-network zooms and pans with + = - _ [ ],
      // the arrow keys and Page Up/Down. With its default keyboard option
      // it listens on the whole window in the capture phase, before any
      // handler of the page, and cancels those keys, so they could not be
      // typed in a filter or search box (the 21c guard, on the document,
      // came too late). The graph is now made with keyboard.bindToWindow
      // false: the keys act only while the graph itself has the focus,
      // and clicking the graph gives it the focus.
      (function () {
        const frame = (typeof network !== "undefined" && network
                       && network.canvas && network.canvas.frame)
          || document.querySelector("#mynetwork .vis-network");
        if (!frame) return;
        frame.style.outline = "none";
        frame.addEventListener("pointerdown", () => {
          if (document.activeElement !== frame) {
            try { frame.focus({ preventScroll: true }); }
            catch (e) { frame.focus(); }
          }
        }, true);
      })();
      document.addEventListener("keydown", e => {
        if (e.key === "Escape") {
          menu.classList.remove("open");
          PANES.forEach(id => {
            const p = document.getElementById(id);
            if (p) p.classList.remove("open");
          });
          markActive();
        }
      });

      // Clear all exclusions (build 2026-12-09e): every excluded document
      // and image back in one batch; report selection and filters kept
      window.clearAllExclusions = () => {
        const docs = Array.from(excludedDocuments);
        const imgs = Array.from(excludedImages);
        batchDataSets(() => {
          docs.forEach(a => restoreDocument(String(a), {
            skipPanelUpdate: true, skipRelayout: true }));
          imgs.forEach(m => restoreImage(m, {
            skipPanelUpdate: true, skipRelayout: true }));
        });
        // images excluded while not in the graph (e.g. their document
        // was excluded too) are no longer excluded either
        excludedImages.clear();
        window.VERSION_HIDE_ACTIVE = false;
        updateExcludedPanel();
        if (docs.length || imgs.length) relayoutNewNodes();
        return [docs, imgs];
      };
      document.getElementById("clear-excl-btn").addEventListener("click", () => {
        const [docs, imgs] = clearAllExclusions();
        if (typeof graphToast === "function") {
          graphToast(`${docs.length} document(s) and ${imgs.length} image(s) `
            + `brought back.`);
        }
      });

      // Report pane
      document.getElementById("report-btn").addEventListener("click", () => {
        const p = document.getElementById("report-panel");
        p.classList.toggle("open");
        if (p.classList.contains("open")) renderReportPanel();
      });
      document.getElementById("report-close").addEventListener("click", () =>
        document.getElementById("report-panel").classList.remove("open"));
      document.getElementById("report-generate").addEventListener("click",
        () => generateReport());
    })();

    // Node and link counts (build 2026-12-09b), bottom left, kept up to
    // date as images and documents are excluded and restored.
    (function () {
      if (typeof nodes === "undefined" || !nodes.get) return;
      const fmt = n => n.toLocaleString();
      function tally() {
        const t = { all: 0, doc: 0, img: 0, page: 0 };
        nodes.get().forEach(n => {
          if (n.hidden) return;          // filtered out (build 2026-12-09e)
          t.all += 1;
          const id = String(n.id);
          if (id.startsWith("doc_")) t.doc += 1;
          else if (id.startsWith("img_")) t.img += 1;
          else if (id.startsWith("page_")) t.page += 1;
        });
        let links = 0;
        edges.get().forEach(e => {
          const a = nodes.get(e.from), b = nodes.get(e.to);
          if (a && b && !a.hidden && !b.hidden) links += 1;
        });
        t.links = links;
        return t;
      }
      const total = tally();
      function draw() {
        const t = tally();
        const parts = [`${fmt(t.doc)} documents`, `${fmt(t.img)} images`];
        if (total.page) parts.push(`${fmt(t.page)} pages`);
        const of = t.all === total.all ? ""
          : ` of ${fmt(total.all)}`;
        document.getElementById("graph-counter").innerHTML =
          `Showing <b>${fmt(t.all)}</b>${of} nodes (${parts.join(", ")})`
          + ` &middot; <b>${fmt(t.links)}</b> links`;
      }
      window.updateGraphCounter = draw;
      draw();
      let pending = null;
      const later = () => {
        clearTimeout(pending);
        pending = setTimeout(draw, 250);
      };
      if (typeof nodes.on === "function") nodes.on("*", later);
      if (typeof edges.on === "function") edges.on("*", later);
    })();

    function renderReportPanel() {
      const list = document.getElementById("report-list");
      const gen = document.getElementById("report-generate");
      if (!list) return;
      const items = Array.from(reportImages);
      gen.disabled = items.length === 0;
      gen.textContent = items.length
        ? `Generate report (${items.length} image${items.length === 1 ? "" : "s"})`
        : "Generate report";
      if (!items.length) {
        list.innerHTML = '<div class="empty">No images in the report yet.'
          + '<br><br>Right-click an image in the graph and choose '
          + '"Add to report".</div>';
        return;
      }
      items.sort((a, b) => {
        const ma = IMAGE_META[a] || {}, mb = IMAGE_META[b] || {};
        return ((mb.is_cross_doc ? 1 : 0) - (ma.is_cross_doc ? 1 : 0))
          || ((mb.usage || []).length - (ma.usage || []).length);
      });
      list.innerHTML = items.map(md5 => {
        const m = IMAGE_META[md5] || {};
        const docs = new Set((m.usage || []).map(u => u.pdf || u.doc));
        const thumb = m.thumbnail ? `<img src="${m.thumbnail}" alt="">` : "";
        return `<div class="item">${thumb}<div class="info">`
          + `<code>${escapeHtml(md5.slice(0, 16))}&hellip;</code><br>`
          + `${(m.usage || []).length} placement(s) in ${docs.size} `
          + `document(s)${m.is_cross_doc ? " &middot; cross-document" : ""}`
          + `</div><button data-md5="${escapeHtml(md5)}">Remove</button></div>`;
      }).join("");
      list.querySelectorAll("button[data-md5]").forEach(b =>
        b.addEventListener("click", () =>
          toggleReport(b.getAttribute("data-md5"))));
    }
    </script>
"""


def apply(toolbar_html):
    """Returns (css, toolbar_html, script) for the page: the View menu in
    place of the four action buttons, and the tab strip and Report pane in
    place of the Report and Excluded buttons."""
    import re
    tb = toolbar_html
    # the four occasional actions move into the View menu
    for bid in ("exclude-all-btn", "include-all-btn", "fit-btn",
                "physics-btn"):
        tb, n = re.subn(r'\s*<button id="%s">[^<]*</button>' % bid, "", tb,
                        count=1)
        assert n == 1, bid
    # the Report and Excluded buttons leave the top bar for the tab strip
    tb, n = re.subn(r'\s*<button id="report-btn">.*?</button>'
                    r'\s*<button id="excluded-btn">.*?</button>\s*</div>',
                    VIEW_MENU + "    </div>" + RAIL_OPEN + RAIL_BUTTONS,
                    tb, count=1, flags=re.S)
    assert n == 1, "toolbar layout"
    return CSS, tb, JS
