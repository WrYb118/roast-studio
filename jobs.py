"""Job persistence and progress tracking for the local pipeline."""
from __future__ import annotations

import copy
import json
import os
import secrets
import threading
from datetime import datetime
from pathlib import Path

from settings import JOBS_DIR, STAGES


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clock() -> str:
    return datetime.now().strftime("%H:%M:%S")


class JobManager:
    def __init__(self, jobs_dir: Path = JOBS_DIR):
        self.jobs_dir = Path(jobs_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        for directory in self.jobs_dir.iterdir():
            if not directory.is_dir():
                continue
            path = directory / "job.json"
            if not path.exists():
                continue
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(job, dict) or not job.get("id"):
                continue
            if job.get("status") in ("queued", "running"):
                job["status"] = "error"
                job["error"] = "本地服务重启，任务已中断。请重新运行。"
                current = job.get("current_stage")
                for stage in job.get("stages", []):
                    if stage.get("key") == current and stage.get("status") == "running":
                        stage["status"] = "error"
                        stage["detail"] = "服务重启中断"
                job["finished_at"] = _now()
                job["updated_at"] = _now()
                self._write_job_file(job)
            self._jobs[job["id"]] = job

    def _write_job_file(self, job: dict) -> None:
        directory = self.jobs_dir / job["id"]
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "job.json"
        tmp = directory / f"job.json.{secrets.token_hex(3)}.tmp"
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def _save(self, job: dict) -> None:
        job["updated_at"] = _now()
        self._write_job_file(job)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return copy.deepcopy(job) if job else None

    def list_summaries(self, limit: int = 20) -> list[dict]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda item: item.get("created_at", ""), reverse=True)
            summaries = []
            for job in jobs[:limit]:
                done = sum(1 for stage in job.get("stages", []) if stage.get("status") == "done")
                total = len(job.get("stages", [])) or 1
                result = job.get("result") or {}
                summaries.append({
                    "id": job.get("id"),
                    "status": job.get("status"),
                    "demo": job.get("demo", False),
                    "quick_mode": job.get("quick_mode", False),
                    "limit_seconds": job.get("limit_seconds", 0),
                    "url": job.get("url", ""),
                    "style_preset": job.get("style_preset", "auto"),
                    "title": (
                        (result.get("meta") or {}).get("title")
                        or (job.get("input") or {}).get("filename")
                        or job.get("url")
                        or "未命名任务"
                    ),
                    "created_at": job.get("created_at"),
                    "updated_at": job.get("updated_at"),
                    "progress": round(done / total, 2),
                    "current_stage": job.get("current_stage"),
                })
            return summaries

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    def create_job(self, url: str, style_preset: str, demo: bool,
                   input_info: dict | None = None, quick_mode: bool = False,
                   limit_seconds: int = 0) -> dict:
        with self._lock:
            job_id = secrets.token_hex(5)
            if input_info is None:
                input_info = {"type": "demo"} if demo else {"type": "url"}
            job = {
                "id": job_id,
                "status": "queued",
                "url": url,
                "input": dict(input_info),
                "demo": bool(demo),
                "quick_mode": bool(quick_mode),
                "limit_seconds": int(limit_seconds or 0),
                "style_preset": style_preset or "auto",
                "created_at": _now(),
                "updated_at": _now(),
                "started_at": None,
                "finished_at": None,
                "current_stage": None,
                "stages": [
                    {
                        "key": stage["key"],
                        "label": stage["label"],
                        "short": stage.get("short", stage["label"]),
                        "status": "pending",
                        "detail": "等待开始",
                        "started_at": None,
                        "finished_at": None,
                    }
                    for stage in STAGES
                ],
                "logs": [],
                "result": None,
                "error": None,
            }
            self._jobs[job_id] = job
            self.job_dir(job_id).mkdir(parents=True, exist_ok=True)
            self._save(job)
            return copy.deepcopy(job)

    def start_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "running"
            job["started_at"] = _now()
            job["error"] = None
            self._append_log(job, "任务开始")
            self._save(job)

    def stage_start(self, job_id: str, key: str, detail: str = "") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["current_stage"] = key
            for stage in job["stages"]:
                if stage["key"] == key:
                    stage["status"] = "running"
                    stage["started_at"] = _now()
                    stage["finished_at"] = None
                    if detail:
                        stage["detail"] = detail
            self._save(job)

    def stage_done(self, job_id: str, key: str, detail: str = "") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            for stage in job["stages"]:
                if stage["key"] == key:
                    stage["status"] = "done"
                    stage["finished_at"] = _now()
                    if detail:
                        stage["detail"] = detail
            if job.get("current_stage") == key:
                job["current_stage"] = None
            self._save(job)

    def stage_error(self, job_id: str, key: str, detail: str = "") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            for stage in job["stages"]:
                if stage["key"] == key:
                    stage["status"] = "error"
                    stage["finished_at"] = _now()
                    if detail:
                        stage["detail"] = detail[:500]
            job["current_stage"] = key
            self._save(job)

    def set_result(self, job_id: str, result: dict) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["result"] = result
            self._save(job)

    def patch_result(self, job_id: str, updates: dict) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or not isinstance(job.get("result"), dict):
                return None
            job["result"].update(updates)
            self._save(job)
            return copy.deepcopy(job)

    def set_video_path(self, job_id: str, path: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["video_path"] = path
            self._save(job)

    def finish(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "done"
            job["current_stage"] = None
            job["finished_at"] = _now()
            job["error"] = None
            self._append_log(job, "整条流水线完成，可以预览和导出了")
            self._save(job)

    def fail(self, job_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.get("current_stage"):
                for stage in job["stages"]:
                    if stage["key"] == job["current_stage"] and stage["status"] == "running":
                        stage["status"] = "error"
                        stage["finished_at"] = _now()
                        stage["detail"] = error[:300]
            job["status"] = "error"
            job["error"] = error
            job["finished_at"] = _now()
            self._append_log(job, f"遇到了一些问题：{error}", "error")
            self._save(job)

    def log(self, job_id: str, message: str, level: str = "info") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            self._append_log(job, message, level)
            self._save(job)

    def _append_log(self, job: dict, message: str, level: str = "info") -> None:
        logs = job.setdefault("logs", [])
        logs.append({"time": _clock(), "level": level, "message": message})
        if len(logs) > 200:
            del logs[: len(logs) - 200]
