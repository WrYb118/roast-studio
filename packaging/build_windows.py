"""Build the portable Windows x64 release artifact.

Usage:
    python packaging/build_windows.py
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "0.1.10"


def run(args: list[str]) -> None:
    print(">", " ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    run([sys.executable, "packaging/fetch_node.py"])
    run([sys.executable, "-m", "PyInstaller", "packaging/hanhua_studio.spec",
         "--noconfirm", "--clean"])

    app_dir = ROOT / "dist" / "汉化工坊"
    if not app_dir.is_dir():
        raise SystemExit(f"build output missing: {app_dir}")

    for name in ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "使用说明.txt"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, app_dir / name)
    docs = ROOT / "docs"
    if docs.is_dir():
        shutil.copytree(docs, app_dir / "docs", dirs_exist_ok=True)
    licenses = ROOT / "LICENSES"
    if licenses.is_dir():
        shutil.copytree(licenses, app_dir / "LICENSES", dirs_exist_ok=True)

    archive = ROOT / "dist" / f"HanhuaStudio-Windows-x64-v{VERSION}.zip"
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6) as zf:
        for path in sorted(app_dir.rglob("*")):
            if path.is_file():
                zf.write(path, Path("汉化工坊") / path.relative_to(app_dir))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum_path = archive.with_suffix(archive.suffix + ".sha256")
    checksum_path.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"release: {archive}")
    print(f"sha256: {digest}")


if __name__ == "__main__":
    main()
