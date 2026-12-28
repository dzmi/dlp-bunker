# -*- coding: utf-8 -*-
"""Диалоговые окна управления правилами DLP и историей резервных копий патчей (stdlib)."""
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from core.i18n import tr, language as _i18n_language


def show_dlp_rules_dialog(app) -> None:
    if hasattr(app, "verify_dlp_password") and not app.verify_dlp_password(app.root, tr("dlp_rules.password_prompt", "Защита правил DLP")):
        return
    dlg = tk.Toplevel(app.root)
    dlg.title(tr("dlp_rules.title", "⚙️ Правила DLP и генератор списков последовательностей"))
    dlg.geometry("620x500")
    dlg.transient(app.root)

    seq_box = ttk.LabelFrame(dlg, text=tr("dlp_rules.seq_group", "🔢 Генератор последовательности (шаблон с {n} или {n:02d})"), padding=8)
    seq_box.pack(fill=tk.X, padx=10, pady=(8, 4))
    r1 = ttk.Frame(seq_box)
    r1.pack(fill=tk.X)
    ttk.Label(r1, text=tr("dlp_rules.template", "Шаблон:")).pack(side=tk.LEFT)
    tpl_v = tk.StringVar(value="PLC_SRV_{n:02d}")
    ttk.Entry(r1, textvariable=tpl_v, width=22).pack(side=tk.LEFT, padx=(4, 8))
    ttk.Label(r1, text=tr("dlp_rules.from", "От:")).pack(side=tk.LEFT)
    start_v = tk.StringVar(value="1")
    ttk.Entry(r1, textvariable=start_v, width=5).pack(side=tk.LEFT, padx=(2, 6))
    ttk.Label(r1, text=tr("dlp_rules.to", "До:")).pack(side=tk.LEFT)
    end_v = tk.StringVar(value="10")
    ttk.Entry(r1, textvariable=end_v, width=5).pack(side=tk.LEFT, padx=(2, 8))

    ttk.Label(dlg, text=tr("dlp_rules.terms_label", "Пользовательские стоп-слова и последовательности (по одному в строке):"), font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(4, 2))
    terms_txt = scrolledtext.ScrolledText(dlg, wrap=tk.WORD, font=("Consolas", 9), height=12)
    terms_txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))
    cur_terms = list(getattr(app.dlp, "_custom_terms", []) or [])
    terms_txt.insert("1.0", "\n".join(cur_terms))

    def _add_seq():
        tpl = tpl_v.get().strip()
        if "{n" not in tpl:
            messagebox.showwarning("Шаблон", "Укажите в шаблоне маркер {n} или {n:02d}, например: SRV_{n:02d}", parent=dlg)
            return
        try:
            a, b = int(start_v.get()), int(end_v.get())
            step = 1 if b >= a else -1
            gen = [tpl.format(n=i) for i in range(a, b + step, step)][:500]
        except Exception as exc:
            messagebox.showerror("Ошибка шаблона", str(exc), parent=dlg)
            return
        existing = [x.strip() for x in terms_txt.get("1.0", tk.END).splitlines() if x.strip()]
        merged = list(dict.fromkeys(existing + gen))
        terms_txt.delete("1.0", tk.END)
        terms_txt.insert("1.0", "\n".join(merged))

    ttk.Button(r1, text=tr("dlp_rules.add_seq", "➕ Добавить список"), command=_add_seq).pack(side=tk.RIGHT)

    def _save_rules():
        items = [x.strip() for x in re.split(r"[\r\n,;]+", terms_txt.get("1.0", tk.END)) if x.strip()]
        clean = list(dict.fromkeys(items))
        if hasattr(app.dlp, "set_custom_terms"):
            app.dlp.set_custom_terms(clean)
        else:
            app.dlp._custom_terms = clean
            if hasattr(app.dlp, "_save_vault"):
                app.dlp._save_vault()
        dlg.destroy()
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=f"⚙️ Правила DLP обновлены (пользовательских правил: {len(clean)})")
        if hasattr(app, "_scan_editor_dlp"):
            app.root.after(80, app._scan_editor_dlp)

    bot = ttk.Frame(dlg)
    bot.pack(fill=tk.X, padx=10, pady=(0, 8))
    cnt_lbl = ttk.Label(bot, text=tr("dlp_rules.vault_count", "Активных замен в сейфе: {n}").format(n=len(getattr(app.dlp, '_forward', {}))), foreground="#475569")
    cnt_lbl.pack(side=tk.LEFT)

    def _clear_vault():
        if not messagebox.askyesno("Очистка словаря DLP", "Удалить все накопленные подстановки (<DLP_...>) из сейфа?\nУже замаскированные старые тексты нельзя будет восстановить.", parent=dlg):
            return
        with app.dlp._lock:
            app.dlp._forward.clear()
            app.dlp._reverse.clear()
            app.dlp._seq = 0
            app.dlp._save_vault()
        cnt_lbl.config(text=tr("dlp_rules.vault_count", "Активных замен в сейфе: {n}").format(n=0))
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text="🧹 Словарь подстановок DLP очищен")

    ttk.Button(bot, text=tr("dlp_rules.reset_vault", "🗑️ Сбросить словарь"), command=_clear_vault).pack(side=tk.LEFT, padx=(8, 0))
    if hasattr(app, "change_dlp_password"):
        ttk.Button(bot, text=tr("dlp_rules.change_password", "🔑 Сменить пароль"), command=lambda: app.change_dlp_password(dlg)).pack(side=tk.LEFT, padx=(6, 0))
    tk.Button(bot, text=tr("dlp_rules.save", "✅ Сохранить правила DLP"), command=_save_rules, bg="#1565c0", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=3).pack(side=tk.RIGHT)


def show_backup_history_dialog(app) -> None:
    broot = Path(app.project_path) / ".codegen_studio" / "bunker_backups"
    dlg = tk.Toplevel(app.root)
    dlg.title(tr("history.title", "📜 История резервных копий патчей"))
    dlg.geometry("520x360")
    dlg.transient(app.root)
    box = scrolledtext.ScrolledText(dlg, wrap=tk.WORD, font=("Consolas", 9))
    box.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)
    snaps = sorted([d for d in broot.iterdir() if d.is_dir()], key=lambda d: d.name.removeprefix("done_"), reverse=True) if broot.is_dir() else []
    if not snaps:
        box.insert("1.0", tr("history.empty", "Резервные копии пока отсутствуют (создаются автоматически перед каждым патчем)."))
    else:
        lines = []
        for s in snaps:
            files = [f.relative_to(s).as_posix() for f in s.rglob("*") if f.is_file()]
            if s.name.startswith("done_"):
                label = f"[откачен] {s.name.removeprefix('done_')}"
            else:
                label = s.name
            lines.append(f"• {label} ({len(files)} файл.): {', '.join(files)}")
        box.insert("1.0", "\n".join(lines))
    box.config(state=tk.DISABLED)
    bot = ttk.Frame(dlg)
    bot.pack(fill=tk.X, padx=10, pady=(0, 8))
    has_active = any(not s.name.startswith("done_") for s in snaps)
    btn_rb = ttk.Button(bot, text=tr("history.rollback_last", "↩ Откатить последний"), command=lambda: (dlg.destroy(), app._rollback_patch()))
    if not has_active:
        btn_rb.config(state=tk.DISABLED)
    btn_rb.pack(side=tk.LEFT)
    ttk.Button(bot, text=tr("history.close", "Закрыть"), command=dlg.destroy).pack(side=tk.RIGHT)


def show_settings_dialog(app) -> None:
    import json
    from tkinter import filedialog
    cfg_f = Path(app.project_path) / ".codegen_studio" / "bunker_settings.json"
    cfg = {"auto_bak_no_git": True, "dumps_dir": "dumps", "max_bak": 30}
    if cfg_f.is_file():
        try:
            cfg.update(json.loads(cfg_f.read_text(encoding="utf-8")))
        except Exception:
            pass
    dlg = tk.Toplevel(app.root)
    dlg.title(tr("settings.title", "⚙️ Настройки DLP-Бункера"))
    dlg.geometry("520x310")
    dlg.transient(app.root)
    dlg.grab_set()
    frm = ttk.Frame(dlg, padding=12)
    frm.pack(fill=tk.BOTH, expand=True)
    bak_v = tk.BooleanVar(value=bool(cfg.get("auto_bak_no_git", True)))
    ttk.Checkbutton(frm, text=tr("settings.bak_checkbox", "Писать старую версию (.bak) в папку дампов перед изменением, если нет Git"), variable=bak_v).pack(anchor="w", pady=(0, 8))
    r1 = ttk.Frame(frm)
    r1.pack(fill=tk.X, pady=(0, 10))
    ttk.Label(r1, text=tr("settings.dumps_dir", "Папка дампов:")).pack(side=tk.LEFT)
    dir_v = tk.StringVar(value=str(cfg.get("dumps_dir") or "dumps"))
    ttk.Entry(r1, textvariable=dir_v, width=18).pack(side=tk.LEFT, padx=(6, 12))
    ttk.Label(r1, text=tr("settings.max_bak", "Макс. копий (.bak):")).pack(side=tk.LEFT)
    max_v = tk.StringVar(value=str(cfg.get("max_bak") or 30))
    ttk.Entry(r1, textvariable=max_v, width=6).pack(side=tk.LEFT, padx=(4, 0))
    lang_row = ttk.Frame(frm)
    lang_row.pack(fill=tk.X, pady=(0, 8))
    ttk.Label(lang_row, text=tr("settings.lang_label", "Язык интерфейса:")).pack(side=tk.LEFT, padx=(0, 8))
    _cur_lang = str(cfg.get("lang") or "").strip().lower() or _i18n_language() or "en"
    lang_var = tk.StringVar(value=_cur_lang)
    _lang_choices = [("ru", tr("settings.lang_ru", "Русский")), ("en", tr("settings.lang_en", "English"))]
    _lang_display = [lbl for _, lbl in _lang_choices]
    _disp_to_code = {lbl: code for code, lbl in _lang_choices}
    _cur_display = {code: lbl for code, lbl in _lang_choices}.get(_cur_lang, _lang_display[0])
    _lang_comb = ttk.Combobox(lang_row, values=_lang_display, state="readonly", width=14)
    _lang_comb.set(_cur_display)
    _lang_comb.pack(side=tk.LEFT)

    tm_box = ttk.LabelFrame(frm, text=tr("settings.browser_group", "🌐 Интеграция с браузером (Google / ChatGPT / Claude / AIAI)"), padding=8)
    tm_box.pack(fill=tk.X, pady=(2, 8))
    ttk.Label(tm_box, text=tr("settings.browser_desc", "Генерирует изолированный скрипт для Tampermonkey (порт 8766) с вшитым ключом проекта."), foreground="#475569", font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))

    def _gen_tampermonkey():
        from ui_core.bridge_script_gen import build_tampermonkey_script
        try:
            js, tok = build_tampermonkey_script(app.project_path, current_token=getattr(app, "_mcp_token", ""))
            app._mcp_token = tok
            return js, tok
        except FileNotFoundError as exc:
            messagebox.showwarning(tr("settings.file_not_found", "Файл не найден"), str(exc), parent=dlg)
            return None

    def _copy_tm_dlg():
        res = _gen_tampermonkey()
        if not res:
            return
        js, tok = res
        app.root.clipboard_clear()
        app.root.clipboard_append(js)
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=f"📜 Userscript с ключом ({tok[:6]}...) скопирован в буфер!")
        messagebox.showinfo(tr("settings.userscript_ready", "Userscript готов"), tr("settings.userscript_copied", "Скрипт для Tampermonkey скопирован в буфер обмена!\n\nВставьте его во вкладку '+' в Tampermonkey (Ctrl+V -> Ctrl+S)."), parent=dlg)

    def _save_tm_dlg():
        res = _gen_tampermonkey()
        if not res:
            return
        js, _tok = res
        fp_save = filedialog.asksaveasfilename(parent=dlg, title=tr("settings.save_userscript_title", "Сохранить Userscript"), initialfile="dlp_bunker_bridge.user.js", defaultextension=".js", filetypes=[("Tampermonkey Script", "*.user.js"), ("JavaScript", "*.js")])
        if fp_save:
            Path(fp_save).write_text(js, encoding="utf-8-sig")
            messagebox.showinfo(tr("settings.file_saved", "Файл сохранён"), tr("settings.file_saved_body", "Скрипт сохранён:\n{path}\n\nПеретащите файл в окно браузера для установки.").format(path=fp_save), parent=dlg)

    tm_btns = ttk.Frame(tm_box)
    tm_btns.pack(anchor="w")
    ttk.Button(tm_btns, text=tr("settings.copy_userscript", "📜 Скопировать Userscript"), command=_copy_tm_dlg).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(tm_btns, text=tr("settings.save_userjs", "💾 Сохранить .user.js..."), command=_save_tm_dlg).pack(side=tk.LEFT)

    def _save():
        cfg_f.parent.mkdir(parents=True, exist_ok=True)
        _new_lang = _disp_to_code.get(_lang_comb.get(), _cur_lang)
        new_cfg = {"auto_bak_no_git": bool(bak_v.get()), "dumps_dir": dir_v.get().strip() or "dumps", "max_bak": max(5, int(max_v.get() or 30)), "lang": _new_lang}
        cfg_f.write_text(json.dumps(new_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        _lang_changed = _new_lang != _cur_lang
        dlg.destroy()
        if _lang_changed:
            try:
                messagebox.showinfo(tr("settings.title", "⚙️ Настройки DLP-Бункера"), tr("settings.restart_hint", "Язык изменён. Перезапустите DLP-Бункер для применения."), parent=app.root)
            except Exception:
                pass
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=tr("settings.saved_status", "⚙️ Настройки сохранены"))

    ttk.Button(frm, text=tr("settings.save_btn", "💾 Сохранить настройки"), command=_save).pack(side=tk.RIGHT, pady=(10, 0))

