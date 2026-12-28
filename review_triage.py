"""Post-verification triage: mark a small set of units for human review.

This is a high-precision, read-only signal combiner. It never changes a
translation or re-enters the repair loop. Mandatory flags are reserved for
unresolved major issues; optional flags need multiple independent signals and
are capped to a small percentage of the video.
"""
from __future__ import annotations

from collections import defaultdict


_SOURCE_RISK = {"ocr", "local_ocr", "auto", "asr", "local_asr"}


def _source_text(unit: dict) -> str:
    return str(unit.get("source") or unit.get("text") or "")


def _is_resolved(issue: dict) -> bool:
    return issue.get("resolved") is True


def _is_major(issue: dict) -> bool:
    return str(issue.get("severity") or "").lower() == "major"


def _cue_layout_by_unit(cues: list[dict]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = defaultdict(list)
    for cue in cues or []:
        flags = cue.get("flags") or []
        if not flags:
            continue
        uid = str(cue.get("unit_id") or "")
        if not uid:
            continue
        for flag in flags:
            code = str(flag.get("code") or "").strip()
            if code:
                result[uid].append(code)
    return result


def _cue_confidence_by_unit(units: list[dict]) -> dict[str, float]:
    result: dict[str, float] = {}
    for unit in units:
        scores = []
        for cue in unit.get("source_cues") or []:
            try:
                value = float(cue.get("ocr_confidence"))
            except (TypeError, ValueError):
                continue
            scores.append(value)
        if scores:
            result[str(unit.get("id") or "")] = min(scores)
    return result


def _unit_signals(unit: dict, issues: list[dict], source_kind: str,
                  layout_flags: list[str], low_confidence: bool) -> dict:
    unresolved_minor = [i for i in issues if not _is_major(i) and not _is_resolved(i)]
    major_unresolved = [i for i in issues if _is_major(i) and not _is_resolved(i)]
    partial = [
        i for i in issues
        if str(i.get("verification_status") or "") in ("partial", "unresolved")
    ]
    mandatory_reasons: list[str] = []
    if major_unresolved:
        mandatory_reasons.append("仍有重要问题未通过验收")
    if partial and any(_is_major(i) for i in partial):
        reason = "验收只部分通过"
        if reason not in mandatory_reasons:
            mandatory_reasons.append(reason)

    signals: dict[str, tuple[str, float]] = {}
    if unresolved_minor:
        signals["unresolved_minor"] = ("仍有轻微问题未通过验收", 3.0)
    if str(unit.get("changed")) in ("True", "true", "1") or unit.get("changed") is True:
        if int(unit.get("issue_count") or 0) >= 2:
            signals["repair_heavy"] = ("译文经过多次修复", 1.0)
    if source_kind in _SOURCE_RISK:
        signals["source_noisy"] = ("原文来自 OCR/ASR/自动字幕", 1.0)
    if layout_flags:
        signals["qa_layout"] = ("字幕排版/时长提示", 1.0)
    if low_confidence:
        signals["low_ocr_confidence"] = ("OCR 置信度偏低", 2.0)
    return {
        "mandatory_reasons": mandatory_reasons,
        "signals": signals,
        "issues": issues,
        "major_unresolved": major_unresolved,
        "unresolved_minor": unresolved_minor,
    }


def select_review_candidates(units: list[dict], issues: list[dict], cues: list[dict],
                             source_kind: str, max_candidates: int = 12) -> list[dict]:
    """Pick a small, risk-weighted candidate set for the optional LLM pass."""
    by_unit: dict[str, list[dict]] = defaultdict(list)
    for issue in issues or []:
        by_unit[str(issue.get("unit_id") or "")].append(issue)
    layout = _cue_layout_by_unit(cues)
    confidence = _cue_confidence_by_unit(units)
    scored: list[tuple[float, int, dict]] = []
    for index, unit in enumerate(units):
        uid = str(unit.get("id") or "")
        info = _unit_signals(
            unit, by_unit.get(uid, []), source_kind,
            layout.get(uid, []), confidence.get(uid, 1.0) < 0.85,
        )
        if info["mandatory_reasons"]:
            continue
        signals = info["signals"]
        if len(signals) < 2:
            continue
        score = sum(weight for _label, weight in signals.values())
        scored.append((score, index, unit))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [unit for _score, _index, unit in scored[:max(1, int(max_candidates))]]


def build_review_triage(units: list[dict], issues: list[dict], cues: list[dict],
                        source_kind: str, model_flags: dict[str, dict] | None = None,
                        max_suggested: int | None = None) -> dict:
    """Return flags plus per-unit fields for a read-only review queue."""
    by_unit: dict[str, list[dict]] = defaultdict(list)
    for issue in issues or []:
        by_unit[str(issue.get("unit_id") or "")].append(issue)
    layout = _cue_layout_by_unit(cues)
    confidence = _cue_confidence_by_unit(units)
    model_flags = model_flags if isinstance(model_flags, dict) else {}
    if max_suggested is None:
        # Aim for a very small review queue: at most 5%, with a hard cap of 10.
        max_suggested = min(10, max(1, round(len(units) * 0.05)))

    mandatory: list[dict] = []
    suggested: list[dict] = []
    for index, unit in enumerate(units):
        uid = str(unit.get("id") or "")
        info = _unit_signals(
            unit, by_unit.get(uid, []), source_kind,
            layout.get(uid, []), confidence.get(uid, 1.0) < 0.85,
        )
        base_reasons = list(info["mandatory_reasons"])
        signals = info["signals"]
        model = model_flags.get(uid) or {}
        try:
            model_conf = float(model.get("confidence") or 0.0)
        except (TypeError, ValueError):
            model_conf = 0.0
        model_reasons = [str(item) for item in (model.get("reasons") or []) if str(item).strip()]
        if model_conf >= 0.8 and model_reasons:
            signals = {**signals, "model_ambiguity": ("模型判断存在歧义", 3.0 * min(1.0, model_conf))}

        if base_reasons:
            reasons = base_reasons
            score = 100.0
            level = "mandatory"
        else:
            # Single signals are deliberately ignored; require corroboration.
            score = sum(weight for _label, weight in signals.values())
            signal_count = len(signals)
            model_only = set(signals) == {"model_ambiguity"}
            if model_only and model_conf < 0.85:
                continue
            if not model_only and (signal_count < 2 or score < 3.0):
                continue
            if model_only and model_conf >= 0.85:
                score = max(score, 4.0)
            reasons = [label for label, _weight in signals.values()]
            level = "recommended"
        item = {
            "unit_id": uid,
            "level": level,
            "score": round(score, 2),
            "reasons": reasons,
            "note": str(model.get("note") or ""),
            "index": index,
        }
        if level == "mandatory":
            mandatory.append(item)
        else:
            suggested.append(item)

    suggested.sort(key=lambda item: (-item["score"], item["index"]))
    suggested = suggested[:max(0, int(max_suggested))]
    flags = sorted(mandatory + suggested, key=lambda item: item["index"])
    # Remove ordering helper from the serialized payload.
    for item in flags:
        item.pop("index", None)
    unit_fields: dict[str, dict] = {}
    for item in flags:
        unit_fields[item["unit_id"]] = {
            "review_level": item["level"],
            "review_score": item["score"],
            "review_reasons": item["reasons"],
            "review_note": item["note"],
        }
    return {
        "flags": flags,
        "unit_fields": unit_fields,
        "summary": {
            "mandatory": len(mandatory),
            "recommended": len(suggested),
            "total": len(flags),
            "max_suggested": max(0, int(max_suggested)),
        },
    }
