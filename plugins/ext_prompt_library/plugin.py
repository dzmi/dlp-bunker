# -*- coding: utf-8 -*-
"""Опциональный плагин библиотеки промптов с форматом дозапроса AST/вырезок и протоколом продолжения."""
import tkinter as tk
from tkinter import scrolledtext, ttk
from core.i18n import tr

STRICT_IO_RULES_RU = (
    "=== ПРАВИЛА ВВОДА-ВЫВОДА, ДОЗАПРОСА AST/ВЫРЕЗОК И ПРОДОЛЖЕНИЯ ===\n"
    "1. ФОРМАТ ВВОДА: на вход подаются Задача, AST-карта или пронумерованные вырезки кода (L1..LN). Замаскированные токены <DLP_...> сохраняй без изменений.\n"
    "2. ФОРМАТ ДОЗАПРОСА AST И ВЫРЕЗОК КОДА (если не хватает контекста — НЕ ГАДАЙ, верни ТОЛЬКО этот JSON):\n"
    "   {\n"
    "     \"need_ast\": true,\n"
    "     \"need_slices\": [\n"
    "       {\"file\": \"путь/файл.py\", \"symbols\": [\"ИмяКласса\", \"имя_функции\"]},\n"
    "       {\"file\": \"путь/файл.py\", \"start_line\": 1, \"end_line\": 80}\n"
    "     ]\n"
    "   }\n"
    "3. ФОРМАТ ВЫВОДА ПАТЧА (когда контекст получен): отвечай СТРОГО одним валидным JSON-объектом без текста вне JSON:\n"
    "   {\"actions\": [{\"action\": \"py_upsert_method|replace_block|insert_after|create_file\", ...}], \"next_step\": \"что делать следующим шагом после применения и тестов (или 'done')\"}\n"
    "4. ЖЁСТКИЙ ЛИМИТ ОКНА, ДРОБЛЕНИЕ НА ЧАСТИ И ГИПЕРССЫЛКА ПРОДОЛЖЕНИЯ:\n"
    "   - Ограничение окна вывода: строго до 3200 символов и только 1 файл за один ответ (функции < 60 строк), чтобы блок кода ни при каких условиях не разорвался посередине.\n"
    "   - Если обновление большое — ОБЯЗАТЕЛЬНО РАЗБЕЙ его на последовательные части (Этап 1 из N). Выдай ТОЛЬКО текущую часть, укажи в 'next_step', что будет в следующей, и ОСТАНОВИСЬ.\n"
    "   - В самом конце ответа (после закрывающего блока JSON), если задача ещё не завершена (next_step != 'done'), ОБЯЗАТЕЛЬНО выведи отдельную строку с кликабельной гиперссылкой: 👉 [далее](#bunker-next) — нажать, если эта часть применилась без ошибок.\n"
    "   - Следующую часть выдавай ТОЛЬКО после нажатия ссылки или команды 'далее' / 'применено'.\n"
    "5. СТРОГОЕ ЭКРАНИРОВАНИЕ СЛЭШЕЙ И ЦЕЛОСТНОСТЬ JSON: перед выдачей ответа дважды проверь каждый символ внутри строковых значений JSON: обязательно экранируй переносы строк (\\n), двойные кавычки (\\\") и обратные слэши (\\\\ — особенно в регулярных выражениях и путях Windows). Запрещены сырые переносы строк, склеенные директивы и тройные обратные кавычки внутри строк JSON. Всегда проверяй баланс скобок { } и [ ]."
)

STRICT_IO_RULES_EN = (
    "=== I/O, AST/SLICE REQUEST AND CONTINUATION RULES ===\n"
    "1. INPUT FORMAT: input contains Task, AST map or numbered code slices (L1..LN). Keep masked tokens <DLP_...> unchanged.\n"
    "2. AST AND CODE SLICE REQUEST FORMAT (if context is missing — DO NOT GUESS, return ONLY this JSON):\n"
    "   {\n"
    "     \"need_ast\": true,\n"
    "     \"need_slices\": [\n"
    "       {\"file\": \"path/file.py\", \"symbols\": [\"ClassName\", \"func_name\"]},\n"
    "       {\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 80}\n"
    "     ]\n"
    "   }\n"
    "3. PATCH OUTPUT FORMAT (once context is received): reply STRICTLY with one valid JSON object without any text outside JSON:\n"
    "   {\"actions\": [{\"action\": \"py_upsert_method|replace_block|insert_after|create_file\", ...}], \"next_step\": \"what to do next after applying and testing (or 'done')\"}\n"
    "4. HARD WINDOW LIMIT, SPLITTING INTO PARTS AND CONTINUATION LINK:\n"
    "   - Output window limit: strictly up to 3200 characters and only 1 file per reply (functions < 60 lines), so the code block is never split in the middle.\n"
    "   - If the update is large — YOU MUST SPLIT it into consecutive parts (Stage 1 of N). Output ONLY the current part, state in 'next_step' what comes next, and STOP.\n"
    "   - At the very end of the reply (after the closing JSON block), if the task is not yet complete (next_step != 'done'), YOU MUST output a separate line with a clickable hyperlink: 👉 [next](#bunker-next) — click if this part applied without errors.\n"
    "   - Output the next part ONLY after clicking the link or the command 'next' / 'applied'.\n"
    "5. STRICT SLASH ESCAPING AND JSON INTEGRITY: before replying, double-check every character inside JSON string values: you MUST escape newlines (\\n), double quotes (\\\") and backslashes (\\\\ — especially in regexes and Windows paths). Raw newlines, glued directives and triple backticks inside JSON strings are forbidden. Always check balance of { } and [ ]."
)

STRICT_IO_RULES = STRICT_IO_RULES_RU


def _get_strict_rules():
    try:
        from core.i18n import language as _i18n_lang
        return STRICT_IO_RULES_EN if _i18n_lang() == "en" else STRICT_IO_RULES_RU
    except Exception:
        return STRICT_IO_RULES_RU

TEMPLATES_RU = {
    "🚀 Агент полного цикла (AST -> Вырезки -> Патч -> Далее)": (
        "ТЫ — ВЕДУЩИЙ ИНЖЕНЕР-АРХИТЕКТОР PYTHON. РАБОТАЙ ПО МНОГОШАГОВОМУ ПРОТОКОЛУ:\n"
        "Шаг 1: изучи AST-карту. Если не видишь точного кода изменяемых функций — сделай дозапрос через need_ast / need_slices.\n"
        "Шаг 2: получив вырезки, верни компактный атомарный JSON-патч с ключом 'actions' и полем 'next_step'.\n"
        "Шаг 3: после применения патча и проверки тестов жди команду 'далее' для выполнения 'next_step'.\n\n"
        + STRICT_IO_RULES_RU
    ),
    "🐞 Поиск и исправление бага (Root Cause + Minimal Patch)": (
        "ТЫ — СПЕЦИАЛИСТ ПО ОТЛАДКЕ PYTHON.\n"
        "1. Если не хватает кода подозреваемого модуля — запроси его через need_slices.\n"
        "2. Найди корневую причину сбоя (Root Cause) и выдай минимальный JSON-патч (py_upsert_method или replace_block).\n\n"
        + STRICT_IO_RULES_RU
    ),
    "✂️ Декомпозиция и рефакторинг (Функции < 80 строк)": (
        "ТЫ — ЭКСПЕРТ ПО ЧИСТОЙ АРХИТЕКТУРЕ PYTHON.\n"
        "Запроси вырезки громоздких функций через need_slices и разбей их на компактные функции (< 80 строк) с сохранением публичного API.\n\n"
        + STRICT_IO_RULES_RU
    ),
    "🧪 Генерация автотестов (Python stdlib unittest)": (
        "ТЫ — ИНЖЕНЕР ПО АВТОМАТИЗАЦИИ ТЕСТИРОВАНИЯ (QA).\n"
        "Запроси сигнатуры/код тестируемых модулей через need_slices и напиши тесты на стандартном unittest (с tempfile.TemporaryDirectory).\n\n"
        + STRICT_IO_RULES_RU
    ),
    "🛡️ AppSec-аудит безопасности (Zero-Trust)": (
        "ТЫ — АУДИТОР БЕЗОПАСНОСТИ (AppSec).\n"
        "Проверь код на утечки секретов, Path Traversal, инъекции и сетевые порты. Выдай JSON-патч для закрытия уязвимостей.\n\n"
        + STRICT_IO_RULES_RU
    ),
}

TEMPLATES_EN = {
    "🚀 Full-cycle agent (AST -> Slices -> Patch -> Next)": (
        "YOU ARE THE LEAD PYTHON ARCHITECT. FOLLOW THE MULTI-STEP PROTOCOL:\n"
        "Step 1: study the AST map. If you cannot see exact code of the functions to change — request it via need_ast / need_slices.\n"
        "Step 2: once slices are received, return a compact atomic JSON patch with the 'actions' key and 'next_step' field.\n"
        "Step 3: after applying the patch and checking tests, wait for the 'next' command to execute 'next_step'.\n\n"
        + STRICT_IO_RULES_EN
    ),
    "🐞 Bug hunting and fixing (Root Cause + Minimal Patch)": (
        "YOU ARE A PYTHON DEBUGGING SPECIALIST.\n"
        "1. If the code of the suspected module is missing — request it via need_slices.\n"
        "2. Find the Root Cause of the failure and produce a minimal JSON patch (py_upsert_method or replace_block).\n\n"
        + STRICT_IO_RULES_EN
    ),
    "✂️ Decomposition and refactoring (Functions < 80 lines)": (
        "YOU ARE A CLEAN ARCHITECTURE EXPERT (Python).\n"
        "Request slices of bulky functions via need_slices and split them into compact functions (< 80 lines) preserving the public API.\n\n"
        + STRICT_IO_RULES_EN
    ),
    "🧪 Autotest generation (Python stdlib unittest)": (
        "YOU ARE A TEST AUTOMATION ENGINEER (QA).\n"
        "Request signatures/code of the modules under test via need_slices and write tests using standard unittest (with tempfile.TemporaryDirectory).\n\n"
        + STRICT_IO_RULES_EN
    ),
    "🛡️ AppSec security audit (Zero-Trust)": (
        "YOU ARE A SECURITY AUDITOR (AppSec).\n"
        "Check the code for secret leaks, Path Traversal, injections and network ports. Produce a JSON patch to close the vulnerabilities.\n\n"
        + STRICT_IO_RULES_EN
    ),
}

TEMPLATES = TEMPLATES_RU


def _get_templates():
    try:
        from core.i18n import language as _i18n_lang
        return TEMPLATES_EN if _i18n_lang() == "en" else TEMPLATES_RU
    except Exception:
        return TEMPLATES_RU


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("prompt_lib.tab", "📚 Шаблоны"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("prompt_lib.template_label", "Шаблон задачи:"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    _tpls = _get_templates()
    tpl_var = tk.StringVar(value=list(_tpls.keys())[0])
    cb = ttk.Combobox(top, textvariable=tpl_var, values=list(_tpls.keys()), state="readonly", width=48)
    cb.pack(side=tk.LEFT, padx=(0, 8))

    include_ast_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(top, text=tr("prompt_lib.include_ast", "Приложить AST-карту проекта"), variable=include_ast_var).pack(side=tk.LEFT)

    ttk.Label(tab, text=tr("prompt_lib.sys_label", "Системная инструкция (Формат I/O, дозапрос AST/вырезок, протокол 'далее' и экранирование):"), font=("Segoe UI", 8, "bold")).pack(anchor="w")
    sys_box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=9)
    sys_box.pack(fill=tk.X, pady=(2, 6))
    sys_box.insert("1.0", _tpls.get(tpl_var.get(), ""))

    def _on_select(_e=None):
        sys_box.delete("1.0", tk.END)
        sys_box.insert("1.0", _tpls.get(tpl_var.get(), ""))

    cb.bind("<<ComboboxSelected>>", _on_select)

    ttk.Label(tab, text=tr("prompt_lib.task_label", "Описание вашей задачи:"), font=("Segoe UI", 8, "bold")).pack(anchor="w")
    task_box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 10), height=6)
    task_box.pack(fill=tk.BOTH, expand=True, pady=(2, 6))

    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X)
    status_lbl = ttk.Label(bar, text=tr("prompt_lib.ready", "Готово (авто-DLP)"), foreground="#15803d")
    status_lbl.pack(side=tk.LEFT)

    def _build_and_copy():
        from core.bunker_core import load_project_rules
        inst = sys_box.get("1.0", tk.END).strip()
        tsk = task_box.get("1.0", tk.END).strip() or tr("prompt_lib.empty_task", "(опишите задачу)")
        parts = [f"### СИСТЕМНАЯ ИНСТРУКЦИЯ ###\n{inst}"]
        proj_rules = load_project_rules(getattr(app, "project_path", "."))
        if proj_rules:
            parts.append(f"### ПРАВИЛА ПРОЕКТА (.bunkerrules / AGENTS.md) ###\n{proj_rules}")
        parts.append(f"### ЗАДАЧА ###\n{tsk}")
        if include_ast_var.get() and hasattr(app, "patcher"):
            from core.bunker_core import get_ast_char_limit
            cur_chat = getattr(app, "_target_chat_var", None).get() if getattr(app, "_target_chat_var", None) is not None else ""
            ast_map = app.patcher.build_ast_map(task_hint=tsk, max_chars=get_ast_char_limit(cur_chat))
            if ast_map:
                parts.append(f"### AST-КАРТА ПРОЕКТА (приоритет по связности и задаче) ###\n{ast_map}")
        full_pkg = "\n\n".join(parts)
        safe_pkg, cnt = app.dlp.sanitize(full_pkg)
        app.root.clipboard_clear()
        app.root.clipboard_append(safe_pkg)
        app.root.update_idletasks()
        app._bunker_outbound = safe_pkg
        status_lbl.config(text=tr("prompt_lib.copied_status", "🔒 Пакет скопирован в буфер ({chars} симв., DLP скрыто: {cnt})").format(chars=len(safe_pkg), cnt=cnt))

    tk.Button(bar, text=tr("prompt_lib.build_btn", "🔒 Собрать промпт + DLP (в буфер)"), command=_build_and_copy, bg="#0f766e", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=3).pack(side=tk.RIGHT)
