"""Style-aware MQM error-type weights.

MQM's core scorecard uses severity multipliers (minor=1, major=5, critical=25)
and optional error-type weights (ETW) whose default is 1.0. This project uses
major/minor severities and applies modest, style-specific ETW profiles to
accuracy, terminology, fluency and style errors. Profiles are selected by the
style-detection call; the taxonomy itself remains fixed for comparability.
"""
from __future__ import annotations

import re

DIMENSIONS = ("accuracy", "terminology", "fluency", "style")
SEVERITY_WEIGHTS = {"minor": 1.0, "major": 5.0}

MQM_PROFILES = {
    "balanced": {
        "label": "均衡",
        "description": "各类视频通用的默认权重，四个维度同等重要。",
        "weights": {"accuracy": 1.0, "terminology": 1.0, "fluency": 1.0, "style": 1.0},
    },
    "technical": {
        "label": "技术/法律/医疗",
        "description": "术语、数字、条件和事实准确优先；表达风格变化降权。",
        "weights": {"accuracy": 1.30, "terminology": 1.30, "fluency": 0.95, "style": 0.70},
    },
    "formal": {
        "label": "新闻/纪实/访谈",
        "description": "事实与信息归属准确优先，其次术语一致和表达得体。",
        "weights": {"accuracy": 1.20, "terminology": 1.10, "fluency": 0.95, "style": 0.75},
    },
    "educational": {
        "label": "教程/科普/课程",
        "description": "概念、步骤、术语和因果关系优先，便于学习理解。",
        "weights": {"accuracy": 1.20, "terminology": 1.20, "fluency": 1.00, "style": 0.70},
    },
    "literary": {
        "label": "剧情/小说/动画/电影",
        "description": "保留叙事、人物关系和情绪，允许与原文相符的戏剧化与风格化表达。",
        "weights": {"accuracy": 1.10, "terminology": 0.90, "fluency": 0.85, "style": 0.80},
    },
    "entertainment": {
        "label": "喜剧/综艺/吐槽/短视频",
        "description": "优先可读性和节奏，允许梗、口语和适度本地化，术语权重较低。",
        "weights": {"accuracy": 1.00, "terminology": 0.80, "fluency": 1.00, "style": 0.80},
    },
}

_FORMAL_MARKERS = (
    "新闻", "纪实", "访谈", "纪录片", "政务", "商务", "法律", "医疗", "学术", "论文", "技术",
)
_EDUCATIONAL_MARKERS = ("教程", "科普", "课程", "教学", "讲解", "知识", "演示", "步骤")
_LITERARY_MARKERS = (
    "剧情", "小说", "动画", "动漫", "电影", "影视", "戏剧", "有声剧", "广播剧", "独白",
    "二次创作", "茶番", "轻小说", "奇幻", "悬疑", "恐怖", "爱情",
)
_ENTERTAINMENT_MARKERS = ("喜剧", "搞笑", "综艺", "吐槽", "梗", "短视频", "娱乐", "游戏实况")


def profile_catalog_text() -> str:
    lines = []
    for profile_id, item in MQM_PROFILES.items():
        weights = item["weights"]
        lines.append(
            f"- {profile_id}（{item['label']}）：{item['description']} "
            f"权重 accuracy={weights['accuracy']:.2f}, terminology={weights['terminology']:.2f}, "
            f"fluency={weights['fluency']:.2f}, style={weights['style']:.2f}"
        )
    return "\n".join(lines)


def resolve_mqm_profile(profile_id: str | None, style: dict | None = None) -> str:
    value = str(profile_id or "").strip().lower()
    if value in MQM_PROFILES:
        return value
    data = style if isinstance(style, dict) else {}
    text = " ".join([
        str(data.get("genre") or ""),
        str(data.get("register") or ""),
        str(data.get("summary") or ""),
        " ".join(str(rule) for rule in (data.get("rules") or [])),
    ])
    # Prefer the more specific content-type signals before the broad "剧情" bucket.
    if any(marker in text for marker in _EDUCATIONAL_MARKERS):
        return "educational"
    if any(marker in text for marker in _FORMAL_MARKERS):
        return "formal"
    if any(marker in text for marker in _LITERARY_MARKERS):
        return "literary"
    if any(marker in text for marker in _ENTERTAINMENT_MARKERS):
        return "entertainment"
    return "balanced"


def profile_weights(profile_id: str | None) -> dict[str, float]:
    resolved = resolve_mqm_profile(profile_id)
    return dict(MQM_PROFILES[resolved]["weights"])


def dimension_for_category(category: str | None) -> str:
    prefix = str(category or "").split("/", 1)[0].strip().lower()
    return prefix if prefix in DIMENSIONS else "accuracy"


def apply_mqm_weights(issues: list[dict], unit_count: int,
                      profile_id: str | None, style: dict | None = None) -> dict:
    """Attach rule-based weights to each issue and return summary metrics."""
    resolved = resolve_mqm_profile(profile_id, style)
    profile = MQM_PROFILES[resolved]
    weights = profile["weights"]
    by_dimension = {dimension: 0.0 for dimension in DIMENSIONS}
    total_penalty = 0.0
    remaining_penalty = 0.0
    for issue in issues or []:
        if not isinstance(issue, dict):
            continue
        category = str(issue.get("category") or issue.get("type") or "")
        dimension = dimension_for_category(category)
        severity = "major" if str(issue.get("severity") or "").lower() in ("major", "critical") else "minor"
        weight = SEVERITY_WEIGHTS[severity] * float(weights[dimension])
        issue["mqm_dimension"] = dimension
        issue["mqm_weight"] = round(weight, 3)
        total_penalty += weight
        if issue.get("resolved") is not True:
            remaining_penalty += weight
        by_dimension[dimension] += weight
    units = max(1, int(unit_count or 0))
    return {
        "profile": resolved,
        "label": profile["label"],
        "description": profile["description"],
        "weights": dict(weights),
        "severity_weights": dict(SEVERITY_WEIGHTS),
        "total_penalty": round(total_penalty, 2),
        "remaining_penalty": round(remaining_penalty, 2),
        "penalty_per_100_units": round(remaining_penalty / units * 100.0, 2),
        "by_dimension": {key: round(value, 2) for key, value in by_dimension.items()},
    }
