"""
Graph sizes before generating, and widely shared images (1.4.0, build
2026-12-10).

Two features share these counts:

  * Leave out widely shared images (graph screen option, off by default):
    "Leave out images shared by more than [N] documents". Logos and
    letterheads in many documents tie much of a case together and hide
    the reuse that matters. With versions grouped, a document and its prior
    versions count as one document. Beside the field, a live count:
    "6 images; 271 documents are linked to others only through them".
  * Large-graph warning: before generating, each graph's size is counted;
    past LARGE_NODES nodes or LARGE_LINKS links the examiner is warned,
    with what would make it smaller, and can still go ahead.

CaseCounts reads, once, every placement of every image that appears more
than once (each scope's images are a subset of these), as small integers,
and then answers any scope, page setting and threshold in a fraction of a
second. Its sizes match what the graph builder makes: one node per
document (prior versions are documents), per image and, with pages shown,
per page; links document-image (pages hidden) or document-page and
page-image (pages shown).
"""

LARGE_NODES = 3000
LARGE_LINKS = 10000
DEFAULT_WIDE = 20


def _lineage_expr(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    if "source_analysis_id" in cols:
        return "COALESCE(a.source_analysis_id, a.id)"
    return "a.id"


class CaseCounts:
    """The placements of reused images, for counting."""

    def __init__(self, conn, analysis_ids=None):
        from pdf_forensics.graph.data import _selection
        sel = _selection(conn, analysis_ids)
        lin = _lineage_expr(conn)
        q = f"""
            SELECT idata.md5_hash, a.id, p.id, {lin}
            FROM image_data idata
            JOIN images i   ON i.image_data_id = idata.id
            JOIN pages p    ON p.id = i.page_id
            JOIN analyses a ON a.id = p.analysis_id{sel}
            WHERE idata.md5_hash IN (
                SELECT idata.md5_hash
                FROM image_data idata
                JOIN images i ON i.image_data_id = idata.id
                JOIN pages p ON p.id = i.page_id{sel}
                GROUP BY idata.md5_hash
                HAVING COUNT(i.id) > 1)
        """
        index, self.md5s = {}, []
        by_md5 = {}
        for md5, aid, page, lineage in conn.execute(q):
            k = index.get(md5)
            if k is None:
                k = index[md5] = len(self.md5s)
                self.md5s.append(md5)
                by_md5[k] = []
            by_md5[k].append((aid, page, lineage))
        self.by_md5 = by_md5
        self.index = index
        # per image: placements, pages, documents, lineages
        self.n_pages = {k: len({p for _, p, _ in v}) for k, v in by_md5.items()}
        self.n_docs = {k: len({a for a, _, _ in v}) for k, v in by_md5.items()}
        self.n_lin = {k: len({x for _, _, x in v}) for k, v in by_md5.items()}

    def doc_count(self, k, grouped):
        return self.n_lin[k] if grouped else self.n_docs[k]

    def in_scope(self, scope, grouped):
        """Image indexes a scope graphs (load_data's rules)."""
        if scope == "cross_document":
            return {k for k in self.by_md5 if self.doc_count(k, grouped) > 1}
        if scope == "cross_page":
            return {k for k in self.by_md5 if self.n_pages[k] > 1}
        return set(self.by_md5)

    def wide(self, n, grouped):
        """Image indexes shared by more than n documents."""
        return {k for k in self.by_md5 if self.doc_count(k, grouped) > n}

    def wide_text(self, n, grouped):
        """The live count beside the threshold."""
        wide = self.wide(n, grouped)
        shared = {}
        for k, v in self.by_md5.items():
            keys = {(x if grouped else a) for a, _, x in v}
            if len(keys) > 1:
                for d in keys:
                    shared.setdefault(d, set()).add(k)
        only = sum(1 for s in shared.values() if s and s <= wide)
        return (f"{len(wide):,} image(s); {only:,} document(s) linked to "
                f"others only through them", len(wide), only)

    def _ks(self, scope, grouped, leave_out_over):
        ks = self.in_scope(scope, grouped)
        if leave_out_over is not None:
            ks -= self.wide(leave_out_over, grouped)
        return ks

    def groups(self, scope, grouped, show_pages, leave_out_over=None):
        """Sizes of the group graphs (graph/groups.py): (groups, singles),
        groups largest first, singles the one graph of documents on their
        own (or None)."""
        ks = self._ks(scope, grouped, leave_out_over)
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for k in ks:
            keys = {(x if grouped else a) for a, _, x in self.by_md5[k]}
            it = iter(keys)
            r0 = find(next(it))
            for d in it:
                r1 = find(d)
                if r1 != r0:
                    parent[r1] = r0
        comp_keys, comp_imgs = {}, {}
        for k in ks:
            a0, _, x0 = self.by_md5[k][0]
            root = find(x0 if grouped else a0)
            comp_imgs.setdefault(root, set()).add(k)
            for a, _, x in self.by_md5[k]:
                comp_keys.setdefault(root, set()).add(x if grouped else a)
        multi, single_imgs = [], set()
        for root, imgs in comp_imgs.items():
            if len(comp_keys[root]) > 1:
                s = self._size_of(imgs, show_pages)
                s["lineages"] = len(comp_keys[root])
                multi.append(s)
            else:
                single_imgs |= imgs
        multi.sort(key=lambda s: (-s["nodes"], -s["links"]))
        singles = None
        if single_imgs:
            singles = self._size_of(single_imgs, show_pages)
            singles["lineages"] = sum(1 for r in comp_keys
                                      if len(comp_keys[r]) == 1)
        return multi, singles

    def size(self, scope, grouped, show_pages, leave_out_over=None):
        """{nodes, documents, images, pages, links} of a graph."""
        return self._size_of(self._ks(scope, grouped, leave_out_over),
                             show_pages)

    def _size_of(self, ks, show_pages):
        docs, pages, doc_img, page_img = set(), set(), set(), set()
        for k in ks:
            for aid, page, _ in self.by_md5[k]:
                docs.add(aid)
                if show_pages:
                    pages.add((aid, page))
                    page_img.add((page, k))
                else:
                    doc_img.add((aid, k))
        n_nodes = len(docs) + len(ks) + len(pages)
        n_links = (len(pages) + len(page_img)) if show_pages else len(doc_img)
        return {"nodes": n_nodes, "documents": len(docs), "images": len(ks),
                "pages": len(pages), "links": n_links}


def is_large(size):
    return size["nodes"] > LARGE_NODES or size["links"] > LARGE_LINKS


def size_text(size):
    s = (f"{size['nodes']:,} nodes ({size['documents']:,} documents, "
         f"{size['images']:,} images")
    if size.get("pages"):
        s += f", {size['pages']:,} pages"
    return s + f"), {size['links']:,} links"


def leave_out_wide(rows, n, grouped):
    """Rows without the images shared by more than n documents (load_data
    rows: analysis id at 0, MD5 at 6, lineage root at 13). Returns
    (kept_rows, left_out, docs_only_wide):
      left_out       [{md5, documents, placements, pages}], most shared first
      docs_only_wide analysis ids whose every image in scope was left out
    lineages_only_wide(rows, docs_only_wide, grouped) gives the same as
    documents counted with their versions (the live count's unit).
    """
    keys, place, pages = {}, {}, {}
    for r in rows:
        k = r[13] if (grouped and len(r) > 13) else r[0]
        keys.setdefault(r[6], set()).add(k)
        place[r[6]] = place.get(r[6], 0) + 1
        pages.setdefault(r[6], set()).add(r[2])
    wide = {m for m, s in keys.items() if len(s) > n}
    if not wide:
        return rows, [], set()
    kept = [r for r in rows if r[6] not in wide]
    before = {r[0] for r in rows}
    after = {r[0] for r in kept}
    left = sorted(({"md5": m, "documents": len(keys[m]),
                    "placements": place[m], "pages": len(pages[m])}
                   for m in wide),
                  key=lambda e: (-e["documents"], -e["placements"], e["md5"]))
    return kept, left, before - after


def groups_text(multi, singles):
    """'45 group graph(s); largest: …' for logs and the warning."""
    if not multi and not singles:
        return "nothing to graph"
    s = f"{len(multi):,} group graph(s)"
    if multi:
        s += f"; largest: {size_text(multi[0])}"
    if singles:
        s += (f"; plus documents on their own ({singles['lineages']:,}): "
              f"{size_text(singles)}")
    return s


def largest_of_groups(multi, singles):
    """The size the warning judges when one graph per group is made."""
    sizes = list(multi) + ([singles] if singles else [])
    return max(sizes, key=lambda s: (s["nodes"], s["links"])) if sizes \
        else {"nodes": 0, "links": 0, "documents": 0, "images": 0,
              "pages": 0}


def group_parts_text(multi, singles):
    """The largest group graph and the graph of documents on their own,
    each named, the large one(s) marked (build 2026-12-21g: the larger of
    the two used to be given alone, as "largest group graph")."""
    parts = []
    if multi:
        parts.append("largest group graph " + size_text(multi[0])
                     + (" (large)" if is_large(multi[0]) else ""))
    if singles:
        parts.append(f"documents on their own ({singles['lineages']:,}) "
                     + size_text(singles)
                     + (" (large)" if is_large(singles) else ""))
    return "; ".join(parts) if parts else "nothing to graph"


def suggestions(cc, scope, grouped, show_pages, over=None, groups=False):
    """What would make a large graph smaller, each with the size it would
    give (the other settings unchanged). With groups, sizes are those of
    the largest group graph."""
    def sz(sc, sp, n):
        if groups:
            return group_parts_text(*cc.groups(sc, grouped, sp, n))
        return size_text(cc.size(sc, grouped, sp, n))
    out = []
    if scope != "cross_document":
        out.append("Cross-document scope (images in 2 or more documents): "
                   + sz("cross_document", show_pages, over))
    if show_pages:
        out.append("Without page nodes: " + sz(scope, False, over))
    tries = [DEFAULT_WIDE] if over is None else (
        [max(2, over // 2)] if over > 2 else [])
    for n in tries:
        k = len(cc.wide(n, grouped))
        if k:
            out.append(f"Leave out images shared by more than {n} documents "
                       f"({k:,} image(s)): " + sz(scope, show_pages, n))
    if not groups:
        m, s1 = cc.groups(scope, grouped, show_pages, over)
        if len(m) + (1 if s1 else 0) > 1:
            out.append("One graph per group of documents that share images "
                       f"({len(m):,} group(s)): "
                       + group_parts_text(m, s1))
    out.append("Graph a smaller set of documents: Documents in a list")
    return out


def lineages_only_wide(rows, docs_only_wide, grouped):
    """How many documents had no other image in scope, counted as the live
    count counts them: a document and its prior versions as one when
    grouped (build 2026-12-10b: the pane said 350 where the screen said
    136, the 350 counting each prior version)."""
    if not grouped:
        return len(docs_only_wide)
    lin = {}
    for r in rows:
        lin.setdefault(r[13] if len(r) > 13 else r[0], set()).add(r[0])
    return sum(1 for docs in lin.values() if docs <= docs_only_wide)


# One graph, or one per group? (1.4.1, builds 2026-12-21d and f). Asked at
# Generate when the per-group option was left alone and the whole-case
# graph would be large. Build 2026-12-21f (user request): leaving out
# widely shared images is a separate choice in the same question, never
# made for the user; the figures follow it as it changes.
SCOPE_NAMES = {"all_placements": "All Placements",
               "cross_page": "Cross-Page",
               "cross_document": "Cross-Document"}


def group_plan(cc, scope, grouped, show_pages, over=None):
    """Sizes of both answers with one threshold (None: every image):
    {over, whole, multi, singles, graphs, largest, wide_images,
     whole_large, still_large, splits}."""
    whole = cc.size(scope, grouped, show_pages, over)
    m, s1 = cc.groups(scope, grouped, show_pages, over)
    largest = largest_of_groups(m, s1)
    graphs = len(m) + (1 if s1 else 0)
    return {"over": over, "whole": whole, "multi": m, "singles": s1,
            "graphs": graphs, "largest": largest,
            "wide_images": len(cc.wide(over, grouped)) if over else 0,
            "whole_large": is_large(whole), "still_large": is_large(largest),
            "group_large": bool(m) and is_large(m[0]),
            "singles_large": bool(s1) and is_large(s1),
            "splits": graphs > 1}


def group_offer(cc, scope, grouped, show_pages, over=None):
    """Whether to ask, for one scope: when the graph with the current
    settings would be large and one graph per group would split it, with
    the current threshold or (none being set) with DEFAULT_WIDE. Returns
    {scope, current (group_plan with the current settings), suggest_over,
    splits_only_with_threshold} or None. Nothing is changed for the user:
    the threshold in the question starts as set on the Graph screen."""
    cur = group_plan(cc, scope, grouped, show_pages, over)
    if not cur["whole_large"]:
        return None
    only_with = False
    if not cur["splits"]:
        if over is not None or not cc.wide(DEFAULT_WIDE, grouped):
            return None
        if not group_plan(cc, scope, grouped, show_pages,
                          DEFAULT_WIDE)["splits"]:
            return None
        only_with = True
    return {"scope": scope, "current": cur,
            "suggest_over": over or DEFAULT_WIDE,
            "splits_only_with_threshold": only_with}


def offer_intro(o):
    """The question's opening: the size with the current settings."""
    w = o["current"]["whole"]
    name = SCOPE_NAMES.get(o["scope"], o["scope"])
    s = (f"With the current settings, the whole-case {name} graph would "
         f"have about {w['nodes']:,} "
         f"nodes and {w['links']:,} links. That is more than a graph can "
         f"show quickly and clearly (about {LARGE_NODES:,} nodes or "
         f"{LARGE_LINKS:,} links).")
    if o["splits_only_with_threshold"]:
        s += (" With every image included, widely shared images such as "
              "logos link all the documents into one group; leaving them "
              "out below lets the case split into groups.")
    return s


WIDE_HINT = ("Logos, letterheads and stamps shared by many documents tie a "
             "case together and can hide the reuse that matters. This is the "
             "same setting as \"Widely shared images\" on the Graph screen; "
             "the images left out are listed in the graph.")


def wide_line(cc, n, grouped):
    """The live count beside the threshold in the question."""
    return "Leaves out " + cc.wide_text(n, grouped)[0] + "."


def per_group_text(p):
    """ONE GRAPH PER GROUP, for one plan."""
    if not p["splits"]:
        return ("Not available with these settings: the documents form a "
                "single group, so it would be the same graph as the whole "
                "case." + ("" if p["over"] else " Leaving out widely shared "
                           "images above may split it."))
    groups, s1 = p["multi"], p["singles"]
    s = f"{p['graphs']:,} graphs: {len(groups):,} group(s) of documents " \
        f"that share images"
    if groups:
        g = groups[0]
        s += (f" (the largest about {g['nodes']:,} nodes and "
              f"{g['links']:,} links)")
    if s1:
        s += (f", and one graph of the {s1['lineages']:,} document(s) that "
              f"share no image with another document (about "
              f"{s1['nodes']:,} nodes and {s1['links']:,} links)")
    s += (". An index page lists every group and finds the group of any "
          "document by name or path. "
          + ("Apart from the images left out, no" if p["over"] else "No")
          + " image links two groups, so no other link between documents "
          "is lost.")
    big = [t for t, on in (("the largest group graph", p["group_large"]),
                           ("the graph of documents on their own",
                            p["singles_large"])) if on]
    if big:
        s += (" " + (" and ".join(big)).capitalize()
              + (" would be large" if len(big) == 1 else " would both be "
                 "large")
              + "; the next message suggests ways to make "
              + ("it" if len(big) == 1 else "them") + " smaller.")
    return s


def whole_text(p):
    """ONE GRAPH FOR THE WHOLE CASE, for one plan."""
    w = p["whole"]
    s = (f"About {w['nodes']:,} nodes and {w['links']:,} links. Everything "
         f"is in one place, so one filter or saved view covers the whole "
         f"case.")
    s += (" It will be slow to open and hard to read." if p["whole_large"]
          else " At this size it should open and read reasonably well.")
    return s


OFFER_FOOTER = ("Your answer sets \"One graph per group of documents that "
                "share images\" and \"Widely shared images\" on the Graph "
                "screen. Once the per-group option has been set, by you or "
                "by this answer, this question is not asked again.")


def offer_text(o, p=None):
    """The whole question as text (for logs and tests), for plan p (the
    current settings by default)."""
    p = p or o["current"]
    return "\n\n".join([
        offer_intro(o),
        ("LEAVE OUT WIDELY SHARED IMAGES: "
         + (f"on, more than {p['over']} documents ({p['wide_images']:,} "
            f"image(s))" if p["over"] else "off (every image included)")),
        "ONE GRAPH PER GROUP (recommended)\n" + per_group_text(p),
        "ONE GRAPH FOR THE WHOLE CASE\n" + whole_text(p),
        OFFER_FOOTER])


def offer_log(o, p, choice):
    """One line for the Generation Log and the session log: counts only."""
    return (f"One graph or one per group: {choice}. "
            + (f"Leaving out images shared by more than {p['over']} "
               f"documents ({p['wide_images']:,} image(s))" if p["over"]
               else "Every image included")
            + f". Whole case {size_text(p['whole'])}; per group "
            f"{p['graphs']:,} graph(s): "
            + group_parts_text(p["multi"], p["singles"])
            + (f" (asked with: {size_text(o['current']['whole'])})"
               if p["over"] != o["current"]["over"] else ""))
