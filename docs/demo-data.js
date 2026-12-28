window.DEMO_DATA = {
  "videoId": "Gm7CT30D7Jw",
  "title": "The Year the 2000s Ended",
  "author": "NationSquid",
  "sourceUrl": "https://www.youtube.com/watch?v=Gm7CT30D7Jw",
  "sourceLabel": "YouTube · 平台字幕",
  "processedLabel": "前 2 分钟实际运行",
  "duration": 120.0,
  "jobId": "e1439e83f4",
  "processedAt": "2026-12-28T08:32:10-08:00",
  "models": {
    "translate": "deepseek-chat",
    "review": "deepseek-chat",
    "asr": "whisper-1"
  },
  "style": {
    "genre": "文化评论/历史解说",
    "register": "清晰、口语化、有节奏，带一点幽默和反问",
    "audience": "对2000年代流行文化、科技与金融危机感兴趣的普通观众",
    "summary": "视频以2008年雷曼兄弟破产为切入点，讨论2000年代文化何时真正结束，并串联金融危机对科技、媒体、互联网和音乐的影响。翻译需保留解说感、反问语气和因果链条，同时准确处理金融术语。",
    "rules": [
      "保留原文的设问与自问自答结构，如“2000年代何时结束？”和“错。”，用短句维持节奏。",
      "金融术语首次出现时使用通用中文译名，必要时保留英文缩写，如“抵押贷款支持证券（MBS）”“可调利率抵押贷款（ARM）”。",
      "时间、日期、年份和数字必须与原文一致，如“2010年1月1日”“2008年9月15日”“150多年”。",
      "口语化表达可适度本地化，但不要添加原文没有的网络梗或情绪词；反问句用“那么”“显然”等自然衔接。",
      "比喻性表达如“最大的多米诺骨牌”“涟漪效应”保留意象，确保中文可读。",
      "章节标题和专有机构名保持统一，如“雷曼兄弟”“大萧条”“2008年金融危机”。"
    ],
    "localization_level": "natural",
    "dnt": [
      "Lehman Brothers",
      "Gregorian calendar",
      "Great Depression",
      "MBS",
      "ARM"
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
    "reason": "视频以解释金融危机如何影响文化为主线，包含因果链、时间线和金融概念，需要优先保证事实、术语和逻辑准确，同时保持解说可理解性；风格变化相对次要。",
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
      "note": "机构名，首次出现可保留英文括注"
    },
    {
      "source": "2008 financial crisis",
      "target": "2008年金融危机",
      "note": "全文统一"
    },
    {
      "source": "Gregorian calendar",
      "target": "格里高利历",
      "note": "可括注“公历”"
    },
    {
      "source": "Great Depression",
      "target": "大萧条",
      "note": "指1930年代大萧条"
    },
    {
      "source": "Mortgage-Backed Securities",
      "target": "抵押贷款支持证券",
      "note": "首次出现可保留MBS"
    },
    {
      "source": "ARM",
      "target": "可调利率抵押贷款",
      "note": "章节标题中的缩写，首次出现给全称"
    },
    {
      "source": "watershed moment",
      "target": "分水岭时刻",
      "note": "固定表达"
    },
    {
      "source": "catalyst",
      "target": "催化剂",
      "note": "指历史事件的催化作用"
    },
    {
      "source": "domino",
      "target": "多米诺骨牌",
      "note": "保留比喻"
    },
    {
      "source": "ripple effect",
      "target": "涟漪效应",
      "note": "保留比喻"
    },
    {
      "source": "pop culture",
      "target": "流行文化",
      "note": "全文统一"
    },
    {
      "source": "mass media",
      "target": "大众媒体",
      "note": "全文统一"
    },
    {
      "source": "social media",
      "target": "社交媒体",
      "note": "全文统一"
    },
    {
      "source": "the 2000s",
      "target": "2000年代",
      "note": "指文化意义上的十年"
    },
    {
      "source": "the 2010s",
      "target": "2010年代",
      "note": "与2000年代对应"
    },
    {
      "source": "Housing Boom",
      "target": "房地产繁荣",
      "note": "章节标题"
    },
    {
      "source": "economic downturn",
      "target": "经济衰退",
      "note": "可依语境用“经济下行”"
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
      "suggested_edit": "[DELETE]",
      "evidence_ids": [],
      "before": "毕竟，它造成了自20世纪30年代大萧条以来",
      "after": "毕竟，它造成了",
      "resolved": true,
      "verification_status": "resolved",
      "verification_note": "修正后仅保留“毕竟，它造成了”，删除了提前并入的“自20世纪30年代大萧条以来”，与u34不再重复；但本条译文本身不完整，需与u34连读成句，属跨条切分问题，非本条诊断问题。",
      "change": {
        "unit_id": "u33",
        "issue_id": "u33-i1",
        "original_span": "自20世纪30年代大萧条以来",
        "corrected_span": "",
        "rationale": "删除提前并入的下一条内容，避免与u34重复翻译。"
      },
      "mqm_dimension": "accuracy",
      "mqm_weight": 6.0
    },
    {
      "unit_id": "u34",
      "issue_id": "u34-i1",
      "type": "accuracy/omission",
      "category": "accuracy/omission",
      "severity": "major",
      "note": "本条原文包含“since the Great Depression in the 1930s”，初稿只译出“最严重的经济衰退”，漏掉了“自20世纪30年代大萧条以来”这一比较基准。",
      "span": "最严重的经济衰退。",
      "suggested_edit": "自20世纪30年代大萧条以来最严重的经济衰退。",
      "evidence_ids": [],
      "before": "最严重的经济衰退。但这是怎么发生的？",
      "after": "自20世纪30年代大萧条以来最严重的经济衰退。但这是怎么发生的？",
      "resolved": true,
      "verification_status": "resolved",
      "verification_note": "修正后补全“自20世纪30年代大萧条以来最严重的经济衰退。但这是怎么发生的？”，比较基准与原文一致，术语“大萧条”符合术语表，未引入新错误。",
      "change": {
        "unit_id": "u34",
        "issue_id": "u34-i1",
        "original_span": "最严重的经济衰退。",
        "corrected_span": "自20世纪30年代大萧条以来最严重的经济衰退。",
        "rationale": "补回原文中“since the Great Depression in the 1930s”的比较基准。"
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
        "detail": "3 条语速偏快（仍可阅读）"
      },
      {
        "key": "duration",
        "label": "字幕时长",
        "passed": false,
        "detail": "4 条偏短"
      }
    ],
    "warnings": [
      "字幕 24：字幕时长偏短",
      "字幕 40：字幕时长偏短",
      "字幕 40：阅读速度 46.6 字/秒",
      "字幕 41：字幕时长偏短",
      "字幕 41：阅读速度 42.0 字/秒",
      "字幕 42：字幕时长偏短",
      "字幕 42：阅读速度 41.9 字/秒"
    ],
    "stats": {
      "cue_count": 42,
      "unit_count": 34,
      "overlap_count": 0,
      "empty_count": 0,
      "line_width_violations": 0,
      "duration_violations": 4,
      "cps_violations": 3,
      "avg_cps": 4.9,
      "total_chars": 557,
      "total_time": 113.7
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
      "text": "嗯，这问题问得挺荒唐。",
      "lines": [
        "嗯，这问题问得挺荒唐。"
      ],
      "source_text": "Well, that's a ridiculous question.",
      "chars": 11,
      "cps": 7.43,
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
      "text": "错。",
      "lines": [
        "错。"
      ],
      "source_text": "Wrong.",
      "chars": 2,
      "cps": 2.86,
      "duration": 0.7,
      "flags": []
    },
    {
      "id": "c5",
      "unit_id": "u5",
      "start": 9.68,
      "end": 12.12,
      "text": "当然，如果按字面理解这个问题，那没错，",
      "lines": [
        "当然，如果按字面理解",
        "这个问题，那没错，"
      ],
      "source_text": "Now, if you take that question literally, then sure,",
      "chars": 19,
      "cps": 7.79,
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
      "text": "的历法——",
      "lines": [
        "的历法——"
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
      "text": "就是2000年代结束的时候。",
      "lines": [
        "就是2000年代结束的时候。"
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
      "text": "但我今天要说的不是这个。",
      "lines": [
        "但我今天要说的不是这个。"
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
      "end": 24.02,
      "text": "我的问题具体是：",
      "lines": [
        "我的问题具体是："
      ],
      "source_text": "My question specifically is,",
      "chars": 8,
      "cps": 4.6,
      "duration": 1.74,
      "flags": []
    },
    {
      "id": "c12",
      "unit_id": "u10",
      "start": 24.04,
      "end": 27.983,
      "text": "2000年代是什么时候不再让人觉得像2000",
      "lines": [
        "2000年代是什么时候",
        "不再让人觉得像2000"
      ],
      "source_text": "when did the 2000s stop feeling like the",
      "chars": 22,
      "cps": 5.58,
      "duration": 3.943,
      "flags": []
    },
    {
      "id": "c13",
      "unit_id": "u10",
      "start": 27.983,
      "end": 28.84,
      "text": "年代的？",
      "lines": [
        "年代的？"
      ],
      "source_text": "2000s?",
      "chars": 4,
      "cps": 4.67,
      "duration": 0.857,
      "flags": []
    },
    {
      "id": "c14",
      "unit_id": "u11",
      "start": 28.94,
      "end": 33.08,
      "text": "那么，就一个年代的态度和整体氛围而言，",
      "lines": [
        "那么，就一个年代的",
        "态度和整体氛围而言，"
      ],
      "source_text": "Well, in terms of attitude and overall vibe of a given decade,",
      "chars": 19,
      "cps": 4.59,
      "duration": 4.14,
      "flags": []
    },
    {
      "id": "c15",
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
      "id": "c16",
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
      "id": "c17",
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
      "id": "c18",
      "unit_id": "u15",
      "start": 46.08,
      "end": 50.94,
      "text": "运营了150多年，如今却消失了。",
      "lines": [
        "运营了150多年，如今却消失了。"
      ],
      "source_text": "and operated for over 150 years, and now it was gone.",
      "chars": 16,
      "cps": 3.29,
      "duration": 4.86,
      "flags": []
    },
    {
      "id": "c19",
      "unit_id": "u16",
      "start": 51.18,
      "end": 53.58,
      "text": "这被视为分水岭",
      "lines": [
        "这被视为分水岭"
      ],
      "source_text": "This has been regarded as the watershed",
      "chars": 7,
      "cps": 2.92,
      "duration": 2.4,
      "flags": []
    },
    {
      "id": "c20",
      "unit_id": "u17",
      "start": 53.58,
      "end": 56.98,
      "text": "2008年金融危机的分水岭时刻。",
      "lines": [
        "2008年金融危机的分水岭时刻。"
      ],
      "source_text": "moment of the 2008 financial crisis.",
      "chars": 16,
      "cps": 4.71,
      "duration": 3.4,
      "flags": []
    },
    {
      "id": "c21",
      "unit_id": "u18",
      "start": 56.98,
      "end": 59.4,
      "text": "但它远不止如此，",
      "lines": [
        "但它远不止如此，"
      ],
      "source_text": "But it is much more than just that,",
      "chars": 8,
      "cps": 3.31,
      "duration": 2.42,
      "flags": []
    },
    {
      "id": "c22",
      "unit_id": "u19",
      "start": 59.58,
      "end": 63.92,
      "text": "所以我才把它选为2000年代结束的那一天。",
      "lines": [
        "所以我才把它选为2000",
        "年代结束的那一天。"
      ],
      "source_text": "which is why it is my pick for the day the 2000s ended.",
      "chars": 21,
      "cps": 4.84,
      "duration": 4.34,
      "flags": []
    },
    {
      "id": "c23",
      "unit_id": "u20",
      "start": 64.42,
      "end": 67.988,
      "text": "雷曼兄弟的倒闭并没有引发2008年金融危",
      "lines": [
        "雷曼兄弟的倒闭并没有",
        "引发2008年金融危"
      ],
      "source_text": "The fall of Lehman Brothers did not cause the 2008 financial",
      "chars": 20,
      "cps": 5.61,
      "duration": 3.568,
      "flags": []
    },
    {
      "id": "c24",
      "unit_id": "u20",
      "start": 67.988,
      "end": 68.38,
      "text": "机，",
      "lines": [
        "机，"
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
      "id": "c25",
      "unit_id": "u21",
      "start": 68.38,
      "end": 72.32,
      "text": "但它是具有历史意义的重大催化剂。",
      "lines": [
        "但它是具有历史意义的重大催化剂。"
      ],
      "source_text": "but it was a major catalyst of historical proportions.",
      "chars": 16,
      "cps": 4.06,
      "duration": 3.94,
      "flags": []
    },
    {
      "id": "c26",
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
      "id": "c27",
      "unit_id": "u23",
      "start": 76.3,
      "end": 80.62,
      "text": "并由此掀起了一整波新的变革浪潮，",
      "lines": [
        "并由此掀起了一整波新的变革浪潮，"
      ],
      "source_text": "and got the ball rolling for a whole new wave of change",
      "chars": 16,
      "cps": 3.7,
      "duration": 4.32,
      "flags": []
    },
    {
      "id": "c28",
      "unit_id": "u24",
      "start": 80.62,
      "end": 83.54,
      "text": "从根本上改变了流行文化，",
      "lines": [
        "从根本上改变了流行文化，"
      ],
      "source_text": "that would fundamentally change pop culture,",
      "chars": 12,
      "cps": 4.11,
      "duration": 2.92,
      "flags": []
    },
    {
      "id": "c29",
      "unit_id": "u25",
      "start": 83.82,
      "end": 87.62,
      "text": "产生了持续数年的涟漪效应。",
      "lines": [
        "产生了持续数年的涟漪效应。"
      ],
      "source_text": "creating a ripple effect that would be felt for several years.",
      "chars": 13,
      "cps": 3.42,
      "duration": 3.8,
      "flags": []
    },
    {
      "id": "c30",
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
      "id": "c31",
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
      "id": "c32",
      "unit_id": "u28",
      "start": 95.0,
      "end": 99.42,
      "text": "定义2000年代这个十年的一切开始消失，",
      "lines": [
        "定义2000年代这个",
        "十年的一切开始消失，"
      ],
      "source_text": "Everything that defined the 2000s as a decade began to disappear,",
      "chars": 20,
      "cps": 4.52,
      "duration": 4.42,
      "flags": []
    },
    {
      "id": "c33",
      "unit_id": "u29",
      "start": 99.84,
      "end": 101.92,
      "text": "缓缓开启了一个新时代，",
      "lines": [
        "缓缓开启了一个新时代，"
      ],
      "source_text": "slowly ushering in the new era",
      "chars": 11,
      "cps": 5.29,
      "duration": 2.08,
      "flags": []
    },
    {
      "id": "c34",
      "unit_id": "u30",
      "start": 101.92,
      "end": 105.68,
      "text": "这个时代最终定义了2010年代。",
      "lines": [
        "这个时代最终定义了2010年代。"
      ],
      "source_text": "that would eventually define the 2010s.",
      "chars": 16,
      "cps": 4.26,
      "duration": 3.76,
      "flags": []
    },
    {
      "id": "c35",
      "unit_id": "u31",
      "start": 105.82,
      "end": 109.875,
      "text": "我想先拆解一下2008年金融危机究竟是怎么",
      "lines": [
        "我想先拆解一下2008",
        "年金融危机究竟是怎么"
      ],
      "source_text": "I first want to break down how exactly the 2008 crisis even",
      "chars": 21,
      "cps": 5.18,
      "duration": 4.055,
      "flags": []
    },
    {
      "id": "c36",
      "unit_id": "u31",
      "start": 109.875,
      "end": 110.72,
      "text": "发生的，",
      "lines": [
        "发生的，"
      ],
      "source_text": "happened,",
      "chars": 4,
      "cps": 4.73,
      "duration": 0.845,
      "flags": []
    },
    {
      "id": "c37",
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
      "id": "c38",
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
      "id": "c39",
      "unit_id": "u33",
      "start": 116.0,
      "end": 119.28,
      "text": "毕竟，它造成了",
      "lines": [
        "毕竟，它造成了"
      ],
      "source_text": "After all, it created the greatest economic downturn",
      "chars": 7,
      "cps": 2.13,
      "duration": 3.28,
      "flags": []
    },
    {
      "id": "c40",
      "unit_id": "u34",
      "start": 119.28,
      "end": 119.666,
      "text": "自20世纪30年代大萧条以来最严重的",
      "lines": [
        "自20世纪30年代大萧条以来最严重的"
      ],
      "source_text": "since the Great Depression",
      "chars": 18,
      "cps": 46.63,
      "duration": 0.386,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        },
        {
          "code": "cps",
          "message": "阅读速度 46.6 字/秒"
        }
      ]
    },
    {
      "id": "c41",
      "unit_id": "u34",
      "start": 119.666,
      "end": 119.785,
      "text": "经济衰退。",
      "lines": [
        "经济衰退。"
      ],
      "source_text": "in the 1930s.",
      "chars": 5,
      "cps": 42.02,
      "duration": 0.119,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        },
        {
          "code": "cps",
          "message": "阅读速度 42.0 字/秒"
        }
      ]
    },
    {
      "id": "c42",
      "unit_id": "u34",
      "start": 119.785,
      "end": 120.0,
      "text": "但这是怎么发生的？",
      "lines": [
        "但这是怎么发生的？"
      ],
      "source_text": "But how?",
      "chars": 9,
      "cps": 41.86,
      "duration": 0.215,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        },
        {
          "code": "cps",
          "message": "阅读速度 41.9 字/秒"
        }
      ]
    }
  ],
  "unitCount": 34,
  "cueCount": 42,
  "sourceCount": 34
};
