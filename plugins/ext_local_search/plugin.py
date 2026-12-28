# -*- coding: utf-8 -*-
"""Опциональный плагин быстрого поиска по проекту с контекстом строк и DLP (stdlib)."""
import re
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv", "node_modules"}
ALLOWED_EXTS = {".py", ".json", ".md", ".txt", ".yaml", ".yml", ".toml", ".sql", ".js", ".ts", ".html"}


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("local_search.tab", "🔍 Поиск по коду"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("local_search.query_label", "Запрос / символ:"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    q_var = tk.StringVar()
    ent = ttk.Entry(top, textvariable=q_var, width=42)
    ent.pack(side=tk.LEFT, padx=(0, 6))

    res_box = scrolledtext.ScrolledText(tab, wrap=tk.NONE, font=("Consolas", 9), height=16)
    res_box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X)
    status_lbl = ttk.Label(bar, text=tr("local_search.hint", "Введите подстроку или несколько слов для поиска по проекту"), foreground="#1565c0")
    status_lbl.pack(side=tk.LEFT)

    def _run_search(_e=None):
        query = q_var.get().strip()
        if not query:
            return
        tokens = [t.lower() for t in re.split(r"\s+", query) if t]
        root = Path(getattr(app, "project_path", Path.cwd()))
        hits = []
        for fp in sorted(root.rglob("*")):
            if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
                continue
            if fp.suffix.lower() not in ALLOWED_EXTS:
                continue
            try:
                lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            except Exception:
                continue
            rel = fp.relative_to(root).as_posix()
            for idx, ln in enumerate(lines, 1):
                low = ln.lower()
                score = sum(1 for tok in tokens if tok in low)
                if score == len(tokens):
                    s_ln = max(1, idx - 2)
                    e_ln = min(len(lines), idx + 2)
                    snippet = "\n".join(f"{i:4d} | {lines[i-1]}" for i in range(s_ln, e_ln + 1))
                    hits.append((rel, idx, snippet))
                    if len(hits) >= 40:
                        break
            if len(hits) >= 40:
                break
        res_box.delete("1.0", tk.END)
        if not hits:
            res_box.insert("1.0", tr("local_search.no_matches", "По запросу '{q}' совпадений не найдено.").format(q=query))
            status_lbl.config(text=tr("local_search.matches_zero", "Совпадений: 0"), foreground="#b45309")
            return
        formatted = "\n\n".join(f"=== {rel} [L{ln}] ===\n{snip}" for rel, ln, snip in hits)
        res_box.insert("1.0", formatted)
        status_lbl.config(text=tr("local_search.matches_found", "Найдено совпадений: {n}").format(n=len(hits)), foreground="#15803d")

    def _copy_with_dlp():
        raw = res_box.get("1.0", tk.END).strip()
        if not raw:
            return
        safe, cnt = app.dlp.sanitize(raw)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe)
        app.root.update_idletasks()
        status_lbl.config(text=tr("local_search.copied_status", "🔒 Результаты скопированы в буфер ({chars} симв., DLP скрыто: {cnt})").format(chars=len(safe), cnt=cnt), foreground="#15803d")

    ttk.Button(top, text=tr("local_search.find_btn", "🔎 Найти"), command=_run_search).pack(side=tk.LEFT)
    ent.bind("<Return>", _run_search)
    tk.Button(bar, text=tr("local_search.copy_btn", "🔒 Скопировать найденное + DLP"), command=_copy_with_dlp, bg="#1565c0", fg="#fff", font=("Segoe UI", 9, "bold"), padx=10, pady=3).pack(side=tk.RIGHT)
