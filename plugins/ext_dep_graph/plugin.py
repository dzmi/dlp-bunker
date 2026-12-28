# -*- coding: utf-8 -*-
import ast
import json
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv"}

CORE_INFO = {
    "main.py": ("Точка входа", "Главный файл запуска DLP-Бункера.", "ui"),
    "ui_core/bunker_window.py": ("Главное окно (UI)", "Интерфейс бункера, дерево файлов и редактор.", "ui"),
    "core/bunker_core.py": ("Ядро DLP и Патчер", "Маскирование секретов, AST-карта, срезы и откат.", "core"),
    "core/plugin_manager.py": ("Менеджер плагинов", "Шина EventBus и загрузка расширений.", "core"),
    "build_bunker_zip.py": ("Сборщик .ZIP ядра", "Упаковка чистого микроядра без плагинов.", "core"),
}


def _node_info(root: Path, rel: str) -> dict:
    if rel in CORE_INFO:
        lbl, desc, layer = CORE_INFO[rel]
        return {"rel": rel, "label": lbl, "desc": desc, "layer": layer}
    parts = rel.split("/")
    if len(parts) >= 2 and parts[0] == "plugins":
        p_name = parts[1]
        mf = root / "plugins" / p_name / "manifest.json"
        title, desc = p_name, "Опциональное расширение."
        enabled = True
        critical = p_name in ("ext_lan_share", "ext_mcp_bridge")
        if mf.is_file():
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
                title = str(m.get("title") or title)
                desc = str(m.get("description") or title)
                enabled = bool(m.get("enabled", True))
                critical = critical or bool(m.get("requires_confirm", False))
            except Exception:
                pass
        short = title.split("(")[0].strip()
        return {"rel": rel, "label": short, "desc": desc, "layer": "plugin", "plugin_name": p_name, "enabled": enabled, "critical": critical}
    return {"rel": rel, "label": Path(rel).stem, "desc": f"Модуль: {rel}", "layer": "plugin" if rel.startswith("tests/") else "core", "enabled": True, "critical": False}


def analyze_dependencies(root: Path) -> dict:
    py_files = [p for p in sorted(root.rglob("*.py")) if p.is_file() and not any(x in SKIP_DIRS for x in p.parts) and p.name != "__init__.py" and not p.relative_to(root).as_posix().startswith("tests/")]
    mod_map = {fp.relative_to(root).as_posix()[:-3].replace("/", "."): fp.relative_to(root).as_posix() for fp in py_files}
    edges = []
    for fp in py_files:
        src = fp.relative_to(root).as_posix()
        try:
            tree = ast.parse(fp.read_text(encoding="utf-8", errors="replace"), filename=src)
        except Exception:
            continue
        targets = set()
        for node in ast.walk(tree):
            imps = [a.name for a in node.names] if isinstance(node, ast.Import) else ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            for name in imps:
                for mod, dst in mod_map.items():
                    if (name == mod or name.startswith(mod + ".")) and dst != src:
                        targets.add(dst)
        for dst in sorted(targets):
            edges.append((src, dst, False))
    nodes = [fp.relative_to(root).as_posix() for fp in py_files]
    if "core/plugin_manager.py" in nodes:
        for r in nodes:
            if r.startswith("plugins/"):
                edges.append((r, "core/plugin_manager.py", True))
    return {"nodes": nodes, "edges": edges, "meta": {r: _node_info(root, r) for r in nodes}}


def _draw_graph(canvas: tk.Canvas, data: dict, violations: list, hover_lbl: ttk.Label, on_left, on_right):
    canvas.delete("all")
    canvas.update_idletasks()
    nodes, edges, meta = data["nodes"], data["edges"], data["meta"]
    w = max(460, canvas.winfo_width())
    buckets = {"plugin": [], "ui": [], "core": []}
    for r in nodes:
        buckets.setdefault(meta[r]["layer"], buckets["core"]).append(r)
    h = max(420, canvas.winfo_height(), max(1, max(len(v) for v in buckets.values())) * 34 + 60)
    canvas.config(scrollregion=(0, 0, w, h))
    box_w = max(110, min(176, int((w - 60) / 3.3)))
    hw, max_chars = box_w // 2, max(12, int(box_w / 6.8))
    cols = {"plugin": int(w * 0.18), "ui": int(w * 0.50), "core": int(w * 0.82)}
    coords = {}
    for layer, items in buckets.items():
        step = max(32, (h - 54) / max(1, len(items)))
        for i, r in enumerate(items):
            coords[r] = (cols[layer], int(40 + step * (i + 0.5)))
    for title, hx, col in [(tr("dep_graph.col_plugins", "1. Плагины"), cols["plugin"], "#c084fc"), (tr("dep_graph.col_ui", "2. Интерфейс"), cols["ui"], "#38bdf8"), (tr("dep_graph.col_core", "3. Микроядро"), cols["core"], "#4ade80")]:
        canvas.create_text(hx, 15, text=title, fill=col, font=("Segoe UI", 9, "bold"))
    edge_ids = []
    for a, b, is_bus in edges:
        if a in coords and b in coords:
            x1, y1 = coords[a]
            x2, y2 = coords[b]
            bad = (a, b) in violations
            col = "#ef4444" if bad else ("#334155" if is_bus else "#64748b")
            lid = canvas.create_line(x1 + hw, y1, x2 - hw, y2, fill=col, width=2.2 if bad else 1.1, dash=(3, 3) if is_bus else (), arrow=tk.LAST, smooth=True)
            edge_ids.append((lid, a, b, bad, is_bus))
    bg_cols = {"plugin": "#581c87", "ui": "#0369a1", "core": "#15803d"}
    rects = {}
    for idx, r in enumerate(nodes):
        x, y = coords[r]
        info = meta[r]
        tag = f"n_{idx}"
        is_on = info.get("enabled", True)
        raw_lbl = info["label"] if is_on else tr("dep_graph.paused", "⏸ {label}").format(label=info["label"])
        lbl_txt = raw_lbl if len(raw_lbl) <= max_chars else raw_lbl[: max_chars - 2] + ".."
        fill_c = bg_cols.get(info["layer"], "#1e293b") if is_on else "#334155"
        out_c = "#94a3b8" if is_on else "#475569"
        txt_c = "#f8fafc" if is_on else "#94a3b8"
        rid = canvas.create_rectangle(x - hw, y - 11, x + hw, y + 11, fill=fill_c, outline=out_c, tags=(tag,))
        rects[r] = rid
        canvas.create_text(x, y, text=lbl_txt, fill=txt_c, font=("Segoe UI", 8, "bold" if is_on else "normal"), tags=(tag,))
        def _hl(rel=r):
            for k, box_id in rects.items():
                canvas.itemconfig(box_id, outline="#facc15" if k == rel else "#94a3b8", width=2.2 if k == rel else 1.0)
            for lid, a, b, bad, is_bus in edge_ids:
                act = a == rel or b == rel
                canvas.itemconfig(lid, fill="#f59e0b" if act else ("#ef4444" if bad else "#1e293b"), width=2.4 if act else 1.0)
        canvas.tag_bind(tag, "<Enter>", lambda _e, rel=r: hover_lbl.config(text=tr("dep_graph.hover_card", "📄 {rel} — ЛКМ: подробности справа | ПКМ: меню редактора").format(rel=rel)))
        canvas.tag_bind(tag, "<Button-1>", lambda _e, rel=r: (_hl(rel), on_left(rel)))
        canvas.tag_bind(tag, "<Button-3>", lambda e, rel=r: (_hl(rel), on_left(rel), on_right(e, rel)))


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("dep_graph.tab", "🕸️ Граф связей"))
    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 4))
    info_lbl = ttk.Label(top, text=tr("dep_graph.arch_header", "Архитектура: Плагины -> Интерфейс -> Микроядро"), font=("Segoe UI", 9, "bold"), foreground="#1565c0")
    info_lbl.pack(side=tk.LEFT)
    hover_lbl = ttk.Label(tab, text=tr("dep_graph.hover_hint", "ЛКМ по карточке — описание в правой панели | ПКМ — открыть в редакторе кода."), foreground="#0f172a", background="#e2e8f0", padding=(6, 3), font=("Segoe UI", 8, "bold"))
    hover_lbl.pack(fill=tk.X, pady=(0, 6))
    pw = ttk.PanedWindow(tab, orient=tk.HORIZONTAL)
    pw.pack(fill=tk.BOTH, expand=True)
    c_wrap = ttk.Frame(pw)
    ysb = ttk.Scrollbar(c_wrap, orient=tk.VERTICAL)
    canvas = tk.Canvas(c_wrap, bg="#0f172a", highlightthickness=0, yscrollcommand=ysb.set)
    ysb.config(command=canvas.yview)
    ysb.pack(side=tk.RIGHT, fill=tk.Y)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    pw.add(c_wrap, weight=4)
    txt = scrolledtext.ScrolledText(pw, wrap=tk.WORD, font=("Consolas", 9), width=36)
    pw.add(txt, weight=2)
    cache = {"data": None, "violations": []}
    def _show_all():
        if not cache["data"]:
            return
        meta = cache["data"]["meta"]
        rep = [tr("dep_graph.all_header", "=== ВСЕ МОДУЛИ ПРОЕКТА ===")] + [f"• {meta[r]['label']}\n  [{r}] — {meta[r]['desc']}" for r in cache["data"]["nodes"]]
        txt.delete("1.0", tk.END)
        txt.insert("1.0", "\n".join(rep))
    def _on_left(rel: str):
        if not cache["data"]:
            return
        meta, edges = cache["data"]["meta"], cache["data"]["edges"]
        m = meta[rel]
        out_d = [f"  -> {meta[b]['label']} [{b}]" for a, b, _ in edges if a == rel]
        in_d = [f"  <- {meta[a]['label']} [{a}]" for a, b, _ in edges if b == rel]
        st_txt = tr("dep_graph.status_on", "🟢 АКТИВЕН") if m.get("enabled", True) else tr("dep_graph.status_off", "⚪ ОТКЛЮЧЁН (серый на графе)")
        sec_txt = tr("dep_graph.critical_note", "\n🛡️ Критичный модуль (подтверждение для Kaspersky/СЗИ)") if m.get("critical") else ""
        details = [tr("dep_graph.details_header", "=== ВЫБРАННЫЙ МОДУЛЬ ==="), tr("dep_graph.details_name", "Название: {label}").format(label=m['label']), tr("dep_graph.details_status", "Статус:   {status}{sec}").format(status=st_txt, sec=sec_txt), tr("dep_graph.details_file", "Файл:     {rel}").format(rel=rel), tr("dep_graph.details_layer", "Слой:     {layer}").format(layer=m['layer'].upper()), tr("dep_graph.details_desc", "\nОписание:\n{desc}").format(desc=m['desc']), tr("dep_graph.uses_header", "\nИспользует ({n}):").format(n=len(out_d))] + (out_d or [tr("dep_graph.none", "  (нет)")]) + [tr("dep_graph.used_by_header", "\nИспользуется в ({n}):").format(n=len(in_d))] + (in_d or [tr("dep_graph.none", "  (нет)")]) + [tr("dep_graph.hint_rmb", "\n💡 ПКМ по карточке -> Включить/отключить или открыть код")]
        txt.delete("1.0", tk.END)
        txt.insert("1.0", "\n".join(details))
    def _toggle_plugin(rel: str):
        from tkinter import messagebox
        info = (cache.get("data") or {}).get("meta", {}).get(rel, {})
        p_name = info.get("plugin_name")
        if not p_name:
            return
        root = Path(getattr(app, "project_path", Path.cwd()))
        mf = root / "plugins" / p_name / "manifest.json"
        meta = {"name": p_name, "title": info.get("label", p_name), "version": "1.0.0", "enabled": info.get("enabled", True)}
        if mf.is_file():
            try:
                meta.update(json.loads(mf.read_text(encoding="utf-8")))
            except Exception:
                pass
        new_state = not bool(meta.get("enabled", True))
        if new_state and info.get("critical"):
            ok_go = messagebox.askyesno(
                tr("dep_graph.edr_title", "Подтверждение безопасности (EDR / Kaspersky)"),
                tr("dep_graph.edr_body", "Модуль '{title}' помечен как критичный (открывает сетевой порт или сокет и может вызвать срабатывание Kaspersky / EDR).\n\n{desc}\n\nПодтверждаете включение?").format(title=meta.get('title', p_name), desc=info.get('desc', '')),
                parent=app.root,
            )
            if not ok_go:
                return
        meta["enabled"] = new_state
        mf.parent.mkdir(parents=True, exist_ok=True)
        mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        hot_loaded = False
        if new_state and hasattr(app, "registry") and p_name not in getattr(app.registry, "loaded", {}):
            try:
                import importlib.util
                entry = root / "plugins" / p_name / "plugin.py"
                spec = importlib.util.spec_from_file_location(f"bunker_plugin_{p_name}", str(entry))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    if hasattr(mod, "setup"):
                        mod.setup(app, app.registry.bus)
                    app.registry.loaded[p_name] = mod
                    hot_loaded = True
            except Exception:
                pass
        _render()
        _on_left(rel)
        if hasattr(app, "status_lbl"):
            note = tr("dep_graph.module_note_loaded", "вкладка загружена сразу") if hot_loaded else (tr("dep_graph.module_note_on", "активен") if new_state else tr("dep_graph.module_note_off", "отключён"))
            app.status_lbl.config(text=tr("dep_graph.module_status", "🧩 Модуль {name}: {note}").format(name=p_name, note=note))

    def _on_right(event, rel: str):
        info = (cache.get("data") or {}).get("meta", {}).get(rel, {})
        menu = tk.Menu(app.root, tearoff=0)
        if info.get("plugin_name"):
            is_on = info.get("enabled", True)
            warn = tr("dep_graph.menu_enable_warn", " ⚠️ (Kaspersky/СЗИ)") if (not is_on and info.get("critical")) else ""
            act_lbl = tr("dep_graph.menu_disable", "⏸ Отключить модуль") if is_on else tr("dep_graph.menu_enable", "✅ Включить модуль{warn}").format(warn=warn)
            menu.add_command(label=act_lbl, command=lambda: _toggle_plugin(rel))
            menu.add_separator()
        menu.add_command(label=tr("dep_graph.menu_open", "📝 Открыть в редакторе ({name})").format(name=Path(rel).name), command=lambda: app.open_rel_in_editor(rel) if hasattr(app, "open_rel_in_editor") else None)
        menu.add_command(label=tr("dep_graph.menu_all", "📋 Показать все модули"), command=_show_all)
        menu.tk_popup(event.x_root, event.y_root)
    def _render():
        root = Path(getattr(app, "project_path", Path.cwd()))
        data = analyze_dependencies(root)
        edges, meta = data["edges"], data["meta"]
        violations = [(a, b) for a, b, _ in edges if meta[a]["layer"] in ("core", "ui") and meta[b]["layer"] == "plugin"]
        cache["data"], cache["violations"] = data, violations
        info_lbl.config(text=tr("dep_graph.summary", "Модулей: {n} | Связей: {e} | Нарушений ядра: {v}").format(n=len(data['nodes']), e=len(edges), v=len(violations)), foreground="#15803d" if not violations else "#b91c1c")
        _show_all()
        _draw_graph(canvas, data, violations, hover_lbl, _on_left, _on_right)
    canvas.bind("<Configure>", lambda _e: _draw_graph(canvas, cache["data"], cache["violations"], hover_lbl, _on_left, _on_right) if cache["data"] else None)
    ttk.Button(top, text=tr("dep_graph.btn_all", "📋 Все модули"), command=_show_all).pack(side=tk.RIGHT)
    ttk.Button(top, text=tr("dep_graph.btn_refresh", "🔄 Обновить"), command=_render).pack(side=tk.RIGHT, padx=(0, 6))
    app.root.after(150, _render)
