# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk
from core.i18n import language

BUTTON_HINTS = {
    "📂 Проект": "Выбрать папку целевого проекта",
    "▾": "Быстро переключиться между последними 5 проектами",
    "📚 Промпт": "Открыть библиотеку системных промптов и шаблонов",
    "📋 Вставить JSON": "Вставить JSON-патч или запрос need_slices из буфера обмена",
    "↩ Откат": "Отменить последний применённый патч и восстановить файлы",
    "📦 Экспорт": "Собрать переносимый .ZIP дистрибутив проекта",
    "📖 Docs": "Сгенерировать Markdown-документацию по AST-дереву проекта",
    "🐞 Задачи": "Открыть журнал задач и отладки (debug_log.txt)",
    "🛡️ Карантин": "Открыть песочницу DLP для безопасной очистки логов",
    "🌿 Git": "Локальный контроль версий без установки Git",
    "⚙️ Настройки": "Настройки резервных копий (.bak) и папки дампов",
    "🧩 Плагины": "Включение и отключение расширений Бункера",
    "📜 История": "Просмотр истории резервных копий и откатов",
    "🔄": "Обновить дерево файлов проекта",
    "📎 Файл в контекст (DLP)": "Скопировать выбранный файл с авто-маскированием секретов DLP",
    "📝 Редактор": "Перейти во встроенный редактор кода с подсветкой синтаксиса",
    "📦 JSON-Патчи": "Окно применения JSON-патчей и обработки запросов срезов",
    "🛡️ DLP-Бункер": "Ручное маскирование и демаскирование текста/секретов",
    "🩺 AST-аудит": "Проверить весь проект на синтаксис, утечки DLP и изоляцию ядра",
    "◀": "Предыдущий раздел",
    "▶": "Следующий раздел",
    "↩ Назад": "Вернуться в предыдущую открытую вкладку",
    "💾 Сохранить": "Сохранить файл на диск (Ctrl+S) с авто-бэкапом .bak",
    "↩ Сброс": "Перезагрузить файл с диска без сохранения правок",
    "↷": "Повторить отменённое действие (Ctrl+Y)",
    "↶": "Отменить последнее изменение в редакторе (Ctrl+Z)",
    "🔒 В DLP": "Отправить код файла в DLP-шлюз для очистки секретов",
    "🕸️ На граф": "Открыть интерактивный граф зависимостей модулей",
    "📋 Вставить": "Вставить текст из буфера обмена",
    "📄 Копировать": "Скопировать содержимое окна с DLP-проверкой в буфер",
    "✂️ Срезы (DLP)": "Собрать запрошенные AST/срезы кода с DLP-очисткой в буфер",
    "🔍 Dry-Run": "Предварительная проверка патча (Diff) без изменения файлов на диске",
    "🧹 Очистить": "Очистить текстовое поле",
    "⚡ Применить / Обработать": "Выполнить JSON-патч или собрать запрошенные срезы кода",
    "👁️ Скрытые": "Показать или скрыть служебные файлы (подсвечиваются розовым)"
}

BUTTON_HINTS_EN = {
    "📂 Проект": "Choose target project folder",
    "▾": "Quickly switch between last 5 projects",
    "📋 Вставить JSON": "Paste JSON patch or need_slices request from clipboard",
    "↩ Откат": "Revert last applied patch and restore files",
    "📦 Экспорт": "Build portable .ZIP project distribution",
    "🐞 Задачи": "Open task and debug log (debug_log.txt)",
    "⚙️ Настройки": "Backup (.bak) and dumps folder settings",
    "🧩 Плагины": "Enable or disable Bunker extensions",
    "📜 История": "Browse backup and rollback history",
    "📚 Промпт": "Open library of system prompts and templates",
    "📖 Docs": "Generate Markdown docs from project AST tree",
    "🛡️ Карантин": "Open DLP sandbox for safe log sanitization",
    "🌿 Git": "Local version control without Git installed",
    "🔄": "Refresh project file tree",
    "📎 Файл в контекст (DLP)": "Copy selected file with automatic DLP secret masking",
    "📝 Редактор": "Switch to built-in code editor with syntax highlighting",
    "📦 JSON-Патчи": "JSON patch apply window and slice request handler",
    "🛡️ DLP-Бункер": "Manual masking and unmasking of text/secrets",
    "🩺 AST-аудит": "Check whole project for syntax, DLP leaks and core isolation",
    "◀": "Previous section",
    "▶": "Next section",
    "↩ Назад": "Return to previous tab",
    "💾 Сохранить": "Save file to disk (Ctrl+S) with .bak auto-backup",
    "↩ Сброс": "Reload file from disk without saving edits",
    "↷": "Redo undone action (Ctrl+Y)",
    "↶": "Undo last edit in editor (Ctrl+Z)",
    "🔒 В DLP": "Send file code to DLP gateway for secret sanitization",
    "🕸️ На граф": "Open interactive module dependency graph",
    "📋 Вставить": "Paste text from clipboard",
    "📄 Копировать": "Copy window content to clipboard with DLP check",
    "✂️ Срезы (DLP)": "Collect requested AST/code slices with DLP cleaning to clipboard",
    "🔍 Dry-Run": "Preview patch (Diff) without modifying files on disk",
    "🧹 Очистить": "Clear text field",
    "⚡ Применить / Обработать": "Execute JSON patch or collect requested code slices",
    "👁️ Скрытые": "Show or hide service files (highlighted in pink)"
}


def _get_hints():
    if language() == "en":
        return BUTTON_HINTS_EN
    return BUTTON_HINTS


def install_global_tooltips(root) -> None:
    st = {"tw": None, "aid": None}

    def _hide(_e=None):
        if st["aid"]:
            try:
                root.after_cancel(st["aid"])
            except Exception:
                pass
            st["aid"] = None
        if st["tw"]:
            try:
                st["tw"].destroy()
            except Exception:
                pass
            st["tw"] = None

    def _on_enter(e):
        w = e.widget
        if not isinstance(w, (tk.Button, ttk.Button, ttk.Checkbutton)):
            return
        _hide()
        try:
            lbl = str(w.cget("text")).strip()
        except Exception:
            return
        tip = getattr(w, "_bunker_tip_text", None) or _get_hints().get(lbl) or BUTTON_HINTS.get(lbl)
        if not tip:
            return

        def _show():
            if st["tw"] or not w.winfo_exists():
                return
            tw = tk.Toplevel(root)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)
            tw.wm_geometry(f"+{w.winfo_rootx() + 8}+{w.winfo_rooty() + w.winfo_height() + 4}")
            tk.Label(tw, text=tip, bg="#fef08a", fg="#0f172a", relief=tk.SOLID, borderwidth=1, font=("Segoe UI", 9), padx=7, pady=3).pack()
            st["tw"] = tw

        st["aid"] = root.after(250, _show)

    root.bind_all("<Enter>", _on_enter, add="+")
    root.bind_all("<Leave>", _hide, add="+")
    root.bind_all("<ButtonPress>", _hide, add="+")
