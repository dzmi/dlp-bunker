# -*- coding: utf-8 -*-
"""Управление проектами (история, переключение) и менеджер расширений (stdlib)."""
import json
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from core.bunker_core import BunkerDLP, BunkerPatcher
from core.i18n import tr


def recent_projects_file() -> Path:
    base = Path(__file__).resolve().parent.parent / ".codegen_studio"
    base.mkdir(parents=True, exist_ok=True)
    return base / "recent_projects.json"


def remember_project(proj_dir: str) -> None:
    norm = str(Path(proj_dir).resolve())
    rf = recent_projects_file()
    items = []
    if rf.is_file():
        try:
            items = [str(Path(x).resolve()) for x in json.loads(rf.read_text(encoding="utf-8")) if Path(x).is_dir()]
        except Exception:
            items = []
    items = [norm] + [x for x in items if x != norm]
    rf.write_text(json.dumps(items[:5], ensure_ascii=False, indent=2), encoding="utf-8")


def switch_to_project(app, target_dir: str) -> None:
    p = Path(target_dir).resolve()
    if not p.is_dir():
        messagebox.showwarning(tr("proj_mgr.warn_title", "Проект"), tr("proj_mgr.not_found", "Папка не найдена: {path}").format(path=p), parent=app.root)
        return
    app.project_path = str(p)
    app.dlp = BunkerDLP(app.project_path)
    app.patcher = BunkerPatcher(app.project_path)
    app.proj_lbl.config(text=app.project_path)
    app.root.title(tr("proj_mgr.window_title", "DLP-Бункер (Микроядро) — {name}").format(name=p.name))
    remember_project(app.project_path)
    app._refresh_tree()
    if hasattr(app, "status_lbl"):
        app.status_lbl.config(text=tr("proj_mgr.active_status", "📂 Активный проект: {name}").format(name=p.name))


def show_recent_projects_menu(app) -> None:
    remember_project(app.project_path)
    rf = recent_projects_file()
    items = []
    if rf.is_file():
        try:
            items = [x for x in json.loads(rf.read_text(encoding="utf-8")) if Path(x).is_dir()]
        except Exception:
            items = []
    menu = tk.Menu(app.root, tearoff=0)
    for idx, p_str in enumerate(items[:5], 1):
        mark = "✅ " if str(Path(p_str).resolve()) == str(Path(app.project_path).resolve()) else "📂 "
        menu.add_command(label=f"{idx}. {mark}{Path(p_str).name}  ({p_str})", command=lambda d=p_str: switch_to_project(app, d))
    menu.add_separator()
    menu.add_command(label=tr("proj_mgr.choose_other", "➕ Выбрать другую папку..."), command=app._choose_project)
    try:
        x = app.toolbar.winfo_rootx() + 130
        y = app.toolbar.winfo_rooty() + app.toolbar.winfo_height()
        menu.tk_popup(x, y)
    except Exception:
        pass


def show_plugins_manager_dialog(app) -> None:
    pdir = app.registry.plugins_dir
    dlg = tk.Toplevel(app.root)
    dlg.title(tr("plugins_mgr.title", "🧩 Менеджер расширений (plugins/)"))
    dlg.geometry("620x520")
    dlg.transient(app.root)
    ttk.Label(dlg, text=tr("plugins_mgr.hint", "Включение/отключение плагинов (применится при следующем запуске):"), font=("Segoe UI", 9, "bold"), padding=8).pack(anchor="w")

    canvas = tk.Canvas(dlg, highlightthickness=0)
    sb = ttk.Scrollbar(dlg, orient=tk.VERTICAL, command=canvas.yview)
    list_box = ttk.Frame(canvas)
    list_box.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=list_box, anchor="nw")
    canvas.configure(yscrollcommand=sb.set)
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    canvas.pack(fill=tk.BOTH, expand=True, padx=8)

    vars_map = {}
    if pdir.is_dir():
        for item in sorted(pdir.iterdir()):
            mf = item / "manifest.json"
            if item.is_dir() and (item / "plugin.py").is_file():
                meta = {"name": item.name, "title": item.name, "description": "", "enabled": True, "requires_confirm": False}
                if mf.is_file():
                    try:
                        meta.update(json.loads(mf.read_text(encoding="utf-8")))
                    except Exception:
                        pass
                was_enabled = bool(meta.get("enabled", True))
                v = tk.BooleanVar(value=was_enabled)
                vars_map[item] = (mf, meta, v)
                row = ttk.Frame(list_box)
                row.pack(fill=tk.X, padx=6, pady=3)

                def _make_guard(var_obj, m_info):
                    def _on_toggle():
                        if var_obj.get() and (m_info.get("requires_confirm") or m_info.get("name") in ("ext_lan_share", "ext_mcp_bridge")):
                            desc = m_info.get("description") or tr("plugins_mgr.net_default_desc", "Этот плагин открывает сетевой порт.")
                            ok_go = messagebox.askyesno(
                                tr("plugins_mgr.confirm_title", "Подтверждение включения сетевого плагина"),
                                tr("plugins_mgr.confirm_body", "Модуль: {title}\n\n{desc}\n\nВы действительно хотите включить его при следующем запуске?").format(title=m_info.get("title", m_info.get("name")), desc=desc),
                                parent=dlg,
                            )
                            if not ok_go:
                                var_obj.set(False)
                    return _on_toggle

                ttk.Checkbutton(row, text=f"{meta.get('title', item.name)}  [{item.name}]", variable=v, command=_make_guard(v, meta)).pack(anchor="w")
                if meta.get("description"):
                    ttk.Label(row, text=f"    ℹ️ {meta['description']}", foreground="#475569", wraplength=540, font=("Segoe UI", 8)).pack(anchor="w")
    if not vars_map:
        ttk.Label(list_box, text=tr("plugins_mgr.empty", "Расширения не найдены (работает автономное микроядро)."), foreground="#64748b", padding=14).pack(anchor="w")

    def _create_scaffold():
        raw_name = simpledialog.askstring(tr("plugins_mgr.new_plugin_title", "Новый плагин"), tr("plugins_mgr.new_plugin_prompt", "Имя папки плагина (например: ext_custom_tool):"), parent=dlg)
        if not raw_name:
            return
        clean = re.sub(r"[^a-zA-Z0-9_]", "_", raw_name.strip())
        if not clean.startswith("ext_"):
            clean = "ext_" + clean
        target = pdir / clean
        target.mkdir(parents=True, exist_ok=True)
        (target / "manifest.json").write_text(json.dumps({"name": clean, "title": clean, "version": "1.0.0", "enabled": True}, indent=2) + "\n", encoding="utf-8")
        (target / "plugin.py").write_text(
            f'# -*- coding: utf-8 -*-\nfrom tkinter import ttk\n\ndef setup(app, bus):\n    if app is None or not hasattr(app, "nb"):\n        return\n    tab = ttk.Frame(app.nb, padding=8)\n    app.nb.add(tab, text="✨ {clean}")\n    ttk.Label(tab, text="Модуль {clean} подключён через EventBus").pack(anchor="w")\n',
            encoding="utf-8",
        )
        dlg.destroy()
        app._refresh_tree()
        messagebox.showinfo(tr("plugins_mgr.plugin_created_title", "Плагин создан"), tr("plugins_mgr.plugin_created_body", "Создан шаблон plugins/{name}/.\nПерезапустите приложение для активации.").format(name=clean), parent=app.root)

    def _save():
        for _item, (mf, meta, v) in vars_map.items():
            meta["enabled"] = bool(v.get())
            mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        dlg.destroy()
        messagebox.showinfo(tr("plugins_mgr.saved_title", "Плагины"), tr("plugins_mgr.saved_body", "Состояние расширений сохранено. Перезапустите приложение для применения."), parent=app.root)

    bot = ttk.Frame(dlg)
    bot.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=10)
    ttk.Button(bot, text=tr("plugins_mgr.new_btn", "➕ Новый плагин"), command=_create_scaffold).pack(side=tk.LEFT)
    ttk.Button(bot, text=tr("plugins_mgr.save_btn", "✅ Сохранить"), command=_save).pack(side=tk.RIGHT)

def get_last_opened_project() -> str:
    rf = recent_projects_file()
    if rf.is_file():
        try:
            items = json.loads(rf.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for x in items:
                    p = Path(str(x)).resolve()
                    if p.is_dir():
                        return str(p)
        except Exception:
            pass
    return ""
