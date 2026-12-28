window.DEMO_DATA = {
  "videoId": "Gm7CT30D7Jw",
  "title": "The Year the 2000s Ended",
  "author": "NationSquid",
  "sourceUrl": "https://www.youtube.com/watch?v=Gm7CT30D7Jw",
  "sourceLabel": "YouTube · 平台英文字幕",
  "processedLabel": "前 2 分钟实际运行",
  "duration": 120.0,
  "jobId": "6dbab31d2a",
  "processedAt": "2026-12-28T01:23:23-08:00",
  "models": {
    "translate": "deepseek-chat",
    "review": "deepseek-chat",
    "asr": "whisper-1"
  },
  "style": {
    "genre": "文化历史解说 / 视频论文",
    "register": "清晰、口语化、有节奏，带有论证性和轻微戏剧感",
    "audience": "对流行文化、历史和经济感兴趣的普通观众，熟悉网络视频论文风格",
    "summary": "视频探讨“2000年代”在文化意义上何时结束，提出2008年9月15日雷曼兄弟破产是关键转折点，并解释其引发的连锁反应。翻译需保持论证逻辑清晰，口语化表达自然，同时准确传达历史和经济术语。",
    "rules": [
      "保持原文的论证节奏和反问、设问语气，如“Wrong.”译为“错了。”，保留其干脆感。",
      "时间、日期、数字必须精确翻译，如“Friday, January 1st, 2010”译为“2010年1月1日，星期五”。",
      "经济与历史术语采用通用译名，如“Lehman Brothers”译为“雷曼兄弟”，“2008 financial crisis”译为“2008年金融危机”。",
      "口语化表达和比喻需本地化但不过度，如“got the ball rolling”译为“推动了……”，保留形象感。",
      "长句适当拆分，确保中文字幕每行不超过15-18字，符合阅读节奏。",
      "专有名词如“Gregorian calendar”译为“格里高利历”，首次出现可加注“公历”。"
    ],
    "localization_level": "natural",
    "dnt": [
      "Lehman Brothers",
      "Gregorian calendar",
      "Great Depression"
    ],
    "preset_label": "自动判断"
  },
  "mqm": {
    "profile": "educational",
    "label": "教程/科普/课程",
    "description": "概念、步骤、术语和因果关系优先，便于学习理解。",
    "weights": {
      "accuracy": 1.2,
      "terminology": 1.2,
      "fluency": 1.0,
      "style": 0.7
    },
    "severity_weights": {
      "minor": 1.0,
      "major": 5.0
    },
    "reason": "视频以解释性、论证性内容为主，涉及历史事件和经济概念，需要确保术语准确、逻辑清晰、因果关系明确，便于观众理解。风格上允许口语化，但信息准确性优先，因此选择educational档案。",
    "policy": "style_aware_v1",
    "total_penalty": 12.0,
    "remaining_penalty": 0.0,
    "penalty_per_100_units": 0.0,
    "by_dimension": {
      "accuracy": 12.0,
      "terminology": 0.0,
      "fluency": 0.0,
      "style": 0.0
    }
  },
  "glossary": [
    {
      "source": "Lehman Brothers",
      "target": "雷曼兄弟",
      "note": "投资银行名称，统一使用"
    },
    {
      "source": "2008 financial crisis",
      "target": "2008年金融危机",
      "note": "固定译法"
    },
    {
      "source": "Gregorian calendar",
      "target": "格里高利历",
      "note": "可加注“公历”"
    },
    {
      "source": "Great Depression",
      "target": "大萧条",
      "note": "指1930年代经济危机"
    },
    {
      "source": "watershed moment",
      "target": "分水岭时刻",
      "note": "比喻关键转折点"
    },
    {
      "source": "domino effect",
      "target": "多米诺骨牌效应",
      "note": "原文为“biggest domino”，可意译"
    },
    {
      "source": "ripple effect",
      "target": "连锁反应",
      "note": "与domino effect区分，此处用“涟漪效应”亦可"
    },
    {
      "source": "pop culture",
      "target": "流行文化",
      "note": "固定译法"
    },
    {
      "source": "mass media",
      "target": "大众媒体",
      "note": "固定译法"
    },
    {
      "source": "social media",
      "target": "社交媒体",
      "note": "固定译法"
    },
    {
      "source": "investment bank",
      "target": "投资银行",
      "note": "金融术语"
    },
    {
      "source": "bankrupt",
      "target": "破产",
      "note": "动词，如“went bankrupt”译为“破产”"
    },
    {
      "source": "catalyst",
      "target": "催化剂",
      "note": "比喻推动因素"
    },
    {
      "source": "economic downturn",
      "target": "经济衰退",
      "note": "固定译法"
    },
    {
      "source": "the 2000s",
      "target": "2000年代",
      "note": "指2000-2009年，全文统一"
    },
    {
      "source": "the 2010s",
      "target": "2010年代",
      "note": "指2010-2019年"
    }
  ],
  "issues": [
    {
      "unit_id": "u33",
      "issue_id": "u33-i1",
      "type": "accuracy/addition",
      "category": "accuracy/addition",
      "severity": "major",
      "note": "初稿把下一条原文“since the Great Depression in the 1930s”提前并入本条，导致本条译文不完整且与u34重复翻译同一内容。",
      "span": "自20世纪30年代大萧条以来",
      "suggested_edit": "最严重的经济衰退",
      "evidence_ids": [],
      "before": "毕竟，它造成了自20世纪30年代大萧条以来",
      "after": "毕竟，它造成了最严重的经济衰退",
      "resolved": true,
      "verification_status": "resolved",
      "verification_note": "初稿误将下一条的“自20世纪30年代大萧条以来”提前并入；修正后为“毕竟，它造成了最严重的经济衰退”，与原文“greatest economic downturn”对应，未引入新错误。",
      "change": {
        "unit_id": "u33",
        "issue_id": "u33-i1",
        "original_span": "自20世纪30年代大萧条以来",
        "corrected_span": "最严重的经济衰退",
        "rationale": "删除提前并入的下一条内容，按本条原文补全“greatest economic downturn”的译文。"
      },
      "mqm_dimension": "accuracy",
      "mqm_weight": 6.0
    },
    {
      "unit_id": "u34",
      "issue_id": "u34-i1",
      "type": "accuracy/addition",
      "category": "accuracy/addition",
      "severity": "major",
      "note": "“最严重的经济衰退”属于上一条原文“greatest economic downturn”的内容，被重复并入本条，造成相邻字幕重复翻译。",
      "span": "最严重的经济衰退。",
      "suggested_edit": "[DELETE]",
      "evidence_ids": [],
      "before": "最严重的经济衰退。但这是怎么发生的？",
      "after": "自20世纪30年代大萧条以来。但这是怎么发生的？",
      "resolved": true,
      "verification_status": "resolved",
      "verification_note": "初稿重复了上一条的“最严重的经济衰退”；修正后为“自20世纪30年代大萧条以来。但这是怎么发生的？”，与原文“since the Great Depression in the 1930s. But how?”对应，术语“大萧条”符合术语表。",
      "change": {
        "unit_id": "u34",
        "issue_id": "u34-i1",
        "original_span": "最严重的经济衰退。",
        "corrected_span": "自20世纪30年代大萧条以来。",
        "rationale": "删除重复的上一条内容，恢复本条原文“since the Great Depression in the 1930s”的译文。"
      },
      "mqm_dimension": "accuracy",
      "mqm_weight": 6.0
    }
  ],
  "qa": {
    "passed": true,
    "hard_pass": true,
    "checks": [
      {
        "key": "timeline",
        "label": "时间轴无重叠",
        "passed": true,
        "detail": "没有重叠"
      },
      {
        "key": "empty",
        "label": "无空字幕",
        "passed": true,
        "detail": "0 条空字幕"
      },
      {
        "key": "line_width",
        "label": "行宽符合限制",
        "passed": true,
        "detail": "全部在限制内"
      },
      {
        "key": "reading",
        "label": "阅读速度",
        "passed": false,
        "detail": "2 条语速偏快（仍可阅读）"
      },
      {
        "key": "duration",
        "label": "字幕时长",
        "passed": false,
        "detail": "3 条偏短"
      }
    ],
    "warnings": [
      "字幕 23：字幕时长偏短",
      "字幕 38：字幕时长偏短",
      "字幕 38：阅读速度 35.0 字/秒",
      "字幕 39：字幕时长偏短",
      "字幕 39：阅读速度 30.8 字/秒"
    ],
    "stats": {
      "cue_count": 39,
      "unit_count": 34,
      "overlap_count": 0,
      "empty_count": 0,
      "line_width_violations": 0,
      "duration_violations": 3,
      "cps_violations": 2,
      "avg_cps": 4.78,
      "total_chars": 544,
      "total_time": 113.72
    },
    "layout": {
      "max_line_chars": 18,
      "max_lines": 2,
      "max_cue_chars": 20,
      "max_cps": 10.0,
      "min_duration": 0.7,
      "gap": 0.06
    }
  },
  "reviewSummary": {
    "mandatory": 0,
    "recommended": 0,
    "total": 0,
    "max_suggested": 2
  },
  "subtitleStyle": {
    "font_family": "Microsoft YaHei",
    "font_size": 5.2,
    "color": "#ffffff",
    "bold": true,
    "outline": 0.24,
    "alignment": "center",
    "margin_v": 5.5,
    "margin_h": 6.0,
    "fade_enabled": true,
    "fade_ms": 200.0
  },
  "cues": [
    {
      "id": "c1",
      "unit_id": "u1",
      "start": 0.0,
      "end": 2.18,
      "text": "2000年代是什么时候结束的？",
      "lines": [
        "2000年代是什么时候结束的？"
      ],
      "source_text": "When did the 2000s end?",
      "chars": 15,
      "cps": 6.88,
      "duration": 2.18,
      "flags": []
    },
    {
      "id": "c2",
      "unit_id": "u2",
      "start": 2.48,
      "end": 3.96,
      "text": "这问题也太荒唐了。",
      "lines": [
        "这问题也太荒唐了。"
      ],
      "source_text": "Well, that's a ridiculous question.",
      "chars": 9,
      "cps": 6.08,
      "duration": 1.48,
      "flags": []
    },
    {
      "id": "c3",
      "unit_id": "u3",
      "start": 4.16,
      "end": 8.16,
      "text": "显然，它结束于2010年1月1日，星期五。",
      "lines": [
        "显然，它结束于2010",
        "年1月1日，星期五。"
      ],
      "source_text": "Obviously, it ended on Friday, January 1st, 2010.",
      "chars": 21,
      "cps": 5.25,
      "duration": 4.0,
      "flags": []
    },
    {
      "id": "c4",
      "unit_id": "u4",
      "start": 8.84,
      "end": 9.54,
      "text": "错了。",
      "lines": [
        "错了。"
      ],
      "source_text": "Wrong.",
      "chars": 3,
      "cps": 4.29,
      "duration": 0.7,
      "flags": []
    },
    {
      "id": "c5",
      "unit_id": "u5",
      "start": 9.68,
      "end": 12.12,
      "text": "如果你从字面上理解这个问题，那当然没错，",
      "lines": [
        "如果你从字面上理解这个问题，",
        "那当然没错，"
      ],
      "source_text": "Now, if you take that question literally, then sure,",
      "chars": 20,
      "cps": 8.2,
      "duration": 2.44,
      "flags": []
    },
    {
      "id": "c6",
      "unit_id": "u6",
      "start": 12.38,
      "end": 15.292,
      "text": "格里高利历——也就是世界上大多数地方使用",
      "lines": [
        "格里高利历——也就是",
        "世界上大多数地方使用"
      ],
      "source_text": "the day when the Gregorian calendar, the calendar most of the",
      "chars": 20,
      "cps": 6.87,
      "duration": 2.912,
      "flags": []
    },
    {
      "id": "c7",
      "unit_id": "u6",
      "start": 15.292,
      "end": 16.02,
      "text": "的公历——",
      "lines": [
        "的公历——"
      ],
      "source_text": "world uses,",
      "chars": 5,
      "cps": 6.87,
      "duration": 0.728,
      "flags": []
    },
    {
      "id": "c8",
      "unit_id": "u7",
      "start": 16.32,
      "end": 17.795,
      "text": "进入2010年的那一天，",
      "lines": [
        "进入2010年的那一天，"
      ],
      "source_text": "entered the year 2010",
      "chars": 12,
      "cps": 8.14,
      "duration": 1.475,
      "flags": []
    },
    {
      "id": "c9",
      "unit_id": "u7",
      "start": 17.795,
      "end": 19.56,
      "text": "就是2000年代结束的日子。",
      "lines": [
        "就是2000年代结束的日子。"
      ],
      "source_text": "is when the 2000s ended.",
      "chars": 14,
      "cps": 7.93,
      "duration": 1.765,
      "flags": []
    },
    {
      "id": "c10",
      "unit_id": "u8",
      "start": 19.82,
      "end": 22.12,
      "text": "但我今天要谈的不是这个。",
      "lines": [
        "但我今天要谈的不是这个。"
      ],
      "source_text": "But that's not what I'm talking about today.",
      "chars": 12,
      "cps": 5.22,
      "duration": 2.3,
      "flags": []
    },
    {
      "id": "c11",
      "unit_id": "u9",
      "start": 22.28,
      "end": 24.04,
      "text": "我的问题具体是：",
      "lines": [
        "我的问题具体是："
      ],
      "source_text": "My question specifically is,",
      "chars": 8,
      "cps": 4.55,
      "duration": 1.76,
      "flags": []
    },
    {
      "id": "c12",
      "unit_id": "u10",
      "start": 24.04,
      "end": 28.84,
      "text": "2000年代是什么时候不再像2000年代的？",
      "lines": [
        "2000年代是什么时候",
        "不再像2000年代的？"
      ],
      "source_text": "when did the 2000s stop feeling like the 2000s?",
      "chars": 22,
      "cps": 4.58,
      "duration": 4.8,
      "flags": []
    },
    {
      "id": "c13",
      "unit_id": "u11",
      "start": 28.94,
      "end": 33.08,
      "text": "从某个年代的气质和整体氛围来看，",
      "lines": [
        "从某个年代的气质和整体氛围来看，"
      ],
      "source_text": "Well, in terms of attitude and overall vibe of a given decade,",
      "chars": 16,
      "cps": 3.86,
      "duration": 4.14,
      "flags": []
    },
    {
      "id": "c14",
      "unit_id": "u12",
      "start": 33.36,
      "end": 38.74,
      "text": "2000年代结束于2008年9月15日，",
      "lines": [
        "2000年代结束于2008年9月15日，"
      ],
      "source_text": "the 2000s ended in 2008, on September 15th,",
      "chars": 20,
      "cps": 3.72,
      "duration": 5.38,
      "flags": []
    },
    {
      "id": "c15",
      "unit_id": "u13",
      "start": 39.04,
      "end": 42.44,
      "text": "也就是雷曼兄弟破产的那一天。",
      "lines": [
        "也就是雷曼兄弟破产的那一天。"
      ],
      "source_text": "2008, the day Lehman Brothers went bankrupt.",
      "chars": 14,
      "cps": 4.12,
      "duration": 3.4,
      "flags": []
    },
    {
      "id": "c16",
      "unit_id": "u14",
      "start": 42.44,
      "end": 46.08,
      "text": "它是美国最大的投资银行之一，",
      "lines": [
        "它是美国最大的投资银行之一，"
      ],
      "source_text": "It was one of the largest investment banks in the United States",
      "chars": 14,
      "cps": 3.85,
      "duration": 3.64,
      "flags": []
    },
    {
      "id": "c17",
      "unit_id": "u15",
      "start": 46.08,
      "end": 50.94,
      "text": "经营了150多年，如今却消失了。",
      "lines": [
        "经营了150多年，如今却消失了。"
      ],
      "source_text": "and operated for over 150 years, and now it was gone.",
      "chars": 16,
      "cps": 3.29,
      "duration": 4.86,
      "flags": []
    },
    {
      "id": "c18",
      "unit_id": "u16",
      "start": 51.18,
      "end": 53.58,
      "text": "这被视为一个分水岭",
      "lines": [
        "这被视为一个分水岭"
      ],
      "source_text": "This has been regarded as the watershed",
      "chars": 9,
      "cps": 3.75,
      "duration": 2.4,
      "flags": []
    },
    {
      "id": "c19",
      "unit_id": "u17",
      "start": 53.58,
      "end": 56.98,
      "text": "2008年金融危机中的分水岭时刻。",
      "lines": [
        "2008年金融危机中的分水岭时刻。"
      ],
      "source_text": "moment of the 2008 financial crisis.",
      "chars": 17,
      "cps": 5.0,
      "duration": 3.4,
      "flags": []
    },
    {
      "id": "c20",
      "unit_id": "u18",
      "start": 56.98,
      "end": 59.4,
      "text": "但它的意义远不止于此，",
      "lines": [
        "但它的意义远不止于此，"
      ],
      "source_text": "But it is much more than just that,",
      "chars": 11,
      "cps": 4.55,
      "duration": 2.42,
      "flags": []
    },
    {
      "id": "c21",
      "unit_id": "u19",
      "start": 59.58,
      "end": 63.92,
      "text": "所以我把这一天选为2000年代结束的日子。",
      "lines": [
        "所以我把这一天选为",
        "2000年代结束的日子。"
      ],
      "source_text": "which is why it is my pick for the day the 2000s ended.",
      "chars": 21,
      "cps": 4.84,
      "duration": 4.34,
      "flags": []
    },
    {
      "id": "c22",
      "unit_id": "u20",
      "start": 64.42,
      "end": 67.988,
      "text": "雷曼兄弟的倒闭并非2008年金融危机的起",
      "lines": [
        "雷曼兄弟的倒闭并非",
        "2008年金融危机的起"
      ],
      "source_text": "The fall of Lehman Brothers did not cause the 2008 financial",
      "chars": 20,
      "cps": 5.61,
      "duration": 3.568,
      "flags": []
    },
    {
      "id": "c23",
      "unit_id": "u20",
      "start": 67.988,
      "end": 68.38,
      "text": "因，",
      "lines": [
        "因，"
      ],
      "source_text": "crisis,",
      "chars": 2,
      "cps": 5.1,
      "duration": 0.392,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        }
      ]
    },
    {
      "id": "c24",
      "unit_id": "u21",
      "start": 68.38,
      "end": 72.32,
      "text": "但它是一个具有历史意义的重大催化剂。",
      "lines": [
        "但它是一个具有历史意义的重大催化剂。"
      ],
      "source_text": "but it was a major catalyst of historical proportions.",
      "chars": 18,
      "cps": 4.57,
      "duration": 3.94,
      "flags": []
    },
    {
      "id": "c25",
      "unit_id": "u22",
      "start": 72.34,
      "end": 76.3,
      "text": "它是被推倒的最大一块多米诺骨牌，",
      "lines": [
        "它是被推倒的最大一块多米诺骨牌，"
      ],
      "source_text": "It was the biggest domino that was knocked over",
      "chars": 16,
      "cps": 4.04,
      "duration": 3.96,
      "flags": []
    },
    {
      "id": "c26",
      "unit_id": "u23",
      "start": 76.3,
      "end": 80.62,
      "text": "推动了新一轮变革的展开，",
      "lines": [
        "推动了新一轮变革的展开，"
      ],
      "source_text": "and got the ball rolling for a whole new wave of change",
      "chars": 12,
      "cps": 2.78,
      "duration": 4.32,
      "flags": []
    },
    {
      "id": "c27",
      "unit_id": "u24",
      "start": 80.62,
      "end": 83.54,
      "text": "这场变革将从根本上改变流行文化，",
      "lines": [
        "这场变革将从根本上改变流行文化，"
      ],
      "source_text": "that would fundamentally change pop culture,",
      "chars": 16,
      "cps": 5.48,
      "duration": 2.92,
      "flags": []
    },
    {
      "id": "c28",
      "unit_id": "u25",
      "start": 83.82,
      "end": 87.62,
      "text": "引发连锁反应，影响持续数年。",
      "lines": [
        "引发连锁反应，影响持续数年。"
      ],
      "source_text": "creating a ripple effect that would be felt for several years.",
      "chars": 14,
      "cps": 3.68,
      "duration": 3.8,
      "flags": []
    },
    {
      "id": "c29",
      "unit_id": "u26",
      "start": 87.88,
      "end": 90.82,
      "text": "它改变了我们的科技、大众媒体、",
      "lines": [
        "它改变了我们的科技、大众媒体、"
      ],
      "source_text": "It changed our technology, mass media,",
      "chars": 15,
      "cps": 5.1,
      "duration": 2.94,
      "flags": []
    },
    {
      "id": "c30",
      "unit_id": "u27",
      "start": 91.36,
      "end": 94.66,
      "text": "互联网、社交媒体，甚至音乐。",
      "lines": [
        "互联网、社交媒体，甚至音乐。"
      ],
      "source_text": "the internet, social media, and even music.",
      "chars": 14,
      "cps": 4.24,
      "duration": 3.3,
      "flags": []
    },
    {
      "id": "c31",
      "unit_id": "u28",
      "start": 95.0,
      "end": 99.42,
      "text": "定义2000年代的一切开始消失，",
      "lines": [
        "定义2000年代的一切开始消失，"
      ],
      "source_text": "Everything that defined the 2000s as a decade began to disappear,",
      "chars": 16,
      "cps": 3.62,
      "duration": 4.42,
      "flags": []
    },
    {
      "id": "c32",
      "unit_id": "u29",
      "start": 99.84,
      "end": 101.92,
      "text": "缓缓开启新时代，",
      "lines": [
        "缓缓开启新时代，"
      ],
      "source_text": "slowly ushering in the new era",
      "chars": 8,
      "cps": 3.85,
      "duration": 2.08,
      "flags": []
    },
    {
      "id": "c33",
      "unit_id": "u30",
      "start": 101.92,
      "end": 105.68,
      "text": "最终塑造了2010年代。",
      "lines": [
        "最终塑造了2010年代。"
      ],
      "source_text": "that would eventually define the 2010s.",
      "chars": 12,
      "cps": 3.19,
      "duration": 3.76,
      "flags": []
    },
    {
      "id": "c34",
      "unit_id": "u31",
      "start": 105.82,
      "end": 110.72,
      "text": "我想先剖析2008年危机究竟是如何发生的，",
      "lines": [
        "我想先剖析2008年危机",
        "究竟是如何发生的，"
      ],
      "source_text": "I first want to break down how exactly the 2008 crisis even happened,",
      "chars": 21,
      "cps": 4.29,
      "duration": 4.9,
      "flags": []
    },
    {
      "id": "c35",
      "unit_id": "u32",
      "start": 110.88,
      "end": 115.077,
      "text": "因为这能解释它为何对当时文化的塑造如此",
      "lines": [
        "因为这能解释它为何",
        "对当时文化的塑造如此"
      ],
      "source_text": "as it explains why it was so relevant in influencing the culture of",
      "chars": 19,
      "cps": 4.53,
      "duration": 4.197,
      "flags": []
    },
    {
      "id": "c36",
      "unit_id": "u32",
      "start": 115.077,
      "end": 115.777,
      "text": "关键。",
      "lines": [
        "关键。"
      ],
      "source_text": "the time.",
      "chars": 3,
      "cps": 4.29,
      "duration": 0.7,
      "flags": []
    },
    {
      "id": "c37",
      "unit_id": "u33",
      "start": 116.0,
      "end": 119.28,
      "text": "毕竟，它造成了最严重的经济衰退",
      "lines": [
        "毕竟，它造成了最严重的经济衰退"
      ],
      "source_text": "After all, it created the greatest economic downturn",
      "chars": 15,
      "cps": 4.57,
      "duration": 3.28,
      "flags": []
    },
    {
      "id": "c38",
      "unit_id": "u34",
      "start": 119.28,
      "end": 119.708,
      "text": "自20世纪30年代大萧条以来。",
      "lines": [
        "自20世纪30年代大萧条以来。"
      ],
      "source_text": "since the Great Depression in",
      "chars": 15,
      "cps": 35.05,
      "duration": 0.428,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        },
        {
          "code": "cps",
          "message": "阅读速度 35.0 字/秒"
        }
      ]
    },
    {
      "id": "c39",
      "unit_id": "u34",
      "start": 119.708,
      "end": 120.0,
      "text": "但这是怎么发生的？",
      "lines": [
        "但这是怎么发生的？"
      ],
      "source_text": "the 1930s. But how?",
      "chars": 9,
      "cps": 30.82,
      "duration": 0.292,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        },
        {
          "code": "cps",
          "message": "阅读速度 30.8 字/秒"
        }
      ]
    }
  ],
  "unitCount": 34,
  "cueCount": 39,
  "sourceCount": 34
};
