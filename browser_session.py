"""App-managed browser login window for cookies without extensions or paths.

The login window uses a dedicated Chromium profile under data/browser-profile.
Because the user's normal browser profile is never touched, the user can keep
normal Edge/Chrome open while the app reads cookies from its own profile.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from settings import BROWSER_PROFILE_DIR

LOGIN_URL = "https://www.youtube.com/"
_LAST_LOGIN_PROCESS: subprocess.Popen | None = None


def last_login_process() -> subprocess.Popen | None:
    return _LAST_LOGIN_PROCESS


def _browser_candidates() -> list[tuple[str, str, list[str], list[str]]]:
    local = os.environ.get("LOCALAPPDATA", "")
    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    if local:
        edge_paths.append(os.path.join(local, "Microsoft", "Edge", "Application", "msedge.exe"))
        # Chrome is often installed per-user under LOCALAPPDATA.
        chrome_paths.append(os.path.join(local, "Google", "Chrome", "Application", "chrome.exe"))
    return [
        ("edge", "Edge", edge_paths, ["msedge", "microsoft-edge"]),
        ("chrome", "Chrome", chrome_paths, ["chrome", "google-chrome"]),
    ]


class BrowserSessionError(RuntimeError):
    pass


def browser_label(browser_key: str) -> str:
    return {"edge": "Edge", "chrome": "Chrome"}.get(browser_key, browser_key.title())


def browser_executable(browser_key: str) -> str | None:
    """Return the executable for a specific browser key."""
    for key, _label, paths, commands in _browser_candidates():
        if key != browser_key:
            continue
        for path in paths:
            if Path(path).is_file():
                return path
        for command in commands:
            found = shutil.which(command)
            if found:
                return found
    return None


def find_browser() -> tuple[str, str, str] | None:
    """Return (key, label, executable path) for an installed Chromium browser (Edge first)."""
    for key, label, _paths, _commands in _browser_candidates():
        executable = browser_executable(key)
        if executable:
            return key, label, executable
    return None


def is_browser_running(browser_key: str) -> bool:
    """Check whether the browser's process is still alive (Windows tasklist or pgrep)."""
    image = {"chrome": "chrome.exe", "edge": "msedge.exe"}.get(browser_key)
    if not image:
        return False
    if os.name == "nt":
        try:
            output = subprocess.check_output(
                ["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"],
                stderr=subprocess.DEVNULL,
                timeout=6,
            )
        except Exception:
            return False
        text = output.decode("mbcs", errors="ignore").lower()
        return f'"{image}"' in text
    try:
        return subprocess.run(
            ["pgrep", "-x", image[:-4]],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode == 0
    except Exception:
        return False


def open_url_in_browser(browser_key: str, url: str) -> None:
    """Reopen a normal browser window at the app URL."""
    executable = browser_executable(browser_key)
    if not executable:
        raise BrowserSessionError(f"没有找到 {browser_label(browser_key)} 程序")
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    try:
        subprocess.Popen(
            [executable, "--new-window", url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except OSError as exc:
        raise BrowserSessionError(f"重新打开 {browser_label(browser_key)} 失败：{exc}") from exc


def managed_browser() -> tuple[str, str, str]:
    found = find_browser()
    if not found:
        raise BrowserSessionError("没有找到 Edge 或 Chrome，请安装后再用登录窗口，或改用导入 cookies.txt。")
    return found


def managed_profile_dir() -> Path:
    """The Chromium profile directory passed to yt-dlp's browser reader."""
    return BROWSER_PROFILE_DIR / "Default"


def cookie_database_path() -> Path | None:
    base = managed_profile_dir()
    for relative in ("Network/Cookies", "Cookies"):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    return None


def open_login_window(url: str = LOGIN_URL) -> dict:
    """Launch a separate browser window backed by the app's own profile."""
    key, label, executable = managed_browser()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    args = [
        executable,
        f"--user-data-dir={BROWSER_PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-mode",
        "--new-window",
        url,
    ]
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    global _LAST_LOGIN_PROCESS
    try:
        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        _LAST_LOGIN_PROCESS = process
    except OSError as exc:
        raise BrowserSessionError(f"打开 {label} 登录窗口失败：{exc}") from exc
    return {
        "browser": key,
        "label": label,
        "url": url,
        "profile_dir": str(BROWSER_PROFILE_DIR),
        "pid": process.pid,
    }
