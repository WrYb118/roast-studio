"""Capture cookies from the browser that currently shows the app.

A running Chromium browser keeps its cookie SQLite database locked. The safe
way to read that profile without extensions is therefore: arm a watcher, let
the user close the browser, read the now-unlocked profile, save cookies.txt,
then reopen the app in the same browser. The normal browser profile, logins
and tabs are otherwise untouched.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime

from yt_dlp.cookies import extract_cookies_from_browser

from browser_session import (
    browser_executable,
    browser_label,
    is_browser_running,
    open_url_in_browser,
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


def arm_capture(browser_key: str, app_url: str) -> dict:
    """Start waiting for the browser to close; return the armed status."""
    global _THREAD, _GENERATION
    if browser_key not in ("chrome", "edge"):
        raise BrowserCaptureError("当前浏览器暂不支持这种方式，请使用“打开登录窗口”或“导入 cookies.txt”。")
    if not browser_executable(browser_key):
        raise BrowserCaptureError(f"没有找到 {browser_label(browser_key)} 程序")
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
            "message": f"等待关闭 {label}；关闭所有 {label} 窗口后会自动读取登录状态并重新打开页面。",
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
    text = " ".join(str(exc).split())
    if "Could not copy Chrome cookie database" in text:
        return "浏览器仍在占用 cookie 文件，可能是后台进程还没有退出"
    return text[:180] or exc.__class__.__name__


def _reopen(browser_key: str, app_url: str) -> None:
    try:
        open_url_in_browser(browser_key, app_url)
    except Exception:
        pass


def _watch_and_capture(browser_key: str, app_url: str, generation: int) -> None:
    label = browser_label(browser_key)
    deadline = time.monotonic() + WAIT_FOR_CLOSE_SECONDS
    while time.monotonic() < deadline:
        if not _is_current(generation):
            return
        if not is_browser_running(browser_key):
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
            jar = extract_cookies_from_browser(browser_key)
            count = len(jar)
            if count == 0:
                raise RuntimeError("没有读取到 cookies，请先在浏览器里登录目标网站")
            COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
            jar.save(str(COOKIES_PATH), ignore_discard=True, ignore_expires=True)
            import_cookies_text(COOKIES_PATH.read_text(encoding="utf-8-sig"))
            if not _set_state(
                "success",
                f"已读取 {label} 的登录状态（{count} 条 cookies），已经可以开始任务了。",
                browser_key, generation,
            ):
                return
            time.sleep(0.25)
            if _is_current(generation):
                _reopen(browser_key, app_url)
            return
        except Exception as exc:
            last_error = _short_error(exc)
            time.sleep(EXTRACT_RETRY_DELAY)

    if _set_state(
        "error",
        f"读取 {label} cookies 失败：{last_error}。可以改用“打开登录窗口”或“导入 cookies.txt”。",
        browser_key, generation,
    ):
        time.sleep(0.25)
        _reopen(browser_key, app_url)
