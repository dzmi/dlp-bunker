# -*- coding: utf-8 -*-
"""Плагин запуска тестов и скриптов с живыми логами, остановкой зависших процессов и копированием логов."""
import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from core.i18n import tr


def _kill_proc(holder: dict, log_fn, name: str) -> None:
    p = holder.get("proc")
    if p is not None and p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=1.5)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
        log_fn(tr("process_runner.proc_stopped", "\n🛑 Процесс [{name}] остановлен и сброшен.\n").format(name=name))
    else:
        log_fn(tr("process_runner.proc_not_found", "\nℹ️ Активный процесс [{name}] не найден (состояние сброшено).\n").format(name=name))
    holder["proc"] = None


def _stream_proc(app, holder: dict, cmd: list, cwd: str, log_fn, stat_lbl: ttk.Label, tag: str) -> None:
    def _worker():
        try:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
            holder["proc"] = proc
            for line in iter(proc.stdout.readline, ""):
                if line:
                    app.root.after(0, lambda s=line: log_fn(s))
            rc = proc.wait()
            holder["proc"] = None
            app.root.after(0, lambda: (log_fn(tr("process_runner.done_code", "\n[{tag}] Завершено с кодом: {rc}\n").format(tag=tag, rc=rc)), stat_lbl.config(text=tr("process_runner.done_status", "Готово (код {rc})").format(rc=rc))))
        except Exception as exc:
            holder["proc"] = None
            app.root.after(0, lambda e=str(exc): (log_fn(tr("process_runner.error_code", "\n❌ Ошибка [{tag}]: {err}\n").format(tag=tag, err=e)), stat_lbl.config(text=tr("process_runner.error_status", "Ошибка"))))
    threading.Thread(target=_worker, daemon=True).start()


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=6)
    app.nb.add(tab, text=tr("process_runner.tab", "🧪 Тесты и Запуск"))
    pw = ttk.PanedWindow(tab, orient=tk.VERTICAL)
    pw.pack(fill=tk.BOTH, expand=True)

    t_hold, g_hold = {"proc": None}, {"proc": None}

    f1 = ttk.LabelFrame(pw, text=tr("process_runner.tests_group", "🧪 Юнит-тесты проекта (tests/)"), padding=4)
    pw.add(f1, weight=1)
    b1 = ttk.Frame(f1)
    b1.pack(fill=tk.X, pady=(0, 4))
    st1 = ttk.Label(b1, text=tr("process_runner.waiting", "Ожидание"), foreground="#475569")
    def _setup_spyder_console(parent_box):
        box = scrolledtext.ScrolledText(parent_box, wrap=tk.WORD, font=("Consolas", 9), height=8, bg="#0b1120", fg="#e2e8f0", insertbackground="#fff")
        box.tag_config("err", foreground="#f87171")
        box.tag_config("warn", foreground="#fbbf24")
        box.tag_config("sys", foreground="#38bdf8")
        box.tag_config("ok", foreground="#4ade80")
        def _log(s: str):
            low = s.lower()
            tag = "err" if any(k in low for k in ("traceback", "error:", "exception", "failed", "❌", "🛑")) else ("warn" if "warning" in low or "⚠️" in low else ("sys" if s.startswith("\n[") or "завершено" in low else ("ok" if "код: 0" in low or "\nok\n" in low else "")))
            box.insert(tk.END, s, (tag,) if tag else ())
            box.see(tk.END)
        return box, _log

    box1, log1 = _setup_spyder_console(f1)
    box1.pack(fill=tk.BOTH, expand=True)

    def _run_tests():
        if t_hold["proc"] and t_hold["proc"].poll() is None:
            messagebox.showinfo(tr("process_runner.tests_title", "Тесты"), tr("process_runner.tests_running_msg", "Тесты уже выполняются."), parent=app.root)
            return
        box1.delete("1.0", tk.END)
        proj = getattr(app, "project_path", str(Path.cwd()))
        st1.config(text=tr("process_runner.tests_running", "⏳ Выполняются..."))
        _stream_proc(app, t_hold, [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], proj, log1, st1, "Тесты")

    ttk.Button(b1, text=tr("process_runner.run_all_tests", "▶ Запустить все тесты"), command=_run_tests).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Button(b1, text=tr("process_runner.stop_reset", "⏹ Остановить / Сброс"), command=lambda: (_kill_proc(t_hold, log1, "Тесты"), st1.config(text=tr("process_runner.reset", "Сброшено")))).pack(side=tk.LEFT, padx=(0, 6))
    st1.pack(side=tk.LEFT)
    ttk.Button(b1, text="🧹", width=3, command=lambda: box1.delete("1.0", tk.END)).pack(side=tk.RIGHT)
    def _copy_safe(w):
        txt = w.get("1.0", tk.END).strip()
        if not txt:
            return
        safe, cnt = app.dlp.sanitize(txt) if hasattr(app, "dlp") else (txt, 0)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe)
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=tr("process_runner.log_copied", "🛡️ Лог очищен DLP (скрыто: {cnt}) и скопирован в буфер").format(cnt=cnt))
    ttk.Button(b1, text=tr("process_runner.copy_logs", "📋 Скопировать логи"), command=lambda: _copy_safe(box1)).pack(side=tk.RIGHT, padx=(0, 4))

    f2 = ttk.LabelFrame(pw, text=tr("process_runner.script_group", "🚀 Запуск скрипта / приложения проекта"), padding=4)
    pw.add(f2, weight=1)
    b2 = ttk.Frame(f2)
    b2.pack(fill=tk.X, pady=(0, 4))
    script_v = tk.StringVar(value="main.py")
    ttk.Entry(b2, textvariable=script_v, width=26).pack(side=tk.LEFT, padx=(0, 4))
    st2 = ttk.Label(b2, text=tr("process_runner.stopped", "Остановлен"), foreground="#475569")
    box2, log2 = _setup_spyder_console(f2)
    box2.pack(fill=tk.BOTH, expand=True)
    def _send_err_to_ai(w, source_label: str):
        try:
            sel = w.get(tk.SEL_FIRST, tk.SEL_LAST).strip()
        except Exception:
            sel = ""
        raw = sel or w.get("1.0", tk.END).strip()
        if not raw:
            messagebox.showinfo(tr("process_runner.empty_log_title", "Пустой лог"), tr("process_runner.empty_log_body", "В консоли пока нет сообщений для отправки."), parent=app.root)
            return
        tail = raw if len(raw) <= 2600 else (tr("process_runner.log_truncated", "... [начало лога сокращено] ...\n") + raw[-2600:])
        safe_log, cnt = app.dlp.sanitize(tail) if hasattr(app, "dlp") else (tail, 0)
        pkg = tr("process_runner.err_to_ai_prefix", "Ошибка при выполнении ({src}). Проанализируй лог консоли, найди причину и выдай компактный JSON-патч для исправления:\n\n").format(src=source_label) + safe_log
        app.root.clipboard_clear()
        app.root.clipboard_append(pkg)
        app.root.update_idletasks()
        app._bunker_outbound = pkg
        app._bunker_outbound_as_text = True
        app._bunker_active_tab_id = ""
        app._bunker_push_seq = int(getattr(app, "_bunker_push_seq", 0)) + 1
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=tr("process_runner.err_sent_status", "🤖 Ошибка ({src}) очищена DLP (скрыто: {cnt}) и передана в чат ИИ!").format(src=source_label, cnt=cnt))
    bot1 = ttk.Frame(f1)
    bot1.pack(fill=tk.X, pady=(4, 0))
    tk.Button(bot1, text=tr("process_runner.tests_ai_btn", "🤖 Передать ошибку тестов в ИИ (DLP)"), command=lambda: _send_err_to_ai(box1, tr("process_runner.tests_source", "Тесты unittest")), bg="#dc2626", fg="#fff", font=("Segoe UI", 8, "bold"), padx=10, pady=2).pack(side=tk.RIGHT)
    bot2 = ttk.Frame(f2)
    bot2.pack(fill=tk.X, pady=(4, 0))
    tk.Button(bot2, text=tr("process_runner.run_ai_btn", "🤖 Передать ошибку запуска в ИИ (DLP)"), command=lambda: _send_err_to_ai(box2, script_v.get() or "main.py"), bg="#dc2626", fg="#fff", font=("Segoe UI", 8, "bold"), padx=10, pady=2).pack(side=tk.RIGHT)

    def _run_script():
        if g_hold["proc"] and g_hold["proc"].poll() is None:
            messagebox.showinfo(tr("process_runner.run_title", "Запуск"), tr("process_runner.run_running_msg", "Процесс уже запущен."), parent=app.root)
            return
        proj = Path(getattr(app, "project_path", str(Path.cwd()))).resolve()
        rel = script_v.get().strip()
        if hasattr(app, "patcher"):
            try:
                target = app.patcher._safe_path(rel)
            except ValueError as ve:
                messagebox.showerror(tr("process_runner.sec_block_title", "Блокировка безопасности"), str(ve), parent=app.root)
                return
        else:
            target = (proj / rel.replace("\\", "/").lstrip("/")).resolve()
            if proj != target and proj not in target.parents:
                messagebox.showerror(tr("process_runner.sec_block_title", "Блокировка безопасности"), tr("process_runner.sec_outside", "Выход за пределы проекта запрещён: {rel}").format(rel=rel), parent=app.root)
                return
        if not target.is_file() or target.suffix.lower() != ".py":
            messagebox.showwarning(tr("process_runner.file_not_found", "Файл не найден"), tr("process_runner.no_py_script", "Не найден .py скрипт: {rel}").format(rel=rel), parent=app.root)
            return
        box2.delete("1.0", tk.END)
        st2.config(text=tr("process_runner.running", "▶ Работает"))
        _stream_proc(app, g_hold, [sys.executable, "-u", str(target)], str(target.parent), log2, st2, rel)

    ttk.Button(b2, text=tr("process_runner.run_btn", "▶ Запустить"), command=_run_script).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Button(b2, text=tr("process_runner.stop_reset_hung", "⏹ Остановить / Сбросить зависший"), command=lambda: (_kill_proc(g_hold, log2, script_v.get()), st2.config(text=tr("process_runner.reset_done", "Сброшен")))).pack(side=tk.LEFT, padx=(0, 6))
    st2.pack(side=tk.LEFT)
    ttk.Button(b2, text="🧹", width=3, command=lambda: box2.delete("1.0", tk.END)).pack(side=tk.RIGHT)
    ttk.Button(b2, text=tr("process_runner.copy_logs", "📋 Скопировать логи"), command=lambda: _copy_safe(box2)).pack(side=tk.RIGHT, padx=(0, 4))
