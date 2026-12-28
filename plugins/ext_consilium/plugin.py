# -*- coding: utf-8 -*-
"""Опциональный плагин мультиагентного консилиума с ролями и Тетрадью поверх EventBus."""
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk
from core.i18n import tr


ROLE_PROMPTS = {
    "Архитектор": (
        "ТЫ — АРХИТЕКТОР СИСТЕМЫ. Работаешь через локальный браузерный мост DLP-Бункера.\n"
        "Если нужно изучить структуру проекта — выведи ТОЛЬКО JSON-блок {\"need_ast\": true}.\n"
        "Проанализируй задачу и текущие записи Тетради. Выдай краткий пошаговый план, "
        "затрагиваемые файлы, контракты интерфейсов и потенциальные риски. Код пока не пиши."
    ),
    "Кодер": (
        "ТЫ — ВЕДУЩИЙ ИНЖЕНЕР PYTHON. Работаешь через локальный браузерный мост DLP-Бункера (встроенные инструменты не нужны — просто выводи JSON-блок в ответе). Опираясь на план Архитектора в Тетради:\n"
        "1. ДОЗАПРОС КОДА: не гадай — запрашивай реальные срезы через ТОЛЬКО JSON-блок {\"need_ast\": true, \"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 120}]} или по именам символов (\"symbols\": [\"ClassName\", \"func\"]).\n"
        "2. КОМПАКТНЫЕ ПАТЧИ БЕЗ ДУБЛИРОВАНИЯ: чтобы не превышать лимит окна чата, для правки участков используй замену по диапазону строк {\"action\": \"replace_block\", \"file\": \"path/file.py\", \"start_line\": 10, \"end_line\": 25, \"new_text\": \"...\"} или обновление метода {\"action\": \"py_upsert_method\", \"file\": \"path/file.py\", \"class_name\": \"ClassName\", \"code\": \"def fn(self):...\"}.\n"
        "3. ФОРМАТ И БЕЗОПАСНОСТЬ: верни ТОЛЬКО валидный JSON с ключами \"actions\" и \"next_step\", сохраняй все теги <DLP_...> без изменений."
    ),
    "Ревьюер": (
        "ТЫ — СТРОГИЙ РЕВЬЮЕР И АУДИТОР БЕЗОПАСНОСТИ.\n"
        "Проверь предложенное решение в Тетради на ошибки синтаксиса, утечки секретов, "
        "нарушение границ модулей и граничные случаи. Выдай список замечаний или вердикт ГОТОВО."
    ),
}


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("consilium.tab", "🧠 Консилиум"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("consilium.role_label", "Активная роль:"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    role_var = tk.StringVar(value="Архитектор")
    for r_name in ROLE_PROMPTS:
        ttk.Radiobutton(top, text=r_name, variable=role_var, value=r_name).pack(side=tk.LEFT, padx=(0, 10))

    status_lbl = ttk.Label(top, text=tr("consilium.board_ready", "Тетрадь готова (авто-DLP)"), foreground="#15803d")
    status_lbl.pack(side=tk.RIGHT)

    ttk.Label(tab, text=tr("consilium.board_label", "Общая Тетрадь консилиума (Blackboard — контекст, выводы ролей и события шины):"), font=("Segoe UI", 8, "bold")).pack(anchor="w")
    board = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=16)
    board.pack(fill=tk.BOTH, expand=True, pady=(2, 6))

    def _board_path() -> Path:
        p = Path(getattr(app, "project_path", Path.cwd())) / ".codegen_studio" / "consilium_blackboard.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    bp = _board_path()
    if bp.is_file():
        board.insert("1.0", bp.read_text(encoding="utf-8", errors="replace"))
    else:
        board.insert("1.0", tr("consilium.board_default", "# Тетрадь консилиума\n\n## Задача:\n(опишите задачу здесь)\n\n## Заметки ролей:\n"))

    def _save_board():
        txt = board.get("1.0", tk.END).strip() + "\n"
        _board_path().write_text(txt, encoding="utf-8")
        status_lbl.config(text=tr("consilium.board_saved", "💾 Тетрадь сохранена в .codegen_studio/consilium_blackboard.md"), foreground="#1565c0")

    def _copy_role_prompt():
        from core.bunker_core import load_project_rules
        role = role_var.get()
        raw_board = board.get("1.0", tk.END).strip()
        safe_board, masked = app.dlp.sanitize(raw_board)
        proj_rules = load_project_rules(getattr(app, "project_path", "."))
        rules_block = ""
        if proj_rules:
            safe_rules, m_rules = app.dlp.sanitize(proj_rules)
            masked += m_rules
            rules_block = f"\n\n### ПРАВИЛА ПРОЕКТА (.bunkerrules / AGENTS.md) ###\n{safe_rules}"
        pkg = f"{ROLE_PROMPTS[role]}{rules_block}\n\n### СОДЕРЖИМОЕ ТЕТРАДИ (BLACKBOARD) ###\n{safe_board}"
        app.root.clipboard_clear()
        app.root.clipboard_append(pkg)
        app.root.update_idletasks()
        _save_board()
        mcp_btn = getattr(app, "_mcp_quick_btn", None)
        btn_txt = str(mcp_btn.cget("text")) if mcp_btn is not None else ""
        bridge_on = ("8766" in btn_txt) or ("🟢" in btn_txt) or bool(getattr(app, "_mcp_server_running", False))
        if bridge_on:
            app._bunker_outbound = pkg
            app._bunker_outbound_as_text = True
            app._bunker_active_tab_id = ""
            app._bunker_push_seq = int(getattr(app, "_bunker_push_seq", 0)) + 1
            status_lbl.config(text=tr("consilium.sent_bridge", "🚀 Промпт [{role}] передан в веб-чат и буфер (DLP скрыто: {masked})").format(role=role, masked=masked), foreground="#15803d")
        else:
            status_lbl.config(text=tr("consilium.sent_clipboard", "✅ Промпт [{role}] скопирован в буфер (DLP скрыто: {masked})").format(role=role, masked=masked), foreground="#15803d")

    def _append_event(line: str):
        board.insert(tk.END, f"\n- {line}")
        board.see(tk.END)

    bus.on("patch_applied", lambda ok, rep, _r: _append_event(tr("consilium.event_patch_applied", "[EventBus: patch_applied -> {status}] {rep}").format(status=('OK' if ok else 'ERR'), rep=rep.splitlines()[0])))
    bus.on("patch_rollback", lambda ok, rep: _append_event(tr("consilium.event_patch_rollback", "[EventBus: patch_rollback -> {status}] {rep}").format(status=('OK' if ok else 'ERR'), rep=rep)))

    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X)
    tk.Button(bar, text=tr("consilium.copy_btn", "🔒 Скопировать промпт роли + Тетрадь (DLP)"), command=_copy_role_prompt, bg="#1565c0", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=3).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(bar, text=tr("consilium.save_btn", "💾 Сохранить Тетрадь"), command=_save_board).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(bar, text=tr("consilium.clear_btn", "🧹 Очистить"), command=lambda: board.delete("1.0", tk.END)).pack(side=tk.RIGHT)
