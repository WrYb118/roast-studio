"""Video metadata, subtitle acquisition and ASR helpers."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import imageio_ffmpeg
import requests

from asr_segmentation import segment_asr_words, word_cues_to_units
from browser_session import (
    BrowserSessionError,
    cookie_database_path,
    managed_browser,
    managed_profile_dir,
)


class MediaError(RuntimeError):
    pass


def is_bilibili_url(value: str) -> bool:
    try:
        host = (urlparse(str(value)).hostname or "").lower()
    except ValueError:
        return False
    return host.endswith("bilibili.com") or host in {"b23.tv", "bili2233.cn", "b23.wtf"}


def normalize_video_url(url: str) -> str:
    """Canonicalize shared video URLs, including Bilibili short links."""
    cleaned = str(url or "").strip()
    if not cleaned:
        return cleaned
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host in {"b23.tv", "bili2233.cn", "b23.wtf"}:
        try:
            response = requests.get(
                cleaned, allow_redirects=True, timeout=12, stream=True,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            if response.url and response.url != cleaned:
                cleaned = response.url
                parsed = urlparse(cleaned)
                host = (parsed.hostname or "").lower()
            response.close()
        except requests.RequestException:
            pass
    if host.endswith("bilibili.com"):
        # Bilibili share links carry many tracking parameters. Keep only the
        # part selector and timestamp; the BV/av id lives in the path.
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                 if key in {"p", "t", "bvid", "aid"}]
        parsed = parsed._replace(query=urlencode(query))
        cleaned = urlunparse(parsed)
    return cleaned


@lru_cache(maxsize=1)
def find_node_runtime() -> str | None:
    """Locate a JavaScript runtime for yt-dlp's EJS n-challenge solver.

    Without this, YouTube often returns only storyboard images (no video/audio
    formats) even when cookies and subtitles are available.
    """
    candidates: list[str] = []
    for env_name in ("ROAST_NODE_PATH", "YTDLP_NODE_PATH"):
        value = os.environ.get(env_name, "").strip().strip('"')
        if value:
            candidates.append(value)
    # Packaged releases carry node.exe inside the PyInstaller bundle.
    bundle_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for candidate in (
        bundle_dir / "node" / "node.exe",
        bundle_dir / "node.exe",
    ):
        if candidate.is_file():
            candidates.append(str(candidate))
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        # Node bundled with the DeepSeek Harness runtime.
        base = Path(local) / "Programs" / "DeepSeek Harness" / "resources"
        for pattern in (
            "runtime/*/dependencies/node/bin/node.exe",
            "runtime/*/node/bin/node.exe",
            "**/node.exe",
        ):
            try:
                matches = list(base.glob(pattern))
            except OSError:
                matches = []
            if matches:
                candidates.append(str(matches[0]))
                break
    for name in ("node", "node.exe"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    candidates.extend([
        r"C:\Program Files\nodejs\node.exe",
        r"C:\Program Files (x86)\nodejs\node.exe",
    ])
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _run_ytdlp(args: list[str], settings: dict, timeout: int = 240) -> subprocess.CompletedProcess:
    if getattr(sys, "frozen", False):
        # Frozen builds have no Python interpreter; re-enter the application
        # exe in a lightweight yt-dlp helper mode.
        cmd = [sys.executable, "--yt-dlp", "--no-playlist", "--no-warnings"]
    else:
        cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings"]
    node_runtime = find_node_runtime()
    if node_runtime:
        cmd += ["--js-runtimes", f"node:{node_runtime}"]
    cookies = (settings.get("cookies_file") or "").strip()
    cookie_mode = str(settings.get("cookies_mode") or "").strip().lower()
    if not cookie_mode:
        cookie_mode = "file" if cookies else "none"
    # Bilibili public videos do not need an authenticated browser session and
    # should not inherit the YouTube/other-site cookie configuration.
    skip_cookies = any(isinstance(arg, str) and is_bilibili_url(arg) for arg in args)
    if not skip_cookies:
        if cookie_mode == "managed":
            try:
                browser_key, _, _ = managed_browser()
            except BrowserSessionError as exc:
                raise MediaError(str(exc)) from exc
            if cookie_database_path() is None:
                raise MediaError(
                    "还没有应用内登录记录：请到设置 → 视频网站登录，点“打开登录窗口”，"
                    "在弹出的窗口里登录 YouTube 后关闭窗口，再重新运行。"
                )
            cmd += ["--cookies-from-browser", f"{browser_key}:{managed_profile_dir()}"]
        elif cookie_mode in ("edge", "chrome", "firefox"):
            cmd += ["--cookies-from-browser", cookie_mode]
        elif cookie_mode == "file":
            if not cookies:
                raise MediaError("已选择 cookies 文件模式，但还没有导入 cookies.txt，请到设置中重新导入")
            cookie_path = Path(cookies).expanduser()
            if not cookie_path.exists():
                raise MediaError(f"cookies 文件不存在或已被移除：{cookie_path}")
            cmd += ["--cookies", str(cookie_path)]
    cmd += args
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("视频解析超时，来源站点响应太慢或链接不可用") from exc
    if proc.returncode != 0:
        stderr_text = proc.stderr or ""
        stdout_text = proc.stdout or ""
        combined = stderr_text + "\n" + stdout_text
        if "Could not copy Chrome cookie database" in combined:
            if cookie_mode == "managed":
                raise MediaError(
                    "应用内登录窗口还在占用 Cookies。请关闭刚才打开的登录窗口"
                    "（你正常使用的主浏览器可以保持打开），等两秒后重新运行；"
                    "也可以改用“导入 cookies.txt”。"
                )
            if cookie_mode in ("edge", "chrome"):
                browser_name = {"edge": "Edge", "chrome": "Chrome"}[cookie_mode]
                raise MediaError(
                    f"读取 {browser_name} 的 cookies 失败：浏览器正在占用 Cookie 数据库。"
                    f"请完全退出 {browser_name}（包括后台托盘）后再运行，"
                    "或在设置里改用“应用内登录窗口”/“导入 cookies.txt”。"
                )
        if "Sign in to confirm" in combined and ("bot" in combined or "requires authentication" in combined):
            raise MediaError(
                "YouTube 要求登录验证或触发了临时限流。请先等几分钟再试；"
                "仍然出现时，到设置 → 视频网站登录，点“读取当前 Chrome 登录”"
                "刷新登录状态，或导入 cookies.txt。"
            )
        if "Requested format is not available" in combined:
            raise MediaError(
                "这个视频没有可用字幕，而且 yt-dlp 没有拿到可下载的音频格式。"
                "请等一会儿重试；如果持续出现，可以更新 yt-dlp，或换一个提供视频音频格式的来源。"
            )
        detail = (stderr_text or stdout_text or "").strip().splitlines()
        tail = " / ".join(detail[-3:])[-500:]
        raise MediaError(f"yt-dlp 解析失败：{tail or '未知错误'}")
    return proc


def extract_info(url: str, settings: dict) -> dict:
    # Cookies + YouTube sometimes expose only storyboard images while the
    # actual captions still exist. Format selection during metadata-only runs
    # must not block reading subtitles.
    proc = _run_ytdlp(
        ["--dump-single-json", "--skip-download", "--ignore-no-formats-error", url],
        settings, timeout=180,
    )
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MediaError("来源站点没有返回视频信息")
    try:
        info = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise MediaError("解析来源站点返回的视频信息失败")
        try:
            info = json.loads(raw[start:end + 1])
        except json.JSONDecodeError as exc:
            raise MediaError("解析来源站点返回的视频信息失败") from exc
    if not isinstance(info, dict):
        raise MediaError("来源站点返回了意外的视频信息格式")
    if info.get("_type") == "playlist":
        entries = info.get("entries") or []
        if entries:
            info = entries[0]
    # Because metadata extraction passes --ignore-no-formats-error, a bot
    # challenge can leave an rc=0 response with only a fallback title. Detect
    # that case and give the user an actionable message instead of falling
    # through to a confusing ASR step.
    if not (info.get("formats") or info.get("subtitles") or info.get("automatic_captions")):
        stderr_lower = (proc.stderr or "").lower()
        if "sign in to confirm" in stderr_lower or "not a bot" in stderr_lower:
            raise MediaError(
                "YouTube 要求登录验证或触发了临时限流。请先等几分钟再试；"
                "仍然出现时，到设置 → 视频网站登录，点“读取当前 Chrome 登录”"
                "刷新登录状态，或导入 cookies.txt。"
            )
    return info


def _norm_lang(value: str) -> str:
    return (value or "").lower().replace("_", "-")


def _find_language(pool: dict, wanted: str) -> str | None:
    keys = [key for key in pool.keys() if key and key != "live_chat"]
    wanted_norm = _norm_lang(wanted or "en")
    for key in keys:
        if _norm_lang(key) == wanted_norm:
            return key
    for key in keys:
        key_norm = _norm_lang(key)
        if key_norm.startswith(wanted_norm + "-") or wanted_norm.startswith(key_norm + "-"):
            return key
    wanted_base = wanted_norm.split("-")[0]
    for key in keys:
        if _norm_lang(key).split("-")[0] == wanted_base:
            return key
    return None


def _choose_track(info: dict) -> tuple[str | None, str | None]:
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    preferred = info.get("language") or "en"
    for kind, pool in (("manual", manual), ("auto", auto)):
        match = _find_language(pool, preferred)
        if match:
            return kind, match
    for kind, pool in (("manual", manual), ("auto", auto)):
        keys = [key for key in pool.keys() if key and key != "live_chat"]
        if keys:
            return kind, keys[0]
    return None, None


def _clean_subtitle_text(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", text).strip()


def _parse_time(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])
    except (ValueError, IndexError):
        return 0.0


def parse_timed_text(path: Path) -> list[dict]:
    """Parse VTT or SRT into cues with plain text and second timestamps."""
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = raw.splitlines()
    cues: list[dict] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if "-->" not in line:
            i += 1
            continue
        left, right = line.split("-->", 1)
        start = _parse_time(left.strip().split()[0] if left.strip() else "0")
        end_raw = right.strip().split()
        end = _parse_time(end_raw[0] if end_raw else "0")
        i += 1
        body_lines: list[str] = []
        while i < len(lines) and lines[i].strip() and "-->" not in lines[i]:
            body_lines.append(lines[i].strip())
            i += 1
        text = _clean_subtitle_text(" ".join(body_lines))
        if not text:
            continue
        if end <= start:
            end = start + 0.8
        if cues and text == cues[-1]["text"]:
            # Auto-caption tracks often repeat a line as it is being extended.
            cues[-1]["end"] = max(cues[-1]["end"], end)
            continue
        cues.append({"start": start, "end": end, "text": text})
    return cues


def normalize_cue_timeline(cues: list[dict]) -> list[dict]:
    """Sort cues and remove rolling-caption overlaps.

    YouTube auto captions can keep a caption on screen after its last word and
    start the next event before that display window ends. Using the raw
    display duration made successive cues overlap and caused the timing pass
    to clip later cues down to ~0.05s. Word offsets (when available) establish
    the real end; this safety net trims any remaining overlap.
    """
    items: list[dict] = []
    for cue in cues:
        text = _clean_subtitle_text(str(cue.get("text") or ""))
        if not text:
            continue
        try:
            start = max(0.0, float(cue.get("start") or 0.0))
            end = float(cue.get("end") or start)
        except (TypeError, ValueError):
            continue
        if end <= start:
            end = start + 0.2
        items.append({"start": start, "end": end, "text": text})
    items.sort(key=lambda cue: (cue["start"], cue["end"]))
    deduped: list[dict] = []
    for cue in items:
        if deduped and cue["text"] == deduped[-1]["text"]:
            deduped[-1]["end"] = max(deduped[-1]["end"], cue["end"])
            continue
        deduped.append(cue)
    for index in range(len(deduped) - 1):
        current = deduped[index]
        following = deduped[index + 1]
        if current["end"] > following["start"]:
            if following["start"] > current["start"] + 0.10:
                current["end"] = following["start"] - 0.02
            else:
                current["end"] = current["start"] + 0.05
    return deduped


def parse_json3(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    cues: list[dict] = []
    for event in data.get("events") or []:
        segs = event.get("segs") or []
        text = _clean_subtitle_text("".join(seg.get("utf8", "") for seg in segs))
        if not text:
            continue
        start = float(event.get("tStartMs", 0)) / 1000.0
        offsets: list[float] = []
        for seg in segs:
            try:
                value = seg.get("tOffsetMs")
                if value is not None:
                    offsets.append(float(value) / 1000.0)
            except (AttributeError, TypeError, ValueError):
                continue
        if offsets:
            # The last word offset is the real end of speech. dDurationMs is
            # the caption display window and often overlaps the next event.
            end = start + max(offsets) + 0.25
        else:
            duration = float(event.get("dDurationMs", 0)) / 1000.0
            end = start + max(duration, 0.2)
        if cues and text == cues[-1]["text"]:
            cues[-1]["end"] = max(cues[-1]["end"], end)
            continue
        cues.append({"start": start, "end": end, "text": text})
    return normalize_cue_timeline(_dedupe_cues(cues))


def _dedupe_cues(cues: list[dict]) -> list[dict]:
    result: list[dict] = []
    for cue in cues:
        if result:
            prev = result[-1]
            if cue["start"] < prev["start"]:
                continue
            if cue["text"] == prev["text"]:
                prev["end"] = max(prev["end"], cue["end"])
                continue
        result.append(cue)
    return result


def cues_to_units(cues: list[dict]) -> list[dict]:
    """Preserve each source subtitle cue as its own translation unit.

    Used for original subtitle tracks and OCR subtitles so a translated line
    keeps the exact source cue timestamps instead of being redistributed
    inside a larger merged unit.
    """
    cues = normalize_cue_timeline([cue for cue in cues if str(cue.get("text") or "").strip()])
    units: list[dict] = []
    for cue in cues:
        text = re.sub(r"\s+", " ", str(cue.get("text") or "")).strip()
        if not text:
            continue
        start = float(cue["start"])
        end = float(cue["end"])
        units.append({
            "id": f"u{len(units) + 1}",
            "start": start,
            "end": end,
            "text": text,
            "source_cues": [{"start": start, "end": end, "text": text}],
        })
    return units


def group_cues_to_units(cues: list[dict], max_duration: float = 10.0, max_chars: int = 280) -> list[dict]:
    cues = normalize_cue_timeline([cue for cue in cues if cue.get("text")])
    units: list[dict] = []
    current: list[dict] = []

    def flush() -> None:
        nonlocal current
        if not current:
            return
        text = re.sub(r"\s+", " ", " ".join(cue["text"] for cue in current)).strip()
        if text:
            units.append({
                "id": f"u{len(units) + 1}",
                "start": float(current[0]["start"]),
                "end": float(current[-1]["end"]),
                "text": text,
                "source_cues": [
                    {
                        "start": float(cue["start"]),
                        "end": float(cue["end"]),
                        "text": re.sub(r"\s+", " ", cue["text"]).strip(),
                    }
                    for cue in current
                ],
            })
        current = []

    for cue in cues:
        current.append(cue)
        text = " ".join(item["text"] for item in current)
        duration = current[-1]["end"] - current[0]["start"]
        ends_sentence = bool(re.search(r'[.!?。！？…]["\'”’)]*\s*$', text.strip()))
        if (
            (ends_sentence and (len(text) >= 18 or duration >= 2.0))
            or duration >= max_duration
            or len(text) >= max_chars
        ):
            flush()
    flush()
    return units


def download_subtitle_track(url: str, kind: str, lang: str, workdir: Path, settings: dict) -> list[dict]:
    pattern = str(workdir / "source.%(ext)s")
    args = [
        "--skip-download",
        "--ignore-no-formats-error",
        "--sub-langs", lang,
        "--sub-format", "json3/vtt/srt/best",
        "-o", pattern,
    ]
    if kind == "manual":
        args.append("--write-subs")
    else:
        args.append("--write-auto-subs")
    args.append(url)
    # YouTube's timedtext endpoint intermittently answers 429 even when the
    # same player request succeeded. Retry that specific transient failure.
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            _run_ytdlp(args, settings, timeout=240)
            last_error = None
            break
        except Exception as exc:
            last_error = exc
            text = str(exc).lower()
            if "429" not in text and "too many requests" not in text:
                raise
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
    if last_error is not None:
        raise last_error
    files = [p for p in workdir.glob("source*") if p.is_file() and not p.name.endswith(".part")]
    priority = ["json3", "vtt", "srt", "srv3", "srv2", "srv1", "ttml", "xml"]
    chosen = None
    for ext in priority:
        matches = [p for p in files if p.suffix.lower().lstrip(".") == ext]
        if matches:
            chosen = sorted(matches, key=lambda p: p.stat().st_size, reverse=True)[0]
            break
    if not chosen:
        raise MediaError("没有下载到可解析的字幕轨")
    if chosen.suffix.lower() == ".json3":
        cues = parse_json3(chosen)
    elif chosen.suffix.lower() in (".vtt", ".srt"):
        cues = parse_timed_text(chosen)
    else:
        raise MediaError(f"暂不支持解析 {chosen.suffix} 字幕格式")
    if not cues:
        raise MediaError("下载到的字幕轨为空")
    return cues


def download_audio(url: str, workdir: Path, settings: dict,
                   duration_limit: float | None = None) -> Path:
    pattern = str(workdir / "audio.%(ext)s")
    args = [
        "-f", "bestaudio/best",
        "--print", "after_move:filepath",
        "-o", pattern,
    ]
    if duration_limit and duration_limit > 0:
        args += [
            "--download-sections", f"*0-{max(1, int(round(duration_limit)))}",
            "--ffmpeg-location", imageio_ffmpeg.get_ffmpeg_exe(),
        ]
    args.append(url)
    proc = _run_ytdlp(args, settings, timeout=600)
    for line in (proc.stdout or "").splitlines():
        candidate = Path(line.strip())
        if line.strip() and candidate.exists() and candidate.is_file():
            return candidate
    files = [
        p for p in workdir.glob("audio.*")
        if p.is_file() and p.suffix.lower() not in (".part", ".wav")
    ]
    if files:
        return sorted(files, key=lambda p: p.stat().st_size, reverse=True)[0]
    raise MediaError("音频下载失败，未得到音频文件")


def download_video(url: str, workdir: Path, settings: dict,
                   duration_limit: float | None = None) -> Path:
    """Download a merged video+audio file for preview and burned-video export."""
    pattern = str(workdir / "source_video.%(ext)s")
    args = [
        "-f", "bv*+ba/b",
        "--merge-output-format", "mp4",
        "-S", "vcodec:h264,res,acodec:m4a",
        "--concurrent-fragments", "4",
        "--ffmpeg-location", imageio_ffmpeg.get_ffmpeg_exe(),
        "-o", pattern,
        "--print", "after_move:filepath",
    ]
    if duration_limit and duration_limit > 0:
        args += ["--download-sections", f"*0-{max(1, int(round(duration_limit)))}"]
    args.append(url)
    proc = _run_ytdlp(args, settings, timeout=1800)
    for line in (proc.stdout or "").splitlines():
        candidate = Path(line.strip())
        if line.strip() and candidate.exists() and candidate.is_file():
            return candidate
    files = [
        path for path in workdir.glob("source_video.*")
        if path.is_file() and not path.name.endswith((".part", ".ytdl"))
    ]
    if files:
        return sorted(files, key=lambda path: path.stat().st_size, reverse=True)[0]
    raise MediaError("原视频下载失败，未得到视频文件")


def convert_audio_to_wav(audio_path: Path, workdir: Path) -> Path:
    wav_path = workdir / "audio_16k.wav"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_path),
         "-vn", "-ac", "1", "-ar", "16000", str(wav_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0 or not wav_path.exists():
        raise MediaError(f"音频转换失败：{(proc.stderr or '未知错误')[-400:]}")
    return wav_path


def _approx_timed_chunks(text: str, duration: float) -> list[dict]:
    """If an ASR endpoint only returns plain text, distribute it roughly for display."""
    sentences = re.findall(r"[^。！？.!?]+[。！？.!?]*", text) or [text]
    pieces: list[str] = []
    for sentence in sentences:
        sentence = sentence.strip()
        while len(sentence) > 120:
            pieces.append(sentence[:120])
            sentence = sentence[120:]
        if sentence:
            pieces.append(sentence)
    if not pieces:
        return []
    weights = [max(1, len(piece.replace(" ", ""))) for piece in pieces]
    total = sum(weights)
    duration = max(duration, 0.5)
    cursor = 0.0
    cues: list[dict] = []
    for piece, weight in zip(pieces, weights):
        span = duration * weight / total
        cues.append({"start": cursor, "end": cursor + span, "text": piece})
        cursor += span
    return cues


def parse_asr_payload(payload: dict, duration: float | None) -> list[dict]:
    cues: list[dict] = []
    segments = payload.get("segments") if isinstance(payload, dict) else None
    if segments:
        for seg in segments:
            text = _clean_subtitle_text(seg.get("text", ""))
            if not text:
                continue
            start = float(seg.get("start", 0.0) or 0.0)
            end = float(seg.get("end", start + 1.0) or (start + 1.0))
            cues.append({"start": start, "end": end, "text": text})
    if not cues:
        text = _clean_subtitle_text(payload.get("text", "") if isinstance(payload, dict) else "")
        if text:
            cues = _approx_timed_chunks(text, float(duration or max(2.0, len(text) / 14.0)))
    if not cues:
        raise MediaError("ASR 没有返回可用文本")
    return _dedupe_cues(cues)


def fetch_source(url: str, workdir: Path, settings: dict, log, transcribe_fn,
                 video_path: Path | None = None, platform_only: bool = False,
                 limit_seconds: float | None = None) -> dict:
    """Fetch metadata plus a timed source transcript.

    Quick mode: platform subtitle tracks only. Otherwise the priority is:
    burned-in subtitle OCR -> audio ASR -> platform subtitle tracks.
    """
    node_runtime = find_node_runtime()
    if node_runtime:
        log("yt-dlp JavaScript 运行时已启用：node（用于求解 YouTube n 挑战）")
    else:
        log("提示：没有找到 Node.js 运行时，YouTube 可能只返回 storyboard 格式；可设置 ROAST_NODE_PATH 指定 node.exe。", "warning")
    log("正在解析视频信息和字幕列表…")
    if "bilibili.com" in url.lower() or "b23.tv" in url.lower():
        log("识别为 Bilibili 链接；需要登录或高画质时可先在设置里配置 Cookies。")
    info = extract_info(url, settings)
    meta = {
        "title": info.get("title") or "未命名视频",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": float(info.get("duration") or 0.0),
        "description": (info.get("description") or "")[:1000],
        "webpage_url": info.get("webpage_url") or url,
        "thumbnail": info.get("thumbnail") or "",
        "source_label": "",
    }
    limit = max(0.0, float(limit_seconds or 0.0))
    if limit > 0:
        meta["duration"] = min(float(meta.get("duration") or limit), limit)
        log(f"测试模式：只处理前 {int(round(limit))} 秒内容。")
    kind, lang = _choose_track(info)
    def try_track(track_kind: str | None, track_lang: str | None) -> dict | None:
        if not track_kind or not track_lang:
            return None
        log(f"发现{'人工' if track_kind == 'manual' else '自动'}字幕轨：{track_lang}，正在下载…")
        try:
            cues = download_subtitle_track(url, track_kind, track_lang, workdir, settings)
            if limit > 0:
                clipped_cues = []
                for cue in cues:
                    start = float(cue.get("start") or 0.0)
                    end = float(cue.get("end") or start)
                    if start >= limit:
                        continue
                    item = dict(cue)
                    item["end"] = min(end, limit)
                    if item["end"] > start:
                        clipped_cues.append(item)
                cues = clipped_cues
            units = cues_to_units(cues)
            if not units:
                raise MediaError("字幕轨没有可用文本")
            meta["source_label"] = (
                f"{'平台字幕' if track_kind == 'manual' else '平台自动字幕'} · {track_lang}"
            )
            log(f"已获取 {len(cues)} 条原字幕，整理为 {len(units)} 个翻译单元。")
            return {
                "meta": meta,
                "language": track_lang,
                "source_kind": track_kind,
                "units": units,
                "raw_cue_count": len(cues),
            }
        except Exception as exc:
            log(f"字幕轨处理失败：{exc}")
            return None

    # Quick mode: platform subtitle tracks only. No video download, OCR,
    # audio extraction, Whisper or cloud ASR is attempted.
    if platform_only:
        log("快速模式：只读取平台字幕，跳过视频下载、OCR 和 ASR。")
        for candidate_kind, pool in (
            ("manual", info.get("subtitles") or {}),
            ("auto", info.get("automatic_captions") or {}),
        ):
            candidate_lang = _find_language(pool, info.get("language") or "en")
            if not candidate_lang:
                keys = [key for key in pool.keys() if key and key != "live_chat"]
                candidate_lang = keys[0] if keys else None
            if not candidate_lang:
                continue
            result = try_track(candidate_kind, candidate_lang)
            if result:
                return result
        raise MediaError("快速模式只使用平台字幕，但这个视频没有可用的人工或自动字幕")

    # Non-quick mode prioritizes the subtitle stream visually present in the
    # video (OCR), then the spoken content (ASR), then platform subtitle tracks.
    if video_path is not None and video_path.is_file():
        try:
            from subtitle_ocr import (
                extract_ocr_subtitles,
                guess_ocr_language,
                merge_progressive_cues,
                ocr_enabled,
                ocr_result_usable,
            )

            if ocr_enabled(settings):
                log("尝试 OCR 识别画面内嵌字幕，优先匹配画面中实际显示的字幕…")
                ocr_cues = merge_progressive_cues(extract_ocr_subtitles(
                    video_path, workdir, settings, log,
                    duration=float(meta.get("duration") or 0.0),
                    language_hint=lang or info.get("language") or "",
                ))
                if ocr_result_usable(ocr_cues, float(meta.get("duration") or 0.0)):
                    ocr_units = cues_to_units(ocr_cues)
                    if ocr_units:
                        meta["source_label"] = "OCR 画面字幕"
                        log(
                            f"画面字幕 OCR 完成：{len(ocr_cues)} 条字幕，"
                            f"整理为 {len(ocr_units)} 个翻译单元。"
                        )
                        return {
                            "meta": meta,
                            "language": guess_ocr_language(ocr_cues),
                            "source_kind": "ocr",
                            "units": ocr_units,
                            "raw_cue_count": len(ocr_cues),
                        }
                if ocr_cues and not ocr_result_usable(ocr_cues, float(meta.get("duration") or 0.0)):
                    log("画面字幕 OCR 结果不够连续，可能是画面里的网页/标题文字，改用语音识别。")
        except Exception as exc:
            log(f"画面字幕 OCR 失败（{exc}），改用语音识别。")

    log("画面字幕 OCR 不可用，下载音频并准备语音识别…")
    asr_error = ""
    try:
        audio_file = download_audio(url, workdir, settings, duration_limit=limit or None)
        log(f"音频已下载：{audio_file.name}，正在转换格式…")
        wav_path = convert_audio_to_wav(audio_file, workdir)
        log("正在调用语音识别…")
        payload = None
        detected_language = ""
        used_local = False
        try:
            from local_media import transcribe_with_local_whisper

            payload = transcribe_with_local_whisper(wav_path, meta["duration"], settings, log)
            detected_language = payload.get("language", "") or ""
            used_local = True
        except Exception as local_exc:
            log(f"本地语音识别失败（{local_exc}），尝试已配置的云端 ASR…", "warning")
            try:
                payload = transcribe_fn(wav_path)
                detected_language = str(payload.get("language") or "") if isinstance(payload, dict) else ""
            except Exception as cloud_exc:
                raise MediaError(f"本地与云端语音识别都失败：{cloud_exc}") from cloud_exc
        word_cues = segment_asr_words(
            (payload.get("words") if isinstance(payload, dict) else None) or [],
            meta["duration"],
        )
        word_segmented = bool(word_cues)
        if word_cues:
            cues = word_cues
            units = word_cues_to_units(cues)
        else:
            cues = parse_asr_payload(payload, meta["duration"])
            units = group_cues_to_units(cues)
        if not meta["duration"] and cues:
            meta["duration"] = max(cue["end"] for cue in cues)
        if not units:
            raise MediaError("语音识别没有返回可用文本")
        meta["source_label"] = "本地语音识别（Whisper）" if used_local else "云端语音识别 ASR"
        if word_segmented:
            meta["source_label"] += " · 词级时间"
        log(
            f"语音识别完成，得到 {len(cues)} 条时间片段，整理为 {len(units)} 个翻译单元"
            + ("（按词级时间戳切分）。" if word_segmented else "。")
        )
        return {
            "meta": meta,
            "language": detected_language or info.get("language") or "",
            "source_kind": "asr",
            "units": units,
            "raw_cues": cues,
            "raw_words": (payload.get("words") if isinstance(payload, dict) else []) or [],
            "word_segmented": word_segmented,
            "raw_cue_count": len(cues),
        }
    except Exception as exc:
        asr_error = str(exc)
        log(f"语音识别不可用（{asr_error}），改用平台字幕。", "warning")

    # Platform subtitles are the final fallback in non-quick mode.
    if kind == "manual":
        result = try_track(kind, lang)
        if result:
            return result

    auto_pool = info.get("automatic_captions") or {}
    auto_lang = lang if kind == "auto" else _find_language(
        auto_pool, lang or info.get("language") or "en",
    )
    if not auto_lang:
        auto_keys = [key for key in auto_pool.keys() if key and key != "live_chat"]
        auto_lang = auto_keys[0] if auto_keys else None
    result = try_track("auto", auto_lang)
    if result:
        return result

    detail = f"；语音识别：{asr_error}" if asr_error else ""
    raise MediaError("没有可用的画面字幕、语音识别结果或平台字幕" + detail)
