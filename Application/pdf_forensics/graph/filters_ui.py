"""
The graph's Filters pane (1.4.0, build 2026-12-09e, stage 1).

Filters work inside the browser, without regenerating the graph, on facts
embedded per document (graph/filters.py):

  Date        creation or modification date, a range in UTC to the minute
              (both ends inclusive); dates without a time zone and
              date-only values are left out unless "compared as if UTC" is
              ticked (date-only values match only ranges of whole days);
              documents with no date, and with an unreadable or incomplete
              date, each have their own option
  Author, Producer, Creator   values from Info or XMP (either matches);
              "(blank)" = absent or empty in both
  Documents   documents by name (path on hover), each with its versions

Logic: OR within a field, AND across fields. Counts beside values reflect
the other filters. A document is shown if it matches and is not excluded;
with versions grouped, a document and its versions show if any of them
matches. An image shows while any of its documents shows. Filters and
exclusions combine; "Remove all filters" clears filters only. The view
always opens unfiltered. An amber line at the bottom left summarises the
active filters and opens the pane; reports state the filters in force.

Plain strings (not f-strings): the facts JSON replaces __FACETS__.
"""
import json

CSS = """
    <style>
      #filters-panel {
        position: fixed; top: 48px; bottom: 0; width: 380px;
        background: #252525; border-left: 1px solid #3D3D3D;
        color: #F0F0F0; font-family: "Segoe UI", sans-serif; font-size: 12px;
        z-index: 1000; display: none; flex-direction: column;
      }
      #filters-panel.open { display: flex; }
      #filters-panel .panel-header {
        padding: 14px 16px; border-bottom: 1px solid #3D3D3D;
        display: flex; align-items: center; justify-content: space-between;
      }
      #filters-panel .panel-header h3 {
        margin: 0; font-size: 14px; text-transform: uppercase;
        letter-spacing: 0.5px;
      }
      #filters-panel .close-btn {
        background: none; border: none; color: #A8A8A8;
        font-size: 20px; cursor: pointer; padding: 0;
      }
      #filters-panel .close-btn:hover { color: #ED1C24; }
      #flt-top { padding: 8px 12px; border-bottom: 1px solid #3D3D3D;
                 display: flex; gap: 8px; align-items: center; }
      #flt-summary { flex: 1; color: #A8A8A8; font-size: 11px; }
      #flt-clear { background: #363636; color: #F0F0F0;
                   border: 1px solid #3D3D3D; padding: 5px 10px;
                   cursor: pointer; font-size: 11px; }
      #flt-clear:hover { border-color: #ED1C24; }
      #flt-body { flex: 1; overflow-y: auto; padding: 4px 12px 12px; }
      .flt-sec { border-bottom: 1px solid #333; padding: 10px 0; }
      .flt-sec h4 { margin: 0 0 6px; font-size: 12px; text-transform: uppercase;
                    letter-spacing: 0.4px; color: #F0F0F0;
                    display: flex; justify-content: space-between; }
      .flt-sec h4 .on { color: #F2A93B; text-transform: none; }
      .flt-row { display: flex; gap: 6px; align-items: center; margin: 4px 0; }
      .flt-row label.l { width: 38px; color: #A8A8A8; }
      #filters-panel input, #filters-panel select {
        background: #1B1B1B; color: #F0F0F0; border: 1px solid #3D3D3D;
        font-size: 12px; padding: 3px 5px; color-scheme: dark;
      }
      #filters-panel .opt { display: block; margin: 3px 0; color: #C8C8C8;
                            cursor: pointer; }
      #filters-panel .opt .n { color: #7A7A7A; }
      .flt-search { width: 100%; box-sizing: border-box; margin-bottom: 6px; }
      .flt-values { max-height: 190px; overflow-y: auto;
                    scrollbar-gutter: stable; padding-right: 8px; }
      .flt-values .v { display: flex; gap: 6px; align-items: flex-start;
                       padding: 2px 0; cursor: pointer; }
      .flt-values .v span.t { flex: 1; word-break: break-word; }
      .flt-values .v span.n { color: #7A7A7A; }
      .flt-values .v.zero span.t { color: #6A6A6A; }
      #filters-panel mark.sm { background: #F2C94C; color: #000;
                               padding: 0 1px; border-radius: 2px; }
      #filters-panel .inpath { font-size: 10px; color: #000;
                               background: #8FB8E8; padding: 0 4px;
                               border-radius: 6px; white-space: nowrap; }
      .flt-values .note { color: #7A7A7A; font-size: 11px; padding: 4px 0; }
      #flt-dates { margin-top: 6px; }
      #flt-dates .d { font-size: 11px; color: #A8A8A8; padding: 2px 0; }
      #flt-dates .d b { color: #F0F0F0; font-weight: 600; }
      .rail-btn.amber { border-color: #F2A93B; }
      .rail-btn.amber .count { background: #F2A93B; color: #000; }
      #filter-indicator {
        position: fixed; left: 10px; bottom: 36px; z-index: 901;
        background: rgba(60,42,10,0.95); border: 1px solid #F2A93B;
        color: #F7C873; font: 11px "Segoe UI", sans-serif;
        padding: 5px 10px; border-radius: 3px; cursor: pointer;
        max-width: 60vw; display: none;
      }
    </style>
"""

BUTTON = ('<button id="filters-btn" class="rail-btn" data-pane="filters-panel"'
          ' title="Show only documents that match: dates, author, producer, '
          'creator, documents">Filters <span class="count" id="filters-count">'
          '0</span></button>\n      ')

PANEL = """
    <div id="filter-indicator" title="Click to open the Filters pane"></div>
    <div id="filters-panel">
      <div class="panel-header">
        <h3>Filters</h3>
        <button class="close-btn" id="filters-close">&times;</button>
      </div>
      <div id="flt-top">
        <div id="flt-summary"></div>
        <button id="flt-clear" title="Clears filters only, not exclusions">Remove all filters</button>
      </div>
      <div id="flt-body">
        <div class="flt-sec">
          <h4>Date (UTC) <span class="on" id="flt-date-on"></span></h4>
          <div class="flt-row">
            <select id="flt-datefield" title="Info and XMP can disagree; that disagreement is already a finding (metadata mismatch). A document matches if either of its values does.">
              <option value="created">Creation date</option>
              <option value="modified">Modification date</option>
            </select>
          </div>
          <div class="flt-row"><label class="l">From</label>
            <input type="date" id="flt-from-d"><input type="time" id="flt-from-t">
            <span>UTC</span></div>
          <div class="flt-row"><label class="l">To</label>
            <input type="date" id="flt-to-d"><input type="time" id="flt-to-t">
            <span>UTC</span></div>
          <label class="opt" title="Dates with a time but no time zone (the PDF specification treats the zone as unknown), and dates with no time at all (some XMP dates). Date-only values can match a range of whole days, not a time of day.">
            <input type="checkbox" id="flt-notz"> Include documents whose date
            has no time zone (compared as if UTC) <span class="n" id="flt-n-notz"></span></label>
          <label class="opt"><input type="checkbox" id="flt-nodate"> Include
            documents with no date <span class="n" id="flt-n-nodate"></span></label>
          <label class="opt" title="Malformed dates or offsets (e.g. +24'00, 30 February) and incomplete dates (a year or a month only). They are never guessed at.">
            <input type="checkbox" id="flt-unreadable"> Include documents whose
            date is unreadable or incomplete <span class="n" id="flt-n-unreadable"></span></label>
          <div id="flt-dates"></div>
        </div>
        <div class="flt-sec" data-field="author"><h4>Author <span class="on"></span></h4>
          <input class="flt-search" type="search" placeholder="Search authors">
          <div class="flt-values"></div></div>
        <div class="flt-sec" data-field="producer"><h4>Producer <span class="on"></span></h4>
          <input class="flt-search" type="search" placeholder="Search producers">
          <div class="flt-values"></div></div>
        <div class="flt-sec" data-field="creator"><h4>Creator <span class="on"></span></h4>
          <input class="flt-search" type="search" placeholder="Search creators">
          <div class="flt-values"></div></div>
        <div class="flt-sec" data-field="pdfver" title="The version in effect: the Catalog /Version where it is later than the header's version, otherwise the header's (ISO 32000). Each declaration (header, Catalog, XMP pdf:PDFVersion) is shown in the document's tooltip; a disagreement or an impossible version is reported in Version Anachronism."><h4>PDF version <span class="on"></span></h4>
          <input class="flt-search" type="search" placeholder="Search versions">
          <div class="flt-values"></div></div>
        <div class="flt-sec" data-field="docs"><h4>Documents <span class="on"></span></h4>
          <input class="flt-search" type="search" placeholder="Search documents or paths">
          <div class="flt-values"></div></div>
      </div>
    </div>
"""

JS = r"""
    <script>
    const DOC_FACETS = __FACETS__;
    const FLT_BLANK = "\u0000(blank)";
    const FLT_FIELDS = ["author", "producer", "creator", "pdfver", "docs"];
    const FLT_NAMES = { author: "author", producer: "producer",
                        creator: "creator", pdfver: "PDF version",
                        docs: "document" };
    const FLT_SHOW = 200;
    const FILTER = {
      dateField: "created", from: "", to: "",
      noTz: false, noDate: false, unreadable: false,
      sel: { author: new Set(), producer: new Set(), creator: new Set(),
             pdfver: new Set(), docs: new Set() },
      search: { author: "", producer: "", creator: "", pdfver: "",
                docs: "" },
    };
    const FLT_GROUPED = !(typeof BRANDING !== "undefined"
                          && BRANDING.group_versions === false);
    const fltEsc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
      c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
              "'": "&#39;" })[c]);

    // Search matches marked (build 2026-12-09g)
    function fltMark(s, q) {
      s = String(s == null ? "" : s);
      if (!q) return fltEsc(s);
      const lo = s.toLowerCase();
      let out = "", i = 0, j;
      while ((j = lo.indexOf(q, i)) >= 0) {
        out += fltEsc(s.slice(i, j)) + '<mark class="sm">'
          + fltEsc(s.slice(j, j + q.length)) + "</mark>";
        i = j + q.length;
      }
      return out + fltEsc(s.slice(i));
    }

    function fltFamily(aid) {
      const m = DOC_META[aid];
      return String(m && m.family != null ? m.family : aid);
    }
    function fltPath(aid) {
      const g = (typeof COVERAGE !== "undefined" && COVERAGE.graphed) || [];
      const e = g.find(x => String(x.id) === String(aid));
      return e ? e.path : "";
    }
    // documents present in the graph (not excluded)
    function fltPresent() {
      return Object.keys(DOC_META).filter(a => nodes.get("doc_" + a));
    }
    function fltValues(aid, field) {
      if (field === "docs") return [fltFamily(aid)];
      const f = DOC_FACETS[aid] || {};
      const v = (f[field] || []).filter(x => x);
      return v.length ? v : [FLT_BLANK];
    }
    function fltRangeOn() { return !!(FILTER.from || FILTER.to); }
    function fltWholeDays() {
      const okF = !FILTER.from || FILTER.from.endsWith("T00:00");
      const okT = !FILTER.to || FILTER.to.endsWith("T23:59");
      return okF && okT;
    }
    function fltInRange(v) {
      if (FILTER.from && v < FILTER.from + ":00") return false;
      if (FILTER.to && v > FILTER.to + ":59") return false;
      return true;
    }
    function fltDayIn(day) {
      if (!fltWholeDays()) return false;
      if (FILTER.from && day < FILTER.from.slice(0, 10)) return false;
      if (FILTER.to && day > FILTER.to.slice(0, 10)) return false;
      return true;
    }
    // the date values of a document that match, or [] (null: no filter)
    function fltDateHits(aid) {
      if (!fltRangeOn()) return null;
      const vals = ((DOC_FACETS[aid] || {})[FILTER.dateField]) || [];
      if (!vals.length) return FILTER.noDate ? [{ kind: "none" }] : [];
      return vals.filter(d =>
        (d.kind === "utc" && fltInRange(d.v))
        || (d.kind === "no_tz" && FILTER.noTz && fltInRange(d.v))
        || (d.kind === "date_only" && FILTER.noTz && fltDayIn(d.v))
        || (d.kind === "unreadable" && FILTER.unreadable));
    }
    function fltDocMatches(aid, except) {
      for (const f of FLT_FIELDS) {
        if (f === except || !FILTER.sel[f].size) continue;
        if (!fltValues(aid, f).some(v => FILTER.sel[f].has(v))) return false;
      }
      if (except !== "date") {
        const hits = fltDateHits(aid);
        if (hits !== null && !hits.length) return false;
      }
      return true;
    }
    function fltActive() {
      return fltRangeOn() || FLT_FIELDS.some(f => FILTER.sel[f].size);
    }

    // which present documents are shown
    function fltShownDocs() {
      const present = fltPresent();
      if (!fltActive()) return new Set(present);
      const match = new Set(present.filter(a => fltDocMatches(a)));
      if (!FLT_GROUPED) return match;
      const fams = new Set(Array.from(match).map(fltFamily));
      return new Set(present.filter(a => fams.has(fltFamily(a))));
    }

    function fltApply() {
      const present = fltPresent();
      const shown = fltShownDocs();
      const hidden = id => {
        if (id.startsWith("doc_")) return !shown.has(id.slice(4));
        const docsOf = new Set();
        origEdgesOf(id).forEach(e => {
          const o = e.from === id ? e.to : e.from;
          if (typeof o !== "string") return;
          if (o.startsWith("doc_")) docsOf.add(o);
          else if (o.startsWith("page_") && id.startsWith("img_")) {
            origEdgesOf(o).forEach(e2 => {
              const d = e2.from === o ? e2.to : e2.from;
              if (typeof d === "string" && d.startsWith("doc_")) docsOf.add(d);
            });
          }
        });
        for (const d of docsOf) {
          if (nodes.get(d) && shown.has(d.slice(4))) return false;
        }
        return true;
      };
      const ups = [];
      nodes.get().forEach(n => {
        const id = String(n.id);
        const h = fltActive() ? hidden(id) : false;
        if (!!n.hidden !== h) ups.push({ id: n.id, hidden: h });
      });
      if (ups.length) nodes.update(ups);
      window.FILTER_SHOWN = { shown: shown.size, of: present.length };
      fltIndicator();
      if (typeof updateGraphCounter === "function") updateGraphCounter();
    }
    // after exclusions change the graph, filters apply to what is left
    window.filtersReapply = () => { if (fltActive()) fltApply(); else {
      window.FILTER_SHOWN = null; fltIndicator(); } };

    function filterSummaryText() {
      if (!fltActive()) return "";
      const parts = [];
      FLT_FIELDS.forEach(f => {
        const n = FILTER.sel[f].size;
        if (n) parts.push(`${n} ${FLT_NAMES[f]}${n === 1 ? "" : "s"}`);
      });
      if (fltRangeOn()) {
        const fmt = s => s ? s.replace("T", " ") : "…";
        let d = `${fmt(FILTER.from)} to ${fmt(FILTER.to)} UTC (`
          + (FILTER.dateField === "created" ? "creation" : "modification")
          + " date";
        const opts = [];
        if (FILTER.noTz) opts.push("no-time-zone dates as if UTC");
        if (FILTER.noDate) opts.push("no date included");
        if (FILTER.unreadable) opts.push("unreadable dates included");
        d += (opts.length ? "; " + opts.join(", ") : "") + ")";
        parts.push(d);
      }
      const s = window.FILTER_SHOWN;
      return "Filtered: " + parts.join(", ")
        + (s ? ` · ${s.shown} of ${s.of} documents shown` : "");
    }
    // the values chosen, for reports
    function filterDetailText() {
      if (!fltActive()) return "";
      const out = [];
      FLT_FIELDS.forEach(f => {
        if (!FILTER.sel[f].size) return;
        const vals = Array.from(FILTER.sel[f]).map(v => v === FLT_BLANK
          ? "(blank)" : f === "docs" ? fltDocLabel(v) : v);
        out.push(`${FLT_NAMES[f]}: ${vals.join("; ")}`);
      });
      return out.join(". ");
    }
    window.filterSummaryText = filterSummaryText;
    window.filterDetailText = filterDetailText;

    function fltIndicator() {
      const el = document.getElementById("filter-indicator");
      const btn = document.getElementById("filters-btn");
      const on = fltActive();
      el.style.display = on ? "block" : "none";
      el.textContent = on ? filterSummaryText() : "";
      btn.classList.toggle("amber", on);
      let n = FLT_FIELDS.reduce((a, f) => a + FILTER.sel[f].size, 0)
        + (fltRangeOn() ? 1 : 0);
      document.getElementById("filters-count").textContent = n;
      document.getElementById("flt-summary").textContent = on
        ? (window.FILTER_SHOWN ? `${window.FILTER_SHOWN.shown} of `
           + `${window.FILTER_SHOWN.of} documents shown` : "")
        : "No filters: every document is shown.";
    }

    // documents chosen in a loaded view that are not in this graph
    // (build 2026-12-09g): kept, matching nothing, and labelled
    const FLT_MISSING = {};
    function fltDocLabel(fam) {
      if (String(fam).startsWith("md5:")) {
        return `${FLT_MISSING[fam] || fam.slice(4)} (not in this graph)`;
      }
      const m = DOC_META[fam];
      const name = m ? m.pdf_filename : ("document " + fam);
      const n = Object.keys(DOC_META).filter(a => fltFamily(a) === fam)
        .length;
      return n > 1 ? `${name} (with ${n - 1} prior version${n > 2 ? "s" : ""})`
                   : name;
    }

    function fltRenderField(sec) {
      const f = sec.getAttribute("data-field");
      const box = sec.querySelector(".flt-values");
      const q = FILTER.search[f].trim().toLowerCase();
      const counts = new Map();
      const base = fltPresent().filter(a => fltDocMatches(a, f));
      base.forEach(a => {
        new Set(fltValues(a, f)).forEach(v =>
          counts.set(v, (counts.get(v) || 0) + 1));
      });
      FILTER.sel[f].forEach(v => { if (!counts.has(v)) counts.set(v, 0); });
      let rows = Array.from(counts.entries()).map(([v, n]) => {
        const label = v === FLT_BLANK ? "(blank)"
          : f === "docs" ? fltDocLabel(v) : v;
        const tip = v === FLT_BLANK
          ? (f === "pdfver" ? "No version recorded in the header or the "
             + "Catalog" : "No value in either the Info dictionary or XMP "
             + "(absent or empty)")
          : f === "docs" ? fltPath(v)
          : f === "pdfver" ? `PDF ${v} in effect` : v;
        return { v, n, label, tip };
      });
      if (q) rows = rows.filter(r => r.label.toLowerCase().includes(q)
                                     || (r.tip || "").toLowerCase().includes(q));
      rows.sort((a, b) => (FILTER.sel[f].has(b.v) - FILTER.sel[f].has(a.v))
        || (b.n - a.n) || a.label.localeCompare(b.label));
      let html = rows.slice(0, FLT_SHOW).map((r, i) =>
        `<label class="v${r.n ? "" : " zero"}" title="${fltEsc(r.tip)}">`
        + `<input type="checkbox" data-i="${i}"`
        + `${FILTER.sel[f].has(r.v) ? " checked" : ""}>`
        + `<span class="t">${fltMark(r.label, q)}${q
            && !r.label.toLowerCase().includes(q)
            && (r.tip || "").toLowerCase().includes(q)
            ? ' <span class="inpath">matched in path</span>' : ""}</span>`
        + `<span class="n">${r.n}</span></label>`).join("");
      if (!rows.length) html = `<div class="note">${q ? "No match."
                                                       : "No values."}</div>`;
      else if (rows.length > FLT_SHOW) {
        html += `<div class="note">Showing ${FLT_SHOW} of ${rows.length}: `
          + `search to narrow the list.</div>`;
      }
      box.innerHTML = html;
      const shownRows = rows.slice(0, FLT_SHOW);
      box.querySelectorAll("input[type=checkbox]").forEach(cb => {
        cb.addEventListener("change", () => {
          const r = shownRows[+cb.getAttribute("data-i")];
          if (cb.checked) FILTER.sel[f].add(r.v); else FILTER.sel[f].delete(r.v);
          fltRefresh();
        });
      });
      const n = FILTER.sel[f].size;
      sec.querySelector("h4 .on").textContent = n ? `${n} selected` : "";
    }

    function fltRenderDates() {
      const base = fltPresent().filter(a => fltDocMatches(a, "date"));
      let notz = 0, nodate = 0, bad = 0;
      base.forEach(a => {
        const vals = ((DOC_FACETS[a] || {})[FILTER.dateField]) || [];
        if (!vals.length) nodate += 1;
        if (vals.some(d => d.kind === "no_tz" || d.kind === "date_only")) notz += 1;
        if (vals.some(d => d.kind === "unreadable")) bad += 1;
      });
      document.getElementById("flt-n-notz").textContent = `(${notz})`;
      document.getElementById("flt-n-nodate").textContent = `(${nodate})`;
      document.getElementById("flt-n-unreadable").textContent = `(${bad})`;
      document.getElementById("flt-date-on").textContent =
        fltRangeOn() ? "range set" : "";
      // matching documents with their dates: UTC and as recorded
      const box = document.getElementById("flt-dates");
      if (!fltRangeOn()) { box.innerHTML = ""; return; }
      const rows = [];
      fltPresent().filter(a => fltDocMatches(a)).forEach(a => {
        (fltDateHits(a) || []).forEach(d => rows.push([a, d]));
      });
      const kindTxt = d => d.kind === "utc" ? `<b>${d.v.replace("T", " ")} UTC</b>`
        : d.kind === "no_tz" ? `<b>${d.v.replace("T", " ")}</b> (no time zone)`
        : d.kind === "date_only" ? `<b>${d.v}</b> (date only)`
        : d.kind === "none" ? "<b>no date</b>"
        : `<b>unreadable</b> (${fltEsc(d.why || "")})`;
      box.innerHTML = `<div class="d">Matching dates (${rows.length}):</div>`
        + rows.slice(0, FLT_SHOW).map(([a, d]) => {
          const m = DOC_META[a] || {};
          const name = (m.pdf_filename || a)
            + (m.is_version ? ` (prior v${m.version_number})` : "");
          const rec = d.rec ? ` — recorded ${fltEsc(d.rec)} (${d.src})` : "";
          return `<div class="d" title="${fltEsc(fltPath(a))}">${fltEsc(name)}: `
            + `${kindTxt(d)}${rec}</div>`;
        }).join("")
        + (rows.length > FLT_SHOW ? `<div class="d">… and `
           + `${rows.length - FLT_SHOW} more</div>` : "");
    }

    function fltReadDates() {
      const v = id => document.getElementById(id).value;
      FILTER.dateField = v("flt-datefield");
      FILTER.from = v("flt-from-d") ? `${v("flt-from-d")}T${v("flt-from-t") || "00:00"}` : "";
      FILTER.to = v("flt-to-d") ? `${v("flt-to-d")}T${v("flt-to-t") || "23:59"}` : "";
      FILTER.noTz = document.getElementById("flt-notz").checked;
      FILTER.noDate = document.getElementById("flt-nodate").checked;
      FILTER.unreadable = document.getElementById("flt-unreadable").checked;
    }

    function fltRefresh() {
      fltApply();
      if (document.getElementById("filters-panel").classList.contains("open")) {
        document.querySelectorAll("#filters-panel .flt-sec[data-field]")
          .forEach(fltRenderField);
        fltRenderDates();
      }
    }

    function fltClear() {
      FLT_FIELDS.forEach(f => { FILTER.sel[f].clear(); FILTER.search[f] = ""; });
      ["flt-from-d", "flt-from-t", "flt-to-d", "flt-to-t"].forEach(
        id => { document.getElementById(id).value = ""; });
      ["flt-notz", "flt-nodate", "flt-unreadable"].forEach(
        id => { document.getElementById(id).checked = false; });
      document.querySelectorAll("#filters-panel .flt-search").forEach(
        s => { s.value = ""; });
      fltReadDates();
      fltRefresh();
    }
    window.filtersClear = fltClear;

    // The filter state, for saved views (build 2026-12-09g). Blank values
    // are null in the file.
    window.filtersGetState = () => {
      const vals = f => Array.from(FILTER.sel[f]).map(
        v => v === FLT_BLANK ? null : v);
      return { date_field: FILTER.dateField, from: FILTER.from || null,
               to: FILTER.to || null, no_time_zone_as_utc: FILTER.noTz,
               include_no_date: FILTER.noDate,
               include_unreadable: FILTER.unreadable,
               author: vals("author"), producer: vals("producer"),
               creator: vals("creator"), pdfver: vals("pdfver"),
               docs: vals("docs") };
    };
    window.filtersSetState = (st, missingNames) => {
      fltClear();
      st = st || {};
      Object.assign(FLT_MISSING, missingNames || {});
      const set = (id, v) => { document.getElementById(id).value = v || ""; };
      set("flt-datefield", st.date_field === "modified" ? "modified"
                                                       : "created");
      const parts = s => (s && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(s))
        ? s.split("T") : ["", ""];
      const [fd, ft] = parts(st.from), [td, tt] = parts(st.to);
      set("flt-from-d", fd); set("flt-from-t", ft);
      set("flt-to-d", td); set("flt-to-t", tt);
      document.getElementById("flt-notz").checked = !!st.no_time_zone_as_utc;
      document.getElementById("flt-nodate").checked = !!st.include_no_date;
      document.getElementById("flt-unreadable").checked =
        !!st.include_unreadable;
      fltReadDates();
      FLT_FIELDS.forEach(f => (st[f] || []).forEach(
        v => FILTER.sel[f].add(v === null ? FLT_BLANK : String(v))));
      fltRefresh();
    };
    // values chosen that no document in this graph has
    window.filtersMissingValues = () => {
      const out = {};
      ["author", "producer", "creator", "pdfver"].forEach(f => {
        const have = new Set();
        Object.keys(DOC_META).forEach(a => fltValues(a, f).forEach(
          v => have.add(v)));
        const miss = Array.from(FILTER.sel[f]).filter(v => !have.has(v));
        if (miss.length) out[f] = [miss.length, FILTER.sel[f].size];
      });
      return out;
    };

    (function () {
      if (typeof nodes === "undefined" || !nodes.get) return;
      document.getElementById("filters-btn").addEventListener("click", () => {
        const p = document.getElementById("filters-panel");
        p.classList.toggle("open");
        if (p.classList.contains("open")) fltRefresh();
      });
      document.getElementById("filters-close").addEventListener("click", () => {
        document.getElementById("filters-panel").classList.remove("open");
        if (typeof layoutMarkActive === "function") setTimeout(layoutMarkActive, 0);
      });
      document.getElementById("filter-indicator").addEventListener("click", () => {
        const p = document.getElementById("filters-panel");
        if (!p.classList.contains("open")) document.getElementById("filters-btn").click();
      });
      document.getElementById("flt-clear").addEventListener("click", fltClear);
      ["flt-datefield", "flt-from-d", "flt-from-t", "flt-to-d", "flt-to-t",
       "flt-notz", "flt-nodate", "flt-unreadable"].forEach(id =>
        document.getElementById(id).addEventListener("change", () => {
          fltReadDates(); fltRefresh(); }));
      document.querySelectorAll("#filters-panel .flt-sec[data-field]").forEach(sec => {
        const f = sec.getAttribute("data-field");
        sec.querySelector(".flt-search").addEventListener("input", e => {
          FILTER.search[f] = e.target.value || "";
          fltRenderField(sec);
        });
      });
      fltIndicator();
    })();
    </script>
"""


def inject(toolbar_html, facets):
    """Returns (css, toolbar_html, script): the Filters tab (before
    Excluded on the tab strip), the pane and the indicator."""
    data = json.dumps({str(k): v for k, v in (facets or {}).items()}
                      ).replace("</", "<\\/")
    tb = toolbar_html.replace('<button id="excluded-btn"',
                              BUTTON + '<button id="excluded-btn"', 1)
    tb = tb.replace('<div id="report-panel">',
                    PANEL + '    <div id="report-panel">', 1)
    return CSS, tb, JS.replace("__FACETS__", data)
