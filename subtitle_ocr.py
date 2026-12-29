"""OCR for subtitles burned into the video picture (画面字幕 / 硬字幕).

The extractor works on sampled video frames, OCRs a likely subtitle band,
deduplicates frame-level text into cues, and returns timed source cues. It
never uses the audio track; callers fall back to embedded text subtitles or
ASR when no reliable burned-in subtitles are found.
"""
from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import threading
import unicodedata
from pathlib import Path

import imageio_ffmpeg

from media import MediaError

# Keep OCR cost bounded for long videos while still giving short clips
# enough temporal resolution to reconstruct subtitle changes.
# Coarse pass optimized for ±50 ms final boundaries. With a 0.8 s coarse
# bracket, three binary probes narrow it to 100 ms and the midpoint gives
# ±50 ms. 1.25 fps is the lowest rate that still needs only three probes;
# slightly higher rates add coarse OCR work without removing a probe.
MAX_OCR_FPS = 1.25
MAX_OCR_FRAMES = 4000
PROBE_FRAMES = 12
MAX_OCR_WIDTH = 720


def _ocr_fps_limit() -> float:
    raw = os.environ.get("ROAST_OCR_FPS", "").strip()
    try:
        value = float(raw) if raw else MAX_OCR_FPS
    except ValueError:
        value = MAX_OCR_FPS
    return min(15.0, max(1.0, value))
REGION_CROPS = {
    "bottom": (0.45, 0.55),   # height ratio, top offset ratio
    "top": (0.30, 0.0),
    "full": (1.0, 0.0),
}
_OCR_LOCK = threading.RLock()
_OCR_ENGINES: dict[str, object] = {}


def ocr_result_usable(cues: list[dict] | None, duration: float) -> bool:
    """Gate OCR output so graphics/website text do not masquerade as subtitles."""
    cues = cues or []
    if not cues:
        return False
    total_chars = sum(len(str(cue.get("text") or "")) for cue in cues)
    if total_chars < 4:
        return False
    if duration > 30 and (len(cues) < 2 or total_chars < 10):
        return False
    if duration > 120 and (len(cues) < 3 or total_chars < 20):
        return False

    # Real burned-in subtitles cover a substantial part of the timeline and
    # change as the dialogue changes. Scattered lower-thirds, tickers and
    # website footers usually leave large gaps and many short fragments.
    if duration > 30:
        covered = 0.0
        durations: list[float] = []
        for cue in cues:
            try:
                start = max(0.0, float(cue.get("start") or 0.0))
                end = min(float(duration), float(cue.get("end") or 0.0))
            except (TypeError, ValueError):
                continue
            if end > start:
                covered += end - start
                durations.append(end - start)
        coverage = covered / max(1.0, float(duration))
        if coverage < 0.62:
            return False
        if durations:
            median_duration = sorted(durations)[len(durations) // 2]
            if median_duration < 1.2 and coverage < 0.85:
                return False
    return True


def ocr_enabled(settings: dict | None = None) -> bool:
    raw = os.environ.get("ROAST_OCR_ENABLED")
    if raw is None and isinstance(settings, dict):
        raw = settings.get("ocr_enabled")
    value = str(raw if raw is not None else "1").strip().lower()
    return value not in {"0", "false", "no", "off", "disabled"}


def guess_ocr_language(cues: list[dict]) -> str:
    """Best-effort language hint from OCR text; used for alignment/metadata."""
    text = " ".join(str(cue.get("text") or "") for cue in cues or [])
    if not text.strip():
        return ""
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    if re.search(r"[\u0400-\u04ff]", text):
        return "ru"
    if re.search(r"[\u3400-\u9fff]", text):
        return "zh"
    if re.search(r"[A-Za-z]", text):
        return "en"
    return ""


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _ocr_rec_language(language_hint: str | None = None) -> str:
    value = str(
        language_hint or os.environ.get("ROAST_OCR_LANG") or ""
    ).strip().lower()
    if value in {"ja", "jp", "jpn", "japanese"}:
        return "japan"
    if value in {"ko", "kor", "korean"}:
        return "korean"
    if value in {"ru", "rus", "russian"}:
        return "cyrillic"
    # The Chinese PP-OCRv4 recognition model also handles English well.
    return "ch"


def _get_ocr(log=None, language_hint: str | None = None):
    route = _ocr_rec_language(language_hint)
    with _OCR_LOCK:
        cached = _OCR_ENGINES.get(route)
        if cached is not None:
            return cached
        try:
            from rapidocr import (
                EngineType, ModelType, OCRVersion, RapidOCR,
            )
        except Exception as exc:
            raise MediaError(
                "画面字幕 OCR 组件加载失败，请安装 rapidocr"
            ) from exc
        try:
            if log:
                log(f"正在加载画面字幕 OCR 模型（识别语言：{route}）…")
            # Default RapidOCR config upscales wide subtitle crops to a 736px
            # short side, making CPU inference unnecessarily slow. Cap the
            # detector's long side and skip orientation classification.
            engine = RapidOCR(params={
                "Global.use_cls": False,
                "Det.engine_type": EngineType.ONNXRUNTIME,
                "Det.lang_type": "ch",
                "Det.model_type": ModelType.MOBILE,
                "Det.ocr_version": OCRVersion.PPOCRV4,
                "Det.limit_side_len": 960,
                "Det.limit_type": "max",
                "Det.use_dilation": False,
                "Rec.engine_type": EngineType.ONNXRUNTIME,
                "Rec.lang_type": route,
                "Rec.model_type": ModelType.MOBILE,
                "Rec.ocr_version": OCRVersion.PPOCRV4,
            })
        except Exception as exc:
            raise MediaError(f"画面字幕 OCR 模型加载失败：{exc}") from exc
        _OCR_ENGINES[route] = engine
        return engine


def _run_ocr(engine, image) -> list[dict]:
    output = engine(image)
    if output is None:
        return []
    boxes = getattr(output, "boxes", None)
    texts = getattr(output, "txts", None) or ()
    scores = getattr(output, "scores", None) or ()
    if boxes is None:
        return []
    entries = [
        [box, text, score]
        for box, text, score in zip(boxes, texts, scores)
    ]
    return _parse_detections(entries)


def _parse_detections(result) -> list[dict]:
    items: list[dict] = []
    for entry in result or []:
        if not isinstance(entry, (list, tuple)) or len(entry) < 3:
            continue
        box, raw_text, raw_score = entry[0], entry[1], entry[2]
        try:
            points = [(float(point[0]), float(point[1])) for point in box]
            score = float(raw_score)
        except (TypeError, ValueError, IndexError):
            continue
        if len(points) < 2:
            continue
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        items.append({
            "text": str(raw_text or "").strip(),
            "score": score,
            "x0": x0, "x1": x1, "y0": y0, "y1": y1,
            "cx": (x0 + x1) / 2.0,
            "cy": (y0 + y1) / 2.0,
            "width": max(0.0, x1 - x0),
            "height": max(0.0, y1 - y0),
        })
    return items


def _meaningful_text(text: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text or ""))


def _meaningful_length(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text or ""))


def _restore_latin_spaces(text: str) -> str:
    """Repair OCR concatenation such as INTHISTOWN -> IN THIS TOWN.

    Only long alphabetic tokens without spaces are touched. wordninja keeps
    normal dictionary words intact; when it is absent, the original text is
    returned unchanged.
    """
    try:
        import wordninja
    except Exception:
        return text

    def fix_token(token: str) -> str:
        match = re.match(r"^([^A-Za-z]*)([A-Za-z]+)([^A-Za-z]*)$", token)
        if not match:
            return token
        prefix, core, suffix = match.groups()
        if len(core) < 8:
            return token
        parts = wordninja.split(core)
        if len(parts) <= 1:
            return token
        return prefix + " ".join(parts) + suffix

    return " ".join(fix_token(token) for token in text.split(" "))


def _subtitle_text_likely(text: str) -> bool:
    """Reject obvious UI/website/logo text before it becomes a subtitle cue."""
    text = clean_ocr_text(text)
    if not _meaningful_text(text):
        return False
    if re.search(r"https?://|www\.|\.(?:com|org|net|edu|gov)\b", text, re.I):
        return False
    if re.search(
        r"\b(?:terms of use|privacy statement|all rights reserved|copyright|"
        r"business continuity planning)\b",
        text, re.I,
    ):
        return False
    letters = len(re.findall(r"[A-Za-z\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text))
    digits = len(re.findall(r"\d", text))
    total = letters + digits
    if total >= 5 and digits / total > 0.55:
        return False
    if letters == 0:
        return False
    return True


def clean_ocr_text(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # RapidOCR often returns stray vertical bars around subtitle lines.
    text = re.sub(r"^[\s|｜]+|[\s|｜]+$", "", text)
    # Remove spaces that OCR inserts between CJK / kana / Hangul characters.
    text = re.sub(
        r"(?<=[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])\s+(?=[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])",
        "", text,
    )
    text = re.sub(r"\s+([,，。.!?！？:：;；])", r"\1", text)
    # Restore the space after Latin punctuation when OCR drops it.
    text = re.sub(r"([,;:!?])(?=[A-Za-z])", r"\1 ", text)
    text = re.sub(r"([.!?])(?=[A-Z])", r"\1 ", text)
    text = _restore_latin_spaces(text)
    return text.strip()


def _scan_region_default(video_path: Path, out_dir: Path, fps: float, region: str,
                         log=None, max_frames: int | None = None) -> int:
    if not video_path.is_file():
        raise MediaError("视频文件不存在，无法识别画面字幕")
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    height_ratio, top_ratio = REGION_CROPS.get(region, REGION_CROPS["bottom"])
    filters = []
    if region != "full":
        # Use ffmpeg expressions so the same filter works for any resolution.
        if top_ratio > 0:
            filters.append(
                f"crop=iw:max(2\\,trunc(ih*{height_ratio:.3f})):0:"
                f"max(0\\,ih-trunc(ih*{height_ratio:.3f}))"
            )
        else:
            filters.append(f"crop=iw:max(2\\,trunc(ih*{height_ratio:.3f})):0:0")
    filters.append(f"fps={fps:.6f}")
    filters.append(f"scale='min({MAX_OCR_WIDTH},iw)':-2")
    pattern = str(out_dir / "frame_%06d.jpg")
    command = [
        _ffmpeg(), "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
        "-i", str(video_path), "-an", "-sn", "-dn",
        "-vf", ",".join(filters), "-q:v", "3",
    ]
    if max_frames:
        command += ["-frames:v", str(max_frames)]
    command += [pattern]
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=3600,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("提取画面字幕帧超时") from exc
    if proc.returncode != 0:
        detail = " / ".join((proc.stderr or "").strip().splitlines()[-2:])[-300:]
        raise MediaError(f"提取画面字幕帧失败：{detail or '未知错误'}")
    frames = sorted(out_dir.glob("frame_*.jpg"))
    if log and frames:
        log(f"已抽取 {len(frames)} 帧用于 OCR（{region} 区域）")
    return len(frames)


def _ocr_image_at_time(cap, timestamp: float, region: str, engine) -> tuple[str, float, float]:
    """Read one frame near *timestamp* and OCR the subtitle region."""
    try:
        import cv2
    except Exception as exc:
        raise MediaError("OCR 图像读取组件缺失（opencv-python）") from exc
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(timestamp)) * 1000.0)
    ok, image = cap.read()
    actual = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
    if not ok or image is None:
        return "", 0.0, actual
    height, width = image.shape[:2]
    crop_height_ratio, top_ratio = REGION_CROPS.get(region, REGION_CROPS["bottom"])
    top = int(round(height * top_ratio))
    bottom = min(height, top + max(2, int(round(height * crop_height_ratio))))
    crop = image[top:bottom, :]
    if crop.shape[1] > MAX_OCR_WIDTH:
        scale = MAX_OCR_WIDTH / float(crop.shape[1])
        crop = cv2.resize(crop, (MAX_OCR_WIDTH, max(2, int(round(crop.shape[0] * scale)))),
                          interpolation=cv2.INTER_AREA)
    with _OCR_LOCK:
        detections = _run_ocr(engine, crop)
    text, score = select_subtitle_text(detections, crop.shape[1], crop.shape[0], region=region)
    return text, score, actual


def _boundary_text_matches(text: str, expected: str) -> bool:
    if _similar_text(text, expected):
        return True
    left, right = _compare_form(text), _compare_form(expected)
    if not left or not right:
        return False
    shorter, longer = sorted((left, right), key=len)
    return len(shorter) >= 3 and shorter in longer and len(shorter) / len(longer) >= 0.45


def refine_ocr_cues(cues: list[dict], video_path: Path, region: str, interval: float,
                    log=None, language_hint: str | None = None,
                    target_ms: float | None = None) -> list[dict]:
    """Binary-search subtitle switch points using single-frame OCR.

    The coarse pass tells us a switch happened somewhere in
    ``[coarse_start - interval, coarse_start]``. We probe the midpoint and
    keep the half that contains the change, reducing the bracket by half each
    time. The configured tolerance is ±50 ms by default, so the final bracket
    width is 100 ms; the estimate is the bracket midpoint. A boundary may
    still be quantized by the video's actual frame rate.
    """
    if not cues:
        return cues
    raw_target = os.environ.get("ROAST_OCR_REFINE_MS", "").strip()
    if target_ms is None:
        try:
            target_ms = float(raw_target) if raw_target else 50.0
        except ValueError:
            target_ms = 50.0
    tolerance = float(target_ms) / 1000.0
    target = 2.0 * tolerance
    if tolerance <= 0 or interval <= target:
        return cues
    try:
        import cv2
    except Exception:
        if log:
            log("缺少 OpenCV，跳过字幕边界二分细化。")
        return cues
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        if log:
            log("无法打开视频，跳过字幕边界二分细化。")
        return cues
    try:
        engine = _get_ocr(log, language_hint)
        refined = [dict(cue) for cue in cues]
        refined_count = 0

        def refine_start(start: float, expected: str) -> float | None:
            lo = max(0.0, start - interval)
            hi = max(lo, start)
            if hi - lo <= target or not _compare_form(expected):
                return None
            for _ in range(16):
                if hi - lo <= target:
                    break
                mid = (lo + hi) / 2.0
                text, _score, _actual = _ocr_image_at_time(cap, mid, region, engine)
                if _boundary_text_matches(text, expected):
                    hi = mid
                else:
                    lo = mid
            return (lo + hi) / 2.0

        # Refine the very first cue's appearance as well.
        if refined:
            first = refined[0]
            first_start = refine_start(float(first.get("start") or 0.0),
                                       str(first.get("text") or ""))
            if first_start is not None:
                first["start"] = max(0.0, first_start)
                refined_count += 1

        for index in range(1, len(refined)):
            current = refined[index]
            start = float(current.get("start") or 0.0)
            expected = str(current.get("text") or "")
            previous = refined[index - 1]
            was_contiguous = abs(float(previous.get("end") or 0.0) - start) <= max(0.06, interval * 0.25)
            new_start = refine_start(start, expected)
            if new_start is None:
                continue
            new_start = max(new_start, float(previous.get("start") or 0.0) + 0.04)
            if was_contiguous:
                previous["end"] = max(float(previous.get("start") or 0.0) + 0.04, new_start)
                current["start"] = new_start
            else:
                current["start"] = max(new_start, float(previous.get("end") or 0.0) + 0.001)
            refined_count += 1
        if log and refined_count:
            log(
                f"字幕切换点二分细化：{refined_count} 个边界收敛到 "
                f"±{int(round(tolerance * 1000))}ms。"
            )
        return refined
    finally:
        cap.release()


def _imread_unicode(image_path: Path):
    """Read an image safely from a non-ASCII Windows path."""
    try:
        import cv2
        import numpy as np
    except Exception as exc:
        raise MediaError("OCR 图像读取组件缺失（opencv-python）") from exc
    try:
        payload = np.fromfile(str(image_path), dtype=np.uint8)
        if payload.size:
            return cv2.imdecode(payload, cv2.IMREAD_COLOR)
    except Exception:
        pass
    return cv2.imread(str(image_path))


def _ocr_frame(image_path: Path, region: str, log=None,
               language_hint: str | None = None) -> tuple[str, float]:
    try:
        import cv2
    except Exception as exc:
        raise MediaError("OCR 图像读取组件缺失（opencv-python）") from exc
    image = _imread_unicode(image_path)
    if image is None:
        return "", 0.0
    height, width = image.shape[:2]
    engine = _get_ocr(log, language_hint)
    with _OCR_LOCK:
        detections = _run_ocr(engine, image)
    return select_subtitle_text(detections, width, height, region=region)


def select_subtitle_text(detections: list[dict], width: int, height: int,
                         region: str = "bottom") -> tuple[str, float]:
    """Turn one frame's OCR boxes into a single subtitle text block.

    The crop normally contains only the subtitle band, but game HUDs,
    watermarks and temporary overlays can still create multiple text clusters.
    We group boxes into lines, connect nearby lines into blocks, and choose the
    best-scoring block. Nothing is returned when the frame has no plausible
    subtitle text.
    """
    if not detections or width <= 0 or height <= 0:
        return "", 0.0
    items = []
    for item in detections:
        text = clean_ocr_text(item.get("text", ""))
        score = float(item.get("score", 0.0) or 0.0)
        if score < 0.5 or not _meaningful_text(text):
            continue
        if item.get("height", 0.0) < max(8.0, height * 0.015):
            continue
        if item.get("width", 0.0) < max(6.0, width * 0.015):
            continue
        # Side labels and watermarks are rarely centered subtitles.
        if item.get("cx", 0.0) < width * 0.06 or item.get("cx", 0.0) > width * 0.94:
            continue
        items.append({**item, "text": text})
    if not items:
        return "", 0.0
    items.sort(key=lambda item: (item["cy"], item["x0"]))
    lines: list[dict] = []
    for item in items:
        target = None
        for line in lines:
            tolerance = max(10.0, 0.55 * max(item["height"], line["height"]))
            if abs(item["cy"] - line["cy"]) <= tolerance:
                target = line
                break
        if target is None:
            lines.append({
                "items": [item],
                "cy": item["cy"],
                "height": item["height"],
            })
        else:
            target["items"].append(item)
            target["cy"] = sum(part["cy"] for part in target["items"]) / len(target["items"])
            target["height"] = max(part["height"] for part in target["items"])
    normalized_lines = []
    for line in lines:
        parts = sorted(line["items"], key=lambda part: part["x0"])
        text = clean_ocr_text(" ".join(part["text"] for part in parts))
        if not text or not _meaningful_text(text):
            continue
        score = sum(part["score"] * max(1, len(part["text"])) for part in parts) / max(
            1, sum(max(1, len(part["text"])) for part in parts)
        )
        normalized_lines.append({
            "text": text,
            "score": score,
            "cy": line["cy"],
            "height": line["height"],
            "cx": sum(part["cx"] * max(1, len(part["text"])) for part in parts) / max(
                1, sum(max(1, len(part["text"])) for part in parts)
            ),
            "x0": min(part["x0"] for part in parts),
            "x1": max(part["x1"] for part in parts),
            "y0": min(part["y0"] for part in parts),
            "y1": max(part["y1"] for part in parts),
        })
    if not normalized_lines:
        return "", 0.0
    normalized_lines.sort(key=lambda line: line["cy"])
    clusters: list[list[dict]] = []
    for line in normalized_lines:
        if clusters:
            previous = clusters[-1][-1]
            gap = line["cy"] - previous["cy"]
            if gap <= max(14.0, 1.9 * max(line["height"], previous["height"])):
                clusters[-1].append(line)
                continue
        clusters.append([line])
    best_text = ""
    best_score = 0.0
    for cluster in clusters:
        lines_text: list[str] = []
        seen_lines: set[str] = set()
        for line in cluster[:4]:
            key = line["text"].casefold()
            if key in seen_lines:
                continue
            seen_lines.add(key)
            lines_text.append(line["text"])
        text = clean_ocr_text(" ".join(lines_text))
        if not _subtitle_text_likely(text):
            continue
        if _meaningful_length(text) < 2:
            continue
        if len(cluster) > 4:
            # Four visual rows can happen for long CJK dialogue; five or more
            # rows usually means a website footer, menu or dense screen text.
            continue
        cluster_x0 = min(line["x0"] for line in cluster)
        cluster_x1 = max(line["x1"] for line in cluster)
        cluster_y0 = min(line["y0"] for line in cluster)
        cluster_y1 = max(line["y1"] for line in cluster)
        cluster_width = cluster_x1 - cluster_x0
        cluster_cx = (cluster_x0 + cluster_x1) / 2.0
        if cluster_width > width * 0.94:
            continue
        if abs(cluster_cx - width / 2.0) > width * 0.25:
            continue
        if (cluster_y1 - cluster_y0) > height * 0.85:
            continue
        score_sum = sum(line["score"] * max(1, len(line["text"])) for line in cluster)
        score = score_sum / max(1, sum(max(1, len(line["text"])) for line in cluster))
        avg_y = sum(line["cy"] for line in cluster) / len(cluster) / height
        if region == "bottom":
            score *= 0.9 + 0.2 * avg_y
        elif region == "top":
            score *= 0.9 + 0.2 * (1.0 - avg_y)
        if score > best_score:
            best_text, best_score = text, score
    return best_text, round(min(1.0, best_score), 3)


def _probe_band_text(detections: list[dict], width: int, height: int, band: str) -> str:
    """Return a subtitle-like text block from a normalized probe band."""
    if band == "bottom":
        selected = [item for item in detections if item.get("cy", 0.0) >= height * 0.55]
    elif band == "top":
        selected = [item for item in detections if item.get("cy", 0.0) <= height * 0.30]
    else:
        selected = detections
    if not selected:
        return ""
    text, _score = select_subtitle_text(selected, width, height, region=band)
    return text if _meaningful_length(text) >= 2 else ""


def _probe_region(video_path: Path, workdir: Path, duration: float, log,
                  language_hint: str | None = None) -> str | None:
    """Sample a handful of full frames to find where burned-in text lives."""
    probe_dir = workdir / "ocr_probe"
    if duration > 0:
        probe_fps = min(2.0, max(0.001, PROBE_FRAMES / duration))
    else:
        probe_fps = 1.0
    try:
        count = _scan_region_default(
            video_path, probe_dir, probe_fps, "full", log=log,
            max_frames=PROBE_FRAMES,
        )
        if not count:
            return None
        candidates = {"bottom": [], "top": []}
        total_frames = 0
        for frame_path in sorted(probe_dir.glob("frame_*.jpg")):
            total_frames += 1
            try:
                import cv2
                image = _imread_unicode(frame_path)
                if image is None:
                    continue
                height, width = image.shape[:2]
                engine = _get_ocr(log, language_hint)
                with _OCR_LOCK:
                    detections = _run_ocr(engine, image)
                for band in ("bottom", "top"):
                    text = _probe_band_text(detections, width, height, band)
                    if text:
                        candidates[band].append(text)
            except Exception:
                continue
        log(
            f"画面字幕探测：底部候选 {len(candidates['bottom'])} / {total_frames} 帧，"
            f"顶部候选 {len(candidates['top'])} / {total_frames} 帧"
        )
        # Require a substantial, changing subtitle-like band across probe frames.
        # A webpage, ticker or lone title card should not trigger a full OCR scan.
        for band, ratio in (("bottom", 0.40), ("top", 0.70)):
            required = max(1, min(total_frames, int(total_frames * ratio + 0.999)))
            texts = candidates[band]
            distinct = {_compare_form(text) for text in texts}
            distinct.discard("")
            if len(texts) >= required and len(distinct) >= 2:
                return band
        log("没有发现明显的字幕带，跳过整段 OCR。")
        return None
    finally:
        shutil.rmtree(probe_dir, ignore_errors=True)


_KANA_SMALL_TO_LARGE = str.maketrans(
    "ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮ",
    "あいうえおつやゆよわアイウエオツヤユヨワ",
)


def _compare_form(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    normalized = normalized.translate(_KANA_SMALL_TO_LARGE)
    return re.sub(r"[^a-z0-9\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", "", normalized)


def _similar_text(a: str, b: str) -> bool:
    left, right = _compare_form(a), _compare_form(b)
    if not left or not right:
        return False
    if left == right:
        return True
    ratio = difflib.SequenceMatcher(None, left, right).ratio()
    if ratio >= 0.84:
        return True
    shorter, longer = sorted((left, right), key=len)
    return len(shorter) >= 6 and shorter in longer and len(shorter) / len(longer) >= 0.72


def _progressive_extension(shorter: str, longer: str) -> bool:
    """Detect typewriter-style captions where the same line grows in place."""
    left, right = _compare_form(shorter), _compare_form(longer)
    if len(left) < 3 or len(right) <= len(left):
        return False
    if right.startswith(left):
        return True
    # OCR often misreads a partially revealed character (どう/とう, こ/二,
    # small kana, or a truncated final glyph). Be tolerant as long as the
    # longer line is meaningfully longer and the prefix is still close.
    if len(left) >= 5 and len(right) >= len(left) + 2:
        aligned = right[:len(left)]
        if difflib.SequenceMatcher(None, left, aligned).ratio() >= 0.72:
            return True
    # Partial line followed by the complete line (may include a short prefix
    # that OCR missed on the first frame).
    if len(left) >= 5 and left in right and len(left) / len(right) >= 0.45:
        return True
    return False


def merge_progressive_cues(cues: list[dict]) -> list[dict]:
    """Merge adjacent partial/full OCR lines produced by animated captions."""
    merged: list[dict] = []
    for cue in sorted(cues or [], key=lambda item: float(item.get("start") or 0.0)):
        try:
            start, end = float(cue.get("start") or 0.0), float(cue.get("end") or 0.0)
        except (TypeError, ValueError):
            continue
        text = clean_ocr_text(cue.get("text", ""))
        if not text or end <= start:
            continue
        item = {"start": start, "end": end, "text": text}
        if "ocr_confidence" in cue:
            item["ocr_confidence"] = cue.get("ocr_confidence")
        if merged and start - merged[-1]["end"] <= 0.8:
            previous = merged[-1]
            if _progressive_extension(previous["text"], text) or \
                    _progressive_extension(text, previous["text"]):
                previous["end"] = max(previous["end"], end)
                if len(_compare_form(text)) > len(_compare_form(previous["text"])):
                    previous["text"] = text
                    if "ocr_confidence" in item:
                        previous["ocr_confidence"] = item["ocr_confidence"]
                continue
            if _similar_text(previous["text"], text):
                previous["end"] = max(previous["end"], end)
                if len(_compare_form(text)) > len(_compare_form(previous["text"])):
                    previous["text"] = text
                continue
        merged.append(item)
    return merged


def group_ocr_samples(samples: list[tuple[float, str, float]], duration: float,
                      interval: float) -> list[dict]:
    """Group frame OCR results into non-overlapping timed subtitle cues."""
    cleaned: list[tuple[float, str, float]] = []
    for timestamp, text, score in samples:
        text = clean_ocr_text(text)
        if not text or not _subtitle_text_likely(text):
            continue
        cleaned.append((float(timestamp), text, float(score or 0.0)))
    if not cleaned:
        return []
    interval = max(0.05, float(interval or 0.5))
    raw_groups: list[dict] = []
    current: dict | None = None
    for timestamp, text, score in cleaned:
        progressive = current is not None and (
            _progressive_extension(current["text"], text)
            or _progressive_extension(text, current["text"])
        )
        if current is not None and (_similar_text(current["text"], text) or progressive) \
                and timestamp - current["last_t"] <= interval * 1.6:
            current["last_t"] = timestamp
            current["count"] += 1
            current["scores"].append(score)
            if _progressive_extension(current["text"], text):
                current["text"] = text
                current["best_score"] = score
            elif not _progressive_extension(text, current["text"]) and \
                    score * max(1, len(text)) > current["best_score"] * max(1, len(current["text"])):
                current["text"] = text
                current["best_score"] = score
            continue
        if current is not None:
            raw_groups.append(current)
        current = {
            "text": text,
            "first_t": timestamp,
            "last_t": timestamp,
            "count": 1,
            "scores": [score],
            "best_score": score,
        }
    if current is not None:
        raw_groups.append(current)
    # Merge groups separated by a single OCR miss (e.g. a fade frame).
    groups: list[dict] = []
    for group in raw_groups:
        progressive = groups and (
            _progressive_extension(groups[-1]["text"], group["text"])
            or _progressive_extension(group["text"], groups[-1]["text"])
        )
        if groups and (_similar_text(groups[-1]["text"], group["text"]) or progressive) \
                and group["first_t"] - groups[-1]["last_t"] <= interval * 2.1:
            previous = groups[-1]
            previous["last_t"] = group["last_t"]
            previous["count"] += group["count"]
            previous["scores"].extend(group["scores"])
            if _progressive_extension(previous["text"], group["text"]):
                previous["text"] = group["text"]
                previous["best_score"] = group["best_score"]
            elif not _progressive_extension(group["text"], previous["text"]) and \
                    group["best_score"] * max(1, len(group["text"])) > \
                    previous["best_score"] * max(1, len(previous["text"])):
                previous["text"] = group["text"]
                previous["best_score"] = group["best_score"]
            continue
        groups.append(group)
    if duration <= 0:
        duration = (cleaned[-1][0] + interval) if cleaned else 0.0
    max_static = max(8.0, min(25.0, duration * 0.5)) if duration else 25.0
    cues: list[dict] = []
    for index, group in enumerate(groups):
        # The first frame that already shows the subtitle is the best estimate
        # of its appearance time. Expanding the start back by half a sample
        # would make every cue appear early relative to the picture.
        start = max(0.0, group["first_t"])
        end = group["last_t"] + interval
        if index + 1 < len(groups):
            next_first = groups[index + 1]["first_t"]
            if next_first - group["last_t"] <= interval * 1.6:
                # Consecutive subtitle switch: use the next first sample time.
                end = next_first
            else:
                end = min(next_first, group["last_t"] + interval)
        if duration > 0:
            end = min(duration, end)
        if end <= start:
            continue
        if end - start > max_static:
            # Persistent overlays (channel logos, game HUDs, watermarks) are
            # not subtitles; dropping them also prevents one giant cue.
            continue
        if _meaningful_length(group["text"]) < 2:
            avg_score = sum(group["scores"]) / max(1, len(group["scores"]))
            if avg_score < 0.85 or group["count"] < 2:
                continue
        cues.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "text": group["text"],
            "ocr_confidence": round(
                sum(group["scores"]) / max(1, len(group["scores"])), 3,
            ),
        })
    # Expanded sample windows can only touch at boundaries, but be defensive.
    cues.sort(key=lambda cue: cue["start"])
    for index in range(1, len(cues)):
        previous, current = cues[index - 1], cues[index]
        if previous["end"] > current["start"]:
            previous["end"] = max(previous["start"] + 0.05, current["start"] - 0.001)
    return merge_progressive_cues([cue for cue in cues if cue["end"] > cue["start"]])


def extract_ocr_subtitles(video_path: Path, workdir: Path, settings: dict | None,
                          log, duration: float | None = None,
                          language_hint: str | None = None) -> list[dict]:
    """Return timed cues from burned-in subtitle frames, or [] when none found."""
    if not ocr_enabled(settings):
        return []
    duration = float(duration or 0.0)
    forced = os.environ.get("ROAST_OCR_REGION", "").strip().lower()
    if forced in REGION_CROPS:
        region = forced
        log(f"OCR 区域由 ROAST_OCR_REGION 指定为：{region}")
    else:
        log("正在快速探测视频画面中的内嵌字幕…")
        region = _probe_region(video_path, workdir, duration, log, language_hint)
        if not region:
            log("没有探测到画面字幕，跳过 OCR。")
            return []
        log(f"检测到疑似画面字幕区域：{region}")
    if duration > 0:
        fps = min(_ocr_fps_limit(), max(0.01, MAX_OCR_FRAMES / duration))
    else:
        fps = 1.0
    interval = 1.0 / max(fps, 0.01)
    frames_dir = workdir / f"ocr_frames_{region}"
    try:
        count = _scan_region_default(
            video_path, frames_dir, fps, region, log=log,
            max_frames=MAX_OCR_FRAMES,
        )
        if not count:
            return []
        samples: list[tuple[float, str, float]] = []
        report_every = max(1, count // 10)
        for index, frame_path in enumerate(sorted(frames_dir.glob("frame_*.jpg"))):
            text, score = _ocr_frame(frame_path, region, log, language_hint)
            samples.append((index / fps, text, score))
            if log and (index == 0 or (index + 1) % report_every == 0 or index + 1 == count):
                log(f"画面字幕 OCR 进度 {int((index + 1) / count * 100)}%（{index + 1}/{count} 帧）")
        cues = group_ocr_samples(samples, duration, interval)
        if cues:
            log(f"画面字幕 OCR 得到 {len(cues)} 条候选字幕。")
            log("开始二分细化字幕切换点…")
            cues = refine_ocr_cues(
                cues, video_path, region, interval, log=log,
                language_hint=language_hint,
            )
        else:
            log("画面字幕 OCR 没有形成可用字幕。")
        return cues
    finally:
        shutil.rmtree(frames_dir, ignore_errors=True)
