"""AI provider client: OpenAI-compatible chat, structured prompts and ASR."""
from __future__ import annotations

import difflib
import json
import re
import time
from pathlib import Path
from typing import Any

import requests

from translation_memory import retrieve_examples
from mqm_profiles import profile_catalog_text, resolve_mqm_profile


class ProviderError(RuntimeError):
    pass


def _json_from_text(text: str) -> Any:
    raw = (text or "").strip()
    if not raw:
        raise ProviderError("模型返回了空内容")
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3].rstrip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        for i, ch in enumerate(raw):
            if ch not in "[{":
                continue
            try:
                value, _ = decoder.raw_decode(raw[i:])
                return value
            except json.JSONDecodeError:
                continue
    raise ProviderError("模型输出不是有效的 JSON，可尝试更换模型或重新运行")


def _extract_error(response: requests.Response) -> str:
    try:
        data = response.json()
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, dict):
            message = error.get("message") or error.get("code") or ""
            if message:
                return str(message)
        if isinstance(error, str):
            return error
        if isinstance(data, dict) and data.get("message"):
            return str(data["message"])
    except ValueError:
        pass
    return (response.text or "").strip()[:300] or f"HTTP {response.status_code}"


def _normalize_severity(value: Any) -> str:
    val = str(value or "minor").lower()
    if val in ("critical", "major"):
        return "major"
    return "minor"


def _calibrate_severity(category: str, value: Any) -> str:
    severity = _normalize_severity(value)
    if category in {"style/awkward", "fluency/register", "fluency/punctuation"}:
        return "minor"
    return severity


def _style_calibration_guidance(style: dict | None) -> str:
    data = style if isinstance(style, dict) else {}
    text = " ".join([
        str(data.get("genre") or ""),
        str(data.get("register") or ""),
        str(data.get("summary") or ""),
        " ".join(str(rule) for rule in (data.get("rules") or [])),
    ])
    formal = any(word in text for word in (
        "学术", "论文", "法律", "医疗", "新闻", "商务", "技术文档", "正式", "教程",
    ))
    expressive = any(word in text for word in (
        "剧情", "小说", "动漫", "动画", "二次创作", "有声", "独白", "茶番", "中二",
        "战斗", "喜剧", "搞笑", "恐怖", "悬疑", "爱情", "歌词", "诗", "电影", "影视", "广播剧",
    ))
    if formal:
        return (
            "当前风格偏正式/技术：术语一致、事实准确优先；口语化或语气不合风格可以提出，"
            "但通常只能算 minor，除非导致理解错误。不要因偏好更正式的表达而报 major。"
        )
    if expressive:
        return (
            "当前风格偏叙事/表演性（轻小说、剧情、二次创作、战斗/吐槽、独白等）："
            "允许并尊重原文的口语、情绪强度、重复、省略、感叹、梗和风格化表达；"
            "与风格一致的夸张、中二、粗话、短句和反问不应作为错误，除非改变事实、人物关系或核心语义。"
            "同义改写、语气强弱、aspect/程度差异保持宽容；只有明确误导读者的语义、事实、术语、漏译/串句错误才定为 major。"
        )
    return (
        "按风格档案判断 register 与可读性；不要把自己的表达偏好当成翻译错误。"
        "major 只用于明确误导读者的语义/事实/术语/漏译错误。"
    )


def _term_present(text: str, term: str) -> bool:
    if not term:
        return False
    if re.search(r"[A-Za-z]", term):
        pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
        return re.search(pattern, text or "", re.IGNORECASE) is not None
    return term.casefold() in (text or "").casefold()


def _glossary_misses(source: str, draft: str, glossary: list[dict]) -> list[str]:
    missing: list[str] = []
    for item in glossary or []:
        term = str(item.get("source") or "").strip()
        target = str(item.get("target") or "").strip()
        if not term or not target:
            continue
        if _term_present(source, term) and not _term_present(draft, target):
            missing.append(term)
    return missing


def _is_non_actionable_note(note: str) -> bool:
    clean = (note or "").strip()
    phrases = (
        "无明显问题", "没有明显问题", "无实质问题", "无实质性问题",
        "可接受", "无需修改", "无需改动", "不需要修改", "不用修改",
        "保留原译", "原译正确", "译法正确", "译文正确", "翻译正确",
        "初稿正确", "建议保留", "可保留", "没什么问题", "没有问题", "无问题",
    )
    return any(phrase in clean for phrase in phrases)


def _sample_units(units: list[dict], max_units: int = 120, max_chars: int = 32000) -> list[dict]:
    if len(units) <= max_units:
        selected = units
    else:
        indexes = sorted({0, len(units) - 1} | {
            round(i * (len(units) - 1) / (max_units - 1)) for i in range(max_units)
        })
        selected = [units[i] for i in indexes[:max_units]]
    result: list[dict] = []
    total = 0
    for unit in selected:
        text = unit.get("text", "")
        # Skip an oversized item instead of stopping early, so a long video
        # still gets coverage near the end during style/glossary analysis.
        if result and total + len(text) > max_chars:
            continue
        result.append(unit)
        total += len(text)
    return result


def _chunk_units(units: list[dict], max_units: int = 8, max_chars: int = 2400) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    current: list[dict] = []
    chars = 0
    for unit in units:
        length = len(unit.get("text", ""))
        if current and (len(current) >= max_units or chars + length > max_chars):
            chunks.append(current)
            current = []
            chars = 0
        current.append(unit)
        chars += length
    if current:
        chunks.append(current)
    return chunks


def _dedupe_form(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).casefold()


def _unit_source_text(unit: dict) -> str:
    return str(unit.get("text") or unit.get("source") or "")


def _chunk_needs_resplit(chunk: list[dict], final_map: dict[str, str]) -> bool:
    """Detect adjacent subtitle fragments likely to repeat translations."""
    for index in range(1, len(chunk)):
        if _pair_needs_resplit(chunk[index - 1], chunk[index], final_map):
            return True
    return False


def _pair_needs_resplit(previous: dict, current: dict, final_map: dict[str, str]) -> bool:
    left = _dedupe_form(final_map.get(str(previous.get("id")), ""))
    right = _dedupe_form(final_map.get(str(current.get("id")), ""))
    if not left or not right:
        return False
    if left in right or right in left:
        return True
    matcher = difflib.SequenceMatcher(None, left, right)
    match = matcher.find_longest_match(0, len(left), 0, len(right))
    if match.size >= 6:
        return True
    prev_source = _dedupe_form(_unit_source_text(previous))
    next_source = _dedupe_form(_unit_source_text(current))
    short_continuation = bool(
        len(prev_source) >= 12
        and 0 < len(next_source) <= 8
        and len(next_source) / len(prev_source) <= 0.45
    )
    return bool(short_continuation and match.size >= 2)


class LLMClient:
    def __init__(self, settings: dict):
        self.base_url = str(settings.get("base_url") or "").rstrip("/")
        self.api_key = str(settings.get("api_key") or "").strip()
        self.model = str(settings.get("model") or "").strip()
        self.review_base_url = str(settings.get("review_base_url") or "").rstrip("/") or self.base_url
        self.review_api_key = str(settings.get("review_api_key") or "").strip() or self.api_key
        self.review_model = str(settings.get("review_model") or "").strip() or self.model
        self.asr_model = str(settings.get("asr_model") or "").strip() or "whisper-1"
        self.timeout = 180
        self.session = requests.Session()

    def configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def _require_config(self, review: bool = False) -> None:
        if review:
            if not (self.review_base_url and self.review_api_key and self.review_model):
                raise ProviderError("尚未配置校对模型 API：请填写校对 Base URL、API Key 和校对模型，或留空复用翻译 API")
            return
        if not self.configured():
            raise ProviderError("尚未配置模型 API：请先打开设置，填写 Base URL、API Key 和翻译模型")

    def _headers(self, review: bool = False) -> dict:
        api_key = self.review_api_key if review else self.api_key
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def _post_chat(self, payload: dict, review: bool = False) -> requests.Response:
        base_url = self.review_base_url if review else self.base_url
        url = f"{base_url}/chat/completions"
        last_error = ""
        for attempt in range(3):
            try:
                response = self.session.post(
                    url, headers=self._headers(review), json=payload,
                    timeout=(15, self.timeout),
                )
            except requests.RequestException as exc:
                last_error = str(exc)
                if attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                raise ProviderError(f"调用模型 API 失败：{last_error[:300]}") from exc
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            return response
        raise ProviderError(f"调用模型 API 失败：{last_error or '请求未完成'}")

    def chat_json(self, system: str, user: str, *, model: str | None = None,
                  temperature: float = 0.2, timeout: int | None = None,
                  review: bool = False) -> Any:
        self._require_config(review=review)
        base_payload = {
            "model": model or (self.review_model if review else self.model),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        }
        variants = [
            {**base_payload, "response_format": {"type": "json_object"}},
            dict(base_payload),
            {k: v for k, v in base_payload.items() if k != "temperature"},
        ]
        response: requests.Response | None = None
        seen = []
        for variant in variants:
            key = json.dumps(variant, sort_keys=True, ensure_ascii=False)
            if key in seen:
                continue
            seen.append(key)
            response = self._post_chat(variant, review=review)
            if response.ok:
                break
            if response.status_code not in (400, 422):
                break
            # Some OpenAI-compatible providers reject response_format or
            # temperature. Retry with the next, simpler payload shape.
        if response is None:
            raise ProviderError("模型 API 没有返回结果")
        if not response.ok:
            raise ProviderError(
                f"模型 API 返回 {response.status_code}：{_extract_error(response)[:400]}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("模型 API 返回了非 JSON 响应") from exc
        choices = data.get("choices") if isinstance(data, dict) else None
        if not choices:
            raise ProviderError(f"模型 API 响应缺少 choices：{_extract_error(response)[:300]}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        return _json_from_text(str(content or ""))

    def transcribe(self, audio_path: Path) -> dict:
        """Call an OpenAI-compatible /audio/transcriptions endpoint."""
        if not self.api_key:
            raise ProviderError("尚未配置 ASR API Key，请在设置中填写模型 API Key")
        url = f"{self.base_url}/audio/transcriptions"
        last_error = ""
        for verbose in (True, False):
            data = {
                "model": self.asr_model,
                "response_format": "verbose_json" if verbose else "json",
            }
            try:
                with audio_path.open("rb") as fh:
                    response = self.session.post(
                        url,
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        files={"file": (audio_path.name, fh, "audio/wav")},
                        data=data,
                        timeout=(15, 600),
                    )
            except requests.RequestException as exc:
                raise ProviderError(
                    "调用云端 ASR API 失败："
                    f"{str(exc)[:240]}。该接口可能不提供 /audio/transcriptions"
                    "（DeepSeek 等聊天接口只提供对话），可以使用本地 Whisper 或单独配置支持语音转写的接口"
                ) from exc
            if response.ok:
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise ProviderError("ASR API 返回了非 JSON 响应") from exc
                if isinstance(payload, dict) and (payload.get("segments") or payload.get("text")):
                    return payload
                last_error = "ASR 响应中没有文本或时间段"
            else:
                last_error = f"HTTP {response.status_code}：{_extract_error(response)[:300]}"
                if response.status_code not in (400, 404, 422):
                    break
        raise ProviderError(f"ASR 调用失败：{last_error}")

    # ------------------------------------------------------------------
    # Prompt stages
    # ------------------------------------------------------------------

    def analyze_content(self, meta: dict, units: list[dict], preset_label: str) -> dict:
        sample = _sample_units(units)
        transcript = "\n".join(f"[{u['id']}] {u['text']}" for u in sample)
        system = (
            "你是一名专业的视频本地化总监。请阅读视频信息和字幕样本，判断视频类型、"
            "受众、语气，并制定可执行的中文字幕风格规则。只输出 JSON，不要 Markdown。\n"
            "输出 JSON 结构：\n"
            "{\n"
            '  "style": {\n'
            '    "genre": "视频类型，如 科技解说 / 纪录片 / 访谈",\n'
            '    "register": "语气和语体，如 清晰、口语化、有节奏",\n'
            '    "audience": "目标观众",\n'
            '    "summary": "1-2 句内容摘要和翻译注意事项",\n'
            '    "rules": ["3-6 条具体可执行的翻译规则"],\n'
            '    "localization_level": "faithful | natural | localized 三选一",\n'
            '    "dnt": ["不翻译或保留原文的术语"]\n'
            "  },\n"
            '  "glossary": [{"source": "原词", "target": "中文译名", "note": "使用说明，可空"}],\n'
            '  "mqm_profile": "balanced|technical|formal|educational|literary|entertainment 六选一",\n'
            '  "mqm_reason": "为什么选择这个 MQM 权重档案"\n'
            "}\n"
            "要求：规则必须具体，避免“准确流畅”这类空话；术语表只收值得统一的专有名词、"
            "人物/角色/卡牌名、产品或反复出现的表达，尽量覆盖全文，最多 20 条。"
            "常见的比喻和中文读者已经熟悉的直译表达（如 catalyst、domino、watershed moment 等）"
            "可以按原文意象保留，不要因为它们是比喻就强行排除。"
            "如果同一题材的专有名词在样本里多次出现，也应尽量收进术语表。忠实是底线，风格主要调整措辞、语气和本地化程度。"
            "生成的风格规则至少要有一条针对中文自然表达和适度本地化的具体要求（例如适度重组英文长从句、"
            "避免生硬的词序堆叠），不要只写“自然流畅”；不要要求完全去除翻译腔或过度本土化。\n"
            "根据检测到的风格选择最匹配的 MQM 权重档案（只选一个）：\n"
            + profile_catalog_text()
        )
        user = json.dumps({
            "video": {
                "title": meta.get("title", ""),
                "uploader": meta.get("uploader", ""),
                "duration_seconds": meta.get("duration", 0),
                "source_label": meta.get("source_label", ""),
                "description": (meta.get("description") or "")[:1200],
            },
            "user_style_preference": preset_label,
            "subtitle_sample": transcript,
            "sampled_units": len(sample),
            "total_units": len(units),
        }, ensure_ascii=False)
        data = self.chat_json(system, user, temperature=0.3)
        if not isinstance(data, dict):
            raise ProviderError("内容理解结果格式异常")
        style_raw = data.get("style") if isinstance(data.get("style"), dict) else data
        rules = style_raw.get("rules") if isinstance(style_raw.get("rules"), list) else []
        dnt = style_raw.get("dnt") if isinstance(style_raw.get("dnt"), list) else []
        style = {
            "genre": str(style_raw.get("genre") or "视频解说"),
            "register": str(style_raw.get("register") or "自然、清晰"),
            "audience": str(style_raw.get("audience") or "中文观众"),
            "summary": str(style_raw.get("summary") or ""),
            "rules": [str(rule).strip() for rule in rules if str(rule).strip()][:6],
            "localization_level": str(style_raw.get("localization_level") or "natural"),
            "dnt": [str(term).strip() for term in dnt if str(term).strip()][:16],
        }
        if not style["rules"]:
            style["rules"] = ["信息完整准确", "中文自然顺口，避免翻译腔", "字幕简洁，便于阅读"]
        glossary_raw = data.get("glossary") if isinstance(data.get("glossary"), list) else []
        glossary: list[dict] = []
        seen = set()
        for item in glossary_raw:
            if not isinstance(item, dict):
                continue
            source = str(item.get("source") or "").strip()
            target = str(item.get("target") or "").strip()
            if not source or not target:
                continue
            key = source.lower()
            if key in seen:
                continue
            seen.add(key)
            glossary.append({"source": source, "target": target, "note": str(item.get("note") or "")})
        profile_id = resolve_mqm_profile(
            data.get("mqm_profile") or style_raw.get("mqm_profile"), style,
        )
        return {
            "style": style,
            "glossary": glossary[:20],
            "mqm_profile": profile_id,
            "mqm_reason": str(data.get("mqm_reason") or style_raw.get("mqm_reason") or ""),
        }

    def translate_units(self, units: list[dict], style: dict, glossary: list[dict],
                        preset_label: str, video_context: dict | None = None) -> dict[str, str]:
        context = video_context if isinstance(video_context, dict) else {}
        system = (
            "你是一名资深字幕译者，把视频原文翻译成自然、准确的简体中文。只输出 JSON，不要 Markdown。\n"
            "原文可能来自自动语音识别（ASR）、OCR 画面字幕识别或平台自动字幕：经常出现同音词误识别、"
            "形近字误识别、专有名词/角色名/卡牌名被认错、缺少标点和句子截断。请结合视频标题、题材、风格档案、"
            "术语表和前后文先判断真实语义，再翻译；明显识别错误的词不要机械直译。无法确认时采用最保守、"
            "不编造事实的理解。\n"
            "同一批 items 中相邻 id 可能是同一句话被字幕轨拆开的片段（自动字幕尤其常见）。"
            "请把它们当作连贯原文理解，但每个 id 只翻译自己承载的片段：不要把同一句内容重复翻译到多条，"
            "不要把下一条的内容提前并入当前条；短续接条目可以只给对应的短译文，所有条目拼起来应自然连贯。\n"
            "中文表达原则（准确优先，自然为主，允许熟悉的外来表达）：\n"
            "先理解整句和前后逻辑，再按中文表达习惯组织句子。英文的从句、后置定语、被动结构和"
            "名词化表达在明显生硬时可以拆成短句、改成主动句或换成中文常见搭配；不要盲目按英文词序硬译。"
            "但中文观众已经熟悉的直译表达、固定译法和原文比喻（如‘被视为’‘被认为是’‘催化剂’‘分水岭’"
            "‘多米诺骨牌’‘涟漪效应’‘在某种程度上’‘从某种意义上说’等）可以适度保留，"
            "不要为了去翻译腔强行改写或过度本土化；这些表达本身不应被当作翻译错误。"
            "只有明显影响阅读的“它/其/被/对于/进行/具有/使得/这是……的”堆叠才需要减少；"
            "不得删除事实、限定词、数字、人名、机构名、因果、时态、可能性或原文的语气强度。"
            "严肃内容（纪录片、历史解说、评论、新闻、访谈）要像中文纪录片旁白或成熟评论文章：克制、连贯、"
            "有节奏和画面感，少用夸张词、网络烂梗和解释性填充；可以用中文惯用表达润色，但不增加原文没有的判断。"
            "轻松口语或娱乐内容则按风格档案保持自然、有活力。\n"
            "硬性要求：\n"
            "1. 忠实完整，不增删事实，不编造数字、人名、机构或术语；\n"
            "2. 译文自然顺口，像中文母语者写的字幕；句子尽量短，方便阅读；"
            "可以适度保留中文观众熟悉的外来表达；不要为了去翻译腔牺牲准确、术语一致性或变成过度本土化；\n"
            "3. 严格遵守风格档案和术语表；术语表里的 target 必须使用（包括 ASR/OCR 原文中同义或误识别、"
            "但结合上下文能确认是同一术语的情况）；\n"
            "4. 每个输入 id 必须且只能出现一次，不要合并或拆分 id；\n"
            "5. previous_context 是已译好的外部前文，next_context 是外部后续原文；它们只用于理解指代、"
            "术语和断句，不要把外部 context 的内容提前译进当前条目；\n"
            "6. 不输出解释、备注或原文对照。\n"
            '输出 JSON：{"translations": [{"id": "u1", "text": "中文译文"}]}。'
        )
        chunks = _chunk_units(units)
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        result: dict[str, str] = {}
        for chunk in chunks:
            if not chunk:
                continue
            first = positions.get(chunk[0]["id"], 0)
            last = positions.get(chunk[-1]["id"], first + len(chunk) - 1)
            previous_context = [
                {"source": unit.get("text", ""), "translation": result.get(unit["id"], "")}
                for unit in units[max(0, first - 2):first]
            ]
            next_context = [
                {"source": unit.get("text", "")}
                for unit in units[last + 1:last + 3]
            ]
            pending = list(chunk)
            for attempt in range(2):
                payload = {
                    "task": "translate_subtitles",
                    "target_language": "简体中文",
                    "preset": preset_label,
                    "video": context,
                    "source_is_asr": bool(context.get("is_asr")),
                    "style": style,
                    "glossary": glossary,
                    "previous_context": previous_context,
                    "next_context": next_context,
                    "units": [
                        {"id": unit["id"], "text": unit.get("text", "")}
                        for unit in pending
                    ],
                }
                data = self.chat_json(system, json.dumps(payload, ensure_ascii=False), temperature=0.2)
                items = data.get("translations") if isinstance(data, dict) else None
                if isinstance(items, list):
                    pending_ids = {unit["id"] for unit in pending}
                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        uid = str(item.get("id") or "")
                        text = str(item.get("text") or "").strip()
                        if uid in pending_ids and text:
                            result[uid] = text
                pending = [unit for unit in chunk if not result.get(unit["id"])]
                if not pending:
                    break
            if pending:
                missing = "、".join(unit["id"] for unit in pending[:6])
                raise ProviderError(f"翻译结果缺少段落：{missing}。可重新运行或更换模型")
        return result

    def polish_units(self, units: list[dict], draft_map: dict[str, str],
                     style: dict, glossary: list[dict], preset_label: str,
                     video_context: dict | None = None) -> dict[str, str]:
        """Style-only Chinese polish pass; never changes facts or unit IDs."""
        context = video_context if isinstance(video_context, dict) else {}
        system = (
            "你是资深中文字幕润色编辑。只根据已有中文初稿做语言润色，不重新翻译、不添加原文没有的信息。"
            "只输出 JSON，不要 Markdown。\n"
            "目标：只处理明显影响阅读的翻译腔、英文语序、生硬的名词化/被动句/长定语、冗余代词和"
            "无必要的解释性连接词，让表达更自然；不要把正常、熟悉的外来表达改成过度本土化的中文。"
            "中文观众已经习惯的直译、固定译法和原文比喻可以保留，例如‘被视为’‘被认为是’‘催化剂’‘分水岭’"
            "‘多米诺骨牌’‘涟漪效应’‘在某种程度上’‘从某种意义上说’等；不要主动替换成更口语或更本土化的说法。"
            "只有在整句明显生硬、读起来像英文逐词拼接时才重组；如果初稿已经通顺，保持原样。"
            "可以适度调整语序、拆长句、合并短句、改用主动句或中文常见搭配；语体和语气跟随 style 和 preset。\n"
            "硬性要求：\n"
            "1. 每个输入 id 必须且只能出现一次，不合并、不拆分、不删除、不新增 id；\n"
            "2. 不改变事实、数字、人名、机构、术语、因果、时态、可能性、限定语或语气强度；\n"
            "3. 术语表 target 必须保留；原文已有的 ASR/OCR 纠错结果不要重新猜；\n"
            "4. 中文尽量简洁、顺口、适合字幕阅读；只有明显影响阅读的“之/其/被/进行/具有/使得/这是……的”"
            "堆叠才调整，熟悉的外来表达可以适度保留；"
            "严肃内容保持克制、连贯、有节奏，不添加网络烂梗、评价或原文没有的修辞；\n"
            "5. 如果初稿已经自然，保留原样；不要为了润色而重写内容，不要追求完全去除翻译腔；\n"
            "6. previous_context / next_context 只用于理解指代和术语，不要把相邻内容并入当前 id。\n"
            '输出 JSON：{"translations":[{"id":"u1","text":"润色后的完整中文"}]}。'
        )
        chunks = _chunk_units(units)
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        output: dict[str, str] = {}
        for chunk in chunks:
            if not chunk:
                continue
            first = positions.get(chunk[0]["id"], 0)
            last = positions.get(chunk[-1]["id"], first + len(chunk) - 1)
            payload = {
                "task": "polish_subtitles",
                "target_language": "简体中文",
                "preset": preset_label,
                "video": context,
                "style": style,
                "glossary": glossary,
                "previous_context": [
                    {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                    for unit in units[max(0, first - 2):first]
                ],
                "next_context": [
                    {"source": unit.get("text", "")}
                    for unit in units[last + 1:last + 3]
                ],
                "items": [
                    {
                        "id": unit["id"],
                        "source": unit.get("text", ""),
                        "draft": draft_map.get(unit["id"], ""),
                    }
                    for unit in chunk
                ],
            }
            data = self.chat_json(
                system, json.dumps(payload, ensure_ascii=False),
                model=self.review_model, temperature=0.2, review=True,
            )
            items = data.get("translations") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise ProviderError("中文字幕润色结果格式异常")
            pending_ids = {str(unit["id"]) for unit in chunk}
            for item in items:
                if not isinstance(item, dict):
                    continue
                uid = str(item.get("id") or "")
                text = str(item.get("text") or "").strip()
                if uid in pending_ids and text:
                    output[uid] = text
            missing = pending_ids - set(output)
            if missing:
                raise ProviderError(f"中文字幕润色缺少段落：{'、'.join(sorted(missing)[:6])}")
        return output

    def resplit_duplicate_units(self, units: list[dict], final_map: dict[str, str],
                                style: dict, glossary: list[dict], preset_label: str,
                                video_context: dict | None = None) -> dict[str, str]:
        """Repair duplicated content across adjacent subtitle units.

        Automatic captions often split one sentence over several cues. If the
        translator repeated the whole phrase in multiple cues, ask a second
        pass to re-split the already translated content by source cue without
        duplicating it. Only chunks that look suspicious are sent.
        """
        result = dict(final_map)
        system = (
            "你是字幕译后编辑。以下相邻字幕可能是同一句话被字幕轨拆开的片段。"
            "请检查是否存在跨条重复翻译、把相邻条的内容并入当前条，或一句完整意思在两条里各译了一遍。"
            "如果存在，请把译文按每条日文原文重新分配：每个 id 只保留自己原文承载的部分，"
            "所有 id 按顺序拼接后应自然连贯，任何短语和语义不得重复；不要添加原文没有的信息。"
            "每个 id 必须给出非空译文，可以很短（例如“去。”）。如果这组没有重复问题，保持原文不变。"
            "只输出 JSON：{\"translations\":{\"u12\":\"...\"}}。"
        )
        windows: list[list[dict]] = []
        seen_windows: set[tuple[int, int]] = set()
        for index in range(1, len(units)):
            if not _pair_needs_resplit(units[index - 1], units[index], result):
                continue
            start = max(0, index - 2)
            end = min(len(units), index + 2)
            if (start, end) in seen_windows:
                continue
            seen_windows.add((start, end))
            windows.append(units[start:end])
        for chunk in windows:
            if len(chunk) < 2:
                continue
            ids = {str(unit["id"]) for unit in chunk}
            payload = {
                "target_language": "简体中文",
                "preset": preset_label,
                "video": video_context or {},
                "style": style,
                "glossary": glossary,
                "items": [
                    {
                        "id": str(unit["id"]),
                        "source": _unit_source_text(unit),
                        "translation": result.get(str(unit["id"]), ""),
                    }
                    for unit in chunk
                ],
            }
            try:
                data = self.chat_json(
                    system, json.dumps(payload, ensure_ascii=False),
                    model=self.review_model, temperature=0.0, review=True,
                )
            except ProviderError:
                continue
            raw = data.get("translations") if isinstance(data, dict) else None
            pairs: list[tuple[object, object]] = []
            if isinstance(raw, dict):
                pairs = list(raw.items())
            elif isinstance(raw, list):
                pairs = [(item.get("id"), item.get("text")) for item in raw if isinstance(item, dict)]
            for uid, text in pairs:
                uid = str(uid or "")
                text = str(text or "").strip()
                if uid in ids and text:
                    result[uid] = text
        return result

    def triage_ambiguous_units(self, units: list[dict], final_map: dict[str, str],
                               issues: list[dict], style: dict, glossary: list[dict],
                               preset_label: str, video_context: dict | None = None,
                               max_flags: int = 4) -> dict[str, dict]:
        """Read-only post-verification pass: select units for human review.

        This is intentionally conservative. It never rewrites a translation and
        only returns high-confidence ambiguity flags for a small candidate set.
        """
        if not units:
            return {}
        by_unit: dict[str, list[dict]] = {}
        for issue in issues or []:
            uid = str(issue.get("unit_id") or "")
            by_unit.setdefault(uid, []).append(issue)
        items = []
        for unit in units[:16]:
            uid = str(unit.get("id") or "")
            if not uid:
                continue
            items.append({
                "id": uid,
                "source": str(unit.get("source") or unit.get("text") or ""),
                "translation": str(final_map.get(uid) or unit.get("translation") or ""),
                "issues": [
                    {
                        "category": item.get("category"),
                        "severity": item.get("severity"),
                        "resolved": item.get("resolved"),
                        "verification_status": item.get("verification_status"),
                        "note": str(item.get("note") or "")[:180],
                    }
                    for item in by_unit.get(uid, [])[:4]
                ],
            })
        if not items:
            return {}
        system = (
            "你是字幕后验复核分诊器。只判断哪些译文值得人工复核，绝对不要改写译文。"
            "只输出 JSON，不要 Markdown。\n"
            "只标记你有充分理由的高风险项：指代不明、主语/说话人不确定、原文 OCR/ASR 噪声导致猜测、"
            "专名/术语可能多解、修复后语义边界变化。不要标记纯风格偏好、标点/措辞润色、已通过验收的普通问题。"
            "宁可不标，也不要凑数；没有高置信度项就返回空数组。\n"
            "最多返回 " + str(max(1, int(max_flags))) + " 条。"
            '输出 JSON：{"flags":[{"unit_id":"u1","confidence":0.85,'
            '"reasons":["ambiguous_referent"],"note":"需要人工确认的理由"}]}。'
        )
        payload = {
            "task": "review_triage",
            "preset": preset_label,
            "video": video_context or {},
            "style": style,
            "glossary": glossary,
            "items": items,
        }
        data = self.chat_json(
            system, json.dumps(payload, ensure_ascii=False),
            model=self.review_model, temperature=0.0, review=True,
        )
        raw = data.get("flags") if isinstance(data, dict) else None
        result: dict[str, dict] = {}
        if not isinstance(raw, list):
            return result
        allowed = {str(unit.get("id") or "") for unit in units}
        for item in raw:
            if not isinstance(item, dict):
                continue
            uid = str(item.get("unit_id") or item.get("id") or "")
            if uid not in allowed:
                continue
            try:
                confidence = float(item.get("confidence") or 0.0)
            except (TypeError, ValueError):
                confidence = 0.0
            reasons = [str(reason).strip() for reason in (item.get("reasons") or []) if str(reason).strip()]
            note = str(item.get("note") or item.get("explanation") or "").strip()
            if confidence < 0.8 or not (reasons or note):
                continue
            result[uid] = {
                "confidence": round(min(1.0, confidence), 3),
                "reasons": reasons,
                "note": note,
            }
            if len(result) >= max(1, int(max_flags)):
                break
        return result

    def diagnose_units(self, units: list[dict], draft_map: dict[str, str],
                       style: dict, glossary: list[dict], preset_label: str,
                       video_context: dict | None = None,
                       exemplars: list[dict] | None = None) -> list[dict]:
        """Stage 1: MQM-style structured diagnosis only; never rewrites text."""
        context = video_context if isinstance(video_context, dict) else {}
        weight_guidance = ""
        raw_weights = context.get("mqm_weights")
        if isinstance(raw_weights, dict):
            parts = []
            for key in ("accuracy", "terminology", "fluency", "style"):
                try:
                    parts.append(f"{key}={float(raw_weights.get(key, 1.0)):.2f}")
                except (TypeError, ValueError):
                    parts.append(f"{key}=1.00")
            label = str(context.get("mqm_profile_label") or context.get("mqm_profile") or "").strip()
            weight_guidance = (
                f"本任务 MQM 权重档案：{label or 'balanced'}（维度权重：{'、'.join(parts)}）。"
                "权重用于安排复核优先级和计算加权罚分；权重低的维度也不要漏报真实错误，"
                "权重高的维度也不要为了凑分制造问题。\n"
            )
        system = (
            "你是独立的字幕 MQM 翻译质量诊断器。只做诊断，不改写译文，不输出修订后的句子。"
            "只输出 JSON，不要 Markdown。\n"
            "原文可能来自自动语音识别（ASR）或 OCR 画面字幕识别，会有同音词、形近字、"
            "角色名/卡牌名/专有名词认错、缺标点和断句错误。先根据原文、风格档案、术语表和上下文判断真实含义，再诊断译文。\n"
            "按 MQM 风格找出必须修改的问题，category 使用以下之一：\n"
            "accuracy/mistranslation、accuracy/omission、accuracy/addition、"
            "accuracy/untranslated_text、terminology/inconsistent_use、"
            "terminology/inappropriate_for_context、fluency/grammar、fluency/awkward、"
            "fluency/punctuation、fluency/register、style/awkward。\n"
            "同时检查同一批 items 内相邻字幕是否重复翻译了同一内容，或把相邻条的内容并入当前条；"
            "如果原文本身没有重复，译文重复属于必须修复的问题（category 用 accuracy/addition 或 accuracy/omission）。\n"
            "只报告确实需要修复的错误；不要报告没有具体改法的意见或“无明显问题”。"
            "只有当翻译腔明显影响阅读（例如整句英文语序逐词硬译、长定语堆叠、无必要的被动句、"
            "冗余代词，或连续堆用“进行/具有/使得/对于/这是……的”），并且能用中文常见说法明显改写、"
            "同时不改变事实与语气时，才报为 fluency/awkward 或 style/awkward；"
            "严重度按影响设为 minor，严重妨碍理解时才用 major。"
            "中文观众已经熟悉的外来表达、固定译法、原文比喻、轻微书面腔和可接受的直译不要报错；"
            "不要追求完全去除翻译腔。仅仅个人用词偏好、同义改写或轻微语气差异不要报错。"
            "如果初稿译法正确，不要报 issue；suggested_edit 必须给出与 span 不同的替换文本（删除用 [DELETE]），"
            "不能把原译原样抄进 suggested_edit。previous_context / next_context / 其他 unit 的内容只用于判断指代，"
            "不要把相邻字幕的内容补进当前 unit；当前原文看起来像半句时也不要强行补全。每个问题必须能定位到初稿中的具体 span；"
            "漏译时填应补上的文本，删除时填 [DELETE]。span 可空的情况只有漏译等无法表达为原译片段的问题，"
            "这时必须给出 suggested_edit。\n"
            "如果引用了 exemplars，把对应的 evidence_id 填进 evidence_ids；不要编造 evidence_id。"
            "每个单元可以有多条问题，但不要重复同一问题；没有问题时 issues 返回空数组。\n"
            "severity：major=会误导观众的语义/事实/术语错误；minor=语义基本正确但影响阅读。\n"
            + "风格校准：" + _style_calibration_guidance(style) + "\n"
            + weight_guidance
            + "不要把原文本身的 ASR/OCR 误识、缺字、乱码、引号异常或被消音片段当作译文错误；"
            "如果译文已经按上下文作出合理修正并保持原意，不要仅因原文有噪声而报 issue。\n"
            "如果当前译文只是另一种同样忠实、更贴合风格的表达，或只是语气强弱、aspect/程度、用词偏好差异，"
            "不要为了偏好而报错；确实有差别但不会误导观众时最多定为 minor。\n"
            "忠实不等于逐词对应：如果译文用中文动词、惯用搭配或自然句式改写了英文名词、被动或从句，"
            "但事实、程度、因果、评价和语气都保留，不要按漏译或误译处理；不要要求强制保留英文词性或"
            "把 catalyst 一类普通名词机械译成同一个中文名词。只有在含义、事实、限定程度或逻辑关系确实丢失时，"
            "才按 accuracy 问题报告。\n"
            '输出 JSON：{"issues":[{"unit_id":"u1","span":"初稿中的原片段","category":"accuracy/mistranslation",'
            '"severity":"major","explanation":"具体问题","suggested_edit":"替换后的片段","evidence_ids":["tm-..."]}]}。'
        )
        chunks = _chunk_units(units)
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        all_issues: list[dict] = []
        for chunk in chunks:
            if not chunk:
                continue
            first = positions.get(chunk[0]["id"], 0)
            last = positions.get(chunk[-1]["id"], first + len(chunk) - 1)
            previous_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[max(0, first - 2):first]
            ]
            next_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[last + 1:last + 3]
            ]
            precheck = []
            for unit in chunk:
                missing = _glossary_misses(unit.get("text", ""), draft_map.get(unit["id"], ""), glossary)
                if missing:
                    precheck.append({"unit_id": unit["id"], "glossary_missing": missing})
            query_text = " ".join(unit.get("text", "") for unit in chunk)
            chunk_examples = retrieve_examples(query_text, exemplars or [], limit=3)
            payload = {
                "task": "diagnose_subtitles",
                "target_language": "简体中文",
                "preset": preset_label,
                "video": context,
                "style": style,
                "glossary": glossary,
                "previous_context": previous_context,
                "next_context": next_context,
                "precheck": precheck,
                "exemplars": chunk_examples,
                "items": [
                    {"id": unit["id"], "source": unit.get("text", ""),
                     "draft": draft_map.get(unit["id"], "")}
                    for unit in chunk
                ],
            }
            data = self.chat_json(
                system, json.dumps(payload, ensure_ascii=False),
                model=self.review_model, temperature=0.1, review=True,
            )
            if not isinstance(data, dict):
                raise ProviderError("翻译诊断结果格式异常")
            ids = {unit["id"] for unit in chunk}
            raw_issues = data.get("issues") if isinstance(data.get("issues"), list) else []
            per_unit_count: dict[str, int] = {}
            seen: set[tuple[str, str, str, str]] = set()
            for raw in raw_issues:
                if not isinstance(raw, dict):
                    continue
                uid = str(raw.get("unit_id") or raw.get("id") or "")
                if uid not in ids:
                    continue
                category = str(raw.get("category") or raw.get("type") or "accuracy/mistranslation").strip()
                if "no_error" in category.lower().replace("-", "_") or category.lower() == "none":
                    continue
                explanation = str(raw.get("explanation") or raw.get("note") or "").strip()
                if not explanation or _is_non_actionable_note(explanation):
                    continue
                span = str(raw.get("span") or "").strip()
                has_suggestion = ("suggested_edit" in raw) or ("suggested_fix" in raw)
                suggested = str(raw.get("suggested_edit", raw.get("suggested_fix", "")) or "").strip()
                if not span and not has_suggestion:
                    continue
                # A "fix" identical to the original span is not an actionable
                # diagnosis (models sometimes explain that the draft is right).
                if span and suggested and suggested == span and suggested != "[DELETE]":
                    continue
                severity = _calibrate_severity(category, raw.get("severity"))
                raw_evidence = raw.get("evidence_ids", raw.get("evidence_id"))
                if isinstance(raw_evidence, list):
                    evidence_ids = [str(item).strip() for item in raw_evidence if str(item).strip()]
                elif raw_evidence:
                    evidence_ids = [str(raw_evidence).strip()]
                else:
                    evidence_ids = []
                key = (uid, span, category, explanation)
                if key in seen:
                    continue
                seen.add(key)
                per_unit_count[uid] = per_unit_count.get(uid, 0) + 1
                all_issues.append({
                    "unit_id": uid,
                    "issue_id": f"{uid}-i{per_unit_count[uid]}",
                    "span": span,
                    "category": category,
                    "severity": severity,
                    "explanation": explanation,
                    "suggested_edit": suggested,
                    "evidence_ids": evidence_ids,
                })
        return all_issues

    def repair_units(self, units: list[dict], draft_map: dict[str, str],
                     issues: list[dict], style: dict, glossary: list[dict],
                     preset_label: str, video_context: dict | None = None,
                     exemplars: list[dict] | None = None) -> dict:
        """Stage 2: apply only the diagnosed edits under an edit contract."""
        context = video_context if isinstance(video_context, dict) else {}
        if not issues:
            return {"revisions": {}, "changes": [], "changes_by_issue": {}}
        issues_by_unit: dict[str, list[dict]] = {}
        for issue in issues:
            if isinstance(issue, dict) and issue.get("unit_id") and issue.get("issue_id"):
                issues_by_unit.setdefault(str(issue["unit_id"]), []).append(issue)
        if not issues_by_unit:
            return {"revisions": {}, "changes": [], "changes_by_issue": {}}
        system = (
            "你是受约束的字幕译后编辑（post-editor）。只修复诊断器指出的问题，"
            "不重新翻译整段，不改写没有被诊断的内容。只输出 JSON，不要 Markdown。\n"
            "编辑契约：\n"
            "1. 只修改 items 中各 issue 指向的文本；未在 issues 中指出的句子、事实、数字、人名和语气逐字保留；\n"
            "2. suggested_edit 是替换 span 的文本；[DELETE] 或空字符串表示删除该 span；"
            "漏译时按 suggested_edit 插入补充内容；\n"
            "3. 不得把某条 issue 的修改扩散到其他问题，不借机润色、不补充原文没有的信息；\n"
            "4. 如果某条 issue 无法安全修复，保持该处原样，不要编造替换，也不要在 changes 中记录未执行的修改；\n"
            "5. 每条真正执行的修改用 issue_id 引用诊断记录；corrected 是修复后的完整中文译文；\n"
            "6. previous_context / next_context / exemplars 只用于理解指代、术语和风格，"
            "不要把它们的内容抄进当前译文；当前句子看起来不完整时也保留原样，不从相邻字幕补内容。\n"
            '输出 JSON：{"repairs":[{"unit_id":"u1","corrected":"修复后的完整中文",'
            '"changes":[{"issue_id":"u1-i1","original_span":"初稿原片段",'
            '"corrected_span":"修复后片段","rationale":"对应诊断的说明"}]}]}。'
        )
        chunks = _chunk_units(units)
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        revisions: dict[str, str] = {}
        changes: list[dict] = []
        changes_by_issue: dict[str, dict] = {}
        for chunk in chunks:
            if not chunk:
                continue
            flagged = [unit for unit in chunk if unit["id"] in issues_by_unit]
            if not flagged:
                continue
            first = positions.get(chunk[0]["id"], 0)
            last = positions.get(chunk[-1]["id"], first + len(chunk) - 1)
            previous_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[max(0, first - 2):first]
            ]
            next_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[last + 1:last + 3]
            ]
            query_text = " ".join(unit.get("text", "") for unit in flagged)
            chunk_examples = retrieve_examples(query_text, exemplars or [], limit=3)
            payload = {
                "task": "repair_subtitles",
                "target_language": "简体中文",
                "preset": preset_label,
                "video": context,
                "style": style,
                "glossary": glossary,
                "previous_context": previous_context,
                "next_context": next_context,
                "exemplars": chunk_examples,
                "edit_contract": [
                    "Only edit spans mentioned in issues.",
                    "Preserve all facts, numbers, names, terminology and tone.",
                    "Do not rewrite or polish unflagged text.",
                ],
                "items": [
                    {
                        "id": unit["id"],
                        "source": unit.get("text", ""),
                        "draft": draft_map.get(unit["id"], ""),
                        "issues": issues_by_unit[unit["id"]],
                    }
                    for unit in flagged
                ],
            }
            data = self.chat_json(
                system, json.dumps(payload, ensure_ascii=False),
                model=self.model, temperature=0.1,
            )
            if not isinstance(data, dict):
                raise ProviderError("译后修复结果格式异常")
            raw_repairs = data.get("repairs")
            entries: list[dict] = []
            if isinstance(raw_repairs, list):
                entries = [item for item in raw_repairs if isinstance(item, dict)]
            elif isinstance(raw_repairs, dict):
                for uid, value in raw_repairs.items():
                    if isinstance(value, str):
                        entries.append({"unit_id": uid, "corrected": value, "changes": []})
                    elif isinstance(value, dict):
                        entry = dict(value)
                        entry["unit_id"] = value.get("unit_id") or uid
                        entries.append(entry)
            flagged_ids = {unit["id"] for unit in flagged}
            for entry in entries:
                uid = str(entry.get("unit_id") or "")
                if uid not in flagged_ids:
                    continue
                corrected = str(entry.get("corrected") or entry.get("text") or "").strip()
                draft = str(draft_map.get(uid) or "").strip()
                if not corrected or corrected == draft:
                    continue
                allowed = {issue["issue_id"] for issue in issues_by_unit.get(uid, [])}
                unit_changes: list[dict] = []
                raw_changes = entry.get("changes")
                if isinstance(raw_changes, list):
                    for raw_change in raw_changes:
                        if not isinstance(raw_change, dict):
                            continue
                        issue_id = str(raw_change.get("issue_id") or "")
                        if issue_id not in allowed:
                            continue
                        change = {
                            "unit_id": uid,
                            "issue_id": issue_id,
                            "original_span": str(raw_change.get("original_span") or "").strip(),
                            "corrected_span": str(raw_change.get("corrected_span") or "").strip(),
                            "rationale": str(raw_change.get("rationale") or "").strip(),
                        }
                        unit_changes.append(change)
                        changes_by_issue[issue_id] = change
                        changes.append(change)
                revisions[uid] = corrected
        return {"revisions": revisions, "changes": changes, "changes_by_issue": changes_by_issue}

    def verify_units(self, units: list[dict], draft_map: dict[str, str],
                     issues: list[dict], revisions: dict[str, str],
                     style: dict, glossary: list[dict], preset_label: str,
                     video_context: dict | None = None,
                     exemplars: list[dict] | None = None) -> dict:
        """Read-only verification of repairs; never rewrites the translation."""
        context = video_context if isinstance(video_context, dict) else {}
        if not revisions:
            return {"statuses": {}, "new_issues": []}
        issues_by_unit: dict[str, list[dict]] = {}
        for issue in issues:
            if isinstance(issue, dict) and issue.get("unit_id") and issue.get("issue_id"):
                issues_by_unit.setdefault(str(issue["unit_id"]), []).append(issue)
        system = (
            "你是独立的只读字幕验收员。不要改写译文，不要输出修订后的全文，只核对诊断问题是否真的解决。"
            "只输出 JSON，不要 Markdown。\n"
            "对每个输入单位，对照 source、draft、corrected、issues 和 changes 逐条验收：\n"
            "resolved=诊断问题已确实解决，且修复没有引入新错误；"
            "partial=只解决一部分，或还有遗留；unresolved=没有解决或无法确认。"
            "不要仅凭修复器的声明判定，要核对修复后的文本。\n"
            "同样不要要求逐词对应：修复后用自然中文改写英文名词或句式，只要事实、程度、因果、评价和语气"
            "保持完整，就应视为解决了语义问题；只有确实丢失或改错信息才判为 partial/unresolved。\n"
            "如果修复引入了新的严重错误，放进 new_issues（只报告，不要自己修复）；没有则空数组。"
            "previous_context / next_context / exemplars 只用于理解指代、术语和风格。\n"
            '输出 JSON：{"results":[{"unit_id":"u1","issue_id":"u1-i1",'
            '"status":"resolved","note":"验收依据"}],"new_issues":[{"unit_id":"u1",'
            '"span":"修复后译文中的问题片段","category":"accuracy/mistranslation",'
            '"severity":"major","explanation":"具体问题","suggested_edit":"仅作为线索"}]}。'
        )
        chunks = _chunk_units(units)
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        statuses: dict[str, dict] = {}
        new_issues: list[dict] = []
        for chunk in chunks:
            if not chunk:
                continue
            flagged = [unit for unit in chunk if unit["id"] in revisions]
            if not flagged:
                continue
            first = positions.get(chunk[0]["id"], 0)
            last = positions.get(chunk[-1]["id"], first + len(chunk) - 1)
            previous_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[max(0, first - 2):first]
            ]
            next_context = [
                {"source": unit.get("text", ""), "draft": draft_map.get(unit["id"], "")}
                for unit in units[last + 1:last + 3]
            ]
            query_text = " ".join(unit.get("text", "") for unit in flagged)
            chunk_examples = retrieve_examples(query_text, exemplars or [], limit=3)
            payload = {
                "task": "verify_subtitle_repairs",
                "target_language": "简体中文",
                "preset": preset_label,
                "video": context,
                "style": style,
                "glossary": glossary,
                "previous_context": previous_context,
                "next_context": next_context,
                "exemplars": chunk_examples,
                "items": [
                    {
                        "id": unit["id"],
                        "source": unit.get("text", ""),
                        "draft": draft_map.get(unit["id"], ""),
                        "corrected": revisions.get(unit["id"], ""),
                        "issues": issues_by_unit.get(unit["id"], []),
                    }
                    for unit in flagged
                ],
            }
            data = self.chat_json(
                system, json.dumps(payload, ensure_ascii=False),
                model=self.review_model, temperature=0.0, review=True,
            )
            if not isinstance(data, dict):
                raise ProviderError("只读验收结果格式异常")
            ids = {unit["id"] for unit in flagged}
            allowed_issue_ids = {
                str(issue.get("issue_id"))
                for unit in flagged
                for issue in issues_by_unit.get(unit["id"], [])
            }
            raw_results = data.get("results")
            if isinstance(raw_results, list):
                for raw in raw_results:
                    if not isinstance(raw, dict):
                        continue
                    uid = str(raw.get("unit_id") or "")
                    issue_id = str(raw.get("issue_id") or "")
                    if uid not in ids or issue_id not in allowed_issue_ids:
                        continue
                    status = str(raw.get("status") or "unresolved").lower()
                    if status not in ("resolved", "partial", "unresolved"):
                        status = "unresolved"
                    statuses[issue_id] = {
                        "status": status,
                        "note": str(raw.get("note") or "").strip(),
                    }
            raw_new = data.get("new_issues")
            if isinstance(raw_new, list):
                for raw in raw_new:
                    if not isinstance(raw, dict):
                        continue
                    uid = str(raw.get("unit_id") or "")
                    if uid not in ids:
                        continue
                    explanation = str(raw.get("explanation") or raw.get("note") or "").strip()
                    if not explanation or _is_non_actionable_note(explanation):
                        continue
                    span = str(raw.get("span") or "").strip()
                    suggested = str(raw.get("suggested_edit") or raw.get("suggested_fix") or "").strip()
                    if not span and not suggested:
                        continue
                    if span and suggested == span and suggested != "[DELETE]":
                        continue
                    category = str(raw.get("category") or "verification/new_issue").strip()
                    new_issues.append({
                        "unit_id": uid,
                        "span": span,
                        "category": category,
                        "severity": _calibrate_severity(category, raw.get("severity")),
                        "explanation": explanation,
                        "suggested_edit": suggested,
                        "evidence_ids": [],
                        "source": "verification",
                    })
        return {"statuses": statuses, "new_issues": new_issues}

    def review_units(self, units: list[dict], draft_map: dict[str, str],
                     style: dict, glossary: list[dict], preset_label: str,
                     video_context: dict | None = None,
                     exemplars: list[dict] | None = None) -> dict:
        """Two-stage diagnose-then-repair post-editing.

        Diagnosis and repair are separate requests. A clean diagnosis stops
        immediately (no repair call). The repairer is constrained by edit
        contract and only receives units that have diagnosed issues.
        """
        diagnosis = self.diagnose_units(
            units, draft_map, style, glossary, preset_label,
            video_context=video_context, exemplars=exemplars,
        )
        if not diagnosis:
            return {"revisions": {}, "issues": []}
        repair_result = self.repair_units(
            units, draft_map, diagnosis, style, glossary, preset_label,
            video_context=video_context, exemplars=exemplars,
        )
        revisions = repair_result.get("revisions") or {}
        changes_by_issue = repair_result.get("changes_by_issue") or {}
        verification = {"statuses": {}, "new_issues": []}
        if revisions:
            try:
                verification = self.verify_units(
                    units, draft_map, diagnosis, revisions, style, glossary,
                    preset_label, video_context=video_context,
                    exemplars=exemplars,
                )
            except ProviderError:
                # A read-only verifier failure must not discard a usable repair.
                verification = {"statuses": {}, "new_issues": []}
        # If the read-only verifier explicitly recommends the original draft
        # (for example it caught a repair that pulled the next unit's content
        # into this one), roll that repair back instead of keeping a duplicated
        # or shifted subtitle.
        def _same_text(left: str, right: str) -> bool:
            normalize = lambda value: re.sub(r"[\W_]+", "", str(value or "")).casefold()
            return bool(normalize(left)) and normalize(left) == normalize(right)

        for extra in verification.get("new_issues") or []:
            uid = str(extra.get("unit_id") or "")
            if uid in revisions and _same_text(extra.get("suggested_edit"), draft_map.get(uid, "")):
                revisions.pop(uid, None)
        statuses = verification.get("statuses") or {}
        merged_issues: list[dict] = []
        for issue in diagnosis:
            uid = str(issue.get("unit_id") or "")
            corrected = str(revisions.get(uid) or "").strip()
            issue_id = str(issue.get("issue_id") or "")
            if corrected:
                status_info = statuses.get(issue_id) or {}
                status = status_info.get("status")
                if not status:
                    structural = bool(issue_id in changes_by_issue or not changes_by_issue)
                    status = "resolved" if structural else "unresolved"
                resolved = status == "resolved"
            else:
                status = "not_repaired"
                resolved = False
            item = {
                "unit_id": uid,
                "issue_id": issue_id,
                "type": str(issue.get("category") or "准确性"),
                "category": str(issue.get("category") or "准确性"),
                "severity": issue.get("severity") or "minor",
                "note": str(issue.get("explanation") or ""),
                "span": str(issue.get("span") or ""),
                "suggested_edit": str(issue.get("suggested_edit") or ""),
                "evidence_ids": issue.get("evidence_ids") or [],
                "before": draft_map.get(uid, ""),
                "after": corrected,
                "resolved": resolved,
                "verification_status": status,
            }
            verify_note = (statuses.get(issue_id) or {}).get("note")
            if verify_note:
                item["verification_note"] = verify_note
            change = changes_by_issue.get(issue_id)
            if change:
                item["change"] = change
            merged_issues.append(item)
        known = {
            (str(item.get("unit_id") or ""), str(item.get("span") or ""),
             str(item.get("category") or ""), str(item.get("note") or ""))
            for item in merged_issues
        }
        for index, extra in enumerate(verification.get("new_issues") or [], start=1):
            uid = str(extra.get("unit_id") or "")
            key = (
                uid, str(extra.get("span") or ""),
                str(extra.get("category") or ""), str(extra.get("explanation") or ""),
            )
            if key in known:
                continue
            known.add(key)
            corrected = str(revisions.get(uid) or "").strip()
            merged_issues.append({
                "unit_id": uid,
                "issue_id": f"{uid}-v{index}",
                "type": str(extra.get("category") or "验收发现"),
                "category": str(extra.get("category") or "验收发现"),
                "severity": extra.get("severity") or "minor",
                "note": str(extra.get("explanation") or ""),
                "span": str(extra.get("span") or ""),
                "suggested_edit": str(extra.get("suggested_edit") or ""),
                "evidence_ids": extra.get("evidence_ids") or [],
                "before": draft_map.get(uid, ""),
                "after": corrected,
                "resolved": False,
                "verification_status": "unresolved",
                "source": "verification",
            })
        return {"revisions": revisions, "issues": merged_issues}
