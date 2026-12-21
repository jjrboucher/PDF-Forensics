"""
Saved views and the view behind each report item (1.4.0, build 2026-12-09g;
filters stage 2).

Saved views (View → Save view… / Load view…)
  A view is the filters, the exclusions (images by MD5, documents by
  document MD5, and "Hide prior versions that add nothing") and the images
  added to the report, each with the view it was added under. It is saved
  as a readable JSON file through the browser's download, so it works from
  the local graph file. Loading replaces the current view; it applies to
  any graph:
    * a view saved from another graph says so;
    * filter values, documents and images not in this graph are reported,
      not dropped: filter values stay and match nothing; exclusions and
      report images not in this graph are carried, and saved again;
    * reports name the loaded file and its SHA-256.
  A view file holds case data (names, authors): keep it with the case.

The view behind each report item
  When an image is added to the report, the view in force is recorded:
  filters (with values), exclusions, and how many of the documents that
  contain the image were shown ("3 of the documents shown (7 in this
  graph)"). The report cover lists each distinct view as a numbered set;
  each item says which set it was added under.
"""

JS = r"""
    <script>
    const VIEW_FORMAT = "pdf-forensics-graph-view";
    const REPORT_CTX = {};
    window.REPORT_CTX = REPORT_CTX;
    window.LOADED_VIEW = null;
    const vwEsc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
      c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
              "'": "&#39;" })[c]);

    function vwDocMaps() {
      const idToMd5 = {}, md5ToId = {};
      ((typeof COVERAGE !== "undefined" && COVERAGE.graphed) || [])
        .forEach(e => {
          if (!e.md5) return;
          idToMd5[String(e.id)] = e.md5;
          if (!(e.md5 in md5ToId)) md5ToId[e.md5] = String(e.id);
        });
      return { idToMd5, md5ToId };
    }

    // documents of the graph as generated that contain the image
    function vwImageDocs(md5) {
      const id = "img_" + md5, docs = new Set();
      origEdgesOf(id).forEach(e => {
        const o = e.from === id ? e.to : e.from;
        if (typeof o !== "string") return;
        if (o.startsWith("doc_")) docs.add(o);
        else if (o.startsWith("page_")) {
          origEdgesOf(o).forEach(e2 => {
            const d = e2.from === o ? e2.to : e2.from;
            if (typeof d === "string" && d.startsWith("doc_")) docs.add(d);
          });
        }
      });
      return docs;
    }

    function viewSnapshot(md5) {
      const st = (typeof filtersGetState === "function")
        ? filtersGetState() : {};
      const exI = excludedImages.size, exD = excludedDocuments.size;
      const vh = !!window.VERSION_HIDE_ACTIVE;
      const docs = vwImageDocs(md5);
      let shown = 0;
      docs.forEach(d => { const n = nodes.get(d); if (n && !n.hidden) shown += 1; });
      return {
        key: JSON.stringify([st, exI, exD, vh]),
        filters: (typeof filterSummaryText === "function"
                  && filterSummaryText()) || "No filters (every document shown)",
        values: (typeof filterDetailText === "function")
          ? filterDetailText() : "",
        excluded_images: exI, excluded_documents: exD,
        prior_versions_hidden: vh,
        docs_shown: shown, docs_in_graph: docs.size,
        added_at: new Date().toISOString(),
        restored_from: null,
      };
    }

    // numbered sets, in the order the images were added
    function reportViewSets() {
      const sets = [], byKey = {}, byMd5 = {};
      Array.from(reportImages).forEach(md5 => {
        const c = REPORT_CTX[md5];
        if (!c) return;
        if (!(c.key in byKey)) { sets.push(c); byKey[c.key] = sets.length; }
        byMd5[md5] = byKey[c.key];
      });
      return { sets, byMd5 };
    }
    function vwSetText(c) {
      let t = c.filters + (c.values ? ` (${c.values})` : "")
        + `; excluded by the examiner: ${c.excluded_images} image(s), `
        + `${c.excluded_documents} document(s)`;
      if (c.prior_versions_hidden) {
        t += "; prior versions that add nothing hidden";
      }
      if (c.restored_from) t += `; recorded in the view loaded from ${c.restored_from}`;
      return t + ".";
    }
    window.reportViewSetsHtml = () => {
      const { sets } = reportViewSets();
      let h = "";
      if (sets.length) {
        h += `<br>Views in force when the images were added `
          + `(each image says which):`;
        sets.forEach((c, i) => {
          h += `<br>&nbsp;&nbsp;Set ${i + 1}: ${vwEsc(vwSetText(c))}`;
        });
      }
      const lv = window.LOADED_VIEW;
      if (lv) {
        h += `<br>View loaded from ${vwEsc(lv.name)} (SHA-256 `
          + `<span class="mono">${vwEsc(lv.sha256)}</span>), saved `
          + `${vwEsc(lv.saved_at || "?")} from the `
          + `${vwEsc(lv.source || "?")} graph.`;
        if (lv.notes.length) h += " " + lv.notes.map(vwEsc).join(" ");
      }
      return h;
    };
    window.reportItemViewHtml = md5 => {
      const c = REPORT_CTX[md5];
      if (!c) return "";
      const n = reportViewSets().byMd5[md5];
      return `<div class="detail-row"><strong>View when added:</strong> `
        + `Set ${n}${c.restored_from ? " (from the loaded view)" : ""}</div>`
        + `<div class="detail-row"><strong>Documents shown when added:</strong> `
        + `appears in ${c.docs_shown} of the documents shown `
        + `(${c.docs_in_graph} in this graph)</div>`;
    };

    // ---- saving -------------------------------------------------------
    function viewState() {
      const { idToMd5 } = vwDocMaps();
      const lv = window.LOADED_VIEW;
      const carried = (lv && lv.carried) || { images: [], documents: [],
                                              report: [], docs_filter: [] };
      const fs = filtersGetState();
      const docs = [];
      fs.docs.forEach(v => {
        if (v === null) return;
        if (String(v).startsWith("md5:")) {
          const c = carried.docs_filter.find(d => "md5:" + d.md5 === v);
          docs.push({ md5: v.slice(4), name: c ? c.name : null });
          return;
        }
        const m = DOC_META[v] || {};
        docs.push({ md5: idToMd5[String(v)] || null,
                    name: m.pdf_filename || null });
      });
      fs.docs = docs;
      const exDocs = Array.from(excludedDocuments).map(a => {
        const m = DOC_META[a] || {};
        return { md5: idToMd5[String(a)] || null, name: m.pdf_filename || null,
                 prior_version: m.is_version ? m.version_number : null };
      }).concat(carried.documents);
      const exImgs = Array.from(new Set(Array.from(excludedImages)
        .concat(carried.images)));
      const rep = Array.from(reportImages).map(md5 => {
        const c = Object.assign({}, REPORT_CTX[md5] || {});
        delete c.key;
        return { md5, view_when_added: c };
      }).concat(carried.report);
      return {
        format: VIEW_FORMAT, format_version: 1,
        saved_at: new Date().toISOString(),
        application: BRANDING.tool_label || "",
        graph: { scope: BRANDING.scope || "", scope_label:
                 BRANDING.scope_label || "", group_versions:
                 BRANDING.group_versions !== false,
                 list: BRANDING.selection_text || null,
                 database: DB_NAME, generated_at: BRANDING.generated_at || "",
                 group: BRANDING.group || null },
        filters: fs,
        excluded_images: exImgs,
        excluded_documents: exDocs,
        hide_prior_versions_adding_nothing: !!window.VERSION_HIDE_ACTIVE,
        report_images: rep,
      };
    }

    // The view file's name; also used by Share (build 2026-12-21h)
    function viewFileName(day) {
      day = day || new Date().toISOString().slice(0, 10);
      // a group graph's views name the group (build 2026-12-10e)
      const g = BRANDING.group;
      const grp = g && g.label ? (g.n != null ? `_group-${g.n}-of-${g.of}`
                                              : "_on-their-own") : "";
      return `${(BRANDING.scope || "graph")}${grp}_view_${day}.json`;
    }
    window.viewFileName = viewFileName;

    function saveView() {
      const st = viewState();
      const text = JSON.stringify(st, null, 2);
      const name = viewFileName(st.saved_at.slice(0, 10));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([text],
                                            { type: "application/json" }));
      a.download = name;
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      if (typeof graphToast === "function") {
        graphToast(`View saved (${st.excluded_images.length} excluded `
          + `image(s), ${st.excluded_documents.length} excluded document(s), `
          + `${st.report_images.length} report image(s)). It holds case data: `
          + `keep it with the case material.`);
      }
    }

    // ---- loading ------------------------------------------------------
    async function vwSha256(buf) {
      try {
        const h = await crypto.subtle.digest("SHA-256", buf);
        return Array.from(new Uint8Array(h)).map(
          b => b.toString(16).padStart(2, "0")).join("");
      } catch (e) {
        return "not available in this browser";
      }
    }

    function vwNotice(title, lines) {
      let box = document.getElementById("view-notice");
      if (!box) {
        box = document.createElement("div");
        box.id = "view-notice";
        document.body.appendChild(box);
      }
      box.replaceChildren();
      const close = document.createElement("button");
      close.textContent = "×";
      close.title = "Close";
      close.addEventListener("click", () => { box.style.display = "none"; });
      const h = document.createElement("div");
      h.className = "t";
      h.textContent = title;
      box.append(close, h);
      lines.forEach(l => {
        const d = document.createElement("div");
        d.textContent = l;
        box.appendChild(d);
      });
      box.style.display = "block";
    }

    function applyView(v, name, sha256) {
      const notes = [];
      const { md5ToId } = vwDocMaps();
      const carried = { images: [], documents: [], report: [],
                        docs_filter: [] };
      // where it came from
      const g = v.graph || {};
      const here = BRANDING.scope_label || BRANDING.scope || "this";
      const there = g.scope_label || g.scope || "an unknown";
      if (g.scope !== BRANDING.scope) {
        notes.push(`Saved from the ${there} graph; applied to the ${here} `
                   + `graph.`);
      }
      if ((g.group_versions !== false) !== (BRANDING.group_versions !== false)) {
        notes.push(g.group_versions !== false
          ? "Saved with prior versions grouped; this graph shows each "
            + "version separately."
          : "Saved with each version separate; this graph groups prior "
            + "versions.");
      }
      if (g.database && g.database !== DB_NAME) {
        notes.push(`Saved from a graph of another database (${g.database}).`);
      }
      if ((g.list || null) !== (BRANDING.selection_text || null)) {
        notes.push("Saved from a graph of a different set of documents "
                   + "(list or whole case).");
      }
      const gdesc = x => x && x.label ? (x.n != null
        ? `group ${x.n} of ${x.of}` : "the graph of documents on their own")
        : "a single (ungrouped) graph";
      if (gdesc(g.group) !== gdesc(BRANDING.group)) {
        notes.push(`Saved from ${gdesc(g.group)}; applied to `
                   + `${gdesc(BRANDING.group)}.`);
      }
      // start from nothing
      clearAllExclusions();
      filtersClear();
      reportImages.clear();
      Object.keys(REPORT_CTX).forEach(k => delete REPORT_CTX[k]);
      // exclusions
      const docIds = [];
      (v.excluded_documents || []).forEach(d => {
        const aid = d && d.md5 ? md5ToId[d.md5] : null;
        if (aid && nodes.get("doc_" + aid)) docIds.push("doc_" + aid);
        else carried.documents.push(d);
      });
      const imgs = [];
      (v.excluded_images || []).forEach(m => {
        if (IMAGE_META[m]) imgs.push(m); else carried.images.push(m);
      });
      batchDataSets(() => {
        if (docIds.length) excludeDocumentsBatch(docIds);
        if (imgs.length) excludeImagesBatch(imgs);
      });
      if (v.hide_prior_versions_adding_nothing
          && typeof hidePriorVersionsAddingNothing === "function") {
        hidePriorVersionsAddingNothing();
      }
      if (carried.documents.length) {
        notes.push(`${carried.documents.length} of `
          + `${(v.excluded_documents || []).length} excluded document(s) are `
          + `not in this graph (kept in the view and saved again).`);
      }
      if (carried.images.length) {
        notes.push(`${carried.images.length} of `
          + `${(v.excluded_images || []).length} excluded image(s) are not in `
          + `this graph (kept in the view and saved again).`);
      }
      // filters
      const f = Object.assign({}, v.filters || {});
      const missingNames = {};
      f.docs = (f.docs || []).map(d => {
        const aid = d && d.md5 ? md5ToId[d.md5] : null;
        if (aid) return fltFamily(aid);
        const key = "md5:" + (d && d.md5 || "unknown");
        missingNames[key] = d && d.name || key.slice(4);
        carried.docs_filter.push(d);
        return key;
      });
      filtersSetState(f, missingNames);
      const missF = filtersMissingValues();
      Object.keys(missF).forEach(k => {
        const [n, of] = missF[k];
        const kn = (typeof FLT_NAMES !== "undefined" && FLT_NAMES[k]) || k;
        notes.push(`${n} of the ${of} ${kn} value(s) in this view don't `
          + `appear in this graph; they stay in the filter and match nothing.`);
      });
      if (carried.docs_filter.length) {
        notes.push(`${carried.docs_filter.length} of the documents chosen in `
          + `the Documents filter are not in this graph; they stay in the `
          + `filter and match nothing.`);
      }
      // report
      let restored = 0;
      (v.report_images || []).forEach(r => {
        if (!r || !r.md5) return;
        if (!IMAGE_META[r.md5]) { carried.report.push(r); return; }
        reportImages.add(r.md5);
        const c = Object.assign({}, r.view_when_added || {});
        if (!c.filters) Object.assign(c, viewSnapshot(r.md5));
        c.restored_from = name;
        c.key = "loaded:" + JSON.stringify([c.filters, c.values,
          c.excluded_images, c.excluded_documents, c.prior_versions_hidden]);
        REPORT_CTX[r.md5] = c;
        restored += 1;
      });
      if (carried.report.length) {
        notes.push(`${carried.report.length} of `
          + `${(v.report_images || []).length} report image(s) are not in this `
          + `graph (kept in the view and saved again).`);
      }
      document.getElementById("report-count").textContent = reportImages.size;
      updateExcludedPanel();
      if (typeof renderReportPanel === "function") renderReportPanel();
      window.LOADED_VIEW = { name, sha256, saved_at: v.saved_at || "",
                             source: there, notes, carried };
      vwNotice(`View loaded: ${name}`, [
        `Saved ${v.saved_at || "(time not recorded)"} from the ${there} graph.`,
        `${docIds.length} document(s) and ${imgs.length} image(s) excluded; `
          + `${restored} image(s) in the report; filters `
          + `${(typeof filterSummaryText === "function" && filterSummaryText())
               ? "applied" : "none"}.`,
      ].concat(notes.length ? notes : ["Everything in the view is in this "
                                       + "graph."]));
      return notes;
    }
    window.applyView = applyView;

    function loadViewFile(file) {
      const r = new FileReader();
      r.onload = async () => {
        const buf = r.result;
        let v;
        try {
          v = JSON.parse(new TextDecoder("utf-8").decode(buf));
        } catch (e) { v = null; }
        if (!v || v.format !== VIEW_FORMAT) {
          vwNotice("Not a saved view", [`${file.name} is not a view saved `
            + `from a graph of this application; nothing was changed.`]);
          return;
        }
        const busy = excludedImages.size || excludedDocuments.size
          || reportImages.size
          || (typeof filterSummaryText === "function" && filterSummaryText());
        if (busy && !window.confirm("Loading a view replaces the current "
            + "filters, exclusions and report selection. Save the current "
            + "view first if you need it.\n\nLoad the view?")) return;
        applyView(v, file.name, await vwSha256(buf));
      };
      r.readAsArrayBuffer(file);
    }

    (function setupViews() {
      const tr = window.toggleReport;
      const save = document.getElementById("save-view-btn");
      if (typeof tr !== "function" || !save) {
        setTimeout(setupViews, 100);
        return;
      }
      // record the view each image is added under
      window.toggleReport = function (md5) {
        const adding = !reportImages.has(md5);
        tr(md5);
        if (adding && reportImages.has(md5)) REPORT_CTX[md5] = viewSnapshot(md5);
        else if (!reportImages.has(md5)) delete REPORT_CTX[md5];
      };
      save.addEventListener("click", () => {
        document.getElementById("view-dropdown").classList.remove("open");
        saveView();
      });
      const input = document.createElement("input");
      input.type = "file";
      input.accept = ".json,application/json";
      input.style.display = "none";
      input.id = "load-view-input";
      document.body.appendChild(input);
      input.addEventListener("change", () => {
        if (input.files && input.files[0]) loadViewFile(input.files[0]);
        input.value = "";
      });
      document.getElementById("load-view-btn").addEventListener("click", () => {
        document.getElementById("view-dropdown").classList.remove("open");
        input.click();
      });
    })();
    </script>
"""

CSS = """
    <style>
      #view-notice {
        position: fixed; top: 60px; left: 50%; transform: translateX(-50%);
        z-index: 1200; max-width: 640px; display: none;
        background: #252525; border: 1px solid #F2A93B; border-radius: 4px;
        color: #E8E8E8; font: 12px "Segoe UI", sans-serif;
        padding: 10px 34px 10px 14px; box-shadow: 0 4px 14px rgba(0,0,0,.5);
      }
      #view-notice .t { font-weight: 600; margin-bottom: 4px;
                        color: #F7C873; word-break: break-all; }
      #view-notice div { margin: 2px 0; }
      #view-notice button { position: absolute; top: 4px; right: 8px;
        background: none; border: none; color: #A8A8A8; font-size: 18px;
        cursor: pointer; }
      #view-notice button:hover { color: #ED1C24; }
    </style>
"""
