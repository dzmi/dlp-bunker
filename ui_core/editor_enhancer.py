# -*- coding: utf-8 -*-
"""Усилитель редактора: нумерация строк, поиск Ctrl+F и переход к строке Ctrl+G (stdlib)."""
import tkinter as tk
from tkinter import simpledialog, ttk
from core.i18n import tr


def attach_editor_enhancer(app) -> None:
    ed = getattr(app, "ed_txt", None)
    if ed is None or not ed.winfo_exists():
        return
    ed_box = getattr(ed, "frame", ed)
    parent = ed_box.master
    find_bar = ttk.Frame(parent)
    find_bar.pack(side=tk.TOP, fill=tk.X, pady=(0, 4), before=ed_box)
    ttk.Label(find_bar, text=tr("editor.find_label", "🔍 Найти (Ctrl+F):")).pack(side=tk.LEFT, padx=(0, 4))
    find_var = tk.StringVar()
    find_entry = ttk.Entry(find_bar, textvariable=find_var, width=28)
    find_entry.pack(side=tk.LEFT, padx=(0, 4))
    cnt_lbl = ttk.Label(find_bar, text="", width=8, foreground="#475569")
    cnt_lbl.pack(side=tk.LEFT, padx=(0, 4))

    ed.tag_configure("find_hit", background="#fef08a", foreground="#0f172a")
    ed.tag_configure("find_current", background="#f97316", foreground="#ffffff")

    def _do_find(forward: bool = True):
        q = find_var.get()
        ed.tag_remove("find_hit", "1.0", tk.END)
        ed.tag_remove("find_current", "1.0", tk.END)
        if not q:
            cnt_lbl.config(text="")
            return
        cl = ed.get("1.0", tk.END).lower()
        ql = q.lower()
        hits, st = [], 0
        while True:
            idx = cl.find(ql, st)
            if idx == -1:
                break
            hits.append(idx)
            st = idx + 1
        for h in hits:
            ed.tag_add("find_hit", f"1.0+{h}c", f"1.0+{h + len(q)}c")
        if not hits:
            cnt_lbl.config(text="0/0", foreground="#dc2626")
            return
        cur_c = len(ed.get("1.0", ed.index(tk.INSERT)))
        nxt = next((h for h in hits if h > cur_c), hits[0]) if forward else next((h for h in reversed(hits) if h < cur_c), hits[-1])
        s_idx, e_idx = f"1.0+{nxt}c", f"1.0+{nxt + len(q)}c"
        ed.tag_add("find_current", s_idx, e_idx)
        ed.see(s_idx)
        ed.mark_set(tk.INSERT, s_idx)
        cnt_lbl.config(text=f"{hits.index(nxt) + 1}/{len(hits)}", foreground="#15803d")
        _sync_lines()

    ttk.Button(find_bar, text="▼", width=3, command=lambda: _do_find(True)).pack(side=tk.LEFT, padx=(0, 2))
    ttk.Button(find_bar, text="▲", width=3, command=lambda: _do_find(False)).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Button(find_bar, text="✕", width=3, command=lambda: (find_var.set(""), _do_find(True), ed.focus_set())).pack(side=tk.LEFT)
    find_entry.bind("<Return>", lambda _e: _do_find(True))
    find_entry.bind("<Shift-Return>", lambda _e: _do_find(False))
    find_entry.bind("<Escape>", lambda _e: (find_var.set(""), _do_find(True), ed.focus_set()))

    def _goto_line(_e=None):
        total = max(1, int(ed.index("end-1c").split(".")[0]))
        cur = int(ed.index("insert").split(".")[0])
        ln = simpledialog.askinteger(tr("editor.goto_title", "Перейти к строке (Ctrl+G)"), tr("editor.goto_prompt", "Номер строки (1–{total}):").format(total=total), parent=app.root, initialvalue=cur, minvalue=1, maxvalue=total)
        if ln:
            ed.focus_set()
            ed.mark_set("insert", f"{ln}.0")
            ed.see(f"{ln}.0")
            _sync_lines()
        return "break"

    ttk.Button(find_bar, text=tr("editor.goto_btn", "↕ Строка (Ctrl+G)"), command=_goto_line).pack(side=tk.RIGHT)

    sec_bar = ttk.Frame(parent)
    sec_bar.pack(side=tk.TOP, fill=tk.X, pady=(0, 4), before=ed_box)
    sec_lbl = tk.Label(sec_bar, text=tr("editor.ready", "🟢 Редактор готов"), bg="#dcfce7", fg="#15803d", font=("Segoe UI", 8, "bold"), anchor=tk.W, padx=8, pady=3)
    sec_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
    ed.tag_configure("ed_dlp_safe", background="#dcfce7", foreground="#15803d", font=("Consolas", 10, "bold"))
    ed.tag_configure("ed_dlp_leak", background="#fee2e2", foreground="#b91c1c", font=("Consolas", 10, "bold"))
    ed.tag_configure("ed_dlp_net", background="#fef3c7", foreground="#b45309", font=("Consolas", 10, "bold"))

    _scan_gen = [0]
    def _scan_ed_dlp():
        import re
        import threading
        dlp = getattr(app, "dlp", None)
        if dlp is None or not ed.winfo_exists():
            return 0
        ed.tag_remove("ed_dlp_safe", "1.0", tk.END)
        ed.tag_remove("ed_dlp_leak", "1.0", tk.END)
        ed.tag_remove("ed_dlp_net", "1.0", tk.END)
        txt = ed.get("1.0", "end-1c")
        if not txt.strip():
            sec_lbl.config(text=tr("editor.empty_no_secrets", "🟢 Пусто — секретов нет"), bg="#dcfce7", fg="#15803d")
            btn_hide.config(bg="#94a3b8")
            btn_cp.config(bg="#16a34a")
            return 0
        vis = txt[:24000]
        safe_spans = [(m.start(), m.end()) for m in re.finditer(r"<DLP_[A-Z0-9_]+>", vis)]
        for s0, e0 in safe_spans:
            ed.tag_add("ed_dlp_safe", f"1.0+{s0}c", f"1.0+{e0}c")
        _scan_gen[0] += 1
        cur_gen = _scan_gen[0]
        custom_terms = list(getattr(dlp, "_custom_terms", []) or [])
        sec_lbl.config(text=tr("editor.dlp_checking", "⏳ Проверка DLP..."), bg="#fef9c3", fg="#854d0e")
        def _bg_scan():
            import difflib
            from core.bunker_core import BunkerDLP
            probe = BunkerDLP(None)
            probe.set_custom_terms(custom_terms)
            masked_txt, leaks = probe.sanitize(vis)
            spans = []
            if leaks > 0:
                for ln_no, (la, lb) in enumerate(zip(vis.splitlines(True), masked_txt.splitlines(True)), 1):
                    if la != lb:
                        sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
                        for op, i1, i2, j1, j2 in sm.get_opcodes():
                            if op in ("replace", "delete") and i2 > i1:
                                rep_tok = lb[j1:j2]
                                tag_name = "ed_dlp_net" if any(k in rep_tok for k in ("<DLP_IP_", "<DLP_PATH_", "<DLP_SRV_", "<DLP_MAIL_")) else "ed_dlp_leak"
                                spans.append((tag_name, f"{ln_no}.{i1}", f"{ln_no}.{i2}"))
            def _apply_ui():
                if cur_gen != _scan_gen[0] or not ed.winfo_exists():
                    return
                for t_name, p1, p2 in spans:
                    ed.tag_add(t_name, p1, p2)
                if leaks > 0:
                    sec_lbl.config(text=tr("editor.critical_found", "🔴 Критические данные ({n}) подсвечены в коде — передайте в DLP-Бункер").format(n=leaks), bg="#fee2e2", fg="#b91c1c")
                    btn_hide.config(bg="#dc2626")
                    btn_cp.config(bg="#94a3b8")
                else:
                    sec_lbl.config(text=tr("editor.safe_no_critical", "🟢 Безопасно: критических данных нет (DLP-тегов: {n})").format(n=len(safe_spans)), bg="#dcfce7", fg="#15803d")
                    btn_hide.config(bg="#1565c0")
                    btn_cp.config(bg="#16a34a")
            try:
                app.root.after(0, _apply_ui)
            except Exception:
                pass
        threading.Thread(target=_bg_scan, daemon=True).start()
        return 0

    def _send_to_bunker_tab():
        if hasattr(app, "_send_editor_to_dlp"):
            app._send_editor_to_dlp()
        if hasattr(app, "_highlight_dlp_box"):
            app.root.after_idle(app._highlight_dlp_box)

    def _copy_editor_safe():
        txt = ed.get("1.0", "end-1c")
        if not txt.strip():
            return
        from core.bunker_core import BunkerDLP
        probe = BunkerDLP(None)
        probe.set_custom_terms(list(getattr(getattr(app, "dlp", None), "_custom_terms", []) or []))
        _, leaks = probe.sanitize(txt[:60000])
        if leaks > 0:
            if not (hasattr(app, "verify_dlp_password") and app.verify_dlp_password(app.root, tr("editor.copy_secrets_prompt", "Копирование файла с секретами ({n})").format(n=leaks))):
                return
        app.root.clipboard_clear()
        app.root.clipboard_append(txt)
        app.root.update_idletasks()
        if hasattr(app, "status_lbl"):
            app.status_lbl.config(text=tr("editor.secrets_copied", "🔓 Файл с секретами скопирован по паролю (автоочистка через 45 сек)") if leaks > 0 else tr("editor.safe_copied", "📋 Безопасный код скопирован в буфер"))
        if leaks > 0:
            app.root.after(45000, lambda: (app.root.clipboard_clear() if app.root.clipboard_get() == txt else None))

    btn_hide = tk.Button(sec_bar, text=tr("editor.btn_send_to_bunker", "📤 Передать в DLP-Бункер"), command=_send_to_bunker_tab, bg="#1565c0", fg="#fff", font=("Segoe UI", 8, "bold"), padx=8, pady=2)
    btn_hide.pack(side=tk.LEFT, padx=(4, 3))
    btn_cp = tk.Button(sec_bar, text=tr("editor.btn_copy", "📋 Копировать"), command=_copy_editor_safe, bg="#16a34a", fg="#fff", font=("Segoe UI", 8, "bold"), padx=8, pady=2)
    btn_cp.pack(side=tk.LEFT)
    app._scan_editor_dlp = _scan_ed_dlp
    _scan_aid = [None]
    def _sched_ed_scan(_e=None):
        if _scan_aid[0]:
            app.root.after_cancel(_scan_aid[0])
        _scan_aid[0] = app.root.after(250, _scan_ed_dlp)
    ed.bind("<KeyRelease>", _sched_ed_scan, add="+")
    tree = getattr(app, "file_tree", None)
    if tree is not None:
        tree.bind("<<TreeviewSelect>>", lambda _e: app.root.after(80, _scan_ed_dlp), add="+")
    app.root.after(150, _scan_ed_dlp)

    cvs = tk.Canvas(parent, width=46, bg="#f8fafc", highlightthickness=0)
    cvs.pack(side=tk.LEFT, fill=tk.Y, before=ed_box)

    def _sync_lines(_e=None):
        if not cvs.winfo_exists() or not ed.winfo_exists():
            return
        cvs.delete("all")
        total = max(1, int(ed.index("end-1c").split(".")[0]))
        req_w = max(44, max(3, len(str(total))) * 9 + 14)
        if int(cvs.cget("width")) != req_w:
            cvs.config(width=req_w)
        cur_ln = ed.index("insert").split(".")[0]
        i, seen = ed.index("@0,0"), set()
        while True:
            dl = ed.dlineinfo(i)
            if dl is None:
                break
            ln = i.split(".")[0]
            if ln not in seen:
                seen.add(ln)
                if ln == cur_ln:
                    cvs.create_rectangle(0, dl[1], req_w, dl[1] + dl[3], fill="#e2e8f0", outline="")
                cvs.create_text(req_w - 8, dl[1] + dl[3] // 2, anchor="e", text=ln, font=ed.cget("font"), fill="#0f172a" if ln == cur_ln else "#64748b")
            ni = ed.index(f"{i}+1line")
            if ni == i:
                break
            i = ni
        cvs.create_line(req_w - 1, 0, req_w - 1, max(cvs.winfo_height(), 2000), fill="#cbd5e1")

    orig_y = ed.cget("yscrollcommand")
    def _on_y(*args):
        if orig_y:
            try:
                app.root.tk.call(orig_y, *args)
            except Exception:
                pass
        _sync_lines()
    ed.config(yscrollcommand=_on_y)
    for seq in ("<KeyRelease>", "<ButtonRelease-1>", "<MouseWheel>", "<Configure>"):
        ed.bind(seq, lambda _e: app.root.after_idle(_sync_lines), add="+")
    ed.bind("<Control-f>", lambda _e: (find_entry.focus_set(), find_entry.select_range(0, tk.END), "break")[2])
    ed.bind("<Control-g>", _goto_line)
    app._sync_editor_lines = _sync_lines
    app.root.after(100, _sync_lines)


def highlight_editor_syntax(app, rel: str = "") -> None:
    import re
    txt = getattr(app, "ed_txt", None)
    if txt is None or not txt.winfo_exists():
        return
    for tag in ("kw", "str", "cmt", "num", "dec"):
        txt.tag_remove(tag, "1.0", tk.END)
    txt.tag_config("kw", foreground="#1d4ed8", font=("Consolas", 10, "bold"))
    txt.tag_config("str", foreground="#15803d")
    txt.tag_config("cmt", foreground="#64748b", font=("Consolas", 10, "italic"))
    txt.tag_config("num", foreground="#b45309")
    txt.tag_config("dec", foreground="#7c3aed", font=("Consolas", 10, "bold"))
    content = txt.get("1.0", tk.END)
    if len(content) > 60000:
        return
    rules = [
        ("kw", r"\b(?:def|class|import|from|return|if|elif|else|for|while|try|except|finally|with|as|pass|break|continue|lambda|yield|raise|assert|in|is|not|and|or|True|False|None|async|await)\b"),
        ("dec", r"@[A-Za-z_][A-Za-z0-9_.]*"),
        ("num", r"\b\d+(?:\.\d+)?\b"),
        ("str", r"(?:\x22\x22\x22[\s\S]*?\x22\x22\x22|\x27\x27\x27[\s\S]*?\x27\x27\x27|\x22[^\x22\n]*\x22|\x27[^\x27\n]*\x27)"),
        ("cmt", r"#[^\n]*"),
    ]
    for tag, pat in rules:
        for m in re.finditer(pat, content):
            txt.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
    for p_tag in ("ed_dlp_safe", "ed_dlp_leak", "ed_dlp_net"):
        try:
            txt.tag_raise(p_tag)
        except Exception:
            pass


def open_file_in_editor(app, rel: str) -> None:
    from pathlib import Path
    fp = Path(app.project_path) / rel
    if not fp.is_file():
        return
    raw = fp.read_text(encoding="utf-8", errors="replace")
    app._editing_rel = rel
    app.ed_file_lbl.config(text=f"📄 {rel}")
    app.ed_txt.delete("1.0", tk.END)
    app.ed_txt.insert("1.0", raw)
    highlight_editor_syntax(app, rel)
    app._select_tab_index(0)
    if hasattr(app, "_scan_editor_dlp"):
        app.root.after(40, app._scan_editor_dlp)
    if hasattr(app, "_sync_editor_lines"):
        app.root.after_idle(app._sync_editor_lines)
    if hasattr(app, "status_lbl"):
        app.status_lbl.config(text=tr("editor.file_opened", "📝 Открыт файл: {rel} ({n} строк)").format(rel=rel, n=len(raw.splitlines())))

