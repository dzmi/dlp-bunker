import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from typing import Callable, Optional
from core.i18n import tr


class DebugLogDialog:
    def _log_path(self, key: str) -> Path:
        return self.studio_dir / "debug_log.txt" if key == "studio" else self.project_dir / "debug_log.txt"

    def _load_tab_content(self, key: str) -> str:
        fp = self._log_path(key)
        if not fp.exists():
            return tr("debug_log.default_content", "# Журнал задач и отладки\n\n- [ ] Новая задача\n")
        return fp.read_text(encoding="utf-8", errors="replace")

    def _save_current(self, silent: bool = False) -> bool:
        key = self._current_key
        fp = self._log_path(key)
        try:
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(self.editor.get("1.0", tk.END).rstrip() + "\n", encoding="utf-8")
            self._buffers[key] = self.editor.get("1.0", tk.END)
            if not silent and self.status_lbl is not None:
                self.status_lbl.config(text=tr("debug_log.saved_status", "🐞 Журнал задач сохранён: {name}").format(name=fp.name))
            return True
        except Exception as exc:
            messagebox.showerror(tr("debug_log.save_error_title", "Журнал задач"), tr("debug_log.save_error_body", "Ошибка сохранения: {err}").format(err=exc), parent=self.win)
            return False

    def _insert_bug(self) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.editor.insert(tk.END, tr("debug_log.bug_template", "\n- [ ] [БАГ {ts}] Описание проблемы: ").format(ts=ts))
        self.editor.see(tk.END)
        self.editor.focus_set()

    def _insert_feature(self) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.editor.insert(tk.END, tr("debug_log.feature_template", "\n- [ ] [УЛУЧШЕНИЕ {ts}] Идея: ").format(ts=ts))
        self.editor.see(tk.END)
        self.editor.focus_set()

    def _update_tab_styles(self) -> None:
        for key, btn in self._tab_btns.items():
            active = key == self._current_key
            btn.config(
                relief=tk.FLAT,
                bg="#2563eb" if active else "#e2e8f0",
                fg="#ffffff" if active else "#334155",
                activebackground="#1d4ed8" if active else "#cbd5e1",
                activeforeground="#ffffff" if active else "#0f172a",
                font=("Segoe UI", 9, "bold" if active else "normal"),
            )

    def _highlight_syntax(self) -> None:
        for tag in ("hdr", "todo", "done"):
            self.editor.tag_remove(tag, "1.0", tk.END)
        lines = self.editor.get("1.0", tk.END).splitlines()
        for idx, ln in enumerate(lines, 1):
            s = ln.lstrip()
            if s.startswith("#"):
                self.editor.tag_add("hdr", f"{idx}.0", f"{idx}.end")
            elif s.startswith("- [x]") or s.startswith("- [X]"):
                self.editor.tag_add("done", f"{idx}.0", f"{idx}.end")
            elif s.startswith("- [ ]"):
                self.editor.tag_add("todo", f"{idx}.0", f"{idx}.end")

    def _send_tasks_to_ai(self) -> None:
        app_obj = getattr(self.win.master, "_bunker_app", None)
        raw = self.editor.get("1.0", tk.END).strip()
        if not raw:
            return
        if app_obj and hasattr(app_obj, "dlp"):
            safe_txt, masked = app_obj.dlp.sanitize(raw)
            pkg = tr("debug_log.tasks_to_ai_prefix", "Актуальный список задач и багов проекта (debug_log.txt). Изучи открытые пункты (- [ ]):\n\n") + safe_txt
            self.win.clipboard_clear()
            self.win.clipboard_append(pkg)
            self.win.update_idletasks()
            app_obj._bunker_outbound = pkg
            app_obj._bunker_outbound_as_text = True
            app_obj._bunker_active_tab_id = ""
            app_obj._bunker_push_seq = int(getattr(app_obj, "_bunker_push_seq", 0)) + 1
            if self.status_lbl is not None:
                self.status_lbl.config(text=tr("debug_log.tasks_sent_status", "🐞 Задачи очищены DLP (скрыто: {masked}) и переданы в ИИ!").format(masked=masked))
        else:
            self.win.clipboard_clear()
            self.win.clipboard_append(raw)

    def _switch_tab(self, new_key: str) -> None:
        if new_key == self._current_key:
            return
        self._buffers[self._current_key] = self.editor.get("1.0", tk.END)
        self._current_key = new_key
        self.path_lbl.config(text=f"📄 {self._log_path(new_key)}")
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", self._buffers[new_key])
        self._update_tab_styles()

    def _save_and_close(self) -> None:
        self._buffers[self._current_key] = self.editor.get("1.0", tk.END)
        for key in ("project", "studio"):
            fp = self._log_path(key)
            txt = self._buffers.get(key, "")
            if fp.exists() or txt.strip() != tr("debug_log.default_content", "# Журнал задач и отладки\n\n- [ ] Новая задача\n").strip():
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(txt.rstrip() + "\n", encoding="utf-8")
        if self.status_lbl is not None:
            self.status_lbl.config(text=tr("debug_log.all_saved_status", "🐞 Журнал задач (debug_log.txt) сохранён"))
        self.win.destroy()

    def _build_ui(self) -> None:
        self.win.configure(bg="#ffffff")
        hdr = tk.Frame(self.win, bg="#f8fafc", padx=16, pady=10)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text=tr("debug_log.header", "🐞 Журнал задач и багов (debug_log.txt)"), font=("Segoe UI", 11, "bold"), bg="#f8fafc", fg="#0f172a").pack(anchor=tk.W)
        tk.Label(hdr, text=tr("debug_log.subheader", "Локальный трекер задач проекта • Ctrl+S — сохранить без закрытия"), font=("Segoe UI", 8), bg="#f8fafc", fg="#64748b").pack(anchor=tk.W, pady=(2, 0))
        ttk.Separator(self.win, orient=tk.HORIZONTAL).pack(fill=tk.X)

        tabs_bar = tk.Frame(self.win, bg="#f1f5f9", padx=16, pady=6)
        tabs_bar.pack(fill=tk.X)
        self._tab_btns = {}
        btn_p = tk.Button(tabs_bar, text=tr("debug_log.tab_project", "📁 Проект: {name}").format(name=self.project_dir.name), relief=tk.FLAT, bd=0, padx=12, pady=4, cursor="hand2", command=lambda: self._switch_tab("project"))
        btn_p.pack(side=tk.LEFT, padx=(0, 6))
        btn_s = tk.Button(tabs_bar, text=tr("debug_log.tab_studio", "🛠 Доработка Бункера"), relief=tk.FLAT, bd=0, padx=12, pady=4, cursor="hand2", command=lambda: self._switch_tab("studio"))
        btn_s.pack(side=tk.LEFT)
        self._tab_btns["project"] = btn_p
        self._tab_btns["studio"] = btn_s

        path_bar = tk.Frame(self.win, bg="#ffffff", padx=16, pady=4)
        path_bar.pack(fill=tk.X)
        self.path_lbl = tk.Label(path_bar, text=f"📄 {self._log_path('project')}", font=("Consolas", 8), bg="#ffffff", fg="#64748b")
        self.path_lbl.pack(anchor=tk.W)

        bot = tk.Frame(self.win, bg="#f8fafc", padx=16, pady=8)
        bot.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Separator(self.win, orient=tk.HORIZONTAL).pack(side=tk.BOTTOM, fill=tk.X)
        tk.Button(bot, text=tr("debug_log.save_and_close", "💾 Сохранить и закрыть"), bg="#16a34a", fg="#fff", activebackground="#15803d", activeforeground="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=4, relief=tk.FLAT, cursor="hand2", command=self._save_and_close).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(bot, text=tr("debug_log.insert_bug", "➕ Баг"), command=lambda: (self._insert_bug(), self._highlight_syntax())).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(bot, text=tr("debug_log.insert_feature", "✨ Идея"), command=lambda: (self._insert_feature(), self._highlight_syntax())).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(bot, text=tr("debug_log.send_to_ai", "🤖 В ИИ (DLP)"), command=self._send_tasks_to_ai).pack(side=tk.LEFT)
        ttk.Button(bot, text=tr("debug_log.close", "Закрыть"), command=self.win.destroy).pack(side=tk.RIGHT)

        ed_wrap = tk.Frame(self.win, bg="#ffffff", padx=16, pady=4)
        ed_wrap.pack(fill=tk.BOTH, expand=True)
        self.editor = scrolledtext.ScrolledText(
            ed_wrap, font=("Consolas", 10), undo=True, wrap=tk.WORD,
            bg="#ffffff", fg="#0f172a", padx=10, pady=8,
            relief=tk.SOLID, bd=1, highlightthickness=1, highlightbackground="#cbd5e1", highlightcolor="#2563eb",
        )
        self.editor.tag_config("hdr", foreground="#1d4ed8", font=("Consolas", 10, "bold"))
        self.editor.tag_config("todo", foreground="#b45309")
        self.editor.tag_config("done", foreground="#15803d")
        self.editor.pack(fill=tk.BOTH, expand=True)
        self.editor.insert("1.0", self._buffers["project"])
        def _on_ctrl_edit(e):
            if e.keycode == 86:
                try:
                    txt = self.win.clipboard_get()
                    try:
                        self.editor.delete(tk.SEL_FIRST, tk.SEL_LAST)
                    except tk.TclError:
                        pass
                    self.editor.insert(tk.INSERT, txt)
                    self.win.after_idle(self._highlight_syntax)
                except Exception:
                    pass
                return "break"
            if e.keycode == 67:
                try:
                    sel_txt = self.editor.get(tk.SEL_FIRST, tk.SEL_LAST)
                    self.win.clipboard_clear()
                    self.win.clipboard_append(sel_txt)
                except tk.TclError:
                    pass
                return "break"
            if e.keycode == 88:
                try:
                    sel_txt = self.editor.get(tk.SEL_FIRST, tk.SEL_LAST)
                    self.win.clipboard_clear()
                    self.win.clipboard_append(sel_txt)
                    self.editor.delete(tk.SEL_FIRST, tk.SEL_LAST)
                    self.win.after_idle(self._highlight_syntax)
                except tk.TclError:
                    pass
                return "break"
            if e.keycode == 65:
                self.editor.tag_add(tk.SEL, "1.0", "end-1c")
                return "break"
        self.editor.bind("<Control-KeyPress>", _on_ctrl_edit, add="+")
        self.editor.bind("<KeyRelease>", lambda _e: self._highlight_syntax())
        self._highlight_syntax()

    def __init__(self, parent: tk.Misc, project_dir: str, studio_dir: Optional[str] = None, status_lbl: Optional[tk.Label] = None) -> None:
        self.win = tk.Toplevel(parent)
        self.win.title(tr("debug_log.title", "Журнал задач и багов (debug_log.txt)"))
        self.win.geometry("760x540")
        self.win.minsize(620, 420)
        self.win.transient(parent)
        self.project_dir = Path(project_dir).resolve()
        self.studio_dir = Path(studio_dir).resolve() if studio_dir else Path(__file__).resolve().parent.parent
        self.status_lbl = status_lbl
        self._current_key = "project"
        self._buffers = {"project": self._load_tab_content("project"), "studio": self._load_tab_content("studio")}
        self._build_ui()
        self._update_tab_styles()
        def _on_ctrl_s(_e):
            self._save_current(silent=False)
            return "break"
        self.win.bind("<Control-s>", _on_ctrl_s)
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
