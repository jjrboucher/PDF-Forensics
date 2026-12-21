"""
Prior versions in a graph (1.4.0, build 2026-12-08f).

Two facts per graph, read from the database (every placement of every
version, not only the reused images the graph draws):

  adds_nothing   {version analysis id: bool}: True when every image placed
                 in that prior version is also placed in the current
                 version of the same document. Only such versions are
                 hidden by "Hide prior versions that add nothing"; a
                 version holding any image the current version lacks
                 stays in view.
  removed_later  {md5: [{"doc", "doc_id", "versions"}]}: images of the
                 graph found in a prior version but not in the current
                 version of that document ("Removed later" in the legend).

"The same image" means the same image data (MD5): a picture re-saved
between versions counts as removed and replaced, which errs towards
showing more.
"""


def _md5s_by_doc(conn, ids):
    out = {i: set() for i in ids}
    ids = list(ids)
    for k in range(0, len(ids), 900):
        part = ids[k:k + 900]
        q = ",".join("?" * len(part))
        for aid, md5 in conn.execute(
                f"SELECT DISTINCT p.analysis_id, idata.md5_hash "
                f"FROM images i JOIN image_data idata "
                f"ON idata.id = i.image_data_id "
                f"JOIN pages p ON p.id = i.page_id "
                f"WHERE p.analysis_id IN ({q})", part):
            out[aid].add(md5)
    return out


def version_facts(conn, rows):
    """(adds_nothing, removed_later) for the documents and images of rows
    (load_data rows: analysis id 0, md5 6, source id 11, version 12)."""
    version_root, version_no = {}, {}
    for r in rows:
        if len(r) > 12 and r[12] is not None and r[11] is not None:
            version_root[r[0]] = r[11]
            version_no[r[0]] = r[12]
    if not version_root:
        return {}, {}
    roots = set(version_root.values())
    have = _md5s_by_doc(conn, set(version_root) | roots)
    names = {}
    q = ",".join("?" * len(roots))
    for aid, name in conn.execute(
            f"SELECT id, pdf_filename FROM analyses WHERE id IN ({q})",
            list(roots)):
        names[aid] = name
    graph_md5s = {r[6] for r in rows}
    adds_nothing = {}
    removed = {}
    for vid, root in version_root.items():
        gone = have[vid] - have[root]
        adds_nothing[vid] = not gone
        for md5 in gone & graph_md5s:
            removed.setdefault(md5, {}).setdefault(root, set()).add(
                version_no[vid])
    removed_later = {
        md5: [{"doc": names.get(root, ""), "doc_id": root,
               "versions": sorted(v)} for root, v in sorted(by.items())]
        for md5, by in removed.items()}
    return adds_nothing, removed_later


# Build 2026-12-08h: "Removed later" is drawn as an inner dot (a dark dot
# with a white rim inside the risk-coloured circle), which scales with the
# node and so stays visible at any zoom; the halo and the extra label line
# of 2026-12-08g are gone. The page draws it (bullseyeRenderer).
def apply(G, image_meta, doc_meta, adds_nothing, removed_later):
    """Mark the graph: removed_later on the nodes and metadata of images
    removed later (drawn with an inner dot), and adds_nothing on each
    prior-version document."""
    for aid, flag in adds_nothing.items():
        m = doc_meta.get(aid)
        if m is not None:
            m["adds_nothing"] = bool(flag)
    for md5, where in removed_later.items():
        node = f"img_{md5}"
        if node in G:
            G.nodes[node]["removed_later"] = True
        if md5 in image_meta:
            image_meta[md5]["removed_later"] = where


CSS = """
    <style>
      #toolbar .legend .dot.removed-later {
        width: 12px; height: 12px;
        background: radial-gradient(circle, #141414 0 30%, #FFFFFF 31% 42%,
                                    #5DCAA5 43%);
      }
      #graph-toast {
        position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%);
        background: #2B2B2B; color: #F0F0F0; border: 1px solid #F2C94C;
        padding: 10px 16px; border-radius: 3px; font-size: 12px;
        font-family: "Segoe UI", sans-serif; z-index: 2000; max-width: 640px;
        display: none; box-shadow: 0 4px 14px rgba(0,0,0,0.5);
      }
    </style>
"""

LEGEND_ITEM = ('<span class="legend-item" id="legend-removed" title="An '
               'image in a prior version of a document that is not in its '
               'current version (by image data). It may have been removed '
               'or replaced in a later edit; drawn with a dark inner dot. '
               'Click once to see them all, then again to step through '
               'them one by one."><span class="dot removed-later"></span>'
               'Removed later <b>(%d)</b></span>')

JS = r"""
    <div id="graph-toast"></div>
    <script>
    function graphToast(text) {
      const t = document.getElementById("graph-toast");
      t.textContent = text;
      t.style.display = "block";
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => { t.style.display = "none"; },
                                      9000);
    }

    // "Removed later": a dark inner dot with a white rim inside the
    // risk-coloured circle (build 2026-12-08h). Drawn by a custom renderer
    // that also draws the circle's own border (cross-document red,
    // version-reuse violet dashes, selection) and the label.
    function bullseyeRenderer({ ctx, x, y, state, style, label }) {
      const r = style.size || 20;
      return {
        drawNode() {
          ctx.save();
          ctx.beginPath();
          ctx.arc(x, y, r, 0, 2 * Math.PI);
          ctx.fillStyle = style.color;
          ctx.fill();
          if (style.borderWidth > 0) {
            ctx.lineWidth = style.borderWidth;
            ctx.strokeStyle = style.borderColor;
            const dash = style.borderDashes;
            if (dash && ctx.setLineDash) {
              ctx.setLineDash(Array.isArray(dash) ? dash : [5, 15]);
            }
            ctx.stroke();
            if (ctx.setLineDash) ctx.setLineDash([]);
          }
          ctx.beginPath();
          ctx.arc(x, y, r * 0.42, 0, 2 * Math.PI);
          ctx.fillStyle = "#141414";
          ctx.fill();
          ctx.lineWidth = Math.max(1.5, r * 0.09);
          ctx.strokeStyle = "#FFFFFF";
          ctx.stroke();
          ctx.restore();
        },
        drawExternalLabel() {
          if (!label) return;
          ctx.save();
          ctx.font = "12px arial";
          ctx.fillStyle = "#F0F0F0";
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          ctx.fillText(label, x, y + r + 4);
          ctx.restore();
        },
        nodeDimensions: { width: 2 * r, height: 2 * r },
      };
    }

    function removedLook(n) {
      const md5 = String(n.id || "").replace(/^img_/, "");
      if (n.removed_later || (IMAGE_META[md5]
                              && (IMAGE_META[md5].removed_later || []).length)) {
        n.removed_later = true;
        n.shape = "custom";
        n.ctxRenderer = bullseyeRenderer;
      }
      return n;
    }

    (function () {
      if (typeof nodes === "undefined" || !nodes.get) return;
      const ups = [];
      nodes.get().forEach(n => {
        if (n.removed_later) {
          ups.push({ id: n.id, shape: "custom",
                     ctxRenderer: bullseyeRenderer });
        }
      });
      if (ups.length) nodes.update(ups);
    })();

    // Click "Removed later" in the legend: the first click shows them all;
    // each further click goes to the next one; after the last, all again.
    let removedStep = -1;
    function selectRemovedLater() {
      const all = Object.keys(IMAGE_META).filter(m =>
        (IMAGE_META[m].removed_later || []).length);
      const shown = all.map(m => "img_" + m).filter(id => nodes.get(id));
      if (!all.length) {
        graphToast("No image in this graph was removed later.");
        return;
      }
      if (!shown.length) {
        graphToast(`All ${all.length} removed-later image(s) are excluded `
          + `from the view. Restore them from the Excluded pane.`);
        return;
      }
      const hidden = all.length - shown.length;
      const more = hidden ? ` ${hidden} more excluded from the view.` : "";
      if (removedStep < 0 || removedStep >= shown.length) {
        network.selectNodes(shown);
        network.fit({ nodes: shown, animation: { duration: 600 } });
        graphToast(shown.length > 1
          ? `Removed later: all ${shown.length} shown. Click again to go `
            + `to each in turn.${more}`
          : `Removed later: 1 shown.${more}`);
        // after the overview, each click goes to the next; after the last,
        // the overview again
        removedStep = shown.length > 1 ? 0 : -1;
        return;
      }
      const id = shown[removedStep];
      network.selectNodes([id]);
      network.focus(id, { scale: 1.4, animation: { duration: 600 } });
      const where = (IMAGE_META[id.slice(4)].removed_later || []).map(
        w => `${w.doc} (prior version ${w.versions.join(", ")})`).join("; ");
      graphToast(`Removed later: ${removedStep + 1} of ${shown.length}: `
        + `${id.slice(4, 12)}, in ${where}.${more}`);
      removedStep += 1;
    }
    (function () {
      const el = document.getElementById("legend-removed");
      if (el) el.addEventListener("click", selectRemovedLater);
    })();

    function versionDocIds(pred) {
      return Object.keys(DOC_META).filter(
        aid => DOC_META[aid].is_version && pred(DOC_META[aid]));
    }

    // Prior versions that add nothing: every image in them is also in the
    // current version. Versions holding an image the current version
    // lacks stay in view.
    function hidePriorVersionsAddingNothing() {
      const ids = versionDocIds(m => m.adds_nothing === true)
        .filter(aid => !excludedDocuments.has(String(aid))
                && nodes.get("doc_" + aid))
        .map(aid => "doc_" + aid);
      excludeDocumentsBatch(ids);
      const hidden = ids.length;
      window.VERSION_HIDE_ACTIVE = true;
      updateExcludedPanel();
      const kept = versionDocIds(m => m.adds_nothing === false).length;
      graphToast(`${hidden} prior version(s) hidden: each held only images `
        + `also in its current version. ${kept} kept in view because they `
        + `hold images not in the current version. Restore any from the `
        + `Excluded pane.`);
    }

    function showAllPriorVersions() {
      let shown = 0;
      batchDataSets(() => versionDocIds(() => true).forEach(aid => {
        if (excludedDocuments.has(String(aid))) {
          restoreDocument(String(aid), { skipPanelUpdate: true,
                                         skipRelayout: true });
          shown += 1;
        }
      }));
      window.VERSION_HIDE_ACTIVE = false;
      updateExcludedPanel();
      if (shown && typeof relayoutNewNodes === "function") relayoutNewNodes();
      graphToast(`${shown} prior version(s) shown again.`);
    }

    function versionHideText() {
      if (!window.VERSION_HIDE_ACTIVE) return "";
      const hidden = versionDocIds(m => m.adds_nothing === true)
        .filter(aid => excludedDocuments.has(String(aid))).length;
      const kept = versionDocIds(m => m.adds_nothing === false).length;
      return `Prior versions: ${hidden} hidden (each held only images also `
        + `in its current version); ${kept} kept in view because they hold `
        + `images not in the current version.`;
    }

    // Version reuse: images shared only between a document and its own
    // prior versions.
    function excludeVersionReuse() {
      const list = Object.keys(IMAGE_META).filter(md5 =>
        IMAGE_META[md5] && IMAGE_META[md5].is_version_reuse
        && !excludedImages.has(md5));
      excludeImagesBatch(list);
      const n = list.length;
      updateExcludedPanel();
      graphToast(`${n} version-reuse image(s) excluded.`);
    }

    function includeVersionReuse() {
      const back = [];
      excludedImages.forEach(md5 => {
        const m = IMAGE_META[md5];
        if (m && m.is_version_reuse) back.push(md5);
      });
      batchDataSets(() => back.forEach(md5 => restoreImage(md5, {
        skipPanelUpdate: true, skipRelayout: true })));
      updateExcludedPanel();
      if (back.length) relayoutNewNodes();
      graphToast(`${back.length} version-reuse image(s) included again.`);
    }
    </script>
"""


def inject(toolbar_html, n_removed=0):
    """Returns (css, toolbar_html, script): data-risk on the Prior version
    and Version reuse legend items (right-click menus) and the Removed
    later legend item."""
    tb = toolbar_html
    old_vr = '<span class="legend-item" title="Within-lineage reuse'
    old_pv = '<span class="legend-item" title="A placement that lives in a prior'
    assert tb.count(old_vr) == 1 and tb.count(old_pv) == 1
    tb = tb.replace(old_vr, '<span class="legend-item" data-risk='
                    '"versionreuse" title="Right-click for options. '
                    'Within-lineage reuse', 1)
    tb = tb.replace(old_pv, '<span class="legend-item" data-risk="prior" '
                    'title="Right-click for options. A placement that lives '
                    'in a prior', 1)
    i = tb.index('data-risk="prior"')
    j = tb.index("</span>", tb.index("Prior version", i)) + len("</span>")
    tb = tb[:j] + "\n        " + (LEGEND_ITEM % n_removed) + tb[j:]
    return CSS, tb, JS
