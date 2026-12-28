# -*- coding: utf-8 -*-
"""Опциональный плагин автономного контроля версий (снимки и дифф) на чистом stdlib."""
import hashlib
import json
import shutil
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from core.i18n import tr

SKIP_DIRS = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv", "node_modules"}


def _scan_hashes(root: Path) -> dict:
    res = {}
    for fp in sorted(root.rglob("*")):
        if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
            continue
        rel = fp.relative_to(root).as_posix()
        try:
            res[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()[:16]
        except Exception:
            pass
    return res


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("git_lite.tab", "🌿 Git-контроль"))

    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(top, text=tr("git_lite.commit_msg", "Сообщение коммита:"), font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    msg_var = tk.StringVar()
    ent = ttk.Entry(top, textvariable=msg_var, width=42)
    ent.pack(side=tk.LEFT, padx=(0, 6))

    box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=16)
    box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    def _repo_dir() -> Path:
        d = Path(getattr(app, "project_path", Path.cwd())) / ".codegen_studio" / "git_lite"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _refresh():
        root = Path(getattr(app, "project_path", Path.cwd()))
        rdir = _repo_dir()
        idx_file = rdir / "head.json"
        cur_hashes = _scan_hashes(root)
        old_hashes = json.loads(idx_file.read_text(encoding="utf-8")) if idx_file.is_file() else {}
        added = [k for k in cur_hashes if k not in old_hashes]
        modified = [k for k in cur_hashes if k in old_hashes and cur_hashes[k] != old_hashes[k]]
        deleted = [k for k in old_hashes if k not in cur_hashes]

        log_file = rdir / "history.log"
        hist = log_file.read_text(encoding="utf-8").splitlines()[-15:] if log_file.is_file() else []

        lines = [tr("git_lite.status_header", "=== ТЕКУЩИЙ СТАТУС РАБОЧЕЙ ПАПКИ ===")]
        if not (added or modified or deleted):
            lines.append(tr("git_lite.clean", "Чисто: все файлы совпадают с последним снимком."))
        else:
            for f in added:
                lines.append(tr("git_lite.added", "  [+] Новый:    {f}").format(f=f))
            for f in modified:
                lines.append(tr("git_lite.modified", "  [~] Изменён:  {f}").format(f=f))
            for f in deleted:
                lines.append(tr("git_lite.deleted", "  [-] Удалён:   {f}").format(f=f))
        lines.append(tr("git_lite.commits_header", "\n=== ПОСЛЕДНИЕ КОММИТЫ ==="))
        lines.extend(reversed(hist) if hist else [tr("git_lite.no_commits", "(коммитов пока нет)")])
        box.delete("1.0", tk.END)
        box.insert("1.0", "\n".join(lines))

    def _commit(_e=None):
        root = Path(getattr(app, "project_path", Path.cwd()))
        rdir = _repo_dir()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        snap_dir = rdir / "commits" / ts
        snap_dir.mkdir(parents=True, exist_ok=True)
        cur_hashes = _scan_hashes(root)
        for rel in cur_hashes:
            src = root / rel
            dst = snap_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        (rdir / "head.json").write_text(json.dumps(cur_hashes, indent=2), encoding="utf-8")
        label = msg_var.get().strip() or tr("git_lite.auto_snapshot", "Авто-снимок состояния")
        with (rdir / "history.log").open("a", encoding="utf-8") as lf:
            lf.write(f"[{ts}] {label} (файлов: {len(cur_hashes)})\n")
        msg_var.set("")
        _refresh()
        messagebox.showinfo(tr("git_lite.title", "Git-контроль"), tr("git_lite.snapshot_created", "Снимок создан: {ts}\n{label}").format(ts=ts, label=label), parent=app.root)

    tk.Button(top, text=tr("git_lite.commit_btn", "✅ Зафиксировать коммит"), command=_commit, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=10, pady=2).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(top, text=tr("git_lite.refresh_btn", "🔄 Обновить"), command=_refresh).pack(side=tk.LEFT)
    ent.bind("<Return>", _commit)
    bus.on("patch_applied", lambda *_a: app.root.after(100, _refresh))
    _refresh()
