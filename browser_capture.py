"""Capture cookies from the browser that currently shows the app.

A running Chromium browser keeps its cookie SQLite database locked. The safe
way to read that profile without extensions is therefore: arm a watcher, let
the user close the browser, read the now-unlocked profile, save cookies.txt,
then reopen the app in the same browser. The normal browser profile, logins
and tabs are otherwise untouched.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from yt_dlp.cookies import extract_cookies_from_browser

from browser_session import (
    browser_executable,
    browser_has_visible_window,
    browser_label,
    close_browser,
    is_browser_running,
    managed_profile_dir,
    open_url_in_browser,
    terminate_browser_background,
)
from settings import COOKIES_PATH, import_cookies_text

WAIT_FOR_CLOSE_SECONDS = 300
EXTRACT_RETRIES = 24
EXTRACT_RETRY_DELAY = 1.25

_LOCK = threading.Lock()
_STATE: dict = {
    "state": "idle",
    "browser": None,
    "label": "",
    "message": "",
    "updated_at": None,
}
_THREAD: threading.Thread | None = None
_GENERATION = 0
_MANAGED_LOCK = threading.Lock()
_MANAGED_STATE: dict = {
    "state": "idle",
    "browser": None,
    "label": "",
    "message": "",
    "updated_at": None,
}
_MANAGED_THREAD: threading.Thread | None = None
_MANAGED_GENERATION = 0
LOGIN_MARKERS = {
    "YouTube": "LOGIN_INFO",
}


class BrowserCaptureError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _is_current(generation: int) -> bool:
    with _LOCK:
        return generation == _GENERATION


def _set_state(state: str, message: str, browser_key: str | None = None,
               generation: int | None = None) -> bool:
    with _LOCK:
        if generation is not None and generation != _GENERATION:
            return False
        _STATE.update({
            "state": state,
            "browser": browser_key if browser_key is not None else _STATE.get("browser"),
            "label": browser_label(browser_key) if browser_key else _STATE.get("label", ""),
            "message": message,
            "updated_at": _now(),
        })
        return True


def status() -> dict:
    with _LOCK:
        return dict(_STATE)


def cancel_capture() -> dict:
    """Cancel an armed watcher while the page is still open."""
    global _GENERATION
    with _LOCK:
        _GENERATION += 1
        if _STATE.get("state") == "armed":
            _STATE.update({
                "state": "idle",
                "message": "已取消读取浏览器登录状态。",
                "updated_at": _now(),
            })
        return dict(_STATE)


def _set_managed_state(state: str, message: str, browser_key: str | None = None,
                       generation: int | None = None) -> bool:
    with _MANAGED_LOCK:
        if generation is not None and generation != _MANAGED_GENERATION:
            return False
        _MANAGED_STATE.update({
            "state": state,
            "browser": browser_key if browser_key is not None else _MANAGED_STATE.get("browser"),
            "label": browser_label(browser_key) if browser_key else _MANAGED_STATE.get("label", ""),
            "message": message,
            "updated_at": _now(),
        })
        return True


def managed_status() -> dict:
    with _MANAGED_LOCK:
        return dict(_MANAGED_STATE)


def _login_sites(jar) -> list[str]:
    """Return sites with a real login marker, not just anonymous cookies."""
    found: list[str] = []
    for cookie in jar:
        domain = str(getattr(cookie, "domain", "") or "").lower().lstrip(".")
        name = str(getattr(cookie, "name", "") or "")
        if name == LOGIN_MARKERS["YouTube"] and domain.endswith("youtube.com"):
            if "YouTube" not in found:
                found.append("YouTube")
    return found


def _browser_user_data_root(browser_key: str) -> Path | None:
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if not local:
        return None
    if browser_key == "edge":
        return Path(local) / "Microsoft" / "Edge" / "User Data"
    if browser_key == "chrome":
        return Path(local) / "Google" / "Chrome" / "User Data"
    return None


def _app_bound_encryption(browser_key: str) -> bool:
    """Detect Chromium's newer Windows app-bound cookie encryption."""
    root = _browser_user_data_root(browser_key)
    if root is None:
        return False
    try:
        state = json.loads((root / "Local State").read_text(encoding="utf-8"))
        return bool((state.get("os_crypt") or {}).get("app_bound_encrypted_key"))
    except (OSError, ValueError):
        return False


def _profile_paths(browser_key: str) -> list[str]:
    """Return all Chromium profile directories that contain a cookie DB."""
    root = _browser_user_data_root(browser_key)
    if root is None or not root.is_dir():
        return []
    paths: list[str] = []
    try:
        children = sorted(root.iterdir(), key=lambda item: item.name.lower())
    except OSError:
        return []
    for child in children:
        if not child.is_dir():
            continue
        if (child / "Network" / "Cookies").is_file() or (child / "Cookies").is_file():
            paths.append(str(child))
    return paths


def _fatal_cookie_error(text: str) -> bool:
    lower = text.lower()
    return any(part in lower for part in (
        "failed to decrypt with dpapi",
        "app-bound",
    ))


def _login_sites_text(sites: list[str]) -> str:
    detected = " / ".join(sites) if sites else "未检测到"
    missing = [site for site in ("YouTube",) if site not in sites]
    suffix = f"；未检测到 {' / '.join(missing)} 登录" if missing else ""
    return f"已检测到 {detected} 登录{suffix}"


def _persist_cookie_jar(jar, sites: list[str]) -> int:
    count = len(jar)
    COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
    jar.save(str(COOKIES_PATH), ignore_discard=True, ignore_expires=True)
    import_cookies_text(COOKIES_PATH.read_text(encoding="utf-8-sig"))
    return count


def _authenticated_browser_jar(browser_key: str):
    """Read the current profile, falling back to the app's own login profile."""
    errors: list[str] = []
    candidates: list[str | None] = [None]
    candidates.extend(_profile_paths(browser_key))
    candidates.append(str(managed_profile_dir()))
    seen: set[str | None] = set()
    for profile in candidates:
        if profile in seen:
            continue
        seen.add(profile)
        try:
            jar = extract_cookies_from_browser(
                browser_key, profile=profile
            ) if profile else extract_cookies_from_browser(browser_key)
        except Exception as exc:
            errors.append(str(exc))
            continue
        if _login_sites(jar):
            return jar
    if errors:
        raise RuntimeError(errors[-1])
    raise RuntimeError("已读取 cookies，但没有检测到 YouTube 登录信息")


def arm_capture(browser_key: str, app_url: str) -> dict:
    """Start waiting for the browser to close; return the armed status."""
    global _THREAD, _GENERATION
    if browser_key not in ("chrome", "edge"):
        raise BrowserCaptureError("当前浏览器暂不支持这种方式，请使用“打开登录窗口”或“导入 cookies.txt”。")
    if not browser_executable(browser_key):
        raise BrowserCaptureError(f"没有找到 {browser_label(browser_key)} 程序")
    if _app_bound_encryption(browser_key):
        raise BrowserCaptureError(
            f"{browser_label(browser_key)} 新版本启用了应用绑定密码保护，Windows 不允许直接读取当前登录。"
            "请点“打开登录窗口”登录一次，应用会自动保存登录状态。"
        )
    with _LOCK:
        if _STATE.get("state") == "armed" and _THREAD is not None and _THREAD.is_alive():
            raise BrowserCaptureError("已经有一个读取浏览器登录状态的任务在进行，请等它完成。")
        _GENERATION += 1
        generation = _GENERATION
        label = browser_label(browser_key)
        _STATE.update({
            "state": "armed",
            "browser": browser_key,
            "label": label,
            "message": f"正在自动关闭 {label} 并读取登录状态；完成后会自动重新打开页面。",
            "updated_at": _now(),
        })
        thread = threading.Thread(
            target=_watch_and_capture,
            args=(browser_key, app_url, generation),
            daemon=True,
            name=f"capture-{browser_key}",
        )
        _THREAD = thread
        thread.start()
        return dict(_STATE)


def _short_error(exc: Exception) -> str:
    text = " ".join(str(exc).split()).lower()
    if "failed to decrypt with dpapi" in text or "app-bound" in text:
        return "浏览器启用了应用绑定 Cookie 加密，无法直接读取；请改用“打开登录窗口”登录一次"
    if "could not copy chrome cookie database" in text:
        return "浏览器仍在占用 cookie 文件，可能是后台进程还没有退出"
    return " ".join(str(exc).split())[:180] or exc.__class__.__name__


def _reopen(browser_key: str, app_url: str) -> None:
    try:
        open_url_in_browser(browser_key, app_url)
    except Exception:
        pass


def _watch_and_capture(browser_key: str, app_url: str, generation: int) -> None:
    label = browser_label(browser_key)
    # The user explicitly asked to read the current browser login: close all
    # windows/background processes automatically, then read the cookie DB.
    time.sleep(0.9)
    if not _is_current(generation):
        return
    close_browser(browser_key)
    deadline = time.monotonic() + WAIT_FOR_CLOSE_SECONDS
    while time.monotonic() < deadline:
        if not _is_current(generation):
            return
        if not is_browser_running(browser_key):
            break
        if not browser_has_visible_window(browser_key):
            # Chrome/Edge can keep background processes alive after all
            # windows close. The cookie file is still locked by those
            # processes, but we can proceed to read/terminate them instead of
            # waiting the full five-minute window timeout.
            break
        time.sleep(0.55)
    else:
        # The user never closed the browser; the existing page still shows the
        # armed state, so there is no need to open another window.
        _set_state("error", f"等待 {label} 关闭超时。重新点击“读取当前登录”即可再试。",
                   browser_key, generation)
        return

    time.sleep(1.1)  # let Chromium release its SQLite file handles
    last_error = "未知错误"
    for _attempt in range(EXTRACT_RETRIES):
        if not _is_current(generation):
            return
        try:
            jar = _authenticated_browser_jar(browser_key)
            sites = _login_sites(jar)
            count = len(jar)
            COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
            jar.save(str(COOKIES_PATH), ignore_discard=True, ignore_expires=True)
            import_cookies_text(COOKIES_PATH.read_text(encoding="utf-8-sig"))
            if not _set_state(
                "success",
                f"已读取 {label} 的登录状态（{count} 条 cookies；{_login_sites_text(sites)}），已经可以开始任务了。",
                browser_key, generation,
            ):
                return
            time.sleep(0.25)
            if _is_current(generation):
                _reopen(browser_key, app_url)
            return
        except Exception as exc:
            last_error = _short_error(exc)
            if "could not copy chrome cookie database" in str(exc).lower():
                if not browser_has_visible_window(browser_key):
                    terminate_browser_background(browser_key)
            if _fatal_cookie_error(str(exc)):
                break
            time.sleep(EXTRACT_RETRY_DELAY)

    if _set_state(
        "error",
        f"读取 {label} cookies 失败：{last_error}。可以改用“打开登录窗口”或“导入 cookies.txt”。",
        browser_key, generation,
    ):
        time.sleep(0.25)
        _reopen(browser_key, app_url)


def _managed_current(generation: int) -> bool:
    with _MANAGED_LOCK:
        return generation == _MANAGED_GENERATION


def watch_managed_login(browser_key: str, process=None) -> dict:
    """Wait for the app-managed login window to close, then save its cookies."""
    global _MANAGED_THREAD, _MANAGED_GENERATION
    if browser_key not in ("chrome", "edge"):
        raise BrowserCaptureError("当前浏览器暂不支持应用内登录。")
    with _MANAGED_LOCK:
        _MANAGED_GENERATION += 1
        generation = _MANAGED_GENERATION
        label = browser_label(browser_key)
        _MANAGED_STATE.update({
            "state": "waiting",
            "browser": browser_key,
            "label": label,
            "message": f"已打开 {label} 登录窗口。登录 YouTube 后关闭窗口，应用会自动保存登录状态。",
            "updated_at": _now(),
        })
        thread = threading.Thread(
            target=_watch_managed_login,
            args=(browser_key, process, generation),
            daemon=True,
            name=f"managed-cookie-{browser_key}",
        )
        _MANAGED_THREAD = thread
        thread.start()
        return dict(_MANAGED_STATE)


def _watch_managed_login(browser_key: str, process, generation: int) -> None:
    label = browser_label(browser_key)
    if not _managed_current(generation):
        return
    deadline = time.monotonic() + 15 * 60
    if process is not None:
        try:
            remaining = max(1.0, deadline - time.monotonic())
            process.wait(timeout=remaining)
        except Exception:
            if _managed_current(generation):
                _set_managed_state(
                    "error",
                    f"等待 {label} 登录窗口关闭超时。重新打开登录窗口后会自动保存登录状态。",
                    browser_key, generation,
                )
            return
    else:
        # Caller did not provide a process handle; probe until the profile is
        # readable (the browser may be closed shortly after login).
        while time.monotonic() < deadline:
            if not _managed_current(generation):
                return
            try:
                jar = extract_cookies_from_browser(
                    browser_key, profile=str(managed_profile_dir())
                )
                if _login_sites(jar):
                    break
            except Exception:
                pass
            time.sleep(1.5)
        else:
            if _managed_current(generation):
                _set_managed_state(
                    "error",
                    f"等待 {label} 登录窗口关闭超时。重新打开登录窗口后会自动保存登录状态。",
                    browser_key, generation,
                )
            return

    time.sleep(1.1)
    last_error = "未检测到 YouTube 登录信息"
    for _attempt in range(24):
        if not _managed_current(generation):
            return
        try:
            jar = extract_cookies_from_browser(
                browser_key, profile=str(managed_profile_dir())
            )
            sites = _login_sites(jar)
            if not sites:
                # The browser has already closed. Recheck a couple of times,
                # then report that no actual site login was found.
                if _attempt < 3:
                    time.sleep(EXTRACT_RETRY_DELAY)
                    continue
                raise RuntimeError("应用内窗口已关闭，但没有检测到 YouTube 登录信息")
            count = _persist_cookie_jar(jar, sites)
            if not _set_managed_state(
                "success",
                f"已自动保存 {label} 的登录状态（{count} 条 cookies；{_login_sites_text(sites)}），可以直接开始任务了。",
                browser_key, generation,
            ):
                return
            return
        except Exception as exc:
            last_error = _short_error(exc)
            if _fatal_cookie_error(str(exc)):
                break
            time.sleep(EXTRACT_RETRY_DELAY)

    _set_managed_state(
        "error",
        f"自动保存 {label} 登录状态失败：{last_error}。请重新打开登录窗口并确认已登录 YouTube。",
        browser_key, generation,
    )
