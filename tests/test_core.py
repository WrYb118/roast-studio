"""Offline unit tests for the first Roast Studio slice."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

import settings

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ai_alignment
from asr_segmentation import resegment_asr_source, segment_asr_words, word_cues_to_units
from media import (
    MediaError,
    cues_to_units,
    download_audio,
    fetch_source,
    group_cues_to_units,
    normalize_cue_timeline,
    normalize_video_url,
    parse_asr_payload,
    parse_json3,
    parse_timed_text,
)
from local_media import fetch_local_source
from providers import LLMClient
from subtitle_ocr import (
    _imread_unicode,
    group_ocr_samples,
    merge_progressive_cues,
    ocr_result_usable,
    select_subtitle_text,
)
from unit_dedupe import merge_duplicate_units
from mqm_profiles import MQM_PROFILES, apply_mqm_weights, profile_catalog_text, resolve_mqm_profile
from review_triage import build_review_triage, select_review_candidates
from translation_memory import load_translation_memory, retrieve_examples
from subtitle_engine import (
    DEFAULT_LAYOUT,
    _word_timing_hints,
    DEFAULT_SUBTITLE_STYLE,
    build_cues,
    build_timing_cues,
    display_width,
    extend_short_cues,
    partition_text_by_weights,
    format_ass_time,
    format_srt_time,
    layout_for_video,
    normalize_subtitle_style,
    qa_report,
    split_sentences,
    split_text_chunks,
    to_ass,
    to_srt,
    to_vtt,
    write_export_files,
)


class SubtitleEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sample = json.loads((ROOT / "samples" / "demo.json").read_text(encoding="utf-8"))
        cls.units = cls.sample["units"]
        cls.final = {unit["id"]: unit["revised"] for unit in cls.units}

    def test_demo_cues_are_readable(self) -> None:
        cues = build_cues(self.units, self.final, video_duration=self.sample["meta"]["duration"])
        self.assertGreaterEqual(len(cues), len(self.units))
        for cue in cues:
            self.assertGreater(cue["end"], cue["start"])
            for line in cue["lines"]:
                self.assertLessEqual(display_width(line), 18.45, line)
        for previous, current in zip(cues, cues[1:]):
            self.assertLessEqual(previous["end"], current["start"])
        joined = "\n".join("".join(cue["lines"]) for cue in cues)
        self.assertIn("想法", joined)  # word-aware line breaks keep 想法 together
        self.assertIn("干净利落", joined)
        qa = qa_report(cues, self.units)
        self.assertTrue(qa["passed"])
        self.assertEqual(qa["stats"]["overlap_count"], 0)
        self.assertEqual(qa["stats"]["empty_count"], 0)
        self.assertLessEqual(qa["stats"]["cps_violations"], 0)

    def test_export_formats(self) -> None:
        cues = build_cues(self.units, self.final)
        srt = to_srt(cues)
        self.assertIn("00:00:00,350 --> 00:00:01,139", srt)
        self.assertIn("有没有想过", srt)
        bilingual = to_srt(cues, bilingual=True)
        self.assertIn("Ever wonder why", bilingual)
        vtt = to_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT"))
        ass = to_ass(cues)
        self.assertIn("[Events]", ass)
        self.assertIn("Dialogue: 0,", ass)
        self.assertNotIn("-->", ass)
        with tempfile.TemporaryDirectory() as tmp:
            files = write_export_files(cues, Path(tmp))
            for path in files.values():
                self.assertTrue(path.exists(), path)
                self.assertGreater(path.stat().st_size, 50)
        self.assertEqual(format_srt_time(3661.234), "01:01:01,234")
        self.assertEqual(format_ass_time(3661.234), "1:01:01.23")

    def test_text_is_split_at_punctuation_first(self) -> None:
        cues = build_cues(
            [{"id": "u1", "start": 0, "end": 10, "text": "x"}],
            {"u1": "第一句很短。第二句明显更长一些，用来测试断句和分行是否自然，同时也确认每行不会太宽。"},
        )
        self.assertGreaterEqual(len(cues), 2)
        self.assertTrue(cues[0]["text"].endswith(("。", "，")))
        self.assertTrue(all(not flag["code"] == "line_width" for cue in cues for flag in cue["flags"]))

    def test_cues_do_not_merge_sentences_and_stay_short(self) -> None:
        cues = build_cues(
            [{"id": "u1", "start": 0, "end": 12, "text": "x"}],
            {"u1": "第一句很短。第二句也很短！第三句稍微长一点，需要按逗号继续切开，看看会不会落在同一个字幕里。"},
        )
        self.assertGreaterEqual(len(cues), 3)
        self.assertEqual(cues[0]["text"], "第一句很短。")
        for cue in cues:
            sentence_ends = sum(cue["text"].count(mark) for mark in "。！？!?")
            self.assertLessEqual(sentence_ends, 1, cue["text"])
            self.assertLessEqual(
                display_width(cue["text"]),
                DEFAULT_LAYOUT["max_cue_chars"] + 0.01,
                cue["text"],
            )
        self.assertGreaterEqual(len(split_sentences("第一句。第二句！")), 2)

    def test_long_sentence_without_comma_stays_within_vertical_line_width(self) -> None:
        cues = build_cues(
            [{"id": "u1", "start": 0, "end": 8, "text": "x"}],
            {"u1": "就是展示一下皇家速递加炸弹塔的组合有多强。"},
            layout={"max_line_chars": 10, "max_lines": 2, "max_cue_chars": 20},
        )
        self.assertGreaterEqual(len(cues), 2)
        for cue in cues:
            self.assertFalse(any(flag["code"] == "line_width" for flag in cue["flags"]), cue)
            for line in cue["lines"]:
                self.assertLessEqual(display_width(line), 10.45, line)

    def test_overlapping_units_still_produce_monotonic_cues(self) -> None:
        cues = build_cues(
            [
                {"id": "u1", "start": 0, "end": 5, "text": "one"},
                {"id": "u2", "start": 2, "end": 6, "text": "two"},
            ],
            {"u1": "第一句。", "u2": "第二句。"},
        )
        for previous, current in zip(cues, cues[1:]):
            self.assertLessEqual(previous["end"], current["start"])

    def test_partition_text_by_weights_covers_all_text(self) -> None:
        pieces = partition_text_by_weights("第一句话。第二段内容，第三部分！", [1, 2, 1])
        self.assertEqual(len(pieces), 3)
        self.assertTrue(all(piece for piece in pieces))
        self.assertEqual("".join(pieces), "第一句话。第二段内容，第三部分！")

    def test_source_cue_switches_are_preserved(self) -> None:
        units = [{
            "id": "u1", "start": 0.0, "end": 10.0, "text": "A BB CCC",
            "source_cues": [
                {"start": 0.0, "end": 2.0, "text": "A"},
                {"start": 3.0, "end": 6.0, "text": "BB"},
                {"start": 7.0, "end": 10.0, "text": "CCC"},
            ],
        }]
        cues = build_timing_cues(
            units, {"u1": "第一句话。第二段内容，第三部分！"}, DEFAULT_LAYOUT,
            10.0, preserve_source_cues=True,
        )
        starts = {round(cue["start"], 3) for cue in cues}
        self.assertTrue({0.0, 3.0, 7.0}.issubset(starts))
        self.assertLessEqual(cues[-1]["end"], 10.0)

    def test_short_cues_extend_only_into_available_gaps(self) -> None:
        cues = [
            {"start": 0.0, "end": 1.0, "text": "上一句。", "lines": ["上一句。"]},
            {"start": 2.0, "end": 2.2, "text": "太短的一句。", "lines": ["太短的一句。"]},
            {"start": 2.5, "end": 4.5, "text": "下一句。", "lines": ["下一句。"]},
        ]
        changed = extend_short_cues(cues, {"min_duration": 0.7, "gap": 0.06}, 10)
        self.assertEqual(changed, 1)
        self.assertGreaterEqual(cues[1]["end"] - cues[1]["start"], 0.699)
        self.assertLessEqual(cues[0]["end"], cues[1]["start"] - 0.06 + 0.001)
        self.assertLessEqual(cues[1]["end"], cues[2]["start"] - 0.06 + 0.001)
        self.assertIn("cps", cues[1])
        self.assertGreaterEqual(cues[1]["start"], 0.0)

    def test_ai_sentence_mapping_and_explicit_cue_times(self) -> None:
        source = "One sentence. Two sentence."
        tokens = [
            {"text": "One", "start": 0.0, "end": 0.4},
            {"text": "sentence", "start": 0.4, "end": 0.8},
            {"text": "Two", "start": 1.0, "end": 1.2},
            {"text": "sentence", "start": 1.2, "end": 1.5},
        ]
        source_sentences, spans = ai_alignment._source_sentence_spans(source, tokens, 0.0, 2.0)
        self.assertEqual(len(source_sentences), 2)
        self.assertIsNotNone(spans[0])
        self.assertIsNotNone(spans[1])
        self.assertAlmostEqual(spans[0][0], 0.0)
        self.assertAlmostEqual(spans[1][1], 1.5)
        target_sentences = ["第一句。", "第二句。"]
        mapped = ai_alignment._assign_target_sentence_spans(source_sentences, spans, target_sentences)
        self.assertIsNotNone(mapped)
        self.assertEqual(len(mapped), 2)
        hints = ai_alignment._cue_hints_from_sentence_spans(target_sentences, mapped, 20, 0.06)
        self.assertEqual(len(hints), 2)
        cues = build_cues(
            [{"id": "u1", "start": 0, "end": 2, "text": source}],
            {"u1": "第一句。第二句。"},
            unit_cue_times={"u1": hints},
        )
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0]["start"], mapped[0][0], places=2)
        self.assertAlmostEqual(cues[1]["start"], mapped[1][0], places=2)

    def test_ai_token_timing_follows_speaker_pauses_for_long_sentence(self) -> None:
        target = "这是一个很长的汉语句子，需要拆成多个字幕块来跟上说话者的节奏，不能平均分配每一段的时长。"
        chunks = ai_alignment.split_sentence_chunks(target, 20)
        self.assertEqual(len(chunks), 3)
        tokens = [
            {"text": "This", "start": 0.0, "end": 0.3},
            {"text": "is", "start": 0.3, "end": 0.5},
            {"text": "a", "start": 0.5, "end": 0.6},
            {"text": "long", "start": 0.6, "end": 1.0},
            {"text": "sentence", "start": 1.0, "end": 1.5},
            {"text": "with", "start": 2.5, "end": 2.8},
            {"text": "a", "start": 2.8, "end": 2.9},
            {"text": "pause", "start": 2.9, "end": 3.2},
            {"text": "and", "start": 3.2, "end": 3.5},
            {"text": "several", "start": 3.5, "end": 4.0},
            {"text": "parts", "start": 4.0, "end": 4.5},
        ]
        hints = ai_alignment._cue_hints_from_sentence_spans(
            [target], [(0.0, 4.5)], 20, 0.06, tokens,
        )
        self.assertIsNotNone(hints)
        self.assertEqual(len(hints), 3)
        self.assertAlmostEqual(hints[0]["end"], 1.0, places=2)
        self.assertAlmostEqual(hints[1]["end"], 3.5, places=2)
        self.assertNotAlmostEqual(hints[1]["end"] - hints[1]["start"], 4.5 / 3, places=1)

    def test_word_timed_cues_linger_without_overlap(self) -> None:
        units = [
            {
                "id": "u1", "start": 0.0, "end": 1.5, "text": "source one",
                "word_timings": [
                    {"start": 0.0, "end": 0.5, "text": "source"},
                    {"start": 0.5, "end": 1.5, "text": "one"},
                ],
            },
            {
                "id": "u2", "start": 2.0, "end": 3.0, "text": "source two",
                "word_timings": [
                    {"start": 2.0, "end": 2.5, "text": "source"},
                    {"start": 2.5, "end": 3.0, "text": "two"},
                ],
            },
        ]
        cues = build_cues(units, {"u1": "第一句。", "u2": "第二句。"})
        self.assertGreater(cues[0]["end"], 1.5)
        self.assertAlmostEqual(cues[0]["end"], 1.68, places=2)
        self.assertLessEqual(cues[0]["end"], cues[1]["start"] - 0.06 + 0.001)

    def test_split_text_chunks_keeps_short_words_and_clauses(self) -> None:
        text = "雷曼兄弟的倒闭并非2008年金融危机的起因，但它是一股具有历史级分量的重要催化剂。"
        chunks = split_text_chunks(text, 20)
        self.assertEqual(
            chunks,
            ["雷曼兄弟的倒闭并非2008年金融危机的起因，", "但它是一股具有历史级分量的重要催化剂。"],
        )
        self.assertIn("起因", chunks[0])

    def test_subtitle_style_changes_ass_and_vertical_layout(self) -> None:
        style = normalize_subtitle_style({
            "font_family": "SimHei",
            "font_size": 7.0,
            "color": "#FFE27A",
            "bold": False,
            "outline": 0.4,
            "alignment": "left",
            "margin_v": 18,
            "margin_h": 6,
        })
        self.assertEqual(style["color"], "#ffe27a")
        self.assertEqual(style["font_family"], "SimHei")
        self.assertFalse(style["bold"])
        portrait = layout_for_video(style, 1080, 2316)
        landscape = layout_for_video(style, 1920, 1080)
        self.assertLessEqual(portrait["max_line_chars"], landscape["max_line_chars"])
        self.assertGreaterEqual(portrait["max_line_chars"], 3)
        cue = {"start": 0, "end": 2, "text": "测试字幕", "lines": ["测试字幕"], "source_text": "test"}
        ass = to_ass([cue], style=style, video_width=1080, video_height=2316)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 2316", ass)
        self.assertIn("Style: Default,SimHei,162,&H007AE2FF", ass)
        self.assertIn(",0,0,0,0,100,100,0,0,1,9.26,", ass)
        self.assertIn(",1,65,65,417,1", ass)
        fallback = normalize_subtitle_style({"font_family": "Missing Font", "color": "red", "alignment": "diagonal"})
        self.assertEqual(fallback["font_family"], DEFAULT_SUBTITLE_STYLE["font_family"])
        self.assertEqual(fallback["color"], "#ffffff")
        self.assertEqual(fallback["alignment"], "center")

    def test_subtitle_fade_can_be_toggled(self) -> None:
        cue = {"start": 0, "end": 2, "text": "测试字幕", "lines": ["测试字幕"]}
        with_fade = to_ass([cue], style={"fade_enabled": True, "fade_ms": 250})
        without_fade = to_ass([cue], style={"fade_enabled": False, "fade_ms": 250})
        self.assertIn(r"{\fad(250,250)}", with_fade)
        self.assertNotIn(r"\fad(", without_fade)
        short = to_ass([{"start": 0, "end": 0.3, "text": "短", "lines": ["短"]}],
                       style={"fade_enabled": True, "fade_ms": 250})
        self.assertIn(r"{\fad(150,150)}", short)

    def test_merges_duplicate_subtitles_within_one_sentence(self) -> None:
        units = [
            {"id": "u13", "start": 45.76, "end": 50.39, "source": "でも辞めるつもりは毛頭なかった決意が固まっているから手すりを乗り越えて向こう側", "source_cues": [{"start": 45.76, "end": 50.39, "text": "向こう側"}]},
            {"id": "u14", "start": 50.5, "end": 50.93, "source": "に行く", "source_cues": [{"start": 50.5, "end": 50.93, "text": "に行く"}]},
        ]
        merged, mapping, count = merge_duplicate_units(units, {
            "u13": "我翻过栏杆，到另一边",
            "u14": "到另一边去。",
        })
        self.assertEqual(count, 1)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["start"], 45.76)
        self.assertEqual(merged[0]["end"], 50.93)
        self.assertEqual(mapping["u13"], "我翻过栏杆，到另一边去。")
        self.assertEqual(len(merged[0]["source_cues"]), 1)

    def test_separate_fragments_without_duplicate_are_kept(self) -> None:
        units = [
            {"id": "u1", "start": 0, "end": 1, "source": "这是一个比较长的前句"},
            {"id": "u2", "start": 1, "end": 1.5, "source": "去。"},
        ]
        merged, mapping, count = merge_duplicate_units(units, {"u1": "这是前句", "u2": "去。"})
        self.assertEqual(count, 0)
        self.assertEqual(len(merged), 2)
        self.assertEqual(mapping["u2"], "去。")


class ReviewTriageTests(unittest.TestCase):
    def test_unresolved_major_is_mandatory(self) -> None:
        units = [{"id": "u1", "source": "x", "issue_count": 1, "unresolved_count": 1}]
        issues = [{
            "unit_id": "u1", "category": "accuracy/mistranslation",
            "severity": "major", "resolved": False,
        }]
        triage = build_review_triage(units, issues, [], "ocr")
        self.assertEqual(triage["summary"]["mandatory"], 1)
        self.assertEqual(triage["flags"][0]["level"], "mandatory")

    def test_single_source_risk_does_not_trigger_review(self) -> None:
        units = [{"id": f"u{i}", "source": "normal sentence"} for i in range(1, 21)]
        triage = build_review_triage(units, [], [], "ocr")
        self.assertEqual(triage["flags"], [])

    def test_review_queue_is_capped_and_requires_multiple_signals(self) -> None:
        units = [
            {"id": f"u{i}", "source": "x", "changed": True, "issue_count": 2, "unresolved_count": 1}
            for i in range(1, 101)
        ]
        issues = [
            {"unit_id": f"u{i}", "category": "accuracy/mistranslation",
             "severity": "minor", "resolved": False}
            for i in range(1, 101)
        ]
        triage = build_review_triage(units, issues, [], "ocr")
        self.assertLessEqual(triage["summary"]["recommended"], 5)
        self.assertGreater(triage["summary"]["recommended"], 0)
        self.assertTrue(all(flag["level"] == "recommended" for flag in triage["flags"]))

    def test_model_flag_requires_high_confidence(self) -> None:
        units = [{"id": "u1", "source": "ambiguous source"}]
        triage = build_review_triage(
            units, [], [], "manual",
            model_flags={"u1": {"confidence": 0.9, "reasons": ["ambiguous_referent"]}},
        )
        self.assertEqual(triage["flags"][0]["level"], "recommended")


class MqmProfileTests(unittest.TestCase):
    def test_detected_style_selects_matching_profile(self) -> None:
        self.assertEqual(
            resolve_mqm_profile(None, {"genre": "奇幻轻小说风有声剧", "register": "中二战斗与吐槽"}),
            "literary",
        )
        self.assertIn("technical", profile_catalog_text())
        self.assertIn("literary", MQM_PROFILES)

    def test_profile_weights_are_applied_to_issue_penalties(self) -> None:
        issues = [
            {"category": "accuracy/mistranslation", "severity": "major", "resolved": True},
            {"category": "style/awkward", "severity": "minor", "resolved": False},
        ]
        summary = apply_mqm_weights(issues, 10, "literary")
        self.assertEqual(summary["profile"], "literary")
        self.assertAlmostEqual(issues[0]["mqm_weight"], 5.5, places=2)
        self.assertAlmostEqual(issues[1]["mqm_weight"], 0.8, places=2)
        self.assertAlmostEqual(summary["total_penalty"], 6.3, places=2)
        self.assertAlmostEqual(summary["remaining_penalty"], 0.8, places=2)
        self.assertAlmostEqual(summary["penalty_per_100_units"], 8.0, places=2)


class MediaParserTests(unittest.TestCase):
    def test_bilibili_share_url_is_normalized(self) -> None:
        normalized = normalize_video_url(
            "https://www.bilibili.com/video/BV1GJ411x7h7?spm_id_from=333.337&vd_source=abc&p=2"
        )
        self.assertEqual(normalized, "https://www.bilibili.com/video/BV1GJ411x7h7?p=2")

    def test_bilibili_match_identifies_links_without_cookie_detection(self) -> None:
        from media import is_bilibili_url

        self.assertTrue(is_bilibili_url("https://www.bilibili.com/video/BV1GJ411x7h7"))
        self.assertTrue(is_bilibili_url("https://b23.tv/abc"))
        self.assertFalse(is_bilibili_url("https://www.youtube.com/watch?v=Gm7CT30D7Jw"))

    def test_bilibili_ytdlp_call_skips_cookie_configuration(self) -> None:
        from unittest.mock import patch
        from media import _run_ytdlp

        result = subprocess.CompletedProcess(args=[], returncode=0, stdout="{}", stderr="")
        with patch("media.subprocess.run", return_value=result) as run:
            _run_ytdlp(
                ["https://www.bilibili.com/video/BV1GJ411x7h7"],
                {"cookies_mode": "file", "cookies_file": "C:/should-not-be-read.txt"},
            )
        command = run.call_args.args[0]
        self.assertNotIn("--cookies", command)

    def test_vtt_and_srt(self) -> None:
        vtt = """WEBVTT

NOTE this is a comment

00:00:00.200 --> 00:00:02.000
<v Speaker>Hello <i>world</i>.

00:00:02.000 --> 00:00:04.000
Hello world.

00:00:04.100 --> 00:00:06.000
Second &amp; last line.
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub.vtt"
            path.write_text(vtt, encoding="utf-8")
            cues = parse_timed_text(path)
        self.assertEqual([cue["text"] for cue in cues], ["Hello world.", "Second & last line."])
        self.assertAlmostEqual(cues[0]["end"], 4.0)
        units = group_cues_to_units(cues)
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["text"], "Hello world.")
        self.assertEqual(units[1]["text"], "Second & last line.")

        srt = "1\n00:00:01,000 --> 00:00:03,500\nBonjour\n\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub.srt"
            path.write_text(srt, encoding="utf-8")
            cues = parse_timed_text(path)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]["text"], "Bonjour")
        self.assertAlmostEqual(cues[0]["start"], 1.0)

    def test_json3(self) -> None:
        payload = {
            "events": [
                {"tStartMs": 100, "dDurationMs": 1500, "segs": [{"utf8": "Hello "}, {"utf8": "there"}]},
                {"tStartMs": 1700, "dDurationMs": 1200, "segs": [{"utf8": "General Kenobi"}]},
                {"tStartMs": 3000, "dDurationMs": 800, "segs": []},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub.en.json3"
            path.write_text(json.dumps(payload), encoding="utf-8")
            cues = parse_json3(path)
        self.assertEqual([cue["text"] for cue in cues], ["Hello there", "General Kenobi"])
        self.assertAlmostEqual(cues[0]["start"], 0.1)
        self.assertAlmostEqual(cues[1]["end"], 2.9)

    def test_json3_word_offsets_prevent_display_window_overlap(self) -> None:
        payload = {
            "events": [
                {
                    "tStartMs": 0, "dDurationMs": 3000,
                    "segs": [{"utf8": "Hello ", "tOffsetMs": 0}, {"utf8": "there", "tOffsetMs": 400}],
                },
                {
                    "tStartMs": 1000, "dDurationMs": 1000,
                    "segs": [{"utf8": "World", "tOffsetMs": 0}],
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub.en.json3"
            path.write_text(json.dumps(payload), encoding="utf-8")
            cues = parse_json3(path)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0]["end"], 0.65)
        self.assertLess(cues[0]["end"], cues[1]["start"])
        self.assertAlmostEqual(cues[1]["end"], 1.25)

    def test_overlapping_source_cues_are_normalized(self) -> None:
        cues = normalize_cue_timeline([
            {"start": 0.0, "end": 4.0, "text": "A"},
            {"start": 2.0, "end": 6.0, "text": "B"},
        ])
        self.assertEqual(len(cues), 2)
        self.assertLessEqual(cues[0]["end"], cues[1]["start"])

    def test_asr_plain_text_fallback(self) -> None:
        cues = parse_asr_payload({"text": "First sentence. Second sentence."}, 4.0)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[-1]["end"], 4.0)
        self.assertAlmostEqual(cues[0]["start"], 0.0)

    def test_partial_audio_download_uses_ffmpeg_location(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            audio = workdir / "audio.webm"
            audio.write_bytes(b"audio")
            proc = Mock()
            proc.stdout = str(audio) + "\n"
            proc.returncode = 0
            with patch("media._run_ytdlp", return_value=proc) as run:
                result = download_audio(
                    "https://example.test/video", workdir,
                    {"cookies_mode": "none"}, duration_limit=120,
                )
        args = run.call_args.args[0]
        self.assertEqual(result, audio)
        self.assertIn("--download-sections", args)
        self.assertIn("--ffmpeg-location", args)


class AsrSegmentationTests(unittest.TestCase):
    class _FakeClient:
        def __init__(self, payload):
            self.payload = payload
            self.calls = []

        def configured(self) -> bool:
            return True

        def chat_json(self, system, user, **kwargs):
            self.calls.append((system, user, kwargs))
            return self.payload

    def test_resegment_asr_source_groups_raw_cues(self) -> None:
        raw = [
            {"start": 0.0, "end": 2.0, "text": "Hello there."},
            {"start": 2.0, "end": 4.0, "text": "How are you?"},
            {"start": 4.0, "end": 6.0, "text": "I am fine."},
        ]
        fallback = [{"id": "u1", "start": 0.0, "end": 6.0, "text": "fallback"}]
        client = self._FakeClient({"groups": [["c1", "c2"], ["c3"]]})
        units = resegment_asr_source(
            client,
            {"raw_cues": raw, "units": fallback, "language": "en"},
        )
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["text"], "Hello there. How are you?")
        self.assertEqual(units[0]["start"], 0.0)
        self.assertEqual(units[0]["end"], 4.0)
        self.assertEqual(units[1]["text"], "I am fine.")
        self.assertEqual(units[1]["end"], 6.0)
        self.assertTrue(client.calls)

    def test_resegment_asr_source_splits_internal_sentences(self) -> None:
        raw = [{"start": 0.0, "end": 4.0, "text": "Hello there. How are you?"}]
        fallback = [{"id": "u1", "start": 0.0, "end": 4.0, "text": "fallback"}]
        client = self._FakeClient({"groups": [["c1"], ["c2"]]})
        units = resegment_asr_source(
            client,
            {"raw_cues": raw, "units": fallback, "language": "en"},
        )
        self.assertEqual([unit["text"] for unit in units], ["Hello there.", "How are you?"])
        self.assertAlmostEqual(units[0]["start"], 0.0)
        self.assertGreater(units[1]["start"], 0.0)
        self.assertAlmostEqual(units[-1]["end"], 4.0)

    def test_resegment_asr_source_falls_back_on_invalid_groups(self) -> None:
        raw = [
            {"start": 0.0, "end": 2.0, "text": "Hello there."},
            {"start": 2.0, "end": 4.0, "text": "How are you?"},
        ]
        fallback = [{"id": "u1", "start": 0.0, "end": 4.0, "text": "fallback"}]
        client = self._FakeClient({"groups": [["c1", "c3"]]})
        units = resegment_asr_source(
            client,
            {"raw_cues": raw, "units": fallback, "language": "en"},
        )
        self.assertEqual(units, fallback)

    def test_segment_asr_words_uses_punctuation_and_pauses(self) -> None:
        words = [
            {"word": "Hello", "start": 0.0, "end": 0.4},
            {"word": "world.", "start": 0.4, "end": 0.9},
            {"word": "Next", "start": 1.4, "end": 1.7},
            {"word": "sentence?", "start": 1.7, "end": 2.4},
        ]
        cues = segment_asr_words(words, 3.0)
        self.assertEqual([cue["text"] for cue in cues], ["Hello world.", "Next sentence?"])
        self.assertEqual(cues[0]["start"], 0.0)
        self.assertEqual(cues[0]["end"], 0.9)
        units = word_cues_to_units(cues)
        self.assertEqual(len(units), 2)
        self.assertEqual(len(units[0]["word_timings"]), 2)
        self.assertEqual(units[0]["word_timings"][1]["end"], 0.9)

    def test_segment_asr_words_splits_at_clause_punctuation(self) -> None:
        words = [
            {"word": "one", "start": 0.0, "end": 0.2},
            {"word": "two", "start": 0.2, "end": 0.4},
            {"word": "three", "start": 0.4, "end": 0.6},
            {"word": "four", "start": 0.6, "end": 0.7},
            {"word": "five,", "start": 0.7, "end": 0.9},
            {"word": "six", "start": 1.6, "end": 1.8},
            {"word": "seven.", "start": 1.8, "end": 2.2},
        ]
        cues = segment_asr_words(words, 3.0)
        self.assertEqual([cue["text"] for cue in cues], ["one two three four five,", "six seven."])
        self.assertAlmostEqual(cues[0]["end"], 0.9)
        self.assertAlmostEqual(cues[1]["start"], 1.6)

    def test_segment_asr_words_keeps_date_continuation(self) -> None:
        words = [
            {"word": "Obviously", "start": 4.16, "end": 4.56},
            {"word": "ended", "start": 4.56, "end": 5.18},
            {"word": "on", "start": 5.18, "end": 5.54},
            {"word": "Friday,", "start": 5.54, "end": 5.92},
            {"word": "January", "start": 6.4, "end": 6.64},
            {"word": "1st,", "start": 6.64, "end": 7.4},
            {"word": "2010.", "start": 7.46, "end": 8.0},
        ]
        cues = segment_asr_words(words, 8.0)
        self.assertEqual(len(cues), 1)
        self.assertIn("2010", cues[0]["text"])
        self.assertEqual(cues[0]["end"], 8.0)

    def test_word_timing_hints_follow_source_speech(self) -> None:
        words = [
            {"start": 0.0, "end": 0.2, "text": "one"},
            {"start": 0.2, "end": 0.5, "text": "two"},
            {"start": 1.8, "end": 2.0, "text": "three"},
            {"start": 2.0, "end": 2.4, "text": "four"},
        ]
        hints = _word_timing_hints(words, ["第一块", "第二块"], 0.06)
        self.assertIsNotNone(hints)
        self.assertEqual(len(hints), 2)
        self.assertAlmostEqual(hints[0]["end"], 0.5)
        self.assertAlmostEqual(hints[1]["start"], 1.8)


class OcrTests(unittest.TestCase):
    @staticmethod
    def _box(text: str, x: float, y: float, width: float, height: float, score: float = 0.9) -> dict:
        return {
            "text": text, "score": score,
            "x0": x, "x1": x + width, "y0": y, "y1": y + height,
            "cx": x + width / 2, "cy": y + height / 2,
            "width": width, "height": height,
        }

    def test_group_ocr_samples_merges_flicker_and_keeps_cues_apart(self) -> None:
        samples = [
            (0.0, "Hello there.", 0.95), (0.5, "Hello there", 0.93),
            (1.0, "", 0.0),
            (2.0, "Second line.", 0.91), (2.5, "Second line.", 0.92),
        ]
        cues = group_ocr_samples(samples, 3.0, 0.5)
        self.assertEqual([cue["text"] for cue in cues], ["Hello there.", "Second line."])
        self.assertGreaterEqual(cues[0]["end"], 0.75)
        self.assertLessEqual(cues[0]["end"], cues[1]["start"] + 0.002)
        self.assertGreaterEqual(cues[1]["end"], 2.75)

    def test_group_ocr_samples_drops_persistent_overlay(self) -> None:
        samples = [(index * 0.5, "SUBSCRIBE", 0.99) for index in range(20)]
        cues = group_ocr_samples(samples, 10.0, 0.5)
        self.assertEqual(cues, [])

    def test_select_subtitle_text_prefers_centered_block(self) -> None:
        detections = [
            self._box("WATERMARK", 10, 20, 160, 30, 0.99),
            self._box("Hello subtitle", 350, 100, 580, 44, 0.95),
            self._box("Second line", 430, 155, 430, 44, 0.93),
        ]
        text, score = select_subtitle_text(detections, 1280, 324, region="bottom")
        self.assertIn("Hello subtitle", text)
        self.assertIn("Second line", text)
        self.assertNotIn("WATERMARK", text)
        self.assertGreater(score, 0.8)

    def test_select_subtitle_text_rejects_full_width_footer_and_numbers(self) -> None:
        footer = self._box("Institutional Investor Ranks Lehman Brothers", 20, 100, 1240, 44, 0.99)
        text, score = select_subtitle_text([footer], 1280, 324, region="bottom")
        self.assertEqual(text, "")
        self.assertEqual(score, 0.0)

        numbers = self._box("10111213141516 5PM 17181920212223", 300, 100, 700, 44, 0.99)
        text, score = select_subtitle_text([numbers], 1280, 324, region="bottom")
        self.assertEqual(text, "")
        self.assertEqual(score, 0.0)

    def test_ocr_result_usable_rejects_sparse_screen_text(self) -> None:
        sparse = [
            {"start": 5.5, "end": 8.8, "text": "Revert Save"},
            {"start": 40.7, "end": 44.0, "text": "Institutional Investor Ranks Lehman Brothers"},
            {"start": 54.3, "end": 57.6, "text": "2008 Financial Crisis"},
            {"start": 64.7, "end": 66.0, "text": "Crisis on Wall Street"},
            {"start": 69.5, "end": 72.8, "text": "John Thain CEO Merrill Lynch"},
            {"start": 85.5, "end": 88.8, "text": "Squawk Box BASF to buy Ciba"},
        ]
        self.assertFalse(ocr_result_usable(sparse, 120.0))

    def test_ocr_result_usable_accepts_continuous_subtitles(self) -> None:
        cues = [
            {"start": index * 4.0, "end": index * 4.0 + 3.5, "text": "这是一条连续的对话字幕。"}
            for index in range(20)
        ]
        self.assertTrue(ocr_result_usable(cues, 80.0))

    def test_ocr_kana_variants_are_not_double_counted(self) -> None:
        cues = [
            {"start": 465.4, "end": 466.0, "text": "ああああ"},
            {"start": 466.0, "end": 466.6, "text": "あぁああ"},
        ]
        merged = merge_progressive_cues(cues)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["start"], 465.4)
        self.assertEqual(merged[0]["end"], 466.6)

    def test_progressive_ocr_captions_merge_into_one_cue(self) -> None:
        cues = [
            {"start": 1.0, "end": 2.0, "text": "学校、私の通"},
            {"start": 2.0, "end": 3.0, "text": "学校、私の通ってる学校"},
            {"start": 4.0, "end": 5.0, "text": "違う字幕"},
        ]
        merged = merge_progressive_cues(cues)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["start"], 1.0)
        self.assertEqual(merged[0]["end"], 3.0)
        self.assertEqual(merged[0]["text"], "学校、私の通ってる学校")

    def test_source_cues_become_individual_translation_units(self) -> None:
        units = cues_to_units([
            {"start": 0.0, "end": 1.0, "text": "一"},
            {"start": 1.5, "end": 2.5, "text": "二"},
        ])
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["source_cues"][0]["text"], "一")
        self.assertEqual(units[1]["start"], 1.5)

    def test_ocr_reads_images_from_non_ascii_windows_path(self) -> None:
        try:
            import cv2
            import numpy as np
        except Exception:
            self.skipTest("opencv-python 未安装")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "工作区" / "测试"
            folder.mkdir(parents=True)
            image_path = folder / "frame.jpg"
            image = np.zeros((24, 40, 3), dtype=np.uint8)
            image[:, :, 1] = 180
            ok, encoded = cv2.imencode(".jpg", image)
            self.assertTrue(ok)
            image_path.write_bytes(encoded.tobytes())
            loaded = _imread_unicode(image_path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.shape[:2], (24, 40))

    def test_ocr_text_restores_missing_latin_spaces(self) -> None:
        from subtitle_ocr import clean_ocr_text
        self.assertEqual(clean_ocr_text("INTHISTOWN"), "IN THIS TOWN")
        self.assertEqual(clean_ocr_text("Helloeveryone,welcome back."), "Hello everyone, welcome back.")


class CookieSettingsTests(unittest.TestCase):
    def test_import_and_clear_cookies_without_path_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cookie_path = tmp_path / "cookies.txt"
            settings_path = tmp_path / "settings.json"
            content = (
                "# Netscape HTTP Cookie File\n"
                ".youtube.com\tTRUE\t/\tTRUE\t1900000000\tVISITOR_INFO1_LIVE\tabc123\n"
                "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1900000000\tSID\ttop-secret\n"
            )
            with patch.object(settings, "DATA_DIR", tmp_path), \
                    patch.object(settings, "COOKIES_PATH", cookie_path), \
                    patch.object(settings, "BROWSER_PROFILE_DIR", tmp_path / "browser-profile"), \
                    patch.object(settings, "SETTINGS_PATH", settings_path):
                saved = settings.import_cookies_text(content)
                self.assertTrue(cookie_path.exists())
                self.assertEqual(saved["cookies_mode"], "file")
                public_saved = settings.public_settings(saved)
                self.assertTrue(public_saved["cookies_file_exists"])
                self.assertTrue(public_saved["cookies_file_name"])
                self.assertNotIn("top-secret", json.dumps(public_saved))
                cleared = settings.clear_cookies()
                self.assertEqual(cleared["cookies_mode"], "none")
                self.assertFalse(cookie_path.exists())
                self.assertFalse(settings.public_settings(cleared)["cookies_file_exists"])

    def test_browser_cookie_capture_requires_login_marker(self) -> None:
        from types import SimpleNamespace
        from browser_capture import _login_sites

        anonymous = [
            SimpleNamespace(domain=".youtube.com", name="VISITOR_INFO1_LIVE"),
            SimpleNamespace(domain=".google.com", name="SID"),
        ]
        self.assertEqual(_login_sites(anonymous), [])
        logged_in = anonymous + [
            SimpleNamespace(domain=".youtube.com", name="LOGIN_INFO"),
            SimpleNamespace(domain=".bilibili.com", name="SESSDATA"),
        ]
        self.assertEqual(_login_sites(logged_in), ["YouTube"])

    def test_app_bound_cookie_encryption_is_detected(self) -> None:
        from unittest.mock import patch
        from browser_capture import _app_bound_encryption

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Microsoft" / "Edge" / "User Data"
            root.mkdir(parents=True)
            (root / "Local State").write_text(
                json.dumps({"os_crypt": {"app_bound_encrypted_key": "APPB-test"}}),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
                self.assertTrue(_app_bound_encryption("edge"))
                self.assertFalse(_app_bound_encryption("chrome"))

    def test_json_cookies_are_rejected_with_hint(self) -> None:
        with patch.object(settings, "DATA_DIR", Path(tempfile.gettempdir())), \
                patch.object(settings, "COOKIES_PATH", Path(tempfile.gettempdir()) / "unused-cookies.txt"):
            with self.assertRaises(ValueError) as ctx:
                settings.import_cookies_text('[{"name": "SID", "value": "x"}]')
        self.assertIn("JSON", str(ctx.exception))

    def test_review_api_can_use_separate_vendor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            settings_path = tmp_path / "settings.json"
            with patch.object(settings, "DATA_DIR", tmp_path), \
                    patch.object(settings, "SETTINGS_PATH", settings_path):
                saved = settings.update_settings({
                    "base_url": "https://translate.example/v1",
                    "api_key": "translate-secret",
                    "model": "translate-model",
                    "review_base_url": "https://review.example/v1/",
                    "review_api_key": "review-secret",
                    "review_model": "review-model",
                })
                public_saved = settings.public_settings(saved)
                self.assertEqual(public_saved["review_base_url"], "https://review.example/v1")
                self.assertEqual(public_saved["review_model"], "review-model")
                self.assertTrue(public_saved["review_api_key_set"])
                self.assertNotIn("review-secret", json.dumps(public_saved))
                cleared = settings.update_settings({"clear_review_api_key": True})
                self.assertFalse(settings.public_settings(cleared)["review_api_key_set"])

    def test_cookie_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            profile = tmp_path / "browser-profile"
            with patch.object(settings, "DATA_DIR", tmp_path), \
                    patch.object(settings, "COOKIES_PATH", tmp_path / "cookies.txt"), \
                    patch.object(settings, "BROWSER_PROFILE_DIR", profile), \
                    patch.object(settings, "SETTINGS_PATH", tmp_path / "settings.json"):
                saved = settings.update_settings({"cookies_mode": "managed"})
                self.assertEqual(saved["cookies_mode"], "managed")
                with self.assertRaises(ValueError):
                    settings.update_settings({"cookies_mode": "bad-mode"})
                profile.mkdir()
                (profile / "dummy").write_text("x", encoding="utf-8")
                cleared = settings.clear_cookies()
                self.assertEqual(cleared["cookies_mode"], "none")
                self.assertFalse(profile.exists())


class _MockProviderHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # noqa: D401
        return

    def _send(self, code: int, obj: dict) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if self.path.endswith("/audio/transcriptions"):
            self._send(200, {"text": "Hello world.", "segments": [{"start": 0.0, "end": 1.5, "text": "Hello world."}]})
            return
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send(400, {"error": {"message": "bad json"}})
            return
        # Force a fallback away from response_format, like many compatible providers.
        if "response_format" in payload:
            self._send(400, {"error": {"message": "response_format is not supported"}})
            return
        system = payload.get("messages", [{}])[0].get("content", "")
        user_raw = payload.get("messages", [{}, {}])[1].get("content", "{}")
        try:
            user = json.loads(user_raw)
        except Exception:
            user = {}
        if "本地化总监" in system:
            content = {
                "style": {
                    "genre": "科技解说", "register": "清晰口语", "audience": "普通观众",
                    "summary": "测试视频", "rules": ["短句优先"], "localization_level": "natural", "dnt": ["AI"],
                },
                "glossary": [{"source": "pipeline", "target": "流程", "note": "统一用法"}],
            }
        elif "资深字幕译者" in system:
            content = {"translations": [
                {"id": item["id"], "text": "中文：" + item["text"]} for item in user.get("units", [])
            ]}
        elif "资深中文字幕润色编辑" in system:
            content = {"translations": [
                {"id": item["id"], "text": "润色：" + item.get("draft", "")}
                for item in user.get("items", [])
            ]}
        elif "MQM 翻译质量诊断器" in system:
            items = user.get("items", [])
            first = items[0] if items else {}
            content = {
                "issues": [{
                    "unit_id": first.get("id", ""),
                    "span": first.get("draft", ""),
                    "category": "fluency/awkward",
                    "severity": "minor",
                    "explanation": "稍微润色",
                    "suggested_edit": "润色后的第一句",
                    "evidence_ids": [],
                }] if first else [],
            }
        elif "受约束的字幕译后编辑" in system:
            items = user.get("items", [])
            first = items[0] if items else {}
            issue = (first.get("issues") or [{}])[0] if first else {}
            content = {
                "repairs": [{
                    "unit_id": first.get("id", ""),
                    "corrected": "润色后的第一句",
                    "changes": [{
                        "issue_id": issue.get("issue_id", ""),
                        "original_span": first.get("draft", ""),
                        "corrected_span": "润色后的第一句",
                        "rationale": "按诊断做最小修改",
                    }],
                }] if first and issue.get("issue_id") else [],
            }
        elif "只读字幕验收员" in system:
            items = user.get("items", [])
            first = items[0] if items else {}
            issue = (first.get("issues") or [{}])[0] if first else {}
            content = {
                "results": [{
                    "unit_id": first.get("id", ""),
                    "issue_id": issue.get("issue_id", ""),
                    "status": "resolved",
                    "note": "验收通过",
                }] if first and issue.get("issue_id") else [],
                "new_issues": [],
            }
        else:
            content = {}
        self._send(200, {"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]})


class OcrSourceIntegrationTests(unittest.TestCase):
    def test_fetch_source_uses_ocr_before_audio_asr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "video.mp4"
            video.write_bytes(b"not-a-real-video")
            workdir = tmp_path / "work"
            workdir.mkdir()
            logs: list[str] = []

            def log(*args) -> None:
                logs.append(str(args[0]) if args else "")

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "OCR test", "duration": 4.0,
                        "subtitles": {}, "automatic_captions": {},
                    }), \
                    patch("subtitle_ocr.extract_ocr_subtitles", return_value=[
                        {"start": 0.0, "end": 2.0, "text": "Hello world"},
                        {"start": 2.5, "end": 4.0, "text": "Second subtitle"},
                    ]) as ocr, \
                    patch("media.download_audio", side_effect=AssertionError("ASR should not run")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("ASR should not run"),
                    video_path=video,
                )
        self.assertEqual(source["source_kind"], "ocr")
        self.assertEqual(source["raw_cue_count"], 2)
        self.assertTrue(source["units"])
        self.assertIn("OCR", source["meta"]["source_label"])
        ocr.assert_called_once()

    def test_fetch_source_quick_mode_uses_platform_subtitles_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "Quick test", "duration": 4.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("media.download_subtitle_track", return_value=[
                        {"start": 0.0, "end": 2.0, "text": "Hello"},
                        {"start": 2.0, "end": 4.0, "text": "World"},
                    ]) as download, \
                    patch("subtitle_ocr.extract_ocr_subtitles",
                          side_effect=AssertionError("quick mode must not OCR")), \
                    patch("media.download_audio",
                          side_effect=AssertionError("quick mode must not ASR")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("quick mode must not ASR"),
                    platform_only=True,
                )
        self.assertEqual(source["source_kind"], "manual")
        self.assertEqual(source["raw_cue_count"], 2)
        self.assertTrue(source["units"])
        download.assert_called_once()

    def test_fetch_source_quick_mode_clips_to_test_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()
            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "Clip test", "duration": 10.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("media.download_subtitle_track", return_value=[
                        {"start": 0.0, "end": 1.0, "text": "One"},
                        {"start": 1.0, "end": 3.0, "text": "Two"},
                        {"start": 3.0, "end": 5.0, "text": "Three"},
                    ]):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"},
                    lambda *args: None,
                    lambda *args: self.fail("quick mode must not ASR"),
                    platform_only=True, limit_seconds=2.0,
                )
        self.assertEqual(source["raw_cue_count"], 2)
        self.assertEqual(source["meta"]["duration"], 2.0)
        self.assertEqual(source["units"][-1]["end"], 2.0)

    def test_fetch_source_quick_mode_requires_platform_subtitles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()
            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "No subs", "duration": 4.0,
                        "subtitles": {}, "automatic_captions": {},
                    }), \
                    patch("subtitle_ocr.extract_ocr_subtitles",
                          side_effect=AssertionError("quick mode must not OCR")):
                with self.assertRaises(MediaError):
                    fetch_source(
                        "https://example.test/video", workdir,
                        {"ocr_enabled": "1", "cookies_mode": "none"},
                        lambda *args: None,
                        lambda *args: self.fail("quick mode must not ASR"),
                        platform_only=True,
                    )

    def test_fetch_source_prefers_burned_in_ocr_over_auto_captions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "video.mp4"
            video.write_bytes(b"not-a-real-video")
            workdir = tmp_path / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "OCR test", "duration": 4.0,
                        "subtitles": {},
                        "automatic_captions": {"ja": [{"ext": "json3", "url": "x"}]},
                    }), \
                    patch("subtitle_ocr.extract_ocr_subtitles", return_value=[
                        {"start": 0.0, "end": 2.0, "text": "友達は誰もいなかった"},
                        {"start": 2.5, "end": 4.0, "text": "次の字幕"},
                    ]) as ocr, \
                    patch("media.download_subtitle_track",
                          side_effect=AssertionError("auto captions should not run")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("ASR should not run"),
                    video_path=video,
                )
        self.assertEqual(source["source_kind"], "ocr")
        self.assertEqual(ocr.call_args.kwargs.get("language_hint"), "ja")

    def test_fetch_source_prefers_asr_over_manual_subtitles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "ASR priority", "duration": 4.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("media.download_audio", return_value=workdir / "audio.webm"), \
                    patch("media.convert_audio_to_wav", return_value=workdir / "audio.wav"), \
                    patch("local_media.transcribe_with_local_whisper", return_value={
                        "language": "en",
                        "segments": [
                            {"start": 0.0, "end": 2.0, "text": "Hello"},
                            {"start": 2.0, "end": 4.0, "text": "World"},
                        ],
                    }) as whisper, \
                    patch("media.download_subtitle_track",
                          side_effect=AssertionError("platform subtitles should not run before ASR")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("cloud ASR should not run"),
                )
        self.assertEqual(source["source_kind"], "asr")
        self.assertEqual(source["raw_cue_count"], 2)
        whisper.assert_called_once()

    def test_fetch_source_rejects_sparse_ocr_and_uses_asr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "video.mp4"
            video.write_bytes(b"not-a-real-video")
            workdir = tmp_path / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            sparse_ocr = [
                {"start": 5.5, "end": 8.8, "text": "Revert Save"},
                {"start": 40.7, "end": 44.0, "text": "Terms of Use Privacy Statement"},
            ]
            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "Sparse OCR", "duration": 120.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("subtitle_ocr.extract_ocr_subtitles", return_value=sparse_ocr), \
                    patch("media.download_audio", return_value=workdir / "audio.webm"), \
                    patch("media.convert_audio_to_wav", return_value=workdir / "audio.wav"), \
                    patch("local_media.transcribe_with_local_whisper", return_value={
                        "language": "en",
                        "segments": [
                            {"start": 0.0, "end": 2.0, "text": "Hello"},
                            {"start": 2.0, "end": 4.0, "text": "World"},
                        ],
                    }), \
                    patch("media.download_subtitle_track",
                          side_effect=AssertionError("platform subtitles should not run before ASR")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("cloud ASR should not run"),
                    video_path=video,
                )
        self.assertEqual(source["source_kind"], "asr")
        self.assertEqual(source["raw_cue_count"], 2)

    def test_fetch_source_two_minute_test_uses_asr_before_platform(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "Two minute priority", "duration": 200.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("media.download_audio", return_value=workdir / "audio.webm"), \
                    patch("media.convert_audio_to_wav", return_value=workdir / "audio.wav"), \
                    patch("local_media.transcribe_with_local_whisper", return_value={
                        "language": "en",
                        "segments": [
                            {"start": 0.0, "end": 2.0, "text": "Hello"},
                            {"start": 2.0, "end": 4.0, "text": "World"},
                        ],
                    }) as whisper, \
                    patch("media.download_subtitle_track",
                          side_effect=AssertionError("two-minute test should use ASR before platform subtitles")):
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("cloud ASR should not run"),
                    limit_seconds=120,
                )
        self.assertEqual(source["source_kind"], "asr")
        self.assertEqual(source["meta"]["duration"], 120.0)
        whisper.assert_called_once()

    def test_fetch_source_falls_back_to_platform_when_asr_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp) / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("media.find_node_runtime", return_value=None), \
                    patch("media.extract_info", return_value={
                        "title": "Fallback", "duration": 4.0,
                        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
                        "automatic_captions": {},
                    }), \
                    patch("media.download_audio", side_effect=MediaError("no audio")), \
                    patch("media.download_subtitle_track", return_value=[
                        {"start": 0.0, "end": 2.0, "text": "Hello"},
                        {"start": 2.0, "end": 4.0, "text": "World"},
                    ]) as download:
                source = fetch_source(
                    "https://example.test/video", workdir,
                    {"ocr_enabled": "1", "cookies_mode": "none"}, log,
                    lambda *args: self.fail("cloud ASR should not run"),
                )
        self.assertEqual(source["source_kind"], "manual")
        self.assertEqual(source["raw_cue_count"], 2)
        download.assert_called_once()

    def test_fetch_local_source_prefers_asr_over_embedded_subtitles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "video.mp4"
            video.write_bytes(b"not-a-real-video")
            workdir = tmp_path / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("local_media.probe_local_media", return_value={
                "duration": 4.0, "has_audio": True,
                "video_width": 0, "video_height": 0,
                "subtitles": [{"codec": "subrip", "language": "en"}],
            }), \
                    patch("local_media.extract_audio_to_wav", return_value=workdir / "audio.wav"), \
                    patch("local_media.transcribe_with_local_whisper", return_value={
                        "language": "en",
                        "segments": [
                            {"start": 0.0, "end": 2.0, "text": "Hello"},
                            {"start": 2.0, "end": 4.0, "text": "World"},
                        ],
                    }), \
                    patch("local_media.extract_embedded_subtitle",
                          side_effect=AssertionError("embedded subtitles should not run before ASR")):
                source = fetch_local_source(
                    video, workdir, {"ocr_enabled": "1"}, log,
                    lambda *args: self.fail("cloud ASR should not run"),
                )
        self.assertEqual(source["source_kind"], "local_asr")
        self.assertEqual(source["raw_cue_count"], 2)

    def test_fetch_local_source_prefers_ocr_over_embedded_subtitles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "video.mp4"
            video.write_bytes(b"not-a-real-video")
            workdir = tmp_path / "work"
            workdir.mkdir()

            def log(*args) -> None:
                return None

            with patch("local_media.probe_local_media", return_value={
                "duration": 4.0, "has_audio": True,
                "video_width": 1280, "video_height": 720,
                "subtitles": [{"codec": "subrip", "language": "en"}],
            }), \
                    patch("subtitle_ocr.extract_ocr_subtitles", return_value=[
                        {"start": 0.0, "end": 2.0, "text": "Hello"},
                        {"start": 2.0, "end": 4.0, "text": "World"},
                    ]) as ocr, \
                    patch("local_media.extract_audio_to_wav",
                          side_effect=AssertionError("ASR should not run after OCR")), \
                    patch("local_media.extract_embedded_subtitle",
                          side_effect=AssertionError("embedded subtitles should not run after OCR")):
                source = fetch_local_source(
                    video, workdir, {"ocr_enabled": "1"}, log,
                    lambda *args: self.fail("ASR should not run after OCR"),
                )
        self.assertEqual(source["source_kind"], "local_ocr")
        self.assertEqual(source["raw_cue_count"], 2)
        ocr.assert_called_once()


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockProviderHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.client = LLMClient({
            "base_url": f"http://127.0.0.1:{cls.port}/v1",
            "api_key": "test-key",
            "model": "mock-model",
            "review_model": "",
            "asr_model": "mock-asr",
        })
        cls.units = [
            {"id": "u1", "start": 0.0, "end": 2.0, "text": "Hello, this is the first sentence."},
            {"id": "u2", "start": 2.5, "end": 5.0, "text": "And the second sentence."},
        ]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_polish_units_keeps_ids_and_uses_style_editor(self) -> None:
        units = [
            {"id": "u1", "text": "It was gone.", "draft": "它没了。"},
            {"id": "u2", "text": "It was a major catalyst.", "draft": "它是一股重要催化剂。"},
        ]
        result = self.client.polish_units(
            units, {unit["id"]: unit["draft"] for unit in units},
            {"genre": "纪录片", "register": "克制、准确"}, [], "自动判断",
            video_context={"title": "Test", "genre": "纪录片"},
        )
        self.assertEqual(set(result), {"u1", "u2"})
        self.assertEqual(result["u1"], "润色：它没了。")

    def test_pipeline_prompts_and_json_fallback(self) -> None:
        analysis = self.client.analyze_content(
            {"title": "Test", "uploader": "Tester", "duration": 5, "description": ""},
            self.units, "自动判断",
        )
        self.assertEqual(analysis["style"]["genre"], "科技解说")
        self.assertEqual(analysis["glossary"][0]["target"], "流程")
        drafts = self.client.translate_units(self.units, analysis["style"], analysis["glossary"], "自动判断")
        self.assertEqual(drafts["u1"], "中文：Hello, this is the first sentence.")
        review = self.client.review_units(self.units, drafts, analysis["style"], analysis["glossary"], "自动判断")
        self.assertEqual(review["issues"][0]["unit_id"], "u1")
        self.assertEqual(review["issues"][0]["category"], "fluency/awkward")
        self.assertEqual(review["issues"][0]["span"], drafts["u1"])
        self.assertTrue(review["issues"][0]["resolved"])
        self.assertEqual(review["revisions"]["u1"], "润色后的第一句")

    def test_review_skips_repair_when_diagnosis_is_clean(self) -> None:
        drafts = {"u1": "第一句初稿", "u2": "第二句初稿"}
        with patch.object(self.client, "diagnose_units", return_value=[]), \
                patch.object(self.client, "repair_units") as repair:
            review = self.client.review_units(self.units, drafts, {"genre": "测试"}, [], "自动判断")
        repair.assert_not_called()
        self.assertEqual(review, {"revisions": {}, "issues": []})

    def test_review_rolls_back_when_verifier_recommends_draft(self) -> None:
        draft = "我向父母求助……"
        diagnosis = [{
            "unit_id": "u1", "issue_id": "u1-i1", "span": "求助……",
            "category": "accuracy/omission", "severity": "major",
            "explanation": "截断", "suggested_edit": "补出下一句内容", "evidence_ids": [],
        }]
        repair = {
            "revisions": {"u1": "我向父母求助，他们逼我上学。"},
            "changes": [],
            "changes_by_issue": {"u1-i1": {"issue_id": "u1-i1"}},
        }
        verification = {
            "statuses": {"u1-i1": {"status": "partial", "note": "把下一条内容提前并入了"}},
            "new_issues": [{
                "unit_id": "u1", "span": "他们逼我上学。", "category": "verification/new_issue",
                "severity": "major", "explanation": "与下一条重复", "suggested_edit": draft,
            }],
        }
        with patch.object(self.client, "diagnose_units", return_value=diagnosis), \
                patch.object(self.client, "repair_units", return_value=repair), \
                patch.object(self.client, "verify_units", return_value=verification):
            review = self.client.review_units(
                self.units, {"u1": draft, "u2": "下一条"}, {"genre": "测试"}, [], "自动判断",
            )
        self.assertEqual(review["revisions"], {})
        self.assertTrue(any(issue.get("source") == "verification" for issue in review["issues"]))
        self.assertTrue(all(not issue.get("after") for issue in review["issues"]))

    def test_review_uses_read_only_verifier_status(self) -> None:
        draft = "第一句初稿"
        diagnosis = [{
            "unit_id": "u1", "issue_id": "u1-i1", "span": "第一句初稿",
            "category": "accuracy/mistranslation", "severity": "major",
            "explanation": "测试错误", "suggested_edit": "修复后的第一句",
            "evidence_ids": [],
        }]
        repair = {
            "revisions": {"u1": "修复后的第一句"},
            "changes": [],
            "changes_by_issue": {"u1-i1": {"issue_id": "u1-i1"}},
        }
        verification = {
            "statuses": {"u1-i1": {"status": "partial", "note": "只修好了一部分"}},
            "new_issues": [],
        }
        with patch.object(self.client, "diagnose_units", return_value=diagnosis), \
                patch.object(self.client, "repair_units", return_value=repair), \
                patch.object(self.client, "verify_units", return_value=verification):
            review = self.client.review_units(
                self.units, {"u1": draft, "u2": "第二句初稿"}, {"genre": "测试"}, [], "自动判断",
            )
        issue = review["issues"][0]
        self.assertEqual(issue["verification_status"], "partial")
        self.assertFalse(issue["resolved"])
        self.assertEqual(issue["after"], repair["revisions"]["u1"])
        self.assertEqual(issue["verification_note"], "只修好了一部分")

    def test_diagnose_filters_non_actionable_comments(self) -> None:
        drafts = {"u1": "第一句初稿", "u2": "第二句初稿"}
        with patch.object(self.client, "chat_json", return_value={
            "issues": [
                {
                    "unit_id": "u1",
                    "span": "第一句初稿",
                    "category": "fluency/awkward",
                    "severity": "minor",
                    "explanation": "无明显问题，无需修改",
                    "suggested_edit": "第一句初稿",
                },
                {
                    "unit_id": "u1",
                    "span": "第一句初稿",
                    "category": "accuracy/mistranslation",
                    "severity": "minor",
                    "explanation": "其实初稿译法正确，只是提供一种说法",
                    "suggested_edit": "第一句初稿",
                },
            ],
        }):
            issues = self.client.diagnose_units(
                self.units, drafts, {"genre": "测试"}, [], "自动判断",
            )
        self.assertEqual(issues, [])

    def test_diagnose_style_aware_severity_is_calibrated(self) -> None:
        drafts = {"u1": "第一句初稿", "u2": "第二句初稿"}
        with patch.object(self.client, "chat_json", return_value={
            "issues": [{
                "unit_id": "u1",
                "span": "第一句初稿",
                "category": "style/awkward",
                "severity": "major",
                "explanation": "更中二的表达会更好",
                "suggested_edit": "更中二的表达",
            }],
        }):
            issues = self.client.diagnose_units(
                self.units, drafts,
                {"genre": "奇幻轻小说风有声剧", "register": "中二战斗与吐槽"},
                [], "自动判断",
            )
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["severity"], "minor")

    def test_repair_only_accepts_changes_linked_to_diagnosed_issue(self) -> None:
        drafts = {"u1": "第一句初稿", "u2": "第二句初稿"}
        issues = [{
            "unit_id": "u1", "issue_id": "u1-i1", "span": "第一句初稿",
            "category": "accuracy/mistranslation", "severity": "major",
            "explanation": "测试错误", "suggested_edit": "第二句",
            "evidence_ids": [],
        }]
        with patch.object(self.client, "chat_json", return_value={"repairs": [{
            "unit_id": "u1",
            "corrected": "修复后的第一句",
            "changes": [{
                "issue_id": "unknown-issue",
                "original_span": "第一句初稿",
                "corrected_span": "修复后的第一句",
                "rationale": "未授权改动",
            }],
        }]}):
            result = self.client.repair_units(
                self.units, drafts, issues, {"genre": "测试"}, [], "自动判断",
            )
        self.assertEqual(result["revisions"]["u1"], "修复后的第一句")
        self.assertEqual(result["changes"], [])

    def test_local_translation_memory_prefers_manual_and_clean_units(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_dir = root / "clean-job"
            clean_dir.mkdir()
            (clean_dir / "job.json").write_text(json.dumps({
                "status": "done",
                "result": {
                    "qa": {"passed": True},
                    "issues": [],
                    "units": [
                        {"id": "u1", "source": "void cycle deck", "translation": "虚空循环卡组", "manual": False},
                    ],
                },
            }, ensure_ascii=False), encoding="utf-8")
            edited_dir = root / "edited-job"
            edited_dir.mkdir()
            (edited_dir / "job.json").write_text(json.dumps({
                "status": "done",
                "result": {
                    "qa": {"passed": True},
                    "issues": [],
                    "units": [
                        {"id": "u1", "source": "evil princess", "translation": "进化公主", "manual": True},
                    ],
                },
            }, ensure_ascii=False), encoding="utf-8")
            flagged_dir = root / "flagged-job"
            flagged_dir.mkdir()
            (flagged_dir / "job.json").write_text(json.dumps({
                "status": "done",
                "result": {
                    "qa": {"passed": True},
                    "issues": [{"unit_id": "u1"}],
                    "units": [
                        {"id": "u1", "source": "rocket cycle deck", "translation": "火箭循环卡组", "manual": False},
                    ],
                },
            }, ensure_ascii=False), encoding="utf-8")
            examples = load_translation_memory(jobs_dir=root)
        self.assertEqual({item["quality"] for item in examples}, {"manual", "clean"})
        self.assertEqual(len(examples), 2)
        hits = retrieve_examples("void cycle deck", examples, limit=1)
        self.assertEqual(hits[0]["source"], "void cycle deck")

    def test_asr_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "audio.wav"
            audio.write_bytes(b"RIFF")
            payload = self.client.transcribe(audio)
        self.assertIn("Hello world", payload["text"])
        self.assertEqual(len(payload["segments"]), 1)

    def test_review_api_uses_separate_endpoint_and_key(self) -> None:
        client = LLMClient({
            "base_url": "https://translate.example/v1",
            "api_key": "translate-key",
            "model": "translate-model",
            "review_base_url": "https://review.example/v1",
            "review_api_key": "review-key",
            "review_model": "review-model",
        })
        response = Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {"choices": [{"message": {"content": "{}"}}]}
        with patch.object(client.session, "post", return_value=response) as post:
            client.chat_json("system", "user", model=client.review_model, review=True)
        call = post.call_args
        self.assertEqual(call.args[0], "https://review.example/v1/chat/completions")
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer review-key")


if __name__ == "__main__":
    unittest.main()
