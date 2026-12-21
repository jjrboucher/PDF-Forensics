"""
Tcl/Tk version differences (1.4.0, build 2026-12-08).

Tcl 9 is always built with threads and no longer has the variable
tcl_platform(threaded); CPython's own _tkinter assumes threads for Tcl 9 and
later. Python 3.14 on Windows ships Tcl/Tk 9.0, where reading that variable
fails. The application took the failure to mean "no threads" and ran each
job on the window's own thread, so the window could not redraw until the job
was over (build 2026-11-24d: analysis appeared frozen at "Starting").
"""


def tcl_version(tkapp):
    """The Tcl patch level, e.g. '9.0.3', or '' if it cannot be read."""
    try:
        return str(tkapp.call("info", "patchlevel"))
    except Exception:
        return ""


def tcl_is_threaded(tkapp):
    """True when Tcl calls may come from threads other than the window's:
    always for Tcl 9 and later; for Tcl 8, when tcl_platform(threaded) is
    set."""
    ver = tcl_version(tkapp)
    try:
        if int(ver.split(".")[0]) >= 9:
            return True
    except (ValueError, IndexError):
        pass
    try:
        return bool(tkapp.getboolean(
            tkapp.call("set", "tcl_platform(threaded)")))
    except Exception:
        return False


def tk_versions_text():
    """'Tcl/Tk 9.0.3 (threads)' for the log headers, when tkinter has been
    loaded (the window), or '' (command line)."""
    import sys
    tk = sys.modules.get("tkinter")
    root = getattr(tk, "_default_root", None) if tk else None
    if root is None:
        return ""
    app = root.tk
    ver = tcl_version(app) or str(getattr(tk, "TclVersion", ""))
    return (f"Tcl/Tk {ver} ("
            f"{'threads' if tcl_is_threaded(app) else 'no threads'})")
