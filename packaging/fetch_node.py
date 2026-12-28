"""Download the official Node.js LTS Windows x64 runtime for the portable package."""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import zipfile
from pathlib import Path

import requests

NODE_VERSION = "v24.21.0"
NODE_ARCHIVE = f"node-{NODE_VERSION}-win-x64.zip"
NODE_URL = f"https://nodejs.org/dist/{NODE_VERSION}/{NODE_ARCHIVE}"
SHASUMS_URL = f"https://nodejs.org/dist/{NODE_VERSION}/SHASUMS256.txt"
ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "vendor" / "node"


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    node_exe = DEST / "node.exe"
    license_file = DEST / "LICENSE"
    if node_exe.is_file() and license_file.is_file():
        print(f"Node runtime already present: {node_exe}")
        return

    print(f"Downloading {NODE_URL}")
    response = requests.get(NODE_URL, timeout=180)
    response.raise_for_status()
    archive_bytes = response.content

    shasums = requests.get(SHASUMS_URL, timeout=30)
    shasums.raise_for_status()
    expected = None
    for line in shasums.text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == NODE_ARCHIVE:
            expected = parts[0].lower()
            break
    if expected:
        actual = hashlib.sha256(archive_bytes).hexdigest().lower()
        if actual != expected:
            raise SystemExit(f"Node archive checksum mismatch: {actual} != {expected}")
        print("SHA256 verified")

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        root_name = f"node-{NODE_VERSION}-win-x64/"
        with archive.open(root_name + "node.exe") as src, open(node_exe, "wb") as dst:
            shutil.copyfileobj(src, dst)
        if root_name + "LICENSE" in archive.namelist():
            with archive.open(root_name + "LICENSE") as src, open(license_file, "wb") as dst:
                shutil.copyfileobj(src, dst)
    print(f"Node runtime ready: {node_exe}")


if __name__ == "__main__":
    main()
