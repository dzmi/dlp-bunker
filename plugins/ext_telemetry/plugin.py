# -*- coding: utf-8 -*-
"""Опциональный плагин телеметрии, статистики DLP и событий EventBus (stdlib)."""
import json
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import scrolledtext, ttk
from core.i18n import tr


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("telemetry.tab", "📊 Телеметрия"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    summary_lbl = ttk.Label(top, text=tr("telemetry.summary_default", "Сводка по проекту и DLP-сейфу"), font=("Segoe UI", 9, "bold"), foreground="#1565c0")
    summary_lbl.pack(side=tk.LEFT)

    box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=16)
    box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
    if hasattr(app, "_bind_ru_clipboard"):
        app._bind_ru_clipboard(box)

    events = []

    def _refresh():
        root = Path(getattr(app, "project_path", Path.cwd()))
        vault_f = root / ".codegen_studio" / "dlp_vault.json"
        broot = root / ".codegen_studio" / "bunker_backups"

        masked_total = 0
        custom_cnt = 0
        if vault_f.is_file():
            try:
                from core.dpapi_store import read_protected_json
                vdata = read_protected_json(vault_f, {})
                masked_total = len(vdata.get("forward") or {})
                custom_cnt = len(vdata.get("custom_terms") or [])
            except Exception:
                pass

        backups_cnt = len([d for d in broot.iterdir() if d.is_dir()]) if broot.is_dir() else 0
        skip = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv"}
        py_files = [p for p in root.rglob("*.py") if not any(x in skip for x in p.parts)]
        total_chars = sum(p.stat().st_size for p in py_files if p.is_file())
        est_tokens = total_chars // 4

        ast_len = len(app.patcher.build_ast_map()) if hasattr(app, "patcher") else 0
        ast_tokens = ast_len // 4
        saved_pct = int(round((1 - (ast_tokens / max(1, est_tokens))) * 100)) if est_tokens else 0

        summary_lbl.config(text=tr("telemetry.summary_line", "🛡️ Скрыто DLP: {masked} | Экономия AST-карты: ~{pct}% токенов").format(masked=masked_total, pct=max(0, saved_pct)))

        lines = [
            tr("telemetry.metrics_header", "=== МЕТРИКИ ПРОЕКТА И DLP-БУНКЕРА ==="),
            tr("telemetry.line_py_files", "• Python-файлов в проекте:        {n}").format(n=len(py_files)),
            tr("telemetry.line_total", "• Полный объём кода:              {chars} байт (~{tokens} токенов)").format(chars=f"{total_chars:,}", tokens=f"{est_tokens:,}"),
            tr("telemetry.line_ast", "• Объём AST-карты проекта:        {chars} симв. (~{tokens} токенов, экономия ~{pct}%)").format(chars=f"{ast_len:,}", tokens=f"{ast_tokens:,}", pct=max(0, saved_pct)),
            tr("telemetry.line_secrets", "• Уникальных секретов в DLP-сейфе: {masked} (пользовательских правил: {custom})").format(masked=masked_total, custom=custom_cnt),
            tr("telemetry.line_backups", "• Снимков отката (bunker_backups): {n}").format(n=backups_cnt),
            tr("telemetry.line_plugins", "• Активных расширений:            {n}").format(n=len(getattr(app.registry, 'loaded', {}))),
            tr("telemetry.events_header", "\n=== ЖУРНАЛ СОБЫТИЙ ТЕКУЩЕЙ СЕССИИ (EventBus) ==="),
        ]
        lines.extend(events[-30:] if events else [tr("telemetry.no_events", "(событий в текущей сессии пока не зафиксировано)")])
        box.delete("1.0", tk.END)
        box.insert("1.0", "\n".join(lines))

    def _log_ev(tag: str, detail: str):
        ts = datetime.now().strftime("%H:%M:%S")
        events.append(f"[{ts}] {tag}: {detail}")
        _refresh()

    bus.on("patch_applied", lambda ok, rep, _r: _log_ev("PATCH_OK" if ok else "PATCH_ERR", rep.splitlines()[0] if rep else ""))
    bus.on("patch_rollback", lambda ok, rep: _log_ev("ROLLBACK_OK" if ok else "ROLLBACK_ERR", rep))

    def _copy_metrics():
        txt = box.get("1.0", tk.END).strip()
        if not txt:
            return
        safe_txt, _ = app.dlp.sanitize(txt) if hasattr(app, "dlp") and app.dlp else (txt, 0)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe_txt)
        summary_lbl.config(text=tr("telemetry.copied_status", "📋 Метрики скопированы в буфер обмена (DLP)"), foreground="#0369a1")

    ttk.Button(top, text=tr("telemetry.refresh_btn", "🔄 Обновить метрики"), command=_refresh).pack(side=tk.RIGHT)
    ttk.Button(top, text=tr("telemetry.copy_btn", "📋 Копировать метрики"), command=_copy_metrics).pack(side=tk.RIGHT, padx=(0, 6))
    _refresh()
