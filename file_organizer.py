"""
File Organizer - moves files into category folders after showing a preview and
asking for confirmation. Windows desktop app (tkinter), runs as administrator.
"""
import ctypes
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP_NAME = "File Organizer"

CATEGORIES = {
    "Documents": {".doc", ".docx", ".pdf", ".txt", ".rtf", ".odt", ".xls", ".xlsx",
                  ".csv", ".ppt", ".pptx", ".md", ".epub"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff",
               ".ico", ".heic", ".raw"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".iso"},
    "Installers": {".exe", ".msi", ".msix", ".appx", ".dmg", ".apk"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".cs",
             ".go", ".rs", ".json", ".xml", ".yml", ".yaml", ".ps1", ".bat", ".sh", ".sql"},
}
OTHER = "Other"
LOG_NAME = ".file_organizer_last_run.json"

# Never touch these (they break things if moved).
PROTECTED_NAMES = {"desktop.ini", "thumbs.db", LOG_NAME.lower()}
PROTECTED_ROOTS = ("c:\\windows", "c:\\program files", "c:\\program files (x86)",
                   "c:\\programdata")


def category_for(path: Path) -> str:
    ext = path.suffix.lower()
    for cat, exts in CATEGORIES.items():
        if ext in exts:
            return cat
    return OTHER


def is_protected_folder(folder: Path) -> bool:
    p = str(folder.resolve()).lower().rstrip("\\/")
    if len(p) <= 3:  # drive root such as C:\
        return True
    return any(p == r or p.startswith(r + "\\") for r in PROTECTED_ROOTS)


def unique_destination(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix, n = dest.stem, dest.suffix, 1
    while True:
        cand = dest.with_name(f"{stem} ({n}){suffix}")
        if not cand.exists():
            return cand
        n += 1


def build_plan(folder: Path, include_subfolders: bool = False):
    """Return list of (source, destination) moves. Nothing is moved here."""
    folder = Path(folder)
    category_dirs = set(CATEGORIES) | {OTHER}
    plan = []
    reserved = set()
    iterator = folder.rglob("*") if include_subfolders else folder.iterdir()
    for item in iterator:
        try:
            if not item.is_file() or item.is_symlink():
                continue
            if item.name.lower() in PROTECTED_NAMES:
                continue
            rel_parts = item.relative_to(folder).parts
            # Skip files already inside a category folder at top level.
            if rel_parts[0] in category_dirs:
                continue
            if _is_hidden_or_system(item):
                continue
            dest = folder / category_for(item) / item.name
            dest = unique_destination(dest)
            while dest in reserved:  # two sources with the same name
                dest = unique_destination(dest.with_name(dest.stem + "_" + dest.suffix))
            reserved.add(dest)
            plan.append((item, dest))
        except (OSError, ValueError):
            continue
    return plan


def _is_hidden_or_system(p: Path) -> bool:
    if p.name.startswith("."):
        return True
    if os.name == "nt":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(p))
            return attrs != -1 and bool(attrs & (0x2 | 0x4))  # hidden | system
        except Exception:
            return False
    return False


def new_folders_needed(plan):
    """Category folders in the plan that do not exist yet (sorted, unique)."""
    return sorted({dst.parent for _, dst in plan if not dst.parent.exists()},
                  key=lambda p: p.name)


def execute_plan(folder: Path, plan, progress=None):
    """Perform the moves, write an undo log. Returns (moved, errors)."""
    moved, errors = [], []
    for i, (src, dst) in enumerate(plan, 1):
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            moved.append((str(src), str(dst)))
        except Exception as e:  # keep going, report at the end
            errors.append((str(src), str(e)))
        if progress:
            progress(i, len(plan))
    log = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "moves": moved}
    (Path(folder) / LOG_NAME).write_text(json.dumps(log, indent=2), encoding="utf-8")
    return moved, errors


def undo_last_run(folder: Path):
    log_path = Path(folder) / LOG_NAME
    if not log_path.exists():
        return 0, ["No previous run found in this folder."]
    log = json.loads(log_path.read_text(encoding="utf-8"))
    restored, errors = 0, []
    for src, dst in reversed(log["moves"]):
        try:
            s = Path(src)
            if not Path(dst).exists():
                errors.append(f"Missing: {dst}")
                continue
            s.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(dst, str(unique_destination(s)))
            restored += 1
        except Exception as e:
            errors.append(f"{dst}: {e}")
    if not errors:
        log_path.unlink()
    return restored, errors


# ----------------------------- admin handling -----------------------------
def is_admin() -> bool:
    if os.name != "nt":
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin():
    """Used when run as a plain .py (the packaged .exe already requests admin)."""
    if getattr(sys, "frozen", False):
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
        target = sys.executable
    else:
        params = " ".join(f'"{a}"' for a in [os.path.abspath(sys.argv[0])] + sys.argv[1:])
        target = sys.executable
    ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)


# ---------------------------------- GUI ----------------------------------
# Skeuomorphic look: brushed metal chassis, beveled glossy buttons, a physical
# toggle switch, inset "wells", LCD read-outs and an LED status strip. Everything
# is drawn with standard tkinter canvases, so no extra packages are needed.
CATEGORY_COLORS = {
    "Documents": "#2F6FDE", "Images": "#E08A00", "Videos": "#8B45E0",
    "Audio": "#D6338A", "Archives": "#0E8F83", "Installers": "#B8620B",
    "Code": "#2E9E3A", "Other": "#6F7681",
}
CATEGORY_ICONS = {
    "Documents": "\U0001F4C4", "Images": "\U0001F5BC", "Videos": "\U0001F3AC",
    "Audio": "\U0001F3B5", "Archives": "\U0001F4E6", "Installers": "\U0001F4BF",
    "Code": "\U0001F4BB", "Other": "\U0001F4C1",
}
SK = {
    "chassis": "#C4C8CF", "panel": "#DCDFE4", "ink": "#2B3038", "engrave": "#5A616C",
    "well": "#FBFCFD", "lcd_bg": "#0E1B14", "lcd_fg": "#6BFF9A", "dark": "#1C2128",
    "edge": "#6F7681",
}


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def mix(c1, c2, t):
    a, b = _rgb(c1), _rgb(c2)
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(a[i] + (b[i] - a[i]) * t))) for i in range(3))


def lighten(c, t):
    return mix(c, "#ffffff", t)


def darken(c, t):
    return mix(c, "#000000", t)


def vgradient(cv, x0, y0, x1, y1, top, bottom):
    h = max(1, y1 - y0)
    for i in range(h + 1):
        cv.create_line(x0, y0 + i, x1, y0 + i, fill=mix(top, bottom, i / h))


def run_gui():
    import random
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter import font as tkfont

    if os.name == "nt":  # crisp text on high-DPI screens
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
    MONO = "Consolas" if os.name == "nt" else "DejaVu Sans Mono"

    # ------------------------- custom skeuomorphic widgets -------------------------
    class SkeuButton(tk.Canvas):
        PALETTES = {  # top, bottom, border, text, text shadow
            "normal": ("#FDFDFE", "#C3C8D0", "#6F7681", "#272C33", "#FFFFFF"),
            "primary": ("#8BE58B", "#2A9A36", "#17561F", "#FFFFFF", "#17561F"),
        }

        def __init__(self, parent, text, command, kind="normal", width=140, height=40, bg=None):
            super().__init__(parent, width=width, height=height, bd=0, highlightthickness=0,
                             bg=bg or SK["chassis"])
            self.text, self.command, self.kind = text, command, kind
            self.w, self.h = width, height
            self.enabled, self.hover, self.pressed = True, False, False
            self.font = (FONT, 10, "bold")
            self.bind("<Enter>", lambda e: self._set(hover=True))
            self.bind("<Leave>", lambda e: self._set(hover=False, pressed=False))
            self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
            self.bind("<ButtonRelease-1>", self._release)
            self._draw()

        def _set(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
            self._draw()

        def _release(self, e):
            was = self.pressed
            self._set(pressed=False)
            if was and self.enabled and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
                self.command()

        def set_enabled(self, on):
            self.enabled = on
            self.configure(cursor="hand2" if on else "arrow")
            self._draw()

        def _draw(self):
            self.delete("all")
            top, bot, border, fg, shadow = self.PALETTES[self.kind]
            if not self.enabled:
                top, bot, border, fg, shadow = "#E9EBEE", "#D2D5DA", "#A9AEB6", "#9AA0A9", "#FFFFFF"
            elif self.hover and not self.pressed:
                top, bot = lighten(top, .15), lighten(bot, .12)
            bw, bh = self.w - 3, self.h - 3
            if not self.pressed:  # drop shadow under a raised key
                self.create_rectangle(3, 3, bw + 2, bh + 2, fill="#9BA1AA", outline="")
            if self.pressed:
                top, bot = darken(bot, .12), darken(top, .22)
            mid = bh // 2
            vgradient(self, 1, 1, bw - 1, mid, lighten(top, .25) if not self.pressed else top, top)
            vgradient(self, 1, mid + 1, bw - 1, bh - 1, darken(bot, .06), bot)
            self.create_rectangle(0, 0, bw, bh, outline=border)
            if not self.pressed:  # inner highlight rim
                self.create_line(2, 2, bw - 2, 2, fill=lighten(top, .7))
                self.create_line(2, 2, 2, bh - 2, fill=lighten(top, .45))
            off = 1 if self.pressed else 0
            cx, cy = bw // 2 + off, bh // 2 + off
            self.create_text(cx, cy + 1, text=self.text, font=self.font, fill=shadow)
            self.create_text(cx, cy, text=self.text, font=self.font, fill=fg)

    class ToggleSwitch(tk.Canvas):
        def __init__(self, parent, variable, command=None, bg=None):
            super().__init__(parent, width=70, height=30, bd=0, highlightthickness=0,
                             bg=bg or SK["panel"], cursor="hand2")
            self.var, self.command = variable, command
            self.bind("<Button-1>", self._toggle)
            self.var.trace_add("write", lambda *a: self._draw())
            self._draw()

        def _toggle(self, e=None):
            self.var.set(not self.var.get())
            if self.command:
                self.command()

        def _draw(self):
            on = self.var.get()
            self.delete("all")
            track = "#2FA83B" if on else "#8D939C"
            self.create_oval(2, 3, 28, 27, fill=darken(track, .25), outline=SK["edge"])
            self.create_oval(42, 3, 68, 27, fill=darken(track, .25), outline=SK["edge"])
            self.create_rectangle(15, 3, 55, 27, fill=darken(track, .25), outline=SK["edge"])
            self.create_rectangle(15, 4, 55, 26, fill=darken(track, .25), outline="")
            self.create_oval(4, 5, 26, 25, fill=track, outline="")
            self.create_oval(44, 5, 66, 25, fill=track, outline="")
            self.create_rectangle(15, 5, 55, 25, fill=track, outline="")
            self.create_text(22 if not on else 48, 15, text="ON" if on else "OFF",
                             font=(FONT, 7, "bold"), fill="#FFFFFF" if on else "#EEF0F3")
            kx = 40 if on else 4  # the physical knob
            self.create_oval(kx + 1, 5, kx + 27, 29, fill="#7A808A", outline="")
            self.create_oval(kx, 3, kx + 26, 27, fill="#DDE0E5", outline=SK["edge"])
            self.create_oval(kx + 3, 5, kx + 23, 18, fill="#F8F9FB", outline="")
            self.create_oval(kx + 8, 8, kx + 16, 14, fill="#FFFFFF", outline="")

    class GlossProgress(tk.Canvas):
        def __init__(self, parent, width=240, height=20):
            super().__init__(parent, width=width, height=height, bd=0, highlightthickness=0,
                             bg=SK["dark"])
            self.frac = 0.0
            self.bind("<Configure>", lambda e: self._draw())
            self._draw()

        def set(self, value, maximum):
            self.frac = 0 if not maximum else min(1.0, value / maximum)
            self._draw()
            self.update_idletasks()

        def _draw(self):
            self.delete("all")
            w, h = max(40, self.winfo_width()), max(14, self.winfo_height())
            self.create_rectangle(0, 0, w - 1, h - 1, fill="#0A0D11", outline="#000000")
            self.create_line(1, 1, w - 2, 1, fill="#3B424C")
            fill_w = int((w - 6) * self.frac)
            if fill_w > 0:
                vgradient(self, 3, 3, 3 + fill_w, h // 2, "#B5FFB5", "#4EDB5B")
                vgradient(self, 3, h // 2 + 1, 3 + fill_w, h - 4, "#2FA83B", "#1E7A29")
                for x in range(13, 3 + fill_w, 10):  # segment ticks
                    self.create_line(x, 3, x, h - 4, fill="#17621F")

    class Engraved(tk.Canvas):
        def __init__(self, parent, text, bg=None, size=9):
            f = tkfont.Font(family=FONT, size=size, weight="bold")
            w, h = f.measure(text) + 6, f.metrics("linespace") + 6
            super().__init__(parent, width=w, height=h, bd=0, highlightthickness=0,
                             bg=bg or SK["panel"])
            self.create_text(3, h // 2 + 1, text=text, font=f, anchor="w", fill="#FFFFFF")
            self.create_text(3, h // 2, text=text, font=f, anchor="w", fill=SK["engrave"])

    # --------------------------------- window ---------------------------------
    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("1060x740")
    root.minsize(900, 620)
    root.configure(bg=SK["chassis"])

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Treeview", font=(FONT, 10), rowheight=30, background=SK["well"],
                    fieldbackground=SK["well"], borderwidth=0)
    style.configure("Treeview.Heading", font=(FONT, 10, "bold"), background="#D3D7DD",
                    foreground=SK["ink"], padding=(10, 7), relief="raised", borderwidth=2,
                    lightcolor="#FFFFFF", darkcolor="#9AA0A9", bordercolor="#8D939C")
    style.map("Treeview.Heading", background=[("active", "#E6E9ED")])
    style.map("Treeview", background=[("selected", "#BBD3F7")],
              foreground=[("selected", SK["ink"])])
    style.configure("Vertical.TScrollbar", background="#C3C8D0", troughcolor="#E7EAEE",
                    bordercolor="#8D939C", arrowcolor=SK["ink"], lightcolor="#FFFFFF",
                    darkcolor="#9AA0A9")

    plan_map = {}  # tree item id -> (src, dst)
    state = {"folder": None, "plan": [], "sort": ("category", False)}

    # --------------------------------- header ---------------------------------
    header = tk.Canvas(root, height=88, bd=0, highlightthickness=0, bg=SK["chassis"])
    header.pack(fill="x")

    def draw_header(e=None):
        header.delete("all")
        w = max(header.winfo_width(), 600)
        h = 88
        vgradient(header, 0, 0, w, h - 3, "#F6F7F9", "#B4B9C2")
        rnd = random.Random(7)  # brushed-metal grain
        for _ in range(140):
            y = rnd.randint(0, h - 4)
            x = rnd.randint(0, w)
            base = mix("#F6F7F9", "#B4B9C2", y / h)
            col = lighten(base, .35) if rnd.random() > .5 else darken(base, .06)
            header.create_line(x, y, x + rnd.randint(40, 260), y, fill=col)
        header.create_line(0, h - 3, w, h - 3, fill="#6F7681")
        header.create_line(0, h - 2, w, h - 2, fill="#3E444D")
        header.create_line(0, h - 1, w, h - 1, fill="#1C2128")
        for sx, sy in ((14, 14), (w - 14, 14), (14, h - 18), (w - 14, h - 18)):  # screws
            header.create_oval(sx - 6, sy - 5, sx + 6, sy + 7, fill="#8D939C", outline="")
            header.create_oval(sx - 6, sy - 6, sx + 6, sy + 6, fill="#C8CCD3", outline="#6F7681")
            header.create_oval(sx - 3, sy - 4, sx + 1, sy - 1, fill="#F2F4F6", outline="")
            header.create_line(sx - 4, sy + 3, sx + 4, sy - 3, fill="#4B525C", width=2)
        # manila folder icon
        header.create_polygon(34, 30, 54, 30, 60, 38, 94, 38, 94, 70, 34, 70, fill="#C98F1B",
                              outline="#7A5410")
        vgradient(header, 36, 44, 92, 68, "#FCE3A0", "#E2A93A")
        header.create_rectangle(35, 43, 93, 69, outline="#8A5E0F")
        header.create_line(37, 45, 91, 45, fill="#FFF6D8")
        header.create_text(112, 36, text=APP_NAME, anchor="w", font=(FONT, 21, "bold"), fill="#FFFFFF")
        header.create_text(111, 35, text=APP_NAME, anchor="w", font=(FONT, 21, "bold"), fill="#343A44")
        header.create_text(113, 63, text="Preview, confirm and sort files into category folders",
                           anchor="w", font=(FONT, 10), fill="#FFFFFF")
        header.create_text(112, 62, text="Preview, confirm and sort files into category folders",
                           anchor="w", font=(FONT, 10), fill="#5A616C")
        # LED badge
        admin = is_admin()
        bx = w - 250
        header.create_rectangle(bx, 28, w - 34, 60, fill="#14191F", outline="#6F7681")
        header.create_rectangle(bx + 1, 29, w - 35, 59, outline="#000000")
        led = "#46F07A" if admin else "#FFB020"
        header.create_oval(bx + 12, 36, bx + 28, 52, fill=darken(led, .45), outline="#000000")
        header.create_oval(bx + 13, 37, bx + 27, 51, fill=led, outline="")
        header.create_oval(bx + 16, 39, bx + 21, 43, fill="#FFFFFF", outline="")
        header.create_text(bx + 38, 44, text="ADMINISTRATOR" if admin else "STANDARD USER",
                           anchor="w", font=(MONO, 10, "bold"), fill="#9CF5B6" if admin else "#FFD27A")

    header.bind("<Configure>", draw_header)

    # ---------------------------------- body ----------------------------------
    body = tk.Frame(root, bg=SK["chassis"], padx=20, pady=14)
    body.pack(fill="both", expand=True)

    def panel(parent):
        return tk.Frame(parent, bg=SK["panel"], bd=3, relief="raised", padx=16, pady=12)

    # --- folder panel ---
    p1 = panel(body)
    p1.pack(fill="x")
    Engraved(p1, "SOURCE FOLDER").pack(anchor="w")
    row = tk.Frame(p1, bg=SK["panel"])
    row.pack(fill="x", pady=(8, 8))
    folder_var = tk.StringVar()
    entry = tk.Entry(row, textvariable=folder_var, font=(FONT, 11), bg=SK["well"], fg=SK["ink"],
                     relief="sunken", bd=3, highlightthickness=0, insertbackground=SK["ink"])
    entry.pack(side="left", fill="x", expand=True, ipady=5)
    entry.bind("<Return>", lambda e: scan())

    def browse():
        d = filedialog.askdirectory(title="Choose folder to organize")
        if d:
            folder_var.set(os.path.normpath(d))
            scan()

    SkeuButton(row, "Browse...", browse, width=120, bg=SK["panel"]).pack(side="left", padx=(12, 0))
    sub_var = tk.BooleanVar(value=False)
    sw = tk.Frame(p1, bg=SK["panel"])
    sw.pack(fill="x")
    ToggleSwitch(sw, sub_var, command=lambda: scan(), bg=SK["panel"]).pack(side="left")
    tk.Label(sw, text="Include files inside subfolders", bg=SK["panel"], fg=SK["ink"],
             font=(FONT, 10)).pack(side="left", padx=10)

    # --- read-out strip (LCD + category plates) ---
    ro = tk.Frame(body, bg=SK["chassis"], pady=12)
    ro.pack(fill="x")
    lcd_var = tk.StringVar(value="00 FILES READY")
    tk.Label(ro, textvariable=lcd_var, bg=SK["lcd_bg"], fg=SK["lcd_fg"], font=(MONO, 15, "bold"),
             bd=4, relief="sunken", padx=14, pady=8).pack(side="left", padx=(0, 14))
    plates = tk.Frame(ro, bg=SK["chassis"])
    plates.pack(side="left", fill="x")

    def render_plates(counts, sizes):
        for wdg in plates.winfo_children():
            wdg.destroy()
        for cat in list(CATEGORIES) + [OTHER]:
            if cat not in counts:
                continue
            col = CATEGORY_COLORS[cat]
            pl = tk.Frame(plates, bg=col, bd=2, relief="raised")
            pl.pack(side="left", padx=(0, 8))
            tk.Label(pl, text=f"{CATEGORY_ICONS[cat]} {cat}", bg=col, fg="#FFFFFF",
                     font=(FONT, 9, "bold"), padx=8, pady=1).pack(fill="x")
            tk.Label(pl, text=f"{counts[cat]} · {human_size(sizes[cat])}", bg=darken(col, .4),
                     fg="#EFFFF3", font=(MONO, 9), padx=8).pack(fill="x")

    # --- preview panel ---
    p2 = tk.Frame(body, bg=SK["panel"], bd=3, relief="raised", padx=16, pady=12)
    p2.pack(fill="both", expand=True)
    head = tk.Frame(p2, bg=SK["panel"])
    head.pack(fill="x", pady=(0, 8))
    Engraved(head, "PLANNED MOVES").pack(side="left")
    count_var = tk.StringVar(value="")
    tk.Label(head, textvariable=count_var, bg=SK["panel"], fg=SK["engrave"],
             font=(FONT, 9)).pack(side="right")

    well = tk.Frame(p2, bg=SK["well"], bd=3, relief="sunken")
    well.pack(fill="both", expand=True)
    cols = ("category", "file", "size", "from")
    heads = {"category": "Move to", "file": "File", "size": "Size", "from": "Current location"}
    tree = ttk.Treeview(well, columns=cols, show="headings", selectmode="extended")
    for c, wd, anchor in (("category", 170, "w"), ("file", 300, "w"),
                          ("size", 90, "e"), ("from", 380, "w")):
        tree.heading(c, text=heads[c], command=lambda c=c: sort_by(c))
        tree.column(c, width=wd, anchor=anchor, stretch=(c in ("file", "from")))
    vsb = ttk.Scrollbar(well, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.pack(side="left", fill="both", expand=True)
    vsb.pack(side="right", fill="y")
    for cat, col in CATEGORY_COLORS.items():
        tree.tag_configure(cat, foreground=col)
    tree.tag_configure("stripe", background="#F0F3F7")

    empty_var = tk.StringVar(value="Choose a folder above to see what will be moved.")
    empty_lbl = tk.Label(well, textvariable=empty_var, bg=SK["well"], fg=SK["engrave"],
                         font=(FONT, 11))

    def show_empty(show):
        if show:
            empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        else:
            empty_lbl.place_forget()

    # --- action bar ---
    actions = tk.Frame(body, bg=SK["chassis"], pady=12)
    actions.pack(fill="x")
    SkeuButton(actions, "Rescan", lambda: scan(), width=110).pack(side="left")
    SkeuButton(actions, "Remove selected", lambda: remove_selected(), width=160).pack(side="left", padx=10)
    SkeuButton(actions, "Undo last run", lambda: undo(), width=140).pack(side="left")
    go_btn = SkeuButton(actions, "Confirm and Move", lambda: confirm_and_move(), kind="primary",
                        width=210, height=46)
    go_btn.pack(side="right")
    go_btn.set_enabled(False)

    # --- LED status strip ---
    sbar = tk.Frame(root, bg=SK["dark"], bd=3, relief="sunken")
    sbar.pack(fill="x", side="bottom")
    led = tk.Canvas(sbar, width=22, height=22, bg=SK["dark"], bd=0, highlightthickness=0)
    led.pack(side="left", padx=(10, 4), pady=6)
    status = tk.StringVar(value="READY")
    tk.Label(sbar, textvariable=status, bg=SK["dark"], fg="#9CF5B6", font=(MONO, 10, "bold"),
             anchor="w").pack(side="left", padx=6)
    bar = GlossProgress(sbar, width=260, height=20)
    bar.pack(side="right", padx=12, pady=6)

    def set_led(color):
        led.delete("all")
        led.create_oval(3, 3, 19, 19, fill=darken(color, .5), outline="#000000")
        led.create_oval(4, 4, 18, 18, fill=color, outline="")
        led.create_oval(7, 6, 12, 10, fill="#FFFFFF", outline="")

    def say(text, color="#46F07A"):
        status.set(text.upper())
        set_led(color)

    # -------------------------------- behavior --------------------------------
    def refresh_tree():
        tree.delete(*tree.get_children())
        plan_map.clear()
        counts, sizes = {}, {}
        for i, (src, dst) in enumerate(state["plan"]):
            cat = dst.parent.name
            try:
                sz = src.stat().st_size
            except OSError:
                sz = 0
            counts[cat] = counts.get(cat, 0) + 1
            sizes[cat] = sizes.get(cat, 0) + sz
            new = "" if dst.parent.exists() else "  (new folder)"
            tags = (cat,) + (("stripe",) if i % 2 else ())
            iid = tree.insert("", "end", tags=tags, values=(
                f"{CATEGORY_ICONS.get(cat, '')} {cat}{new}", src.name, human_size(sz), str(src.parent)))
            plan_map[iid] = (src, dst)
        render_plates(counts, sizes)
        n = len(plan_map)
        lcd_var.set(f"{n:02d} FILES READY")
        count_var.set(f"{n} file(s) planned")
        go_btn.set_enabled(n > 0)
        show_empty(n == 0)

    def scan():
        state["plan"], state["folder"] = [], None
        text = folder_var.get().strip().strip('"')
        if not text:
            empty_var.set("Choose a folder above to see what will be moved.")
            refresh_tree()
            return
        folder = Path(text)
        if not folder.is_dir():
            empty_var.set("That folder does not exist.")
            say("Folder not found", "#FF4D3D")
            refresh_tree()
            return
        if is_protected_folder(folder):
            empty_var.set("Protected location (drive root or system folder).\nPick another folder.")
            say("Protected location refused", "#FF4D3D")
            refresh_tree()
            return
        say("Scanning...", "#FFB020")
        root.update_idletasks()
        state["plan"] = build_plan(folder, sub_var.get())
        state["folder"] = folder
        empty_var.set("Nothing to organize here. Everything is already sorted.")
        refresh_tree()
        say(f"Scanned {folder}")

    def sort_by(col):
        last_col, rev = state["sort"]
        rev = (not rev) if last_col == col else False
        state["sort"] = (col, rev)

        def size_of(iid):
            try:
                return plan_map[iid][0].stat().st_size
            except OSError:
                return 0

        key = size_of if col == "size" else (lambda iid: tree.set(iid, col).lower())
        for idx, iid in enumerate(sorted(tree.get_children(), key=key, reverse=rev)):
            tree.move(iid, "", idx)

    def remove_selected():
        sel = tree.selection()
        if not sel:
            say("Select one or more rows first", "#FFB020")
            return
        state["plan"] = [v for k, v in plan_map.items() if k not in sel]
        refresh_tree()
        say(f"Removed {len(sel)} item(s) from the plan")

    def confirm_and_move():
        plan, folder = list(plan_map.values()), state["folder"]
        if not plan:
            return
        new_dirs = new_folders_needed(plan)
        if new_dirs:
            names = "\n".join(f"  • {d.name}" for d in new_dirs)
            if not messagebox.askyesno(
                    "Create new folders?",
                    f"These folders do not exist yet inside:\n{folder}\n\n{names}\n\n"
                    "Create them automatically?", icon="question"):
                say("Cancelled. Nothing created or moved", "#FFB020")
                return
            for d in new_dirs:
                d.mkdir(parents=True, exist_ok=True)
        if not messagebox.askyesno(
                "Confirm move",
                f"Move {len(plan)} file(s) into category folders inside:\n\n{folder}\n\n"
                "You can undo this afterwards with 'Undo last run'. Continue?",
                icon="warning"):
            say("Cancelled. No files were moved", "#FFB020")
            return
        go_btn.set_enabled(False)

        def progress(i, n):
            bar.set(i, n)
            say(f"Moving files... {i} of {n}", "#FFB020")

        moved, errors = execute_plan(folder, plan, progress)
        msg = f"Moved {len(moved)} file(s)."
        if errors:
            msg += f"\n\n{len(errors)} could not be moved:\n" + "\n".join(
                f"• {Path(s).name}: {e}" for s, e in errors[:8])
        messagebox.showinfo(APP_NAME, msg)
        bar.set(0, 1)
        scan()
        say(f"Done. Moved {len(moved)} file(s)" + (f", {len(errors)} failed" if errors else ""),
            "#FF4D3D" if errors else "#46F07A")

    def undo():
        text = folder_var.get().strip().strip('"')
        if not text or not Path(text).is_dir():
            messagebox.showwarning(APP_NAME, "Choose the folder you organized first.")
            return
        if not (Path(text) / LOG_NAME).exists():
            messagebox.showinfo(APP_NAME, "There is no previous run to undo in this folder.")
            return
        if not messagebox.askyesno("Confirm undo", "Move the files back to where they were?"):
            return
        restored, errors = undo_last_run(Path(text))
        msg = f"Restored {restored} file(s)."
        if errors:
            msg += "\n\n" + "\n".join(errors[:8])
        messagebox.showinfo(APP_NAME, msg)
        scan()
        say(f"Undo complete. Restored {restored} file(s)")

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="Remove from plan", command=remove_selected)

    def right_click(e):
        iid = tree.identify_row(e.y)
        if iid:
            if iid not in tree.selection():
                tree.selection_set(iid)
            menu.tk_popup(e.x_root, e.y_root)

    tree.bind("<Button-3>", right_click)
    tree.bind("<Delete>", lambda e: remove_selected())

    set_led("#46F07A")
    show_empty(True)
    root.mainloop()


if __name__ == "__main__":
    if os.name == "nt" and not is_admin():
        relaunch_as_admin()
        sys.exit(0)
    run_gui()
