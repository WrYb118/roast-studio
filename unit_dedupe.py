"""Merge subtitles that were recognized/translated twice in one sentence.

This is deliberately narrower than general text deduplication: it only
collapses adjacent units when their translations contain each other or share
a boundary phrase, and when the source cues still look like one sentence
(short continuation or substantial overlap). Separate dialogue lines that
merely repeat a phrase are left alone.
"""
from __future__ import annotations

import copy
import re


def _form(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).casefold()


def _is_marker(text: str) -> bool:
    return bool(re.fullmatch(r"\s*[\[【(（].*?[\]】)）]\s*", str(text or "")))


def _boundary_overlap(left: str, right: str) -> int:
    left = str(left or "").rstrip()
    right = str(right or "").lstrip()
    for size in range(min(len(left), len(right)), 1, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def _source_text(unit: dict) -> str:
    return str(unit.get("source") or unit.get("text") or "")


def _short_continuation(previous: dict, current: dict) -> bool:
    prev_source = _form(_source_text(previous))
    next_source = _form(_source_text(current))
    return bool(
        len(prev_source) >= 12
        and 0 < len(next_source) <= 8
        and len(next_source) / len(prev_source) <= 0.45
    )


def _same_sentence_duplicate(previous: dict, current: dict,
                             previous_text: str, current_text: str) -> bool:
    if _is_marker(_source_text(previous)) or _is_marker(_source_text(current)):
        return False
    left, right = _form(previous_text), _form(current_text)
    if not left or not right:
        return False
    # One translation is wholly repeated in the other: the shorter is the
    # redundant recognition/translation of the same subtitle.
    if len(left) >= 2 and left in right:
        return True
    if len(right) >= 2 and right in left:
        return True
    overlap = _boundary_overlap(previous_text, current_text)
    if overlap < 2:
        return False
    return bool(_short_continuation(previous, current) or overlap >= 4)


def _merge_text(previous: str, current: str) -> str:
    previous = str(previous or "").strip()
    current = str(current or "").strip()
    if not previous:
        return current
    if not current:
        return previous
    left, right = _form(previous), _form(current)
    if len(left) >= 2 and left in right:
        return current
    if len(right) >= 2 and right in left:
        return previous
    overlap = _boundary_overlap(previous, current)
    if overlap:
        return (previous.rstrip() + current.lstrip()[overlap:]).strip()
    return previous + current


def merge_duplicate_units(units: list[dict],
                          text_map: dict[str, str]) -> tuple[list[dict], dict[str, str], int]:
    """Return ``(units, text_map, merged_count)`` with redundant units merged.

    The timestamp range of a merged unit is the union of the collapsed source
    cues, so the same sentence remains on screen for the whole original span.
    """
    result_units: list[dict] = []
    result_map: dict[str, str] = {}
    merged_count = 0
    index = 0
    while index < len(units):
        current = copy.deepcopy(units[index])
        current_id = str(current.get("id") or "")
        current_text = str(text_map.get(current_id) or "")
        while index + 1 < len(units):
            following = units[index + 1]
            following_id = str(following.get("id") or "")
            following_text = str(text_map.get(following_id) or "")
            if not _same_sentence_duplicate(current, following, current_text, following_text):
                break
            current_text = _merge_text(current_text, following_text)
            current["start"] = min(float(current.get("start") or 0.0),
                                   float(following.get("start") or 0.0))
            current["end"] = max(float(current.get("end") or 0.0),
                                 float(following.get("end") or 0.0))
            source = _source_text(current).strip() + " " + _source_text(following).strip()
            if "text" in current:
                current["text"] = source.strip()
            current["source"] = source.strip()
            current["source_cues"] = [{
                "start": current["start"],
                "end": current["end"],
                "text": source.strip(),
            }]
            if current.get("word_timings") or following.get("word_timings"):
                current["word_timings"] = [
                    *list(current.get("word_timings") or []),
                    *list(following.get("word_timings") or []),
                ]
            index += 1
            merged_count += 1
        result_units.append(current)
        result_map[current_id] = current_text
        index += 1
    return result_units, result_map, merged_count
