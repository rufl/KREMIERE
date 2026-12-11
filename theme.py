"""Shared native launcher styling; original Kremiere theme."""

def apply_theme(root):
    from tkinter import ttk, font
    root.configure(bg="#202124")
    families = set(font.families(root))
    family = next((name for name in ("Source Sans 3", "Segoe UI", "Noto Sans", "Arial") if name in families), "TkDefaultFont")
    font.nametofont("TkDefaultFont").configure(family=family, size=11)
    style = ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame", background="#202124")
    style.configure("Card.TFrame", background="#2b2d31")
    style.configure("TLabel", background="#202124", foreground="#e8eaed", font=(family, 11))
    style.configure("Title.TLabel", font=(family, 25), foreground="#ffffff")
    style.configure("Muted.TLabel", foreground="#b1b5bc")
    style.configure("Status.TLabel", foreground="#9ac6ff")
    style.configure("TButton", padding=(13, 9), font=(family, 11), background="#3a3e45", foreground="#ffffff")
    style.map("TButton", background=[("active", "#4a505b"), ("disabled", "#303238")], foreground=[("disabled", "#737984")])
    style.configure("Primary.TButton", background="#2864b4")
    style.configure("TEntry", fieldbackground="#17191d", foreground="#f1f3f4", insertcolor="white", padding=7)
    style.configure("TCheckbutton", background="#202124", foreground="#e8eaed")
    style.map("TCheckbutton", background=[("active", "#202124")], foreground=[("disabled", "#737984")])
    return family
