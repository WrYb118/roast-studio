"""Background burned-video rendering with progress polling."""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import imageio_ffmpeg


class VideoExportError(RuntimeError):
    pass


class VideoExportManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._states: dict[str, dict] = {}

    @staticmethod
    def _now() -> str:
        return datetime.now().astimezone().isoformat(timespec="milliseconds")

    def is_rendering(self, job_id: str) -> bool:
        with self._lock:
            return (self._states.get(job_id) or {}).get("status") == "rendering"

    def status(self, job_id: str) -> dict:
        with self._lock:
            state = self._states.get(job_id)
            if state:
                return dict(state)
            return {
                "status": "idle",
                "progress": 0,
                "kind": None,
                "message": "还没有开始生成视频",
                "updated_at": None,
            }

    def invalidate(self, job_id: str, workdir: Path) -> None:
        """Called after subtitle/style edits; remove stale rendered videos."""
        with self._lock:
            state = self._states.get(job_id)
            if state and state.get("status") == "rendering":
                raise VideoExportError("视频正在生成，请等待完成后再修改字幕样式或译文。")
            self._states.pop(job_id, None)
        export_dir = workdir / "exports"
        for name in ("video_zh.mp4", "video_bilingual.mp4",
                     ".video_zh.rendering.mp4", ".video_bilingual.rendering.mp4"):
            try:
                (export_dir / name).unlink(missing_ok=True)
            except OSError:
                pass

    def start(self, job_id: str, workdir: Path, video_path: Path, result: dict,
              kind: str) -> dict:
        if kind not in ("zh", "bilingual"):
            raise VideoExportError("未知的视频导出类型")
        if not video_path.is_file():
            raise VideoExportError("找不到原视频文件，无法生成配字幕视频")
        export_dir = workdir / "exports"
        ass_name = "subtitles_bilingual.ass" if kind == "bilingual" else "subtitles.ass"
        ass_path = export_dir / ass_name
        if not ass_path.is_file():
            raise VideoExportError("字幕样式文件不存在，请重新生成字幕后再试")
        final_path = export_dir / f"video_{kind}.mp4"
        with self._lock:
            state = self._states.get(job_id)
            if state and state.get("status") == "rendering":
                return dict(state)
            if final_path.is_file():
                done = {
                    "status": "done",
                    "progress": 100,
                    "kind": kind,
                    "message": "视频已经生成，可以下载。",
                    "download_url": f"/api/jobs/{job_id}/rendered-video?kind={kind}",
                    "updated_at": self._now(),
                }
                self._states[job_id] = done
                return dict(done)
            state = {
                "status": "rendering",
                "progress": 0,
                "kind": kind,
                "message": "正在合成配字幕视频…",
                "download_url": None,
                "updated_at": self._now(),
            }
            self._states[job_id] = state
        thread = threading.Thread(
            target=self._render,
            args=(job_id, export_dir, video_path, ass_name, final_path, kind,
                  float((result.get("meta") or {}).get("duration") or 0)),
            daemon=True,
            name=f"render-{job_id}",
        )
        thread.start()
        return dict(state)

    def _set(self, job_id: str, **updates) -> None:
        with self._lock:
            state = self._states.get(job_id)
            if state is None:
                return
            state.update(updates)
            state["updated_at"] = self._now()

    def _render(self, job_id: str, export_dir: Path, video_path: Path,
                ass_name: str, final_path: Path, kind: str, duration: float) -> None:
        temp_path = export_dir / f".video_{kind}.rendering.mp4"
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        args = [
            ffmpeg, "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
            "-progress", "pipe:1", "-nostats",
            "-i", str(video_path),
            "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", f"ass={ass_name}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart",
            "-f", "mp4", str(temp_path),
        ]
        tail: list[str] = []
        try:
            temp_path.unlink(missing_ok=True)
            proc = subprocess.Popen(
                args, cwd=str(export_dir), stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                errors="replace", bufsize=1,
            )
            last_progress = 0
            for raw_line in proc.stdout or []:
                line = raw_line.strip()
                if not line:
                    continue
                match = re.match(r"out_time_(?:us|ms)=(\d+)", line)
                if match and duration > 0:
                    seconds = int(match.group(1)) / 1_000_000.0
                    progress = max(0, min(99, int(seconds / duration * 100)))
                    if progress >= last_progress + 2:
                        last_progress = progress
                        self._set(job_id, progress=progress,
                                  message=f"正在合成配字幕视频… {progress}%")
                elif "=" not in line or " " in line:
                    tail.append(line)
                    if len(tail) > 12:
                        del tail[:-12]
            return_code = proc.wait()
            if return_code != 0 or not temp_path.is_file() or temp_path.stat().st_size < 1024:
                detail = " / ".join(tail[-3:])[-400:] or f"ffmpeg 退出码 {return_code}"
                raise RuntimeError(detail)
            os.replace(temp_path, final_path)
            self._set(
                job_id, status="done", progress=100,
                message="视频已生成，可以下载。",
                download_url=f"/api/jobs/{job_id}/rendered-video?kind={kind}",
            )
        except Exception as exc:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._set(
                job_id, status="error", progress=0,
                message=f"视频生成失败：{exc}",
                download_url=None,
            )


video_export = VideoExportManager()
