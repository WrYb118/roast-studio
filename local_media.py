"""Local video ingestion: burned-in OCR, Whisper ASR, then embedded subtitles."""
from __future__ import annotations

import os
import re
import subprocess
import threading
from pathlib import Path

import imageio_ffmpeg

from asr_segmentation import segment_asr_words, word_cues_to_units
from media import (
    MediaError, cues_to_units, group_cues_to_units, parse_asr_payload, parse_timed_text,
)
from settings import MODELS_DIR

BITMAP_SUBTITLE_CODECS = {
    "hdmv_pgs_subtitle", "pgssub", "dvd_subtitle", "dvb_subtitle",
    "dvb_teletext", "xsub",
}
_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, object] = {}


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe_local_media(path: Path) -> dict:
    if not path.is_file():
        raise MediaError("本地视频文件不存在或已被移动")
    try:
        proc = subprocess.run(
            [_ffmpeg(), "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("读取本地视频信息超时") from exc
    text = proc.stderr or ""
    if not text.strip():
        raise MediaError("ffmpeg 没有返回本地视频信息")
    lower = text.lower()
    if "invalid data found" in lower or "no such file" in lower:
        raise MediaError("这个文件不是可识别的视频或音频，请换一个文件试试")
    duration = 0.0
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if match:
        duration = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
    has_audio = bool(re.search(r"Stream #\d+:\d+[^\n]*: Audio:", text))
    video_width = None
    video_height = None
    dimension_match = re.search(
        r"Stream #\d+:\d+[^\n]*: Video:[^\n]*?(\d{2,5})x(\d{2,5})",
        text,
    )
    if dimension_match:
        video_width = int(dimension_match.group(1))
        video_height = int(dimension_match.group(2))
    subtitles: list[dict] = []
    for line in text.splitlines():
        match = re.search(
            r"Stream #0:(\d+)(?:\[[^\]]*\])?(?:\(([^)]*)\))?(?:\[[^\]]*\])?: Subtitle: ([A-Za-z0-9_]+)",
            line,
        )
        if not match:
            continue
        codec = match.group(3).lower()
        subtitles.append({
            "index": int(match.group(1)),
            "language": (match.group(2) or "").strip(),
            "codec": codec,
            "text_based": codec not in BITMAP_SUBTITLE_CODECS,
        })
    return {
        "duration": round(duration, 3),
        "has_audio": has_audio,
        "subtitles": subtitles,
        "video_width": video_width,
        "video_height": video_height,
    }


def extract_audio_to_wav(input_path: Path, workdir: Path) -> Path:
    wav_path = workdir / "local_audio_16k.wav"
    try:
        proc = subprocess.run(
            [
                _ffmpeg(), "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
                "-i", str(input_path), "-vn", "-sn", "-dn",
                "-ac", "1", "-ar", "16000", str(wav_path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=1200,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("从本地视频提取音频超时") from exc
    if proc.returncode != 0 or not wav_path.exists() or wav_path.stat().st_size < 44:
        detail = (proc.stderr or "").strip().splitlines()
        tail = " / ".join(detail[-2:])[-240:]
        raise MediaError(f"从本地视频提取音频失败：{tail or '未知错误'}")
    return wav_path


def _subtitle_candidates(subtitles: list[dict]) -> list[dict]:
    text_tracks = [track for track in subtitles if track.get("text_based")]
    english = {"en", "eng", "en-us", "en-gb"}
    return sorted(
        text_tracks,
        key=lambda track: (0 if track.get("language", "").lower() in english else 1, track["index"]),
    )


def extract_embedded_subtitle(input_path: Path, track: dict, workdir: Path) -> list[dict] | None:
    """Try to convert one text subtitle stream to srt (then webvtt)."""
    for suffix, codec, fmt in (("srt", "srt", "srt"), ("vtt", "webvtt", "webvtt")):
        output = workdir / f"embedded_{track['index']}.{suffix}"
        if output.exists():
            output.unlink()
        try:
            proc = subprocess.run(
                [
                    _ffmpeg(), "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
                    "-i", str(input_path), "-map", f"0:{track['index']}",
                    "-c:s", codec, "-f", fmt, str(output),
                ],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            continue
        if proc.returncode == 0 and output.exists() and output.stat().st_size > 0:
            cues = parse_timed_text(output)
            if cues:
                return cues
    return None


def _load_whisper_model(model_name: str, log) -> object:
    with _MODEL_LOCK:
        cached = _MODEL_CACHE.get(model_name)
        if cached is not None:
            return cached
        # The surrounding environment may have HF_HUB_OFFLINE=1 for unrelated
        # projects. An imported local video should still be able to fetch its
        # own speech model on first use.
        os.environ["HF_HUB_OFFLINE"] = "0"
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        try:
            import huggingface_hub.constants as hf_constants
            hf_constants.HF_HUB_OFFLINE = False
        except Exception:
            pass
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:
            raise MediaError(f"本地语音识别组件加载失败：{exc}") from exc
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        log(f"正在加载本地语音识别模型 {model_name}（首次使用会自动下载，请稍候）…")
        try:
            model = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
                download_root=str(MODELS_DIR),
            )
        except Exception as exc:
            raise MediaError(f"本地语音识别模型加载失败：{exc}") from exc
        _MODEL_CACHE[model_name] = model
        log("本地语音识别模型已就绪")
        return model


def transcribe_with_local_whisper(wav_path: Path, duration: float, settings: dict, log) -> dict:
    model_name = str(settings.get("local_asr_model") or "small").strip() or "small"
    model = _load_whisper_model(model_name, log)
    log("正在用本地 Whisper 识别语音…")
    try:
        segments, info = model.transcribe(
            str(wav_path),
            vad_filter=True,
            beam_size=5,
            condition_on_previous_text=True,
            word_timestamps=True,
        )
        output: list[dict] = []
        word_output: list[dict] = []
        last_reported = 0.0
        total = float(getattr(info, "duration", 0) or duration or 0)
        for segment in segments:
            text = (segment.text or "").strip()
            if not text:
                continue
            start = float(segment.start)
            end = float(segment.end)
            output.append({"start": start, "end": end, "text": text})
            for word in (getattr(segment, "words", None) or []):
                word_text = str(getattr(word, "word", "") or "").strip()
                word_start = float(getattr(word, "start", 0.0) or 0.0)
                word_end = float(getattr(word, "end", word_start) or word_start)
                if word_text and word_end > word_start:
                    word_output.append({
                        "start": round(word_start, 3),
                        "end": round(word_end, 3),
                        "text": word_text,
                    })
            if end - last_reported >= 30:
                percent = int(min(99, end / total * 100)) if total else 0
                log(f"本地语音识别进度约 {percent}%（{int(end // 60)}:{int(end % 60):02d}）")
                last_reported = end
    except Exception as exc:
        raise MediaError(f"本地语音识别失败：{exc}") from exc
    if not output:
        raise MediaError("本地语音识别没有返回文本")
    language = getattr(info, "language", "") or ""
    log(f"本地语音识别完成：{len(output)} 条片段，检测语言 {language or '未知'}")
    return {
        "segments": output,
        "text": "\n".join(item["text"] for item in output),
        "language": language,
        "words": word_output,
    }


def trim_media_file(file_path: Path, output_path: Path, seconds: float) -> Path:
    """Create a fast stream-copied clip for the first *seconds* of a media file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            _ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(file_path), "-t", f"{float(seconds):.3f}",
            "-map", "0", "-c", "copy", str(output_path),
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300,
    )
    if proc.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 0:
        detail = " / ".join((proc.stderr or "").strip().splitlines()[-2:])[-300:]
        raise MediaError(f"截取前 {int(seconds)} 秒失败：{detail or '未知错误'}")
    return output_path



def fetch_local_source(file_path: Path, workdir: Path, settings: dict, log, transcribe_fn,
                       display_name: str | None = None) -> dict:
    """Ingest an uploaded video/audio file into timed translation units.

    Priority: burned-in subtitle OCR -> audio ASR -> embedded subtitle tracks.
    """
    if not file_path.is_file():
        raise MediaError("本地视频文件不存在或已被移动")
    log("正在检查本地视频的音频与字幕轨道…")
    probe = probe_local_media(file_path)
    duration = float(probe["duration"] or 0)
    display_title = Path(display_name).stem if display_name else file_path.stem
    meta = {
        "title": display_title or "本地视频",
        "uploader": "",
        "duration": duration,
        "description": "",
        "webpage_url": "",
        "thumbnail": "",
        "source_label": "",
        "video_width": probe.get("video_width"),
        "video_height": probe.get("video_height"),
    }
    subtitle_errors: list[str] = []
    ocr_error = ""
    ocr_language_hint = next(
        (
            str(track.get("language") or "").strip()
            for track in (probe.get("subtitles") or [])
            if str(track.get("language") or "").strip()
        ),
        "",
    )

    # 1. Burned-in subtitles are what viewers actually see, so OCR comes first.
    if probe.get("video_width") and probe.get("video_height"):
        try:
            from subtitle_ocr import (
                extract_ocr_subtitles,
                guess_ocr_language,
                merge_progressive_cues,
                ocr_enabled,
                ocr_result_usable,
            )

            if ocr_enabled(settings):
                log("正在尝试 OCR 识别画面内嵌字幕（优先于语音和平台字幕）…")
                ocr_cues = merge_progressive_cues(extract_ocr_subtitles(
                    file_path, workdir, settings, log, duration=duration,
                    language_hint=ocr_language_hint,
                ))
                if ocr_result_usable(ocr_cues, duration):
                    ocr_units = cues_to_units(ocr_cues)
                    if ocr_units:
                        meta["source_label"] = "本地视频 · OCR 画面字幕"
                        log(
                            f"画面字幕 OCR 完成：{len(ocr_cues)} 条字幕，"
                            f"整理为 {len(ocr_units)} 个翻译单元。"
                        )
                        return {
                            "meta": meta,
                            "language": guess_ocr_language(ocr_cues),
                            "source_kind": "local_ocr",
                            "units": ocr_units,
                            "raw_cue_count": len(ocr_cues),
                        }
                log("画面字幕 OCR 结果太少或不可靠，改用语音识别。")
            else:
                log("画面字幕 OCR 已关闭，跳过 OCR，尝试语音识别。")
        except Exception as exc:
            ocr_error = str(exc)
            log(f"画面字幕 OCR 失败（{ocr_error}），改用语音识别。")

    # 2. Speech recognition is the preferred fallback before embedded tracks.
    asr_error = ""
    if probe["has_audio"]:
        try:
            log("正在从本地视频提取音频并准备语音识别…")
            wav_path = extract_audio_to_wav(file_path, workdir)
            payload: dict | None = None
            detected_language = ""
            used_local = False
            try:
                payload = transcribe_with_local_whisper(wav_path, duration, settings, log)
                detected_language = str(payload.get("language") or "")
                used_local = True
            except Exception as exc:
                log(f"本地语音识别失败（{exc}），尝试调用设置里的云端 ASR…", "warning")
                payload = transcribe_fn(wav_path)
                detected_language = str(payload.get("language") or "") if isinstance(payload, dict) else ""
            word_cues = segment_asr_words(
                (payload.get("words") if isinstance(payload, dict) else None) or [],
                duration,
            )
            word_segmented = bool(word_cues)
            if word_cues:
                cues = word_cues
                units = word_cues_to_units(cues)
            else:
                cues = parse_asr_payload(payload, duration)
                units = group_cues_to_units(cues)
            if duration <= 0 and cues:
                duration = max(cue["end"] for cue in cues)
                meta["duration"] = duration
            if not units:
                raise MediaError("语音识别没有得到可用文本")
            source_label = (
                "本地视频 · 语音识别（本地 Whisper）"
                if used_local else "本地视频 · 云端语音识别 ASR"
            )
            if word_segmented:
                source_label += " · 词级时间"
            meta["source_label"] = source_label
            log(
                f"语音识别完成，得到 {len(cues)} 条片段，"
                f"整理为 {len(units)} 个翻译单元"
                + ("（按词级时间戳切分）。" if word_segmented else "。")
            )
            return {
                "meta": meta,
                "language": detected_language,
                "source_kind": "local_asr",
                "units": units,
                "raw_cues": cues,
                "raw_words": (payload.get("words") if isinstance(payload, dict) else []) or [],
                "word_segmented": word_segmented,
                "raw_cue_count": len(cues),
            }
        except Exception as exc:
            asr_error = str(exc)
            log(f"语音识别不可用（{asr_error}），改用内嵌字幕。", "warning")
    else:
        log("本地视频没有音轨，跳过语音识别，尝试提取内嵌字幕。", "warning")

    # 3. Embedded subtitles are the final fallback.
    for track in _subtitle_candidates(probe["subtitles"]):
        log(f"发现内嵌字幕：{track['codec']}（{track.get('language') or '未标语言'}），正在提取…")
        try:
            cues = extract_embedded_subtitle(file_path, track, workdir)
            if not cues:
                raise MediaError("提取结果为空")
            units = cues_to_units(cues)
            if not units:
                raise MediaError("字幕没有可用文本")
            language = track.get("language", "")
            label = "本地视频 · 内嵌字幕" + (f" ({language})" if language else "")
            meta["source_label"] = label
            log(f"已提取 {len(cues)} 条内嵌字幕，整理为 {len(units)} 个翻译单元。")
            return {
                "meta": meta,
                "language": language,
                "source_kind": "local_subtitle",
                "units": units,
                "raw_cue_count": len(cues),
            }
        except Exception as exc:
            subtitle_errors.append(str(exc))
            log(f"这条内嵌字幕提取失败：{exc}")

    details = []
    if ocr_error:
        details.append(f"OCR：{ocr_error}")
    if asr_error:
        details.append(f"语音识别：{asr_error}")
    if subtitle_errors:
        details.append(f"内嵌字幕：{subtitle_errors[-1]}")
    detail = "；".join(details)
    raise MediaError("没有可用的画面字幕、语音识别结果或内嵌字幕" + (f"（{detail}）" if detail else ""))
