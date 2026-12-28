# -*- coding: utf-8 -*-
"""Плагин статического AST-аудита синтаксиса, секретов и изоляции микроядра."""
import ast
import re
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

from core.bunker_core import BunkerDLP
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv"}


def run_ast_audit(root: Path) -> list:
    issues = []
    py_files = [p for p in sorted(root.rglob("*.py")) if p.is_file() and not any(x in SKIP_DIRS for x in p.parts)]
    core_files = {"main.py"} | {f"core/{p.name}" for p in (root / "core").glob("*.py")} | {f"ui_core/{p.name}" for p in (root / "ui_core").glob("*.py")}
    probe_dlp = BunkerDLP(None)

    for fp in py_files:
        rel = fp.relative_to(root).as_posix()
        raw = fp.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(raw, filename=rel)
        except SyntaxError as exc:
            issues.append(tr("code_audit.issue_syntax", "[SYNTAX] {rel}:{ln} — {msg}").format(rel=rel, ln=exc.lineno, msg=exc.msg))
            continue

        if rel in core_files:
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for al in node.names:
                        if al.name.startswith("plugins"):
                            issues.append(tr("code_audit.issue_arch_import", "[ARCH] {rel}:{ln} — запрещённый импорт плагина в ядре ({mod})").format(rel=rel, ln=node.lineno, mod=al.name))
                elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("plugins"):
                    issues.append(tr("code_audit.issue_arch_from", "[ARCH] {rel}:{ln} — запрещённый импорт плагина в ядре ({mod})").format(rel=rel, ln=node.lineno, mod=node.module))

        if rel.startswith(("tests/", "examples/")):
            continue
        probe_dlp._forward.clear()
        probe_dlp._reverse.clear()
        probe_dlp._seq = 0
        clean_probe = re.sub(r"\b(?:127\.0\.0\.1|0\.0\.0\.0|255\.255\.255\.0|8\.8\.8\.8|10\.255\.255\.255|192\.168\.\d+\.\d+)\b", "LOCAL_IP", raw)
        clean_probe = re.sub(r"(?i)(?:password|passwd|pwd|secret|api_key|apikey|token|access_token)\s*[:=]\s*['\"](?:your_|example|test|none|changeme|placeholder|\*+|\.{3}|\{[^}]+\})[^'\"]*['\"]", "SAFE_TPL", clean_probe)
        clean_probe = re.sub(r"(?i)(?:(?:Bearer|Basic)\s+(?:\{[^}]+\}|example\S*|test\S*)|(?:password|passwd|pwd|secret|api_key|apikey|token)\s*[:=]\s*['\"](?:your_|example|test|none|changeme|placeholder|\*+|\.{3}|\{[^}]+\})[^'\"]*['\"])", "SAFE_TPL", clean_probe)
        clean_probe = re.sub(r"(?im)^(\s*(?:password|passwd|pwd|secret|api_key|apikey|token|access_token|secret_key|private_key|auth_token|host|server)\s*=\s*)(?:[a-zA-Z_][a-zA-Z0-9_]*\s*\[.*)$", r"\1SAFE_VAR", clean_probe)
        sanitized, hits = probe_dlp.sanitize(clean_probe)
        if hits > 0:
            kinds = sorted(set(re.findall(r"<DLP_([A-Z_]+)_\d+>", sanitized)))
            real_kinds = [k for k in kinds if k != "ENT"]
            if real_kinds:
                issues.append(tr("code_audit.issue_dlp", "[DLP] {rel} — найдены секреты/IP ({hits} совп.: {kinds})").format(rel=rel, hits=hits, kinds=", ".join(real_kinds)))

    return issues


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("code_audit.tab", "🩺 AST-аудит"))
    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    stat_lbl = ttk.Label(top, text=tr("code_audit.hint", "Нажмите 'Запустить AST-аудит' для проверки проекта"), font=("Segoe UI", 9, "bold"), foreground="#334155")
    stat_lbl.pack(side=tk.LEFT)
    out_box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9))
    out_box.pack(fill=tk.BOTH, expand=True)

    def _run():
        root = Path(getattr(app, "project_path", Path.cwd()))
        py_cnt = len([p for p in root.rglob("*.py") if p.is_file() and not any(x in SKIP_DIRS for x in p.parts)])
        issues = run_ast_audit(root)
        out_box.delete("1.0", tk.END)
        if not issues:
            stat_lbl.config(text=tr("code_audit.passed_status", "✅ Аудит пройден: 0 замечаний из {n} файлов").format(n=py_cnt), foreground="#15803d")
            out_box.insert("1.0", tr("code_audit.passed_body", "✅ Проверено файлов: {n}\n• Синтаксис Python: OK\n• Изоляция микроядра: OK\n• Утечки реальных секретов/IP: не обнаружены").format(n=py_cnt))
        else:
            stat_lbl.config(text=tr("code_audit.issues_status", "⚠️ Замечаний: {n} из {total} файлов").format(n=len(issues), total=py_cnt), foreground="#b45309")
            out_box.insert("1.0", tr("code_audit.issues_body", "⚠️ Найдено замечаний ({n}) из {total} файлов:\n\n{issues}").format(n=len(issues), total=py_cnt, issues="\n".join(issues)))

    def _copy_report():
        txt = out_box.get("1.0", tk.END).strip()
        if not txt:
            return
        safe_txt, _ = app.dlp.sanitize(txt) if hasattr(app, "dlp") and app.dlp else (txt, 0)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe_txt)
        stat_lbl.config(text=tr("code_audit.copied_status", "📋 Отчёт скопирован в буфер обмена (DLP)"), foreground="#0369a1")

    ttk.Button(top, text=tr("code_audit.run_btn", "🩺 Запустить AST-аудит"), command=_run).pack(side=tk.RIGHT)
    ttk.Button(top, text=tr("code_audit.copy_btn", "📋 Копировать отчёт"), command=_copy_report).pack(side=tk.RIGHT, padx=(0, 6))
    app.root.after(200, _run)
