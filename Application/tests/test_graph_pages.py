"""Pages on links instead of page nodes (1.4.0, build 2026-12-09). By
default each document links straight to its images, one link per document
and image, labelled with the pages ("p.3, 7, 12"); "Show pages as separate
nodes" gives the 1.3.0 layout. Synthetic rows only."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import networkx  # noqa: F401
    HAVE_NX = True
except ImportError:
    HAVE_NX = False


def row(aid, name, page_id, page_no, label, md5, risk=0, src=None,
        ver=None):
    return (aid, name, page_id, page_no, 1, label, md5, "png", 10, 10, risk,
            src, ver, src if src is not None else aid)


ROWS = [
    # A: the logo on pages 1, 2, 3, 4, 5 and a photo on page 2
    *[row(1, "A.pdf", 10 + p, p, "Im0", "logo") for p in range(1, 6)],
    row(1, "A.pdf", 12, 2, "Im1", "photo"),
    # B: the logo on page 1
    row(2, "B.pdf", 21, 1, "Im0", "logo"),
    # A's prior version 1: the photo on page 2
    row(3, "A.pdf", 32, 2, "Im1", "photo", src=1, ver=1),
]


@unittest.skipUnless(HAVE_NX, "networkx not installed")
class PagesTests(unittest.TestCase):
    def test_default_links_documents_to_images(self):
        from pdf_forensics.graph.builder import build_graph
        G = build_graph(ROWS, {})
        self.assertFalse([n for n in G if str(n).startswith("page_")])
        self.assertEqual(sorted(n for n in G if str(n).startswith("doc_")),
                         ["doc_1", "doc_2", "doc_3"])
        e = G.edges["doc_1", "img_logo"]
        self.assertEqual(e["label"], "p.1, 2, 3, 4 +1")
        self.assertEqual(e["pages"], [1, 2, 3, 4, 5])
        self.assertEqual(e["title"], "Im0 on pages 1, 2, 3, 4, 5")
        self.assertFalse(e["dashes"])
        v = G.edges["doc_3", "img_photo"]
        self.assertEqual(v["label"], "p.2")
        self.assertEqual(v["title"], "Im1 on page 2 (prior version 1)")
        self.assertTrue(v["dashes"])
        self.assertEqual(G.number_of_edges(), 4)     # one per doc and image
        # image classification is the same in both layouts
        self.assertTrue(G.nodes["img_logo"]["is_cross_doc"])
        self.assertTrue(G.nodes["img_photo"]["is_version_reuse"])

    def test_show_pages_is_the_130_layout(self):
        from pdf_forensics.graph.builder import build_graph
        G = build_graph(ROWS, {}, show_pages=True)
        pages = [n for n in G if str(n).startswith("page_")]
        self.assertEqual(len(pages), 7)
        self.assertFalse(G.has_edge("doc_1", "img_logo"))
        self.assertTrue(G.has_edge("doc_1", "page_11"))
        self.assertTrue(G.has_edge("page_11", "img_logo"))

    def test_document_family(self):
        """Every document knows its current version (build 2026-12-09d),
        so "exclude this document and all its versions" works whether or
        not versions are grouped."""
        from pdf_forensics.graph.builder import build_document_metadata
        meta = build_document_metadata(ROWS)
        self.assertEqual(meta[3]["family"], 1)      # A's prior version
        self.assertEqual(meta[1]["family"], 1)
        self.assertEqual(meta[2]["family"], 2)
        ungrouped = [r[:13] + (r[0],) for r in ROWS]
        self.assertEqual(build_document_metadata(ungrouped)[3]["family"], 1)

    def test_pages_text(self):
        from pdf_forensics.graph.builder import _pages_text
        self.assertEqual(_pages_text([3]), "p.3")
        self.assertEqual(_pages_text([12, 3, 7]), "p.3, 7, 12")
        self.assertEqual(_pages_text(range(1, 10)), "p.1, 2, 3, 4 +5")


if __name__ == "__main__":
    unittest.main()
