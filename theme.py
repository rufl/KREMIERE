"""Shared native launcher styling; original Kremiere theme.

Colors mirror native_appearance.PREMIERE tokens (Premiere 26 darkest greys,
measured by FilmCraft) so the launcher and patched Kdenlive use one skin.
"""

# Premiere-dark tokens, hex form of native_appearance RGB values.
BG = "#1d1d1d"
CARD = "#202020"
FIELD = "#0e0e0e"
HOVER = "#2c2c2c"
BUTTON = "#2a2a2a"
PRESSED = "#3a3a3a"
BORDER = "#303030"
TEXT = "#d1d1d1"
TEXT_DIM = "#b0b0b0"
TEXT_FAINT = "#6e6e6e"
ACCENT = "#2f6bdf"
ACCENT_HOVER = "#3f7ce8"
LINK = "#4096f3"
WHITE = "#ffffff"


def apply_theme(root):
    from tkinter import ttk, font
    root.configure(bg=BG)
    families = set(font.families(root))
    family = next((name for name in ("Source Sans 3", "Segoe UI", "Noto Sans", "Arial") if name in families), "TkDefaultFont")
    font.nametofont("TkDefaultFont").configure(family=family, size=11)
    style = ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT, font=(family, 11))
    style.configure("Title.TLabel", font=(family, 25), foreground=WHITE)
    style.configure("Muted.TLabel", foreground=TEXT_DIM)
    style.configure("Status.TLabel", foreground=LINK)
    style.configure("TButton", padding=(13, 9), font=(family, 11), background=BUTTON, foreground=TEXT)
    style.map("TButton", background=[("active", PRESSED), ("pressed", PRESSED), ("disabled", BG)],
              foreground=[("disabled", TEXT_FAINT)])
    style.configure("Primary.TButton", background=ACCENT, foreground=WHITE)
    style.map("Primary.TButton", background=[("active", ACCENT_HOVER), ("pressed", ACCENT_HOVER), ("disabled", BG)],
              foreground=[("disabled", TEXT_FAINT)])
    style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=WHITE, padding=7)
    style.configure("TCombobox", fieldbackground=FIELD, foreground=TEXT, padding=5)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
    style.configure("TCheckbutton", background=BG, foreground=TEXT)
    style.map("TCheckbutton", background=[("active", BG), ("disabled", BG)],
              foreground=[("disabled", TEXT_FAINT)])
    style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=BORDER, thickness=8)
    return family
