# -*- coding: utf-8 -*-
"""Плагин экспорта: чистый переносимый ZIP с SHA256SUMS.txt, выборочная сборка плагинов и единый DLP-контекст."""
import datetime
import hashlib
import json
import tkinter as tk
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv", "node_modules"}
SKIP_EXT = {".pyc", ".pyo", ".bak", ".tmp", ".log"}
SKIP_FILES = {"debug_log.txt", "dlp_vault.json", "vault_key.bin"}


def _collect_clean_files(root: Path, allowed_plugins: set | None = None) -> list:
    out = []
    for fp in sorted(root.rglob("*")):
        if not fp.is_file():
            continue
        if fp.name in SKIP_FILES or fp.name.endswith(("_clean_bundle.json", "_bundle.json")):
            continue
        parts = fp.relative_to(root).parts
        if any(p in SKIP_DIRS or p.startswith(".") for p in parts):
            continue
        if fp.suffix.lower() in SKIP_EXT:
            continue
        if len(parts) >= 2 and parts[0] == "plugins" and allowed_plugins is not None:
            if parts[1] not in allowed_plugins:
                continue
        out.append(fp)
    return out


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("bundle_builder.tab", "📦 Экспорт и Сборка"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("bundle_builder.plugins_label", "Выберите плагины для включения в сборку:"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
    inc_tests_v = tk.BooleanVar(value=True)
    inc_docs_v = tk.BooleanVar(value=True)
    ttk.Checkbutton(top, text=tr("bundle_builder.include_tests", "Включить tests/"), variable=inc_tests_v).pack(side=tk.RIGHT, padx=(6, 0))
    ttk.Checkbutton(top, text=tr("bundle_builder.include_docs", "Включить docs/"), variable=inc_docs_v).pack(side=tk.RIGHT, padx=(6, 0))

    pw = ttk.PanedWindow(tab, orient=tk.HORIZONTAL)
    pw.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    left = ttk.LabelFrame(pw, text=tr("bundle_builder.modules_group", "🧩 Модули (plugins/)"), padding=6)
    pw.add(left, weight=1)
    canvas = tk.Canvas(left, highlightthickness=0)
    sb = ttk.Scrollbar(left, orient=tk.VERTICAL, command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=sb.set)
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    p_vars = {}
    root0 = Path(getattr(app, "project_path", Path.cwd()))
    if (root0 / "plugins").is_dir():
        for pdir in sorted((root0 / "plugins").iterdir()):
            if pdir.is_dir() and (pdir / "manifest.json").is_file():
                try:
                    meta = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
                    en = bool(meta.get("enabled", True))
                    title = meta.get("title", pdir.name)
                except Exception:
                    en, title = True, pdir.name
                v = tk.BooleanVar(value=en)
                p_vars[pdir.name] = v
                ttk.Checkbutton(inner, text=f"{pdir.name} — {title}", variable=v).pack(anchor="w", pady=1)

    right = ttk.LabelFrame(pw, text=tr("bundle_builder.log_group", "📋 Журнал сборки и контрольные суммы"), padding=6)
    pw.add(right, weight=1)
    log_box = scrolledtext.ScrolledText(right, wrap=tk.WORD, font=("Consolas", 9), height=12)
    log_box.pack(fill=tk.BOTH, expand=True)

    def _log(msg: str):
        log_box.insert(tk.END, msg + "\n")
        log_box.see(tk.END)

    def _build_zip():
        root = Path(getattr(app, "project_path", Path.cwd()))
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"{root.name}_portable_{ts}.zip"
        out_str = filedialog.asksaveasfilename(parent=app.root, title=tr("bundle_builder.save_zip_title", "Сохранить переносимый ZIP"), initialdir=str(root.parent), initialfile=default_name, defaultextension=".zip", filetypes=[("ZIP archive", "*.zip")])
        if not out_str:
            return
        allowed = {k for k, v in p_vars.items() if v.get()} if p_vars else None
        files = _collect_clean_files(root, allowed)
        if not inc_tests_v.get():
            files = [f for f in files if f.relative_to(root).parts[0] != "tests"]
        if not inc_docs_v.get():
            files = [f for f in files if f.relative_to(root).parts[0] != "docs"]
        log_box.delete("1.0", tk.END)
        sums = []
        with zipfile.ZipFile(out_str, "w", zipfile.ZIP_DEFLATED) as zf:
            for fp in files:
                rel = fp.relative_to(root).as_posix()
                data = fp.read_bytes()
                sha = hashlib.sha256(data).hexdigest()
                sums.append(f"{sha}  {rel}")
                zf.writestr(f"{root.name}/{rel}", data)
            zf.writestr(f"{root.name}/SHA256SUMS.txt", "\n".join(sums) + "\n")
        _log(tr("bundle_builder.log_files_built", "✅ Собрано файлов: {n} + SHA256SUMS.txt").format(n=len(files)))
        _log(tr("bundle_builder.log_archive", "📦 Архив: {path}").format(path=out_str))
        _log(tr("bundle_builder.log_secrets_excluded", "🛡️ Секреты (.codegen_studio/), дампы и кэш автоматически исключены."))
        messagebox.showinfo(tr("bundle_builder.export_done_title", "Экспорт завершён"), tr("bundle_builder.export_done_body", "Архив успешно создан ({n} файлов):\n{path}").format(n=len(files), path=out_str), parent=app.root)

    def _export_single_md():
        root = Path(getattr(app, "project_path", Path.cwd()))
        allowed = {k for k, v in p_vars.items() if v.get()} if p_vars else None
        files = _collect_clean_files(root, allowed)
        chunks = [tr("bundle_builder.md_header", "# Экспорт контекста проекта: {name}\n").format(name=root.name)]
        for fp in files:
            rel = fp.relative_to(root).as_posix()
            raw = fp.read_text(encoding="utf-8", errors="replace")
            safe, _ = app.dlp.sanitize(raw) if hasattr(app, "dlp") else (raw, 0)
            chunks.append(f"## {rel}\n```\n{safe}\n```")
        full_md = "\n\n".join(chunks)
        out_str = filedialog.asksaveasfilename(parent=app.root, title=tr("bundle_builder.save_md_title", "Сохранить единый Markdown (с DLP)"), initialdir=str(root.parent), initialfile=f"{root.name}_context_dlp.md", defaultextension=".md", filetypes=[("Markdown", "*.md"), ("Text", "*.txt")])
        if not out_str:
            return
        Path(out_str).write_text(full_md, encoding="utf-8")
        _log(tr("bundle_builder.log_md_saved", "📄 Единый DLP-контекст сохранён ({n} файлов): {path}").format(n=len(files), path=out_str))

    bot = ttk.Frame(tab)
    bot.pack(fill=tk.X)
    tk.Button(bot, text=tr("bundle_builder.build_zip_btn", "📦 Собрать чистый .ZIP (+ SHA256)"), command=_build_zip, bg="#1565c0", fg="#fff", font=("Segoe UI", 9, "bold"), padx=10, pady=3).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(bot, text=tr("bundle_builder.export_md_btn", "📄 Экспорт в единый .MD (с DLP)"), command=_export_single_md).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(bot, text=tr("bundle_builder.select_all", "☑ Выбрать все"), command=lambda: [v.set(True) for v in p_vars.values()]).pack(side=tk.RIGHT, padx=(4, 0))
    ttk.Button(bot, text=tr("bundle_builder.deselect_all", "☐ Снять все"), command=lambda: [v.set(False) for v in p_vars.values()]).pack(side=tk.RIGHT)
