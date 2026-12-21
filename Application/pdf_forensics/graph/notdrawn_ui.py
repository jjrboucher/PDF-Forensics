"""
Documents that are not drawn, and why (1.4.1, build 2026-12-18).

A document can be listed in the Documents pane but not drawn because:

  excluded     you excluded it, or "Hide prior versions that add nothing"
               did (it is in the Excluded pane's list)
  images       every one of its images is excluded (for example by
               "Exclude low-risk images"), so it had nothing left to show
  filtered     it is drawn but hidden by the filters in force
  unknown      none of the above: the graph has no record of why

Clicking such a document in the Documents pane opens a message in the page
(no browser alert) naming the reason, with "Bring it back" for the first
two and the last, and "Open Filters" for filtered. The Excluded pane lists,
under its own documents, those not drawn because all their images are
excluded, and any with no record, each with the same message before it is
brought back; the Documents badge and the pane's total count them too.

"Copy details" (in the message for "unknown", and in the Excluded pane)
copies what the page knows: version and build, group, the node counter,
exclusion and filter counts, the documents not drawn by analysis ID and
reason, and the last 20 actions taken in this tab. No file names, paths or
metadata values are included (the analysis ID and the counts identify the
case state without exposing it).

Plain string (no f-string braces); appended after the other scripts.
"""

CSS = """
    <style>
      #nd-modal { position: fixed; inset: 0; background: rgba(0,0,0,.55);
                  z-index: 3000; display: none; align-items: center;
                  justify-content: center; }
      #nd-modal.open { display: flex; }
      #nd-box { background: #252525; border: 1px solid #3D3D3D;
                border-top: 3px solid #ED1C24; color: #F0F0F0;
                font: 13px "Segoe UI", sans-serif; width: 480px;
                max-width: 92vw; padding: 16px 18px; }
      #nd-box h4 { margin: 0 0 8px; font-size: 14px; }
      #nd-box .nd-doc { color: #C8C8C8; font-size: 12px; margin-bottom: 10px;
                        word-break: break-all; }
      #nd-box p { margin: 6px 0; line-height: 1.45; }
      #nd-box .nd-btns { display: flex; gap: 8px; justify-content: flex-end;
                         margin-top: 14px; flex-wrap: wrap; }
      #nd-box button { background: #363636; color: #F0F0F0;
                       border: 1px solid #3D3D3D; padding: 6px 12px;
                       cursor: pointer; font-size: 12px; }
      #nd-box button.primary { background: #2C6CB0; border-color: #2C6CB0; }
      #nd-box button:hover { border-color: #ED1C24; }
      #nd-box .nd-copied { color: #5DCAA5; font-size: 11px; margin-right: auto;
                           align-self: center; }
      .cov-item .nd-tag { color: #EF9F27; }
      .nd-head { color: #EF9F27; font-size: 12px; text-transform: uppercase;
                 letter-spacing: .4px; margin: 14px 4px 6px; }
      .nd-why { color: #A8A8A8; font-size: 11px; margin: 4px 0 6px; }
    </style>
"""

HTML = """
    <div id="nd-modal" role="dialog" aria-modal="true">
      <div id="nd-box">
        <h4 id="nd-title"></h4>
        <div class="nd-doc" id="nd-doc"></div>
        <div id="nd-text"></div>
        <div class="nd-btns">
          <span class="nd-copied" id="nd-copied"></span>
          <button id="nd-copy">Copy details</button>
          <button id="nd-cancel">Cancel</button>
          <button id="nd-ok" class="primary"></button>
        </div>
      </div>
    </div>
"""

JS = r"""
    <script>
    (function () {
      // ---------------------------------------------------------------
      // Action log: the last 20 actions in this tab, with counts only
      // ---------------------------------------------------------------
      const LOG = [];
      let depth = 0;
      const now = () => new Date().toTimeString().slice(0, 8);
      function drawnState() {
        let docs = 0, hiddenDocs = 0, imgs = 0;
        if (typeof nodes !== "undefined" && nodes.get) {
          nodes.get().forEach(n => {
            const id = String(n.id);
            if (id.startsWith("doc_")) { docs += 1; if (n.hidden) hiddenDocs += 1; }
            else if (id.startsWith("img_")) imgs += 1;
          });
        }
        return { docs_drawn: docs, docs_hidden_by_filters: hiddenDocs,
                 images_drawn: imgs,
                 docs_excluded: excludedDocuments.size,
                 images_excluded: excludedImages.size };
      }
      function argText(name, args) {
        const a = args[0];
        if (a == null) return "";
        if (typeof a === "string" || typeof a === "number") {
          // analysis IDs, node IDs and risk tiers only (no names)
          return /^(doc_|page_)?\d+$|^(low|mid|high)$/.test(String(a))
            ? String(a) : (/^img_|^[0-9a-f]{32}$/.test(String(a))
                           ? "image" : "");
        }
        if (Array.isArray(a)) return a.length + " item(s)";
        return "";
      }
      function ndLog(action, arg) {
        LOG.push(Object.assign({ t: now(), action: action, arg: arg || "" },
                               drawnState()));
        while (LOG.length > 20) LOG.shift();
      }
      window.ndLog = ndLog;
      const WRAP = ["excludeImage", "excludeDocument", "excludeByRisk",
        "includeByRisk", "excludeAllImages", "includeAllImages",
        "excludeAllCrossDoc", "includeAllCrossDoc", "restoreImage",
        "restoreDocument", "restoreFamily", "excludeVersionReuse",
        "includeVersionReuse", "hidePriorVersionsAddingNothing",
        "showAllPriorVersions", "clearAllExclusions", "fltApply", "fltClear",
        "applyView"];
      WRAP.forEach(name => {
        const f = window[name];
        if (typeof f !== "function" || f._ndWrapped) return;
        const w = function () {
          depth += 1;
          try { return f.apply(this, arguments); }
          finally {
            depth -= 1;
            if (depth === 0) {
              try { ndLog(name, argText(name, arguments)); } catch (e) {}
            }
          }
        };
        w._ndWrapped = true;
        window[name] = w;
      });
      // clicks on named controls (menus, View, legend), by id only
      document.addEventListener("click", ev => {
        const el = ev.target && ev.target.closest
          && ev.target.closest("button[id], [id^='menu-'], .legend-item[id]");
        if (el && el.id && !el.id.startsWith("nd-")) {
          setTimeout(() => ndLog("click #" + el.id, ""), 0);
        }
      }, true);

      // ---------------------------------------------------------------
      // Why a document is not drawn
      // ---------------------------------------------------------------
      let DOC_IMGS = null;
      function docImages(aid) {
        if (!DOC_IMGS) {
          DOC_IMGS = {};
          const pageImgs = {}, pageDoc = {};
          (window.ORIGINAL_EDGES || []).forEach(e => {
            const a = String(e.from), b = String(e.to);
            [[a, b], [b, a]].forEach(([x, y]) => {
              if (x.startsWith("doc_") && y.startsWith("img_")) {
                (DOC_IMGS[x.slice(4)] = DOC_IMGS[x.slice(4)] || new Set())
                  .add(y.slice(4));
              } else if (x.startsWith("page_") && y.startsWith("img_")) {
                (pageImgs[x] = pageImgs[x] || new Set()).add(y.slice(4));
              } else if (x.startsWith("doc_") && y.startsWith("page_")) {
                pageDoc[y] = x.slice(4);
              }
            });
          });
          Object.keys(pageImgs).forEach(p => {
            const d = pageDoc[p];
            if (d == null) return;
            DOC_IMGS[d] = DOC_IMGS[d] || new Set();
            pageImgs[p].forEach(m => DOC_IMGS[d].add(m));
          });
        }
        return DOC_IMGS[String(aid)] || new Set();
      }
      function reasonOf(aid) {
        aid = String(aid);
        const n = (typeof nodes !== "undefined" && nodes.get)
          ? nodes.get("doc_" + aid) : null;
        if (n) return { kind: n.hidden ? "filtered" : "drawn" };
        if (excludedDocuments.has(aid)) return { kind: "excluded" };
        const imgs = Array.from(docImages(aid));
        const ex = imgs.filter(m => excludedImages.has(m));
        const tiers = {};
        ex.forEach(m => {
          const t = ((IMAGE_META[m] || {}).risk_tier) || "low";
          tiers[t] = (tiers[t] || 0) + 1;
        });
        if (imgs.length && ex.length === imgs.length) {
          return { kind: "images", n: imgs.length, tiers: tiers, imgs: imgs };
        }
        return { kind: "unknown", n: imgs.length, k: ex.length };
      }
      window.ndReasonOf = reasonOf;
      // documents not drawn without being in the Excluded list
      function implicitNotDrawn() {
        return Object.keys(DOC_META).filter(a => {
          const r = reasonOf(a);
          return r.kind === "images" || r.kind === "unknown";
        });
      }
      window.ndImplicit = implicitNotDrawn;

      function docLabel(aid) {
        const m = DOC_META[aid] || {};
        return (m.pdf_filename || ("Document " + aid))
          + (m.is_version ? " (prior version " + m.version_number + ")" : "");
      }
      const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
        c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
      function tierText(t) {
        const parts = ["high", "mid", "low"].filter(k => t[k])
          .map(k => t[k] + " " + (k === "mid" ? "medium" : k) + "-risk");
        return parts.length ? " (" + parts.join(", ") + ")" : "";
      }

      // ---------------------------------------------------------------
      // Copy details: counts and IDs only
      // ---------------------------------------------------------------
      function details() {
        const flt = (typeof FILTER !== "undefined" && FILTER.sel)
          ? Object.keys(FILTER.sel).filter(k => FILTER.sel[k].size)
              .map(k => k + ": " + FILTER.sel[k].size + " value(s)")
          : [];
        if (typeof FILTER !== "undefined" && (FILTER.from || FILTER.to)) {
          flt.push("date range");
        }
        const notDrawn = Object.keys(DOC_META).map(a => [a, reasonOf(a)])
          .filter(([a, r]) => r.kind !== "drawn")
          .map(([a, r]) => ({ analysis_id: Number(a), reason: r.kind,
                              images: r.n, images_excluded: r.k }));
        const b = (typeof BRANDING !== "undefined" && BRANDING) || {};
        const out = {
          page: "graph", tool: b.tool_label || "",
          group: (typeof COVERAGE !== "undefined" && COVERAGE.group)
            ? COVERAGE.group.label || "" : "",
          counter: (document.getElementById("graph-counter") || {})
            .innerText || "",
          documents_in_graph: Object.keys(DOC_META).length,
          state: drawnState(),
          filters: flt,
          not_drawn: notDrawn,
          last_actions: LOG.slice(),
        };
        return JSON.stringify(out, null, 1);
      }
      function copyDetails(note) {
        const text = details();
        const done = () => { if (note) note.textContent = "Copied."; };
        const fallback = () => {
          const ta = document.createElement("textarea");
          ta.value = text; document.body.appendChild(ta); ta.select();
          try { document.execCommand("copy"); done(); }
          catch (e) { if (note) note.textContent = "Copy failed."; }
          ta.remove();
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, fallback);
        } else fallback();
      }
      window.ndCopyDetails = copyDetails;
      window.ndDetails = details;

      // ---------------------------------------------------------------
      // The message
      // ---------------------------------------------------------------
      const modal = () => document.getElementById("nd-modal");
      function close() { modal().classList.remove("open"); }
      function focusDoc(aid) {
        const id = "doc_" + aid;
        if (nodes.get(id) && !nodes.get(id).hidden) {
          network.focus(id, { scale: 1.0, animation: { duration: 500 } });
          network.selectNodes([id]);
        }
      }
      function afterRestore(aid) {
        if (typeof updateExcludedPanel === "function") updateExcludedPanel();
        if (typeof relayoutNewNodes === "function") relayoutNewNodes();
        setTimeout(() => focusDoc(aid), 600);
      }
      function open(aid) {
        aid = String(aid);
        const r = reasonOf(aid);
        if (r.kind === "drawn") { focusDoc(aid); return; }
        let title, text, ok = null, act = null, copy = false;
        if (r.kind === "filtered") {
          title = "Hidden by the filters";
          text = "<p>This document is in the graph but the filters in force "
            + "hide it.</p><p>Open the Filters pane to change or remove "
            + "them.</p>";
          ok = "Open Filters";
          act = () => {
            const b = document.getElementById("filters-btn");
            if (b) b.click();
          };
        } else if (r.kind === "excluded") {
          title = "Excluded";
          text = "<p>This document was excluded from the view (by you, or by "
            + "\"Hide prior versions that add nothing\"). It is listed in the "
            + "Excluded pane.</p><p>Bring it back into the graph?</p>";
          ok = "Bring it back";
          act = () => { restoreDocument(aid); afterRestore(aid); };
        } else if (r.kind === "images") {
          title = "Not drawn: all its images are excluded";
          text = "<p>All " + r.n + " of this document's images are excluded"
            + tierText(r.tiers) + ", so it had nothing left to show and was "
            + "taken out of the view with them. It was not excluded itself."
            + "</p><p>Bring it back with its " + r.n + " image(s)? Those "
            + "images will show again wherever they appear, including in "
            + "other documents.</p>";
          ok = "Bring it back";
          act = () => {
            batchDataSets(() => r.imgs.forEach(m => {
              if (excludedImages.has(m)) restoreImage(m, {
                skipPanelUpdate: true, skipRelayout: true });
            }));
            if (!nodes.get("doc_" + aid)) restoreDocument(aid);
            afterRestore(aid);
          };
        } else {
          title = "Not drawn, with no record of why";
          text = "<p>This document is not in the view, and the graph has no "
            + "record of why: it was not excluded, and " + (r.k || 0)
            + " of its " + (r.n || 0) + " image(s) are excluded.</p>"
            + "<p>Bring it back with the images of it that are not excluded?"
            + "</p><p>To help find the cause, use Copy details and send what "
            + "it copies. It holds counts, analysis IDs and the last actions "
            + "in this tab, with no file names or paths.</p>";
          ok = "Bring it back";
          act = () => { restoreDocument(aid); afterRestore(aid); };
          copy = true;
          ndLog("not drawn, no record", aid);
        }
        document.getElementById("nd-title").textContent = title;
        document.getElementById("nd-doc").textContent = docLabel(aid);
        document.getElementById("nd-text").innerHTML = text;
        document.getElementById("nd-copied").textContent = "";
        const okBtn = document.getElementById("nd-ok");
        okBtn.textContent = ok || "OK";
        okBtn.onclick = () => { close(); if (act) act(); };
        document.getElementById("nd-copy").style.display =
          copy ? "" : "none";
        modal().classList.add("open");
        okBtn.focus();
      }
      window.ndOpen = open;

      function setup() {
        const m = modal();
        if (!m) return;
        document.getElementById("nd-cancel").onclick = close;
        document.getElementById("nd-copy").onclick = () =>
          copyDetails(document.getElementById("nd-copied"));
        m.addEventListener("click", ev => { if (ev.target === m) close(); });
        document.addEventListener("keydown", ev => {
          if (ev.key === "Escape" && m.classList.contains("open")) close();
        });
      }
      setup();

      // Documents pane: a document is focused, or the message says why not
      if (typeof covFocus === "function") {
        window.covFocus = e => open(e.id);
      }
      // and each one not drawn is marked in the list
      if (typeof covItemHtml === "function") {
        const orig = covItemHtml;
        window.covItemHtml = function (tab, e, i, q) {
          let h = orig(tab, e, i, q);
          if (tab === "graphed" && e && e.id != null) {
            const r = reasonOf(e.id);
            if (r.kind !== "drawn") {
              const tag = r.kind === "filtered" ? "hidden by filters"
                : r.kind === "excluded" ? "excluded" : "not drawn";
              const k = h.lastIndexOf("</div></div>");
              if (k > 0) h = h.slice(0, k)
                + ` &middot; <span class="nd-tag">${tag}</span>` + h.slice(k);
            }
          }
          return h;
        };
      }

      // Excluded pane: documents not drawn because all their images are
      // excluded (or with no record) are listed after the excluded ones
      if (typeof updateExcludedDocList === "function") {
        const origList = updateExcludedDocList;
        window.updateExcludedDocList = function () {
          origList();
          const list = document.getElementById("excluded-doc-list");
          if (!list) return;
          const imp = implicitNotDrawn();
          if (!imp.length) return;
          if (!excludedDocuments.size) list.innerHTML = "";
          let h = `<div class="nd-head">Not drawn (${imp.length}): not `
            + `excluded themselves</div>`;
          imp.sort((a, b) => docLabel(a).localeCompare(docLabel(b)))
            .forEach(a => {
              const r = reasonOf(a);
              const why = r.kind === "images"
                ? `All ${r.n} image(s) excluded${tierText(r.tiers)}.`
                : `No record of why (${r.k || 0} of ${r.n || 0} image(s) `
                  + `excluded).`;
              h += `<div class="item"><div class="doc-name">`
                + `${esc(docLabel(a))}</div><div class="nd-why">${why}</div>`
                + `<button onclick="ndOpen('${a}')">Bring it back…</button>`
                + `</div>`;
            });
          h += `<div style="padding:8px 4px"><button `
            + `onclick="ndCopyDetails(this.nextElementSibling)">Copy details`
            + `</button> <span class="nd-why"></span></div>`;
          list.insertAdjacentHTML("beforeend", h);
        };
      }
      if (typeof updateExcludedPanel === "function") {
        const origPanel = updateExcludedPanel;
        window.updateExcludedPanel = function () {
          const r = origPanel.apply(this, arguments);
          try {
            const imp = implicitNotDrawn().length;
            const d = document.getElementById("excluded-doc-count");
            if (d) d.textContent = excludedDocuments.size + imp;
            const t = document.getElementById("excluded-total-count");
            if (t) t.textContent = excludedImages.size
              + excludedDocuments.size + imp;
            // the Documents pane's "not drawn" marks follow along
            const dp = document.getElementById("docs-panel");
            if (dp && dp.classList.contains("open")
                && typeof covRender === "function") covRender();
          } catch (e) {}
          return r;
        };
      }
    })();
    </script>
"""


def inject(toolbar_html):
    """(css, toolbar_html with the message box, js)."""
    return CSS, toolbar_html + HTML, JS
