"""Roast Studio local server: FastAPI API + static workbench."""
from __future__ import annotations

import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
import zipfile
from datetime import datetime
from pathlib import Path

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "--yt-dlp":
    # Frozen builds have no python.exe. The parent process re-enters this exe
    # for each yt-dlp call instead of importing a server in the child.
    from yt_dlp import main as yt_dlp_main

    sys.argv = ["yt-dlp", *sys.argv[2:]]
    yt_dlp_main()
    raise SystemExit(0)

import requests
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import browser_capture
from browser_session import BrowserSessionError, browser_label, last_login_process, open_login_window
from ai_alignment import AIAlignmentError, align_job_timing
from editing import rebuild_after_edit
from jobs import JobManager
from local_media import probe_local_media
from media import normalize_video_url
from pipeline import EXPORT_FORMATS, run_pipeline
from providers import LLMClient
from subtitle_engine import (
    DEFAULT_SUBTITLE_STYLE,
    extend_short_cues,
    layout_for_video,
    normalize_subtitle_style,
    qa_report,
    write_export_files,
)
from video_export import VideoExportError, video_export
from settings import (
    FROZEN,
    STYLE_PRESETS,
    STATIC_DIR,
    UPLOADS_DIR,
    clear_cookies,
    import_cookies_text,
    load_settings,
    public_settings,
    update_settings,
)

APP_VERSION = "0.1.10"
app = FastAPI(title="汉化工坊", version=APP_VERSION, docs_url="/api/docs", redoc_url=None)
manager = JobManager()

EXPORT_FILES = {
    "srt": ("subtitles.srt", "roast.srt", "srt"),
    "bilingual_srt": ("subtitles_bilingual.srt", "roast-bilingual.srt", "srt"),
    "vtt": ("subtitles.vtt", "roast.vtt", "vtt"),
    "ass": ("subtitles.ass", "roast.ass", "ass"),
    "bilingual_ass": ("subtitles_bilingual.ass", "roast-bilingual.ass", "ass"),
}


ALLOWED_UPLOAD_EXTS = {
    ".mp4", ".m4v", ".mkv", ".mov", ".webm", ".avi", ".ts", ".flv",
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus",
}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024 * 1024

_ai_align_lock = threading.Lock()
_ai_aligning_jobs: set[str] = set()


def _is_ai_aligning(job_id: str) -> bool:
    with _ai_align_lock:
        return job_id in _ai_aligning_jobs


def _set_ai_aligning(job_id: str, active: bool) -> None:
    with _ai_align_lock:
        if active:
            _ai_aligning_jobs.add(job_id)
        else:
            _ai_aligning_jobs.discard(job_id)


def _qa_hard_failures(result: dict) -> list[dict]:
    qa = result.get("qa") or {}
    failures = [
        check for check in (qa.get("checks") or [])
        if check.get("key") in ("timeline", "empty", "line_width") and not check.get("passed")
    ]
    if not failures and (qa.get("passed") is False or qa.get("hard_pass") is False):
        failures = [{"label": "质量检查", "detail": "存在硬错误"}]
    return failures


class JobRequest(BaseModel):
    url: str = ""
    demo: bool = False
    style_preset: str = "auto"
    upload_id: str = ""
    quick_mode: bool = False
    limit_seconds: int = 0


class SettingsUpdate(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    review_base_url: str | None = None
    review_api_key: str | None = None
    review_model: str | None = None
    asr_model: str | None = None
    ocr_enabled: str | None = None
    cookies_mode: str | None = None
    clear_api_key: bool = False
    clear_review_api_key: bool = False


class CookiesPayload(BaseModel):
    filename: str = ""
    content: str = ""


class CaptureRequest(BaseModel):
    app_url: str | None = None


class SubtitleStyleUpdate(BaseModel):
    font_family: str | None = None
    font_size: float | None = None
    color: str | None = None
    bold: bool | None = None
    outline: float | None = None
    alignment: str | None = None
    margin_v: float | None = None
    margin_h: float | None = None
    fade_enabled: bool | None = None
    fade_ms: float | None = None


class UnitEdit(BaseModel):
    translation: str = ""


class RenderRequest(BaseModel):
    kind: str = "zh"


@app.get("/api/health")
def health() -> dict:
    settings = load_settings()
    client = LLMClient(settings)
    return {
        "status": "ok",
        "name": "汉化工坊",
        "version": APP_VERSION,
        "configured": client.configured(),
        "model": client.model if client.configured() else "",
        "demo_available": True,
    }


@app.get("/api/settings")
def get_settings() -> dict:
    return public_settings()


@app.post("/api/settings")
def save_settings(update: SettingsUpdate) -> dict:
    patch = update.model_dump(exclude_unset=True)
    base_url = str(patch.get("base_url") or "").strip()
    if base_url and not base_url.startswith(("http://", "https://")):
        base_url = "https://" + base_url
        patch["base_url"] = base_url
    if base_url:
        patch["base_url"] = base_url.rstrip("/")
    review_base_url = str(patch.get("review_base_url") or "").strip()
    if review_base_url and not review_base_url.startswith(("http://", "https://")):
        patch["review_base_url"] = "https://" + review_base_url
    elif review_base_url:
        patch["review_base_url"] = review_base_url.rstrip("/")
    try:
        settings = update_settings(patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return public_settings(settings)


@app.post("/api/cookies")
def upload_cookies(payload: CookiesPayload) -> dict:
    try:
        settings = import_cookies_text(payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存 cookies 文件失败：{exc}") from exc
    return public_settings(settings)


@app.delete("/api/cookies")
def remove_cookies() -> dict:
    return public_settings(clear_cookies())


@app.post("/api/capture-browser")
def capture_browser(request: Request, payload: CaptureRequest | None = None) -> dict:
    """Arm a watcher; after the user closes this browser, its cookies are exported."""
    agent = request.headers.get("user-agent", "")
    if "Edg/" in agent:
        browser_key = "edge"
    elif "Chrome/" in agent:
        browser_key = "chrome"
    else:
        raise HTTPException(
            status_code=400,
            detail="当前浏览器暂不支持这种方式，请使用“打开登录窗口”或“导入 cookies.txt”。",
        )
    app_url = (payload.app_url if payload else None) or str(request.base_url)
    if not app_url.startswith(("http://127.0.0.1", "http://localhost")):
        app_url = str(request.base_url)
    try:
        state = browser_capture.arm_capture(browser_key, app_url)
    except browser_capture.BrowserCaptureError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {**state, "browser": browser_key, "label": browser_label(browser_key)}


@app.get("/api/capture-browser/status")
def capture_browser_status() -> dict:
    return browser_capture.status()


@app.post("/api/capture-browser/cancel")
def cancel_capture_browser() -> dict:
    return browser_capture.cancel_capture()


@app.post("/api/browser-login")
def browser_login() -> dict:
    """Open the app's dedicated browser window so the user can log in visually."""
    try:
        info = open_login_window()
    except BrowserSessionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    settings = update_settings({"cookies_mode": "managed"})
    capture_state = browser_capture.watch_managed_login(
        info["browser"], process=last_login_process()
    )
    return {
        "browser": info["browser"],
        "label": info["label"],
        "url": info["url"],
        "settings": public_settings(settings),
        "capture": capture_state,
    }


@app.get("/api/browser-login/status")
def browser_login_status() -> dict:
    return browser_capture.managed_status()


def _safe_display_name(filename: str) -> str:
    name = Path(filename or "local-video").name.strip().replace("\x00", "")
    if not name:
        name = "local-video"
    if len(name) > 160:
        suffix = Path(name).suffix[:16]
        name = name[:150] + suffix
    return name


def _load_upload(upload_id: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{16}", upload_id or ""):
        raise HTTPException(status_code=400, detail="本地视频标识无效")
    meta_path = UPLOADS_DIR / upload_id / "meta.json"
    if not meta_path.is_file():
        raise HTTPException(status_code=404, detail="没有找到这个本地视频，请重新选择文件")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="本地视频记录损坏，请重新上传") from exc
    path = Path(meta.get("path") or "")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="本地视频文件已丢失，请重新选择文件")
    return meta


@app.post("/api/uploads")
async def upload_local_video(file: UploadFile = File(...)) -> dict:
    original = _safe_display_name(file.filename or "local-video")
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        supported = "MP4 / MKV / MOV / WebM / AVI / MP3 / WAV / M4A / FLAC"
        raise HTTPException(status_code=400, detail=f"不支持这种本地文件格式，请选择常见视频或音频：{supported}")
    upload_id = secrets.token_hex(8)
    folder = UPLOADS_DIR / upload_id
    folder.mkdir(parents=True, exist_ok=False)
    stored = folder / f"source{ext}"
    total = 0
    try:
        with stored.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="本地视频超过 5 GB 上限")
                out.write(chunk)
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"保存本地视频失败：{exc}") from exc
    finally:
        await file.close()
    if total == 0:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=400, detail="上传的本地视频是空文件")
    meta = {
        "id": upload_id,
        "filename": original,
        "path": str(stored.resolve()),
        "size": total,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"upload_id": upload_id, "filename": original, "size": total, "ext": ext}


@app.get("/api/jobs")
def list_jobs() -> dict:
    return {"jobs": manager.list_summaries()}


@app.post("/api/jobs")
def create_job(request: JobRequest) -> dict:
    url = (request.url or "").strip()
    preset = request.style_preset if request.style_preset in STYLE_PRESETS else "auto"
    upload_id = (request.upload_id or "").strip()
    demo = bool(request.demo) or (not upload_id and url.lower() in ("demo", "demo://sample"))
    quick_mode = bool(request.quick_mode)
    limit_seconds = max(0, min(3600, int(request.limit_seconds or 0)))
    if quick_mode and (demo or upload_id):
        raise HTTPException(
            status_code=400,
            detail="快速模式只用于带平台字幕的视频链接；本地视频和演示任务不使用快速模式。",
        )
    input_info: dict
    if demo:
        display_url = "demo://sample"
        input_info = {"type": "demo"}
    elif upload_id:
        meta = _load_upload(upload_id)
        display_url = f"本地视频 · {meta['filename']}"
        input_info = {
            "type": "local",
            "upload_id": upload_id,
            "filename": meta["filename"],
            "path": meta["path"],
        }
        client = LLMClient(load_settings())
        if not client.configured():
            raise HTTPException(
                status_code=400,
                detail="尚未配置翻译模型 API。先点右上角“设置”填写 Key 和模型，或先跑一遍演示。",
            )
    else:
        if not url:
            raise HTTPException(status_code=400, detail="请先粘贴一个视频链接，或者点击“跑一遍演示”")
        if not url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="视频链接需要以 http:// 或 https:// 开头")
        url = normalize_video_url(url)
        client = LLMClient(load_settings())
        if not client.configured():
            raise HTTPException(
                status_code=400,
                detail="尚未配置翻译模型 API。先点右上角“设置”填写 Key 和模型，或先跑一遍演示。",
            )
        display_url = url
        input_info = {"type": "url"}
    job = manager.create_job(
        display_url, preset, demo, input_info=input_info,
        quick_mode=quick_mode, limit_seconds=limit_seconds,
    )
    thread = threading.Thread(
        target=run_pipeline, args=(job["id"], manager),
        daemon=True, name=f"roast-{job['id']}",
    )
    thread.start()
    return job


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    return job


def _job_video_path(job: dict) -> Path | None:
    source = job.get("input") or {}
    if source.get("type") == "local":
        path = Path(source.get("path") or "")
    else:
        path = Path(job.get("video_path") or "")
    return path if path.is_file() else None


def _ensure_video_meta(job: dict, workdir: Path) -> bool:
    """Fill video dimensions for older jobs. Returns True when metadata changed."""
    result = job.get("result") or {}
    meta = result.setdefault("meta", {})
    if meta.get("video_width") and meta.get("video_height"):
        return False
    path = _job_video_path(job)
    if not path:
        return False
    probe = probe_local_media(path)
    if probe.get("video_width") and probe.get("video_height"):
        meta["video_width"] = probe["video_width"]
        meta["video_height"] = probe["video_height"]
        if probe.get("duration"):
            meta["duration"] = max(float(meta.get("duration") or 0), probe["duration"])
        return True
    return False


@app.get("/api/jobs/{job_id}/video")
def get_job_video(job_id: str) -> FileResponse:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if not (job.get("result") or {}).get("video_url"):
        raise HTTPException(status_code=404, detail="这个任务没有可预览的原视频")
    path = _job_video_path(job)
    if not path:
        raise HTTPException(status_code=404, detail="原视频文件已丢失")
    media_type = mimetypes.guess_type(path.name)[0] or "video/mp4"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/jobs/{job_id}/subtitle-style")
def update_subtitle_style(job_id: str, update: SubtitleStyleUpdate) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时不能改字幕样式")
    if video_export.is_rendering(job_id):
        raise HTTPException(status_code=409, detail="视频正在生成，请等待完成后再修改字幕样式")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="AI 对轴正在进行，请等待完成后再修改字幕样式")
    workdir = manager.job_dir(job_id)
    _ensure_video_meta(job, workdir)
    result = job["result"]
    merged = dict(result.get("subtitle_style") or DEFAULT_SUBTITLE_STYLE)
    merged.update(update.model_dump(exclude_unset=True))
    style = normalize_subtitle_style(merged)
    try:
        video_export.invalidate(job_id, workdir)
        result = rebuild_after_edit(job, workdir, style)
    except VideoExportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"更新字幕样式失败：{exc}") from exc
    updated = manager.patch_result(job_id, result)
    return updated or job


@app.post("/api/jobs/{job_id}/units/{unit_id}")
def edit_translation_unit(job_id: str, unit_id: str, edit: UnitEdit) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时不能编辑译文")
    if video_export.is_rendering(job_id):
        raise HTTPException(status_code=409, detail="视频正在生成，请等待完成后再修改译文")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="AI 对轴正在进行，请等待完成后再修改译文")
    text = (edit.translation or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="译文不能为空")
    if len(text) > 4000:
        raise HTTPException(status_code=400, detail="单条译文太长，请拆成更短的句子")
    result = job["result"]
    units = result.get("units") or []
    unit = next((item for item in units if item.get("id") == unit_id), None)
    if unit is None:
        raise HTTPException(status_code=404, detail="没有找到这个字幕段落")
    workdir = manager.job_dir(job_id)
    _ensure_video_meta(job, workdir)
    try:
        video_export.invalidate(job_id, workdir)
        unit["translation"] = text
        unit["manual"] = True
        result = rebuild_after_edit(job, workdir)
    except VideoExportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"应用译文修改失败：{exc}") from exc
    updated = manager.patch_result(job_id, result)
    return updated or job


@app.post("/api/jobs/{job_id}/ai-align")
def ai_align_job(job_id: str) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时不能做 AI 对轴")
    if job.get("demo") or (job.get("result") or {}).get("demo"):
        raise HTTPException(status_code=400, detail="演示样片没有原音频，AI 对轴测试只用于真实视频任务")
    source_kind = str(((job.get("result") or {}).get("source") or {}).get("kind") or "")
    if source_kind in {"manual", "auto", "local_subtitle", "ocr", "local_ocr"}:
        raise HTTPException(
            status_code=400,
            detail="这个任务已有原字幕切换时间，直接使用原字幕对轴，不启用 AI 对轴",
        )
    if video_export.is_rendering(job_id):
        raise HTTPException(status_code=409, detail="视频正在生成，请等待完成后再做 AI 对轴")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="这个任务已经在做 AI 对轴，请等待当前运行完成")
    workdir = manager.job_dir(job_id)
    _set_ai_aligning(job_id, True)
    try:
        manager.log(job_id, "AI 对轴（测试）开始：使用本地 Qwen3-ForcedAligner…")
        try:
            result = align_job_timing(
                job, workdir,
                log=lambda message: manager.log(job_id, message),
            )
            video_export.invalidate(job_id, workdir)
        except AIAlignmentError as exc:
            manager.log(job_id, f"AI 对轴失败：{exc}", "warning")
            raise HTTPException(status_code=400, detail=str(exc)[:800]) from exc
        except VideoExportError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            manager.log(job_id, f"AI 对轴失败：{exc}", "warning")
            raise HTTPException(status_code=500, detail=f"AI 对轴失败：{str(exc)[:700]}") from exc
        updated = manager.patch_result(job_id, result)
        manager.log(job_id, "AI 对轴（测试）已应用；字幕时间来自 Qwen3-ForcedAligner 句级对齐。")
        return updated or job
    finally:
        _set_ai_aligning(job_id, False)


@app.post("/api/jobs/{job_id}/ai-align/revert")
def revert_ai_align(job_id: str) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成")
    if video_export.is_rendering(job_id):
        raise HTTPException(status_code=409, detail="视频正在生成，请等待完成后再恢复默认对轴")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="AI 对轴正在进行，请等待完成后再恢复默认对轴")
    workdir = manager.job_dir(job_id)
    try:
        video_export.invalidate(job_id, workdir)
        result = rebuild_after_edit(job, workdir, (job.get("result") or {}).get("subtitle_style"))
    except VideoExportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"恢复默认对轴失败：{exc}") from exc
    updated = manager.patch_result(job_id, result)
    manager.log(job_id, "已恢复默认对轴（确定性算法）。")
    return updated or job


@app.post("/api/jobs/{job_id}/qa-fix")
def fix_short_cues(job_id: str) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时没有可修复的字幕")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="AI 对轴正在进行，请等待完成后再修复字幕")
    if video_export.is_rendering(job_id):
        raise HTTPException(status_code=409, detail="视频正在生成，请等待完成后再修复字幕")
    workdir = manager.job_dir(job_id)
    result = job["result"]
    meta = result.get("meta") or {}
    cues = [dict(cue) for cue in (result.get("cues") or [])]
    if not cues:
        raise HTTPException(status_code=400, detail="这个任务没有字幕可修复")
    style = normalize_subtitle_style(result.get("subtitle_style") or DEFAULT_SUBTITLE_STYLE)
    width = float(meta.get("video_width") or 1920)
    height = float(meta.get("video_height") or 1080)
    layout = layout_for_video(style, width, height)
    changed = extend_short_cues(cues, layout, meta.get("duration") or None)
    if not changed:
        raise HTTPException(status_code=400, detail="没有可以延长的短字幕：相邻位置没有足够的空档")
    qa = qa_report(cues, result.get("units") or [], layout)
    write_export_files(cues, workdir, style, width, height)
    result.update({
        "cues": cues,
        "qa": qa,
        "layout": layout,
        "qa_fix": {
            "extended_cues": changed,
            "applied_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    })
    try:
        video_export.invalidate(job_id, workdir)
    except VideoExportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    updated = manager.patch_result(job_id, result)
    manager.log(
        job_id,
        f"已延长 {changed} 条过短字幕，质量检查剩余 {len(qa.get('warnings') or [])} 条提示。",
    )
    return updated or job


@app.post("/api/jobs/{job_id}/render-video")
def start_video_render(job_id: str, request: RenderRequest) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时不能生成视频")
    if _is_ai_aligning(job_id):
        raise HTTPException(status_code=409, detail="AI 对轴正在进行，请等待完成后再生成视频")
    hard_failures = _qa_hard_failures(job.get("result") or {})
    if hard_failures:
        detail = "；".join(
            f"{item.get('label', '质量检查')}：{item.get('detail', '未通过')}"
            for item in hard_failures
        )
        raise HTTPException(status_code=409, detail=f"质量检查还有硬错误，先修复再导出视频：{detail}")
    kind = "bilingual" if request.kind == "bilingual" else "zh"
    video_path = _job_video_path(job)
    if not video_path:
        raise HTTPException(status_code=400, detail="这个任务没有原视频文件，无法生成配字幕视频")
    workdir = manager.job_dir(job_id)
    changed = _ensure_video_meta(job, workdir)
    result = job["result"]
    meta = result.get("meta") or {}
    if not (meta.get("video_width") and meta.get("video_height")):
        raise HTTPException(status_code=400, detail="这个任务没有视频画面，无法烧录字幕")
    exports_dir = workdir / "exports"
    if changed or not (exports_dir / "subtitles.ass").is_file() or not (exports_dir / "subtitles_bilingual.ass").is_file():
        try:
            result = rebuild_after_edit(job, workdir)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"生成字幕样式失败：{exc}") from exc
        manager.patch_result(job_id, result)
    try:
        state = video_export.start(job_id, workdir, video_path, result, kind)
    except VideoExportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return state


@app.get("/api/jobs/{job_id}/render-video/status")
def video_render_status(job_id: str) -> dict:
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    return video_export.status(job_id)


@app.get("/api/jobs/{job_id}/rendered-video")
def download_rendered_video(job_id: str, kind: str = "zh") -> FileResponse:
    if kind not in ("zh", "bilingual"):
        raise HTTPException(status_code=400, detail="未知的视频类型")
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    path = manager.job_dir(job_id) / "exports" / f"video_{kind}.mp4"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="配字幕视频还没有生成")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"roast-{job_id}-{kind}.mp4",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/jobs/{job_id}/export")
def export_job(job_id: str, format: str = "srt") -> Response:
    fmt = (format or "").lower()
    if fmt not in EXPORT_FORMATS:
        raise HTTPException(status_code=400, detail="未知的导出格式")
    job = manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="没有找到这个任务")
    if job.get("status") != "done" or not job.get("result"):
        raise HTTPException(status_code=409, detail="任务还没有完成，暂时没有可导出的文件")
    workdir = manager.job_dir(job_id)
    if fmt == "zip":
        hard_failures = _qa_hard_failures(job.get("result") or {})
        if hard_failures:
            detail = "；".join(
                f"{item.get('label', '质量检查')}：{item.get('detail', '未通过')}"
                for item in hard_failures
            )
            raise HTTPException(status_code=409, detail=f"质量检查还有硬错误，先修复再打包导出：{detail}")
        content = _build_zip(workdir, job["result"], job_id)
        return Response(
            content=content,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="roast-{job_id}.zip"'},
        )
    filename, download_name, _extension = EXPORT_FILES[fmt]
    path = workdir / "exports" / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="导出文件不存在，请重新运行任务")
    media_type = "text/plain; charset=utf-8"
    return FileResponse(
        path,
        media_type=media_type,
        filename=download_name,
        headers={"Cache-Control": "no-store"},
    )


def _build_zip(workdir: Path, result: dict, job_id: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for key, (filename, _, _) in EXPORT_FILES.items():
            path = workdir / "exports" / filename
            if path.exists():
                archive.write(path, arcname=filename)
        portable = {k: v for k, v in result.items() if k not in ("exports",)}
        archive.writestr("project.json", json.dumps(portable, ensure_ascii=False, indent=2))
        title = (result.get("meta") or {}).get("title") or job_id
        archive.writestr(
            "README.txt",
            f"汉化工坊导出包\n视频：{title}\n任务：{job_id}\n"
            "包含：纯译文 SRT、双语 SRT、VTT、ASS、双语 ASS、project.json\n",
        )
    return buffer.getvalue()


@app.middleware("http")
async def prevent_stale_static_assets(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _is_hanhua_server(port: int) -> bool:
    try:
        response = requests.get(f"http://127.0.0.1:{port}/api/health", timeout=1.5)
        return response.ok and str(response.json().get("name") or "") == "汉化工坊"
    except (requests.RequestException, ValueError):
        return False


def _pick_port(preferred: int, attempts: int = 20) -> int:
    for port in range(preferred, preferred + attempts):
        if _port_is_open(port):
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"找不到可用端口（尝试 {preferred}–{preferred + attempts - 1}）")


def _package_self_test() -> None:
    """Internal check used by the release smoke test."""
    import av  # noqa: F401
    import ctranslate2  # noqa: F401
    import cv2  # noqa: F401
    import faster_whisper  # noqa: F401
    import imageio_ffmpeg
    import jieba  # noqa: F401
    import onnxruntime  # noqa: F401
    import rapidocr  # noqa: F401
    import tokenizers  # noqa: F401
    import yt_dlp
    import yt_dlp_ejs  # noqa: F401
    from rapidocr import RapidOCR

    RapidOCR()
    ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if not ffmpeg.is_file():
        raise RuntimeError("bundled ffmpeg is missing")
    from media import find_node_runtime

    node = find_node_runtime()
    if not node:
        raise RuntimeError("bundled Node.js runtime is missing")
    subprocess.run([node, "--version"], check=True, timeout=15)
    print(f"self-test ok · yt-dlp {yt_dlp.version.__version__} · ffmpeg {ffmpeg.name}")


if __name__ == "__main__":
    if "--version" in sys.argv:
        print(APP_VERSION)
        raise SystemExit(0)
    if "--self-test" in sys.argv:
        _package_self_test()
        raise SystemExit(0)
    if "--self-test-whisper" in sys.argv:
        from local_media import _load_whisper_model

        _load_whisper_model(
            str(load_settings().get("local_asr_model") or "small"),
            lambda *args, **kwargs: None,
        )
        print("whisper self-test ok")
        raise SystemExit(0)

    import uvicorn

    preferred_port = int(os.environ.get("ROAST_PORT", "8765"))
    port = preferred_port
    if _is_hanhua_server(preferred_port):
        url = f"http://127.0.0.1:{preferred_port}"
        print(f"汉化工坊已经在运行：{url}")
        if FROZEN and "--no-browser" not in sys.argv:
            webbrowser.open(url)
        raise SystemExit(0)
    if _port_is_open(preferred_port):
        port = _pick_port(preferred_port + 1)
    url = f"http://127.0.0.1:{port}"
    print(f"汉化工坊已启动：{url}")
    print("关闭此窗口即可退出程序。")
    if (FROZEN or "--open-browser" in sys.argv) and "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
