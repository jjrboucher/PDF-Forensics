"""Share this graph (1.4.1, build 2026-12-21h): a Share button in the
graph's toolbar opens the steps to send the graph to someone else. A page
opened from disk cannot copy the full-size images or make a zip (the
browser does not let it read or write files), so the package is made by
the application (Graph screen → Export a graph for sharing…, see
share.py); the page saves the current view and says what to do next,
naming this graph's file and the view file.

Plain strings (no f-string braces); the JS runs after views_ui.
"""

CSS = """
    <style>
      #share-btn { margin-left: 12px; }
      #share-modal { position: fixed; inset: 0; background: rgba(0,0,0,.55);
                     z-index: 3000; display: none; align-items: center;
                     justify-content: center; }
      #share-modal.open { display: flex; }
      #share-box { background: #252525; border: 1px solid #3D3D3D;
                   border-top: 3px solid #ED1C24; color: #F0F0F0;
                   font: 13px "Segoe UI", sans-serif; width: 600px;
                   max-width: 94vw; max-height: 90vh; overflow: auto;
                   padding: 16px 20px; }
      #share-box h4 { margin: 0 0 6px; font-size: 15px; }
      #share-box p { margin: 6px 0; line-height: 1.45; color: #D2D2D2; }
      #share-box ol { margin: 10px 0 4px 0; padding-left: 22px; }
      #share-box li { margin: 0 0 9px; line-height: 1.45; }
      #share-box li b { color: #F0F0F0; }
      #share-box code { background: #1B1B1B; border: 1px solid #3D3D3D;
                        padding: 1px 5px; border-radius: 3px;
                        font: 12px Consolas, "Courier New", monospace;
                        word-break: break-all; color: #F0F0F0; }
      #share-box .sh-note { color: #A8A8A8; font-size: 12px; }
      #share-box .sh-saved { color: #5DCAA5; font-size: 12px;
                             margin-left: 6px; }
      #share-box .sh-btns { display: flex; gap: 8px; justify-content: flex-end;
                            margin-top: 12px; flex-wrap: wrap; }
      #share-box button { background: #363636; color: #F0F0F0;
                          border: 1px solid #3D3D3D; padding: 6px 12px;
                          cursor: pointer; font-size: 12px; }
      #share-box button.primary { background: #2C6CB0; border-color: #2C6CB0; }
      #share-box button:hover { border-color: #ED1C24; }
      #share-box .sh-path { margin: 6px 0 2px; }
      #share-box .sh-path > span:first-child { display: block;
                                              color: #A8A8A8; font-size: 12px;
                                              margin-bottom: 2px; }
      #share-box .sh-path code { display: block; margin-bottom: 4px; }
      #share-box .sh-copied { color: #5DCAA5; font-size: 11px;
                              margin-right: auto; align-self: center; }
    </style>
"""

BUTTON = ('<button id="share-btn" title="How to send this graph to an '
          'investigator: a copy that opens offline, with the full-size images '
          'and your saved view">Share&hellip;</button>')

HTML = """
    <div id="share-modal" role="dialog" aria-modal="true"
         aria-labelledby="share-title">
      <div id="share-box">
        <h4 id="share-title">Share this graph</h4>
        <p>The shared copy is made by PDF Forensics Suite: a page in a
          browser cannot copy the full-size images or make a zip. The copy
          opens without an internet connection and includes the images,
          the saved views you add, a README and an MD5/SHA-256 manifest.
          This graph is not changed.</p>
        <ol id="share-steps"></ol>
        <p class="sh-note">A saved view holds case data (document names and
          image MD5s): keep it, and the package, with the case material.</p>
        <div class="sh-btns">
          <span class="sh-copied" id="share-copied"></span>
          <button id="share-copy">Copy these steps</button>
          <button id="share-close">Close</button>
        </div>
      </div>
    </div>
"""

JS = r"""
    <script>
    (function () {
      const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
        c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;"}[c]));
      // This page's file and folder, as the file dialog will show them
      function here(path) {
        let p = "";
        path = path == null ? (location.pathname || "") : path;
        try { p = decodeURIComponent(path); }
        catch (e) { p = path; }
        const win = /^\/[A-Za-z]:\//.test(p);
        if (win) p = p.slice(1).replace(/\//g, "\\");
        const sep = win ? "\\" : "/";
        const i = p.lastIndexOf(sep);
        return { file: i >= 0 ? p.slice(i + 1) : p,
                 folder: i >= 0 ? p.slice(0, i) : "", sep: sep };
      }
      function viewName() {
        if (typeof window.viewFileName === "function") {
          try { return window.viewFileName(); } catch (e) {}
        }
        return null;
      }
      function stepsHtml() {
        const h = here();
        // a group graph: the index page of the set, from the group badge
        let idx = null;
        const badge = document.getElementById("group-badge");
        if (badge && badge.getAttribute("href")) {
          try { idx = here(new URL(badge.getAttribute("href"),
                                   location.href).pathname); }
          catch (e) { idx = null; }
        }
        const vn = viewName();
        const steps = [];
        steps.push(`<b>Save the view.</b> Your filters, exclusions and the
          images added to the report go into one file in your Downloads
          folder${vn ? `: <code>${esc(vn)}</code>` : ""}.
          <button id="share-save">Save view now</button>
          <span class="sh-saved" id="share-saved"></span>`);
        steps.push(`<b>In PDF Forensics Suite</b>, on the Graph screen,
          click <b>Export a graph for sharing&hellip;</b>`);
        // Build 2026-12-21i: buttons to copy the full paths, to paste
        // into the Graph box of the export window.
        const full = x => x.folder ? x.folder + x.sep + x.file : x.file;
        const copyBtn = (path, label) =>
          `<button class="sh-copy-path" data-path="${esc(path)}">${label}`
          + `</button><span class="sh-saved"></span>`;
        steps.push(`<b>Graph:</b> paste the path into the Graph box (or click
          Browse to find it).
          <div class="sh-path"><span>This graph:</span>
          <code>${esc(full(h))}</code>
          ${copyBtn(full(h), "Copy this graph's path")}</div>`
          + (idx ? `<div class="sh-path"><span>The whole set of group
          graphs (their index page; every group graph it lists is copied
          with it):</span> <code>${esc(full(idx))}</code>
          ${copyBtn(full(idx), "Copy the set's path")}</div>` : ""));
        steps.push(`<b>Saved views and reports:</b> click Add&hellip; and
          choose the view file from step 1 (and any reports made from this
          graph).`);
        steps.push(`Leave <b>Copy the full-size images</b> and <b>Also make a
          zip of the package</b> ticked, then click <b>Export</b>. Send the
          zip; the Generation Log gives its SHA-256 so the recipient can
          check it.`);
        steps.push(`<b>The recipient</b> unzips the package, opens the graph
          and uses <b>View &rarr; Load view&hellip;</b> with the view file in
          its <code>views</code> folder to see the graph as you left it.
          The README in the package says the same.`);
        return steps.map(s => `<li>${s}</li>`).join("");
      }
      function stepsText() {
        const box = document.createElement("div");
        box.innerHTML = stepsHtml();
        box.querySelectorAll("button, .sh-saved").forEach(b => b.remove());
        box.querySelectorAll(".sh-path").forEach(d => d.prepend(" "));
        return "Share this graph\n" + [...box.querySelectorAll("li")]
          .map((li, i) => `${i + 1}. ${li.textContent.replace(/\s+/g, " ")
            .trim()}`).join("\n");
      }
      function copyText(t, done) {
        const fallback = () => {
          const ta = document.createElement("textarea");
          ta.value = t; ta.style.position = "fixed"; ta.style.opacity = "0";
          document.body.appendChild(ta); ta.select();
          let ok = false;
          try { ok = document.execCommand("copy"); } catch (e) {}
          ta.remove(); done(ok);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(t).then(() => done(true), fallback);
        } else fallback();
      }
      const modal = () => document.getElementById("share-modal");
      function open() {
        document.getElementById("share-steps").innerHTML = stepsHtml();
        document.getElementById("share-copied").textContent = "";
        const sv = document.getElementById("share-save");
        if (sv) sv.addEventListener("click", () => {
          const b = document.getElementById("save-view-btn");
          if (b) {
            b.click();
            document.getElementById("share-saved").textContent =
              "Saved to your Downloads folder.";
          }
        });
        document.querySelectorAll("#share-steps .sh-copy-path").forEach(b =>
          b.addEventListener("click", () => {
            const note = b.nextElementSibling;
            copyText(b.getAttribute("data-path"), ok => {
              document.querySelectorAll("#share-steps .sh-copy-path + .sh-saved")
                .forEach(n => { n.textContent = ""; });
              if (note) note.textContent = ok ? "Copied: paste it into the "
                + "Graph box." : "Could not copy: select the path instead.";
            });
          }));
        modal().classList.add("open");
        const c = document.getElementById("share-close");
        if (c) c.focus();
      }
      function close() { modal().classList.remove("open"); }
      window.openShareSteps = open;
      document.getElementById("share-btn").addEventListener("click", e => {
        e.stopPropagation();
        const dd = document.getElementById("view-dropdown");
        if (dd) dd.classList.remove("open");
        open();
      });
      document.getElementById("share-close").addEventListener("click", close);
      modal().addEventListener("click", e => {
        if (e.target === modal()) close();
      });
      document.addEventListener("keydown", e => {
        if (e.key === "Escape" && modal().classList.contains("open")) close();
      });
      document.getElementById("share-copy").addEventListener("click", () => {
        copyText(stepsText(), ok => {
          document.getElementById("share-copied").textContent =
            ok ? "Copied." : "Could not copy: select the text instead.";
        });
      });
    })();
    </script>
"""


def inject(toolbar_html):
    """(css, toolbar_html, js): the Share button before the View menu, and
    the steps dialog."""
    anchor = '<div id="view-menu">'
    assert anchor in toolbar_html, "view menu"
    tb = toolbar_html.replace(anchor, BUTTON + "\n      " + anchor, 1)
    return CSS, tb + HTML, JS
