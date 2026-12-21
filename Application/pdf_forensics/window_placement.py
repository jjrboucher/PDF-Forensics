"""Where a screen of the GUI goes (1.4.1, build 2026-12-18d).

The window is sized and placed inside the desktop's work area, the part of
the screen not covered by the Windows taskbar (or another system bar), with
room left for the window's title bar and borders, which Tk's geometry does
not include. Before, the height was clamped to the screen height less 80
pixels and the title bar was not counted, so on a 1080-pixel screen the
reports screen's status bar ran under the taskbar.
"""

# Title bar and borders, in pixels, when they cannot be measured (Windows
# 10/11 at 100 %: a 31-pixel title bar plus a 1-pixel border, rounded up).
DEFAULT_CHROME = 40
# Space kept free between the window and the edge of the work area.
MARGIN = 8


def work_area(root):
    """(left, top, right, bottom) of the desktop work area. On Windows the
    system's own value (SPI_GETWORKAREA, the primary monitor less the
    taskbar); elsewhere the screen less 80 pixels at the bottom for a dock
    or panel."""
    try:
        import sys
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(
                    0x0030, 0, ctypes.byref(r), 0):
                if r.right > r.left and r.bottom > r.top:
                    return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 80


def chrome_height(root):
    """Height of the title bar and borders: measured once the window is
    shown (the client area's top less the frame's top, plus the bottom
    border, taken as the side border), otherwise DEFAULT_CHROME."""
    try:
        root.update_idletasks()
        if root.winfo_ismapped():
            title = root.winfo_rooty() - root.winfo_y()
            side = root.winfo_rootx() - root.winfo_x()
            if 0 < title < 100 and 0 <= side < 30:
                return title + side
    except Exception:
        pass
    return DEFAULT_CHROME


def fit(w, h, area, chrome=DEFAULT_CHROME, margin=MARGIN):
    """(w, h, x, y) for a client area of w x h in the work area: clamped so
    the whole window, title bar included, fits with a margin; centred
    across; a quarter of the free height above it (biased to the top)."""
    left, top, right, bottom = area
    aw, ah = right - left, bottom - top
    w = max(200, min(w, aw - 2 * margin))
    h = max(200, min(h, ah - chrome - 2 * margin))
    x = left + max(0, (aw - w) // 2)
    free = ah - chrome - h
    y = top + max(margin, free // 4)
    # never below the work area's bottom
    y = min(y, bottom - margin - chrome - h)
    return w, h, max(left, x), max(top, y)
