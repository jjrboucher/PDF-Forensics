"""
Right-click an image → "Open image in new tab" (1.4.0, build 2026-12-09g).

The new tab shows the image at full size from the extracted-images folder
(graph/fullsize.py), fitted to the window (click for actual size), with its
MD5, format, size, where it was opened from and where it is used. Formats a
browser cannot show open as a PNG converted for viewing, and the tab says
so. With no full-size file, the graph's preview is shown enlarged and the
tab says why. Every value is written as text, never as markup.

Plain strings (not f-strings): the JSON replaces __FILES__.
"""
import json

JS = r"""
    <script>
    const IMAGE_FILES = __FILES__;
    const IMAGE_FILES_NOTE = __NOTE__;

    function fileUrlToPath(u) {
      if (!u) return "";
      try {
        let p = decodeURIComponent(u.replace(/^file:\/\//, ""));
        if (/^\/[A-Za-z]:\//.test(p)) p = p.slice(1).replace(/\//g, "\\");
        return p;
      } catch (e) { return u; }
    }

    function openImageTab(md5) {
      const leftOut = !IMAGE_META[md5] && !!(window.WIDE_META || {})[md5];
      const m = IMAGE_META[md5] || (window.WIDE_META || {})[md5] || {};
      const f = IMAGE_FILES[md5] || null;
      const w = window.open("", "_blank");
      if (!w) {
        if (typeof graphToast === "function") {
          graphToast("The browser blocked the new tab: allow pop-ups for "
                     + "this file and try again.");
        }
        return;
      }
      const base = location.href.replace(/[#?].*$/, "").replace(/[^\/]*$/, "");
      const d = w.document;
      d.open();
      d.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title></title>
<style>
 body { margin: 0; background: #1B1B1B; color: #E8E8E8;
        font: 13px "Segoe UI", sans-serif; }
 header { padding: 10px 16px; background: #252525;
          border-bottom: 2px solid #ED1C24; }
 header h1 { font-size: 15px; margin: 0 0 4px; font-family: Consolas, monospace; }
 header .l { margin: 2px 0; color: #C8C8C8; word-break: break-all; }
 header .warn { color: #F2C94C; }
 header .tip { color: #8A8A8A; font-size: 12px; }
 #stage { padding: 12px; text-align: center; }
 #img { max-width: calc(100vw - 24px); max-height: calc(100vh - 190px);
        cursor: zoom-in; image-rendering: auto;
        background: repeating-conic-gradient(#3A3A3A 0% 25%, #2A2A2A 0% 50%)
                    50% / 16px 16px; }
 #img.actual { max-width: none; max-height: none; cursor: zoom-out; }
 #img.preview { image-rendering: pixelated; }
 details { padding: 0 16px 16px; color: #C8C8C8; }
 details summary { cursor: pointer; color: #E8E8E8; }
 details div { margin: 2px 0 2px 12px; }
 a { color: #7FB2FF; }
</style></head><body>
<header><h1 id="h"></h1><div class="l" id="facts"></div>
<div class="l" id="src"></div><div class="l warn" id="warn"></div>
<div class="l" id="links"></div>
<div class="tip">Click the image to switch between fit-to-window and actual
size. Ctrl + mouse wheel zooms the page.</div></header>
<div id="stage"><img id="img" alt=""></div>
<details id="use"><summary></summary></details>
</body></html>`);
      d.close();
      const $ = id => d.getElementById(id);
      d.title = "Image " + md5;
      $("h").textContent = "Image " + md5;
      const dims = (m.width && m.height) ? `${m.width} × ${m.height} px` : "";
      $("facts").textContent = [f ? f.format : (m.format || "").toUpperCase(),
                                dims, leftOut ? "left out of the graph as "
                                + `shared by more than ${WIDE.over} documents`
                                : ""].filter(x => x).join(" · ");
      const warn = t => { $("warn").textContent = t; };
      const img = $("img");
      img.addEventListener("click", () => img.classList.toggle("actual"));
      const showPreview = why => {
        if (!m.thumbnail) {
          img.style.display = "none";
          warn(why + " The graph has no preview of this image either.");
          return;
        }
        img.classList.add("preview");
        img.src = m.thumbnail;
        warn(why + " Showing the graph's preview (at most 200 pixels), "
             + "enlarged; details may be lost.");
      };
      const addLink = (label, url) => {
        if (!url) return;
        const a = d.createElement("a");
        a.href = url; a.textContent = label; a.target = "_blank";
        if ($("links").childNodes.length) {
          $("links").appendChild(d.createTextNode(" · "));
        }
        $("links").appendChild(a);
      };
      if (!f) {
        $("src").textContent = "";
        showPreview(IMAGE_FILES_NOTE);
      } else {
        const orig = f.orig_path || fileUrlToPath(f.orig_abs);
        if (f.converted === true) {
          $("src").textContent = `Shown as a PNG converted for viewing. `
            + `The original is ${f.format} (the MD5 above is the original's), `
            + `in the extracted-images folder: ${orig}`;
        } else if (f.converted === false) {
          $("src").textContent = `Original (${f.format}) in the `
            + `extracted-images folder: ${orig}`;
        } else {
          $("src").textContent = `Full size, from the extracted-images `
            + `folder (matched by MD5 when the graph was made): ${orig}`;
        }
        addLink("Open the original file",
                f.orig_rel ? base + f.orig_rel : f.orig_abs);
        if (f.converted === false) {
          showPreview(f.why + ".");
        } else {
          const tries = [f.rel ? base + f.rel : null, f.abs].filter(x => x);
          let i = 0;
          img.onerror = () => {
            i += 1;
            if (i < tries.length) { img.src = tries[i]; return; }
            img.onerror = null;
            showPreview("The full-size file could not be opened; it may "
                        + "have been moved or deleted since the graph was "
                        + "made.");
          };
          img.src = tries[0];
        }
      }
      // where the image is used
      const use = (m.usage || []);
      const sum = d.createElement("summary");
      sum.textContent = `Used ${m.usage_total || use.length} time(s)`
        + (m.usage_total ? ` (the first ${use.length} listed)` : "");
      $("use").replaceChildren(sum);
      use.slice(0, 500).forEach(u => {
        const div = d.createElement("div");
        div.textContent = `${u.pdf}${u.is_version ? ` (prior v${u.version_number})`
          : ""} — page ${u.page}, ${u.label}`;
        $("use").appendChild(div);
      });
      if (use.length > 500) {
        const div = d.createElement("div");
        div.textContent = `… and ${use.length - 500} more`;
        $("use").appendChild(div);
      }
    }
    window.openImageTab = openImageTab;

    (function setupOpenImage() {
      // after the page's own setup: the network and the menu exist
      const after = document.getElementById("menu-toggle-report");
      if (typeof network === "undefined" || !after) {
        setTimeout(setupOpenImage, 100);
        return;
      }
      const item = document.createElement("div");
      item.className = "menu-item";
      item.id = "menu-open-image";
      item.textContent = "Open image in new tab";
      after.parentNode.insertBefore(item, after.nextSibling);
      item.addEventListener("click", ev => {
        ev.stopPropagation();
        const id = rightClickedNodeId;
        document.getElementById("context-menu").style.display = "none";
        if (id && nodeIsImage(id)) openImageTab(md5FromNodeId(id));
      });
      if (network.on) {
        network.on("oncontext", params => {
          const id = network.getNodeAt(params.pointer.DOM);
          item.style.display = (id && nodeIsImage(id)) ? "block" : "none";
        });
      }
    })();
    </script>
"""


def script(files, note):
    data = json.dumps(files or {}).replace("</", "<\\/")
    return (JS.replace("__FILES__", data)
              .replace("__NOTE__", json.dumps(note or "").replace("</", "<\\/")))
