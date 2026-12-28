# -*- coding: utf-8 -*-
"""Прозрачное шифрование секретов на диске через встроенный Windows DPAPI (только stdlib ctypes)."""
import base64
import ctypes
import json
import logging
import os
from ctypes import wintypes
from pathlib import Path

_LOG = logging.getLogger("bunker.dpapi")


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_protect(raw_bytes: bytes) -> bytes:
    if os.name != "nt":
        return raw_bytes
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(raw_bytes, len(raw_bytes))
    blob_in = _DATA_BLOB(len(raw_bytes), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), "DLP_Bunker", None, None, None, 0x01, ctypes.byref(blob_out)):
        raise OSError("DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(enc_bytes: bytes) -> bytes:
    if os.name != "nt":
        return enc_bytes
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(enc_bytes, len(enc_bytes))
    blob_in = _DATA_BLOB(len(enc_bytes), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)):
        raise OSError("DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def write_protected_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    if os.name == "nt":
        enc = base64.b64encode(_dpapi_protect(raw)).decode("ascii")
        path.write_text(json.dumps({"_enc": "win_dpapi_v1", "blob": enc}, indent=2), encoding="utf-8")
        return
    _LOG.warning("DPAPI недоступен на ОС '%s': файл %s сохранён без системного шифрования (права 0600).", os.name, path.name)
    path.write_text(raw.decode("utf-8"), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass


def read_protected_json(path: Path, default: dict) -> dict:
    if not path.is_file():
        return dict(default)
    try:
        outer = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(outer, dict) and outer.get("_enc") == "win_dpapi_v1" and "blob" in outer:
            raw = _dpapi_unprotect(base64.b64decode(outer["blob"]))
            return json.loads(raw.decode("utf-8"))
        return outer if isinstance(outer, dict) else dict(default)
    except Exception:
        return dict(default)
