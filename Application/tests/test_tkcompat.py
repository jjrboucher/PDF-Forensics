"""Tcl 9 is always threaded and has no tcl_platform(threaded) (Python 3.14
on Windows ships Tcl/Tk 9.0). Build 2026-11-24d read the missing variable as
"no threads" and ran jobs on the window's thread, which froze the window."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_forensics.tkcompat import tcl_is_threaded, tcl_version  # noqa


class FakeTk:
    def __init__(self, patchlevel, threaded_var):
        self.patchlevel, self.threaded_var = patchlevel, threaded_var

    def call(self, *args):
        if args == ("info", "patchlevel"):
            if self.patchlevel is None:
                raise RuntimeError("no Tcl")
            return self.patchlevel
        if args == ("set", "tcl_platform(threaded)"):
            if self.threaded_var is None:
                raise RuntimeError('can\'t read "tcl_platform(threaded)": '
                                   'no such element in array')
            return self.threaded_var
        raise AssertionError(args)

    def getboolean(self, v):
        return v in ("1", 1, True, "true")


class TkCompatTests(unittest.TestCase):
    def test_tcl9_without_variable_is_threaded(self):
        self.assertTrue(tcl_is_threaded(FakeTk("9.0.3", None)))

    def test_tcl86(self):
        self.assertTrue(tcl_is_threaded(FakeTk("8.6.15", "1")))
        self.assertFalse(tcl_is_threaded(FakeTk("8.6.15", None)))
        self.assertFalse(tcl_is_threaded(FakeTk("8.6.15", "0")))

    def test_unreadable_version(self):
        self.assertEqual(tcl_version(FakeTk(None, "1")), "")
        self.assertTrue(tcl_is_threaded(FakeTk(None, "1")))
        self.assertFalse(tcl_is_threaded(FakeTk(None, None)))

    def test_real_tkinter_if_present(self):
        try:
            import tkinter
            r = tkinter.Tcl()
        except Exception:
            self.skipTest("tkinter not available")
        ver = tcl_version(r.tk)
        self.assertTrue(ver[:1].isdigit())
        if int(ver.split(".")[0]) >= 9:
            self.assertTrue(tcl_is_threaded(r.tk))


if __name__ == "__main__":
    unittest.main()
