"""Pipeline orchestration: ingest -> understand -> translate -> review -> timing -> QA -> export."""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ai_alignment import align_job_timing
from asr_segmentation import resegment_asr_source
from jobs import JobManager
from local_media import fetch_local_source, probe_local_media, trim_media_file
from media import download_video, fetch_source
from mqm_profiles import MQM_PROFILES, SEVERITY_WEIGHTS, apply_mqm_weights, resolve_mqm_profile
from providers import LLMClient
from review_triage import build_review_triage, select_review_candidates
from settings import SAMPLES_DIR, STYLE_PRESETS, apply_style_preset, load_settings
from translation_memory import load_translation_memory
from subtitle_engine import (
    DEFAULT_SUBTITLE_STYLE,
    build_timing_cues,
    layout_for_video,
    normalize_subtitle_style,
    qa_report,
    write_export_files,
)
from unit_dedupe import merge_duplicate_units

DEMO_STAGE_PAUSE = 0.26
EXPORT_FORMATS = ["srt", "bilingual_srt", "vtt", "ass", "bilingual_ass", "zip"]


@contextmanager
def _tracked_stage(manager: JobManager, job_id: str, key: str, detail: str = ""):
    manager.stage_start(job_id, key, detail)
    try:
        yield
    except Exception as exc:
        manager.stage_error(job_id, key, str(exc))
        raise


def _load_demo() -> dict:
    return json.loads((SAMPLES_DIR / "demo.json").read_text(encoding="utf-8"))


def _pause(seconds: float = DEMO_STAGE_PAUSE) -> None:
    time.sleep(seconds)


def run_pipeline(job_id: str, manager: JobManager) -> None:
    try:
        job = manager.get(job_id)
        if not job:
            return
        settings = load_settings()
        client = LLMClient(settings)
        demo = bool(job.get("demo"))
        quick_mode = bool(job.get("quick_mode"))
        limit_seconds = max(0, int(job.get("limit_seconds") or 0))
        preset = job.get("style_preset") or "auto"
        preset_label = STYLE_PRESETS.get(preset, STYLE_PRESETS["auto"])["label"]
        workdir = manager.job_dir(job_id)
        workdir.mkdir(parents=True, exist_ok=True)
        manager.start_job(job_id)
        input_info = job.get("input") or ({"type": "demo"} if demo else {"type": "url"})
        input_type = input_info.get("type", "url")

        result: dict = {
            "demo": demo,
            "quick_mode": quick_mode,
            "limit_seconds": limit_seconds,
            "style_preset": preset,
            "source": {},
            "models": {},
            "input_type": input_type,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

        # 1. Ingest ---------------------------------------------------------
        with _tracked_stage(
            manager, job_id, "ingest",
            "演示样片" if demo else ("读取本地视频" if input_type == "local" else "解析链接"),
        ):
            video_path: Path | None = None
            if demo:
                sample = _load_demo()
                units = [dict(unit) for unit in sample["units"]]
                meta = dict(sample["meta"])
                source = {
                    "meta": meta,
                    "language": "en",
                    "source_kind": "demo",
                    "units": units,
                    "raw_cue_count": len(units),
                }
                meta["source_label"] = "演示样片 · 内置英文字幕"
                _pause(0.22)
                manager.log(job_id, "演示模式：载入内置英文字幕样片（不访问网络、不消耗 API）")
            elif input_type == "local":
                filename = input_info.get("filename") or Path(input_info.get("path", "")).name
                manager.log(job_id, f"本地视频：{filename}")
                source_file = Path(input_info.get("path", ""))
                if limit_seconds > 0:
                    try:
                        source_file = trim_media_file(
                            source_file,
                            workdir / f"source_test_{limit_seconds}s{source_file.suffix}",
                            limit_seconds,
                        )
                        manager.log(job_id, f"测试模式：只读取本地文件前 {limit_seconds} 秒。")
                    except Exception as exc:
                        manager.log(job_id, f"截取测试片段失败，改用完整文件：{exc}", "warning")
                source = fetch_local_source(
                    source_file, workdir, settings,
                    lambda message, level="info": manager.log(job_id, message, level),
                    client.transcribe,
                    display_name=input_info.get("filename"),
                )
                units = source["units"]
                meta = source["meta"]
                candidate = source_file
                if candidate.is_file() and meta.get("video_width") and meta.get("video_height"):
                    video_path = candidate
            else:
                probe: dict = {}
                if quick_mode:
                    manager.log(
                        job_id,
                        "快速模式：只使用平台字幕，跳过原视频下载、画面字幕 OCR 和语音识别。",
                    )
                else:
                    # Download once, before source extraction, so burned-in
                    # subtitles can be OCR'd before falling back to audio/ASR.
                    try:
                        if limit_seconds > 0:
                            manager.log(job_id, f"测试模式：只下载并处理前 {limit_seconds} 秒。")
                        manager.log(
                            job_id,
                            "正在下载原视频（用于预览、画面字幕 OCR 和配字幕视频导出）…",
                        )
                        video_path = download_video(
                            job["url"], workdir, settings,
                            duration_limit=limit_seconds or None,
                        )
                        manager.log(
                            job_id,
                            f"原视频已下载：{video_path.name}"
                            f"（{video_path.stat().st_size / 1024 / 1024:.1f} MB）",
                        )
                        try:
                            probe = probe_local_media(video_path)
                            if probe.get("video_width") and probe.get("video_height"):
                                manager.log(
                                    job_id,
                                    f"原视频分辨率：{probe['video_width']}x{probe['video_height']}",
                                )
                        except Exception as probe_exc:
                            manager.log(job_id, f"读取原视频尺寸失败：{probe_exc}", "warning")
                    except Exception as exc:
                        if limit_seconds > 0:
                            try:
                                manager.log(
                                    job_id,
                                    f"分段下载失败，尝试完整下载后截取前 {limit_seconds} 秒：{exc}",
                                    "warning",
                                )
                                full_video = download_video(job["url"], workdir, settings)
                                video_path = trim_media_file(
                                    full_video,
                                    workdir / f"source_test_{limit_seconds}s{full_video.suffix}",
                                    limit_seconds,
                                )
                                probe = probe_local_media(video_path)
                            except Exception as fallback_exc:
                                video_path = None
                                manager.log(
                                    job_id,
                                    f"测试片段准备失败，仍尝试读取平台字幕或音频转写：{fallback_exc}",
                                    "warning",
                                )
                        else:
                            video_path = None
                            manager.log(
                                job_id,
                                f"原视频下载失败，仍尝试读取平台字幕或音频转写"
                                f"（预览、画面字幕 OCR 和配字幕视频导出将不可用）：{exc}",
                                "warning",
                            )
                ocr_video = video_path if (
                    video_path is not None
                    and probe.get("video_width")
                    and probe.get("video_height")
                ) else None
                source = fetch_source(
                    job["url"], workdir, settings,
                    lambda message, level="info": manager.log(job_id, message, level),
                    client.transcribe,
                    video_path=ocr_video,
                    platform_only=quick_mode,
                    limit_seconds=limit_seconds or None,
                )
                units = source["units"]
                meta = source["meta"]
                if probe.get("video_width") and probe.get("video_height"):
                    meta["video_width"] = probe["video_width"]
                    meta["video_height"] = probe["video_height"]
                if probe.get("duration"):
                    meta["duration"] = max(float(meta.get("duration") or 0), probe["duration"])
                if limit_seconds > 0:
                    meta["duration"] = min(float(meta.get("duration") or limit_seconds), float(limit_seconds))

            if source.get("source_kind") in {"asr", "local_asr"}:
                if source.get("word_segmented"):
                    manager.log(
                        job_id,
                        "使用 Whisper 词级时间戳切分 ASR 句子，跳过语言模型重分句。",
                    )
                    units = source.get("units") or units
                else:
                    units = resegment_asr_source(
                        client, source,
                        lambda message, level="info": manager.log(job_id, message, level),
                    )
                    source["units"] = units

            if video_path is not None:
                if meta.get("video_width") and meta.get("video_height"):
                    manager.set_video_path(job_id, str(video_path))
                    result["video_url"] = f"/api/jobs/{job_id}/video"
                else:
                    manager.log(job_id, "原视频里没有视频画面，本次只生成字幕。", "warning")
                    video_path = None
        source_kind = source.get("source_kind", "")
        preserve_source_cues = source_kind in {
            "manual", "auto", "local_subtitle", "ocr", "local_ocr",
        }
        result["meta"] = meta
        result["source"] = {
            "kind": source_kind,
            "label": meta.get("source_label", ""),
            "language": source.get("language", ""),
            "raw_cue_count": source.get("raw_cue_count", len(units)),
        }
        manager.stage_done(
            job_id, "ingest",
            f"{meta.get('source_label') or '原文'} · {len(units)} 段",
        )
        video_context = {
            "title": meta.get("title", ""),
            "uploader": meta.get("uploader", ""),
            "genre": (result.get("style") or {}).get("genre", ""),
            "source_kind": source.get("source_kind", ""),
            "source_label": meta.get("source_label", ""),
            "language": source.get("language", ""),
            "is_asr": source.get("source_kind") in (
                "asr", "local_asr", "auto", "ocr", "local_ocr",
            ),
        }

        # 2. Understand -----------------------------------------------------
        with _tracked_stage(manager, job_id, "understand", "阅读内容并生成风格档案"):
            if demo:
                sample = _load_demo()
                style = apply_style_preset(sample["style"], preset)
                glossary = list(sample["glossary"])
                profile_id = resolve_mqm_profile(None, style)
                profile_reason = ""
                _pause(0.34)
            else:
                analysis = client.analyze_content(meta, units, preset_label)
                style = apply_style_preset(analysis["style"], preset)
                glossary = analysis["glossary"]
                profile_id = resolve_mqm_profile(analysis.get("mqm_profile"), style)
                profile_reason = str(analysis.get("mqm_reason") or "")
                manager.log(
                    job_id,
                    f"内容理解完成：{style.get('genre')} / {len(glossary)} 个术语",
                )
            profile = MQM_PROFILES[profile_id]
            manager.log(
                job_id,
                f"风格档案：{style.get('genre')} · {style.get('register')}",
            )
            manager.log(
                job_id,
                f"MQM 权重档案：{profile['label']}（{profile_id}）",
            )
        result["style"] = style
        result["glossary"] = glossary
        result["mqm"] = {
            "profile": profile_id,
            "label": profile["label"],
            "description": profile["description"],
            "weights": dict(profile["weights"]),
            "severity_weights": dict(SEVERITY_WEIGHTS),
            "reason": profile_reason,
            "policy": "style_aware_v1",
        }
        video_context["genre"] = style.get("genre", "")
        video_context["mqm_profile"] = profile_id
        video_context["mqm_profile_label"] = profile["label"]
        video_context["mqm_weights"] = dict(profile["weights"])
        result["models"]["translate"] = "demo-translator" if demo else client.model
        result["models"]["review"] = "demo-reviewer" if demo else client.review_model
        result["models"]["asr"] = "demo-fixture" if demo else client.asr_model
        manager.stage_done(
            job_id, "understand",
            f"{style.get('genre', '视频')} · {len(glossary)} 个术语",
        )

        # 3. Translate ------------------------------------------------------
        with _tracked_stage(manager, job_id, "translate", "AI 正在翻译"):
            if demo:
                draft_map = {unit["id"]: unit["draft"] for unit in units}
                _pause(0.55)
                manager.log(job_id, "模拟翻译：保留初稿，稍后由模拟审校给出润色版本")
            else:
                draft_map = client.translate_units(
                    units, style, glossary, preset_label, video_context=video_context
                )
                before_dedupe = dict(draft_map)
                draft_map = client.resplit_duplicate_units(
                    units, draft_map, style, glossary, preset_label,
                    video_context=video_context,
                )
                deduped = sum(
                    1 for uid, text in draft_map.items()
                    if text != before_dedupe.get(uid)
                )
                units, draft_map, merged_duplicates = merge_duplicate_units(units, draft_map)
                manager.log(job_id, f"翻译完成：{len(draft_map)} 段")
                if deduped:
                    manager.log(job_id, f"相邻字幕去重：重新分配了 {deduped} 段译文")
                if merged_duplicates:
                    manager.log(job_id, f"重复识别字幕合并：合并并删除 {merged_duplicates} 条同一句内的重复字幕")
                polish_enabled = os.environ.get("ROAST_STYLE_POLISH", "1").strip().lower() not in {
                    "0", "false", "no", "off", "disabled",
                }
                if polish_enabled:
                    try:
                        polished = client.polish_units(
                            units, draft_map, style, glossary, preset_label,
                            video_context=video_context,
                        )
                        changed_polish = sum(
                            1 for uid, text in draft_map.items()
                            if polished.get(uid) and polished[uid] != text
                        )
                        draft_map = polished
                        manager.log(job_id, f"中文自然表达润色完成：{changed_polish} 段调整")
                    except Exception as exc:
                        manager.log(
                            job_id,
                            f"中文润色失败，保留原译：{exc}",
                            "warning",
                        )
            for unit in units:
                unit["draft"] = draft_map[unit["id"]]
        manager.stage_done(job_id, "translate", f"{len(units)} 段中文初稿")

        # 4. Review ---------------------------------------------------------
        with _tracked_stage(manager, job_id, "review", "MQM 诊断 → 定向修复 → 只读验收"):
            if demo:
                sample = _load_demo()
                revisions = {unit["id"]: unit["revised"] for unit in sample["units"]}
                issues = list(sample["issues"])
                _pause(0.55)
            else:
                exemplars = load_translation_memory(exclude_job_id=job_id)
                manager.log(
                    job_id,
                    f"翻译记忆：{len(exemplars)} 条高质量示例可供诊断/修复检索",
                )
                review_result = client.review_units(
                    units, draft_map, style, glossary, preset_label,
                    video_context=video_context, exemplars=exemplars,
                )
                revisions = review_result["revisions"]
                issues = review_result["issues"]
                major_count = sum(1 for issue in issues if issue.get("severity") == "major")
                resolved_count = sum(1 for issue in issues if issue.get("resolved"))
                manager.log(
                    job_id,
                    f"审校完成：诊断 {len(issues)} 个问题（{major_count} 个重要），"
                    f"定向修复 {len(revisions)} 段，只读验收通过 {resolved_count} 条",
                )
            mqm_summary = apply_mqm_weights(issues, len(units), profile_id, style)
            result["mqm"].update(mqm_summary)
            manager.log(
                job_id,
                f"MQM 加权：{profile['label']} · 剩余加权罚分 "
                f"{mqm_summary['remaining_penalty']}（每 100 段 "
                f"{mqm_summary['penalty_per_100_units']}）",
            )
            final_map: dict[str, str] = {}
            for unit in units:
                uid = unit["id"]
                revised = (revisions.get(uid) or "").strip()
                final_map[uid] = revised or draft_map[uid]
                unit["revised"] = final_map[uid]
            changed = sum(1 for uid in final_map if final_map[uid] != draft_map[uid])
            issue_counts: dict[str, int] = {}
            unresolved_counts: dict[str, int] = {}
            for issue in issues:
                uid = issue.get("unit_id", "")
                issue_counts[uid] = issue_counts.get(uid, 0) + 1
                if issue.get("resolved") is False:
                    unresolved_counts[uid] = unresolved_counts.get(uid, 0) + 1
            unit_rows = [
                {
                    "id": unit["id"],
                    "start": unit.get("start", 0),
                    "end": unit.get("end", 0),
                    "source": unit.get("text", ""),
                    "draft": draft_map[unit["id"]],
                    "translation": final_map[unit["id"]],
                    "changed": final_map[unit["id"]] != draft_map[unit["id"]],
                    "issue_count": issue_counts.get(unit["id"], 0),
                    "unresolved_count": unresolved_counts.get(unit["id"], 0),
                    **({
                        "source_cues": unit.get("source_cues") or [],
                    } if preserve_source_cues and unit.get("source_cues") else {}),
                    **({
                        "word_timings": unit.get("word_timings") or [],
                    } if unit.get("word_timings") else {}),
                }
                for unit in units
            ]
        manager.stage_done(
            job_id, "review",
            f"{len(issues)} 个问题 · {changed} 段修复 · "
            f"{sum(1 for issue in issues if issue.get('resolved'))} 条验收通过",
        )

        # 5. Timing ---------------------------------------------------------
        subtitle_style = normalize_subtitle_style(DEFAULT_SUBTITLE_STYLE)
        result["subtitle_style"] = subtitle_style
        video_width = float(meta.get("video_width") or 1920)
        video_height = float(meta.get("video_height") or 1080)
        layout = layout_for_video(subtitle_style, video_width, video_height)
        use_source_cue_timing = preserve_source_cues and any(
            unit.get("source_cues") for unit in units
        )
        with _tracked_stage(
            manager, job_id, "timing",
            "按原字幕切换时间对轴" if use_source_cue_timing else "锚定原文时间并断行",
        ):
            cues = build_timing_cues(
                units, final_map, layout, meta.get("duration") or None,
                preserve_source_cues=use_source_cue_timing,
            )
            result["timing_mode"] = (
                "source_cues" if use_source_cue_timing
                else ("word_timed" if source.get("word_segmented") else "unit_proportional")
            )
            if demo:
                _pause(0.30)
            manager.log(
                job_id,
                f"对轴完成：{len(cues)} 条字幕（"
                + ("按原字幕切换时间分组" if use_source_cue_timing else (
                    "词级时间切分" if source.get("word_segmented") else "单句切分"
                ))
                + f"，每块 ≤{layout.get('max_cue_chars', layout['max_line_chars'] * layout['max_lines'])} 字，"
                f"每行 ≤{layout['max_line_chars']} 字，最多 {layout['max_lines']} 行，"
                f"阅读速度上限 {layout['max_cps']} 字/秒）",
            )
        manager.stage_done(
            job_id, "timing",
            f"{len(cues)} 条字幕 · " + (
                "原字幕切换" if use_source_cue_timing else (
                    "词级时间切分" if source.get("word_segmented") else "单句切分"
                )
            ),
        )

        # ASR tasks use the local forced aligner by default. The aligner gets
        # word timestamps from the original audio and re-times every split
        # target cue to the speaker's actual rhythm. Keep the deterministic
        # result as a safe fallback when the local model is unavailable.
        auto_align = os.environ.get("ROAST_AUTO_AI_ALIGN", "1").strip().lower() not in {
            "0", "false", "no", "off", "disabled",
        }
        if auto_align and not demo and source_kind in {"asr", "local_asr"} and not source.get("word_segmented"):
            result["units"] = unit_rows
            result["meta"] = meta
            result["cues"] = cues
            result["subtitle_style"] = subtitle_style
            result["layout"] = layout
            result["issues"] = issues
            manager.log(
                job_id,
                "ASR 任务默认启用 AI 对轴：使用本地 Qwen3-ForcedAligner 对齐说话节奏…",
            )
            try:
                aligned_result = align_job_timing(
                    {**job, "result": result},
                    workdir,
                    log=lambda message: manager.log(job_id, message),
                )
                result = aligned_result
                cues = result.get("cues") or cues
                result["timing_mode"] = "ai_aligned"
                report = result.get("ai_alignment") or {}
                manager.log(
                    job_id,
                    f"默认 AI 对轴已应用：{report.get('aligned_units', 0)}/"
                    f"{report.get('unit_count', 0)} 段对齐，"
                    f"{report.get('fallback_units', 0)} 段保留确定性时间。",
                )
            except Exception as exc:
                manager.log(
                    job_id,
                    f"默认 AI 对轴不可用，保留确定性对轴：{exc}",
                    "warning",
                )

        # 5b. Post-verification review triage --------------------------------
        model_triage: dict[str, dict] = {}
        if not demo and unit_rows:
            candidates = select_review_candidates(
                unit_rows, issues, cues, source_kind, max_candidates=12,
            )
            if candidates:
                try:
                    model_triage = client.triage_ambiguous_units(
                        candidates, final_map, issues, style, glossary, preset_label,
                        video_context=video_context, max_flags=4,
                    )
                except Exception as exc:
                    manager.log(
                        job_id,
                        f"人工复核分诊的模型判断失败，使用规则信号：{exc}",
                        "warning",
                    )
        triage = build_review_triage(
            unit_rows, issues, cues, source_kind, model_flags=model_triage,
        )
        for row in unit_rows:
            row.pop("review_level", None)
            row.pop("review_score", None)
            row.pop("review_reasons", None)
            row.pop("review_note", None)
            fields = triage["unit_fields"].get(row["id"])
            if fields:
                row.update(fields)
        result["review_flags"] = triage["flags"]
        result["review_summary"] = triage["summary"]
        manager.log(
            job_id,
            f"人工复核分诊：强制 {triage['summary']['mandatory']} 条，"
            f"建议 {triage['summary']['recommended']} 条"
            f"（建议上限 {triage['summary']['max_suggested']} 条）",
        )

        # 6. QA -------------------------------------------------------------
        with _tracked_stage(manager, job_id, "qa", "检查时间轴、行宽、空字幕、语速"):
            qa = qa_report(cues, units, layout)
            if demo:
                _pause(0.26)
            if qa["passed"]:
                manager.log(job_id, "质量检查通过：" + " · ".join(
                    f"{check['label']} {check['detail']}" for check in qa["checks"][:3]
                ))
            else:
                manager.log(job_id, "质量检查发现硬性问题，导出前请留意", "warning")
        manager.stage_done(
            job_id, "qa",
            "硬性检查全部通过" if qa["passed"] else "有检查项未通过",
        )

        # 7. Export ---------------------------------------------------------
        with _tracked_stage(manager, job_id, "export", "写出 SRT / VTT / ASS"):
            write_export_files(cues, workdir, subtitle_style, video_width, video_height)
            if demo:
                _pause(0.24)
            manager.log(job_id, "已生成 SRT、双语 SRT、VTT、ASS、双语 ASS 导出文件")
        manager.stage_done(job_id, "export", "5 个字幕文件已就绪")

        result.update({
            "units": unit_rows,
            "cues": cues,
            "issues": issues,
            "layout": layout,
            "qa": qa,
            "changed_count": changed,
            "exports": {
                fmt: f"/api/jobs/{job_id}/export?format={fmt}"
                for fmt in EXPORT_FORMATS
            },
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        })
        manager.set_result(job_id, result)
        manager.finish(job_id)
    except Exception as exc:
        manager.fail(job_id, str(exc) or exc.__class__.__name__)
