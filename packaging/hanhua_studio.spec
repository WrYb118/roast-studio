# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "static"), "static"),
    (str(ROOT / "samples"), "samples"),
    (str(ROOT / "qwen_aligner_worker.py"), "."),
]
if (ROOT / "vendor" / "node").exists():
    datas.append((str(ROOT / "vendor" / "node"), "node"))

binaries = []
hiddenimports = [
    "multipart",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "anyio._backends._asyncio",
    "h11",
    "httptools",
]
hiddenimports += collect_submodules("uvicorn")

# These packages load models, DLLs or JS assets dynamically; collect all data
# files and binaries so the frozen build behaves like the installed runtime.
for package in (
    "rapidocr",
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "onnxruntime",
    "av",
    "imageio_ffmpeg",
    "jieba",
    "yt_dlp_ejs",
    "yt_dlp",
    "wordninja",
):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    except Exception as exc:  # pragma: no cover - diagnostic for non-standard installs
        print(f"collect_all({package}) failed: {exc}")
        continue
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="汉化工坊",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "icon.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="汉化工坊",
)
