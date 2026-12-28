# -*- coding: utf-8 -*-
"""Опциональный плагин быстрого создания каркасов проектов и модулей (stdlib)."""
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from core.i18n import tr

PRESETS = {
    "🐍 Python CLI + Тесты (stdlib)": {
        "main.py": '# -*- coding: utf-8 -*-\ndef run(name: str = "World") -> str:\n    return f"Hello, {name}!"\n\nif __name__ == "__main__":\n    print(run())\n',
        "tests/test_main.py": 'import unittest\nfrom main import run\n\nclass TestMain(unittest.TestCase):\n    def test_run(self):\n        self.assertEqual(run("Bunker"), "Hello, Bunker!")\n\nif __name__ == "__main__":\n    unittest.main()\n',
        "README.md": "# Python CLI Project\n\nЗапуск: `python main.py`\nТесты: `python -m unittest discover -s tests`\n",
    },
    "🌐 HTTP JSON Microservice (stdlib)": {
        "server.py": '# -*- coding: utf-8 -*-\nimport json\nfrom http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n\nclass Handler(BaseHTTPRequestHandler):\n    def do_GET(self):\n        body = json.dumps({"status": "ok", "path": self.path}).encode("utf-8")\n        self.send_response(200)\n        self.send_header("Content-Type", "application/json")\n        self.send_header("Content-Length", str(len(body)))\n        self.end_headers()\n        self.wfile.write(body)\n\nif __name__ == "__main__":\n    ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()\n',
        "README.md": "# HTTP Microservice (stdlib)\n\nЗапуск: `python server.py` (порт 8080)\n",
    },
    "🧩 Новый плагин для DLP-Бункера": {
        "manifest.json": '{\n  "name": "ext_custom_module",\n  "title": "Пользовательский модуль",\n  "version": "1.0.0",\n  "enabled": true\n}\n',
        "plugin.py": '# -*- coding: utf-8 -*-\nfrom tkinter import ttk\n\ndef setup(app, bus):\n    if app is None or not hasattr(app, "nb"):\n        return\n    tab = ttk.Frame(app.nb, padding=8)\n    app.nb.add(tab, text="✨ Новый модуль")\n    ttk.Label(tab, text="Модуль подключён через EventBus").pack(anchor="w")\n',
    },
    "🗄️ REST API + SQLite (stdlib)": {
        "app.py": '# -*- coding: utf-8 -*-\nimport json, sqlite3\nfrom http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\nfrom pathlib import Path\n\nDB_PATH = Path(__file__).with_name("data.db")\n\ndef init_db(db_file: Path = DB_PATH):\n    with sqlite3.connect(db_file) as con:\n        con.execute("PRAGMA journal_mode=WAL")\n        con.execute("CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, payload TEXT DEFAULT \'\')")\n\nclass ApiHandler(BaseHTTPRequestHandler):\n    db_file = DB_PATH\n    def _json(self, code: int, data):\n        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")\n        self.send_response(code)\n        self.send_header("Content-Type", "application/json; charset=utf-8")\n        self.send_header("Content-Length", str(len(raw)))\n        self.end_headers()\n        self.wfile.write(raw)\n    def do_GET(self):\n        if self.path == "/items":\n            with sqlite3.connect(self.db_file) as con:\n                rows = [{"id": r[0], "title": r[1], "payload": r[2]} for r in con.execute("SELECT id, title, payload FROM items ORDER BY id")]\n            return self._json(200, {"items": rows})\n        self._json(404, {"error": "not_found"})\n    def do_POST(self):\n        if self.path == "/items":\n            ln = int(self.headers.get("Content-Length", "0") or 0)\n            body = json.loads(self.rfile.read(ln).decode("utf-8") or "{}")\n            title = str(body.get("title") or "").strip()\n            if not title:\n                return self._json(400, {"error": "title_required"})\n            with sqlite3.connect(self.db_file) as con:\n                cur = con.execute("INSERT INTO items (title, payload) VALUES (?, ?)", (title, str(body.get("payload") or "")))\n                new_id = cur.lastrowid\n            return self._json(201, {"id": new_id, "title": title})\n        self._json(404, {"error": "not_found"})\n\nif __name__ == "__main__":\n    init_db()\n    ThreadingHTTPServer(("127.0.0.1", 8080), ApiHandler).serve_forever()\n',
        "tests/test_api.py": 'import json, tempfile, threading, unittest, urllib.request\nfrom pathlib import Path\nfrom http.server import ThreadingHTTPServer\nfrom app import ApiHandler, init_db\n\nclass TestRestSqlite(unittest.TestCase):\n    def test_crud(self):\n        with tempfile.TemporaryDirectory() as td:\n            db = Path(td) / "test.db"\n            init_db(db)\n            class H(ApiHandler):\n                db_file = db\n            srv = ThreadingHTTPServer(("127.0.0.1", 0), H)\n            port = srv.server_address[1]\n            threading.Thread(target=srv.serve_forever, daemon=True).start()\n            try:\n                req = urllib.request.Request(f"http://127.0.0.1:{port}/items", data=json.dumps({"title": "Task 1"}).encode(), headers={"Content-Type": "application/json"}, method="POST")\n                with urllib.request.urlopen(req) as r:\n                    self.assertEqual(r.status, 201)\n                with urllib.request.urlopen(f"http://127.0.0.1:{port}/items") as r:\n                    data = json.loads(r.read().decode())\n                    self.assertEqual(len(data["items"]), 1)\n            finally:\n                srv.shutdown()\n                srv.server_close()\n\nif __name__ == "__main__":\n    unittest.main()\n',
        "README.md": "# REST API + SQLite (stdlib)\n\n- Запуск: `python app.py` (порт 8080)\n- Тесты: `python -m unittest discover -s tests`\n- Эндпоинты: `GET /items`, `POST /items` (`{\"title\": \"...\"})`\n",
    },
}


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=10)
    app.nb.add(tab, text=tr("scaffold.tab", "🏗️ Генератор"))

    ttk.Label(tab, text=tr("scaffold.header", "Создание готового каркаса модуля или проекта в 1 клик"), font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))

    row1 = ttk.Frame(tab)
    row1.pack(fill=tk.X, pady=4)
    ttk.Label(row1, text=tr("scaffold.preset_label", "Шаблон каркаса:"), width=18).pack(side=tk.LEFT)
    preset_var = tk.StringVar(value=list(PRESETS.keys())[0])
    ttk.Combobox(row1, textvariable=preset_var, values=list(PRESETS.keys()), state="readonly", width=38).pack(side=tk.LEFT)

    row2 = ttk.Frame(tab)
    row2.pack(fill=tk.X, pady=4)
    ttk.Label(row2, text=tr("scaffold.subfolder_label", "Подпапка в проекте:"), width=18).pack(side=tk.LEFT)
    sub_var = tk.StringVar(value="generated_app")
    ttk.Entry(row2, textvariable=sub_var, width=41).pack(side=tk.LEFT)

    status_lbl = ttk.Label(tab, text=tr("scaffold.hint", "Выберите шаблон и укажите папку назначения"), foreground="#1565c0")
    status_lbl.pack(anchor="w", pady=(8, 8))

    def _generate():
        raw_sub = sub_var.get().strip() or "generated_app"
        clean_sub = "/".join(re.sub(r"[^a-zA-Z0-9_\-]", "_", p) for p in raw_sub.replace("\\", "/").split("/") if p and p not in (".", ".."))
        root = Path(getattr(app, "project_path", Path.cwd()))
        target_dir = root / clean_sub
        files = PRESETS.get(preset_var.get(), {})
        created = []
        for rel, content in files.items():
            fp = target_dir / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(content, encoding="utf-8")
            created.append(rel)
        if hasattr(app, "_refresh_tree"):
            app._refresh_tree()
        status_lbl.config(text=tr("scaffold.created_status", "✅ Создано файлов ({n}) в {sub}/").format(n=len(created), sub=clean_sub), foreground="#15803d")
        messagebox.showinfo(tr("scaffold.dialog_title", "Генератор каркасов"), tr("scaffold.dialog_body", "Каркас развёрнут в:\n{target}\n\nФайлы: {files}").format(target=target_dir, files=", ".join(created)), parent=app.root)

    tk.Button(tab, text=tr("scaffold.generate_btn", "🚀 Развернуть каркас"), command=_generate, bg="#16a34a", fg="#fff", font=("Segoe UI", 9, "bold"), padx=14, pady=4).pack(anchor="w")
