# -*- coding: utf-8 -*-
"""Автономное ядро DLP-Бункера: маскирование секретов и безопасные JSON-патчи на stdlib."""
import ast
import json
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple


def extract_clean_json(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if not text:
        return ""
    fence = chr(96) * 3
    if fence in text:
        m_end = re.search(r"(?:^|\n)" + fence + r"(?:json)?\s*\n([\s\S]*?)\n\s*" + fence + r"(?:\s*$)", text, flags=re.IGNORECASE)
        if m_end:
            text = m_end.group(1).strip()
        else:
            m = re.search(fence + r"(?:json)?\s*([\s\S]*)" + fence, text, flags=re.IGNORECASE)
            if m:
                text = m.group(1).strip()
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        text = text[first_brace : last_brace + 1]
    return text.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "").strip()


def get_clipboard_file_text() -> Tuple[Optional[str], Optional[str]]:
    if sys.platform != "win32":
        return None, None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
        if not user32.IsClipboardFormatAvailable(15):
            return None, None
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.restype = wintypes.BOOL
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT

        if not user32.OpenClipboard(None):
            return None, None
        try:
            h_drop = user32.GetClipboardData(15)
            if not h_drop:
                return None, None
            count = shell32.DragQueryFileW(h_drop, 0xFFFFFFFF, None, 0)
            if count < 1:
                return None, None
            buf_len = shell32.DragQueryFileW(h_drop, 0, None, 0) + 1
            buf = ctypes.create_unicode_buffer(buf_len)
            shell32.DragQueryFileW(h_drop, 0, buf, buf_len)
            file_path = Path(buf.value)
            if file_path.is_file() and file_path.suffix.lower() in {".json", ".txt", ".md", ".patch"}:
                return file_path.name, file_path.read_text(encoding="utf-8", errors="replace")
        finally:
            user32.CloseClipboard()
    except Exception:
        pass
    return None, None


class BunkerDLP:
    def __init__(self, storage_dir: str = ""):
        self._lock = threading.RLock()
        self._forward: Dict[str, str] = {}
        self._reverse: Dict[str, str] = {}
        self._custom_terms: List[str] = []
        self._seq = 0
        self._vault_file = Path(storage_dir) / ".codegen_studio" / "dlp_vault.json" if storage_dir else None
        self._load_vault()

    def _load_vault(self) -> None:
        with self._lock:
            if not getattr(self, "_vault_file", None):
                return
            from core.dpapi_store import read_protected_json
            data = read_protected_json(self._vault_file, {})
            if not data:
                return
            self._forward = dict(data.get("forward") or {})
            self._reverse = dict(data.get("reverse") or {})
            max_id = 0
            for ph in self._reverse:
                m = re.search(r"_(\d+)>$", ph)
                if m:
                    max_id = max(max_id, int(m.group(1)))
            self._seq = max(int(data.get("seq") or 0), max_id)
            self._custom_terms = list(data.get("custom_terms") or [])

    def _save_vault(self) -> None:
        with self._lock:
            if not getattr(self, "_vault_file", None):
                return
            from core.dpapi_store import write_protected_json
            payload = {
                "forward": self._forward,
                "reverse": self._reverse,
                "seq": self._seq,
                "custom_terms": self._custom_terms,
            }
            write_protected_json(self._vault_file, payload)

    def sanitize(self, text: str) -> Tuple[str, int]:
        with self._lock:
            return self._sanitize_unlocked(text)

    def _sanitize_unlocked(self, text: str) -> Tuple[str, int]:
        import math
        if not text:
            return text, 0
        masked_count = 0
        out = text

        tag_open = "<" + "DLP_"
        def _tok(prefix: str, val: str) -> str:
            if val not in self._forward:
                self._seq += 1
                ph = f"{tag_open}{prefix}_{self._seq}>"
                self._forward[val] = ph
                self._reverse[ph] = val
            return self._forward[val]

        def _rep(prefix: str, pattern: str, src: str, flags: int = 0) -> str:
            nonlocal masked_count
            def _sub(m):
                nonlocal masked_count
                val = m.group(0)
                if val.startswith(tag_open) and val.endswith(">"):
                    return val
                masked_count += 1
                return _tok(prefix, val)
            return re.sub(pattern, _sub, src, flags=flags)

        for term in sorted(set(getattr(self, "_custom_terms", [])), key=len, reverse=True):
            for pat in self._expand_term_patterns(term):
                out = _rep("TERM", pat, out, flags=re.IGNORECASE)

        out = _rep("PEM", r"-----BEGIN [A-Z0-9 ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]+PRIVATE KEY-----", out)
        out = _rep("CONN", r"(?:opc\.tcp|modbus|s7|mssql(?:\+[a-z0-9_]+)?|postgres(?:ql)?(?:\+[a-z0-9_]+)?|mysql(?:\+[a-z0-9_]+)?|mongodb(?:\+srv)?|rediss?|amqps?|nats)://[^\s\"'<>]+", out, flags=re.IGNORECASE)
        out = _rep("DB_DSN", r"(?i)(?:Driver|Server|Data Source|Provider)\s*=[^\"'\r\n;]+(?:;\s*(?:Server|Database|Initial Catalog|UID|PWD|User ID|Password|Trusted_Connection|Encrypt)\s*=[^\"'\r\n;]+)+", out)
        out = _rep("URL", r"https?://[^\s\"'<>]+:[^\s\"'<>@]+@[^\s\"'<>]+", out)
        out = _rep("AUTH", r"\b(?:Bearer|Basic)\s+[A-Za-z0-9_\-\.+/=]{12,}", out)
        out = _rep("JWT", r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b", out)
        out = _rep("SK", r"\b(?:sk-[A-Za-z0-9_\-]{16,}|gh[pous]_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_\-]{20,}|xox[baprs]-[A-Za-z0-9\-]{16,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{25,})\b", out)
        out = _rep("PATH", r"(?<![A-Za-z0-9_:\\])(?:[A-Za-z]:(?:\\(?![nrtbfv0-7\\\x22']|/)|/)[A-Za-z0-9_а-яА-ЯёЁ.\-\\/]+|\\\\[A-Za-z0-9_.\-]{2,}(?:\\[A-Za-z0-9_а-яА-ЯёЁ.\-\\/]*)?|/(?:Users|home)/[A-Za-z0-9_а-яА-ЯёЁ.\-\\/]+)", out)
        out = _rep("SRV", r"\b[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9\-]+)*\.(?:local|corp|lan|internal|intra|loc)\b", out, flags=re.IGNORECASE)
        out = _rep("IP", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", out)
        out = _rep("MAIL", r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", out)

        def _kv_sub(m):
            nonlocal masked_count
            head, quote, secret = m.group(1), m.group(2), m.group(3)
            if secret.startswith(tag_open) or secret.lower() in {"localhost", "127.0.0.1", "0.0.0.0"}:
                return m.group(0)
            masked_count += 1
            return f"{head}{quote}{_tok('SEC', secret)}{quote}"

        out = re.sub(r"(?i)((?:password|passwd|pwd|secret|api_key|apikey|token|access_token|db_name|db_user|db_host|db_pass|db_password|pgpassword|mysql_pwd|database|initial_catalog|host|hostname|server|server_name|plc_host|opc_host|broker|mqtt_host|redis_host)\s*[:=]\s*)([\"'])([^\"'\r\n]{2,})\2", _kv_sub, out)

        def _env_db_sub(m):
            nonlocal masked_count
            head, val = m.group(1), m.group(2)
            if "(" in val or val.startswith(tag_open) or val.lower() in {"localhost", "127.0.0.1", "0.0.0.0"}:
                return m.group(0)
            masked_count += 1
            return f"{head}{_tok('DB', val)}"

        out = re.sub(r"(?im)^(\s*(?:password|passwd|pwd|secret|api_key|apikey|token|access_token|secret_key|private_key|auth_token|bearer|DB_NAME|DB_USER|DB_HOST|DB_PASS|DB_PASSWORD|DB_PORT|PGPASSWORD|PGUSER|PGDATABASE|PGHOST|MYSQL_PWD|MYSQL_DATABASE|MSSQL_SA_PASSWORD|DATABASE_URL|HOST|HOSTNAME|SERVER|SERVER_NAME|PLC_HOST|OPC_HOST|BROKER|MQTT_HOST|REDIS_HOST)\s*[:=]\s*)([^\s\"'#\r\n,;{}]+)", _env_db_sub, out)

        def _ent_sub(m):
            nonlocal masked_count
            q, val = m.group(1), m.group(2)
            if val.startswith(tag_open) or "/" in val or "\\" in val or " " in val:
                return m.group(0)
            freq = {ch: val.count(ch) for ch in set(val)}
            ent = -sum((c / len(val)) * math.log2(c / len(val)) for c in freq.values())
            is_long_hex = len(val) >= 32 and all(ch in "0123456789abcdefABCDEF" for ch in val) and ent >= 3.5
            if ent >= 3.85 or is_long_hex:
                masked_count += 1
                return f"{q}{_tok('ENT', val)}{q}"
            return m.group(0)

        out = re.sub(r"([\"'])([A-Za-z0-9+/=_\-]{20,})\1", _ent_sub, out)
        if masked_count > 0:
            self._save_vault()
        return out, masked_count

    def restore(self, text: str) -> str:
        with self._lock:
            if not text or not self._reverse:
                return text
            return re.sub(r"<DLP_[A-Z0-9_]+>", lambda m: self._reverse.get(m.group(0), m.group(0)), text)

    def set_custom_terms(self, terms: List[str]) -> None:
        with self._lock:
            self._custom_terms = [t.strip() for t in terms if t and t.strip()]
            self._save_vault()

    @staticmethod
    def _expand_term_patterns(term: str) -> List[str]:
        t = term.strip()
        if not t:
            return []
        variants = {re.escape(t)}
        tr_std = {"а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"yo","ж":"zh","з":"z","и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"kh","ц":"ts","ч":"ch","ш":"sh","щ":"shch","ъ":"","ы":"y","ь":"","э":"e","ю":"yu","я":"ya"}
        tr_alt = {"г":"h","ё":"e","й":"i","х":"h","ц":"c","ю":"iu","я":"ia","ь":"i"}
        tr_by = {"г":"h","е":"ie","ё":"io","й":"i","х":"h","ц":"c","ю":"iu","я":"ia","ь":""}
        low = t.lower()
        if any("а" <= ch <= "я" or ch == "ё" for ch in low):
            lat1 = "".join(tr_std.get(c, c) for c in low)
            lat2 = "".join(tr_alt.get(c, tr_std.get(c, c)) for c in low)
            lat3 = "".join(tr_by.get(c, tr_std.get(c, c)) for c in low)
            for lv in (lat1, lat2, lat3):
                if len(lv) >= 3:
                    variants.add(re.escape(lv))
            if len(low) >= 5 and low.isalpha():
                stem = low[:-1] if low[-1] in "аяуюоеыиь" else low
                if len(stem) >= 4:
                    variants.add(r"\b" + re.escape(stem) + r"[а-яё]{0,6}\b")
        return sorted(variants, key=len, reverse=True)


class BunkerPatcher:
    def __init__(self, project_root: str):
        self.root = Path(project_root).resolve()

    def _safe_path(self, rel_path: str) -> Path:
        clean = str(rel_path or "").replace("\\", "/").lstrip("/")
        target = (self.root / clean).resolve()
        if self.root != target and self.root not in target.parents:
            raise ValueError(f"Заблокирован выход за пределы проекта: {rel_path}")
        return target

    def _backup(self, target: Path) -> None:
        if not target.is_file():
            return
        broot = self.root / ".codegen_studio" / "bunker_backups"
        bdir = broot / datetime.now().strftime("%Y%m%d_%H%M%S")
        bdir.mkdir(parents=True, exist_ok=True)
        rel = target.relative_to(self.root)
        dest = bdir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, dest)
        try:
            max_snaps = 30
            snaps = sorted([d for d in broot.iterdir() if d.is_dir()])
            for old in snaps[:-max_snaps]:
                shutil.rmtree(old, ignore_errors=True)
        except Exception:
            pass

    def rollback_last(self) -> Tuple[bool, str]:
        broot = self.root / ".codegen_studio" / "bunker_backups"
        if not broot.is_dir():
            return False, "Резервные копии не найдены."
        snaps = sorted([d for d in broot.iterdir() if d.is_dir()])
        if not snaps:
            return False, "Папка резервных копий пуста."
        last = snaps[-1]
        restored = 0
        for bak in last.rglob("*"):
            if bak.is_file():
                rel = bak.relative_to(last)
                dest = self.root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(bak, dest)
                restored += 1
        shutil.rmtree(last, ignore_errors=True)
        return True, f"Откат выполнен ({last.name}): восстановлено файлов — {restored}."



    def preview_payload(self, raw_json: str) -> Tuple[bool, str]:
        import difflib
        try:
            data = json.loads(extract_clean_json(raw_json))
        except Exception as exc:
            return False, f"Ошибка JSON: {exc}"
        actions = data.get("actions") if isinstance(data, dict) else None
        if not isinstance(actions, list) or not actions:
            return False, "В JSON отсутствует непустой список 'actions'."
        staged: Dict[Path, str] = {}
        logs: List[str] = []
        for idx, act in self._order_actions(actions):
            kind = str(act.get("action") or act.get("type") or "").strip()
            rel = str(act.get("file") or "").strip()
            if not rel:
                return False, f"Шаг {idx}: не указан путь 'file'."
            fp = self._safe_path(rel)
            cur = staged[fp] if fp in staged else (fp.read_text(encoding="utf-8") if fp.is_file() else "")
            if kind == "create_file":
                staged[fp] = str(act.get("content") or "")
                logs.append(f"✅ create_file: {rel}")
            elif kind == "replace_block":
                old_b = str(act.get("old") or "")
                new_b = str(act.get("new") if "new" in act else (act.get("new_text") or ""))
                if not old_b and "start_line" in act and "end_line" in act:
                    c_lines = cur.splitlines()
                    s_ln = max(1, int(act.get("start_line") or 1))
                    e_ln = min(len(c_lines), int(act.get("end_line") or s_ln))
                    if s_ln > len(c_lines) or e_ln < s_ln:
                        return False, f"Шаг {idx} ({rel}): некорректный диапазон строк {s_ln}..{e_ln} (всего {len(c_lines)})."
                    c_lines[s_ln - 1 : e_ln] = new_b.splitlines()
                    staged[fp] = "\n".join(c_lines) + ("\n" if cur.endswith("\n") else "")
                    logs.append(f"✅ replace_block (L{s_ln}..L{e_ln}): {rel}")
                else:
                    if not old_b or old_b not in cur:
                        import difflib
                        hint = ""
                        c_lines, t_lines = cur.splitlines(), old_b.splitlines()
                        if c_lines and t_lines:
                            n, best_r, best_i = len(t_lines), 0.0, 0
                            for i in range(max(1, len(c_lines) - n + 1)):
                                r = difflib.SequenceMatcher(None, "\n".join(t_lines), "\n".join(c_lines[i:i + n])).ratio()
                                if r > best_r:
                                    best_r, best_i = r, i
                            if best_r >= 0.35:
                                real_blk = "\n".join(c_lines[max(0, best_i - 1):min(len(c_lines), best_i + n + 2)])
                                hint = f"\n• replace_block: блок не найден (ближайшее совпадение {int(best_r * 100)}%)\nФайл: {rel} (строки ~{best_i + 1}..{best_i + n})\n--- Искали old ---\n{old_b}\n--- Реальный код в файле ---\n{real_blk}"
                        return False, f"Шаг {idx} ({rel}): блок 'old' не найден.{hint}"
                    staged[fp] = cur.replace(old_b, new_b, 1)
                    logs.append(f"✅ replace_block: {rel}")
            elif kind == "insert_after":
                anc = str(act.get("anchor") or "")
                new_b = str(act.get("new") or "")
                if not anc or anc not in cur:
                    return False, f"Шаг {idx} ({rel}): якорь 'anchor' не найден."
                staged[fp] = cur.replace(anc, anc + "\n" + new_b, 1)
                logs.append(f"✅ insert_after: {rel}")
            elif kind == "py_upsert_method":
                import textwrap
                code_b = textwrap.dedent(str(act.get("code") or act.get("new") or "").rstrip())
                cls_name = str(act.get("class_name") or "").strip()
                m_tree = ast.parse(code_b)
                code_b = textwrap.indent(code_b, "    ") if cls_name else code_b
                fn_node = next((n for n in m_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), None)
                if not fn_node:
                    return False, f"Шаг {idx} ({rel}): не найдено def в 'code'."
                f_tree = ast.parse(cur)
                lines = cur.splitlines()
                target = None
                for node in f_tree.body:
                    if cls_name and isinstance(node, ast.ClassDef) and node.name == cls_name:
                        target = next((m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == fn_node.name), None)
                        if not target:
                            lines.insert(node.end_lineno, code_b)
                            staged[fp] = "\n".join(lines) + "\n"
                            logs.append(f"✅ py_upsert_method (insert): {rel}::{cls_name}.{fn_node.name}")
                            target = "DONE"
                        break
                    elif not cls_name and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_node.name:
                        target = node
                        break
                if target != "DONE":
                    if target is None:
                        lines.append("\n" + code_b)
                        staged[fp] = "\n".join(lines) + "\n"
                        logs.append(f"✅ py_upsert_method (append): {rel}::{fn_node.name}")
                    else:
                        lines[target.lineno - 1 : target.end_lineno] = code_b.splitlines()
                        staged[fp] = "\n".join(lines) + "\n"
                        logs.append(f"✅ py_upsert_method (replace): {rel}::{fn_node.name}")

        diffs: List[str] = []
        for fp, new_txt in staged.items():
            if fp.suffix == ".py":
                ast.parse(new_txt, filename=str(fp))
            rel = fp.relative_to(self.root).as_posix()
            old_lines = fp.read_text(encoding="utf-8").splitlines() if fp.is_file() else []
            ud = list(difflib.unified_diff(old_lines, new_txt.splitlines(), fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm=""))
            if ud:
                diffs.append("\n".join(ud))
            else:
                preview_lines = "\n".join(f"  {ln}" for ln in new_txt.splitlines()[:40])
                diffs.append(f"ℹ️ {rel}: содержимое уже идентично файлу на диске (0 отличий):\n{preview_lines}")
        return True, "\n".join(logs) + "\n\n" + "\n\n".join(diffs)

    def apply_payload(self, raw_json: str) -> Tuple[bool, str]:
        try:
            data = json.loads(raw_json)
        except Exception as exc:
            return False, f"Ошибка JSON: {exc}"
        actions = data.get("actions") if isinstance(data, dict) else None
        if not isinstance(actions, list) or not actions:
            return False, "В JSON отсутствует непустой список 'actions'."
        staged: Dict[Path, str] = {}
        logs: List[str] = []
        for idx, act in self._order_actions(actions):
            kind = str(act.get("action") or act.get("type") or "").strip()
            rel = str(act.get("file") or "").strip()
            if not rel:
                return False, f"Шаг {idx}: не указан путь 'file'."
            try:
                fp = self._safe_path(rel)
            except ValueError as ve:
                return False, str(ve)
            cur = staged[fp] if fp in staged else (fp.read_text(encoding="utf-8") if fp.is_file() else "")
            if kind == "create_file":
                new_txt = str(act.get("content") or "")
                staged[fp] = new_txt
                logs.append(f"✅ create_file: {rel}")
            elif kind == "replace_block":
                old_b = str(act.get("old") or "")
                new_b = str(act.get("new") if "new" in act else (act.get("new_text") or ""))
                if not old_b and "start_line" in act and "end_line" in act:
                    if new_b and new_b in cur:
                        logs.append(f"ℹ️ Уже применено (идемпотентно): {rel}")
                        continue
                    c_lines = cur.splitlines()
                    s_ln = max(1, int(act.get("start_line") or 1))
                    e_ln = min(len(c_lines), int(act.get("end_line") or s_ln))
                    if s_ln > len(c_lines) or e_ln < s_ln:
                        return False, f"Шаг {idx} ({rel}): некорректный диапазон строк {s_ln}..{e_ln} (всего {len(c_lines)})."
                    c_lines[s_ln - 1 : e_ln] = new_b.splitlines()
                    staged[fp] = "\n".join(c_lines) + ("\n" if cur.endswith("\n") else "")
                    logs.append(f"✅ replace_block (L{s_ln}..L{e_ln}): {rel}")
                else:
                    if new_b and new_b in cur and old_b not in cur:
                        logs.append(f"ℹ️ Уже применено (идемпотентно): {rel}")
                        continue
                    if not old_b or old_b not in cur:
                        import difflib
                        hint = ""
                        c_lines, t_lines = cur.splitlines(), old_b.splitlines()
                        if c_lines and t_lines:
                            n, best_r, best_i = len(t_lines), 0.0, 0
                            for i in range(max(1, len(c_lines) - n + 1)):
                                r = difflib.SequenceMatcher(None, "\n".join(t_lines), "\n".join(c_lines[i:i + n])).ratio()
                                if r > best_r:
                                    best_r, best_i = r, i
                            if best_r >= 0.35:
                                real_blk = "\n".join(c_lines[max(0, best_i - 1):min(len(c_lines), best_i + n + 2)])
                                hint = f"\n• replace_block: блок не найден (ближайшее совпадение {int(best_r * 100)}%)\nФайл: {rel} (строки ~{best_i + 1}..{best_i + n})\n--- Искали old ---\n{old_b}\n--- Реальный код в файле ---\n{real_blk}"
                        return False, f"Шаг {idx} ({rel}): блок 'old' не найден.{hint}"
                    staged[fp] = cur.replace(old_b, new_b, 1)
                    logs.append(f"✅ replace_block: {rel}")
            elif kind == "insert_after":
                anc = str(act.get("anchor") or "")
                new_b = str(act.get("new") or "")
                if new_b and new_b in cur:
                    logs.append(f"ℹ️ Уже вставлено (идемпотентно): {rel}")
                    continue
                if not anc or anc not in cur:
                    return False, f"Шаг {idx} ({rel}): якорь 'anchor' не найден."
                staged[fp] = cur.replace(anc, anc + "\n" + new_b, 1)
                logs.append(f"✅ insert_after: {rel}")
            elif kind == "py_upsert_method":
                import textwrap
                code_b = textwrap.dedent(str(act.get("code") or act.get("new") or "").rstrip())
                cls_name = str(act.get("class_name") or "").strip()
                m_tree = ast.parse(code_b)
                code_b = textwrap.indent(code_b, "    ") if cls_name else code_b
                fn_node = next((n for n in m_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), None)
                if not fn_node:
                    return False, f"Шаг {idx} ({rel}): не найдено def в 'code'."
                f_tree = ast.parse(cur)
                lines = cur.splitlines()
                target = None
                for node in f_tree.body:
                    if cls_name and isinstance(node, ast.ClassDef) and node.name == cls_name:
                        target = next((m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == fn_node.name), None)
                        if not target:
                            lines.insert(node.end_lineno, code_b)
                            staged[fp] = "\n".join(lines) + "\n"
                            logs.append(f"✅ py_upsert_method (insert): {rel}::{cls_name}.{fn_node.name}")
                            target = "DONE"
                        break
                    elif not cls_name and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_node.name:
                        target = node
                        break
                if target != "DONE":
                    if target is None:
                        lines.append("\n" + code_b)
                        staged[fp] = "\n".join(lines) + "\n"
                        logs.append(f"✅ py_upsert_method (append): {rel}::{fn_node.name}")
                    else:
                        lines[target.lineno - 1 : target.end_lineno] = code_b.splitlines()
                        staged[fp] = "\n".join(lines) + "\n"
                        logs.append(f"✅ py_upsert_method (replace): {rel}::{fn_node.name}")
            else:
                return False, f"Шаг {idx}: неподдерживаемое действие '{kind}'."
        for fp, content in staged.items():
            if fp.suffix == ".py":
                try:
                    ast.parse(content, filename=str(fp))
                except SyntaxError as se:
                    return False, f"Синтаксическая ошибка Python в {fp.name}:{se.lineno}: {se.msg}"
        for fp, content in staged.items():
            self._backup(fp)
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(content, encoding="utf-8")
        return True, "\n".join(logs) or "Изменений не обнаружено."

    def build_ast_map(self, max_files: int = 250, task_hint: str = "", max_chars: int = 0) -> str:
        skip = {".git", "__pycache__", ".codegen_studio", ".ai_index", "dumps", "dist", "venv", ".venv"}
        py_files = [p for p in sorted(self.root.rglob("*.py")) if not any(part in skip for part in p.parts)]
        mod_map = {fp.relative_to(self.root).as_posix()[:-3].replace("/", "."): fp.relative_to(self.root).as_posix() for fp in py_files}
        parsed_trees: Dict[str, ast.Module] = {}
        adj: Dict[str, set] = {}
        for fp in py_files:
            rel = fp.relative_to(self.root).as_posix()
            try:
                tree = ast.parse(fp.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            parsed_trees[rel] = tree
            adj[rel] = set()
            for node in ast.walk(tree):
                imps = [a.name for a in node.names] if isinstance(node, ast.Import) else ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                for name in imps:
                    for mod, dst in mod_map.items():
                        if (name == mod or name.startswith(mod + ".")) and dst != rel:
                            adj[rel].add(dst)
        nodes = list(parsed_trees.keys())
        rank = {n: 1.0 for n in nodes}
        for _ in range(6):
            nxt = {n: 0.15 for n in nodes}
            for src, dsts in adj.items():
                if dsts:
                    share = 0.85 * rank[src] / len(dsts)
                    for d in dsts:
                        if d in nxt:
                            nxt[d] += share
            rank = nxt
        hint_low = (task_hint or "").lower()
        def _score(rel_path: str) -> float:
            sc = rank.get(rel_path, 0.15) + 0.05 * len(adj.get(rel_path, ()))
            stem = Path(rel_path).stem.lower()
            if hint_low and (rel_path.lower() in hint_low or (len(stem) >= 3 and stem in hint_low)):
                sc += 5.0
            return sc
        ordered = sorted(nodes, key=lambda r: (-_score(r), r))[:max_files]
        out: List[str] = []
        used = 0
        omitted = 0
        for rel in ordered:
            tree = parsed_trees[rel]
            items: List[str] = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in node.args.args]
                    items.append(f"def {node.name}({', '.join(args)}) [L{node.lineno}]")
                elif isinstance(node, ast.ClassDef):
                    methods = [m.name for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
                    items.append(f"class {node.name}({', '.join(methods[:12])}) [L{node.lineno}]")
            if not items:
                continue
            blk = f"# {rel}\n  " + "\n  ".join(items)
            if max_chars > 0 and used + len(blk) + 2 > max_chars and out:
                omitted += 1
                continue
            out.append(blk)
            used += len(blk) + 2
        if omitted > 0:
            out.append(f"# ... ещё {omitted} менее связных файлов скрыто по лимиту {max_chars} симв.")
        return "\n\n".join(out)

    def extract_slices(self, raw_request: str) -> Tuple[bool, str]:
        try:
            data = json.loads(raw_request)
        except Exception as exc:
            return False, f"Ошибка JSON запроса срезов: {exc}"
        if not isinstance(data, dict):
            return False, "Ожидался JSON-объект с 'need_slices' или 'need_ast'."
        need_ast = bool(data.get("need_ast"))
        reqs = data.get("need_slices") or data.get("need_context") or []
        if not need_ast and (not isinstance(reqs, list) or not reqs):
            if data.get("need_ast") is False:
                return True, ""
            return False, "Укажите 'need_ast': true или непустой список 'need_slices'."
        merged_ranges: Dict[str, List[Tuple[int, int]]] = {}
        passthrough_reqs: List[dict] = []
        for item in reqs:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("file") or "").strip()
            if not rel:
                continue
            symbols = item.get("symbols") or []
            lr = item.get("lines") or ([item["start_line"], item["end_line"]] if "start_line" in item and "end_line" in item else [])
            if not symbols and isinstance(lr, list) and len(lr) >= 2:
                s_ln, e_ln = max(1, int(lr[0])), max(1, int(lr[1]))
                if e_ln < s_ln:
                    s_ln, e_ln = e_ln, s_ln
                merged_ranges.setdefault(rel, []).append((s_ln, e_ln))
            else:
                passthrough_reqs.append(item)
        norm_reqs: List[dict] = list(passthrough_reqs)
        for rel, spans in merged_ranges.items():
            spans.sort()
            merged: List[List[int]] = []
            for s_ln, e_ln in spans:
                if merged and s_ln <= merged[-1][1] + 5:
                    merged[-1][1] = max(merged[-1][1], e_ln)
                else:
                    merged.append([s_ln, e_ln])
            for s_ln, e_ln in merged:
                norm_reqs.append({"file": rel, "start_line": s_ln, "end_line": e_ln})
        chunks: List[str] = []
        if need_ast:
            ast_limit = int(data.get("ast_max_chars") or data.get("max_chars") or 0)
            ast_hint = str(data.get("task_hint") or "")
            ast_txt = self.build_ast_map(task_hint=ast_hint, max_chars=ast_limit)
            chunks.append(f"=== AST-КАРТА ПРОЕКТА ===\n{ast_txt or '(пусто)'}")
        for item in norm_reqs:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("file") or "").strip()
            if not rel:
                continue
            try:
                fp = self._safe_path(rel)
            except ValueError as ve:
                return False, str(ve)
            if not fp.is_file():
                chunks.append(f"=== {rel} [ФАЙЛ НЕ НАЙДЕН] ===")
                continue
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            symbols = item.get("symbols") or []
            line_range = item.get("lines") or ([item["start_line"], item["end_line"]] if "start_line" in item and "end_line" in item else [])
            if symbols:
                wanted = {str(s).split(".")[-1] for s in symbols}
                try:
                    tree = ast.parse("\n".join(lines))
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in wanted:
                            s_ln = max(1, node.lineno)
                            e_ln = min(len(lines), getattr(node, "end_lineno", s_ln))
                            body = "\n".join(f"{i:4d} | {lines[i-1]}" for i in range(s_ln, e_ln + 1))
                            chunks.append(f"=== {rel} :: {node.name} [L{s_ln}..L{e_ln}] ===\n{body}")
                except Exception as exc:
                    chunks.append(f"=== {rel} [Ошибка AST: {exc}] ===")
            elif isinstance(line_range, list) and len(line_range) >= 2:
                s_ln = max(1, int(line_range[0]))
                e_ln = min(len(lines), int(line_range[1]))
                body = "\n".join(f"{i:4d} | {lines[i-1]}" for i in range(s_ln, e_ln + 1))
                chunks.append(f"=== {rel} [L{s_ln}..L{e_ln}] ===\n{body}")
            else:
                body = "\n".join(f"{i:4d} | {lines[i-1]}" for i in range(1, min(len(lines), 160) + 1))
                chunks.append(f"=== {rel} [L1..L{min(len(lines), 160)}] ===\n{body}")
        return True, "\n\n".join(chunks) or "Срезы не найдены."

    def backup_to_dumps_if_no_git(self, rel_paths: List[str]) -> int:
        import datetime
        import shutil
        root = self.root
        if (root / ".git").exists():
            return 0
        cfg_f = root / ".codegen_studio" / "bunker_settings.json"
        cfg = {"auto_bak_no_git": True, "dumps_dir": "dumps", "max_bak": 30}
        if cfg_f.is_file():
            try:
                cfg.update(json.loads(cfg_f.read_text(encoding="utf-8")))
            except Exception:
                pass
        if not cfg.get("auto_bak_no_git", True):
            return 0
        try:
            dumps_root = self._safe_path(str(cfg.get("dumps_dir") or "dumps"))
        except ValueError:
            dumps_root = self.root / "dumps"
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        saved = 0
        for rel in rel_paths:
            try:
                src = self._safe_path(rel)
                rel_clean = src.relative_to(self.root).as_posix()
            except ValueError:
                continue
            if src.is_file():
                dst = dumps_root / f"bak_{ts}" / f"{rel_clean}.bak"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                saved += 1
        max_bak = max(5, int(cfg.get("max_bak") or 30))
        if dumps_root.is_dir():
            dirs = sorted([d for d in dumps_root.iterdir() if d.is_dir() and d.name.startswith("bak_")])
            for old_d in dirs[:-max_bak]:
                shutil.rmtree(old_d, ignore_errors=True)
        return saved
    def _order_actions(self, actions: List[dict]) -> List[Tuple[int, dict]]:
        indexed = list(enumerate(actions, 1))
        line_ops = []
        other_ops = []
        for idx, act in indexed:
            kind = str(act.get("action") or act.get("type") or "").strip()
            old_b = str(act.get("old") or "")
            if kind == "replace_block" and not old_b and "start_line" in act and "end_line" in act:
                line_ops.append((idx, act))
            else:
                other_ops.append((idx, act))
        line_ops.sort(key=lambda pair: int(pair[1].get("start_line") or 0), reverse=True)
        return line_ops + other_ops

def load_project_rules(project_root, max_chars: int = 8000) -> str:
    root = Path(project_root)
    for fname in (".bunkerrules", "AGENTS.md", ".cursorrules"):
        rf = root / fname
        if rf.is_file():
            try:
                txt = rf.read_text(encoding="utf-8", errors="replace").strip()
                if txt:
                    return txt[:max_chars] if max_chars > 0 else txt
            except Exception:
                pass
    return ""

def get_ast_char_limit(target_chat: str = "") -> int:
    t = (target_chat or "").strip()
    limits = {
        "Google AI (Поиск)": 2400,
        "AIAI.BY": 14000,
        "Grok": 18000,
        "Mistral": 18000,
        "Claude": 25000,
        "ChatGPT": 45000,
        "DeepSeek": 45000,
        "Qwen": 45000,
        "Google Gemini": 45000,
        "Gemini": 45000,
    }
    return limits.get(t, 25000)
