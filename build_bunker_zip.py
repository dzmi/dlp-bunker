# -*- coding: utf-8 -*-
"""Сборщик чистого переносимого дистрибутива DLP-Бункера (Микроядро без плагинов)."""
import py_compile
import zipfile
from datetime import datetime
from pathlib import Path

CORE_ITEMS = [
    "LICENSE",
    "main.py",
    "core",
    "ui_core",
    "docs/explanation/02_ARCHITECTURE.md",
]
SKIP_PARTS = {"__pycache__", ".git", ".codegen_studio", ".ai_index", "dumps", "dist", "plugins"}


def build_zip(project_root: str = "") -> Path:
    root = Path(project_root or Path(__file__).resolve().parent).resolve()
    files_to_pack = []

    for rel in CORE_ITEMS:
        p = root / rel
        if p.is_file():
            files_to_pack.append(p)
        elif p.is_dir():
            for sub in sorted(p.rglob("*")):
                if sub.is_file() and not any(part in SKIP_PARTS for part in sub.parts):
                    if sub.suffix != ".pyc":
                        files_to_pack.append(sub)

    for fp in files_to_pack:
        if fp.suffix == ".py":
            py_compile.compile(str(fp), doraise=True)

    dist_dir = root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = dist_dir / f"dlp_bunker_core_{ts}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in files_to_pack:
            arcname = f"dlp_bunker_core/{fp.relative_to(root).as_posix()}"
            zf.write(fp, arcname)
        zf.writestr(
            "dlp_bunker_core/README_RUN.txt",
            "DLP-Бункер (Автономное микроядро)\n"
            "Запуск: python main.py (требуется только стандартный Python 3.10+ с tkinter).\n"
            "Для подключения расширений создайте рядом папку plugins/ и скопируйте туда нужные модули.\n",
        )

    print(f"✅ Чистый дистрибутив собран: {zip_path}")
    print(f"📦 Файлов в архиве: {len(files_to_pack)} | Размер: {zip_path.stat().st_size / 1024:.1f} КБ")
    return zip_path


if __name__ == "__main__":
    build_zip()
