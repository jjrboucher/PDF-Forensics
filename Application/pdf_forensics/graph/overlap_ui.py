"""
Nodes not hidden behind one another (1.4.1, build 2026-12-21b).

Nodes linked to exactly the same documents feel the same forces in the
layout and settle on the same spot: an image found only in a document and
its prior versions, or a prior version that adds no image of its own. In a
graph of a case with many prior versions, stacks of six or more were
common, with nothing to show that any node lay behind another.

After every layout settles (the first layout, Reset layout, and nodes
brought back), a short pass moves apart only the nodes whose dots overlap.
Everything else stays where the layout put it.

  up to FULL_LIMIT visible nodes (1,000):
    nodes are separated completely (a small gap between dots); a stack of
    seven becomes a rosette about three dots across;
  above it:
    stacks are fanned so that each dot behind another still shows (centres
    at least 0.6 of a radius apart), which keeps a large graph compact.

Wherever dots still overlap (a large graph, a crowded cluster, or a node
dragged onto others), the top dot of each pile carries a blue badge,
"+N": N more nodes under it (blue, not a risk colour), and the counter at
the bottom left adds how many piles there are and how many nodes they
hide. Nodes the examiner has dragged stay where
they were put; the pass moves the others around them. Reset layout lets
every node move again. Hidden (filtered) nodes are left alone.

Plain string (no f-string braces); appended after the other scripts.
"""

FULL_LIMIT = 1000

JS = r"""
    <script>
    (function () {
      const FULL_LIMIT = __FULL_LIMIT__;
      const GAP = 4;            // pixels between separated dots
      const FAN = 0.3;          // partial: centres >= FAN * (r1 + r2)
      const PILE = 0.5;         // badge: centres < PILE * (r1 + r2)
      const pinned = new Set(); // dragged by the examiner
      let piles = [];           // [{top, n}]
      let timer = null;

      function ready() {
        return typeof network !== "undefined" && network
          && typeof nodes !== "undefined" && nodes && nodes.get;
      }
      function radius(n) {
        const s = Number(n && n.size);
        return (isFinite(s) && s > 0 ? s : 25);
      }
      function visible() {
        return nodes.get().filter(n => !n.hidden);
      }
      function drawOrder() {
        // vis draws in body.nodeIndices order (later on top)
        const idx = {};
        const list = (network.body && network.body.nodeIndices)
          || nodes.getIds();
        list.forEach((id, i) => { idx[id] = i; });
        return idx;
      }
      function grid(items, cell) {
        const g = new Map();
        items.forEach((it, i) => {
          const k = Math.floor(it.x / cell) + "," + Math.floor(it.y / cell);
          if (!g.has(k)) g.set(k, []);
          g.get(k).push(i);
        });
        return g;
      }
      function neighbours(g, it, cell, fn) {
        const cx = Math.floor(it.x / cell), cy = Math.floor(it.y / cell);
        for (let dx = -1; dx <= 1; dx++) {
          for (let dy = -1; dy <= 1; dy++) {
            const l = g.get((cx + dx) + "," + (cy + dy));
            if (l) l.forEach(fn);
          }
        }
      }

      // ---- the pass ------------------------------------------------
      // 1. nodes on (nearly) the same spot are laid out as a sunflower
      //    around that spot, so a pile opens evenly instead of bursting;
      // 2. remaining overlaps are relaxed: each overlapping pair pushes
      //    apart, the pushes on a node are summed and capped per step.
      function separate() {
        if (!ready()) return { moved: 0 };
        const vis = visible();
        if (vis.length < 2) { findPiles(); return { moved: 0 }; }
        const full = vis.length <= FULL_LIMIT;
        const pos = network.getPositions(vis.map(n => n.id));
        const order = drawOrder();
        const items = vis.map(n => ({
          id: n.id, r: radius(n), x: (pos[n.id] || {}).x || 0,
          y: (pos[n.id] || {}).y || 0, x0: 0, y0: 0,
          fixed: pinned.has(n.id) }));
        items.forEach(it => { it.x0 = it.x; it.y0 = it.y; });
        const maxR = Math.max.apply(null, items.map(it => it.r));
        const minR = Math.min.apply(null, items.map(it => it.r));
        const need = (a, b) => full ? a.r + b.r + GAP : FAN * (a.r + b.r);
        const GOLDEN = 2.399963229728653;

        // 1. sunflowers
        const eps = 0.25 * minR;
        const g0 = grid(items, eps);
        const parent = items.map((_x, i) => i);
        const find = i => (parent[i] === i ? i : (parent[i] = find(parent[i])));
        items.forEach((a, i) => {
          neighbours(g0, a, eps, j => {
            if (j <= i) return;
            const b = items[j];
            if (Math.abs(a.x - b.x) < eps && Math.abs(a.y - b.y) < eps) {
              parent[find(j)] = find(i);
            }
          });
        });
        const groups = new Map();
        items.forEach((it, i) => {
          const k = find(i);
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(it);
        });
        groups.forEach(list => {
          if (list.length < 2) return;
          const anchor = list.find(it => it.fixed)
            || list.slice().sort((a, b) =>
                 (order[b.id] || 0) - (order[a.id] || 0))[0];
          const cx = anchor.x, cy = anchor.y;
          // spacing for the typical dot of the pile; the relaxation
          // below takes care of the larger ones. A Vogel spiral with
          // c = 0.6 s has its nearest neighbours about s apart.
          const rs = list.map(it => it.r).sort((a, b) => a - b);
          const rg = rs[Math.floor(rs.length / 2)];
          const s_ = full ? 2 * rg + GAP : 2 * FAN * rg;
          let k = 0;
          list.forEach(it => {
            if (it === anchor || it.fixed) return;
            k += 1;
            const rad = 0.6 * s_ * Math.sqrt(k + 0.5);
            it.x = cx + rad * Math.cos(k * GOLDEN);
            it.y = cy + rad * Math.sin(k * GOLDEN);
          });
        });

        // 2. relaxation
        const cell = full ? 2 * maxR + GAP : 2 * FAN * maxR + 1;
        const cap = Math.max(2, (full ? 0.5 : 0.25) * maxR);
        for (let pass = 0; pass < 80; pass++) {
          const g = grid(items, cell);
          const dx_ = new Float64Array(items.length);
          const dy_ = new Float64Array(items.length);
          let worst = 0;
          items.forEach((a, i) => {
            neighbours(g, a, cell, j => {
              if (j <= i) return;
              const b = items[j];
              let dx = b.x - a.x, dy = b.y - a.y;
              let d = Math.sqrt(dx * dx + dy * dy);
              const want = need(a, b);
              if (d >= want) return;
              if (d < 1e-6) {
                const ang = (i * 7 + j) * GOLDEN;
                dx = Math.cos(ang); dy = Math.sin(ang);
              } else { dx /= d; dy /= d; }
              const push = want - d;
              worst = Math.max(worst, push);
              if (a.fixed && b.fixed) return;
              const sa = a.fixed ? 0 : (b.fixed ? 1 : 0.5);
              const sb = b.fixed ? 0 : (a.fixed ? 1 : 0.5);
              dx_[i] -= dx * push * sa; dy_[i] -= dy * push * sa;
              dx_[j] += dx * push * sb; dy_[j] += dy * push * sb;
            });
          });
          if (worst < 0.5) break;
          items.forEach((it, i) => {
            let mx = dx_[i], my = dy_[i];
            const m = Math.sqrt(mx * mx + my * my);
            if (m > cap) { mx *= cap / m; my *= cap / m; }
            it.x += mx; it.y += my;
          });
        }
        let moved = 0;
        const bodyNodes = network.body && network.body.nodes;
        items.forEach(it => {
          if (Math.abs(it.x - it.x0) < 0.5 && Math.abs(it.y - it.y0) < 0.5) {
            return;
          }
          moved += 1;
          if (bodyNodes && bodyNodes[it.id]) {
            bodyNodes[it.id].x = it.x; bodyNodes[it.id].y = it.y;
          } else {
            network.moveNode(it.id, it.x, it.y);
          }
        });
        findPiles();
        if (moved && network.redraw) network.redraw();
        return { moved: moved, full: full, visible: vis.length };
      }

      // ---- piles that remain: one badge each -----------------------
      function findPiles() {
        piles = [];
        if (!ready()) return piles;
        const vis = visible();
        if (vis.length < 2) { try { pileNote(); } catch (e) {} return piles; }
        const pos = network.getPositions(vis.map(n => n.id));
        const items = vis.map(n => ({ id: n.id, r: radius(n),
          x: (pos[n.id] || {}).x || 0, y: (pos[n.id] || {}).y || 0 }));
        const maxR = Math.max.apply(null, items.map(it => it.r));
        const cell = 2 * PILE * maxR + 1;
        const g = grid(items, cell);
        const parent = items.map((_x, i) => i);
        const find = i => (parent[i] === i ? i : (parent[i] = find(parent[i])));
        items.forEach((a, i) => {
          neighbours(g, a, cell, j => {
            if (j <= i) return;
            const b = items[j];
            const dx = b.x - a.x, dy = b.y - a.y;
            if (dx * dx + dy * dy < Math.pow(PILE * (a.r + b.r), 2)) {
              parent[find(j)] = find(i);
            }
          });
        });
        const order = drawOrder();
        const groups = new Map();
        items.forEach((it, i) => {
          const k = find(i);
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(it);
        });
        groups.forEach(list => {
          if (list.length < 2) return;
          list.sort((a, b) => (order[a.id] || 0) - (order[b.id] || 0));
          const top = list[list.length - 1];
          piles.push({ top: top.id, n: list.length - 1, r: top.r });
        });
        try { pileNote(); } catch (e) {}
        return piles;
      }

      // the counter at the bottom left: piles and the nodes under them
      function pileNote() {
        const c = document.getElementById("graph-counter");
        if (!c) return;
        let s = c.querySelector(".ov-note");
        const under = piles.reduce((a, p) => a + p.n, 0);
        if (!piles.length) { if (s) s.remove(); return; }
        if (!s) {
          s = document.createElement("span");
          s.className = "ov-note";
          c.appendChild(s);
        }
        s.title = "Nodes drawn over other nodes. A blue +N badge on a node "
          + "means N more nodes lie under it; drag it aside or zoom in to "
          + "see them.";
        s.innerHTML = ` &middot; <b>${piles.length.toLocaleString()}</b> `
          + `pile(s) hiding <b>${under.toLocaleString()}</b> node(s)`;
      }
      function watchCounter() {
        const c = document.getElementById("graph-counter");
        if (!c || !window.MutationObserver) return;
        new MutationObserver(() => {
          if (piles.length && !c.querySelector(".ov-note")) pileNote();
        }).observe(c, { childList: true });
      }

      function schedule(ms) {
        clearTimeout(timer);
        timer = setTimeout(() => { try { separate(); } catch (e) {} },
                           ms || 120);
      }
      function scheduleBadges() {
        clearTimeout(scheduleBadges.t);
        scheduleBadges.t = setTimeout(() => {
          try { findPiles(); if (network.redraw) network.redraw(); }
          catch (e) {}
        }, 150);
      }

      function install() {
        if (!ready()) { setTimeout(install, 200); return; }
        // run after every freeze of the layout
        const orig = network.setOptions.bind(network);
        network.setOptions = function (opts) {
          const r = orig(opts);
          try {
            const ph = opts && opts.physics;
            const on = ph === true || (ph && ph.enabled === true);
            const off = ph === false || (ph && ph.enabled === false);
            if (on) {
              // Reset layout: every node may move again
              if (window.__ovResetPins) pinned.clear();
              window.__ovResetPins = false;
            }
            if (off) schedule(120);
          } catch (e) {}
          return r;
        };
        const reset = document.getElementById("physics-btn");
        if (reset) reset.addEventListener("click", () => {
          window.__ovResetPins = true;
        }, true);
        network.on("dragEnd", p => {
          (p && p.nodes || []).forEach(id => pinned.add(id));
          scheduleBadges();
        });
        if (nodes.on) {
          nodes.on("add", () => scheduleBadges());
          nodes.on("remove", () => scheduleBadges());
          nodes.on("update", () => scheduleBadges());
        }
        network.on("afterDrawing", ctx => {
          if (!piles.length) return;
          const scale = (network.getScale && network.getScale()) || 1;
          const pos = network.getPositions(piles.map(p => p.top));
          const fs = Math.max(9, 11 / scale);
          ctx.save();
          ctx.font = "bold " + fs + "px Segoe UI, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          piles.forEach(p => {
            const q = pos[p.top];
            if (!q) return;
            const t = "+" + p.n;
            const w = Math.max(ctx.measureText(t).width + fs * 0.8, fs * 1.6);
            const h = fs * 1.5;
            const x = q.x + p.r * 0.75, y = q.y - p.r * 0.75;
            ctx.fillStyle = "#7FB2FF";
            ctx.strokeStyle = "#1B1B1B";
            ctx.lineWidth = Math.max(1, 1.5 / scale);
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(x - w / 2, y - h / 2, w, h, h / 2);
            else ctx.rect(x - w / 2, y - h / 2, w, h);
            ctx.fill(); ctx.stroke();
            ctx.fillStyle = "#1B1B1B";
            ctx.fillText(t, x, y + 0.5);
          });
          ctx.restore();
        });
        watchCounter();
        // a graph already frozen when this script ran
        schedule(1500);
      }
      window.ovSeparate = separate;
      window.ovPiles = () => piles.slice();
      window.ovPinned = () => Array.from(pinned);
      install();
    })();
    </script>
"""


def inject():
    """The script, with the limit filled in."""
    return JS.replace("__FULL_LIMIT__", str(int(FULL_LIMIT)))
