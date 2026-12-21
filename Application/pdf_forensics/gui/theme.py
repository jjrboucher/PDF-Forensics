"""
Adobe Acrobat-inspired theme constants for the GUI.
"""

import sys


# Color palette
BG_DARK     = "#1B1B1B"
BG_PANEL    = "#252525"
BG_INPUT    = "#363636"
BG_HOVER    = "#3A3A3A"
BORDER      = "#3D3D3D"
TEXT_PRIM   = "#F0F0F0"
TEXT_SEC    = "#A8A8A8"
TEXT_DIM    = "#7A7A7A"
ACCENT      = "#ED1C24"
ACCENT_HVR  = "#FA0F00"
ACCENT_PRSS = "#B30B00"
SUCCESS     = "#4CAF50"
WARN        = "#F0A030"   # amber: a setting changed from its default

# Font family
if sys.platform == "win32":
    FONT_FAMILY = "Segoe UI"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
else:
    FONT_FAMILY = "DejaVu Sans"

FONT_BASE     = (FONT_FAMILY, 10)
FONT_BOLD     = (FONT_FAMILY, 10, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 9)
FONT_SECTION  = (FONT_FAMILY, 11, "bold")


def apply_theme(style):
    """Apply the Adobe-inspired theme to a ttk.Style instance."""
    style.theme_use("clam")
    style.configure(".", background=BG_DARK, foreground=TEXT_PRIM,
                    fieldbackground=BG_INPUT, font=FONT_BASE,
                    borderwidth=0, focuscolor=ACCENT)
    style.configure("TFrame", background=BG_DARK)
    style.configure("Panel.TFrame", background=BG_PANEL)
    style.configure("TLabel", background=BG_DARK,
                    foreground=TEXT_PRIM, font=FONT_BASE)
    style.configure("Panel.TLabel", background=BG_PANEL,
                    foreground=TEXT_PRIM, font=FONT_BASE)
    style.configure("Section.TLabel", background=BG_PANEL,
                    foreground=TEXT_SEC, font=FONT_SECTION)
    style.configure("Hint.TLabel", background=BG_PANEL,
                    foreground=TEXT_DIM, font=FONT_SUBTITLE)
    style.configure("Status.TLabel", background=BG_DARK,
                    foreground=TEXT_SEC, font=FONT_SUBTITLE)
    style.configure("TEntry", fieldbackground=BG_INPUT,
                    foreground=TEXT_PRIM, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER,
                    insertcolor=TEXT_PRIM, padding=6)
    style.map("TEntry",
              bordercolor=[("focus", ACCENT)],
              lightcolor=[("focus", ACCENT)],
              darkcolor=[("focus", ACCENT)])
    style.configure("TButton", background=BG_INPUT, foreground=TEXT_PRIM,
                    bordercolor=BORDER, lightcolor=BG_INPUT,
                    darkcolor=BG_INPUT, focusthickness=0,
                    padding=(14, 8), font=FONT_BASE, relief="flat")
    style.map("TButton",
              background=[("active", BG_HOVER), ("pressed", BG_DARK)],
              bordercolor=[("active", ACCENT)],
              foreground=[("disabled", TEXT_DIM)])
    style.configure("Accent.TButton", background=ACCENT,
                    foreground="#FFFFFF", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT,
                    padding=(20, 10), font=FONT_BOLD, relief="flat")
    style.map("Accent.TButton",
              background=[("active", ACCENT_HVR),
                          ("pressed", ACCENT_PRSS),
                          ("disabled", "#5A2020")],
              foreground=[("disabled", "#A89090")])
    style.configure("Danger.TButton", background=BG_INPUT,
                    foreground="#E68080", bordercolor=BORDER,
                    lightcolor=BG_INPUT, darkcolor=BG_INPUT,
                    padding=(14, 8), font=FONT_BASE, relief="flat")
    style.map("Danger.TButton",
              background=[("active", "#3A2222"), ("pressed", BG_DARK)],
              bordercolor=[("active", ACCENT)])
    style.configure("Menu.TButton", background=BG_PANEL,
                    foreground=TEXT_PRIM, bordercolor=BORDER,
                    lightcolor=BG_PANEL, darkcolor=BG_PANEL,
                    padding=(20, 18), font=(FONT_FAMILY, 12, "bold"),
                    relief="flat")
    style.map("Menu.TButton",
              background=[("active", BG_HOVER), ("pressed", BG_DARK)],
              bordercolor=[("active", ACCENT)])
    style.configure("TCheckbutton", background=BG_PANEL,
                    foreground=TEXT_PRIM, indicatorcolor=BG_INPUT,
                    focuscolor=ACCENT, font=FONT_BASE, padding=4)
    style.map("TCheckbutton",
              indicatorcolor=[("disabled", "#2A2A2A"),
                              ("selected", ACCENT),
                              ("active", BG_HOVER)],
              foreground=[("disabled", "#555555")],
              background=[("active", BG_PANEL)])
    # Drop-down lists (the parallel-workers choice) match the entries.
    style.configure("TCombobox", fieldbackground=BG_INPUT,
                    background=BG_INPUT, foreground=TEXT_PRIM,
                    arrowcolor=TEXT_PRIM, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=4)
    style.map("TCombobox",
              fieldbackground=[("readonly", BG_INPUT),
                               ("disabled", "#2A2A2A")],
              foreground=[("disabled", "#555555"), ("readonly", TEXT_PRIM)],
              selectbackground=[("readonly", BG_INPUT)],
              selectforeground=[("readonly", TEXT_PRIM)],
              bordercolor=[("focus", ACCENT)])
    # Number fields (build 2026-12-10: the widely-shared threshold).
    style.configure("TSpinbox", fieldbackground=BG_INPUT,
                    background=BG_INPUT, foreground=TEXT_PRIM,
                    arrowcolor=TEXT_PRIM, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER,
                    insertcolor=TEXT_PRIM, padding=3)
    style.map("TSpinbox",
              fieldbackground=[("disabled", "#2A2A2A")],
              foreground=[("disabled", "#555555")],
              bordercolor=[("focus", ACCENT)])
    # A combobox whose value is not the recommended default (amber).
    style.configure("Warn.TCombobox", fieldbackground=BG_INPUT,
                    background=BG_INPUT, foreground=WARN,
                    arrowcolor=WARN, bordercolor=WARN,
                    lightcolor=WARN, darkcolor=WARN, padding=4)
    style.map("Warn.TCombobox",
              fieldbackground=[("readonly", BG_INPUT),
                               ("disabled", "#2A2A2A")],
              foreground=[("disabled", "#555555"), ("readonly", WARN)],
              selectbackground=[("readonly", BG_INPUT)],
              selectforeground=[("readonly", WARN)])
    try:                                   # the list that drops down
        master = style.master
        master.option_add("*TCombobox*Listbox.background", BG_INPUT)
        master.option_add("*TCombobox*Listbox.foreground", TEXT_PRIM)
        master.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        master.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
    except Exception:
        pass
    # Radio buttons match the checkboxes. Without their own style they
    # fall back to Tk's default, which paints a light box behind the label
    # when focused or hovered.
    style.configure("TRadiobutton", background=BG_PANEL,
                    foreground=TEXT_PRIM, indicatorcolor=BG_INPUT,
                    focuscolor=ACCENT, font=FONT_BASE, padding=4)
    style.map("TRadiobutton",
              indicatorcolor=[("disabled", "#2A2A2A"),
                              ("selected", ACCENT),
                              ("active", BG_HOVER)],
              foreground=[("disabled", "#555555"),
                          ("active", TEXT_PRIM)],
              background=[("active", BG_PANEL), ("focus", BG_PANEL),
                          ("selected", BG_PANEL), ("!active", BG_PANEL)])
