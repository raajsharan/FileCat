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
THEME = {
    "bg": "#F3F5F9", "card": "#FFFFFF", "border": "#DDE3EC",
    "primary": "#1F4E9C", "primary_dark": "#173B78", "primary_light": "#E8EFFB",
    "text": "#1B2430", "muted": "#6B7685", "stripe": "#F7F9FC",
    "danger": "#B42318", "ok": "#1A7F4B",
}
CATEGORY_COLORS = {
    "Documents": "#2563EB", "Images": "#D97706", "Videos": "#7C3AED",
    "Audio": "#DB2777", "Archives": "#0F766E", "Installers": "#B45309",
    "Code": "#16A34A", "Other": "#6B7280",
}
CATEGORY_ICONS = {
    "Documents": "\U0001F4C4", "Images": "\U0001F5BC", "Videos": "\U0001F3AC",
    "Audio": "\U0001F3B5", "Archives": "\U0001F4E6", "Installers": "\U0001F4BF",
    "Code": "\U0001F4BB", "Other": "\U0001F4C1",
}


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    if os.name == "nt":  # crisp text on high-DPI screens
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    T = THEME
    root = tk.Tk()
    root.title(f"{APP_NAME}")
    root.geometry("1040x700")
    root.minsize(880, 580)
    root.configure(bg=T["bg"])
    FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), background=T["bg"], foreground=T["text"])
    style.configure("TFrame", background=T["bg"])
    style.configure("Card.TFrame", background=T["card"], relief="solid", borderwidth=1,
                    bordercolor=T["border"])
    style.configure("Card.TLabel", background=T["card"])
    style.configure("Muted.TLabel", background=T["card"], foreground=T["muted"])
    style.configure("Section.TLabel", background=T["card"], font=(FONT, 10, "bold"))
    style.configure("TCheckbutton", background=T["card"])
    style.map("TCheckbutton", background=[("active", T["card"])])
    style.configure("TEntry", fieldbackground="#FFFFFF", bordercolor=T["border"],
                    lightcolor=T["border"], darkcolor=T["border"], padding=6)
    style.configure("TButton", padding=(14, 8), background="#FFFFFF", foreground=T["text"],
                    bordercolor=T["border"], lightcolor="#FFFFFF", darkcolor="#FFFFFF",
                    focusthickness=0, focuscolor="none")
    style.map("TButton", background=[("active", T["primary_light"]), ("disabled", T["bg"])],
              bordercolor=[("active", T["primary"])])
    style.configure("Accent.TButton", padding=(22, 10), font=(FONT, 10, "bold"),
                    background=T["primary"], foreground="#FFFFFF", bordercolor=T["primary"],
                    lightcolor=T["primary"], darkcolor=T["primary"])
    style.map("Accent.TButton",
              background=[("active", T["primary_dark"]), ("disabled", "#9DB2D6")],
              foreground=[("disabled", "#FFFFFF")], bordercolor=[("active", T["primary_dark"])])
    style.configure("Treeview", font=(FONT, 10), rowheight=30, background=T["card"],
                    fieldbackground=T["card"], borderwidth=0)
    style.configure("Treeview.Heading", font=(FONT, 10, "bold"), background=T["primary_light"],
                    foreground=T["primary_dark"], padding=(10, 8), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#D7E4FA")])
    style.map("Treeview", background=[("selected", "#CFE0FA")],
              foreground=[("selected", T["text"])])
    style.configure("Horizontal.TProgressbar", troughcolor=T["border"], background=T["primary"],
                    bordercolor=T["border"], lightcolor=T["primary"], darkcolor=T["primary"])
    style.configure("Vertical.TScrollbar", background=T["border"], troughcolor=T["card"],
                    bordercolor=T["card"], arrowcolor=T["muted"])

    plan_map = {}          # tree item id -> (src, dst)
    state = {"folder": None, "sort": ("category", False)}

    # ---- header ----
    header = tk.Frame(root, bg=T["primary"], height=72)
    header.pack(fill="x")
    header.pack_propagate(False)
    tk.Label(header, text="\U0001F5C2", bg=T["primary"], fg="white",
             font=(FONT, 24)).pack(side="left", padx=(22, 10))
    titles = tk.Frame(header, bg=T["primary"])
    titles.pack(side="left", pady=12)
    tk.Label(titles, text=APP_NAME, bg=T["primary"], fg="white",
             font=(FONT, 16, "bold")).pack(anchor="w")
    tk.Label(titles, text="Preview, confirm and sort files into category folders",
             bg=T["primary"], fg="#C9D8F2", font=(FONT, 9)).pack(anchor="w")
    admin_txt = "●  Administrator" if is_admin() else "●  Standard user"
    tk.Label(header, text=admin_txt, bg=T["primary_dark"], fg="white",
             font=(FONT, 9, "bold"), padx=12, pady=5).pack(side="right", padx=22)

    body = ttk.Frame(root, padding=(20, 16, 20, 8))
    body.pack(fill="both", expand=True)

    # ---- folder card ----
    card1 = ttk.Frame(body, style="Card.TFrame", padding=16)
    card1.pack(fill="x")
    ttk.Label(card1, text="1  Choose a folder to organize", style="Section.TLabel").pack(anchor="w")
    row = ttk.Frame(card1, style="Card.TFrame")
    row.pack(fill="x", pady=(10, 4))
    folder_var = tk.StringVar()
    entry = ttk.Entry(row, textvariable=folder_var)
    entry.pack(side="left", fill="x", expand=True, ipady=3)
    entry.bind("<Return>", lambda e: scan())
    sub_var = tk.BooleanVar(value=False)

    def browse():
        d = filedialog.askdirectory(title="Choose folder to organize")
        if d:
            folder_var.set(os.path.normpath(d))
            scan()

    ttk.Button(row, text="\U0001F4C2  Browse...", command=browse).pack(side="left", padx=(10, 0))
    ttk.Checkbutton(card1, text="Include files inside subfolders", variable=sub_var,
                    command=lambda: scan()).pack(anchor="w", pady=(6, 0))

    # ---- summary chips ----
    chips = ttk.Frame(body)
    chips.pack(fill="x", pady=(14, 8))

    def render_chips(counts, sizes):
        for w in chips.winfo_children():
            w.destroy()
        if not counts:
            return
        for cat in list(CATEGORIES) + [OTHER]:
            if cat not in counts:
                continue
            chip = tk.Frame(chips, bg=T["card"], highlightbackground=T["border"],
                            highlightthickness=1)
            chip.pack(side="left", padx=(0, 8))
            tk.Frame(chip, bg=CATEGORY_COLORS[cat], width=5).pack(side="left", fill="y")
            inner = tk.Frame(chip, bg=T["card"])
            inner.pack(side="left", padx=10, pady=6)
            tk.Label(inner, text=f"{CATEGORY_ICONS[cat]} {cat}", bg=T["card"], fg=T["text"],
                     font=(FONT, 9, "bold")).pack(anchor="w")
            tk.Label(inner, text=f"{counts[cat]} files · {human_size(sizes[cat])}",
                     bg=T["card"], fg=T["muted"], font=(FONT, 8)).pack(anchor="w")

    # ---- preview card ----
    card2 = ttk.Frame(body, style="Card.TFrame", padding=(0, 12, 0, 0))
    card2.pack(fill="both", expand=True)
    head = ttk.Frame(card2, style="Card.TFrame")
    head.pack(fill="x", padx=16, pady=(0, 8))
    ttk.Label(head, text="2  Review the planned moves", style="Section.TLabel").pack(side="left")
    count_var = tk.StringVar(value="")
    ttk.Label(head, textvariable=count_var, style="Muted.TLabel").pack(side="right")

    wrap = ttk.Frame(card2, style="Card.TFrame")
    wrap.pack(fill="both", expand=True)
    cols = ("category", "file", "size", "from")
    heads = {"category": "Move to", "file": "File", "size": "Size", "from": "Current location"}
    tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="extended")
    for c, w, anchor in (("category", 170, "w"), ("file", 300, "w"),
                         ("size", 90, "e"), ("from", 380, "w")):
        tree.heading(c, text=heads[c], command=lambda c=c: sort_by(c))
        tree.column(c, width=w, anchor=anchor, stretch=(c in ("file", "from")))
    vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.pack(side="left", fill="both", expand=True)
    vsb.pack(side="right", fill="y")
    for cat, col in CATEGORY_COLORS.items():
        tree.tag_configure(cat, foreground=col)
    tree.tag_configure("stripe", background=T["stripe"])

    empty_var = tk.StringVar(value="Choose a folder above to see what will be moved.")
    empty_lbl = tk.Label(wrap, textvariable=empty_var, bg=T["card"], fg=T["muted"],
                         font=(FONT, 11))

    def show_empty(show):
        if show:
            empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        else:
            empty_lbl.place_forget()

    # ---- action bar ----
    actions = ttk.Frame(body, padding=(0, 12, 0, 0))
    actions.pack(fill="x")
    ttk.Button(actions, text="↻  Rescan", command=lambda: scan()).pack(side="left")
    remove_btn = ttk.Button(actions, text="✕  Remove selected", command=lambda: remove_selected())
    remove_btn.pack(side="left", padx=8)
    ttk.Button(actions, text="↶  Undo last run", command=lambda: undo()).pack(side="left")
    go_btn = ttk.Button(actions, text="Confirm and Move  ▶", style="Accent.TButton",
                        command=lambda: confirm_and_move(), state="disabled")
    go_btn.pack(side="right")

    # ---- status bar ----
    sbar = tk.Frame(root, bg=T["card"], highlightbackground=T["border"], highlightthickness=1)
    sbar.pack(fill="x", side="bottom")
    status = tk.StringVar(value="Ready")
    tk.Label(sbar, textvariable=status, bg=T["card"], fg=T["muted"], font=(FONT, 9),
             anchor="w").pack(side="left", padx=14, pady=6)
    bar = ttk.Progressbar(sbar, mode="determinate", length=220)
    bar.pack(side="right", padx=14, pady=6)

    # ---- behavior ----
    def refresh_tree():
        tree.delete(*tree.get_children())
        plan_map.clear()
        counts, sizes = {}, {}
        items = state.get("plan", [])
        for i, (src, dst) in enumerate(items):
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
        render_chips(counts, sizes)
        count_var.set(f"{len(plan_map)} file(s) ready to move")
        go_btn.state(["!disabled"] if plan_map else ["disabled"])
        show_empty(not plan_map)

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
            status.set("Folder not found.")
            refresh_tree()
            return
        if is_protected_folder(folder):
            empty_var.set("Protected location (drive root or system folder).\nPick another folder.")
            status.set("Protected location refused.")
            refresh_tree()
            return
        status.set("Scanning...")
        root.update_idletasks()
        state["plan"] = build_plan(folder, sub_var.get())
        state["folder"] = folder
        empty_var.set("Nothing to organize here. Everything is already sorted.")
        refresh_tree()
        status.set(f"Scanned {folder}")

    def sort_by(col):
        last_col, rev = state["sort"]
        rev = (not rev) if last_col == col else False
        state["sort"] = (col, rev)
        key = (lambda iid: tree.set(iid, col).lower()) if col != "size" else \
              (lambda iid: plan_map[iid][0].stat().st_size if plan_map[iid][0].exists() else 0)
        for idx, iid in enumerate(sorted(tree.get_children(), key=key, reverse=rev)):
            tree.move(iid, "", idx)

    def remove_selected():
        sel = tree.selection()
        if not sel:
            status.set("Select one or more rows first.")
            return
        keep = [v for k, v in plan_map.items() if k not in sel]
        state["plan"] = keep
        refresh_tree()
        status.set(f"Removed {len(sel)} item(s) from the plan.")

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
                status.set("Cancelled. No folders were created and no files were moved.")
                return
            for d in new_dirs:
                d.mkdir(parents=True, exist_ok=True)
        if not messagebox.askyesno(
                "Confirm move",
                f"Move {len(plan)} file(s) into category folders inside:\n\n{folder}\n\n"
                "You can undo this afterwards with 'Undo last run'. Continue?",
                icon="warning"):
            status.set("Cancelled. No files were moved.")
            return
        bar["maximum"] = len(plan)
        go_btn.state(["disabled"])

        def progress(i, n):
            bar["value"] = i
            status.set(f"Moving files... {i} of {n}")
            root.update_idletasks()

        moved, errors = execute_plan(folder, plan, progress)
        msg = f"Moved {len(moved)} file(s)."
        if errors:
            msg += f"\n\n{len(errors)} could not be moved:\n" + "\n".join(
                f"• {Path(s).name}: {e}" for s, e in errors[:8])
        messagebox.showinfo(APP_NAME, msg)
        bar["value"] = 0
        scan()
        status.set(f"Done. Moved {len(moved)} file(s)" + (f", {len(errors)} failed." if errors else "."))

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
        status.set(f"Undo complete. Restored {restored} file(s).")

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="Remove from plan", command=remove_selected)
    tree.bind("<Button-3>", lambda e: (tree.identify_row(e.y) and
              (tree.selection_add(tree.identify_row(e.y)) or menu.tk_popup(e.x_root, e.y_root))))
    tree.bind("<Delete>", lambda e: remove_selected())

    show_empty(True)
    root.mainloop()


if __name__ == "__main__":
    if os.name == "nt" and not is_admin():
        relaunch_as_admin()
        sys.exit(0)
    run_gui()
