def put_file_in_windows_clipboard(file_path: str) -> bool:
    import ctypes, sys
    from ctypes import wintypes
    from pathlib import Path
    if sys.platform != "win32":
        return False
    try:
        class DROPFILES(ctypes.Structure):
            _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT), ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]
        p_files = ctypes.sizeof(DROPFILES)
        wide_path = (str(Path(file_path).resolve()) + chr(0) + chr(0)).encode("utf-16le")
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        u32.OpenClipboard.argtypes = [wintypes.HWND]
        u32.OpenClipboard.restype = wintypes.BOOL
        u32.EmptyClipboard.restype = wintypes.BOOL
        u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        u32.SetClipboardData.restype = wintypes.HANDLE
        u32.CloseClipboard.restype = wintypes.BOOL
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalAlloc.restype = wintypes.HGLOBAL
        k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalLock.restype = wintypes.LPVOID
        k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalUnlock.restype = wintypes.BOOL
        h_mem = k32.GlobalAlloc(0x0042, p_files + len(wide_path))
        if not h_mem:
            return False
        ptr = k32.GlobalLock(h_mem)
        if not ptr:
            return False
        try:
            df = DROPFILES(pFiles=p_files, pt=wintypes.POINT(0, 0), fNC=False, fWide=True)
            ctypes.memmove(ptr, ctypes.byref(df), p_files)
            ctypes.memmove(ptr + p_files, wide_path, len(wide_path))
        finally:
            k32.GlobalUnlock(h_mem)
        if not u32.OpenClipboard(None):
            return False
        try:
            u32.EmptyClipboard()
            return bool(u32.SetClipboardData(15, h_mem))
        finally:
            u32.CloseClipboard()
    except Exception:
        return False


import json, os, random, string, subprocess, sys, zipfile
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk
from typing import Callable, List, Optional
from core.bunker_core import BunkerDLP
from core.i18n import tr

IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".idea", ".vscode", "dumps", ".bunker_backups", ".ai_index"}
IGNORE_EXTS = {".pyc", ".pyo", ".exe", ".dll", ".so", ".bin", ".zip", ".7z", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".db", ".sqlite"}
IGNORE_FILES = {"debug_log.txt", "dlp_vault.json", "vault_key.bin"}


class ProjectExportDialog:
    def _collect_files(self, mode: str) -> List[Path]:
        res: List[Path] = []
        for rdir, dirs, files in os.walk(self.project_dir):
            dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS and not d.startswith("."))
            for fn in sorted(files):
                if fn in IGNORE_FILES or fn.endswith(("_clean_bundle.json", "_bundle.json")):
                    continue
                fp = Path(rdir) / fn
                rel = fp.relative_to(self.project_dir).as_posix()
                if mode == "brief_json" and not (rel.lower().startswith("readme") or rel == "requirements.txt" or rel.startswith(".ai_index/")):
                    continue
                if mode == "full_json" and (fp.suffix.lower() in IGNORE_EXTS or fp.stat().st_size > 512 * 1024):
                    continue
                res.append(fp)
        return res

    def _build_json_payload(self, files: List[Path], mode: str) -> str:
        fmap = {}
        for fp in files:
            rel = fp.relative_to(self.project_dir).as_posix()
            try:
                raw = fp.read_text(encoding="utf-8", errors="replace")
                fmap[rel] = self.dlp.sanitize(raw) if self.dlp is not None else raw
            except Exception as exc:
                fmap[rel] = f"<ERROR: {exc}>"
        if self.dlp is not None and hasattr(self.dlp, "save"):
            self.dlp.save()
        return json.dumps({"project": self.project_dir.name, "mode": mode, "exported_at": datetime.now().isoformat(timespec="seconds"), "files_count": len(fmap), "files": fmap}, ensure_ascii=False, indent=2)

    def _default_filename(self) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        rid = "".join(random.choices(string.ascii_letters + string.digits + "-_", k=6))
        m = self.mode_var.get()
        return f"{self.project_dir.name}_backup_{ts}_{rid}.zip" if m == "full_zip" else f"{self.project_dir.name}_{'brief' if m == 'brief_json' else 'json'}_{ts}_{rid}.json"

    def _open_folder(self) -> None:
        if self._last_saved_path and self._last_saved_path.exists() and sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(self._last_saved_path)])

    def _open_file(self) -> None:
        if self._last_saved_path and self._last_saved_path.exists() and sys.platform == "win32":
            os.startfile(str(self._last_saved_path))

    def _copy_path(self) -> None:
        if self._last_saved_path:
            self.win.clipboard_clear()
            self.win.clipboard_append(str(self._last_saved_path))
            self.ready_stats_lbl.config(text=tr("export.path_copied", "✅ Путь к файлу скопирован в буфер обмена"))

    def _copy_text(self) -> None:
        txt = self._cached_payload or "\n".join(f.relative_to(self.project_dir).as_posix() for f in self._cached_files)
        self.win.clipboard_clear()
        self.win.clipboard_append(txt)
        self.ready_stats_lbl.config(text=tr("export.text_copied", "✅ Содержимое скопировано в буфер как текст"))

    def _copy_file(self) -> None:
        if self._last_saved_path and self._last_saved_path.exists():
            if put_file_in_windows_clipboard(str(self._last_saved_path)):
                self.ready_stats_lbl.config(text=tr("export.file_copied", "✅ Файл помещён в буфер обмена (нажмите Ctrl+V в чате ИИ)"))
            else:
                self._copy_path()

    def _recalculate_preview(self) -> None:
        mode = self.mode_var.get()
        files = self._collect_files(mode)
        self._cached_files = files
        if mode == "full_zip":
            total_kb = sum(f.stat().st_size for f in files if f.exists()) / 1024
            self._cached_payload = ""
            self.summary_lbl.config(text=tr("export.summary_zip", "Файлов в ZIP: {n} (~{kb} KB исходников)").format(n=len(files), kb=f"{total_kb:.1f}"))
            self.btn_copy_text.config(text=tr("export.btn_copy_list_text", "📄 Список как текст"))
            self.btn_copy_file.config(text=tr("export.btn_copy_zip_file", "📎 ZIP как файл"))
        else:
            payload = self._build_json_payload(files, mode)
            self._cached_payload = payload
            kb = len(payload.encode("utf-8")) / 1024
            self.summary_lbl.config(text=tr("export.summary_json", "Файлов в JSON: {n} ({kb} KB{dlp})").format(n=len(files), kb=f"{kb:.1f}", dlp=(", DLP" if self.dlp else "")))
            self.btn_copy_text.config(text=tr("export.btn_copy_json_text", "📄 JSON как текст"))
            self.btn_copy_file.config(text=tr("export.btn_copy_json_file", "📎 JSON как файл"))
        self.files_txt.config(state=tk.NORMAL)
        self.files_txt.delete("1.0", tk.END)
        self.files_txt.insert("1.0", "\n".join(f.relative_to(self.project_dir).as_posix() for f in files))
        self.files_txt.config(state=tk.DISABLED)

    def _write_output(self, target_path: Path) -> None:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if self.mode_var.get() == "full_zip":
            with zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for fp in self._cached_files:
                    zf.write(fp, fp.relative_to(self.project_dir).as_posix())
        else:
            target_path.write_text(self._cached_payload, encoding="utf-8")
        self._last_saved_path = target_path
        size_kb = target_path.stat().st_size / 1024
        self.ready_stats_lbl.config(text=tr("export.stats_line", "Файлов: {n}   Размер: {kb} KB").format(n=len(self._cached_files), kb=f"{size_kb:.1f}"), foreground="#166534")
        self.ready_path_lbl.config(text=str(target_path))
        for btn in (self.btn_folder, self.btn_open, self.btn_copy_path, self.btn_copy_text, self.btn_copy_file):
            btn.config(state=tk.NORMAL)
        put_file_in_windows_clipboard(str(target_path))
        cb = self.on_log
        if cb:
            cb(tr("export.log_ready", "📦 Экспорт готов ({name}, {kb} KB) — файл скопирован в буфер").format(name=target_path.name, kb=f"{size_kb:.1f}"))

    def _save_to_dumps(self) -> None:
        self._write_output(self.project_dir / "dumps" / self._default_filename())

    def _save_as(self) -> None:
        ext = ".zip" if self.mode_var.get() == "full_zip" else ".json"
        chosen = filedialog.asksaveasfilename(parent=self.win, initialdir=str(self.project_dir / "dumps"), initialfile=self._default_filename(), defaultextension=ext)
        if chosen:
            self._write_output(Path(chosen))

    def _build_ui(self) -> None:
        fmt_box = ttk.LabelFrame(self.win, text=tr("export.fmt_group", "Выберите формат единого файла"), padding=(12, 8))
        fmt_box.pack(fill=tk.X, padx=12, pady=(10, 6))
        ttk.Radiobutton(fmt_box, text=tr("export.fmt_full_json", "📦 Полный JSON-дамп проекта (один .json файл с DLP)"), variable=self.mode_var, value="full_json", command=self._recalculate_preview).pack(anchor=tk.W, pady=2)
        ttk.Radiobutton(fmt_box, text=tr("export.fmt_brief_json", "🎯 Ознакомительный пакет (.ai_index + README -> один .json файл с DLP)"), variable=self.mode_var, value="brief_json", command=self._recalculate_preview).pack(anchor=tk.W, pady=2)
        ttk.Radiobutton(fmt_box, text=tr("export.fmt_full_zip", "🗜 Полный ZIP-архив проекта (один .zip файл для бэкапа)"), variable=self.mode_var, value="full_zip", command=self._recalculate_preview).pack(anchor=tk.W, pady=2)
        self.summary_lbl = ttk.Label(self.win, text="Файлов: 0", font=("Segoe UI", 9, "bold"))
        self.summary_lbl.pack(anchor=tk.W, padx=12, pady=(4, 2))
        list_frame = ttk.Frame(self.win)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=2)
        self.files_txt = scrolledtext.ScrolledText(list_frame, height=10, font=("Consolas", 9), state=tk.DISABLED)
        self.files_txt.pack(fill=tk.BOTH, expand=True)
        self.ready_box = ttk.LabelFrame(self.win, text=tr("export.ready_group", "Готово"), padding=(10, 8))
        self.ready_box.pack(fill=tk.X, padx=12, pady=(6, 6))
        self.ready_stats_lbl = ttk.Label(self.ready_box, text=tr("export.ready_hint", "Нажмите «Сохранить в dumps/» для формирования файла."), foreground="#475569")
        self.ready_stats_lbl.pack(anchor=tk.W)
        self.ready_path_lbl = ttk.Label(self.ready_box, text="", foreground="#0f172a")
        self.ready_path_lbl.pack(anchor=tk.W, pady=(2, 6))
        clip_bar = ttk.Frame(self.ready_box)
        clip_bar.pack(fill=tk.X)
        self.btn_folder = ttk.Button(clip_bar, text=tr("export.btn_folder", "📂 Папка"), command=self._open_folder, state=tk.DISABLED)
        self.btn_folder.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_open = ttk.Button(clip_bar, text=tr("export.btn_open", "▶ Открыть"), command=self._open_file, state=tk.DISABLED)
        self.btn_open.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_copy_path = ttk.Button(clip_bar, text=tr("export.btn_path", "📋 Путь"), command=self._copy_path, state=tk.DISABLED)
        self.btn_copy_path.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_copy_text = ttk.Button(clip_bar, text=tr("export.btn_copy_json_text", "📄 JSON как текст"), command=self._copy_text, state=tk.DISABLED)
        self.btn_copy_text.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_copy_file = ttk.Button(clip_bar, text=tr("export.btn_copy_json_file", "📎 JSON как файл"), command=self._copy_file, state=tk.DISABLED)
        self.btn_copy_file.pack(side=tk.LEFT)
        bottom = ttk.Frame(self.win, padding=(12, 6, 12, 12))
        bottom.pack(fill=tk.X)
        self.save_dumps_btn = tk.Button(bottom, text=tr("export.btn_save_dumps_long", "⚡ Сохранить в dumps/ и показать кнопки буфера"), bg="#0284c7", fg="white", activebackground="#0369a1", activeforeground="white", font=("Segoe UI", 9, "bold"), padx=12, pady=5, relief=tk.FLAT, command=self._save_to_dumps)
        self.save_dumps_btn.pack(side=tk.LEFT)
        ttk.Button(bottom, text=tr("export.btn_save_as_long", "💾 Выбрать путь (Сохранить как...)"), command=self._save_as).pack(side=tk.LEFT, padx=8)
        ttk.Button(bottom, text=tr("export.btn_close", "Закрыть"), command=self.win.destroy).pack(side=tk.RIGHT)

    def __init__(self, parent: tk.Misc, project_dir: str, dlp: Optional[BunkerDLP] = None, on_log: Optional[Callable[[str], None]] = None) -> None:
        self.win = tk.Toplevel(parent)
        self.win.title(tr("export.window_title", "Экспорт проекта в один файл"))
        self.win.geometry("680x560")
        self.win.minsize(600, 480)
        self.win.transient(parent)
        self.project_dir = Path(project_dir).resolve()
        self.dlp = dlp
        self.on_log = on_log
        self.mode_var = tk.StringVar(value="full_json")
        self._cached_files: List[Path] = []
        self._cached_payload: str = ""
        self._last_saved_path: Optional[Path] = None
        self._build_ui()
        self._recalculate_preview()
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
