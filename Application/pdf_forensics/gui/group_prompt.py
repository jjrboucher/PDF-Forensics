"""The question asked at Generate when a whole-case graph would be large
(1.4.1, builds 2026-12-21d and f): one graph per group, or one graph for
the whole case, and, as a separate choice, whether to leave out widely
shared images. The threshold starts as set on the Graph screen; the
figures of both answers follow it as it changes."""

import tkinter as tk
from tkinter import ttk

from pdf_forensics.gui.theme import *
from pdf_forensics.graph import sizing as _gsz

PER_GROUP, WHOLE, CANCEL = 0, 1, 2


def _int_or_none(v):
    try:
        n = int(str(v).strip())
    except ValueError:
        return None
    return n if n >= 2 else None


def ask_group_choice(parent, offer, plan_for, wide_line_for,
                     start_on=False, start_n=_gsz.DEFAULT_WIDE, width=620):
    """Show the question; returns (answer, leave_out_over or None).
    plan_for(n) -> sizing.group_plan for threshold n (None: every image);
    wide_line_for(n) -> the count line for threshold n."""
    result = {"answer": CANCEL, "over": None}
    plans = {}

    def plan(n):
        if n not in plans:
            plans[n] = plan_for(n)
        return plans[n]

    win = tk.Toplevel(parent)
    win.title("Large graph: one graph, or one per group?")
    win.configure(bg=BG_PANEL)
    win.transient(parent)
    win.resizable(False, False)
    body = tk.Frame(win, bg=BG_PANEL, padx=18, pady=14)
    body.pack(fill="both", expand=True)

    def label(text="", bold=False, fg=TEXT_PRIM, var=None, pady=(0, 8)):
        w = tk.Label(body, text=text, textvariable=var, bg=BG_PANEL, fg=fg,
                     font=FONT_BOLD if bold else FONT_BASE,
                     wraplength=width, justify="left", anchor="w")
        w.pack(anchor="w", fill="x", pady=pady)
        return w

    tk.Label(body, text="Large graph: one graph, or one per group?",
             bg=BG_PANEL, fg=TEXT_PRIM, font=FONT_SECTION,
             anchor="w").pack(anchor="w", pady=(0, 8))
    label(_gsz.offer_intro(offer))

    # Widely shared images: the same setting as on the Graph screen
    label("LEAVE OUT WIDELY SHARED IMAGES (a separate choice)", bold=True,
          pady=(0, 2))
    on_var = tk.BooleanVar(value=bool(start_on))
    n_var = tk.StringVar(value=str(start_n))
    row = tk.Frame(body, bg=BG_PANEL)
    row.pack(anchor="w", pady=(0, 2))
    ttk.Checkbutton(row, text="Leave out images shared by more than",
                    variable=on_var).pack(side="left")
    spin = ttk.Spinbox(row, from_=2, to=1000000, increment=1, width=6,
                       textvariable=n_var)
    spin.pack(side="left", padx=(4, 4))
    ttk.Label(row, text="documents", style="Panel.TLabel").pack(side="left")
    wide_var = tk.StringVar()
    label(var=wide_var, fg=TEXT_SEC, pady=(0, 2))
    label(_gsz.WIDE_HINT, fg=TEXT_SEC)

    label("ONE GRAPH PER GROUP (recommended)", bold=True, pady=(0, 2))
    group_var = tk.StringVar()
    label(var=group_var)
    label("ONE GRAPH FOR THE WHOLE CASE", bold=True, pady=(0, 2))
    whole_var = tk.StringVar()
    label(var=whole_var)
    label(_gsz.OFFER_FOOTER, fg=TEXT_SEC)

    btns = tk.Frame(body, bg=BG_PANEL)
    btns.pack(anchor="e", pady=(6, 0))

    def current_over():
        """(ok, n): n the threshold in force, None for every image."""
        if not on_var.get():
            return True, None
        n = _int_or_none(n_var.get())
        return (n is not None), n

    def choose(i):
        ok, n = current_over()
        if i != CANCEL:
            if not ok or (i == PER_GROUP and not plan(n)["splits"]):
                return
        result["answer"], result["over"] = i, n
        win.destroy()

    b_group = ttk.Button(btns, text="One graph per group",
                         style="Accent.TButton",
                         command=lambda: choose(PER_GROUP))
    b_group.pack(side="left")
    b_whole = ttk.Button(btns, text="One graph for the whole case",
                         command=lambda: choose(WHOLE))
    b_whole.pack(side="left", padx=(8, 0))
    ttk.Button(btns, text="Cancel",
               command=lambda: choose(CANCEL)).pack(side="left", padx=(8, 0))

    pending = {"after": None}

    def refresh(*_):
        pending["after"] = None
        ok, n = current_over()
        spin.state(["!disabled"] if on_var.get() else ["disabled"])
        if not ok:
            wide_var.set("Enter a whole number of documents, 2 or more.")
            group_var.set("")
            whole_var.set("")
            b_group.state(["disabled"])
            b_whole.state(["disabled"])
            return
        wide_var.set(wide_line_for(n) if n else
                     "Off: every image is included.")
        p = plan(n)
        group_var.set(_gsz.per_group_text(p))
        whole_var.set(_gsz.whole_text(p))
        b_group.state(["!disabled"] if p["splits"] else ["disabled"])
        b_whole.state(["!disabled"])

    def schedule(*_):
        if pending["after"]:
            win.after_cancel(pending["after"])
        pending["after"] = win.after(250, refresh)
    on_var.trace_add("write", lambda *_: refresh())
    n_var.trace_add("write", schedule)
    refresh()

    def default_answer(_e=None):
        ok, n = current_over()
        if ok and plan(n)["splits"]:
            choose(PER_GROUP)
        elif ok:
            choose(WHOLE)
    win.bind("<Return>", default_answer)
    win.bind("<Escape>", lambda e: choose(CANCEL))
    win.protocol("WM_DELETE_WINDOW", lambda: choose(CANCEL))

    win.update_idletasks()
    try:
        from pdf_forensics.window_placement import work_area
        ax, ay, ar, ab = work_area(parent)
    except Exception:
        ax, ay = 0, 0
        ar, ab = win.winfo_screenwidth(), win.winfo_screenheight() - 80
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    py = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    win.geometry(f"+{max(ax, min(px, ar - w))}+{max(ay, min(py, ab - h - 40))}")
    (b_group if plan(current_over()[1])["splits"] else b_whole).focus_set()
    win.grab_set()
    parent.wait_window(win)
    return result["answer"], result["over"]
