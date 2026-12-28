# -*- coding: utf-8 -*-
"""Переносимое окно микроядра: DLP-маскирование, JSON-патчи и загрузка плагинов."""
import tkinter as tk
import sys
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.bunker_core import BunkerDLP, BunkerPatcher
from core.plugin_manager import PluginRegistry
from core.i18n import tr


class BunkerApp:
    def __init__(self, root: tk.Tk, project_path: str = ""):
        from ui_core.project_manager_ui import get_last_opened_project, remember_project
        self.root = root
        self.root._bunker_app = self
        initial_proj = project_path or get_last_opened_project() or Path.cwd()
        self.project_path = str(Path(initial_proj).resolve())
        remember_project(self.project_path)
        from core.i18n import load as _i18n_load
        _i18n_load(project_path=self.project_path)
        self.dlp = BunkerDLP(self.project_path)
        self.patcher = BunkerPatcher(self.project_path)
        self._ai_unlocked = False
        self._ai_guarded_buttons = []
        self.registry = PluginRegistry(str(Path(__file__).resolve().parent.parent / "plugins"))
        self.root.title(tr("window.title", "DLP-Бункер (Микроядро) — {name}").format(name=Path(self.project_path).name))
        self.root.geometry("1220x760")
        self.root.minsize(1020, 620)
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(250, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()
        self._build_menubar()
        self._build_ui()
        loaded = self.registry.discover_and_load(self)
        self._loaded_plugins = loaded
        self._update_status_summary()
        self.root.after(150, self._setup_global_tooltips)

    def _build_ui(self):
        self.toolbar = ttk.Frame(self.root, padding=(6, 4))
        self.toolbar.pack(fill=tk.X)
        ttk.Button(self.toolbar, text=tr("toolbar.project", "📂 Проект"), command=self._choose_project).pack(side=tk.LEFT, padx=(0, 2))
        ttk.Button(self.toolbar, text="▾", width=2, command=self._show_recent_projects_menu).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(self.toolbar, text=tr("toolbar.paste_json", "📋 Вставить JSON"), command=self._paste_and_open_patch, bg="#16a34a", fg="#fff", font=("Segoe UI", 8, "bold"), padx=8, pady=2).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(self.toolbar, text=tr("toolbar.rollback", "↩ Откат"), command=self._rollback_patch, bg="#dc2626", fg="#fff", font=("Segoe UI", 8, "bold"), padx=7, pady=2).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(self.toolbar, text=tr("toolbar.export", "📦 Экспорт"), command=self._open_export_dialog).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(self.toolbar, text=tr("toolbar.tasks", "🐞 Задачи"), command=self._open_tasks_file).pack(side=tk.LEFT, padx=(0, 4))
        self._mcp_quick_btn = tk.Button(self.toolbar, text=tr("toolbar.mcp_off", "🔴 Мост: выкл"), command=lambda: getattr(self, "_toggle_mcp_bridge", lambda: self._open_plugin_tab("MCP", "ext_mcp_bridge"))(), bg="#dc2626", fg="#fff", font=("Segoe UI", 8, "bold"), padx=7, pady=2)
        self._mcp_quick_btn.pack(side=tk.LEFT, padx=(0, 4))
        self._mcp_auto_slices_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.toolbar, text=tr("toolbar.auto_slices", "⚡ Автосрезы"), variable=self._mcp_auto_slices_var).pack(side=tk.LEFT, padx=(0, 8))
        self._ai_lock_btn = tk.Button(self.toolbar, text=tr("toolbar.ai_off", "🔒 ИИ: выкл"), command=self._toggle_ai_access_lock, bg="#94a3b8", fg="#fff", font=("Segoe UI", 8, "bold"), padx=7, pady=2)
        self._ai_lock_btn.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(self.toolbar, text=tr("toolbar.settings", "⚙️ Настройки"), command=self._open_settings_dialog).pack(side=tk.RIGHT)
        ttk.Button(self.toolbar, text=tr("toolbar.history", "📜 История"), command=self._open_backup_history).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Button(self.toolbar, text=tr("toolbar.plugins", "🧩 Плагины"), command=self._open_plugins_manager).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Separator(self.root, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=6, pady=(0, 2))
        proj_bar = ttk.Frame(self.root, padding=(8, 2, 8, 4))
        proj_bar.pack(fill=tk.X)
        self.proj_lbl = ttk.Label(proj_bar, text=tr("proj.active_label", "Активный проект: {path}").format(path=self.project_path), foreground="#1565c0", font=("Segoe UI", 8, "bold"))
        self.proj_lbl.pack(side=tk.LEFT, padx=(0, 8))
        chat_urls = {
            "Авто (все)": "",
            "Google AI (Поиск)": "https://google.com",
            "Google Gemini": "https://google.com",
            "AIAI.BY": "https://chat.aiai." + "by",
            "DeepSeek": "https://chat.deepseek." + "com",
            "ChatGPT": "https://chatgpt." + "com",
            "Claude": "https://claude." + "ai",
            "Qwen": "https://chat.qwen." + "ai",
            "Grok": "https://grok." + "com",
            "Mistral": "https://chat.mistral." + "ai",
        }
        self._chat_targets = chat_urls
        self._target_chat_var = tk.StringVar(value="Авто (все)")
        def _on_target_chat_changed(*_):
            self._bunker_active_tab_id = ""
        self._target_chat_var.trace_add("write", _on_target_chat_changed)
        def _open_selected_chat():
            import webbrowser
            u = chat_urls.get(self._target_chat_var.get(), "")
            if u:
                webbrowser.open(u)
        self._open_chat_btn = tk.Button(proj_bar, text=tr("proj.open_chat", "↗ Открыть"), command=_open_selected_chat, bg="#2563eb", fg="#fff", activebackground="#1d4ed8", activeforeground="#fff", font=("Segoe UI", 8, "bold"), padx=8, pady=1, relief=tk.FLAT, cursor="hand2")
        self._open_chat_btn.pack(side=tk.RIGHT, padx=(4, 0))
        def _send_protocol_prompt():
            from core.i18n import language as _i18n_lang
            _is_ru = (_i18n_lang() != "en")
            cur_chat = self._target_chat_var.get()
            limits_info = {
                "Google AI (Поиск)": (3800, 3800, "только текст по частям до 3800 симв. (вложения не поддерживаются, ответ строго < 3200 симв. и 1 файл за шаг)"),
                "DeepSeek": (15000, 60000, "текст до 15 000 симв., свыше — 1 файл до 60 000 симв. или группа файлов"),
                "Qwen": (15000, 15000, "прямой текст по частям до 15 000 симв. (вложения отключены для надёжности)"),
                "Google Gemini": (6500, 80000, "1 файл до 80 000 симв. или группа файлов"),
                "ChatGPT": (4500, 60000, "1 файл до 60 000 симв. или группа файлов"),
                "Claude": (4500, 35000, "файлы по 35 000 симв. (при большем объёме — группа файлов)"),
                "Grok": (4500, 25000, "файлы по 25 000 симв. (при большем объёме — группа файлов)"),
                "Mistral": (4500, 25000, "файлы по 25 000 симв. (при большем объёме — группа файлов)"),
                "AIAI.BY": (4500, 20000, "файлы по 20 000 симв. (при большем объёме — группа файлов)"),
            }
            default_desc = (
                "автоопределение по вкладке: для Google AI (Поиск) — только текст до 3800 симв. (без файлов, ответ < 3200 симв.); для остальных чатов — текст или файлы 20 000–80 000 симв."
                if _is_ru else
                "auto-detected by tab: for Google AI (Search) — text only up to 3800 chars (no attachments, reply < 3200 chars); for other chats — text or files 20,000–80,000 chars."
            )
            lim, chunk_def, mode_desc = limits_info.get(cur_chat, (3800, 3800, default_desc))
            if _is_ru:
                proto = (
                    "Ты работаешь с проектом через локальный браузерный мост DLP-Бункера.\n"
                    "ВАЖНО: тебе НЕ нужны встроенные инструменты, доступ к диску или сети — просто выводи JSON в блок кода (fenced json) в своём ответе! Расширение в браузере само перехватит твой JSON-блок, выполнит запрос в DLP-Бункере и пришлёт результат следующим сообщением.\n"
                    "1. Запрос контекста (экономия токенов — выводи ТОЛЬКО JSON-блок, запрашивай не более 2–3 точечных symbols за один шаг по именам из AST, а диапазоны строк только для модульного кода):\n"
                    "   - AST-карта: {\"need_ast\": true}\n"
                    "   - Приоритет — классы/функции по имени: {\"need_slices\": [{\"file\": \"path/file.py\", \"symbols\": [\"ClassName\", \"func\"]}]}\n"
                    "   - Диапазоны строк (СТРОГО через start_line/end_line, НЕ используй массив lines): {\"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 160}]}\n"
                    "2. Пакетная доставка (если нужно много срезов сразу):\n"
                    f"   - Для текущей системы «{cur_chat}» режим по умолчанию: {mode_desc}.\n"
                    f"   - При объёме >{lim} симв. мост сам передаст ответ в 1 файл (bunker_context.txt) или группу файлов (bunker_ctx_1_of_N.txt).\n"
                    f"   - Можно явно задать формат: {{\"delivery\": \"multi_file\", \"max_chunk_chars\": {chunk_def}, \"need_slices\": [...]}} (или \"single_file\" / \"text\").\n"
                    "3. Не угадывай код и НЕ перезапрашивай уже полученные в истории диалога строки и AST-карту: сначала проверь контекст выше, а новый запрос срезов делай ТОЛЬКО если нужных строк ещё нет, ты не попал в диапазон или контекст сжат/забыт.\n"
                    "4. Формат JSON-патча (когда контекст получен, выведи JSON-блок с ключами actions и next_step):\n"
                    "   - Приоритет для Python (экономия токенов и защита от сдвига строк) — замена/добавление def: {\"action\": \"py_upsert_method\", \"file\": \"path/file.py\", \"class_name\": \"\", \"code\": \"def fn():...\"}\n"
                    "   - Замена блока (для не-Python или мелких фрагментов): {\"action\": \"replace_block\", \"file\": \"path/file.py\", \"old\": \"точный старый код\", \"new\": \"новый код\"} (или start_line/end_line + new_text)\n"
                    "   - Новый файл: {\"action\": \"create_file\", \"file\": \"path/file.py\", \"content\": \"...\"}\n"
                    "5. Лимит окна и экранирование: для Google AI ответ до 3200 симв. (большой патч дели на этапы + строка '👉 далее' в конце); не используй тройные кавычки внутри JSON-строк, экранируй \\n, \\\" и \\\\; сохраняй <DLP_...>. После протокола ответь коротко «Готов» и жди задачу."
                )
            else:
                proto = (
                    "You work with the project through the local browser bridge of DLP-Bunker.\n"
                    "IMPORTANT: you do NOT need built-in tools, disk or network access — just output JSON in a fenced code block (json) in your reply! The browser extension will intercept your JSON block, run the request in DLP-Bunker and send the result in the next message.\n"
                    "1. Context request (token saving — output ONLY a JSON block, request at most 2-3 targeted symbols per step by AST names, and line ranges only for modular code):\n"
                    "   - AST map: {\"need_ast\": true}\n"
                    "   - Priority — classes/functions by name: {\"need_slices\": [{\"file\": \"path/file.py\", \"symbols\": [\"ClassName\", \"func\"]}]}\n"
                    "   - Line ranges (STRICTLY via start_line/end_line, do NOT use lines array): {\"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 160}]}\n"
                    "2. Batch delivery (if many slices are needed at once):\n"
                    f"   - For current system «{cur_chat}» the default mode is: {mode_desc}.\n"
                    f"   - For volume >{lim} chars the bridge will deliver the reply as 1 file (bunker_context.txt) or a group of files (bunker_ctx_1_of_N.txt).\n"
                    f"   - You may explicitly set the format: {{\"delivery\": \"multi_file\", \"max_chunk_chars\": {chunk_def}, \"need_slices\": [...]}} (or \"single_file\" / \"text\").\n"
                    "3. Do NOT guess code and do NOT re-request lines and AST map already present in the dialog history: first check the context above, and make a new slice request ONLY if the required lines are missing, you missed the range, or the context was compressed/forgotten.\n"
                    "4. JSON patch format (once context is received, output a JSON block with keys actions and next_step):\n"
                    "   - Python priority (token saving and protection against line shifts) — replace/add def: {\"action\": \"py_upsert_method\", \"file\": \"path/file.py\", \"class_name\": \"\", \"code\": \"def fn():...\"}\n"
                    "   - Block replacement (for non-Python or small fragments): {\"action\": \"replace_block\", \"file\": \"path/file.py\", \"old\": \"exact old code\", \"new\": \"new code\"} (or start_line/end_line + new_text)\n"
                    "   - New file: {\"action\": \"create_file\", \"file\": \"path/file.py\", \"content\": \"...\"}\n"
                    "5. Window limit and escaping: for Google AI reply up to 3200 chars (split a large patch into stages + a '👉 next' line at the end); do not use triple quotes inside JSON strings, escape \\n, \\\" and \\\\; preserve <DLP_...>. After the protocol reply briefly 'Ready' and wait for the task."
                )
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(proto)
            except Exception:
                pass
            mcp_btn_txt = str(getattr(self, "_mcp_quick_btn", None).cget("text")) if getattr(self, "_mcp_quick_btn", None) else ""
            bridge_on = ("8766" in mcp_btn_txt) or ("🟢" in mcp_btn_txt) or bool(getattr(self, "_mcp_server_running", False))
            if bridge_on:
                self._bunker_outbound = proto
                self._bunker_outbound_as_text = True
                self._bunker_active_tab_id = ""
                self._bunker_push_seq = int(getattr(self, "_bunker_push_seq", 0)) + 1
                if hasattr(self, "status_lbl"):
                    self.status_lbl.config(text=tr("proj.proto_sent", "📋 Протокол ИИ передан текстом в активный чат и скопирован в буфер ({n} симв.)").format(n=len(proto)))
            else:
                if hasattr(self, "status_lbl"):
                    self.status_lbl.config(text=tr("proj.proto_copied", "📋 Мост выкл — протокол ИИ скопирован в буфер обмена как текст ({n} симв.)").format(n=len(proto)))
        self._send_proto_btn = tk.Button(proj_bar, text=tr("proj.ai_protocol", "📋 Протокол ИИ"), command=_send_protocol_prompt, bg="#7c3aed", fg="#fff", activebackground="#6d28d9", activeforeground="#fff", font=("Segoe UI", 8, "bold"), padx=8, pady=1, relief=tk.FLAT, cursor="hand2")
        self._send_proto_btn.pack(side=tk.RIGHT, padx=(4, 0))
        chat_cb = ttk.Combobox(proj_bar, textvariable=self._target_chat_var, values=list(chat_urls.keys()), state="readonly", width=16)
        chat_cb.pack(side=tk.RIGHT)
        def _chat_tip():
            cur = self._target_chat_var.get()
            if cur == "Авто (все)":
                return tr("proj.chat_tip_auto", "Режим «Авто (все)»: запросы принимаются из любой чат-системы; выберите конкретную систему, чтобы ограничить входящий канал")
            return tr("proj.chat_tip_one", "Входящий канал: {chat}. Запросы принимаются только из выбранной системы").format(chat=cur)
        chat_cb._bunker_tip_func = _chat_tip
        self._send_proto_btn._bunker_tip_func = lambda: tr("proj.proto_tip", "Отправить в активный чат и буфер обмена стартовую инструкцию протокола взаимодействия (AST, срезы, JSON-патчи)")
        self._open_chat_btn._bunker_tip_func = lambda: (tr("proj.open_tip_one", "Открыть {chat} в браузере").format(chat=self._target_chat_var.get()) if self._target_chat_var.get() != "Авто (все)" else tr("proj.open_tip_auto", "Выберите конкретную чат-систему, чтобы открыть её в браузере"))
        ttk.Label(proj_bar, text=tr("proj.chat_system", "🌐 Чат-система:"), foreground="#334155", font=("Segoe UI", 8, "bold")).pack(side=tk.RIGHT, padx=(0, 4))
        pw = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        pw.pack(fill=tk.BOTH, expand=True, padx=6, pady=2)

        tree_box = ttk.Frame(pw, width=285)
        tree_box.pack_propagate(False)
        thdr = ttk.Frame(tree_box)
        thdr.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(thdr, text=tr("tree.files", "📁 Файлы"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        ttk.Button(thdr, text="🔄", width=3, command=self._refresh_tree).pack(side=tk.RIGHT)
        self._show_hidden_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(thdr, text=tr("tree.hidden", "Скрытые"), variable=self._show_hidden_var, command=self._refresh_tree).pack(side=tk.RIGHT, padx=(0, 6))

        flt_bar = ttk.Frame(tree_box)
        flt_bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(flt_bar, text="🔍").pack(side=tk.LEFT, padx=(0, 3))
        self._tree_filter_var = tk.StringVar()
        flt_ent = ttk.Entry(flt_bar, textvariable=self._tree_filter_var)
        flt_ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(flt_bar, text="✕", width=2, command=lambda: self._tree_filter_var.set("")).pack(side=tk.RIGHT, padx=(2, 0))
        self._tree_filter_var.trace_add("write", lambda *_: self._refresh_tree())

        tree_wrap = ttk.Frame(tree_box)
        tree_wrap.pack(fill=tk.BOTH, expand=True)
        ysb = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL)
        xsb = ttk.Scrollbar(tree_wrap, orient=tk.HORIZONTAL)
        self.file_tree = ttk.Treeview(tree_wrap, show="tree", selectmode="extended", yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        ysb.config(command=self.file_tree.yview)
        xsb.config(command=self.file_tree.xview)
        ysb.pack(side=tk.RIGHT, fill=tk.Y)
        xsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.file_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.file_tree.column("#0", width=420, stretch=False)
        self.file_tree.bind("<Double-1>", self._on_tree_open)
        self.file_tree.bind("<<TreeviewSelect>>", self._on_tree_open)
        ttk.Button(tree_box, text=tr("tree.files_to_ctx", "📎 Файлы в контекст (DLP)"), command=self._copy_selected_file_dlp).pack(fill=tk.X, pady=(4, 0))
        pw.add(tree_box, weight=0)

        right_area = ttk.Frame(pw)
        pw.add(right_area, weight=1)

        nav_bar = ttk.Frame(right_area, padding=(0, 0, 0, 6))
        nav_bar.pack(fill=tk.X)
        ttk.Button(nav_bar, text=tr("nav.editor", "📝 Редактор"), command=lambda: self._select_tab_index(0)).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(nav_bar, text=tr("nav.patches", "📦 JSON-Патчи"), command=lambda: self._select_tab_index(1)).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(nav_bar, text=tr("nav.dlp", "🛡️ DLP-Бункер"), command=lambda: self._select_tab_index(2)).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(nav_bar, text=tr("nav.back", "↩ Назад"), command=lambda: self._select_tab_index(getattr(self, "_prev_tab_idx", 0))).pack(side=tk.RIGHT)
        ttk.Button(nav_bar, text="▶", width=3, command=lambda: self._step_tab(1)).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Button(nav_bar, text="◀", width=3, command=lambda: self._step_tab(-1)).pack(side=tk.RIGHT, padx=(0, 2))
        ttk.Label(nav_bar, text=tr("nav.section", "Раздел:"), font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self._tab_nav_var = tk.StringVar()
        self._tab_nav_cb = ttk.Combobox(nav_bar, textvariable=self._tab_nav_var, state="readonly", height=22, font=("Consolas", 9))
        self._tab_nav_cb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self._tab_nav_cb.bind("<<ComboboxSelected>>", self._on_nav_combo_selected)

        style = ttk.Style(self.root)
        style.layout("Hidden.TNotebook.Tab", [])
        self.nb = ttk.Notebook(right_area, style="Hidden.TNotebook")
        self.nb.pack(fill=tk.BOTH, expand=True)
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._sync_nav_tabs())

        self._build_editor_tab()
        self._build_patch_tab()
        self._build_dlp_tab()
        self._refresh_tree()
        self.registry.bus.emit("ui_ready", self)
        self.root.after(50, self._sync_nav_tabs)

        self.status_lbl = ttk.Label(self.root, text=tr("status.ready", "Готово"), relief=tk.SUNKEN, anchor=tk.W, padding=(6, 2))
        self.status_lbl.pack(fill=tk.X, side=tk.BOTTOM)

    def _choose_project(self):
        chosen = filedialog.askdirectory(initialdir=self.project_path, title=tr("proj.choose_title", "Выберите папку проекта"))
        if chosen:
            self._switch_to_project(chosen)

    def _build_dlp_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text=tr("dlp.tab", "🛡️ DLP-Бункер и Веб-чат"))
        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Button(bar, text=tr("dlp.btn_file", "📂 Файл"), command=self._load_file_to_dlp_box).pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(bar, text=tr("dlp.btn_paste", "📥 Вставить"), command=self._paste_to_dlp_box).pack(side=tk.LEFT, padx=(0, 3))
        self.btn_dlp_mask = tk.Button(bar, text=tr("dlp.btn_mask", "🔒 Маскировать"), command=self._mask_dlp_only, bg="#94a3b8", fg="#fff", font=("Segoe UI", 9, "bold"), padx=9, pady=2)
        self.btn_dlp_mask.pack(side=tk.LEFT, padx=(0, 3))
        self.btn_dlp_copy = tk.Button(bar, text=tr("dlp.btn_copy", "📋 Копировать"), command=self._copy_from_dlp_box, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=9, pady=2)
        self.btn_dlp_copy.pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(bar, text=tr("dlp.btn_restore", "🔓 Демаскировать (просмотр)"), command=self._restore_text).pack(side=tk.LEFT, padx=(0, 3))
        tk.Button(bar, text=tr("dlp.btn_task_ast", "🗺️ Задача+AST"), command=self._copy_task_with_ast_map, bg="#0f766e", fg="#fff", font=("Segoe UI", 8, "bold"), padx=7, pady=2).pack(side=tk.LEFT, padx=(0, 3))
        tk.Button(bar, text=tr("dlp.btn_slices", "✂️ Срезы"), command=self._build_slices_to_clipboard, bg="#6d28d9", fg="#fff", font=("Segoe UI", 8, "bold"), padx=7, pady=2).pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(bar, text=tr("dlp.btn_rules", "⚙️ Правила DLP"), command=self._open_dlp_rules).pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(bar, text=tr("dlp.btn_clear", "🧹 Очистить"), command=lambda: (self.dlp_txt.delete("1.0", tk.END), self._highlight_dlp_box())).pack(side=tk.RIGHT)
        self.dlp_state_lbl = tk.Label(tab, text=tr("dlp.state_empty", "🟢 Поле пусто — вставьте текст для проверки DLP"), bg="#dcfce7", fg="#15803d", font=("Segoe UI", 9, "bold"), anchor=tk.W, padx=10, pady=4)
        self.dlp_state_lbl.pack(fill=tk.X, pady=(0, 4))
        self.dlp_txt = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 10))
        self.dlp_txt.pack(fill=tk.BOTH, expand=True)
        self.dlp_txt.tag_configure("dlp_safe", background="#dcfce7", foreground="#15803d", font=("Consolas", 10, "bold"))
        self.dlp_txt.tag_configure("dlp_leak", background="#fee2e2", foreground="#b91c1c", font=("Consolas", 10, "bold"))
        self._bind_ru_clipboard(self.dlp_txt)
        self._dlp_hl_after = None
        def _sched_dlp_hl(_e=None):
            if self._dlp_hl_after:
                self.root.after_cancel(self._dlp_hl_after)
            self._dlp_hl_after = self.root.after(220, self._highlight_dlp_box)
        self.dlp_txt.bind("<KeyRelease>", _sched_dlp_hl, add="+")

    def _bind_ru_clipboard(self, widget):
        def _on_ctrl(e):
            if e.keycode == 86:
                try:
                    txt = self.root.clipboard_get()
                    try:
                        widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
                    except tk.TclError:
                        pass
                    widget.insert(tk.INSERT, txt)
                    self.root.after_idle(self._highlight_dlp_box)
                except Exception:
                    pass
                return "break"
            if e.keycode == 65:
                widget.tag_add(tk.SEL, "1.0", "end-1c")
                return "break"
        widget.bind("<Control-KeyPress>", _on_ctrl, add="+")

    def _load_file_to_dlp_box(self):
        from tkinter import filedialog
        fp_str = filedialog.askopenfilename(parent=self.root, initialdir=self.project_path, title=tr("dlp.choose_file_title", "Выберите файл для проверки DLP"))
        if not fp_str:
            return
        try:
            txt = Path(fp_str).read_text(encoding="utf-8", errors="replace")
            self.dlp_txt.delete("1.0", tk.END)
            self.dlp_txt.insert("1.0", txt)
            self._highlight_dlp_box()
        except Exception as exc:
            messagebox.showerror(tr("dlp.read_error", "Ошибка чтения"), str(exc), parent=self.root)

    def _paste_to_dlp_box(self):
        try:
            txt = self.root.clipboard_get()
        except Exception:
            txt = ""
        if txt:
            self.dlp_txt.delete("1.0", tk.END)
            self.dlp_txt.insert("1.0", txt)
            self._highlight_dlp_box()

    def _copy_from_dlp_box(self):
        txt = self.dlp_txt.get("1.0", "end-1c")
        if not txt.strip():
            return
        _, leaks = self.dlp.sanitize(txt)
        if leaks > 0:
            if not self.verify_dlp_password(self.root, tr("dlp.copy_secrets_prompt", "Копирование открытых секретов ({n})").format(n=leaks)):
                return
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.root.update_idletasks()
        self._bunker_outbound = txt
        if leaks > 0:
            self.status_lbl.config(text=tr("dlp.copied_secrets", "🔓 Открытый текст скопирован по паролю (автоочистка буфера через 45 сек)"))
            self.root.after(45000, lambda: (self.root.clipboard_clear() if self.root.clipboard_get() == txt else None))
        else:
            self.status_lbl.config(text=tr("dlp.copied_safe", "📋 Безопасный текст скопирован в буфер обмена"))

    def _highlight_dlp_box(self):
        import re
        box = getattr(self, "dlp_txt", None)
        lbl = getattr(self, "dlp_state_lbl", None)
        if not box or not box.winfo_exists():
            return
        box.tag_remove("dlp_safe", "1.0", tk.END)
        box.tag_remove("dlp_leak", "1.0", tk.END)
        txt = box.get("1.0", "end-1c")
        if not txt.strip():
            if lbl:
                lbl.config(text=tr("dlp.state_empty", "🟢 Поле пусто — вставьте текст для проверки DLP"), bg="#dcfce7", fg="#15803d")
            return
        vis = txt[:60000]
        safe_cnt = 0
        for m in re.finditer(r"<DLP_[A-Z0-9_]+>", vis):
            safe_cnt += 1
            box.tag_add("dlp_safe", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for term in getattr(self.dlp, "_custom_terms", []):
            for p_str in self.dlp._expand_term_patterns(term):
                for m in re.finditer(p_str, vis, flags=re.IGNORECASE):
                    box.tag_add("dlp_leak", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        _, leak_cnt = self.dlp.sanitize(txt)
        b_mask = getattr(self, "btn_dlp_mask", None)
        b_copy = getattr(self, "btn_dlp_copy", None)
        if leak_cnt > 0:
            if lbl:
                lbl.config(text=tr("dlp.state_has_secrets", "🔴 ЕСТЬ СЕКРЕТЫ ({n}): нажмите «🔒 Маскировать», затем «📋 Копировать»").format(n=leak_cnt), bg="#fee2e2", fg="#b91c1c")
            if b_mask:
                b_mask.config(bg="#dc2626")
            if b_copy:
                b_copy.config(bg="#94a3b8")
        else:
            if lbl:
                lbl.config(text=tr("dlp.state_no_secrets", "🟢 СЕКРЕТОВ НЕТ (защищённых тегов: {n}) — можно сразу нажимать «📋 Копировать»").format(n=safe_cnt), bg="#dcfce7", fg="#15803d")
            if b_mask:
                b_mask.config(bg="#94a3b8")
            if b_copy:
                b_copy.config(bg="#16a34a")

    def _mask_dlp_only(self):
        raw = self.dlp_txt.get("1.0", "end-1c")
        if not raw.strip():
            return
        safe, cnt = self.dlp.sanitize(raw)
        self.dlp_txt.delete("1.0", tk.END)
        self.dlp_txt.insert("1.0", safe)
        self._highlight_dlp_box()
        self.status_lbl.config(text=tr("dlp.masked_status", "🔒 Замаскировано объектов: {n}. Теперь нажмите «📋 Копировать».").format(n=cnt))

    def _restore_text(self):
        raw = self.dlp_txt.get("1.0", tk.END).rstrip("\n")
        if not raw.strip():
            return
        restored = self.dlp.restore(raw)
        self.dlp_txt.delete("1.0", tk.END)
        self.dlp_txt.insert("1.0", restored)
        self._highlight_dlp_box()
        self.status_lbl.config(text=tr("dlp.restored_status", "🔓 Демаскировано для просмотра (открытые секреты подсвечены красным)"))
        def _wipe_clip():
            try:
                if self.root.clipboard_get() == restored:
                    self.root.clipboard_clear()
                    self.status_lbl.config(text=tr("dlp.clipboard_wiped", "🧹 Буфер обмена автоматически очищен от секретов DLP"))
            except Exception:
                pass
        self.root.after(45000, _wipe_clip)

    def _build_patch_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="📦 JSON-Патчи")
        top = ttk.Frame(tab)
        top.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(top, text="📋 Вставить JSON", command=self._open_patch_studio).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(top, text="📄 Копировать", command=self._copy_from_patch_box).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(top, text="✂️ Срезы (DLP)", command=self._force_extract_slices).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(top, text="🔍 Dry-Run", command=self._dry_run_patch).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(top, text="🧹 Очистить", command=lambda: self.patch_txt.delete("1.0", tk.END)).pack(side=tk.LEFT)
        tk.Button(top, text="⚡ Применить / Обработать", command=self._apply_patch_text, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=10, pady=2).pack(side=tk.RIGHT)
        self.patch_txt = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 10), undo=True)
        self.patch_txt.pack(fill=tk.BOTH, expand=True)

    def _dry_run_patch(self):
        raw = self.patch_txt.get("1.0", tk.END).strip()
        if not raw:
            try:
                raw = self.root.clipboard_get().strip()
            except Exception:
                raw = ""
        self._open_patch_studio(initial_text=raw, auto_preview=True)


    def _reload_core_runtime(self):
        import importlib
        try:
            import core.bunker_core as _bc
            importlib.reload(_bc)
            self.patcher = _bc.BunkerPatcher(self.project_path)
        except Exception:
            pass

    def _rollback_patch(self):
        ok, rep = self.patcher.rollback_last()
        self.registry.bus.emit("patch_rollback", ok, rep)
        if ok:
            self.status_lbl.config(text=f"↩ {rep}")
            messagebox.showinfo("Откат патча", rep, parent=self.root)
        else:
            messagebox.showwarning("Откат патча", rep, parent=self.root)

    def _copy_task_with_ast_map(self):
        task = self.dlp_txt.get("1.0", tk.END).strip()
        ast_map = self.patcher.build_ast_map(task_hint=task)
        combined = (
            f"### ЗАДАЧА ###\n{task or '(опишите задачу)'}\n\n"
            "ИНСТРУКЦИЯ ПО ОТВЕТУ (DLP-БУНКЕР):\n"
            "1. ПАМЯТЬ И КОНТЕКСТ: НЕ перезапрашивай уже полученные в истории диалога строки и AST-карту! Запрашивай срезы ТОЛЬКО если нужных строк ещё нет в чате, ты не попал в диапазон или контекст сжат.\n"
            "2. КАРТА ПРОЕКТА (AST): если карта ещё не получена — выведи ТОЛЬКО fenced json-блок: {\"need_ast\": true}.\n"
            "3. ДОЗАПРОС КОДА: если не хватает точных строк файла — выведи ТОЛЬКО fenced json-блок со строго заданными ключами start_line и end_line (БЕЗ массива lines): {\"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 120}]}.\n"
            "4. ФОРМАТ ПАТЧА (СТРОГАЯ ОБЁРТКА): выводи ответ в одном fenced json-блоке с корневым объектом {\"actions\": [...], \"next_step\": \"...\"} (поддерживаются action: create_file, replace_block, insert_after, py_upsert_method). Не выводи сырой Python-код вне JSON.\n"
            "5. ЭКРАНИРОВАНИЕ И ЛИМИТ: разбивай крупные правки на этапы (до 3200 симв., 1 файл за шаг); строго экранируй в JSON обратные слэши (\\\\), кавычки (\\\") и переносы (\\n); запрещены тройные кавычки внутри JSON-строк.\n"
            "6. ПРОДОЛЖЕНИЕ: если есть следующий этап, после закрытия json-блока напиши строку '👉 далее'.\n\n"
            f"### AST-КАРТА ПРОЕКТА ###\n{ast_map}"
        )
        safe_pkg, cnt = self.dlp.sanitize(combined)
        self._copy_chunked_manual(safe_pkg, f"🗺️ Задача + AST-карта (DLP скрыто: {cnt})")

    def _split_manual_chunks(self, text: str) -> list:
        from core.bunker_core import get_ast_char_limit
        t_chat = self._target_chat_var.get() if hasattr(self, "_target_chat_var") else "Авто (все)"
        lim = get_ast_char_limit(t_chat)
        if not text or len(text) <= lim:
            return [text] if text else []
        secs = text.split("\n\n=== ")
        parts = [secs[0]] + ["=== " + s for s in secs[1:]] if len(secs) > 1 else [text]
        chunks, buf = [], ""
        for p in parts:
            if len(p) > lim:
                if buf:
                    chunks.append(buf)
                    buf = ""
                for i in range(0, len(p), lim):
                    chunks.append(p[i:i + lim])
            elif buf and len(buf) + len(p) + 2 > lim:
                chunks.append(buf)
                buf = p
            else:
                buf = (buf + "\n\n" + p) if buf else p
        if buf:
            chunks.append(buf)
        tot = len(chunks)
        if tot <= 1:
            return chunks
        return [f"[Часть {i}/{tot}{' — ответь только словом Жду' if i < tot else ' — все части переданы, выполняй задачу'}]\n{c}" for i, c in enumerate(chunks, 1)]

    def _copy_chunked_manual(self, safe_text: str, status_prefix: str):
        chunks = self._split_manual_chunks(safe_text)
        self._bunker_outbound = safe_text
        if len(chunks) <= 1:
            self._manual_chunk_queue = []
            self.root.clipboard_clear()
            self.root.clipboard_append(safe_text)
            self.root.update_idletasks()
            self.status_lbl.config(text=f"{status_prefix} ({len(safe_text)} симв.)")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(chunks[0])
        self.root.update_idletasks()
        self._manual_chunk_queue = chunks[1:]
        self.status_lbl.config(text=f"{status_prefix}: Часть 1/{len(chunks)} в буфере — вставьте в чат, затем нажмите '📨 След. кусок ({len(chunks)-1})'")
        dlg = getattr(self, "_manual_chunk_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            except Exception:
                pass
        dlg = tk.Toplevel(self.root)
        self._manual_chunk_dlg = dlg
        dlg.title("📦 Ручная отправка по частям (без MCP)")
        dlg.geometry("460x165")
        dlg.attributes("-topmost", True)
        lbl = tk.Label(dlg, text=f"✅ Часть 1 из {len(chunks)} уже в буфере обмена!\n1. Вставьте её в чат ИИ (Ctrl+V) и отправьте.\n2. Дождитесь ответа «Жду» и нажмите кнопку ниже:", justify=tk.LEFT, font=("Segoe UI", 9), padx=14, pady=10)
        lbl.pack(fill=tk.X)
        idx_box = [1]
        def _next_chunk():
            if not self._manual_chunk_queue:
                dlg.destroy()
                return
            nxt = self._manual_chunk_queue.pop(0)
            idx_box[0] += 1
            rem = len(self._manual_chunk_queue)
            self.root.clipboard_clear()
            self.root.clipboard_append(nxt)
            self.root.update_idletasks()
            if rem > 0:
                lbl.config(text=f"✅ Часть {idx_box[0]} из {len(chunks)} скопирована в буфер!\nВставьте в чат, дождитесь «Жду» и нажмите далее:")
                btn_nxt.config(text=f"📋 Скопировать часть {idx_box[0]+1}/{len(chunks)} (осталось {rem})")
            else:
                lbl.config(text=f"✅ Финальная часть {idx_box[0]} из {len(chunks)} в буфере!\nВставьте в чат ИИ — теперь он выполнит задачу.")
                btn_nxt.config(text="✅ Готово (закрыть)", command=dlg.destroy)
        btn_nxt = tk.Button(dlg, text=f"📋 Скопировать часть 2/{len(chunks)} (осталось {len(chunks)-1})", command=_next_chunk, bg="#2563eb", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=6)
        btn_nxt.pack(pady=(2, 10))

    def _build_slices_to_clipboard(self):
        from core.bunker_core import extract_clean_json
        raw = self.dlp_txt.get("1.0", tk.END).strip()
        if not raw:
            try:
                raw = self.root.clipboard_get().strip()
            except Exception:
                raw = ""
        if not raw:
            messagebox.showinfo(tr("dlp.slices_title", "Срезы кода"), tr("dlp.no_slices_req", "Вставьте JSON с 'need_slices' в поле или скопируйте в буфер."), parent=self.root)
            return
        clean_req = extract_clean_json(raw)
        ok, slices_txt = self.patcher.extract_slices(clean_req)
        if not ok:
            messagebox.showerror(tr("dlp.slices_title", "Срезы кода"), slices_txt, parent=self.root)
            return
        reminder = "\n\n[НАПОМИНАНИЕ ПРОТОКОЛА: не перезапрашивай уже полученные в чате строки и AST — используй их из истории диалога (дозапрос только при промахе по строкам); выводи патч строго в fenced json-блоке с обёрткой {\"actions\": [...], \"next_step\": \"...\"}, без тройных кавычек внутри строк, экранируй \\n и \\\", для Google AI держи ответ < 3200 симв. (при большом объёме дели на этапы + 👉 далее).]"
        safe_slices, cnt = self.dlp.sanitize(slices_txt + reminder)
        self._copy_chunked_manual(safe_slices, f"✂️ Срезы собраны (DLP скрыто: {cnt})")

    def verify_dlp_password(self, parent=None, action_title: str = "Отключение / изменение DLP") -> bool:
        import base64, hashlib, hmac, os
        from tkinter import simpledialog
        from core.dpapi_store import read_protected_json, write_protected_json
        lock_file = Path(self.project_path) / ".codegen_studio" / "ai_lock.json"
        saved = read_protected_json(lock_file, {})
        salt_b64, dk_b64 = saved.get("salt"), saved.get("dk")
        if not (salt_b64 and dk_b64):
            new_pwd = simpledialog.askstring(action_title, "Задайте мастер-пароль для защиты DLP и ИИ (мин. 6 символов):", show="*", parent=parent or self.root)
            if not new_pwd or len(new_pwd) < 6:
                messagebox.showwarning("Слабый пароль", "Пароль должен быть не короче 6 символов.", parent=parent or self.root)
                return False
            salt = os.urandom(16)
            dk = hashlib.pbkdf2_hmac("sha256", new_pwd.encode("utf-8"), salt, 150_000)
            lock_file.parent.mkdir(parents=True, exist_ok=True)
            write_protected_json(lock_file, {"salt": base64.b64encode(salt).decode("ascii"), "dk": base64.b64encode(dk).decode("ascii")})
            return True
        pwd = simpledialog.askstring(action_title, "Введите пароль для отключения или изменения DLP:", show="*", parent=parent or self.root)
        if not pwd:
            return False
        actual_dk = hashlib.pbkdf2_hmac("sha256", pwd.encode("utf-8"), base64.b64decode(salt_b64), 150_000)
        if not hmac.compare_digest(actual_dk, base64.b64decode(dk_b64)):
            messagebox.showerror("Доступ запрещён", "Неверный пароль! DLP остаётся включённым.", parent=parent or self.root)
            return False
        return True

    def _open_dlp_rules(self):
        from ui_core.dlp_dialogs import show_dlp_rules_dialog
        show_dlp_rules_dialog(self)

    def _open_backup_history(self):
        from ui_core.dlp_dialogs import show_backup_history_dialog
        show_backup_history_dialog(self)
    def _on_patch_done(self, ok: bool, msg: str, raw: str = ""):
        self._reload_core_runtime()
        if hasattr(self, "registry"):
            self.registry.bus.emit("patch_applied", ok, msg, raw)
        if ok:
            self._refresh_tree()
            if getattr(self, "_editing_rel", ""):
                self._reload_editor_file()
            if hasattr(self, "_scan_editor_dlp"):
                self.root.after(80, self._scan_editor_dlp)
            if hasattr(self, "status_lbl"):
                self.status_lbl.config(text=f"✅ {msg.splitlines()[0]}")

    def _refresh_tree(self):
        if not hasattr(self, "file_tree"):
            return
        opened = set()
        def _collect_open(parent=""):
            for iid in self.file_tree.get_children(parent):
                if self.file_tree.item(iid, "open"):
                    opened.add(iid)
                _collect_open(iid)
        _collect_open()
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        self.file_tree.tag_configure("dir_item", foreground="#0f172a", font=("Segoe UI", 9, "bold"))
        self.file_tree.tag_configure("hidden_item", foreground="#be185d", background="#fce7f3")
        self.file_tree.tag_configure("ext_py", foreground="#1d4ed8")
        self.file_tree.tag_configure("ext_cfg", foreground="#b45309")
        self.file_tree.tag_configure("ext_doc", foreground="#15803d")
        self.file_tree.tag_configure("ext_other", foreground="#334155")
        show_hidden = self._show_hidden_var.get() if hasattr(self, "_show_hidden_var") else False
        flt = self._tree_filter_var.get().strip().lower() if hasattr(self, "_tree_filter_var") else ""
        skip_sys = {"__pycache__", ".git", "venv", ".venv", "node_modules", "dumps", "dist", "bunker_backups", ".bunker_backups"}
        root = Path(self.project_path)
        if not root.is_dir():
            return
        root_iid = "__root__"
        self.file_tree.insert("", tk.END, iid=root_iid, text=f"🗂️ {root.name}", open=True, tags=("dir_item",))
        cnt = [0]
        def _has_match(d: Path) -> bool:
            if not flt:
                return True
            for p in d.rglob("*"):
                if any(x in skip_sys for x in p.parts):
                    continue
                rel_p = p.relative_to(root).as_posix().lower()
                if not show_hidden and any(x.startswith(".") for x in p.relative_to(root).parts):
                    continue
                if flt in rel_p:
                    return True
            return False
        def _walk(cur_dir: Path, parent_iid: str):
            if cnt[0] >= 1200:
                return
            try:
                entries = sorted(cur_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            except Exception:
                return
            for entry in entries:
                if cnt[0] >= 1200:
                    break
                if entry.name in skip_sys:
                    continue
                rel_parts = entry.relative_to(root).parts
                is_hidden = any(p.startswith(".") for p in rel_parts)
                if is_hidden and not show_hidden:
                    continue
                rel = entry.relative_to(root).as_posix()
                if entry.is_dir():
                    if flt and not _has_match(entry):
                        continue
                    cnt[0] += 1
                    tag = "hidden_item" if is_hidden else "dir_item"
                    self.file_tree.insert(parent_iid, tk.END, iid=rel, text=f"📁 {entry.name}", open=(bool(flt) or rel in opened), tags=(tag,))
                    _walk(entry, rel)
                elif entry.is_file():
                    if flt and flt not in rel.lower():
                        continue
                    cnt[0] += 1
                    sfx = entry.suffix.lower()
                    tag = "hidden_item" if is_hidden else ("ext_py" if sfx == ".py" else ("ext_cfg" if sfx in (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg") else ("ext_doc" if sfx in (".md", ".txt", ".rst") else "ext_other")))
                    self.file_tree.insert(parent_iid, tk.END, iid=rel, text=f"📄 {entry.name}", tags=(tag,))
        _walk(root, root_iid)


    def _copy_selected_file_dlp(self):
        sel = self.file_tree.selection()
        if not sel:
            messagebox.showinfo("Файлы в контекст", "Сначала выберите один или несколько файлов в дереве слева (Ctrl+Click).", parent=self.root)
            return
        blocks = []
        total_masked = 0
        fence = chr(96) * 3
        for item_id in sel:
            rel = str(item_id)
            fp = Path(self.project_path) / rel
            if not fp.is_file():
                continue
            raw = fp.read_text(encoding="utf-8", errors="replace")
            safe_raw, masked = self.dlp.sanitize(raw)
            total_masked += masked
            lang = "python" if fp.suffix.lower() == ".py" else ""
            blocks.append(f"=== ФАЙЛ: {rel} ===\n{fence}{lang}\n{safe_raw}\n{fence}")
        if not blocks:
            messagebox.showinfo("Файлы в контекст", "Выберите хотя бы один файл (не папку).", parent=self.root)
            return
        payload = "\n\n".join(blocks)
        self._copy_chunked_manual(payload, f"🛡️ Файлов в контекст: {len(blocks)} (DLP скрыто: {total_masked})")
        self._bunker_active_tab_id = ""
        self._bunker_push_seq = int(getattr(self, "_bunker_push_seq", 0)) + 1

    def _build_editor_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text=tr("editor.tab", "📝 Редактор файла"))
        self._editing_rel = ""
        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 6))
        self.ed_file_lbl = ttk.Label(bar, text=tr("editor.no_file", "Файл не выбран"), font=("Segoe UI", 9, "bold"), foreground="#334155")
        self.ed_file_lbl.pack(side=tk.LEFT)
        tk.Button(bar, text=tr("editor.btn_save", "💾 Сохранить"), command=self._save_editor_file, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=8, pady=2).pack(side=tk.RIGHT)
        ttk.Button(bar, text=tr("editor.btn_reset", "↩ Сброс"), command=self._reload_editor_file).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Button(bar, text="↷", width=3, command=self._editor_redo).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Button(bar, text="↶", width=3, command=self._editor_undo).pack(side=tk.RIGHT, padx=(0, 2))
        ttk.Button(bar, text=tr("editor.btn_to_dlp", "🔒 В DLP"), command=self._send_editor_to_dlp).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Button(bar, text=tr("editor.btn_graph", "🕸️ На граф"), command=self._return_to_graph_tab).pack(side=tk.RIGHT, padx=(0, 4))
        self.ed_txt = scrolledtext.ScrolledText(tab, wrap=tk.NONE, font=("Consolas", 10), undo=True, maxundo=-1)
        self.ed_txt.pack(fill=tk.BOTH, expand=True)
        self.ed_txt.bind("<Control-s>", lambda _e: (self._save_editor_file(), "break")[1])
        self.ed_txt.bind("<Control-z>", lambda _e: (self._editor_undo(), "break")[1])
        self.ed_txt.bind("<Control-y>", lambda _e: (self._editor_redo(), "break")[1])
        from ui_core.editor_enhancer import attach_editor_enhancer
        attach_editor_enhancer(self)

    def _save_editor_file(self):
        import ast
        if hasattr(self, "_sync_editor_lines"):
            self.root.after_idle(self._sync_editor_lines)
        if not getattr(self, "_editing_rel", ""):
            return
        fp = Path(self.project_path) / self._editing_rel
        content = self.ed_txt.get("1.0", "end-1c")
        if fp.suffix == ".py":
            try:
                ast.parse(content, filename=str(fp))
            except SyntaxError as se:
                messagebox.showerror(tr("editor.syntax_error", "Синтаксическая ошибка"), f"{fp.name}:{se.lineno} — {se.msg}", parent=self.root)
                return
        fp.write_text(content, encoding="utf-8")
        self.status_lbl.config(text=tr("editor.saved_status", "💾 Файл сохранён: {rel}").format(rel=self._editing_rel))

    def _send_editor_to_dlp(self):
        rel = getattr(self, "_editing_rel", "") or "snippet.txt"
        lines = self.ed_txt.get("1.0", "end-1c").splitlines()
        numbered = "\n".join(f"{i:4d} | {ln}" for i, ln in enumerate(lines, 1))
        self.dlp_txt.delete("1.0", tk.END)
        self.dlp_txt.insert("1.0", f"=== {rel} ===\n{numbered}")
        self.nb.select(2)
        self.status_lbl.config(text=tr("editor.sent_dlp", "🔒 Файл {rel} передан в DLP-шлюз ({n} строк)").format(rel=rel, n=len(lines)))

    def _run_unit_tests(self):
        import io
        import threading
        import unittest
        self.status_lbl.config(text="🧪 Запуск автотестов проекта...")
        def _worker():
            tdir = Path(self.project_path) / "tests"
            buf = io.StringIO()
            if not tdir.is_dir():
                out_txt = "Папка tests/ не найдена в текущем проекте."
                ok = False
            else:
                loader = unittest.TestLoader()
                suite = loader.discover(start_dir=str(tdir), pattern="test_*.py", top_level_dir=self.project_path)
                runner = unittest.TextTestRunner(stream=buf, verbosity=2)
                res = runner.run(suite)
                ok = res.wasSuccessful()
                out_txt = buf.getvalue()
            def _show():
                self.status_lbl.config(text="✅ Автотесты пройдены!" if ok else "❌ Есть ошибки в автотестах")
                dlg = tk.Toplevel(self.root)
                dlg.title("✅ Тесты пройдены" if ok else "❌ Результаты тестов")
                dlg.geometry("680x420")
                dlg.transient(self.root)
                box = scrolledtext.ScrolledText(dlg, wrap=tk.WORD, font=("Consolas", 9), bg="#0f172a", fg="#e2e8f0")
                box.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)
                box.tag_config("pass_ok", foreground="#4ade80", font=("Consolas", 9, "bold"))
                box.tag_config("fail_err", foreground="#f87171", font=("Consolas", 9, "bold"))
                for ln in out_txt.splitlines():
                    s_ln = ln.strip()
                    tag = "pass_ok" if (s_ln.endswith("... ok") or s_ln == "OK" or s_ln.startswith("Ran ")) else ("fail_err" if ("FAIL" in s_ln or "ERROR" in s_ln) else "")
                    box.insert(tk.END, ln + "\n", (tag,) if tag else ())
                def _copy_sel_or_all(_e=None):
                    try:
                        txt = box.get(tk.SEL_FIRST, tk.SEL_LAST)
                    except Exception:
                        txt = box.get("1.0", tk.END).strip()
                    safe, masked = self.dlp.sanitize(txt)
                    dlg.clipboard_clear()
                    dlg.clipboard_append(safe)
                    self.status_lbl.config(text=f"📋 Лог тестов скопирован в буфер (DLP скрыто: {masked})")
                    return "break"
                def _sel_all(_e=None):
                    box.tag_add(tk.SEL, "1.0", tk.END)
                    box.mark_set(tk.INSERT, "1.0")
                    return "break"
                box.bind("<Control-c>", _copy_sel_or_all)
                box.bind("<Control-C>", _copy_sel_or_all)
                box.bind("<Control-a>", _sel_all)
                box.bind("<Control-A>", _sel_all)
                box.bind("<Key>", lambda e: None if ((e.state & 0x4) or e.keysym in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next")) else "break")
                box.focus_set()
                bot = ttk.Frame(dlg)
                bot.pack(fill=tk.X, padx=10, pady=(0, 8))
                ttk.Button(bot, text="📋 Скопировать всё (DLP)", command=_copy_sel_or_all).pack(side=tk.LEFT)
                ttk.Button(bot, text="Закрыть", command=dlg.destroy).pack(side=tk.RIGHT)
            self.root.after(0, _show)
        threading.Thread(target=_worker, daemon=True).start()

    def _export_bunker_zip(self):
        try:
            from build_bunker_zip import build_zip
            zp = build_zip(self.project_path)
            self.root.clipboard_clear()
            self.root.clipboard_append(str(zp))
            self.root.update_idletasks()
            self.status_lbl.config(text=f"📦 Архив ядра собран: {zp.name} (путь в буфере)")
            messagebox.showinfo("Дистрибутив собран", f"Чистое ядро упаковано (без плагинов):\n{zp}\n\nПуть скопирован в буфер обмена.", parent=self.root)
        except Exception as exc:
            messagebox.showerror("Ошибка сборки .ZIP", str(exc), parent=self.root)

    def _open_plugins_manager(self):
        from ui_core.project_manager_ui import show_plugins_manager_dialog
        show_plugins_manager_dialog(self)


    def _update_status_summary(self):
        if not hasattr(self, "status_lbl"):
            return
        cnt_p = len(getattr(self, "_loaded_plugins", []) or [])
        cnt_s = len(getattr(self.dlp, "_forward", {}) or {})
        proj = Path(self.project_path).name
        ai_st = tr("status.ai_unlocked", "ИИ: разблокирован") if getattr(self, "_ai_unlocked", False) else tr("status.ai_local", "ИИ: локально")
        self.status_lbl.config(text=tr("status.summary", "✅ Ядро готово  │  Проект: {proj}  │  Модулей: {plugins}  │  Секретов в DLP-сейфе: {secrets}  │  {ai}").format(proj=proj, plugins=cnt_p, secrets=cnt_s, ai=ai_st))

    def _on_nav_combo_selected(self, _event=None):
        idx = self._tab_nav_cb.current()
        mapping = getattr(self, "_nav_combo_indices", None)
        if mapping and 0 <= idx < len(mapping):
            self._select_tab_index(mapping[idx])
        elif idx >= 0:
            self._select_tab_index(idx)

    def _step_tab(self, delta: int):
        tabs = self.nb.tabs()
        if not tabs:
            return
        cur = self.nb.index(self.nb.select())
        self._select_tab_index((cur + delta) % len(tabs))

    def _select_tab_index(self, idx: int):
        if not hasattr(self, "nb"):
            return
        tabs = self.nb.tabs()
        if not tabs:
            return
        try:
            prev_idx = self.nb.index(self.nb.select())
            if prev_idx != idx:
                self._prev_tab_idx = prev_idx
        except Exception:
            pass
        safe_idx = max(0, min(len(tabs) - 1, idx))
        self.nb.select(tabs[safe_idx])
        self.root.update_idletasks()
        self._sync_nav_tabs()

    def _sync_nav_tabs(self):
        if not hasattr(self, "nb") or not hasattr(self, "_tab_nav_cb"):
            return
        tabs = self.nb.tabs()
        def _classify(idx: int, label: str):
            if idx < 3:
                return (0, tr("nav.group_core", "ЯДРО   "))
            low = label.lower()
            if any(k in low for k in ("аудит", "audit", "git", "поиск", "search", "каркас", "scaffold", "сборка", "build", "редактор", "editor")):
                return (1, tr("nav.group_code", "КОД    "))
            if any(k in low for k in ("api", "шаблон", "template", "консилиум", "consilium", "mcp", "коннектор", "connector", "lan", "шлюз", "gateway", "мост", "bridge")):
                return (2, tr("nav.group_ai", "ИИ/СЕТЬ"))
            return (3, tr("nav.group_service", "СЕРВИС "))
        items = []
        for i, tid in enumerate(tabs):
            raw = str(self.nb.tab(tid, "text")).strip()
            prio, grp = _classify(i, raw)
            items.append((prio, i, grp, raw))
        items.sort(key=lambda x: (x[0], x[1] if x[0] == 0 else x[3].lower()))
        titles = [f"{pos + 1:02d} │ {grp} │ {raw}" for pos, (_p, _i, grp, raw) in enumerate(items)]
        self._nav_combo_indices = [it[1] for it in items]
        self._tab_nav_cb["values"] = titles
        if titles:
            try:
                cur = self.nb.index(self.nb.select())
                pos = self._nav_combo_indices.index(cur)
                self._tab_nav_var.set(titles[pos])
            except Exception:
                self._tab_nav_var.set(titles[0])

    def _open_audit_tab(self):
        for i, tid in enumerate(self.nb.tabs()):
            t = str(self.nb.tab(tid, "text"))
            if "Аудит" in t or "🩺" in t:
                self._select_tab_index(i)
                return
        messagebox.showinfo("AST-аудит", "Плагин ext_code_audit не активен. Проверьте меню 🧩 Плагины.", parent=self.root)

    def _reload_editor_file(self):
        rel = getattr(self, "_editing_rel", "")
        if not rel:
            return
        fp = Path(self.project_path) / rel
        if not fp.is_file():
            return
        raw = fp.read_text(encoding="utf-8", errors="replace")
        self.ed_txt.delete("1.0", tk.END)
        self.ed_txt.insert("1.0", raw)
        self.status_lbl.config(text=tr("editor.reset_status", "↩ Правки отменены, файл перечитан с диска: {rel}").format(rel=rel))

    def _return_to_graph_tab(self):
        for i, tid in enumerate(self.nb.tabs()):
            txt = str(self.nb.tab(tid, "text"))
            if "Граф" in txt or "🕸️" in txt:
                self._select_tab_index(i)
                return
        self._select_tab_index(getattr(self, "_prev_tab_idx", 0))


    def _recent_projects_file(self) -> Path:
        from ui_core.project_manager_ui import recent_projects_file
        return recent_projects_file()

    def _remember_project(self, proj_dir: str) -> None:
        from ui_core.project_manager_ui import remember_project
        remember_project(proj_dir)

    def _switch_to_project(self, target_dir: str) -> None:
        from ui_core.project_manager_ui import switch_to_project
        switch_to_project(self, target_dir)

    def _show_recent_projects_menu(self):
        from ui_core.project_manager_ui import show_recent_projects_menu
        show_recent_projects_menu(self)

    def _on_tree_open(self, _e=None):
        sel = self.file_tree.selection()
        if not sel:
            return
        iid = str(sel[0])
        item = self.file_tree.item(iid)
        vals = item.get("values") or []
        rel = str(vals[0]) if vals else (iid if (Path(self.project_path) / iid).exists() else str(item.get("text", "")).strip())
        if rel and (Path(self.project_path) / rel).is_file():
            self.open_rel_in_editor(rel)

    def open_rel_in_editor(self, rel: str):
        from ui_core.editor_enhancer import open_file_in_editor
        open_file_in_editor(self, rel)

    def _highlight_editor_syntax(self, rel: str = ""):
        from ui_core.editor_enhancer import highlight_editor_syntax
        highlight_editor_syntax(self, rel)

    def _editor_undo(self):
        try:
            self.ed_txt.edit_undo()
            self._highlight_editor_syntax(getattr(self, "_editing_rel", ""))
        except Exception:
            pass

    def _editor_redo(self):
        try:
            self.ed_txt.edit_redo()
            self._highlight_editor_syntax(getattr(self, "_editing_rel", ""))
        except Exception:
            pass
    def _open_plugin_tab(self, keyword: str, plugin_name: str = ""):
        for i, tid in enumerate(self.nb.tabs()):
            if keyword.lower() in str(self.nb.tab(tid, "text")).lower():
                self._select_tab_index(i)
                return
        messagebox.showinfo("Модуль не активен", f"Включите плагин '{plugin_name}' в меню '🧩 Плагины' и перезапустите.", parent=self.root)

    def _open_tasks_file(self):
        from ui_core.debug_log_dialog import DebugLogDialog
        DebugLogDialog(self.root, project_dir=self.project_path, status_lbl=self.status_lbl)

    def _open_quarantine_or_dlp(self):
        for i, tid in enumerate(self.nb.tabs()):
            if "карантин" in str(self.nb.tab(tid, "text")).lower():
                self._select_tab_index(i)
                return
        self._select_tab_index(2)
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text="🛡️ Открыт DLP-шлюз (вставьте лог и нажмите 'Маскировать')")

    def _paste_and_open_patch(self):
        self._open_patch_studio()

    def _open_settings_dialog(self):
        from ui_core.dlp_dialogs import show_settings_dialog
        show_settings_dialog(self)

    def _fulfill_slices_json(self, data: dict) -> str:
        import json
        ok, joined = self.patcher.extract_slices(json.dumps(data, ensure_ascii=False))
        if not ok:
            return joined
        reminder = "\n\n[НАПОМИНАНИЕ ПРОТОКОЛА: не перезапрашивай уже полученные в чате строки и AST — используй их из истории диалога (дозапрос только при промахе по строкам); выводи патч строго в fenced json-блоке с обёрткой {\"actions\": [...], \"next_step\": \"...\"}, без тройных кавычек внутри строк, экранируй \\n и \\\", для Google AI держи ответ < 3200 симв. (при большом объёме дели на этапы + 👉 далее).]"
        safe_out, masked = self.dlp.sanitize(joined + reminder)
        self._bunker_outbound = safe_out
        self.root.clipboard_clear()
        self.root.clipboard_append(safe_out)
        self.root.update_idletasks()
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text=f"✂️ Срезы собраны, очищены DLP ({masked} замен) и скопированы в буфер!")
        return safe_out

    def _apply_patch_text(self):
        raw = self.patch_txt.get("1.0", tk.END).strip()
        if not raw:
            try:
                raw = self.root.clipboard_get().strip()
            except Exception:
                raw = ""
        self._open_patch_studio(initial_text=raw, auto_preview=False)

    def show_ai_patch_error(self, err_msg: str, raw_payload: str, parent=None, target_box=None, on_fixed=None) -> None:
        safe_err = self.dlp.sanitize(err_msg)[0] if getattr(self, "dlp", None) else err_msg
        safe_json = self.dlp.sanitize(raw_payload)[0] if getattr(self, "dlp", None) else raw_payload
        short_json = safe_json if len(safe_json) <= 1500 else (safe_json[:900] + "\n... [середина сокращена для лимита чата] ...\n" + safe_json[-500:])
        report = (
            f"Ошибка Codegen Studio: {safe_err[:1200]}\n\n"
            "⚠️ Инструкция для ИИ: проанализируй ошибку, проверь отступы, экранирование \\n / \\\" и при необходимости запроси актуальный срез через {\"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 120}]}.\n\n"
            f"Фрагмент JSON:\n{short_json}"
        )
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text="⚠️ Обнаружена ошибка проверки/применения патча (DLP)")

        dlg = tk.Toplevel(parent or self.root)
        dlg.title("❌ Ошибка патча")
        dlg.geometry("860x620")
        dlg.transient(parent or self.root)

        hdr = ttk.Frame(dlg, padding=(12, 8, 12, 2))
        hdr.pack(fill=tk.X)
        ttk.Label(hdr, text="⚠️ Детали ошибки при проверке или применении патча:", font=("Segoe UI", 10, "bold"), foreground="#b91c1c").pack(anchor=tk.W)
        ttk.Label(hdr, text="Описание ошибки (перенос строк включён)", font=("Segoe UI", 8, "italic"), foreground="#475569").pack(anchor=tk.W)

        pw = ttk.PanedWindow(dlg, orient=tk.VERTICAL)
        pw.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        err_box = scrolledtext.ScrolledText(pw, wrap=tk.WORD, font=("Consolas", 9), height=11, bg="#1e1e1e", fg="#f8fafc", insertbackground="#fff")
        err_box.insert("1.0", f"❌ Ошибки валидации:\n• {safe_err}")
        err_box.bind("<Key>", lambda e: None if (e.state & 0x4 and e.keysym.lower() in ("c", "a")) else "break")
        pw.add(err_box, weight=3)

        bot_pane = ttk.Frame(pw)
        ttk.Label(bot_pane, text="Проблемный JSON / текст патча", font=("Segoe UI", 8, "bold"), foreground="#334155").pack(anchor=tk.W, pady=(4, 2))
        json_box = scrolledtext.ScrolledText(bot_pane, wrap=tk.NONE, font=("Consolas", 9), height=9, bg="#1e1e1e", fg="#e2e8f0", insertbackground="#fff")
        json_box.insert("1.0", safe_json)
        json_box.bind("<Key>", lambda e: None if (e.state & 0x4 and e.keysym.lower() in ("c", "a")) else "break")
        json_box.pack(fill=tk.BOTH, expand=True)
        pw.add(bot_pane, weight=2)

        st_lbl = ttk.Label(dlg, text="Нажмите кнопку ниже, чтобы скопировать ошибку и передать её в чат ИИ", foreground="#475569", padding=(12, 2))
        st_lbl.pack(fill=tk.X)

        bot = ttk.Frame(dlg, padding=(12, 4, 12, 10))
        bot.pack(fill=tk.X)

        def _copy_all():
            self.root.clipboard_clear()
            self.root.clipboard_append(report)
            self.root.update_idletasks()
            self._bunker_outbound = report
            self._bunker_outbound_as_text = True
            self._bunker_active_tab_id = ""
            self._bunker_push_seq = int(getattr(self, "_bunker_push_seq", 0)) + 1
            if hasattr(self, "status_lbl"):
                self.status_lbl.config(text="📋 Ошибка + JSON переданы в поле ввода чата -> нажмите Отправить!")
            try:
                dlg.destroy()
            except Exception:
                pass
            cur_p = getattr(self, "_active_patch_dlg", None)
            if cur_p is not None:
                try:
                    if cur_p.win.winfo_exists():
                        cur_p.win.destroy()
                except Exception:
                    pass
            toast = tk.Toplevel(self.root)
            toast.overrideredirect(True)
            toast.attributes("-topmost", True)
            tk.Label(toast, text="📋 Ошибка скопирована и передана в поле ввода Google\nПодтвердите отправку в браузере!", bg="#15803d", fg="#fff", font=("Segoe UI", 9, "bold"), padx=16, pady=10).pack()
            toast.update_idletasks()
            self.root.update_idletasks()
            w, h = toast.winfo_width(), toast.winfo_height()
            x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w) // 2)
            y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - h) // 2)
            toast.geometry(f"+{x}+{y}")
            toast.after(3000, lambda: toast.destroy() if toast.winfo_exists() else None)

        def _send_to_ai_fix():
            if not getattr(self, "_ai_unlocked", False):
                st_lbl.config(text="🔒 Разблокируйте ИИ/API кнопкой '🔒 ИИ: выкл' на верхней панели!", foreground="#b45309")
                return
            st_lbl.config(text="⏳ Отправка в ИИ-фикс (внутренний ИИ) для анализа и исправления...", foreground="#1565c0")
            btn_ai.config(state=tk.DISABLED)
            def _cb(ok_fix: bool, reply: str):
                btn_ai.config(state=tk.NORMAL)
                if ok_fix:
                    if target_box is not None:
                        target_box.delete("1.0", tk.END)
                        target_box.insert("1.0", reply)
                    if on_fixed:
                        on_fixed(reply)
                    st_lbl.config(text="✅ Исправленный патч от ИИ подставлен в редактор патчей!", foreground="#15803d")
                    dlg.destroy()
                else:
                    st_lbl.config(text=f"❌ Ошибка ИИ-фикса: {reply}", foreground="#b91c1c")
            res = self.registry.bus.emit("ai_fix_request", report, _cb)
            if not res:
                btn_ai.config(state=tk.NORMAL)
                st_lbl.config(text="⚠️ Плагин внутреннего ИИ (ext_api_router) не подключён.", foreground="#b45309")

        has_api = "ext_api_router" in getattr(self.registry, "loaded", {})
        btn_ai = tk.Button(bot, text="🤖 ИИ-фикс (внутренний ИИ)", command=_send_to_ai_fix, bg="#0284c7" if has_api else "#94a3b8", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=4, relief=tk.FLAT, state=tk.NORMAL if has_api else tk.DISABLED)
        btn_ai.pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(bot, text="📋 Скопировать ошибку + JSON для ИИ", command=_copy_all, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=4, relief=tk.FLAT).pack(side=tk.LEFT)
        ttk.Button(bot, text="Закрыть", command=dlg.destroy).pack(side=tk.RIGHT)

    def _paste_into_patch_box(self):
        try:
            clip = self.root.clipboard_get()
            if clip:
                self.patch_txt.delete("1.0", tk.END)
                self.patch_txt.insert("1.0", clip)
                if hasattr(self, "status_lbl"):
                    self.status_lbl.config(text="📋 Текст вставлен из буфера обмена")
        except Exception:
            pass

    def _copy_from_patch_box(self):
        txt = self.patch_txt.get("1.0", tk.END).strip()
        if not txt:
            return
        safe_txt, masked = self.dlp.sanitize(txt)
        self.root.clipboard_clear()
        self.root.clipboard_append(safe_txt)
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text=f"🛡️ Скопировано в буфер с DLP-проверкой ({len(safe_txt)} симв., скрыто: {masked})")

    def _force_extract_slices(self):
        import json
        raw = self.patch_txt.get("1.0", tk.END).strip()
        if not raw:
            self._paste_into_patch_box()
            raw = self.patch_txt.get("1.0", tk.END).strip()
        if "```" in raw:
            parts = [p for p in raw.split("```") if "{" in p]
            if parts:
                cand = parts[0].strip()
                raw = cand[4:].strip() if cand.lower().startswith("json") else cand
        try:
            parsed = json.loads(raw)
        except Exception as exc:
            self.show_ai_patch_error(f"Не удалось разобрать запрос срезов: {exc}", raw, target_box=self.patch_txt)
            return
        res = self._fulfill_slices_json(parsed if isinstance(parsed, dict) else {"need_ast": True})
        self.patch_txt.delete("1.0", tk.END)
        self.patch_txt.insert("1.0", res)
        messagebox.showinfo("Срезы собраны (DLP)", "Запрошенные AST и срезы кода очищены DLP и скопированы в буфер обмена!", parent=self.root)

    def _attach_tooltip(self, widget, text: str):
        widget._bunker_tip_text = text

    def _install_all_tooltips(self):
        self._setup_global_tooltips()

    def _setup_global_tooltips(self):
        if getattr(self, "_tooltips_installed", False):
            return
        self._tooltips_installed = True
        from ui_core.tooltips import install_global_tooltips
        install_global_tooltips(self.root)

    def _build_menubar(self):
        mb = tk.Menu(self.root)
        m_file = tk.Menu(mb, tearoff=0)
        m_file.add_command(label=tr("menu.file.open_project", "📂 Открыть папку проекта..."), command=self._choose_project)
        m_file.add_command(label=tr("menu.file.save", "💾 Сохранить текущий файл (Ctrl+S)"), command=self._save_editor_file)
        m_file.add_command(label=tr("menu.file.tasks", "🐞 Журнал задач (debug_log.txt)"), command=self._open_tasks_file)
        m_file.add_command(label=tr("menu.file.settings", "⚙️ Настройки"), command=self._open_settings_dialog)
        m_file.add_command(label=tr("menu.file.plugins", "🧩 Менеджер плагинов"), command=self._open_plugins_manager)
        m_file.add_separator()
        m_file.add_command(label=tr("menu.file.exit", "🚪 Выход"), command=self.root.destroy)
        mb.add_cascade(label=tr("menu.file", "Файл"), menu=m_file)

        m_exp = tk.Menu(mb, tearoff=0)
        m_exp.add_command(label=tr("menu.export.zip", "📦 Экспорт программы и плагинов в чистый .ZIP (+ SHA256)"), command=self._quick_export_clean_zip)
        m_exp.add_command(label=tr("menu.export.bundle", "🧩 Конструктор выборочной сборки плагинов..."), command=lambda: self._open_plugin_tab("Экспорт", "ext_bundle_builder"))
        mb.add_cascade(label=tr("menu.export", "Экспорт"), menu=m_exp)

        m_git = tk.Menu(mb, tearoff=0)
        m_git.add_command(label=tr("menu.git.open", "🌿 Открыть панель Git-Lite"), command=lambda: self._open_plugin_tab("Git", "ext_git_lite"))
        m_git.add_command(label=tr("menu.git.history", "📜 История резервных копий и откатов"), command=self._open_backup_history)
        m_git.add_command(label=tr("menu.git.rollback", "↩ Откатить последний патч"), command=self._rollback_patch)
        mb.add_cascade(label=tr("menu.git", "Git"), menu=m_git)

        m_set = tk.Menu(mb, tearoff=0)
        m_set.add_command(label=tr("menu.settings.open", "⚙️ Открыть настройки..."), command=self._open_settings_dialog)
        m_set.add_separator()
        m_set.add_command(label=tr("menu.settings.language", "🌐 Язык интерфейса..."), command=self._open_settings_dialog)
        mb.add_cascade(label=tr("menu.settings", "Настройки"), menu=m_set)

        m_help = tk.Menu(mb, tearoff=0)
        m_help.add_command(label=tr("menu.help.audit", "🩺 Запустить AST-аудит проекта"), command=self._open_audit_tab)
        m_help.add_command(label=tr("menu.help.tests", "🧪 Запустить автотесты проекта"), command=self._run_unit_tests)
        m_help.add_command(label=tr("menu.help.graph", "🕸️ Граф связей модулей"), command=lambda: self._open_plugin_tab("Граф", "ext_dep_graph"))
        m_help.add_separator()
        m_help.add_command(label=tr("menu.help.security_doc", "🔐 Функции защиты (04_SECURITY_FEATURES.md)"), command=lambda: self.open_rel_in_editor("docs/explanation/04_SECURITY_FEATURES.md"))
        m_help.add_command(label=tr("menu.help.arch_doc", "📐 Архитектура микроядра (02_ARCHITECTURE.md)"), command=lambda: self.open_rel_in_editor("docs/explanation/02_ARCHITECTURE.md"))
        m_help.add_command(label=tr("menu.help.license", "📜 Лицензия (LICENSE — MIT)"), command=lambda: self.open_rel_in_editor("LICENSE"))
        mb.add_cascade(label=tr("menu.help", "Справка"), menu=m_help)
        self.root.config(menu=mb)


    def _quick_export_clean_zip(self):
        import datetime, hashlib, zipfile
        from tkinter import filedialog
        root = Path(self.project_path)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_str = filedialog.asksaveasfilename(parent=self.root, title="Экспорт чистого .ZIP (без секретов)", initialdir=str(root.parent), initialfile=f"{root.name}_clean_{ts}.zip", defaultextension=".zip", filetypes=[("ZIP", "*.zip")])
        if not out_str:
            return
        skip = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv"}
        sums, cnt = [], 0
        with zipfile.ZipFile(out_str, "w", zipfile.ZIP_DEFLATED) as zf:
            for fp in sorted(root.rglob("*")):
                if not fp.is_file() or fp.name == "debug_log.txt" or fp.name.endswith(("_clean_bundle.json", "_bundle.json")):
                    continue
                parts = fp.relative_to(root).parts
                if any(p in skip or p.startswith(".") for p in parts) or fp.suffix.lower() in {".pyc", ".bak"}:
                    continue
                rel = fp.relative_to(root).as_posix()
                data = fp.read_bytes()
                sums.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")
                zf.writestr(f"{root.name}/{rel}", data)
                cnt += 1
            zf.writestr(f"{root.name}/SHA256SUMS.txt", "\n".join(sums) + "\n")
        messagebox.showinfo("Чистый ZIP готов", f"Упаковано файлов: {cnt} (+ SHA256SUMS.txt)\n{out_str}", parent=self.root)

    def _quick_export_dlp_json(self):
        self._open_export_dialog()

    def _open_export_dialog(self):
        from ui_core.export_dialog import ProjectExportDialog
        ProjectExportDialog(self.root, project_dir=self.project_path, dlp=self.dlp, on_log=lambda m: self.status_lbl.config(text=m))

    def _open_patch_studio(self, initial_text: str = "", auto_preview: bool = False):
        import importlib
        self._reload_core_runtime()
        import ui_core.patch_studio as _ps
        importlib.reload(_ps)
        clip_txt = ""
        if not initial_text:
            try:
                c = self.root.clipboard_get().strip()
                if c and ("{" in c or "actions" in c or "need_slices" in c):
                    clip_txt = c
            except Exception:
                pass
        chosen = (initial_text or clip_txt or (self.patch_txt.get("1.0", tk.END).strip() if hasattr(self, "patch_txt") else "")).strip()
        if chosen and hasattr(self, "patch_txt"):
            self.patch_txt.delete("1.0", tk.END)
            self.patch_txt.insert("1.0", chosen)
        cur_dlg = getattr(self, "_active_patch_dlg", None)
        if cur_dlg is not None:
            try:
                if cur_dlg.win.winfo_exists():
                    cur_dlg.set_text(chosen, auto_preview=auto_preview)
                    return
            except Exception:
                pass
        self._active_patch_dlg = _ps.PatchStudioDialog(self.root, patcher=self.patcher, dlp=self.dlp, initial_text=chosen, on_applied=lambda m: self._on_patch_done(True, m), auto_preview=auto_preview)

    def _export_project_json(self):
        self._open_export_dialog()

    def _paste_json_btn(self):
        self._open_patch_studio()

    def register_ai_button(self, btn, active_bg: str = ""):
        self._ai_guarded_buttons.append((btn, active_bg))
        self._apply_ai_button_state(btn, active_bg)

    def _apply_ai_button_state(self, btn, active_bg: str = ""):
        try:
            if self._ai_unlocked:
                btn.config(state=tk.NORMAL)
                if active_bg:
                    btn.config(bg=active_bg, fg="#fff")
            else:
                btn.config(state=tk.DISABLED)
                if active_bg:
                    btn.config(bg="#94a3b8", fg="#f1f5f9")
        except Exception:
            pass

    def _toggle_ai_access_lock(self):
        import base64, hashlib, hmac, os
        from tkinter import simpledialog
        from core.dpapi_store import read_protected_json, write_protected_json
        lock_file = Path(self.project_path) / ".codegen_studio" / "ai_lock.json"
        if self._ai_unlocked:
            self._ai_unlocked = False
            self._ai_lock_btn.config(text="🔒 ИИ: выкл", bg="#94a3b8")
            for b, bg in self._ai_guarded_buttons:
                self._apply_ai_button_state(b, bg)
            self.registry.bus.emit("ai_access_changed", False)
            self.status_lbl.config(text="🔒 Вызов ИИ и API заблокирован.")
            return
        saved = read_protected_json(lock_file, {})
        salt_b64, dk_b64 = saved.get("salt"), saved.get("dk")
        if not (salt_b64 and dk_b64):
            new_pwd = simpledialog.askstring("Установка пароля ИИ/API", "Задайте новый пароль для доступа к ИИ/API (мин. 6 символов):", show="*", parent=self.root)
            if not new_pwd or len(new_pwd) < 6:
                messagebox.showwarning("Слабый пароль", "Пароль должен быть не короче 6 символов.", parent=self.root)
                return
            salt = os.urandom(16)
            dk = hashlib.pbkdf2_hmac("sha256", new_pwd.encode("utf-8"), salt, 150_000)
            lock_file.parent.mkdir(parents=True, exist_ok=True)
            write_protected_json(lock_file, {"salt": base64.b64encode(salt).decode("ascii"), "dk": base64.b64encode(dk).decode("ascii")})
        else:
            pwd = simpledialog.askstring("Активация ИИ и API", "Введите пароль для разблокировки кнопок ИИ и API:", show="*", parent=self.root)
            if not pwd:
                return
            actual_dk = hashlib.pbkdf2_hmac("sha256", pwd.encode("utf-8"), base64.b64decode(salt_b64), 150_000)
            if not hmac.compare_digest(actual_dk, base64.b64decode(dk_b64)):
                messagebox.showerror("Доступ запрещён", "Неверный пароль.", parent=self.root)
                return
        self._ai_unlocked = True
        self._ai_lock_btn.config(text="🔓 ИИ/API: активен", bg="#16a34a")
        for b, bg in self._ai_guarded_buttons:
            self._apply_ai_button_state(b, bg)
        self.registry.bus.emit("ai_access_changed", True)
        self.status_lbl.config(text="🔓 Режим ИИ и API разблокирован по паролю.")
    def change_dlp_password(self, parent=None) -> bool:
        import base64, hashlib, os
        from tkinter import simpledialog
        from core.dpapi_store import write_protected_json
        win = parent or self.root
        if not self.verify_dlp_password(win, "Смена мастер-пароля DLP"):
            return False
        p1 = simpledialog.askstring("Новый пароль DLP", "Введите новый мастер-пароль (минимум 6 символов):", show="*", parent=win)
        if not p1:
            return False
        if len(p1) < 6:
            messagebox.showwarning("Слабый пароль", "Новый пароль должен быть не короче 6 символов.", parent=win)
            return False
        p2 = simpledialog.askstring("Подтверждение пароля", "Повторите новый мастер-пароль:", show="*", parent=win)
        if p1 != p2:
            messagebox.showerror("Ошибка", "Пароли не совпадают! Пароль не изменён.", parent=win)
            return False
        salt = os.urandom(16)
        dk = hashlib.pbkdf2_hmac("sha256", p1.encode("utf-8"), salt, 150_000)
        lock_file = Path(self.project_path) / ".codegen_studio" / "ai_lock.json"
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        write_protected_json(lock_file, {"salt": base64.b64encode(salt).decode("ascii"), "dk": base64.b64encode(dk).decode("ascii")})
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text="🔑 Мастер-пароль DLP успешно изменён (DPAPI)")
        messagebox.showinfo("Пароль изменён", "Новый мастер-пароль DLP и защиты ИИ успешно сохранён!", parent=win)
        return True


def main():
    from ui_core.bunker_window import BunkerApp
    _root = tk.Tk()
    BunkerApp(_root)
    _root.mainloop()


if __name__ == "__main__":
    main()
