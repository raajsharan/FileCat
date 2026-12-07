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
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(f"{APP_NAME} (Administrator)")
    root.geometry("860x560")
    state = {"plan": [], "folder": None}

    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")
    folder_var = tk.StringVar()
    sub_var = tk.BooleanVar(value=False)
    ttk.Label(top, text="Folder:").pack(side="left")
    ttk.Entry(top, textvariable=folder_var, width=70).pack(side="left", padx=6)

    def browse():
        d = filedialog.askdirectory(title="Choose folder to organize")
        if d:
            folder_var.set(os.path.normpath(d))
            scan()

    ttk.Button(top, text="Browse...", command=browse).pack(side="left")

    opts = ttk.Frame(root, padding=(10, 0))
    opts.pack(fill="x")
    ttk.Checkbutton(opts, text="Include files in subfolders", variable=sub_var,
                    command=lambda: scan()).pack(side="left")

    cols = ("category", "file", "from")
    tree = ttk.Treeview(root, columns=cols, show="headings", selectmode="extended")
    tree.heading("category", text="Move to")
    tree.heading("file", text="File")
    tree.heading("from", text="Current location")
    tree.column("category", width=110, anchor="w")
    tree.column("file", width=300, anchor="w")
    tree.column("from", width=420, anchor="w")
    tree.pack(fill="both", expand=True, padx=10, pady=8)

    status = tk.StringVar(value="Choose a folder to preview the changes.")
    ttk.Label(root, textvariable=status, padding=(10, 0)).pack(fill="x")
    bar = ttk.Progressbar(root, mode="determinate")
    bar.pack(fill="x", padx=10, pady=6)

    btns = ttk.Frame(root, padding=10)
    btns.pack(fill="x")

    def scan():
        tree.delete(*tree.get_children())
        state["plan"], state["folder"] = [], None
        text = folder_var.get().strip()
        if not text:
            return
        folder = Path(text)
        if not folder.is_dir():
            status.set("That folder does not exist.")
            return
        if is_protected_folder(folder):
            status.set("Protected location (drive root or system folder). Pick another folder.")
            return
        plan = build_plan(folder, sub_var.get())
        state["plan"], state["folder"] = plan, folder
        for src, dst in plan:
            tree.insert("", "end", values=(dst.parent.name, src.name, str(src.parent)))
        counts = {}
        for _, dst in plan:
            counts[dst.parent.name] = counts.get(dst.parent.name, 0) + 1
        summary = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "nothing to move"
        status.set(f"{len(plan)} file(s) planned. {summary}")

    def remove_selected():
        for iid in tree.selection():
            idx = tree.index(iid)
            tree.delete(iid)
            state["plan"].pop(idx)
        status.set(f"{len(state['plan'])} file(s) planned.")

    def confirm_and_move():
        plan, folder = state["plan"], state["folder"]
        if not plan:
            messagebox.showinfo(APP_NAME, "There is nothing to move.")
            return
        if not messagebox.askyesno(
                "Confirm",
                f"Move {len(plan)} file(s) into category folders inside:\n\n{folder}\n\n"
                "You can undo this afterwards with 'Undo last run'. Continue?",
                icon="warning"):
            status.set("Cancelled. No files were moved.")
            return
        bar["maximum"] = len(plan)

        def progress(i, n):
            bar["value"] = i
            root.update_idletasks()

        moved, errors = execute_plan(folder, plan, progress)
        msg = f"Moved {len(moved)} file(s)."
        if errors:
            msg += f"\n{len(errors)} could not be moved:\n" + "\n".join(
                f"- {Path(s).name}: {e}" for s, e in errors[:8])
        messagebox.showinfo(APP_NAME, msg)
        bar["value"] = 0
        scan()

    def undo():
        text = folder_var.get().strip()
        if not text or not Path(text).is_dir():
            messagebox.showwarning(APP_NAME, "Choose the folder you organized first.")
            return
        if not messagebox.askyesno("Confirm undo", "Move files back to where they were?"):
            return
        restored, errors = undo_last_run(Path(text))
        msg = f"Restored {restored} file(s)."
        if errors:
            msg += "\n" + "\n".join(errors[:8])
        messagebox.showinfo(APP_NAME, msg)
        scan()

    ttk.Button(btns, text="Rescan", command=scan).pack(side="left")
    ttk.Button(btns, text="Remove selected from plan", command=remove_selected).pack(side="left", padx=6)
    ttk.Button(btns, text="Undo last run", command=undo).pack(side="left")
    ttk.Button(btns, text="Confirm and Move", command=confirm_and_move).pack(side="right")

    root.mainloop()


if __name__ == "__main__":
    if os.name == "nt" and not is_admin():
        relaunch_as_admin()
        sys.exit(0)
    run_gui()
