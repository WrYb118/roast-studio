"""Qwen3-ForcedAligner worker.

This file is executed by MAW's managed Python runtime, which has qwen-asr and
torch installed. It reads a manifest of audio + per-unit source text, slices
each unit from the 16 kHz WAV, runs forced alignment, and writes token times.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import wave
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    audio_path = Path(manifest["audio"])
    language = str(manifest["language"])
    units = manifest.get("units") or []
    if not units:
        raise RuntimeError("manifest has no units")

    import torch
    from qwen_asr import Qwen3ForcedAligner

    device = str(args.device or "cpu")
    if device.strip().lower() in ("auto", ""):
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
    print(f"[qwen-aligner] loading Qwen3-ForcedAligner on {device} ...", flush=True)
    model = Qwen3ForcedAligner.from_pretrained(
        args.model_path,
        dtype=dtype,
        device_map=device,
    )
    print("[qwen-aligner] model ready", flush=True)

    with wave.open(str(audio_path), "rb") as wav:
        sample_rate = wav.getframerate()
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        frame_count = wav.getnframes()
        if sample_width != 2:
            raise RuntimeError(f"expected 16-bit PCM WAV, got sample width {sample_width}")
        if channels != 1:
            raise RuntimeError(f"expected mono WAV, got {channels} channels")

        output: dict[str, dict] = {}
        started = time.time()
        with tempfile.TemporaryDirectory(prefix="roast-qwen-align-") as temp_dir:
            for index, unit in enumerate(units, 1):
                uid = str(unit.get("id") or f"u{index}")
                try:
                    start_seconds = max(0.0, float(unit.get("start") or 0.0))
                    end_seconds = max(start_seconds, float(unit.get("end") or start_seconds))
                    start_frame = min(frame_count, max(0, int(round(start_seconds * sample_rate))))
                    end_frame = min(frame_count, max(start_frame + 1, int(round(end_seconds * sample_rate))))
                    duration = (end_frame - start_frame) / float(sample_rate)
                    if duration > 295.0:
                        raise RuntimeError(f"unit is too long for one aligner call: {duration:.1f}s")
                    wav.setpos(start_frame)
                    frames = wav.readframes(end_frame - start_frame)
                    slice_path = Path(temp_dir) / f"{uid}.wav"
                    with wave.open(str(slice_path), "wb") as slice_wav:
                        slice_wav.setnchannels(1)
                        slice_wav.setsampwidth(2)
                        slice_wav.setframerate(sample_rate)
                        slice_wav.writeframes(frames)
                    result = model.align(
                        audio=str(slice_path),
                        text=str(unit.get("text") or ""),
                        language=language,
                    )
                    tokens = []
                    for item in result[0].items:
                        tokens.append({
                            "text": str(item.text),
                            "start": round(float(item.start_time), 3),
                            "end": round(float(item.end_time), 3),
                        })
                    if not tokens:
                        raise RuntimeError("aligner returned no tokens")
                    output[uid] = {"tokens": tokens, "slice_start": start_frame / float(sample_rate)}
                    print(f"[qwen-aligner] {uid} ok ({len(tokens)} tokens)", flush=True)
                except Exception as exc:  # keep processing other units
                    output[uid] = {"error": f"{type(exc).__name__}: {exc}"}
                    print(f"[qwen-aligner] {uid} failed: {type(exc).__name__}: {exc}", flush=True)

    output["_meta"] = {
        "model": "Qwen3-ForcedAligner-0.6B",
        "language": language,
        "device": device,
        "seconds": round(time.time() - started, 2),
    }
    Path(args.output).write_text(
        json.dumps(output, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[qwen-aligner] done in {time.time() - started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
