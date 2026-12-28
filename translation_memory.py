"""Local bilingual translation memory for retrieval-augmented post-editing.

Examples come from previous completed jobs. Human-edited segments are given
highest priority; otherwise only segments with no review issue and a
hard-passing QA report are used. This keeps the memory conservative until
the user builds up approved corrections.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from settings import JOBS_DIR


def _features(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    tokens = set(re.findall(r"[a-z0-9]+", normalized))
    cjk = re.findall(r"[\u3400-\u9fff]", normalized)
    tokens.update(cjk)
    tokens.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return tokens


def retrieve_examples(query_text: str, examples: list[dict] | None,
                      limit: int = 3, min_score: float = 0.08) -> list[dict]:
    """Pick a few relevant bilingual examples using lexical overlap.

    This is intentionally dependency-free. It works on a small local memory
    and can later be swapped for embeddings without changing the prompt
    contract (each returned example still has an evidence_id).
    """
    if not examples:
        return []
    query = _features(query_text)
    if not query:
        return []
    scored: list[tuple[float, int, dict]] = []
    for example in examples:
        source = str(example.get("source") or "")
        target = str(example.get("target") or "")
        if not source or not target:
            continue
        features = _features(source)
        if not features:
            continue
        overlap = len(query & features)
        if overlap < 2:
            continue
        score = overlap / max(1.0, float(min(len(query), len(features))))
        if score < min_score:
            continue
        tier = 2 if example.get("quality") == "manual" else 1
        scored.append((score, tier, {
            "evidence_id": example.get("evidence_id") or example.get("id"),
            "source": source,
            "target": target,
        }))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:limit]]


def load_translation_memory(exclude_job_id: str | None = None,
                            max_examples: int = 300,
                            max_per_job: int = 25,
                            jobs_dir: Path | None = None) -> list[dict]:
    root = Path(jobs_dir or JOBS_DIR)
    if not root.is_dir():
        return []
    job_files = sorted(
        root.glob("*/job.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    examples: list[dict] = []
    for job_file in job_files:
        job_dir = job_file.parent
        if job_dir.name == exclude_job_id:
            continue
        try:
            job = json.loads(job_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("status") != "done" or job.get("demo"):
            continue
        result = job.get("result") or {}
        if result.get("demo"):
            continue
        units = result.get("units") or []
        if not units:
            continue
        qa = result.get("qa") or {}
        hard_pass = bool(qa.get("passed") or qa.get("hard_pass"))
        issue_units = {
            str(issue.get("unit_id") or "")
            for issue in (result.get("issues") or [])
            if isinstance(issue, dict)
        }
        collected = 0
        for unit in units:
            source = str(unit.get("source") or "").strip()
            target = str(unit.get("translation") or "").strip()
            if not source or not target:
                continue
            unit_id = str(unit.get("id") or "")
            if unit.get("manual"):
                quality = "manual"
            elif hard_pass and unit_id not in issue_units:
                quality = "clean"
            else:
                continue
            examples.append({
                "evidence_id": f"tm-{job_dir.name}-{unit_id}",
                "job_id": job_dir.name,
                "unit_id": unit_id,
                "source": source,
                "target": target,
                "quality": quality,
            })
            collected += 1
            if collected >= max_per_job:
                break
    # Manual edits first; stable ordering keeps newer jobs ahead within a tier.
    examples.sort(key=lambda item: 0 if item.get("quality") == "manual" else 1)
    return examples[:max_examples]
