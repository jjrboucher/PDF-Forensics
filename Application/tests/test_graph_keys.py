"""Characters vis-network uses for keyboard navigation (+ = - _ [ ] arrows,
Page Up/Down) can be typed in the graph's filter and search boxes.

Build 2026-12-21c tried a guard on the document; it did not work (user
report): vis-network's keycharm listens on the window in the capture
phase, before any listener of the page, and cancels those keys. Build
2026-12-21e makes the graph with keyboard.bindToWindow false, so keycharm
listens on the graph's own frame, and gives the frame the focus when it is
clicked. Checked in headless Chrome with a stand-in that models keycharm
(capture phase, preventDefault on bound keys) on a user's graph page: with
the 21c guard "a_b+c-d=e[f]g" came out "abcdefg" in all six search boxes
(36 keys taken by the graph); with the fix all six hold the full text, no
key reaches the graph while typing, and after a click on the graph the
four keys tried all zoom or pan."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


class Keys(unittest.TestCase):
    def test_keys_bound_to_the_graph(self):
        from pdf_forensics.graph import visualization
        src = open(visualization.__file__, encoding="utf-8").read()
        self.assertIn('"keyboard": {"enabled": true, "bindToWindow": false}',
                      src)
        self.assertNotIn('"keyboard": true', src)

    def test_click_focuses_graph_and_old_guard_gone(self):
        from pdf_forensics.graph import layout_ui
        src = open(layout_ui.__file__, encoding="utf-8").read()
        self.assertIn("network.canvas.frame", src)
        self.assertIn('frame.addEventListener("pointerdown"', src)
        self.assertIn("frame.focus({ preventScroll: true })", src)
        self.assertNotIn('["keydown", "keypress", "keyup"].forEach', src)


if __name__ == "__main__":
    unittest.main()
