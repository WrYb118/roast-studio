"""Local configuration, paths and shared constants for Roast Studio."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

# Resource files live inside the PyInstaller bundle when frozen; user data stays
# next to the portable executable so it remains writable and easy to back up.
FROZEN = bool(getattr(sys, "frozen", False))
RESOURCE_DIR = (
    Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    if FROZEN else Path(__file__).resolve().parent
)
BASE_DIR = RESOURCE_DIR
STATIC_DIR = BASE_DIR / "static"
SAMPLES_DIR = BASE_DIR / "samples"
DEFAULT_DATA_DIR = (
    Path(sys.executable).resolve().parent / "data"
    if FROZEN else BASE_DIR / "data"
)
# ROAST_DATA_DIR keeps tests and portable runs away from the real job history.
DATA_DIR = Path(os.environ.get("ROAST_DATA_DIR", str(DEFAULT_DATA_DIR))).expanduser()
JOBS_DIR = DATA_DIR / "jobs"
UPLOADS_DIR = DATA_DIR / "uploads"
MODELS_DIR = DATA_DIR / "models"
SETTINGS_PATH = DATA_DIR / "settings.json"
COOKIES_PATH = DATA_DIR / "cookies.txt"
# App-managed Edge/Chrome profile used by the in-app login window.
BROWSER_PROFILE_DIR = DATA_DIR / "browser-profile"
COOKIE_MODES = ("none", "managed", "edge", "chrome", "firefox", "file")
MAX_COOKIE_BYTES = 2 * 1024 * 1024

DEFAULT_SETTINGS = {
    "base_url": "https://api.openai.com/v1",
    "api_key": "",
    "model": "gpt-4o-mini",
    # Optional separate API for quality review (empty = reuse translation API).
    "review_base_url": "",
    "review_api_key": "",
    "review_model": "",
    "asr_model": "whisper-1",
    # Local faster-whisper model used for imported files without subtitles.
    "local_asr_model": "small",
    # Burned-in subtitle OCR before falling back to speech recognition.
    "ocr_enabled": "1",
    # none | managed | edge | chrome | firefox | file
    "cookies_mode": "none",
    "cookies_file": "",
}

# ROAST_* variables override local settings; OPENAI_* only fills an empty field.
ENV_FALLBACKS = {
    "api_key": ("ROAST_API_KEY", "OPENAI_API_KEY"),
    "base_url": ("ROAST_BASE_URL", "OPENAI_BASE_URL"),
    "model": ("ROAST_MODEL", "OPENAI_MODEL"),
    "review_base_url": ("ROAST_REVIEW_BASE_URL",),
    "review_api_key": ("ROAST_REVIEW_API_KEY",),
    "review_model": ("ROAST_REVIEW_MODEL",),
    "asr_model": ("ROAST_ASR_MODEL",),
    "local_asr_model": ("ROAST_LOCAL_ASR_MODEL",),
    "ocr_enabled": ("ROAST_OCR_ENABLED",),
    "cookies_mode": ("ROAST_COOKIES_MODE",),
    "cookies_file": ("ROAST_COOKIES_FILE",),
}

STYLE_PRESETS = {
    "auto": {
        "label": "自动判断",
        "genre": None,
        "register": None,
        "rules": [],
    },
    "tech": {
        "label": "科技解说",
        "genre": "科技解说",
        "register": "清晰、口语化、有节奏",
        "rules": [
            "术语准确，必要时中英并列",
            "句子短，信息密度高",
            "明显生硬时重组英文语序；常见外来表达可保留",
            "避免空泛的网络烂梗",
        ],
    },
    "doc": {
        "label": "纪录片",
        "genre": "纪录片 / 深度叙事",
        "register": "克制、准确、有画面感",
        "rules": [
            "信息完整优先",
            "少用夸张词",
            "在明显生硬处按中文纪录片旁白习惯组织句子；熟悉的直译可保留",
            "保留叙述的节奏和停顿感",
        ],
    },
    "casual": {
        "label": "轻松口语",
        "genre": "轻松解说 / Vlog",
        "register": "自然、亲切、像和朋友聊天",
        "rules": ["口语顺滑，避免翻译腔", "可以适度本地化表达", "不增添原文没有的事实"],
    },
    "news": {
        "label": "新闻报道",
        "genre": "新闻 / 资讯",
        "register": "客观、简洁、正式",
        "rules": [
            "先事实后修饰",
            "机构名、人名、数字保持准确",
            "使用中文新闻书面表达；常见外来表述可保留，不强行本土化",
            "避免情绪化措辞",
        ],
    },
}

STAGES = [
    {"key": "ingest", "label": "解析视频 · 获取原字幕", "short": "获取原字幕"},
    {"key": "understand", "label": "理解内容 · 生成风格档案", "short": "内容理解"},
    {"key": "translate", "label": "AI 翻译", "short": "AI 翻译"},
    {"key": "review", "label": "MQM 诊断与修复", "short": "诊断修复"},
    {"key": "timing", "label": "对轴与断行", "short": "对轴排版"},
    {"key": "qa", "label": "质量检查", "short": "质量检查"},
    {"key": "export", "label": "生成导出文件", "short": "生成导出"},
]


def _stored_settings() -> dict:
    if SETTINGS_PATH.exists():
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def load_settings() -> dict:
    """Return stored + default settings, with optional environment fallback."""
    stored = _stored_settings()
    settings = dict(DEFAULT_SETTINGS)
    for key in DEFAULT_SETTINGS:
        if isinstance(stored.get(key), str):
            settings[key] = stored[key]
    for key, names in ENV_FALLBACKS.items():
        for env_name in names:
            value = os.getenv(env_name, "").strip()
            if not value:
                continue
            # ROAST_* always wins (useful for tests and portable runs).
            # OPENAI_* is only a fallback for a missing local setting.
            if env_name.startswith("ROAST_") or not str(settings.get(key, "")).strip():
                settings[key] = value
            break
    settings["base_url"] = settings["base_url"].rstrip("/")
    settings["review_base_url"] = str(settings.get("review_base_url") or "").rstrip("/")
    mode = str(settings.get("cookies_mode") or "").strip().lower()
    if mode not in COOKIE_MODES:
        mode = "none"
    # Backward compatibility: an explicitly supplied cookies file (env or an
    # older settings.json) becomes file mode when no mode was chosen yet.
    if mode == "none" and not stored.get("cookies_mode") and str(settings.get("cookies_file") or "").strip():
        mode = "file"
    settings["cookies_mode"] = mode
    return settings


def update_settings(patch: dict) -> dict:
    """Persist editable fields. Secrets are never returned by the API."""
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    stored = _stored_settings()
    for key in (
        "base_url", "model", "review_base_url", "review_model", "asr_model",
        "local_asr_model", "ocr_enabled", "cookies_file",
    ):
        if key in patch and patch[key] is not None:
            stored[key] = str(patch[key]).strip()
    stored["base_url"] = (stored.get("base_url") or DEFAULT_SETTINGS["base_url"]).rstrip("/")
    stored["review_base_url"] = str(stored.get("review_base_url") or "").rstrip("/")
    if "cookies_mode" in patch and patch.get("cookies_mode") is not None:
        mode = str(patch["cookies_mode"]).strip().lower()
        if mode not in COOKIE_MODES:
            raise ValueError("未知的 Cookies 模式")
        stored["cookies_mode"] = mode
    if patch.get("clear_api_key"):
        stored["api_key"] = ""
    elif patch.get("api_key"):
        stored["api_key"] = str(patch["api_key"]).strip()
    if patch.get("clear_review_api_key"):
        stored["review_api_key"] = ""
    elif patch.get("review_api_key"):
        stored["review_api_key"] = str(patch["review_api_key"]).strip()
    SETTINGS_PATH.write_text(
        json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return load_settings()


def import_cookies_text(content: str) -> dict:
    """Validate a Netscape cookies.txt body and store it without a path prompt."""
    raw = (content or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not raw.strip():
        raise ValueError("cookies 文件是空的")
    if len(raw.encode("utf-8")) > MAX_COOKIE_BYTES:
        raise ValueError("cookies 文件超过 2 MB，内容可能不对")
    first = next((line.strip() for line in raw.splitlines() if line.strip()), "")
    if raw.lstrip().startswith(("{", "[")) or first.startswith("{"):
        raise ValueError("这是 JSON 格式。请用 Get cookies.txt LOCALLY 导出 Netscape 格式的 cookies.txt")
    cookie_lines = [
        line for line in raw.splitlines()
        if "\t" in line and len(line.split("\t")) >= 7
        and (not line.startswith("#") or line.startswith("#HttpOnly_"))
    ]
    if not cookie_lines:
        raise ValueError("没有识别到 Netscape 格式的 cookie 行，请用 Get cookies.txt LOCALLY 重新导出")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    COOKIES_PATH.write_text(raw.rstrip("\n") + "\n", encoding="utf-8")
    return update_settings({
        "cookies_mode": "file",
        "cookies_file": str(COOKIES_PATH.resolve()),
    })


def clear_cookies() -> dict:
    """Forget the cookie source and remove app-managed cookie data."""
    stored = _stored_settings()
    current = str(stored.get("cookies_file") or "").strip()
    if current:
        try:
            path = Path(current).expanduser().resolve()
            if path == COOKIES_PATH.resolve() and path.exists():
                path.unlink()
        except OSError:
            pass
    # Remove only the profile directory managed by the app, never a user browser.
    try:
        if BROWSER_PROFILE_DIR.exists():
            shutil.rmtree(BROWSER_PROFILE_DIR, ignore_errors=True)
    except OSError:
        pass
    return update_settings({"cookies_mode": "none", "cookies_file": ""})


def public_settings(settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    key = settings.get("api_key", "")
    hint = ""
    if key:
        hint = ("••••" + key[-4:]) if len(key) > 6 else "••••••"
    review_key = settings.get("review_api_key", "")
    review_hint = ""
    if review_key:
        review_hint = ("••••" + review_key[-4:]) if len(review_key) > 6 else "••••••"
    mode = settings.get("cookies_mode", "none")
    cookies_path = str(settings.get("cookies_file") or "").strip()
    try:
        cookie_exists = bool(cookies_path) and Path(cookies_path).expanduser().is_file()
    except OSError:
        cookie_exists = False
    return {
        "base_url": settings.get("base_url", ""),
        "model": settings.get("model", ""),
        "review_base_url": settings.get("review_base_url", ""),
        "review_model": settings.get("review_model", ""),
        "review_api_key_set": bool(review_key),
        "review_api_key_hint": review_hint,
        "asr_model": settings.get("asr_model", ""),
        "local_asr_model": settings.get("local_asr_model", "small"),
        "ocr_enabled": str(settings.get("ocr_enabled", "1")).strip().lower() not in {"0", "false", "off", "no"},
        "cookies_mode": mode,
        "cookies_file_exists": cookie_exists,
        "cookies_file_name": Path(cookies_path).name if cookie_exists else "",
        "api_key_set": bool(key),
        "api_key_hint": hint,
        "configured": bool(key and settings.get("base_url") and settings.get("model")),
        "review_configured": bool(
            (review_key or key)
            and (settings.get("review_base_url") or settings.get("base_url"))
            and (settings.get("review_model") or settings.get("model"))
        ),
        "presets": {k: v["label"] for k, v in STYLE_PRESETS.items()},
    }


def apply_style_preset(style: dict, preset: str) -> dict:
    """Merge a user-selected preset into an AI/derived style profile."""
    preset_data = STYLE_PRESETS.get(preset)
    result = dict(style or {})
    if not preset_data or preset == "auto":
        result.setdefault("preset_label", "自动判断")
        return result
    result["genre"] = preset_data["genre"]
    result["register"] = preset_data["register"]
    merged_rules = []
    for rule in list(preset_data["rules"]) + list(result.get("rules") or []):
        if rule and rule not in merged_rules:
            merged_rules.append(rule)
    result["rules"] = merged_rules[:8]
    result["preset_label"] = preset_data["label"]
    return result
