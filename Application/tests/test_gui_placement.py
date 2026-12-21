"""1.4.1 (build 2026-12-18d): each screen fits inside the desktop work area,
title bar included, so its status bar is not under the Windows taskbar.
Pure arithmetic; no display needed."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pdf_forensics.window_placement import fit, DEFAULT_CHROME, MARGIN  # noqa


class Fit(unittest.TestCase):
    def check_inside(self, area, w, h, chrome=DEFAULT_CHROME):
        W, H, x, y = fit(w, h, area, chrome)
        left, top, right, bottom = area
        self.assertGreaterEqual(x, left)
        self.assertGreaterEqual(y, top)
        self.assertLessEqual(x + W, right)
        # the whole window, title bar and borders included
        self.assertLessEqual(y + chrome + H, bottom - MARGIN)
        return W, H, x, y

    def test_1080_with_bottom_taskbar(self):
        # the reports screen asks for 1180 x 1030
        W, H, x, y = self.check_inside((0, 0, 1920, 1032), 1180, 1030)
        self.assertEqual(W, 1180)
        self.assertEqual(H, 1032 - DEFAULT_CHROME - 2 * MARGIN)

    def test_taskbar_at_top_or_left(self):
        self.check_inside((0, 48, 1920, 1080), 1180, 1030)
        self.check_inside((62, 0, 1920, 1080), 1180, 1030)

    def test_small_laptop(self):
        W, H, x, y = self.check_inside((0, 0, 1366, 728), 1200, 990)
        self.assertLessEqual(W, 1366)

    def test_room_to_spare(self):
        # a 1440-pixel-high screen: the asked size, a quarter of the free
        # height above it
        W, H, x, y = self.check_inside((0, 0, 2560, 1392), 780, 620)
        self.assertEqual((W, H), (780, 620))
        self.assertEqual(y, (1392 - DEFAULT_CHROME - 620) // 4)

    def test_measured_chrome(self):
        self.check_inside((0, 0, 1920, 1032), 1180, 1030, chrome=52)


if __name__ == "__main__":
    unittest.main()
