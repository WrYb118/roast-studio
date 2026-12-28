"""Rebuild cues, QA and subtitle exports after manual transcript/style edits."""
from __future__ import annotations

from pathlib import Path

from subtitle_engine import (
    DEFAULT_SUBTITLE_STYLE,
    build_timing_cues,
    layout_for_video,
    normalize_subtitle_style,
    qa_report,
    write_export_files,
)


def rebuild_after_edit(job: dict, workdir: Path, style: dict | None = None) -> dict:
    result = job.get("result") or {}
    meta = result.get("meta") or {}
    styled = normalize_subtitle_style(style or result.get("subtitle_style") or DEFAULT_SUBTITLE_STYLE)
    width = float(meta.get("video_width") or 1920)
    height = float(meta.get("video_height") or 1080)
    units = result.get("units") or []
    final_map = {unit["id"]: str(unit.get("translation") or "") for unit in units}
    layout = layout_for_video(styled, width, height)
    cues = build_timing_cues(
        units, final_map, layout, meta.get("duration") or None,
        preserve_source_cues=result.get("timing_mode") == "source_cues",
    )
    qa = qa_report(cues, units, layout)
    write_export_files(cues, workdir, styled, width, height)
    result.update({
        "cues": cues,
        "qa": qa,
        "layout": layout,
        "subtitle_style": styled,
    })
    # Any deterministic rebuild (style change, manual translation edit)
    # replaces AI-aligned cue times, so stale alignment metadata is cleared.
    # Keep the key with a null value because patch_result merges fields.
    result["ai_alignment"] = None
    return result
