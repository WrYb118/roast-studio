"""Subtitle layout, quality checks and export serializers.

The timing pass is deterministic. It takes source-anchored translation units
and turns them into readable cues without asking a model for timestamps.
"""
from __future__ import annotations

import logging
import math
import re
import unicodedata
from pathlib import Path

try:  # Optional but recommended: word-aware Chinese line breaks.
    import jieba

    jieba.setLogLevel(logging.WARNING)
except Exception:  # pragma: no cover - graceful fallback
    jieba = None

DEFAULT_LAYOUT = {
    "max_line_chars": 18,
    "max_lines": 2,
    # Keep cue text shorter than the full two-line capacity so a single cue
    # stays comfortable to read. Never merge two sentences into one cue.
    "max_cue_chars": 20,
    "max_cps": 10.0,
    "min_duration": 0.7,
    "gap": 0.06,
}

# Word-timed ASR subtitles can end a few milliseconds before the next spoken
# word/breath while the viewer is still reading. Give them a short linger tail,
# bounded by the next cue so the timeline never overlaps.
WORD_TAIL_PADDING = 0.18

SUBTITLE_FONTS = ("Microsoft YaHei", "SimHei", "SimSun", "KaiTi")
DEFAULT_SUBTITLE_STYLE = {
    "font_family": "Microsoft YaHei",
    "font_size": 5.2,     # percent of video height
    "color": "#ffffff",
    "bold": True,
    "outline": 0.24,      # percent of video height
    "alignment": "center",  # left | center | right
    "margin_v": 5.5,      # percent of video height from bottom
    "margin_h": 6.0,      # percent of video width on left/right
    "fade_enabled": True,  # fade-in/fade-out for every cue
    "fade_ms": 200,        # fade duration on each side
}

CJK_PUNCT = "，。！？；：、,.!?;:…—"
CLAUSE_RE = re.compile(r"[^，。！？；：、,!?;:…]+[，。！？；：、,!?;:…]*")
NO_LINE_START = set("，。！？；：、,.!?;:…）】》」』”’)]}%")
GOOD_BREAK_AFTER = set("，。！？；：、,.!?;:…")


def normalize_subtitle_style(style: dict | None) -> dict:
    """Validate editable subtitle appearance settings with safe ranges."""
    raw = style if isinstance(style, dict) else {}

    def number(key: str, default: float, low: float, high: float) -> float:
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError):
            value = default
        return round(max(low, min(high, value)), 3)

    family = str(raw.get("font_family") or DEFAULT_SUBTITLE_STYLE["font_family"])
    if family not in SUBTITLE_FONTS:
        family = DEFAULT_SUBTITLE_STYLE["font_family"]
    color = str(raw.get("color") or DEFAULT_SUBTITLE_STYLE["color"]).strip().lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", color):
        color = DEFAULT_SUBTITLE_STYLE["color"]
    alignment = str(raw.get("alignment") or "center").strip().lower()
    if alignment not in ("left", "center", "right"):
        alignment = "center"
    bold_raw = raw.get("bold", DEFAULT_SUBTITLE_STYLE["bold"])
    if isinstance(bold_raw, str):
        bold = bold_raw.strip().lower() not in ("0", "false", "no", "off")
    else:
        bold = bool(bold_raw)
    # Missing means an old job created before this visual effect existed; keep
    # its old look until the user explicitly turns the effect on. New jobs get
    # the default from DEFAULT_SUBTITLE_STYLE, which is True.
    fade_raw = raw.get("fade_enabled", False)
    if isinstance(fade_raw, str):
        fade_enabled = fade_raw.strip().lower() not in ("0", "false", "no", "off")
    else:
        fade_enabled = bool(fade_raw)
    return {
        "font_family": family,
        "font_size": number("font_size", 5.2, 3.0, 10.0),
        "color": color,
        "bold": bold,
        "outline": number("outline", 0.24, 0.0, 1.0),
        "alignment": alignment,
        "margin_v": number("margin_v", 5.5, 1.0, 50.0),
        "margin_h": number("margin_h", 6.0, 3.0, 15.0),
        "fade_enabled": fade_enabled,
        "fade_ms": number("fade_ms", 200.0, 0.0, 1000.0),
    }


def layout_for_video(style: dict | None, width: float | int | None,
                     height: float | int | None, base_layout: dict | None = None) -> dict:
    """Derive readable line length from video aspect ratio and font size.

    Chinese glyph width is roughly the font size, so a vertical video fits far
    fewer full-width characters per line than a 16:9 video at the same height.
    """
    cfg = {**DEFAULT_LAYOUT, **(base_layout or {})}
    styled = normalize_subtitle_style(style)
    try:
        w = float(width or 1920)
        h = float(height or 1080)
    except (TypeError, ValueError):
        w, h = 1920.0, 1080.0
    if w <= 0:
        w = 1920.0
    if h <= 0:
        h = 1080.0
    font_px = max(1.0, h * styled["font_size"] / 100.0)
    usable = max(font_px, w * (1.0 - 2.0 * styled["margin_h"] / 100.0))
    chars = int(usable / (font_px * 1.03))
    cfg["max_line_chars"] = max(3, min(18, chars))
    cfg["max_cue_chars"] = min(
        cfg.get("max_cue_chars", DEFAULT_LAYOUT["max_cue_chars"]),
        cfg["max_line_chars"] * cfg["max_lines"],
    )
    return cfg


def char_count(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def display_width(text: str) -> float:
    width = 0.0
    for ch in text:
        if ch == "\n":
            continue
        if ch.isspace():
            width += 0.35
        elif unicodedata.east_asian_width(ch) in ("W", "F", "A"):
            width += 1.0
        else:
            width += 0.55
    return width


def _needs_space(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left[-1] in CJK_PUNCT:
        return left[-1].isascii() and right[0].isascii() and right[0].isalnum()
    return left[-1].isascii() and left[-1].isalnum() and right[0].isascii() and right[0].isalnum()


def _join(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    return left + (" " if _needs_space(left, right) else "") + right


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _word_boundaries(text: str) -> set[int] | None:
    """Character offsets at Chinese word boundaries (via jieba when present)."""
    if jieba is None:
        return None
    try:
        tokens = jieba.lcut(text, cut_all=False)
    except Exception:  # pragma: no cover
        return None
    boundaries: set[int] = set()
    offset = 0
    for token in tokens:
        offset += len(token)
        boundaries.add(offset)
    return boundaries


def _wrap_two_lines(text: str, max_width: float, max_lines: int) -> list[str]:
    text = _clean(text)
    if not text:
        return [""]
    if display_width(text) <= max_width or max_lines <= 1:
        return [text]

    word_boundaries = _word_boundaries(text)
    boundary_sets = [word_boundaries] if word_boundaries else []
    boundary_sets.append(None)  # fallback: any character position
    candidates: list[tuple[float, int, str, str]] = []
    for boundaries in boundary_sets:
        positions = sorted(boundaries) if boundaries else range(1, len(text))
        for i in positions:
            if i <= 0 or i >= len(text):
                continue
            left = text[:i].rstrip()
            right = text[i:].lstrip()
            if not left or not right:
                continue
            penalty = 0.0
            if right[0] in NO_LINE_START:
                penalty += 100.0
            if left[-1].isascii() and left[-1].isalnum() and right[0].isascii() and right[0].isalnum():
                penalty += 50.0
            left_w = display_width(left)
            right_w = display_width(right)
            if left_w > max_width + 0.02 or right_w > max_width + 0.02:
                continue
            # Breaking at punctuation is much more important than perfect
            # left/right balance, especially in short Chinese cues.
            if left[-1] in GOOD_BREAK_AFTER:
                score = abs(left_w - right_w) - 3.0
            else:
                score = abs(left_w - right_w) + 6.0
            score += penalty
            candidates.append((score, i, left, right))
        if candidates:
            break
    if not candidates:
        # A forced split keeps the export readable even if the model produced
        # one extremely long token.
        mid = len(text) // 2
        return [text[:mid].strip(), text[mid:].strip()]
    candidates.sort(key=lambda item: item[0])
    _, _, left, right = candidates[0]
    if max_lines >= 3 and display_width(right) > max_width:
        return [left] + _wrap_two_lines(right, max_width, max_lines - 1)
    return [left, right]


def wrap_lines(text: str, layout: dict | None = None) -> list[str]:
    cfg = {**DEFAULT_LAYOUT, **(layout or {})}
    return _wrap_two_lines(_clean(text), cfg["max_line_chars"], cfg["max_lines"])


def _hard_split(text: str, max_width: float) -> list[str]:
    """Split a long clause at word boundaries, never inside a jieba token."""
    text = _clean(text)
    if display_width(text) <= max_width:
        return [text]
    tokens = [token for token in (jieba.lcut(text, cut_all=False) if jieba is not None else list(text)) if token]
    pieces: list[str] = []
    current: list[str] = []

    def current_text() -> str:
        return "".join(current).strip()

    def flush() -> None:
        text_value = current_text()
        if text_value:
            pieces.append(text_value)
        current.clear()

    for token in tokens:
        if not token:
            continue
        if display_width(current_text() + token) <= max_width:
            current.append(token)
            continue
        if token in NO_LINE_START and current:
            # Keep punctuation with the preceding whole word. The old
            # implementation moved only the previous character, which could
            # split words such as 起因 into 起 / 因.
            previous = current.pop()
            flush()
            current.extend([previous, token])
            continue
        if display_width(token) <= max_width:
            flush()
            current.append(token)
            continue
        # A single token wider than a cue (usually a long Latin token): only
        # this rare fallback is allowed to split by character.
        flush()
        for char in token:
            if current and display_width(current_text() + char) > max_width:
                flush()
            current.append(char)
    flush()
    return pieces or [text]


def split_sentences(text: str) -> list[str]:
    """Split on sentence-ending punctuation while keeping closing quotes."""
    text = _clean(text)
    if not text:
        return []
    sentences: list[str] = []
    start = 0
    index = 0
    closers = "”’\"'」』）】"
    while index < len(text):
        char = text[index]
        boundary = False
        if char in "。！？!?…":
            boundary = True
        elif char == "." and (
            index + 1 == len(text)
            or text[index + 1].isspace()
            or text[index + 1] in closers
        ):
            # A period followed by a digit is a decimal and stays inside the
            # sentence; a period followed by a space/end is a sentence stop,
            # even after a number such as "12.".
            boundary = True
        if not boundary:
            index += 1
            continue
        end = index + 1
        while end < len(text) and text[end] in "。！？!?…":
            end += 1
        while end < len(text) and text[end] in closers:
            end += 1
        sentence = text[start:end].strip()
        if sentence:
            sentences.append(sentence)
        start = end
        index = end
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences or [text]


def _split_sentence_into_cues(sentence: str, max_width: float) -> list[str]:
    sentence = sentence.strip()
    if not sentence:
        return []
    if display_width(sentence) <= max_width:
        return [sentence]
    raw_clauses = CLAUSE_RE.findall(sentence)
    if not raw_clauses:
        raw_clauses = [sentence]
    pieces: list[str] = []
    for clause in raw_clauses:
        clause = clause.strip()
        if not clause:
            continue
        # Keep a whole clause when it is only slightly wider than one cue.
        # Cutting at the comma is semantically better than cutting inside a
        # short word such as 起因.
        clause_limit = max_width + (
            max(1.0, max_width * 0.08) if len(raw_clauses) > 1 else 0.0
        )
        if display_width(clause) > clause_limit:
            pieces.extend(_hard_split(clause, max_width))
        else:
            pieces.append(clause)
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        combined = _join(current, piece)
        if current and display_width(combined) > max_width:
            chunks.append(current.strip())
            current = piece
        else:
            current = combined
    if current.strip():
        chunks.append(current.strip())
    return chunks or [sentence]


def split_text_chunks(text: str, max_width: float) -> list[str]:
    """Split into short cues; each cue contains at most one sentence."""
    text = _clean(text)
    if not text:
        return []
    chunks: list[str] = []
    for sentence in split_sentences(text):
        chunks.extend(_split_sentence_into_cues(sentence, max_width))
    return chunks or [text]


def split_sentence_chunks(sentence: str, max_width: float) -> list[str]:
    """Public helper used by the AI timing module to mirror cue splitting."""
    return _split_sentence_into_cues(sentence, max_width)


def max_cue_width(layout: dict | None = None) -> float:
    cfg = {**DEFAULT_LAYOUT, **(layout or {})}
    line_capacity = float(cfg["max_line_chars"] * cfg["max_lines"])
    return max(1.0, min(
        float(cfg.get("max_cue_chars") or line_capacity),
        line_capacity,
    ))


def _split_source_for_chunks(source: str, chunks: list[str]) -> list[str]:
    """Approximate bilingual source alignment for a unit split across cues."""
    source = _clean(source)
    if len(chunks) <= 1 or not source:
        return [source]
    tokens = re.findall(r"\S+\s*", source) if " " in source else list(source)
    if not tokens:
        return [source] + [""] * (len(chunks) - 1)
    token_total = sum(max(display_width(token), 0.1) for token in tokens)
    chunk_weights = [max(display_width(chunk), 0.1) for chunk in chunks]
    chunk_total = sum(chunk_weights)
    parts: list[str] = []
    start_idx = 0
    cumulative = 0.0
    for i, weight in enumerate(chunk_weights):
        cumulative += weight
        if i == len(chunks) - 1:
            end_idx = len(tokens)
        else:
            target = token_total * cumulative / chunk_total
            idx = start_idx
            running = sum(display_width(t) for t in tokens[:start_idx])
            while idx < len(tokens) - 1 and running + display_width(tokens[idx]) < target:
                running += display_width(tokens[idx])
                idx += 1
            # Leave at least one token for every remaining chunk.
            remaining_chunks = len(chunks) - i - 1
            end_idx = max(start_idx + 1, min(idx + 1, len(tokens) - remaining_chunks))
        part = "".join(tokens[start_idx:end_idx]).strip()
        parts.append(part)
        start_idx = end_idx
    while len(parts) < len(chunks):
        parts.append("")
    return parts[: len(chunks)]


def _flags_for_cue(cue: dict, layout: dict) -> list[dict]:
    flags: list[dict] = []
    for line in cue["lines"]:
        if display_width(line) > layout["max_line_chars"] + 0.45:
            flags.append({"code": "line_width", "message": "行宽超出限制"})
            break
    duration = cue["end"] - cue["start"]
    if duration < layout["min_duration"] - 0.01:
        flags.append({"code": "duration", "message": "字幕时长偏短"})
    cps = cue["chars"] / max(duration, 0.01)
    if cps > layout["max_cps"]:
        flags.append({"code": "cps", "message": f"阅读速度 {cps:.1f} 字/秒"})
    return flags


def _partition_weight_ranges(item_weights: list[float], group_weights: list[float]) -> list[tuple[int, int]] | None:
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
                share = (prefix[i] - prefix[i0]) / total_item
                target = group_weights[j - 1] / total_group
                value = cost[i0][j - 1] + abs(share - target)
                if value < cost[i][j]:
                    cost[i][j] = value
                    previous[i][j] = i0
    if cost[n][k] == inf:
        return None
    ranges: list[tuple[int, int]] = []
    i, j = n, k
    while j > 0:
        i0 = previous[i][j]
        if i0 < 0:
            return None
        ranges.append((i0, i))
        i, j = i0, j - 1
    ranges.reverse()
    return ranges


def _word_timing_hints(words: list[dict] | None, chunks: list[str], gap: float) -> list[dict] | None:
    """Split target chunks at real source-word boundaries, preserving pauses."""
    if not words or len(chunks) <= 1:
        return None
    normalized: list[tuple[float, float]] = []
    for word in words:
        try:
            start = float(word.get("start"))
            end = float(word.get("end"))
        except (AttributeError, TypeError, ValueError):
            continue
        if end > start:
            normalized.append((start, end))
    if len(normalized) < len(chunks):
        return None
    normalized.sort(key=lambda item: (item[0], item[1]))
    weights = [max(0.05, end - start) for start, end in normalized]
    chunk_weights = [max(display_width(chunk), 0.5) for chunk in chunks]
    ranges = _partition_weight_ranges(weights, chunk_weights)
    if not ranges:
        return None
    hints: list[dict] = []
    for first, last in ranges:
        group = normalized[first:last]
        if not group:
            return None
        start = max(0.0, group[0][0])
        end = group[-1][1]
        if end <= start + 0.02:
            return None
        hints.append({"start": round(start, 3), "end": round(end, 3)})
    return hints


def build_cues(units: list[dict], final_map: dict[str, str], layout: dict | None = None,
               video_duration: float | None = None,
               unit_cue_times: dict[str, list[dict]] | None = None) -> list[dict]:
    cfg = {**DEFAULT_LAYOUT, **(layout or {})}
    max_chars_per_line = cfg["max_line_chars"]
    line_capacity = max_chars_per_line * cfg["max_lines"]
    cue_width = max_cue_width(cfg)
    cues: list[dict] = []
    previous_end: float | None = None
    for unit in units:
        unit_id = unit["id"]
        text = (final_map.get(unit_id) or "").strip()
        if not text:
            raise ValueError(f"第 {unit_id} 段译文为空")
        chunks = split_text_chunks(text, cue_width)
        if not chunks:
            raise ValueError(f"第 {unit_id} 段译文为空")
        source_text = unit.get("text") or unit.get("source") or ""
        source_parts = _split_source_for_chunks(source_text, chunks)
        hints = (unit_cue_times or {}).get(unit_id)
        hint_spans: list[tuple[float, float]] | None = None
        if isinstance(hints, list) and len(hints) == len(chunks):
            parsed_hints: list[tuple[float, float]] = []
            for hint in hints:
                try:
                    hint_start = float(hint.get("start"))
                    hint_end = float(hint.get("end"))
                except (AttributeError, TypeError, ValueError):
                    break
                if not (math.isfinite(hint_start) and math.isfinite(hint_end)) or hint_end <= hint_start:
                    break
                parsed_hints.append((hint_start, hint_end))
            if len(parsed_hints) == len(chunks):
                hint_spans = parsed_hints
        if hint_spans is None:
            word_hints = _word_timing_hints(unit.get("word_timings"), chunks, cfg["gap"])
            if word_hints:
                hint_spans = [(hint["start"], hint["end"]) for hint in word_hints]
        if hint_spans is not None:
            for i, chunk in enumerate(chunks):
                start = max(0.0, hint_spans[i][0])
                end = max(start + 0.05, hint_spans[i][1])
                if previous_end is not None:
                    start = max(start, previous_end + cfg["gap"])
                    end = max(start + 0.05, end)
                lines = _wrap_two_lines(chunk, max_chars_per_line, cfg["max_lines"])
                cue = {
                    "id": f"c{len(cues) + 1}",
                    "unit_id": unit_id,
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "text": chunk,
                    "lines": lines,
                    "source_text": source_parts[i] if i < len(source_parts) else source_text,
                    "chars": char_count(chunk),
                }
                cues.append(cue)
                previous_end = end
            continue
        weights = [max(display_width(chunk), 0.5) for chunk in chunks]
        total_weight = sum(weights)
        unit_start = max(0.0, float(unit.get("start", 0.0)))
        unit_end = float(unit.get("end", unit_start + 0.1))
        if previous_end is not None:
            # Overlapping source cues are common in rolling auto captions.
            # Never let a later unit start before the previous cue has ended.
            unit_start = max(unit_start, previous_end + cfg["gap"])
        if unit_end <= unit_start + 0.05:
            unit_end = unit_start + 0.1
        unit_duration = max(unit_end - unit_start, 0.1)
        gap = cfg["gap"]
        available = max(0.05, unit_duration - gap * (len(chunks) - 1))
        cursor = unit_start
        for i, chunk in enumerate(chunks):
            piece_duration = available * weights[i] / total_weight if total_weight else available / len(chunks)
            start = cursor
            end = cursor + piece_duration
            lines = _wrap_two_lines(chunk, max_chars_per_line, cfg["max_lines"])
            cue = {
                "id": f"c{len(cues) + 1}",
                "unit_id": unit_id,
                "start": round(start, 3),
                "end": round(end, 3),
                "text": chunk,
                "lines": lines,
                "source_text": source_parts[i] if i < len(source_parts) else source_text,
                "chars": char_count(chunk),
            }
            cues.append(cue)
            previous_end = end
            cursor = end + gap

    # Source subtitle tracks sometimes have gaps smaller than the preferred
    # gap, or slightly overlapping cues. Clip every cue before its successor.
    for i, cue in enumerate(cues):
        cue["start"] = max(0.0, float(cue["start"]))
        cue["end"] = max(cue["start"] + 0.05, float(cue["end"]))
        if i + 1 < len(cues):
            limit = cues[i + 1]["start"] - cfg["gap"]
            if cue["end"] > limit:
                cue["end"] = max(cue["start"] + 0.05, limit)
    for i, cue in enumerate(cues):
        minimum_end = cue["start"] + cfg["min_duration"]
        if cue["end"] < minimum_end:
            limit = None
            if i + 1 < len(cues):
                limit = cues[i + 1]["start"] - cfg["gap"]
            if video_duration:
                limit = (video_duration if limit is None else min(limit, video_duration))
            if limit is None or limit >= minimum_end:
                cue["end"] = minimum_end

    # Word-timed ASR cues should linger briefly after the last spoken word.
    # The extension uses only free time before the next cue, never moving it.
    unit_by_id = {str(unit.get("id")): unit for unit in units}
    for i, cue in enumerate(cues):
        unit = unit_by_id.get(str(cue.get("unit_id")))
        if not unit or not unit.get("word_timings"):
            continue
        limit = float(cue["end"]) + WORD_TAIL_PADDING
        if i + 1 < len(cues):
            limit = min(limit, float(cues[i + 1]["start"]) - cfg["gap"])
        if video_duration:
            limit = min(limit, float(video_duration))
        cue["end"] = max(float(cue["end"]), min(limit, float(cue["end"]) + WORD_TAIL_PADDING))

    for i, cue in enumerate(cues):
        cue["id"] = f"c{i + 1}"
        cue["start"] = round(max(0.0, cue["start"]), 3)
        cue["end"] = round(max(cue["start"] + 0.05, cue["end"]), 3)
        cue["chars"] = char_count(cue["text"])
        cue["cps"] = round(cue["chars"] / max(cue["end"] - cue["start"], 0.01), 2)
        cue["duration"] = round(cue["end"] - cue["start"], 3)
        cue["flags"] = []
    for cue in cues:
        cue["flags"] = _flags_for_cue(cue, cfg)
    return cues


def partition_text_by_weights(text: str, weights: list[float]) -> list[str]:
    """Split a translation into ordered pieces by source-segment weights.

    Used when a source subtitle track has its own cue switch times. The cuts
    land near proportional positions, preferring punctuation and whitespace,
    so a target cue can follow each original source cue's timing.
    """
    text = str(text or "").strip()
    count = len(weights)
    if count <= 0:
        return []
    if count == 1:
        return [text]
    if not text:
        return [""] * count
    safe_weights = [max(1.0, float(weight or 0.0)) for weight in weights]
    total_weight = sum(safe_weights) or 1.0
    length = len(text)
    punctuation = "。！？!?；;，,、：:…"
    boundaries = [0]
    cumulative = 0.0
    for index in range(1, count):
        cumulative += safe_weights[index - 1]
        ideal = length * cumulative / total_weight
        remaining = count - index
        radius = max(2, int(max(1.0, length / count) * 0.4))
        low = max(boundaries[-1], int(round(ideal)) - radius)
        high = min(length, int(round(ideal)) + radius)
        if length >= count:
            low = max(low, boundaries[-1] + 1)
            high = min(high, length - remaining)
        if low > high:
            cut = min(max(int(round(ideal)), boundaries[-1]), length)
            boundaries.append(cut)
            continue
        best_cut = low
        best_score = float("inf")
        for cut in range(low, high + 1):
            previous_char = text[cut - 1] if cut > 0 else ""
            next_char = text[cut] if cut < length else ""
            if previous_char in punctuation:
                penalty = 0.0
            elif next_char.isspace() or previous_char.isspace():
                penalty = 0.4
            elif (
                previous_char.isascii() and previous_char.isalnum()
                and next_char.isascii() and next_char.isalnum()
            ):
                penalty = 2.0
            else:
                penalty = 1.0
            score = penalty + abs(cut - ideal) * 0.02
            if score < best_score:
                best_score = score
                best_cut = cut
        boundaries.append(best_cut)
    boundaries.append(length)
    return [
        text[boundaries[index]:boundaries[index + 1]].strip()
        for index in range(count)
    ]


def build_cues_preserving_source_cues(units: list[dict], final_map: dict[str, str],
                                      layout: dict | None = None,
                                      video_duration: float | None = None) -> list[dict]:
    """Build target cues whose outer boundaries follow original source cues."""
    pseudo_units: list[dict] = []
    pseudo_map: dict[str, str] = {}
    original_ids: dict[str, str] = {}
    for unit in units:
        unit_id = str(unit["id"])
        text = str(final_map.get(unit_id) or "").strip()
        if not text:
            raise ValueError(f"第 {unit_id} 段译文为空")
        source_cues = [
            cue for cue in (unit.get("source_cues") or [])
            if str(cue.get("text") or "").strip()
            and float(cue.get("end") or 0.0) > float(cue.get("start") or 0.0)
        ]
        if not source_cues:
            pseudo_id = f"{unit_id}~0"
            pseudo_units.append({
                "id": pseudo_id,
                "start": float(unit.get("start") or 0.0),
                "end": float(unit.get("end") or 0.0),
                "text": str(unit.get("text") or unit.get("source") or ""),
            })
            pseudo_map[pseudo_id] = text
            original_ids[pseudo_id] = unit_id
            continue
        weights = [max(1.0, float(char_count(str(cue.get("text") or "")))) for cue in source_cues]
        pieces = partition_text_by_weights(text, weights)
        for index, (cue, piece) in enumerate(zip(source_cues, pieces)):
            if not piece:
                continue
            pseudo_id = f"{unit_id}~{index + 1}"
            pseudo_units.append({
                "id": pseudo_id,
                "start": float(cue.get("start") or 0.0),
                "end": float(cue.get("end") or 0.0),
                "text": str(cue.get("text") or ""),
            })
            pseudo_map[pseudo_id] = piece
            original_ids[pseudo_id] = unit_id
    if not pseudo_units:
        return build_cues(units, final_map, layout, video_duration)
    # Original subtitle switches are the contract here. build_cues normally
    # inserts a small gap between target cues; that would shift each source
    # boundary by a frame or two, so use zero gap for these anchored cues.
    anchored_layout = dict(layout or {})
    anchored_layout["gap"] = 0.0
    cues = build_cues(pseudo_units, pseudo_map, anchored_layout, video_duration)
    for cue in cues:
        cue["unit_id"] = original_ids.get(str(cue.get("unit_id")), cue.get("unit_id"))
    return cues


def build_timing_cues(units: list[dict], final_map: dict[str, str],
                      layout: dict | None = None,
                      video_duration: float | None = None,
                      preserve_source_cues: bool = False) -> list[dict]:
    if preserve_source_cues and any(unit.get("source_cues") for unit in units):
        return build_cues_preserving_source_cues(units, final_map, layout, video_duration)
    return build_cues(units, final_map, layout, video_duration)


def extend_short_cues(cues: list[dict], layout: dict | None = None,
                      video_duration: float | None = None) -> int:
    """Extend very short cues into adjacent silence without overlapping.

    This is deliberately conservative: it only uses the free gap before/after
    an existing cue. It never shifts neighbouring cues or invents speech that
    is not there. Returns the number of cues whose start/end were adjusted.
    """
    cfg = {**DEFAULT_LAYOUT, **(layout or {})}
    min_duration = float(cfg["min_duration"])
    gap = float(cfg["gap"])
    changed = 0
    for index, cue in enumerate(cues):
        start = float(cue["start"])
        end = float(cue["end"])
        duration = end - start
        if duration >= min_duration - 0.005:
            continue
        original_start, original_end = start, end
        need = min_duration - duration
        if index + 1 < len(cues):
            max_end = float(cues[index + 1]["start"]) - gap
        elif video_duration:
            max_end = float(video_duration)
        else:
            max_end = end + need
        if max_end > end:
            added = min(need, max_end - end)
            end += added
            need -= added
        if need > 0.005:
            min_start = float(cues[index - 1]["end"]) + gap if index > 0 else 0.0
            if start > min_start:
                taken = min(need, start - min_start)
                start -= taken
                need -= taken
        if abs(start - original_start) > 1e-6 or abs(end - original_end) > 1e-6:
            cue["start"] = round(max(0.0, start), 3)
            cue["end"] = round(end, 3)
            changed += 1
    if changed:
        for cue in cues:
            cue["chars"] = int(cue.get("chars") or char_count(cue.get("text", "")))
            cue["duration"] = round(max(0.0, float(cue["end"]) - float(cue["start"])), 3)
            cue["cps"] = round(cue["chars"] / max(cue["duration"], 0.01), 2)
            cue["flags"] = _flags_for_cue(cue, cfg)
    return changed


def qa_report(cues: list[dict], units: list[dict], layout: dict | None = None) -> dict:
    cfg = {**DEFAULT_LAYOUT, **(layout or {})}
    overlaps = 0
    for i in range(1, len(cues)):
        if cues[i]["start"] < cues[i - 1]["end"] - 0.002:
            overlaps += 1
    empty = sum(1 for cue in cues if not (cue.get("text") or "").strip())
    line_width = sum(1 for cue in cues if any(f["code"] == "line_width" for f in cue.get("flags", [])))
    too_short = sum(1 for cue in cues if any(f["code"] == "duration" for f in cue.get("flags", [])))
    fast = sum(1 for cue in cues if any(f["code"] == "cps" for f in cue.get("flags", [])))
    total_chars = sum(cue.get("chars", 0) for cue in cues)
    total_time = sum(max(cue.get("end", 0) - cue.get("start", 0), 0) for cue in cues)
    avg_cps = round(total_chars / total_time, 2) if total_time > 0 else 0
    warnings: list[str] = []
    for i, cue in enumerate(cues, 1):
        for flag in cue.get("flags", []):
            if flag["code"] != "line_width":
                warnings.append(f"字幕 {i}：{flag['message']}")
    checks = [
        {"key": "timeline", "label": "时间轴无重叠", "passed": overlaps == 0,
         "detail": "没有重叠" if overlaps == 0 else f"{overlaps} 处重叠"},
        {"key": "empty", "label": "无空字幕", "passed": empty == 0,
         "detail": "0 条空字幕" if empty == 0 else f"{empty} 条空字幕"},
        {"key": "line_width", "label": "行宽符合限制", "passed": line_width == 0,
         "detail": "全部在限制内" if line_width == 0 else f"{line_width} 条行宽超限"},
        {"key": "reading", "label": "阅读速度", "passed": fast == 0,
         "detail": "均在舒适区内" if fast == 0 else f"{fast} 条语速偏快（仍可阅读）"},
        {"key": "duration", "label": "字幕时长", "passed": too_short == 0,
         "detail": "时长充足" if too_short == 0 else f"{too_short} 条偏短"},
    ]
    hard_pass = overlaps == 0 and empty == 0 and line_width == 0 and len(cues) > 0
    return {
        "passed": hard_pass,
        "hard_pass": hard_pass,
        "checks": checks,
        "warnings": warnings,
        "stats": {
            "cue_count": len(cues),
            "unit_count": len(units),
            "overlap_count": overlaps,
            "empty_count": empty,
            "line_width_violations": line_width,
            "duration_violations": too_short,
            "cps_violations": fast,
            "avg_cps": avg_cps,
            "total_chars": total_chars,
            "total_time": round(total_time, 2),
        },
        "layout": cfg,
    }


# ---------------------------------------------------------------------------
# Export formats
# ---------------------------------------------------------------------------

def _ms(seconds: float) -> int:
    return max(0, int(round(float(seconds) * 1000)))


def format_srt_time(seconds: float) -> str:
    ms = _ms(seconds)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, millis = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_vtt_time(seconds: float) -> str:
    return format_srt_time(seconds).replace(",", ".")


def format_ass_time(seconds: float) -> str:
    centis = max(0, int(round(float(seconds) * 100)))
    hours, centis = divmod(centis, 360_000)
    minutes, centis = divmod(centis, 6_000)
    secs, c = divmod(centis, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{c:02d}"


def _cue_text(cue: dict) -> str:
    return "\n".join(cue.get("lines") or [cue.get("text", "")])


def to_srt(cues: list[dict], bilingual: bool = False) -> str:
    blocks = []
    for i, cue in enumerate(cues, 1):
        body = _cue_text(cue)
        if bilingual:
            source = (cue.get("source_text") or "").strip()
            if source:
                body = source + "\n" + body
        blocks.append(
            f"{i}\n{format_srt_time(cue['start'])} --> {format_srt_time(cue['end'])}\n{body}"
        )
    return "\n\n".join(blocks) + "\n"


def _vtt_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_vtt(cues: list[dict]) -> str:
    blocks = ["WEBVTT"]
    for cue in cues:
        body = _vtt_escape(_cue_text(cue))
        blocks.append(
            f"{format_vtt_time(cue['start'])} --> {format_vtt_time(cue['end'])}\n{body}"
        )
    return "\n\n".join(blocks) + "\n"


def _ass_escape(text: str) -> str:
    clean = (text or "").replace("{", "｛").replace("}", "｝")
    return "\n".join(line.rstrip() for line in clean.splitlines())


def _ass_color(hex_color: str) -> str:
    color = normalize_subtitle_style({"color": hex_color})["color"]
    red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"&H00{blue:02X}{green:02X}{red:02X}"


def to_ass(cues: list[dict], bilingual: bool = False, style: dict | None = None,
           video_width: float | int | None = 1920,
           video_height: float | int | None = 1080) -> str:
    styled = normalize_subtitle_style(style)
    try:
        width = int(video_width or 1920)
        height = int(video_height or 1080)
    except (TypeError, ValueError):
        width, height = 1920, 1080
    width = max(64, width)
    height = max(64, height)
    font_size = max(12, round(height * styled["font_size"] / 100.0))
    outline = round(height * styled["outline"] / 100.0, 2)
    margin_lr = max(0, round(width * styled["margin_h"] / 100.0))
    margin_v = max(0, round(height * styled["margin_v"] / 100.0))
    alignment = {"left": 1, "center": 2, "right": 3}[styled["alignment"]]
    bold = -1 if styled["bold"] else 0
    shadow = round(max(0.4, height / 1080.0 * 0.7), 2)
    primary = _ass_color(styled["color"])
    source_size = max(12, round(font_size * 0.58))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{styled["font_family"]},{font_size},{primary},&H000000FF,&H00101010,&H80000000,{bold},0,0,0,100,100,0,0,1,{outline},{shadow},{alignment},{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for cue in cues:
        target = _ass_escape(_cue_text(cue)).replace("\n", r"\N")
        cue_duration = max(0.0, float(cue.get("end", 0.0)) - float(cue.get("start", 0.0)))
        fade_ms = 0
        if styled["fade_enabled"] and styled["fade_ms"] > 0:
            # Leave half the cue for each side so the two fades never overlap.
            fade_ms = min(int(round(styled["fade_ms"])),
                          max(0, int(round(cue_duration * 500.0))))
        prefix = f"{{\\fad({fade_ms},{fade_ms})}}" if fade_ms > 0 else ""
        if bilingual:
            source = _ass_escape((cue.get("source_text") or "").strip()).replace("\n", r"\N")
            if source:
                text = (
                    prefix + "{\\fs" + str(source_size) + "\\c&H00B8C0C4&}" + source
                    + r"\N{\fs" + str(font_size) + "\\c" + primary + "&}" + target
                )
            else:
                text = prefix + target
        else:
            text = prefix + target
        lines.append(
            f"Dialogue: 0,{format_ass_time(cue['start'])},{format_ass_time(cue['end'])},"
            f"Default,,0,0,0,,{text}"
        )
    return "\n".join(lines) + "\n"


def write_export_files(cues: list[dict], workdir: Path, style: dict | None = None,
                       video_width: float | int | None = 1920,
                       video_height: float | int | None = 1080) -> dict[str, Path]:
    export_dir = workdir / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "srt": export_dir / "subtitles.srt",
        "bilingual_srt": export_dir / "subtitles_bilingual.srt",
        "vtt": export_dir / "subtitles.vtt",
        "ass": export_dir / "subtitles.ass",
        "bilingual_ass": export_dir / "subtitles_bilingual.ass",
    }
    files["srt"].write_text(to_srt(cues), encoding="utf-8")
    files["bilingual_srt"].write_text(to_srt(cues, bilingual=True), encoding="utf-8")
    files["vtt"].write_text(to_vtt(cues), encoding="utf-8")
    files["ass"].write_text(
        to_ass(cues, style=style, video_width=video_width, video_height=video_height),
        encoding="utf-8",
    )
    files["bilingual_ass"].write_text(
        to_ass(cues, bilingual=True, style=style, video_width=video_width,
               video_height=video_height),
        encoding="utf-8",
    )
    return files
