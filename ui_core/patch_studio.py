# -*- coding: utf-8 -*-
"""Диалог вставки JSON-патча с автоочисткой, валидацией и предпросмотром плана."""
import json
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
from core.bunker_core import extract_clean_json
from core.i18n import tr

_HISTORY = []


class PatchStudioDialog:
    def __init__(self, parent, patcher, dlp=None, initial_text="", on_applied=None, auto_preview: bool = False):
        self.parent = parent
        self.win = tk.Toplevel(parent)
        self.win.title(tr("patch_studio.title", "📋 Вставка JSON-патча (автоочистка и предпросмотр плана)"))
        self.win.geometry("820x560")
        self.win.transient(parent)
        self.win.lift()
        self.win.focus_force()
        self.patcher = patcher
        self.dlp = dlp
        self.on_applied = on_applied

        hdr = ttk.Frame(self.win, padding=(10, 8, 10, 4))
        hdr.pack(fill=tk.X)
        ttk.Label(hdr, text=tr("patch_studio.title", "📋 Вставка JSON-патча (автоочистка и предпросмотр плана)"), font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        self.badge = tk.Label(hdr, text=tr("patch_studio.badge_wait", "⚪ Ожидание JSON"), bg="#f1f5f9", fg="#475569", font=("Segoe UI", 8, "bold"), padx=8, pady=2, relief=tk.GROOVE)
        self.badge.pack(side=tk.RIGHT)

        tbar = ttk.Frame(self.win, padding=(10, 2, 10, 4))
        tbar.pack(fill=tk.X)
        ttk.Button(tbar, text=tr("patch_studio.paste_btn", "📋 Вставить из буфера"), command=self._paste).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(tbar, text=tr("patch_studio.format_btn", "✨ Форматировать"), command=self._format_json).pack(side=tk.LEFT, padx=(0, 4))
        self.hist_btn = ttk.Button(tbar, text=tr("patch_studio.history_btn", "🕒 История ({n})").format(n=len(_HISTORY)), command=self._show_history)
        self.hist_btn.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(tbar, text=tr("patch_studio.rollback_last", "↩️ Откатить последний"), command=self._rollback_last).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(tbar, text=tr("patch_studio.clear_btn", "🧹 Очистить"), command=self._clear).pack(side=tk.RIGHT)

        self.txt = scrolledtext.ScrolledText(self.win, wrap=tk.NONE, font=("Consolas", 10), undo=True)
        self.txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)
        self.txt.bind("<KeyRelease>", lambda _e: self._validate_live())
        self.win.bind("<Control-Return>", lambda _e: self._apply())

        self.plan_lbl = ttk.Label(self.win, text=tr("patch_studio.plan_empty", "План (0 опер.): —"), foreground="#334155", font=("Segoe UI", 8, "bold"), padding=(10, 2))
        self.plan_lbl.pack(fill=tk.X)

        opts = ttk.Frame(self.win, padding=(10, 2, 10, 6))
        opts.pack(fill=tk.X)
        self.no_desan_var = tk.BooleanVar(value=False)
        def _on_toggle_no_dlp():
            if self.no_desan_var.get():
                app_obj = getattr(self.parent, "_bunker_app", None)
                ok_pwd = app_obj.verify_dlp_password(self.win, tr("patch_studio.dlp_off_prompt", "Отключение DLP-фильтра")) if (app_obj and hasattr(app_obj, "verify_dlp_password")) else False
                if not ok_pwd:
                    self.no_desan_var.set(False)
                    return
            self._validate_live()
        ttk.Checkbutton(opts, text=tr("patch_studio.no_desanitize", "🔓 Без десанитизации (чистый JSON)"), variable=self.no_desan_var, command=_on_toggle_no_dlp).pack(side=tk.LEFT, padx=(0, 12))
        self.partial_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text=tr("patch_studio.valid_only", "⚡ Валидные сразу (сбойные→ИИ)"), variable=self.partial_var).pack(side=tk.LEFT, padx=(0, 10))
        self.confirm_diff_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text=tr("patch_studio.diff_before", "👁️ Diff перед записью"), variable=self.confirm_diff_var).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(opts, text=tr("patch_studio.autofix_label", "Автофикс:")).pack(side=tk.LEFT, padx=(0, 4))
        self.autofix_var = tk.StringVar(value="Авто")
        ttk.Combobox(opts, textvariable=self.autofix_var, values=["Авто", "Ручной", "Выкл"], state="readonly", width=8).pack(side=tk.LEFT)

        bot = ttk.Frame(self.win, padding=(10, 4, 10, 10))
        bot.pack(fill=tk.X)
        self.btn_dry = ttk.Button(bot, text=tr("patch_studio.dry_run", "🔍 Проверить (Dry-Run)"), command=self._preview)
        self.btn_dry.pack(side=tk.LEFT)
        ttk.Button(bot, text=tr("patch_studio.cancel", "Отмена"), command=self.win.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        self.btn_apply = tk.Button(bot, text=tr("patch_studio.apply_btn", "▶ Применить патч (Ctrl+Enter)"), command=self._apply, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=14, pady=4)
        self.btn_apply.pack(side=tk.RIGHT)

        if initial_text:
            self.txt.delete("1.0", tk.END)
            self.txt.insert("1.0", initial_text)
        else:
            self._paste(silent=True)
        self._validate_live()
        if auto_preview and getattr(self, "_mode", "") == "patch":
            self.win.after(80, self._preview)

    def set_text(self, text: str, auto_preview: bool = False):
        self.txt.delete("1.0", tk.END)
        if text:
            self.txt.insert("1.0", text)
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
        self._validate_live()
        if auto_preview and getattr(self, "_mode", "") == "patch":
            self.win.after(80, self._preview)

    def _get_clean(self) -> str:
        raw = extract_clean_json(self.txt.get("1.0", tk.END).strip())
        if self.dlp and not self.no_desan_var.get():
            raw = self.dlp.restore(raw)
        return raw

    def _validate_live(self):
        raw = self.txt.get("1.0", tk.END).strip()
        self._mode = "empty"
        if not raw:
            self.badge.config(text=tr("patch_studio.badge_wait", "⚪ Ожидание JSON"), bg="#f1f5f9", fg="#475569")
            self.plan_lbl.config(text=tr("patch_studio.plan_empty", "План (0 опер.): —"))
            self.btn_apply.config(text=tr("patch_studio.apply_btn", "▶ Применить патч (Ctrl+Enter)"), bg="#16a34a", fg="#fff", state=tk.NORMAL)
            self.btn_dry.config(state=tk.NORMAL)
            return
        try:
            data = json.loads(self._get_clean())
            if isinstance(data, dict) and ("need_slices" in data or data.get("need_ast")):
                self._mode = "slices"
                reqs = data.get("need_slices") or []
                cnt = len(reqs) + (1 if data.get("need_ast") else 0)
                self.badge.config(text=tr("patch_studio.slices_badge", "🔎 Запрос срезов: {n} поз.").format(n=cnt), bg="#dbeafe", fg="#1d4ed8")
                parts = ["🗺️ AST-карта"] if data.get("need_ast") else []
                for r in reqs:
                    f = str(r.get("file") or "?")
                    ln = r.get("lines")
                    spec = ", ".join(r.get("symbols") or []) or (f"L{ln[0]}..{ln[1]}" if isinstance(ln, list) and len(ln) == 2 else tr("patch_studio.fragment", "фрагмент"))
                    parts.append(f"📄 {f} [{spec}]")
                self.plan_lbl.config(text=tr("patch_studio.context_request", "Запрос контекста: ") + (" • ".join(parts) or tr("patch_studio.empty_list", "пусто")))
                self.btn_apply.config(text=tr("patch_studio.collect_slices", "📋 Собрать срезы в буфер (Ctrl+Enter)"), bg="#2563eb", fg="#fff", state=tk.NORMAL)
                self.btn_dry.config(state=tk.DISABLED)
                return
            acts = data.get("actions") if isinstance(data, dict) else None
            if isinstance(acts, list) and not acts:
                self._mode = "empty"
                nxt = str(data.get("next_step") or tr("patch_studio.ai_idle", "ИИ готов к работе (0 действий)"))
                self.badge.config(text=tr("patch_studio.ai_status_badge", "ℹ️ Статус ИИ (0 действий)"), bg="#e0f2fe", fg="#0369a1")
                self.plan_lbl.config(text=tr("patch_studio.ai_msg", "Сообщение ИИ: {msg}").format(msg=nxt))
                self.btn_apply.config(text=tr("patch_studio.no_changes", "ℹ️ Нет изменений для записи"), bg="#64748b", fg="#fff", state=tk.DISABLED)
                self.btn_dry.config(state=tk.DISABLED)
                return
            if isinstance(acts, list) and acts:
                self._mode = "patch"
                self.badge.config(text=tr("patch_studio.valid_json", "✅ Валидный JSON: {n} действ.").format(n=len(acts)), bg="#dcfce7", fg="#15803d")
                items = [f"✏️ {a.get('file', '?')} ({'create' if a.get('action') == 'create_file' else 'edit'})" for a in acts]
                self.plan_lbl.config(text=tr("patch_studio.plan_prefix", "План ({n} опер.): ").format(n=len(acts)) + " • ".join(dict.fromkeys(items)))
                self.btn_apply.config(text=tr("patch_studio.apply_btn", "▶ Применить патч (Ctrl+Enter)"), bg="#16a34a", fg="#fff", state=tk.NORMAL)
                self.btn_dry.config(state=tk.NORMAL)
                return
            raise ValueError(tr("patch_studio.expect_error", "ожидается JSON с 'actions' или 'need_slices'"))
        except Exception as exc:
            if self._looks_like_python(raw):
                self._mode = "python_blocked"
                self.badge.config(text=tr("patch_studio.raw_python_badge", "⛔ Обычный Python-код (не патч)"), bg="#fef3c7", fg="#b45309")
                self.plan_lbl.config(text=tr("patch_studio.raw_python_block", "Блокировка: вставлен сырой Python-код. Применение через окно патчей запрещено."))
                self.btn_apply.config(text=tr("patch_studio.raw_python_btn", "⛔ Сырой Python запрещён"), bg="#94a3b8", fg="#f1f5f9", state=tk.DISABLED)
                self.btn_dry.config(state=tk.DISABLED)
            else:
                self._mode = "error"
                self.badge.config(text=tr("patch_studio.json_error_badge", "❌ Ошибка JSON"), bg="#fee2e2", fg="#b91c1c")
                self.plan_lbl.config(text=tr("patch_studio.json_error_prefix", "Ошибка разбора: {err}").format(err=exc))
                self.btn_apply.config(text=tr("patch_studio.apply_btn", "▶ Применить патч (Ctrl+Enter)"), bg="#16a34a", fg="#fff", state=tk.NORMAL)
                self.btn_dry.config(state=tk.NORMAL)

    def _paste(self, silent: bool = False):
        try:
            clip = self.win.clipboard_get()
            if clip and clip.strip():
                self.txt.delete("1.0", tk.END)
                self.txt.insert("1.0", clip.strip())
                self._validate_live()
        except Exception:
            if not silent:
                messagebox.showwarning(tr("patch_studio.clipboard_title", "Буфер обмена"), tr("patch_studio.clipboard_empty", "Буфер обмена пуст или недоступен."), parent=self.win)

    def _format_json(self):
        try:
            obj = json.loads(self._get_clean())
            self.txt.delete("1.0", tk.END)
            self.txt.insert("1.0", json.dumps(obj, ensure_ascii=False, indent=2))
            self._validate_live()
        except Exception as exc:
            self._show_err(tr("patch_studio.format_invalid", "Форматирование — Невалидный JSON: {err}").format(err=exc), self.txt.get("1.0", tk.END).strip())

    def _clear(self):
        self.txt.delete("1.0", tk.END)
        self._validate_live()

    def _rollback_last(self):
        if not messagebox.askyesno(tr("patch_studio.rollback_title", "Откат патча"), tr("patch_studio.rollback_confirm", "Восстановить файлы из последней резервной копии патчера?"), parent=self.win):
            return
        ok, msg = self.patcher.rollback_last()
        if ok:
            if callable(self.on_applied):
                self.on_applied(msg)
            messagebox.showinfo(tr("patch_studio.rollback_done", "Откат выполнен"), msg, parent=self.win)
        else:
            messagebox.showwarning(tr("patch_studio.rollback_impossible", "Откат невозможен"), msg, parent=self.win)

    def _show_history(self):
        if not _HISTORY:
            messagebox.showinfo(tr("patch_studio.history_title", "История"), tr("patch_studio.history_empty", "История применённых патчей пока пуста."), parent=self.win)
            return
        menu = tk.Menu(self.win, tearoff=0)
        for idx, item in enumerate(reversed(_HISTORY[-10:]), 1):
            lbl = f"#{idx} ({len(item)} симв.)"
            menu.add_command(label=lbl, command=lambda s=item: (self.txt.delete("1.0", tk.END), self.txt.insert("1.0", s), self._validate_live()))
        menu.tk_popup(self.hist_btn.winfo_rootx(), self.hist_btn.winfo_rooty() + self.hist_btn.winfo_height())

    def _show_err(self, err_msg: str, raw_payload: str):
        app_obj = getattr(self.parent, "_bunker_app", None)
        if app_obj and hasattr(app_obj, "show_ai_patch_error"):
            def _on_ai_replied(reply: str):
                cleaned = extract_clean_json(reply) or reply
                self.txt.delete("1.0", tk.END)
                self.txt.insert("1.0", cleaned)
                self._validate_live()
            app_obj.show_ai_patch_error(err_msg, raw_payload, parent=self.win, target_box=self.txt, on_fixed=_on_ai_replied)
        else:
            messagebox.showerror(tr("patch_studio.patch_error_title", "Ошибка патча"), err_msg, parent=self.win)

    def _show_diff_dialog(self, diff_text: str, on_confirm=None):
        dlg = tk.Toplevel(self.win)
        dlg.title(tr("patch_studio.diff_title", "🔍 Предпросмотр изменений (Unified Diff)"))
        dlg.geometry("860x580")
        dlg.transient(self.win)
        dlg.grab_set()
        lines = diff_text.splitlines()
        added = sum(1 for ln in lines if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in lines if ln.startswith("-") and not ln.startswith("---"))
        ttk.Label(dlg, text=tr("patch_studio.diff_hint", "Проверьте изменения перед записью на диск (+{added} / -{removed} строк):").format(added=added, removed=removed), font=("Segoe UI", 9, "bold"), padding=(10, 8, 10, 4)).pack(anchor=tk.W)
        box = scrolledtext.ScrolledText(dlg, wrap=tk.NONE, font=("Consolas", 9), bg="#0f172a", fg="#e2e8f0")
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)
        box.tag_config("add", foreground="#4ade80")
        box.tag_config("del", foreground="#f87171")
        box.tag_config("hdr", foreground="#38bdf8", font=("Consolas", 9, "bold"))
        for line in lines:
            tag = "add" if line.startswith("+") and not line.startswith("+++") else ("del" if line.startswith("-") and not line.startswith("---") else ("hdr" if line.startswith(("@@", "---", "+++", "✅")) else ""))
            box.insert(tk.END, line + "\n", (tag,) if tag else ())
        box.config(state=tk.DISABLED)
        bot = ttk.Frame(dlg, padding=(10, 6, 10, 10))
        bot.pack(fill=tk.X)
        if on_confirm:
            tk.Button(bot, text=tr("patch_studio.diff_confirm", "✅ Подтвердить и записать на диск"), command=lambda: (dlg.destroy(), on_confirm()), bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=4).pack(side=tk.LEFT)
        ttk.Button(bot, text=tr("patch_studio.diff_cancel", "Отмена / Закрыть"), command=dlg.destroy).pack(side=tk.RIGHT)

    def _preview(self):
        raw_orig = self.txt.get("1.0", tk.END).strip()
        try:
            clean = self._get_clean()
        except Exception as exc:
            self._show_err(tr("patch_studio.json_error_title", "Ошибка JSON: {err}").format(err=exc), raw_orig)
            return
        ok, rep = self.patcher.preview_payload(clean)
        if ok:
            self._show_diff_dialog(rep, on_confirm=lambda: self._apply(skip_diff=True))
        else:
            self._show_err(rep, raw_orig)

    def _apply(self, skip_diff: bool = False):
        mode = getattr(self, "_mode", "patch")
        if mode == "python_blocked":
            messagebox.showwarning(tr("patch_studio.python_blocked_title", "Заблокировано"), tr("patch_studio.python_blocked_msg", "Вставлен обычный код Python без JSON-обёртки 'actions'. Применение через окно JSON-патчей запрещено."), parent=self.win)
            return
        raw_orig = self.txt.get("1.0", tk.END).strip()
        if not raw_orig:
            return
        clean = self._get_clean()
        if mode == "slices":
            ok, res = self.patcher.extract_slices(clean)
            if not ok:
                self._show_err(tr("patch_studio.slices_error", "Ошибка запроса срезов: {err}").format(err=res), raw_orig)
                return
            if self.dlp and not self.no_desan_var.get():
                res, masked = self.dlp.sanitize(res)
                info = tr("patch_studio.slices_done_masked", "✅ Срезы собраны в буфер обмена (DLP скрыто: {masked})").format(masked=masked)
            else:
                info = tr("patch_studio.slices_done", "✅ Срезы собраны в буфер обмена")
            self.win.clipboard_clear()
            self.win.clipboard_append(res)
            self.win.update_idletasks()
            app_obj = getattr(self.parent, "_bunker_app", None)
            if app_obj is not None:
                app_obj._bunker_outbound = res
            if self.on_applied:
                self.on_applied(info)
            self.win.destroy()
            toast = tk.Toplevel(self.parent)
            toast.overrideredirect(True)
            toast.attributes("-topmost", True)
            tk.Label(toast, text=info + "\n" + tr("patch_studio.slices_toast_hint", "Вставьте в чат с ИИ (Ctrl+V или 📥 Из DLP-Бункера)"), bg="#15803d", fg="#fff", font=("Segoe UI", 9, "bold"), padx=14, pady=10, justify=tk.LEFT).pack()
            toast.update_idletasks()
            self.parent.update_idletasks()
            w, h = toast.winfo_width(), toast.winfo_height()
            x = self.parent.winfo_rootx() + max(0, (self.parent.winfo_width() - w) // 2)
            y = self.parent.winfo_rooty() + max(0, (self.parent.winfo_height() - h) // 2)
            toast.geometry(f"+{x}+{y}")
            toast.after(3000, lambda: toast.destroy() if toast.winfo_exists() else None)
            return
        try:
            if not skip_diff and getattr(self, "confirm_diff_var", None) and self.confirm_diff_var.get():
                ok_p, rep_p = self.patcher.preview_payload(clean)
                if not ok_p:
                    self._show_err(rep_p, raw_orig)
                    return
                self._show_diff_dialog(rep_p, on_confirm=lambda: self._apply(skip_diff=True))
                return
        except Exception as exc:
            import traceback
            self._show_err(tr("patch_studio.preview_error", "Ошибка предпросмотра/AST: {err}").format(err=str(exc) + "\n\n" + traceback.format_exc(limit=3)), raw_orig)
            return
        try:
            ok, rep = self.patcher.apply_payload(clean)
        except Exception as exc:
            import traceback
            self._show_err(tr("patch_studio.apply_error", "Ошибка применения патча: {err}").format(err=str(exc) + "\n\n" + traceback.format_exc(limit=3)), raw_orig)
            return
        if ok:
            if raw_orig not in _HISTORY:
                _HISTORY.append(raw_orig)
            if self.on_applied:
                self.on_applied(rep)
            try:
                self.win.grab_release()
            except Exception:
                pass
            messagebox.showinfo(tr("patch_studio.success_title", "Успех"), rep, parent=self.parent)
            try:
                self.win.destroy()
            except Exception:
                pass
            return
        if self.partial_var.get():
            try:
                parsed = json.loads(clean)
                acts = parsed.get("actions") or []
                ok_logs, fail_acts, fail_errs = [], [], []
                for a in acts:
                    sub_ok, sub_rep = self.patcher.apply_payload(json.dumps({"actions": [a]}, ensure_ascii=False))
                    if sub_ok:
                        ok_logs.append(sub_rep)
                    else:
                        fail_acts.append(a)
                        fail_errs.append(sub_rep)
                if ok_logs and fail_acts:
                    if self.on_applied:
                        self.on_applied("\n".join(ok_logs))
                    rem = json.dumps({"actions": fail_acts, "next_step": parsed.get("next_step", "")}, ensure_ascii=False, indent=2)
                    self.txt.delete("1.0", tk.END)
                    self.txt.insert("1.0", rem)
                    self._validate_live()
                    self._show_err(tr("patch_studio.partial_prefix", "Частично применено:\n") + "\n".join(ok_logs) + tr("patch_studio.partial_errors", "\n\nОшибки:\n") + "\n".join(fail_errs), rem)
                    return
            except Exception:
                pass
        self._show_err(rep, raw_orig)

    @staticmethod
    def _looks_like_python(text: str) -> bool:
        import ast
        s = text.strip()
        if not s or s.startswith("{"):
            return False
        try:
            tree = ast.parse(s)
            return any(isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.If, ast.For, ast.While, ast.Return)) for n in tree.body)
        except Exception:
            return False
