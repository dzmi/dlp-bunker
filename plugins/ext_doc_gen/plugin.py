# -*- coding: utf-8 -*-
"""Опциональный плагин генерации Markdown-документации по AST проекта (stdlib)."""
import ast
import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv", "node_modules"}


def generate_markdown_reference(root: Path) -> str:
    out = ["# Автоматический справочник архитектуры и API", "", "## 1. Модули микроядра и скрипты", ""]
    for fp in sorted(root.rglob("*.py")):
        if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
            continue
        rel = fp.relative_to(root).as_posix()
        if rel.startswith("plugins/") or rel.startswith("tests/"):
            continue
        try:
            tree = ast.parse(fp.read_text(encoding="utf-8", errors="replace"), filename=rel)
        except Exception:
            continue
        doc = ast.get_docstring(tree) or ""
        out.append(f"### `{rel}`")
        if doc:
            out.append(f"> {doc.splitlines()[0]}")
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = ", ".join(a.arg for a in node.args.args)
                out.append(f"- `def {node.name}({args})` *(L{node.lineno})*")
            elif isinstance(node, ast.ClassDef):
                out.append(f"- `class {node.name}` *(L{node.lineno})*")
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        s_args = ", ".join(a.arg for a in sub.args.args)
                        out.append(f"  - `def {sub.name}({s_args})` *(L{sub.lineno})*")
        out.append("")

    out.extend(["## 2. Подключаемые расширения (`plugins/`)", ""])
    pdir = root / "plugins"
    if pdir.is_dir():
        for item in sorted(pdir.iterdir()):
            if item.is_dir() and (item / "plugin.py").is_file():
                meta = {"name": item.name, "title": item.name, "version": "1.0.0", "enabled": True}
                mf = item / "manifest.json"
                if mf.is_file():
                    try:
                        meta.update(json.loads(mf.read_text(encoding="utf-8")))
                    except Exception:
                        pass
                state_txt = "включён" if meta.get("enabled", True) else "отключён"
                out.append(f"- **`{meta['name']}`** (v{meta.get('version', '1.0.0')}, {state_txt}) — {meta.get('title', item.name)}")
    return "\n".join(out) + "\n"


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("doc_gen.tab", "📖 Документация"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("doc_gen.hint", "Автогенерация справочника по AST-дереву и манифестам плагинов"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

    box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=16)
    box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    def _build():
        root = Path(getattr(app, "project_path", Path.cwd()))
        md = generate_markdown_reference(root)
        box.delete("1.0", tk.END)
        box.insert("1.0", md)

    def _save_md():
        root = Path(getattr(app, "project_path", Path.cwd()))
        target = root / "docs" / "reference" / "AUTO_REFERENCE.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        txt = box.get("1.0", tk.END).strip() + "\n"
        target.write_text(txt, encoding="utf-8")
        if hasattr(app, "_refresh_tree"):
            app._refresh_tree()
        messagebox.showinfo(tr("doc_gen.saved_title", "Документация"), tr("doc_gen.saved_body", "Справочник сохранён:\n{path}").format(path=target), parent=app.root)

    def _copy_dlp():
        raw = box.get("1.0", tk.END).strip()
        safe, cnt = app.dlp.sanitize(raw)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe)
        app.root.update_idletasks()
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=tr("doc_gen.copied_status", "📖 Документация скопирована в буфер (DLP скрыто: {cnt})").format(cnt=cnt))

    ttk.Button(top, text=tr("doc_gen.gen_btn", "🔄 Сгенерировать"), command=_build).pack(side=tk.RIGHT)
    ttk.Button(top, text=tr("doc_gen.save_btn", "💾 Сохранить в docs/"), command=_save_md).pack(side=tk.RIGHT, padx=(0, 6))
    ttk.Button(top, text=tr("doc_gen.copy_dlp_btn", "🔒 В буфер (DLP)"), command=_copy_dlp).pack(side=tk.RIGHT, padx=(0, 6))
    _build()
