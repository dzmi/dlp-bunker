# -*- coding: utf-8 -*-
# Многопоточный API-оркестратор ролей с изолированными сессиями и автообработкой need_slices (stdlib).
import json
import threading
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

from core.bunker_core import extract_clean_json
from core.dpapi_store import read_protected_json, write_protected_json
from core.i18n import tr

API_PRESETS = {
    "AIAI.BY (Единый шлюз)": ("https://api.aiai." + "by/v1", "claude-sonnet-5.5"),
    "OpenRouter (:free)": ("https://openrouter." + "ai/api/v1", "qwen/qwen-2.5-coder-32b-instruct:free"),
    "Groq Cloud": ("https://groq." + "com/openai/v1", "llama-3.3-70b-versatile"),
    "LM Studio (Local)": ("http://" + "localhost:1234/v1", "qwen2.5-coder-32b-instruct"),
    "Ollama (Local)": ("http://" + "localhost:11434/v1", "qwen2.5-coder:32b"),
}

SWARM_PROTO = (
    "Ты работаешь через автоматический шлюз DLP-Бункера.\n"
    "1. Если не хватает кода — верни ТОЛЬКО JSON: {\"need_ast\": true, \"need_slices\": [{\"file\": \"path/file.py\", \"start_line\": 1, \"end_line\": 140}]} (или \"symbols\": [\"Class\", \"fn\"]). Система сама пришлёт код следующим сообщением.\n"
    "2. Все маркеры <DLP_...> сохраняй без изменений.\n"
)

ROLES_SPEC = [
    ("coder", "💻 Кодер", "AIAI.BY (Единый шлюз)", "claude-sonnet-5.5", True,
     "ТЫ — ВЕДУЩИЙ РАЗРАБОТЧИК PYTHON. Реализуй задачу в рабочих модулях (не трогай tests/). Когда контекста достаточно — верни ТОЛЬКО валидный JSON-патч {\"actions\": [...], \"next_step\": \"done\"}.\n" + SWARM_PROTO),
    ("qa", "🧪 QA-инженер", "OpenRouter (:free)", "qwen/qwen-2.5-coder-32b-instruct:free", True,
     "ТЫ — ИНЖЕНЕР АВТОТЕСТОВ PYTHON (stdlib unittest). Параллельно с разработчиком напиши тесты в tests/test_*.py с tempfile.TemporaryDirectory. Верни ТОЛЬКО валидный JSON-патч {\"actions\": [...], \"next_step\": \"done\"}.\n" + SWARM_PROTO),
    ("reviewer", "🛡️ Ревьюер", "AIAI.BY (Единый шлюз)", "deepseek-r1", True,
     "ТЫ — АУДИТОР КОДА И БЕЗОПАСНОСТИ. Проверь архитектуру, граничные случаи, утечки секретов и гонки потоков. Код не меняй — выдай краткий структурированный отчёт с рисками и рекомендациями.\n" + SWARM_PROTO),
    ("docs", "📝 Техпис", "Groq Cloud", "llama-3.3-70b-versatile", False,
     "ТЫ — ТЕХНИЧЕСКИЙ ПИСАТЕЛЬ. Подготовь краткое обновление документации / README.md по задаче. Если правишь файл — верни JSON-патч, иначе краткий Markdown.\n" + SWARM_PROTO),
]


def _call_openai_chat(url: str, key: str, model: str, messages: list, timeout: int = 90) -> str:
    ep = url.strip().rstrip("/") + "/chat/completions"
    payload = json.dumps({"model": model.strip(), "messages": messages, "temperature": 0.15}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ep,
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key.strip() or 'none'}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return str(data["choices"][0]["message"]["content"] or "")


def _is_context_request(raw_reply: str):
    clean = extract_clean_json(raw_reply)
    if not clean:
        return None
    try:
        parsed = json.loads(clean)
    except Exception:
        return None
    if isinstance(parsed, dict) and any(k in parsed for k in ("need_slices", "need_ast", "need_context")) and "actions" not in parsed:
        return parsed
    return None

def _build_role_tab(app, roles_nb, r_spec, r_saved):
    r_id, r_title, def_preset, def_model, def_en, sys_prompt = r_spec
    rtab = ttk.Frame(roles_nb, padding=6)
    roles_nb.add(rtab, text=r_title)
    bar1 = ttk.Frame(rtab)
    bar1.pack(fill=tk.X, pady=(0, 4))
    en_var = tk.BooleanVar(value=bool(r_saved.get("enabled", def_en)))
    ttk.Checkbutton(bar1, text=tr("api_swarm.role_enabled", "Активен"), variable=en_var).pack(side=tk.LEFT, padx=(0, 6))
    p_var = tk.StringVar(value=r_saved.get("preset", def_preset))
    p_cb = ttk.Combobox(bar1, textvariable=p_var, values=list(API_PRESETS.keys()), state="readonly", width=22)
    p_cb.pack(side=tk.LEFT, padx=(0, 6))
    def_u = API_PRESETS.get(p_var.get(), ("https://api.aiai." + "by/v1", ""))[0]
    url_var = tk.StringVar(value=r_saved.get("url", def_u))
    ttk.Label(bar1, text=tr("api_swarm.url_label", "URL:")).pack(side=tk.LEFT)
    ttk.Entry(bar1, textvariable=url_var, width=22).pack(side=tk.LEFT, padx=(3, 6))
    model_var = tk.StringVar(value=r_saved.get("model", def_model))
    ttk.Label(bar1, text=tr("api_swarm.model_label", "Модель:")).pack(side=tk.LEFT)
    ttk.Entry(bar1, textvariable=model_var, width=25).pack(side=tk.LEFT, padx=(3, 6))
    key_var = tk.StringVar(value=r_saved.get("key", ""))
    ttk.Label(bar1, text=tr("api_swarm.key_label", "Ключ:")).pack(side=tk.LEFT)
    ttk.Entry(bar1, textvariable=key_var, width=13, show="*").pack(side=tk.LEFT, padx=(3, 0))
    def _on_p(_e=None):
        u, m = API_PRESETS.get(p_var.get(), ("", ""))
        if u:
            url_var.set(u)
        if m:
            model_var.set(m)
    p_cb.bind("<<ComboboxSelected>>", _on_p)
    bar2 = ttk.Frame(rtab)
    bar2.pack(fill=tk.X, pady=(0, 4))
    st_lbl = ttk.Label(bar2, text=tr("api_swarm.waiting", "⏸ Ожидание"), foreground="#475569", font=("Segoe UI", 8, "bold"))
    st_lbl.pack(side=tk.LEFT)
    stop_ev = threading.Event()
    out_box = scrolledtext.ScrolledText(rtab, height=10, font=("Consolas", 9), wrap=tk.WORD)
    def _open_p():
        txt = out_box.get("1.0", tk.END).strip()
        if txt and hasattr(app, "_open_patch_studio"):
            app._open_patch_studio(initial_text=txt, auto_preview=True)
    ttk.Button(bar2, text=tr("api_swarm.stop_btn", "⏹ Стоп"), command=lambda: (stop_ev.set(), st_lbl.config(text=tr("api_swarm.stopping", "🛑 Стоп..."), foreground="#dc2626"))).pack(side=tk.RIGHT, padx=(4, 0))
    ttk.Button(bar2, text=tr("api_swarm.patch_to_studio", "🛡️ Патч в Студию"), command=_open_p).pack(side=tk.RIGHT)
    out_box.pack(fill=tk.BOTH, expand=True)
    return {"title": r_title, "enabled": en_var, "preset": p_var, "url": url_var, "model": model_var, "key": key_var, "status": st_lbl, "box": out_box, "stop_ev": stop_ev, "sys_prompt": sys_prompt, "thread": None}

def _run_swarm_worker(app, w: dict, global_key: str, safe_task: str, max_rounds: int):
    ev = w["stop_ev"]
    ev.clear()
    url = w["url"].get().strip()
    model = w["model"].get().strip()
    role_api_key = w["key"].get().strip() or global_key.strip()
    messages = [{"role": "system", "content": w["sys_prompt"]}, {"role": "user", "content": safe_task}]
    def _ui(text: str, status: str = "", color: str = "#1565c0"):
        def _do():
            if status:
                w["status"].config(text=status, foreground=color)
            if text:
                w["box"].insert(tk.END, text)
                w["box"].see(tk.END)
        app.root.after(0, _do)
    app.root.after(0, lambda: w["box"].delete("1.0", tk.END))
    _ui(tr("api_swarm.stream_header", "=== Поток [{title}] | Модель: {model} ===\n").format(title=w['title'], model=model), tr("api_swarm.round1", "⏳ Раунд 1: запрос..."), "#1565c0")
    try:
        for rnd in range(1, max_rounds + 1):
            if ev.is_set():
                _ui(tr("api_swarm.stopped_body", "\n🛑 Остановлено.\n"), tr("api_swarm.stopped_status", "🛑 Остановлен"), "#dc2626")
                return
            _ui("", tr("api_swarm.round_status", "⏳ Раунд {rnd}/{max}: API...").format(rnd=rnd, max=max_rounds), "#1565c0")
            raw_reply = _call_openai_chat(url, role_api_key, model, messages)
            if ev.is_set():
                _ui(tr("api_swarm.stopped_body", "\n🛑 Остановлено.\n"), tr("api_swarm.stopped_status", "🛑 Остановлен"), "#dc2626")
                return
            messages.append({"role": "assistant", "content": raw_reply})
            ctx_req = _is_context_request(raw_reply)
            if ctx_req is not None:
                _ui(tr("api_swarm.slice_request", "\n[Раунд {rnd}] Запрос срезов: {json}\n").format(rnd=rnd, json=json.dumps(ctx_req, ensure_ascii=False)), tr("api_swarm.slice_status", "✂️ Раунд {rnd}: срезы...").format(rnd=rnd), "#0369a1")
                if rnd == max_rounds:
                    _ui(tr("api_swarm.rounds_limit", "\n⚠️ Лимит раундов срезов.\n"), tr("api_swarm.rounds_limit_status", "⚠️ Лимит раундов"), "#b45309")
                    return
                ok_s, slice_txt = app.patcher.extract_slices(json.dumps(ctx_req, ensure_ascii=False))
                if not ok_s:
                    messages.append({"role": "user", "content": tr("api_swarm.slice_error_reply", "Ошибка срезов: {err}. Исправь запрос.").format(err=slice_txt)})
                    continue
                safe_slice, m_cnt = app.dlp.sanitize(slice_txt)
                _ui(tr("api_swarm.slice_passed", "[DLP] Передано {chars} симв. (скрыто: {cnt})\n").format(chars=len(safe_slice), cnt=m_cnt))
                messages.append({"role": "user", "content": tr("api_swarm.slice_context_reply", "Запрошенный контекст:\n{slice}\nВыполни задачу по протоколу.").format(slice=safe_slice)})
                continue
            restored = app.dlp.restore(raw_reply)
            _ui(f"\n{restored}\n", tr("api_swarm.done_status", "✅ Готово (раундов: {rnd})").format(rnd=rnd), "#15803d")
            return
    except Exception as exc:
        _ui(tr("api_swarm.error_body", "\n❌ Ошибка: {err}\n").format(err=exc), tr("api_swarm.error_status", "❌ Ошибка API"), "#b91c1c")

def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("api_swarm.tab", "🐝 API-Рой (Потоки)"))
    cfg_path = Path(getattr(app, "project_path", Path.cwd())) / ".codegen_studio" / "api_swarm.json"
    saved = read_protected_json(cfg_path, {})
    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("api_swarm.global_key", "Общий API-ключ:"), font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(0, 4))
    g_key = tk.StringVar(value=saved.get("global_key", ""))
    ttk.Entry(top, textvariable=g_key, width=20, show="*").pack(side=tk.LEFT, padx=(0, 10))
    inc_ast = tk.BooleanVar(value=True)
    ttk.Checkbutton(top, text=tr("api_swarm.ast_start", "AST-карта на старте"), variable=inc_ast).pack(side=tk.LEFT, padx=(0, 10))
    max_r = tk.IntVar(value=int(saved.get("max_rounds", 4)))
    ttk.Label(top, text=tr("api_swarm.rounds_label", "Раундов:")).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Spinbox(top, from_=1, to=8, textvariable=max_r, width=4).pack(side=tk.LEFT)
    st_lbl = ttk.Label(top, text=tr("api_swarm.ready", "Готов (изолированные потоки)"), foreground="#15803d", font=("Segoe UI", 8, "bold"))
    st_lbl.pack(side=tk.RIGHT)
    pw = ttk.PanedWindow(tab, orient=tk.VERTICAL)
    pw.pack(fill=tk.BOTH, expand=True)
    tf = ttk.LabelFrame(pw, text=tr("api_swarm.task_group", "🎯 Общая задача для потоков (авто-DLP)"), padding=4)
    pw.add(tf, weight=1)
    t_box = scrolledtext.ScrolledText(tf, height=4, font=("Consolas", 9), wrap=tk.WORD)
    t_box.pack(fill=tk.BOTH, expand=True)
    r_nb = ttk.Notebook(pw)
    pw.add(r_nb, weight=3)
    workers = {sp[0]: _build_role_tab(app, r_nb, sp, saved.get("roles", {}).get(sp[0], {})) for sp in ROLES_SPEC}
    def _start():
        if not getattr(app, "_ai_unlocked", False):
            messagebox.showwarning(tr("api_swarm.access_blocked_title", "Доступ заблокирован"), tr("api_swarm.access_blocked_body", "Разблокируйте ИИ/API паролем."), parent=app.root)
            return
        raw = t_box.get("1.0", tk.END).strip()
        active = [w for w in workers.values() if w["enabled"].get()]
        if not raw or not active:
            return
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        write_protected_json(cfg_path, {"global_key": g_key.get(), "max_rounds": int(max_r.get() or 4), "roles": {k: {"enabled": v["enabled"].get(), "preset": v["preset"].get(), "url": v["url"].get(), "model": v["model"].get(), "key": v["key"].get()} for k, v in workers.items()}})
        safe_t, masked = app.dlp.sanitize(raw)
        if inc_ast.get() and hasattr(app, "patcher"):
            safe_a, ma = app.dlp.sanitize(app.patcher.build_ast_map())
            masked += ma
            safe_t = tr("api_swarm.task_header", "### ЗАДАЧА ###\n{task}\n\n### AST-КАРТА ###\n{ast}").format(task=safe_t, ast=safe_a)
        mr = max(1, min(8, int(max_r.get() or 4)))
        cnt = 0
        for w in active:
            if not (w.get("thread") and w["thread"].is_alive()):
                th = threading.Thread(target=_run_swarm_worker, args=(app, w, g_key.get(), safe_t, mr), daemon=True)
                w["thread"] = th
                th.start()
                cnt += 1
        st_lbl.config(text=tr("api_swarm.started", "🚀 Запущено потоков: {cnt} | DLP: {masked}").format(cnt=cnt, masked=masked), foreground="#15803d")
    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X, pady=(6, 0))
    btn = tk.Button(bar, text=tr("api_swarm.run_btn", "🐝 Запустить потоки (DLP)"), command=_start, bg="#94a3b8", fg="#f1f5f9", font=("Segoe UI", 9, "bold"), padx=14, pady=3, state=tk.DISABLED)
    btn.pack(side=tk.LEFT)
    ttk.Button(bar, text=tr("api_swarm.stop_all", "⏹ Стоп все"), command=lambda: [w["stop_ev"].set() for w in workers.values()]).pack(side=tk.LEFT, padx=(6, 0))
    if hasattr(app, "_toggle_ai_access_lock"):
        ttk.Button(bar, text=tr("api_swarm.password_btn", "🔑 Пароль ИИ/API"), command=app._toggle_ai_access_lock).pack(side=tk.RIGHT)
    if hasattr(app, "register_ai_button"):
        app.register_ai_button(btn, active_bg="#15803d")
