"""AI-assisted timing prototype using MAW's local Qwen3-ForcedAligner.

The aligner is run in MAW's managed Python runtime (where qwen-asr and torch
are installed). It aligns the *source* transcript to the original audio and
returns word/character timestamps.  Those timestamps are mapped to the target
sentences, and then to the short cue chunks produced by our deterministic
splitter.  This is deliberately a test feature: units whose source/target
sentence counts cannot be mapped fall back to the regular timing pass.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import unicodedata
import wave
from datetime import datetime
from pathlib import Path
from typing import Callable

import imageio_ffmpeg

from subtitle_engine import (
    DEFAULT_SUBTITLE_STYLE,
    build_cues,
    char_count,
    display_width,
    layout_for_video,
    max_cue_width,
    normalize_subtitle_style,
    qa_report,
    split_sentence_chunks,
    split_sentences,
    split_text_chunks,
    write_export_files,
)


class AIAlignmentError(RuntimeError):
    pass


_LANGUAGE_NAMES = {
    "en": "English", "eng": "English", "english": "English",
    "zh": "Chinese", "zho": "Chinese", "chi": "Chinese", "cmn": "Chinese",
    "zh-cn": "Chinese", "zh-hans": "Chinese", "zh-tw": "Chinese", "zh-hant": "Chinese",
    "yue": "Cantonese", "fr": "French", "fra": "French", "fre": "French",
    "de": "German", "deu": "German", "ger": "German",
    "it": "Italian", "ita": "Italian",
    "ja": "Japanese", "jpn": "Japanese",
    "ko": "Korean", "kor": "Korean",
    "pt": "Portuguese", "por": "Portuguese",
    "ru": "Russian", "rus": "Russian",
    "es": "Spanish", "spa": "Spanish",
}


def _local_app_data() -> Path | None:
    value = os.environ.get("LOCALAPPDATA")
    return Path(value) if value else None


def find_maw_python() -> Path:
    candidates: list[Path] = []
    override = os.environ.get("ROAST_QWEN_ALIGNER_PYTHON", "").strip().strip('"')
    if override:
        candidates.append(Path(override))
    local = _local_app_data()
    if local:
        candidates.append(local / "MAW" / "local-runtime" / "python" / "python.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise AIAlignmentError(
        "找不到 MAW 的本地运行环境 python.exe；请先安装 MAW 的本地模型运行环境，"
        "或设置 ROAST_QWEN_ALIGNER_PYTHON。"
    )


def find_aligner_model_dir() -> Path:
    candidates: list[Path] = []
    for env_name in (
        "ROAST_QWEN_ALIGNER_MODEL",
        "ROAST_FORCED_ALIGNER_DIR",
        "ROAST_QWEN_ALIGNER_MODEL_DIR",
    ):
        value = os.environ.get(env_name, "").strip().strip('"')
        if value:
            candidates.append(Path(value))
    local = _local_app_data()
    if local:
        model_cache = local / "MAW" / "model-cache"
        candidates.extend([
            model_cache / "modelscope" / "models" / "Qwen--Qwen3-ForcedAligner-0.6B" / "snapshots" / "master",
            model_cache / "huggingface" / "hub" / "models--Qwen--Qwen3-ForcedAligner-0.6B" / "snapshots",
        ])
    user_home = Path.home()
    candidates.extend([
        user_home / ".cache" / "huggingface" / "hub" / "models--Qwen--Qwen3-ForcedAligner-0.6B" / "snapshots",
        user_home / ".cache" / "modelscope" / "hub" / "models" / "Qwen" / "Qwen3-ForcedAligner-0.6B",
    ])
    for candidate in candidates:
        if not candidate.exists():
            continue
        if candidate.is_dir() and (candidate / "config.json").is_file():
            if (candidate / "model.safetensors").is_file() or list(candidate.glob("*.safetensors")):
                return candidate
        if candidate.is_dir() and candidate.name == "snapshots":
            for snapshot in sorted(candidate.iterdir(), reverse=True):
                if snapshot.is_dir() and (snapshot / "config.json").is_file():
                    if (snapshot / "model.safetensors").is_file() or list(snapshot.glob("*.safetensors")):
                        return snapshot
    raise AIAlignmentError(
        "找不到本地 Qwen3-ForcedAligner 模型；请确认 MAW 已下载 "
        "Qwen/Qwen3-ForcedAligner-0.6B，或设置 ROAST_QWEN_ALIGNER_MODEL 为模型目录。"
    )


def normalize_aligner_language(*candidates: object) -> str:
    for value in candidates:
        text = str(value or "").strip().lower().replace("_", "-")
        if not text:
            continue
        if text in _LANGUAGE_NAMES:
            return _LANGUAGE_NAMES[text]
        base = text.split("-")[0]
        if base in _LANGUAGE_NAMES:
            return _LANGUAGE_NAMES[base]
        if "/" in text:
            base = text.split("/")[0]
            if base in _LANGUAGE_NAMES:
                return _LANGUAGE_NAMES[base]
    raise AIAlignmentError(
        "Qwen3-ForcedAligner 不支持当前源语言；支持中文、英语、粤语、法语、德语、"
        "意大利语、日语、韩语、葡萄牙语、俄语、西班牙语。"
    )


def _find_job_media(job: dict, workdir: Path) -> Path:
    source = job.get("input") or {}
    candidates: list[Path] = []
    if source.get("type") == "local" and source.get("path"):
        candidates.append(Path(source["path"]))
    if job.get("video_path"):
        candidates.append(Path(job["video_path"]))
    candidates.extend([
        workdir / "source_video.mp4",
        workdir / "audio.webm",
        workdir / "audio_16k.wav",
    ])
    for pattern in ("source_video.*", "audio.*", "source.*.mp4"):
        candidates.extend(sorted(workdir.glob(pattern)))
    seen: set[str] = set()
    for candidate in candidates:
        try:
            key = str(candidate.resolve())
        except OSError:
            key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file() and candidate.stat().st_size > 1024:
            return candidate
    raise AIAlignmentError("这个任务没有可用于 AI 对轴的原视频或音频文件。")


def _ensure_align_audio(job: dict, workdir: Path, log: Callable[[str], None]) -> Path:
    media = _find_job_media(job, workdir)
    target = workdir / "ai_align_audio_16k.wav"
    try:
        if target.is_file() and target.stat().st_mtime >= media.stat().st_mtime and target.stat().st_size > 1024:
            return target
    except OSError:
        pass
    log(f"正在从原媒体提取对轴音频：{media.name}")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(media),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0 or not target.is_file():
        detail = (proc.stderr or "ffmpeg 未生成音频").strip()[-400:]
        raise AIAlignmentError(f"提取原视频音频失败：{detail}")
    return target


def _normalize_key(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKC", text or "").casefold()
        if char.isalnum() or char in "'’"
    )


def _source_sentence_spans(source_text: str, tokens: list[dict],
                           unit_start: float, unit_end: float) -> tuple[list[str], list[tuple[float, float] | None]]:
    sentences = split_sentences(source_text)
    keys = [_normalize_key(sentence) for sentence in sentences]
    full_key = "".join(keys)
    sentences_key_ranges: list[tuple[int, int]] = []
    cursor = 0
    for key in keys:
        sentences_key_ranges.append((cursor, cursor + len(key)))
        cursor += len(key)
    anchors: list[tuple[int, int, float, float]] = []
    token_cursor = 0
    for token in tokens:
        token_key = _normalize_key(str(token.get("text") or ""))
        if not token_key:
            continue
        position = full_key.find(token_key, token_cursor)
        if position < 0:
            continue
        try:
            token_start = float(token.get("start") or 0.0)
            token_end = float(token.get("end") or token_start)
        except (TypeError, ValueError):
            continue
        anchors.append((position, position + len(token_key), token_start, token_end))
        token_cursor = position + len(token_key)
    spans: list[tuple[float, float] | None] = []
    for first, last in sentences_key_ranges:
        hits = [anchor for anchor in anchors if anchor[0] < last and anchor[1] > first]
        if not hits:
            spans.append(None)
            continue
        start = max(unit_start, min(anchor[2] for anchor in hits))
        end = min(unit_end, max(anchor[3] for anchor in hits))
        if end <= start:
            spans.append(None)
        else:
            spans.append((start, end))
    return sentences, spans


def _partition_by_weights(item_weights: list[float], group_weights: list[float]) -> list[tuple[int, int]] | None:
    """Partition ordered items into ordered, non-empty groups with similar shares."""
    n = len(item_weights)
    k = len(group_weights)
    if n < k or k <= 0:
        return None
    if k == 1:
        return [(0, n)]
    total_item = sum(item_weights) or 1.0
    total_group = sum(group_weights) or 1.0
    prefix = [0.0]
    for weight in item_weights:
        prefix.append(prefix[-1] + weight)
    inf = float("inf")
    cost = [[inf] * (k + 1) for _ in range(n + 1)]
    previous = [[-1] * (k + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, min(k, i) + 1):
            for i0 in range(j - 1, i):
                if cost[i0][j - 1] == inf:
                    continue
                group_share = (prefix[i] - prefix[i0]) / total_item
                target_share = group_weights[j - 1] / total_group
                value = cost[i0][j - 1] + abs(group_share - target_share)
                if value < cost[i][j]:
                    cost[i][j] = value
                    previous[i][j] = i0
    if cost[n][k] == inf:
        return None
    groups: list[tuple[int, int]] = []
    i, j = n, k
    while j > 0:
        i0 = previous[i][j]
        if i0 < 0:
            return None
        groups.append((i0, i))
        i, j = i0, j - 1
    groups.reverse()
    return groups


def _assign_target_sentence_spans(
    source_sentences: list[str],
    source_spans: list[tuple[float, float] | None],
    target_sentences: list[str],
) -> list[tuple[float, float]] | None:
    source_count = len(source_sentences)
    target_count = len(target_sentences)
    if source_count == 0 or target_count == 0:
        return None
    if any(span is None for span in source_spans):
        return None
    clean_source_spans = [span for span in source_spans if span is not None]
    source_weights = [max(1.0, float(char_count(sentence))) for sentence in source_sentences]
    target_weights = [max(1.0, float(char_count(sentence))) for sentence in target_sentences]
    if source_count == target_count:
        return clean_source_spans
    result: list[tuple[float, float] | None] = [None] * target_count
    if source_count > target_count:
        ranges = _partition_by_weights(source_weights, target_weights)
        if not ranges:
            return None
        for target_index, (first, last) in enumerate(ranges):
            group = [span for span in clean_source_spans[first:last] if span is not None]
            if not group:
                return None
            result[target_index] = (
                min(span[0] for span in group),
                max(span[1] for span in group),
            )
    else:
        ranges = _partition_by_weights(target_weights, source_weights)
        if not ranges:
            return None
        for source_index, (first, last) in enumerate(ranges):
            span = clean_source_spans[source_index]
            if span is None:
                return None
            group_weights = target_weights[first:last]
            total_weight = sum(group_weights) or 1.0
            duration = max(0.02, span[1] - span[0])
            cursor = span[0]
            for target_index in range(first, last):
                piece = duration * target_weights[target_index] / total_weight
                result[target_index] = (cursor, cursor + piece)
                cursor += piece
    if any(span is None for span in result):
        return None
    resolved = [span for span in result if span is not None]
    previous_end = -1.0
    for start, end in resolved:
        if end <= start or start < previous_end - 0.05:
            return None
        previous_end = end
    return resolved


def _tokens_in_span(tokens: list[dict] | None, start: float, end: float) -> list[dict]:
    selected: list[dict] = []
    for token in tokens or []:
        try:
            token_start = float(token.get("start"))
            token_end = float(token.get("end"))
        except (TypeError, ValueError):
            continue
        midpoint = (token_start + token_end) / 2.0
        if midpoint >= start - 0.06 and midpoint <= end + 0.06:
            selected.append({
                "text": str(token.get("text") or ""),
                "start": token_start,
                "end": token_end,
            })
    selected.sort(key=lambda item: (item["start"], item["end"]))
    return selected


def _cue_hints_from_sentence_spans(
    target_sentences: list[str],
    sentence_spans: list[tuple[float, float]],
    cue_width: float,
    gap: float,
    tokens: list[dict] | None = None,
) -> list[dict] | None:
    hints: list[dict] = []
    for sentence, (start, end) in zip(target_sentences, sentence_spans):
        chunks = split_sentence_chunks(sentence, cue_width)
        if not chunks:
            continue
        if len(chunks) > 1:
            sentence_tokens = _tokens_in_span(tokens, start, end)
            # Split at real source-token boundaries, matching the speaker's
            # rhythm instead of dividing the sentence duration evenly.
            if len(sentence_tokens) >= len(chunks):
                token_weights = [
                    max(0.05, float(token["end"]) - float(token["start"]))
                    for token in sentence_tokens
                ]
                chunk_weights = [max(display_width(chunk), 0.5) for chunk in chunks]
                groups = _partition_by_weights(token_weights, chunk_weights)
                if groups:
                    local_hints: list[dict] = []
                    valid = True
                    for first, last in groups:
                        group = sentence_tokens[first:last]
                        if not group:
                            valid = False
                            break
                        hint_start = max(start, float(group[0]["start"]))
                        hint_end = min(end, float(group[-1]["end"]))
                        if hint_end <= hint_start:
                            valid = False
                            break
                        local_hints.append({"start": hint_start, "end": hint_end})
                    if valid:
                        hints.extend(local_hints)
                        continue
        # Fallback for examples without usable word timings: keep the
        # previous proportional split only when token timing is unavailable.
        available = max(0.05, (end - start) - gap * (len(chunks) - 1))
        weights = [max(display_width(chunk), 0.5) for chunk in chunks]
        total_weight = sum(weights) or 1.0
        cursor = start
        for chunk, weight in zip(chunks, weights):
            piece = available * weight / total_weight
            hints.append({"start": cursor, "end": cursor + piece})
            cursor += piece + gap
    return hints or None


def _unit_cue_hints(unit: dict, output: dict, language_name: str,
                    cue_width: float, gap: float) -> list[dict] | None:
    source_text = str(unit.get("source") or "")
    target_text = str(unit.get("translation") or "")
    if not source_text.strip() or not target_text.strip():
        return None
    token_entry = output.get(str(unit.get("id") or ""))
    if not isinstance(token_entry, dict) or token_entry.get("error"):
        return None
    tokens = token_entry.get("tokens")
    if not isinstance(tokens, list) or not tokens:
        return None
    try:
        start = max(0.0, float(unit.get("start") or 0.0))
        end = max(start + 0.05, float(unit.get("end") or start + 0.05))
    except (TypeError, ValueError):
        return None
    slice_start = float(token_entry.get("slice_start") or start)
    # Tokens are relative to the sliced audio; the manifest slices from unit
    # start, so the absolute offset is the reported slice start.
    absolute_tokens = [
        {
            "text": token.get("text", ""),
            "start": slice_start + float(token.get("start") or 0.0),
            "end": slice_start + float(token.get("end") or 0.0),
        }
        for token in tokens
    ]
    source_sentences, source_spans = _source_sentence_spans(source_text, absolute_tokens, start, end)
    target_sentences = split_sentences(target_text)
    sentence_spans = _assign_target_sentence_spans(source_sentences, source_spans, target_sentences)
    if sentence_spans is None:
        return None
    hints = _cue_hints_from_sentence_spans(
        target_sentences, sentence_spans, cue_width, gap, absolute_tokens,
    )
    if not hints:
        return None
    chunks = split_text_chunks(target_text, cue_width)
    if len(hints) != len(chunks):
        return None
    return hints


def alignment_report_summary(report: dict | None) -> str:
    if not isinstance(report, dict):
        return ""
    return (
        f"{report.get('aligned_units', 0)}/{report.get('unit_count', 0)} 段"
        f"句级对齐，{report.get('fallback_units', 0)} 段保留原时间"
    )


def align_job_timing(job: dict, workdir: Path,
                     log: Callable[[str], None] | None = None) -> dict:
    """Run the Qwen aligner and return an updated result dictionary."""
    emit = log or (lambda _message: None)
    result = job.get("result") or {}
    units = result.get("units") or []
    if not units:
        raise AIAlignmentError("任务没有可对轴的翻译单元")
    meta = result.get("meta") or {}
    style = normalize_subtitle_style(result.get("subtitle_style") or DEFAULT_SUBTITLE_STYLE)
    width = float(meta.get("video_width") or 1920)
    height = float(meta.get("video_height") or 1080)
    layout = layout_for_video(style, width, height)
    cue_width = max_cue_width(layout)
    language_name = normalize_aligner_language(
        (result.get("source") or {}).get("language"),
        meta.get("language"),
        "en" if not (result.get("source") or {}).get("language") else "",
    )
    model_dir = find_aligner_model_dir()
    python = find_maw_python()
    worker = Path(__file__).resolve().with_name("qwen_aligner_worker.py")
    if not worker.is_file():
        raise AIAlignmentError("找不到 qwen_aligner_worker.py")
    audio = _ensure_align_audio(job, workdir, emit)
    emit("Qwen3-ForcedAligner 模型已找到，正在加载并对齐原声文本（测试版，CPU 可能需要几十秒）…")
    audio_units = []
    for index, unit in enumerate(units):
        try:
            start = max(0.0, float(unit.get("start") or 0.0))
            end = float(unit.get("end") or start)
        except (TypeError, ValueError):
            continue
        if end <= start or not str(unit.get("source") or "").strip():
            continue
        audio_units.append({
            "id": str(unit.get("id") or f"u{index + 1}"),
            "start": start,
            "end": end,
            "text": str(unit.get("source") or ""),
        })
    if not audio_units:
        raise AIAlignmentError("没有可用于对齐的有效原文段落")
    manifest_path = workdir / "ai_align_manifest.json"
    output_path = workdir / "ai_align_tokens.json"
    manifest_path.write_text(json.dumps({
        "audio": str(audio),
        "language": language_name,
        "units": audio_units,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    device = os.environ.get("ROAST_QWEN_ALIGNER_DEVICE", "cpu").strip() or "cpu"
    cmd = [
        str(python), str(worker),
        "--manifest", str(manifest_path),
        "--output", str(output_path),
        "--model-path", str(model_dir),
        "--device", device,
    ]
    started = time.time()
    proc = subprocess.run(
        cmd, cwd=str(Path(__file__).resolve().parent), env=env,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=1800,
    )
    if proc.returncode != 0 or not output_path.is_file():
        detail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-800:]
        raise AIAlignmentError(f"Qwen3-ForcedAligner 执行失败：{detail or 'worker 未返回结果'}")
    try:
        aligned = json.loads(output_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AIAlignmentError(f"读取 Qwen 对轴结果失败：{exc}") from exc

    unit_inputs = [
        {
            "id": unit["id"],
            "start": float(unit.get("start") or 0.0),
            "end": float(unit.get("end") or 0.0),
            "text": str(unit.get("source") or ""),
        }
        for unit in units
    ]
    final_map = {str(unit["id"]): str(unit.get("translation") or "") for unit in units}
    hints: dict[str, list[dict]] = {}
    fallback = 0
    warnings: list[str] = []
    for unit in units:
        unit_id = str(unit.get("id") or "")
        hint = _unit_cue_hints(unit, aligned, language_name, cue_width, float(layout["gap"]))
        if hint:
            hints[unit_id] = hint
        else:
            fallback += 1
            token_entry = aligned.get(unit_id)
            if isinstance(token_entry, dict) and token_entry.get("error"):
                warnings.append(f"{unit_id}: {token_entry.get('error')}")
            else:
                warnings.append(f"{unit_id}: 源句与译文句无法稳定对应，保留原对轴")
    if not hints:
        raise AIAlignmentError(
            "Qwen3-ForcedAligner 没有返回可用对齐结果；"
            "可能原视频没有音频轨道、源语言不支持或句子切分无法对应。"
        )
    cues = build_cues(
        unit_inputs, final_map, layout, meta.get("duration") or None,
        unit_cue_times=hints,
    )
    qa = qa_report(cues, unit_inputs, layout)
    write_export_files(cues, workdir, style, width, height)
    report = {
        "model": "Qwen3-ForcedAligner-0.6B",
        "mode": "source-sentence-word-timing",
        "language": language_name,
        "device": aligned.get("_meta", {}).get("device", device),
        "unit_count": len(units),
        "aligned_units": len(hints),
        "fallback_units": fallback,
        "cue_count": len(cues),
        "processing_seconds": round(time.time() - started, 1),
        "applied_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "warnings": warnings[:20],
    }
    emit(
        f"AI 对轴完成：{report['aligned_units']}/{report['unit_count']} 段完成句级对齐，"
        f"{report['fallback_units']} 段保留原时间，共 {len(cues)} 条字幕。"
    )
    result.update({
        "cues": cues,
        "qa": qa,
        "layout": layout,
        "subtitle_style": style,
        "ai_alignment": report,
    })
    return result
