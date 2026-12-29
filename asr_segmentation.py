"""LLM-assisted sentence segmentation for raw ASR cues.

The Whisper/cloud ASR output is usually a sequence of short timed fragments.
Before translation we let the configured language model regroup consecutive
fragments into natural sentence units. The model only chooses boundaries: it
never rewrites, reorders or drops source text. Every returned group is
validated against the exact ordered input IDs, and any provider failure falls
back to the deterministic ASR units already produced by the pipeline.
"""
from __future__ import annotations

import re
from typing import Any

_ABBREVIATIONS = re.compile(
    r"(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|no|fig|inc|ltd|co)\.)\s*$",
    re.I,
)


def _word_text(item: dict) -> str:
    return re.sub(r"\s+", " ", str(item.get("word") or item.get("text") or "")).strip()


def _words_text(words: list[dict]) -> str:
    text = re.sub(r"\s+", " ", " ".join(_word_text(item) for item in words)).strip()
    return re.sub(
        r"(?<=[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])\s+"
        r"(?=[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])",
        "",
        text,
    )


def _ends_sentence(text: str) -> bool:
    return bool(re.search(r'[.!?。！？…]["\')\]]*$', (text or "").strip()))


def _ends_clause(text: str) -> bool:
    return bool(re.search(r'[,;:，；：]["\')\]]*$', (text or "").strip()))


def segment_asr_words(words: list[dict], duration: float | None = None) -> list[dict]:
    """Build sentence-like cues from Whisper word timestamps.

    Word timestamps are the primary timing source for local ASR: sentence
    punctuation and long speaker pauses decide cue boundaries, so cue times
    follow the original speech instead of an even split of a long segment.
    """
    cleaned: list[dict] = []
    for item in words or []:
        text = _word_text(item)
        if not text:
            continue
        try:
            start = float(item.get("start") or 0.0)
            end = float(item.get("end") or start)
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        cleaned.append({"start": start, "end": end, "text": text})
    if not cleaned:
        return []

    groups: list[list[dict]] = []
    current: list[dict] = []
    for index, word in enumerate(cleaned):
        if current:
            previous = current[-1]
            duration_so_far = word["end"] - current[0]["start"]
            gap = word["start"] - previous["end"]
            text = _words_text(current)
            numeric_continuation = bool(re.fullmatch(r"[\d.,:/\\-]+", _word_text(word)))
            clause_break = (
                _ends_clause(text)
                and not numeric_continuation
                and (
                    len(current) >= 5
                    or (len(current) >= 3 and duration_so_far >= 3.0)
                )
            )
            boundary = (
                _ends_sentence(text)
                or clause_break
                or (gap >= 0.75 and duration_so_far >= 1.0)
                or len(current) >= 40
                or duration_so_far >= 16.0
            )
            if boundary:
                groups.append(current)
                current = []
        current.append(word)
    if current:
        groups.append(current)

    cues: list[dict] = []
    for group in groups:
        text = _words_text(group)
        if not text:
            continue
        cues.append({
            "start": round(group[0]["start"], 3),
            "end": round(group[-1]["end"], 3),
            "text": text,
            "words": [
                {"start": round(item["start"], 3), "end": round(item["end"], 3), "text": item["text"]}
                for item in group
            ],
        })
    return cues


def word_cues_to_units(cues: list[dict]) -> list[dict]:
    """One source cue per translation unit, keeping word timing for split cues."""
    units: list[dict] = []
    for cue in cues or []:
        try:
            start = float(cue.get("start") or 0.0)
            end = float(cue.get("end") or 0.0)
        except (TypeError, ValueError):
            continue
        text = str(cue.get("text") or "").strip()
        if not text or end <= start:
            continue
        words = [
            {
                "start": float(item.get("start") or 0.0),
                "end": float(item.get("end") or 0.0),
                "text": str(item.get("text") or ""),
            }
            for item in (cue.get("words") or [])
            if str(item.get("text") or "").strip()
        ]
        units.append({
            "id": f"u{len(units) + 1}",
            "start": start,
            "end": end,
            "text": text,
            "source_cues": [{"start": start, "end": end, "text": text}],
            **({"word_timings": words} if words else {}),
        })
    return units


def _split_text_sentences(text: str) -> list[str]:
    """Split a long ASR segment at clear sentence punctuation only."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return []
    parts = re.split(
        r'(?<=[.!?])\s+(?=[A-Z0-9"\'(])|(?<=[。！？…])\s*',
        clean,
    )
    merged: list[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if merged and _ABBREVIATIONS.search(merged[-1]):
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return merged


def _split_cue_sentences(cues: list[dict]) -> list[dict]:
    """Create sentence-sized pseudo cues with proportionally interpolated times."""
    result: list[dict] = []
    for cue in cues:
        try:
            start = float(cue.get("start") or 0.0)
            end = float(cue.get("end") or start)
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        text = re.sub(r"\s+", " ", str(cue.get("text") or "")).strip()
        if not text:
            continue
        pieces = _split_text_sentences(text)
        if len(pieces) <= 1:
            result.append({"start": start, "end": end, "text": text})
            continue
        weights = [max(1, len(piece)) for piece in pieces]
        total = sum(weights)
        cursor = start
        for index, (piece, weight) in enumerate(zip(pieces, weights)):
            piece_end = end if index == len(pieces) - 1 else start + (end - start) * (sum(weights[:index + 1]) / total)
            result.append({
                "start": round(cursor, 3),
                "end": round(max(cursor + 0.01, piece_end), 3),
                "text": piece,
            })
            cursor = piece_end
    return result


def _chunks(cues: list[dict], max_cues: int = 80, max_chars: int = 6500) -> list[list[int]]:
    chunks: list[list[int]] = []
    current: list[int] = []
    chars = 0
    for index, cue in enumerate(cues):
        cost = len(str(cue.get("text") or "")) + 24
        if current and (len(current) >= max_cues or chars + cost > max_chars):
            chunks.append(current)
            current = []
            chars = 0
        current.append(index)
        chars += cost
    if current:
        chunks.append(current)
    return chunks


def _as_cue_id(value: Any) -> str:
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return f"c{value}"
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.fullmatch(r"(?:c|cue|segment)?\s*(\d+)", text, re.I)
    return f"c{int(match.group(1))}" if match else ""


def _normalize_groups(payload: Any, expected: list[str]) -> list[list[str]] | None:
    if isinstance(payload, dict):
        raw_groups = payload.get("groups")
        if raw_groups is None:
            raw_groups = payload.get("segments")
    else:
        raw_groups = payload
    if not isinstance(raw_groups, list):
        return None
    groups: list[list[str]] = []
    for group in raw_groups:
        if isinstance(group, dict):
            ids = group.get("ids") or group.get("cues") or group.get("segments") or group.get("cue_ids")
        else:
            ids = group
        if not isinstance(ids, list):
            return None
        normalized = [_as_cue_id(item) for item in ids]
        if not normalized or any(not item for item in normalized):
            return None
        groups.append(normalized)
    flattened = [item for group in groups for item in group]
    if flattened != expected:
        return None
    return groups


def _prompt(language: str, cues: list[dict], chunk: list[int]) -> tuple[str, str]:
    system = (
        "You are an ASR subtitle segmentation editor. You do not translate or rewrite text. "
        "The input is an ordered list of ASR segment IDs with timestamps and source text. "
        "Group consecutive segments into complete natural sentences or short utterances. "
        "Merge sentence fragments, but split when a sentence ends. "
        "Every segment ID must appear exactly once, in the original order; never drop, duplicate, "
        "reorder, or split an ID. Keep groups under about 20 seconds / 120 words when possible, "
        "but never split a sentence just to satisfy that limit. "
        "Return JSON only: {\"groups\": [[\"c1\",\"c2\"], ...]}."
    )
    lines = []
    for index in chunk:
        cue = cues[index]
        lines.append(
            f"[c{index + 1}] {float(cue.get('start') or 0):.2f}-"
            f"{float(cue.get('end') or 0):.2f}: {cue.get('text') or ''}"
        )
    user = f"Language: {language or 'unknown'}\nASR segments:\n" + "\n".join(lines)
    return system, user


def _build_units(cues: list[dict], groups: list[list[str]]) -> list[dict]:
    units: list[dict] = []
    for group in groups:
        group_cues = [cues[int(item[1:]) - 1] for item in group]
        text = re.sub(r"\s+", " ", " ".join(str(cue.get("text") or "") for cue in group_cues)).strip()
        if not text:
            continue
        units.append({
            "id": f"u{len(units) + 1}",
            "start": float(group_cues[0].get("start") or 0.0),
            "end": float(group_cues[-1].get("end") or 0.0),
            "text": text,
            "source_cues": [
                {
                    "start": float(cue.get("start") or 0.0),
                    "end": float(cue.get("end") or 0.0),
                    "text": str(cue.get("text") or ""),
                }
                for cue in group_cues
            ],
        })
    return units


def resegment_asr_source(client: Any, source: dict, log=None) -> list[dict]:
    """Return LLM-regrouped ASR units, or the original units on any failure."""
    fallback = list(source.get("units") or [])
    raw_cues = source.get("raw_cues") or []
    if not raw_cues:
        return fallback

    def say(message: str, level: str = "info") -> None:
        if not log:
            return
        try:
            log(message, level)
        except TypeError:
            log(message)

    if not getattr(client, "configured", lambda: False)():
        say("模型 API 未配置，保留 ASR 原始分句。")
        return fallback
    cues = _split_cue_sentences(raw_cues)
    if not cues:
        return fallback
    all_groups: list[list[str]] = []
    try:
        for chunk in _chunks(cues):
            expected = [f"c{index + 1}" for index in chunk]
            system, user = _prompt(str(source.get("language") or ""), cues, chunk)
            payload = client.chat_json(system, user, temperature=0.0)
            groups = _normalize_groups(payload, expected)
            if groups is None:
                raise ValueError("模型返回的分句结果没有完整覆盖有序片段")
            all_groups.extend(groups)
        units = _build_units(cues, all_groups)
        if not units:
            raise ValueError("模型重新分句后没有可用文本")
        say(
            f"语言模型重新划分 ASR 句子：{len(raw_cues)} 个语音片段 → "
            f"{len(units)} 个翻译单元。"
        )
        return units
    except Exception as exc:
        say(f"语言模型重新分句失败，保留 ASR 原始分句：{exc}", "warning")
        return fallback
