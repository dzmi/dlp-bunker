# -*- coding: utf-8 -*-
"""Опциональный плагин шифрованного экспорта и импорта DLP-сейфа (.bvault) на чистом stdlib."""
import base64
import hashlib
import hmac
import json
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from core.i18n import tr


def _derive_keys(password: str, salt: bytes, iters: int = 200_000):
    master = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters, dklen=64)
    return master[:32], master[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        blk = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        out.extend(blk)
        counter += 1
    return bytes(out[:length])


def encrypt_vault(raw_json: str, password: str) -> str:
    salt = os.urandom(16)
    nonce = os.urandom(16)
    enc_key, mac_key = _derive_keys(password, salt)
    pt = raw_json.encode("utf-8")
    stream = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, stream))
    mac = hmac.new(mac_key, b"bunker_vault_v2" + salt + nonce + ct, hashlib.sha256).digest()
    pkg = {
        "format": "bunker_vault_v2",
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
        "mac": base64.b64encode(mac).decode("ascii"),
    }
    return json.dumps(pkg, indent=2)


def decrypt_vault(pkg_text: str, password: str) -> str:
    pkg = json.loads(pkg_text)
    fmt = pkg.get("format")
    salt = base64.b64decode(pkg["salt"])
    ct = base64.b64decode(pkg["ct"])
    mac = base64.b64decode(pkg["mac"])
    if fmt == "bunker_vault_v2":
        nonce = base64.b64decode(pkg["nonce"])
        enc_key, mac_key = _derive_keys(password, salt)
        expected = hmac.new(mac_key, b"bunker_vault_v2" + salt + nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            raise ValueError(tr("vault_sync.err_wrong_password", "Неверный мастер-пароль или повреждён файл сейфа."))
        stream = _keystream(enc_key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, stream)).decode("utf-8")
    if fmt == "bunker_vault_v1":
        expected = hmac.new(hashlib.sha256(password.encode("utf-8") + salt).digest(), salt + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            raise ValueError(tr("vault_sync.err_wrong_password", "Неверный мастер-пароль или повреждён файл сейфа."))
        key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        out = bytearray()
        counter = 0
        while len(out) < len(ct):
            out.extend(hashlib.sha256(key + counter.to_bytes(4, "big")).digest())
            counter += 1
        return bytes(a ^ b for a, b in zip(ct, out[:len(ct)])).decode("utf-8")
    raise ValueError(tr("vault_sync.err_unknown_format", "Неизвестный формат файла сейфа."))


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=10)
    app.nb.add(tab, text=tr("vault_sync.tab", "🔐 Экспорт сейфа"))

    ttk.Label(tab, text=tr("vault_sync.header", "Шифрованный перенос таблицы подстановок и правил DLP (.bvault)"), font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))

    row = ttk.Frame(tab)
    row.pack(fill=tk.X, pady=4)
    ttk.Label(row, text=tr("vault_sync.password_label", "Мастер-пароль:"), width=16).pack(side=tk.LEFT)
    pwd_var = tk.StringVar()
    ttk.Entry(row, textvariable=pwd_var, show="*", width=32).pack(side=tk.LEFT, padx=(0, 8))

    status_lbl = ttk.Label(tab, text=tr("vault_sync.hint", "Введите мастер-пароль для экспорта или импорта .bvault"), foreground="#1565c0")
    status_lbl.pack(anchor="w", pady=(6, 10))

    def _export():
        pwd = pwd_var.get().strip()
        if len(pwd) < 4:
            messagebox.showwarning(tr("vault_sync.bad_password_title", "Пароль"), tr("vault_sync.bad_password_short", "Укажите мастер-пароль (минимум 4 символа)."), parent=app.root)
            return
        root = Path(getattr(app, "project_path", Path.cwd()))
        vf = root / ".codegen_studio" / "dlp_vault.json"
        if not vf.is_file():
            messagebox.showinfo(tr("vault_sync.empty_vault_title", "Экспорт"), tr("vault_sync.empty_vault_body", "Сейф DLP пока пуст — нечего экспортировать."), parent=app.root)
            return
        dest = filedialog.asksaveasfilename(defaultextension=".bvault", filetypes=[("Bunker Vault", "*.bvault")], initialfile="dlp_keys.bvault", parent=app.root)
        if not dest:
            return
        from core.dpapi_store import read_protected_json
        plain_json = json.dumps(read_protected_json(vf, {}), ensure_ascii=False, indent=2)
        enc = encrypt_vault(plain_json, pwd)
        Path(dest).write_text(enc, encoding="utf-8")
        status_lbl.config(text=tr("vault_sync.export_saved", "✅ Сейф зашифрован и сохранён: {name}").format(name=Path(dest).name), foreground="#15803d")

    def _import():
        pwd = pwd_var.get().strip()
        if not pwd:
            messagebox.showwarning(tr("vault_sync.bad_password_title", "Пароль"), tr("vault_sync.bad_password_missing", "Введите мастер-пароль от файла .bvault."), parent=app.root)
            return
        src = filedialog.askopenfilename(filetypes=[("Bunker Vault", "*.bvault")], parent=app.root)
        if not src:
            return
        try:
            raw_json = decrypt_vault(Path(src).read_text(encoding="utf-8"), pwd)
            data = json.loads(raw_json)
            root = Path(getattr(app, "project_path", Path.cwd()))
            vf = root / ".codegen_studio" / "dlp_vault.json"
            vf.parent.mkdir(parents=True, exist_ok=True)
            from core.dpapi_store import write_protected_json
            write_protected_json(vf, data)
            if hasattr(app, "dlp") and hasattr(app.dlp, "_load_vault"):
                app.dlp._load_vault()
            status_lbl.config(text=tr("vault_sync.import_loaded", "✅ Сейф успешно расшифрован и загружен из {name}").format(name=Path(src).name), foreground="#15803d")
        except Exception as exc:
            messagebox.showerror(tr("vault_sync.import_error_title", "Ошибка импорта"), str(exc), parent=app.root)

    bar = ttk.Frame(tab)
    bar.pack(anchor="w")
    tk.Button(bar, text=tr("vault_sync.export_btn", "🔒 Экспортировать .bvault"), command=_export, bg="#1565c0", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=3).pack(side=tk.LEFT, padx=(0, 8))
    tk.Button(bar, text=tr("vault_sync.import_btn", "🔓 Импортировать .bvault"), command=_import, bg="#0f766e", fg="#fff", font=("Segoe UI", 9, "bold"), padx=12, pady=3).pack(side=tk.LEFT)
