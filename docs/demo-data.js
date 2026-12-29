window.DEMO_DATA = {
  "videoId": "Gm7CT30D7Jw",
  "title": "The Year the 2000s Ended",
  "author": "NationSquid",
  "sourceUrl": "https://www.youtube.com/watch?v=Gm7CT30D7Jw",
  "sourceLabel": "本地视频 · Whisper 词级时间",
  "processedLabel": "前 2 分钟实际运行",
  "duration": 120.02,
  "jobId": "ac39ff3999",
  "processedAt": "2026-12-29T06:27:01-08:00",
  "models": {
    "translate": "deepseek-chat",
    "review": "deepseek-chat",
    "asr": "whisper-1"
  },
  "style": {
    "genre": "文化评论/历史解说",
    "register": "口语化、有节奏、略带论辩感",
    "audience": "对2000年代流行文化、经济史和互联网变迁感兴趣的年轻观众",
    "summary": "视频以“2000年代何时结束”为引子，提出2008年雷曼兄弟破产是时代氛围转折点，并准备解释金融危机如何影响流行文化、科技与媒体。翻译需保留设问与反驳的节奏，准确处理金融术语，同时让长句符合中文口语表达。",
    "rules": [
      "保留原文的设问—否定—再解释的论辩节奏，如“Wrong.”可译为“错了。”，不要合并成平铺直叙的陈述。",
      "英文长从句和插入语按中文习惯拆分或重组，例如将“the day when the Gregorian calendar... entered the year 2010”处理为“公历进入2010年的那一天”，避免“当……的时候”堆叠。",
      "金融与历史术语首次出现时使用规范中文译名，如Lehman Brothers译为“雷曼兄弟”，investment bank译为“投资银行”，watershed moment译为“分水岭时刻”。",
      "比喻性表达如catalyst、domino、ripple effect可保留原文意象，译为“催化剂”“多米诺骨牌”“涟漪效应”，不强行替换成中文俗语。",
      "口语化连接词和评价性词语适度本地化，如“Well”可译为“嗯”或省略，“ridiculous question”译为“荒谬的问题”，保持解说者的调侃语气。",
      "数字、日期和机构名称必须准确，日期按中文习惯写作“2008年9月15日”，避免歧义。"
    ],
    "localization_level": "natural",
    "dnt": [
      "Lehman Brothers",
      "Gregorian calendar",
      "2008 financial crisis",
      "watershed moment",
      "catalyst",
      "domino",
      "ripple effect"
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
    "reason": "视频以解释金融危机如何影响文化变迁为核心，涉及金融术语、时间线和因果关系，需要优先保证概念、术语和事实准确，同时保持解说可理解性；风格变化相对次要，因此选择 educational 权重档案。",
    "policy": "style_aware_v1",
    "total_penalty": 0.0,
    "remaining_penalty": 0.0,
    "penalty_per_100_units": 0.0,
    "by_dimension": {
      "accuracy": 0.0,
      "terminology": 0.0,
      "fluency": 0.0,
      "style": 0.0
    }
  },
  "glossary": [
    {
      "source": "Lehman Brothers",
      "target": "雷曼兄弟",
      "note": "投资银行名称，首次出现用全称，后文可简称雷曼"
    },
    {
      "source": "Gregorian calendar",
      "target": "公历",
      "note": "也可译“格里高利历”，但口语解说用“公历”更自然"
    },
    {
      "source": "2008 financial crisis",
      "target": "2008年金融危机",
      "note": "全文统一"
    },
    {
      "source": "investment bank",
      "target": "投资银行",
      "note": "金融术语"
    },
    {
      "source": "watershed moment",
      "target": "分水岭时刻",
      "note": "保留原文比喻"
    },
    {
      "source": "catalyst",
      "target": "催化剂",
      "note": "保留原文比喻"
    },
    {
      "source": "domino",
      "target": "多米诺骨牌",
      "note": "保留原文比喻"
    },
    {
      "source": "ripple effect",
      "target": "涟漪效应",
      "note": "保留原文比喻"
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
      "source": "economic downturn",
      "target": "经济衰退",
      "note": "金融术语"
    },
    {
      "source": "the 2000s",
      "target": "2000年代",
      "note": "指2000—2009年，全文统一"
    },
    {
      "source": "the 2010s",
      "target": "2010年代",
      "note": "指2010—2019年，全文统一"
    }
  ],
  "issues": [],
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
        "detail": "1 条语速偏快（仍可阅读）"
      },
      {
        "key": "duration",
        "label": "字幕时长",
        "passed": false,
        "detail": "1 条偏短"
      }
    ],
    "warnings": [
      "字幕 8：阅读速度 11.5 字/秒",
      "字幕 25：字幕时长偏短"
    ],
    "stats": {
      "cue_count": 41,
      "unit_count": 32,
      "overlap_count": 0,
      "empty_count": 0,
      "line_width_violations": 0,
      "duration_violations": 1,
      "cps_violations": 1,
      "avg_cps": 4.77,
      "total_chars": 539,
      "total_time": 113.07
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
      "end": 2.36,
      "text": "2000年代是什么时候结束的？",
      "lines": [
        "2000年代是什么时候结束的？"
      ],
      "source_text": "When did the 2000s end?",
      "chars": 15,
      "cps": 6.36,
      "duration": 2.36,
      "flags": []
    },
    {
      "id": "c2",
      "unit_id": "u2",
      "start": 2.6,
      "end": 4.1,
      "text": "嗯，这问题问得挺荒谬。",
      "lines": [
        "嗯，这问题问得挺荒谬。"
      ],
      "source_text": "Well, that's a ridiculous question.",
      "chars": 11,
      "cps": 7.33,
      "duration": 1.5,
      "flags": []
    },
    {
      "id": "c3",
      "unit_id": "u3",
      "start": 4.16,
      "end": 8.18,
      "text": "显然是在2010年1月1日，星期五结束的。",
      "lines": [
        "显然是在2010年1月1日，",
        "星期五结束的。"
      ],
      "source_text": "Obviously ended on Friday, January 1st, 2010.",
      "chars": 21,
      "cps": 5.22,
      "duration": 4.02,
      "flags": []
    },
    {
      "id": "c4",
      "unit_id": "u4",
      "start": 8.96,
      "end": 9.7,
      "text": "错了。",
      "lines": [
        "错了。"
      ],
      "source_text": "Wrong.",
      "chars": 3,
      "cps": 4.05,
      "duration": 0.74,
      "flags": []
    },
    {
      "id": "c5",
      "unit_id": "u5",
      "start": 9.76,
      "end": 11.5,
      "text": "如果你按字面理解这个问题，",
      "lines": [
        "如果你按字面理解这个问题，"
      ],
      "source_text": "Now, if you take that question literally,",
      "chars": 13,
      "cps": 7.47,
      "duration": 1.74,
      "flags": []
    },
    {
      "id": "c6",
      "unit_id": "u6",
      "start": 11.58,
      "end": 12.44,
      "text": "那当然没错。",
      "lines": [
        "那当然没错。"
      ],
      "source_text": "then sure.",
      "chars": 6,
      "cps": 6.98,
      "duration": 0.86,
      "flags": []
    },
    {
      "id": "c7",
      "unit_id": "u7",
      "start": 12.5,
      "end": 14.48,
      "text": "公历——",
      "lines": [
        "公历——"
      ],
      "source_text": "The day when the Gregorian calendar,",
      "chars": 4,
      "cps": 2.02,
      "duration": 1.98,
      "flags": []
    },
    {
      "id": "c8",
      "unit_id": "u8",
      "start": 14.6,
      "end": 16.16,
      "text": "也就是世界上大多数地方使用的历法——",
      "lines": [
        "也就是世界上大多数地方使用的历法——"
      ],
      "source_text": "the calendar most of the world uses,",
      "chars": 18,
      "cps": 11.54,
      "duration": 1.56,
      "flags": [
        {
          "code": "cps",
          "message": "阅读速度 11.5 字/秒"
        }
      ]
    },
    {
      "id": "c9",
      "unit_id": "u9",
      "start": 16.3,
      "end": 18.04,
      "text": "公历进入2010年的那一天，",
      "lines": [
        "公历进入2010年的那一天，"
      ],
      "source_text": "entered the year 2010 is",
      "chars": 14,
      "cps": 8.05,
      "duration": 1.74,
      "flags": []
    },
    {
      "id": "c10",
      "unit_id": "u9",
      "start": 18.1,
      "end": 19.74,
      "text": "就是2000年代结束的时候。",
      "lines": [
        "就是2000年代结束的时候。"
      ],
      "source_text": "when the 2000s ended.",
      "chars": 14,
      "cps": 8.54,
      "duration": 1.64,
      "flags": []
    },
    {
      "id": "c11",
      "unit_id": "u10",
      "start": 19.94,
      "end": 22.3,
      "text": "但今天我要谈的不是这个。",
      "lines": [
        "但今天我要谈的不是这个。"
      ],
      "source_text": "But that's not what I'm talking about today.",
      "chars": 12,
      "cps": 5.08,
      "duration": 2.36,
      "flags": []
    },
    {
      "id": "c12",
      "unit_id": "u11",
      "start": 22.38,
      "end": 25.28,
      "text": "我的问题具体是：什么时候",
      "lines": [
        "我的问题具体是：什么时候"
      ],
      "source_text": "My question specifically is, when did the",
      "chars": 12,
      "cps": 4.14,
      "duration": 2.9,
      "flags": []
    },
    {
      "id": "c13",
      "unit_id": "u12",
      "start": 25.87,
      "end": 28.96,
      "text": "人们不再觉得那还是2000年代？",
      "lines": [
        "人们不再觉得那还是2000年代？"
      ],
      "source_text": "stop feeling like the 2000s?",
      "chars": 16,
      "cps": 5.18,
      "duration": 3.09,
      "flags": []
    },
    {
      "id": "c14",
      "unit_id": "u13",
      "start": 29.02,
      "end": 33.24,
      "text": "嗯，就一个年代的整体态度和氛围而言，",
      "lines": [
        "嗯，就一个年代的整体态度和氛围而言，"
      ],
      "source_text": "Well, in terms of attitude and overall vibe of a given decade,",
      "chars": 18,
      "cps": 4.27,
      "duration": 4.22,
      "flags": []
    },
    {
      "id": "c15",
      "unit_id": "u14",
      "start": 33.54,
      "end": 36.94,
      "text": "2000年代结束于2008年，",
      "lines": [
        "2000年代结束于2008年，"
      ],
      "source_text": "the 2000s ended in 2008,",
      "chars": 15,
      "cps": 4.41,
      "duration": 3.4,
      "flags": []
    },
    {
      "id": "c16",
      "unit_id": "u15",
      "start": 37.14,
      "end": 39.82,
      "text": "2008年9月15日。",
      "lines": [
        "2008年9月15日。"
      ],
      "source_text": "on September 15th, 2008.",
      "chars": 11,
      "cps": 4.1,
      "duration": 2.68,
      "flags": []
    },
    {
      "id": "c17",
      "unit_id": "u16",
      "start": 40.18,
      "end": 42.62,
      "text": "雷曼兄弟破产的那一天。",
      "lines": [
        "雷曼兄弟破产的那一天。"
      ],
      "source_text": "The day Lehman Brothers went bankrupt.",
      "chars": 11,
      "cps": 4.51,
      "duration": 2.44,
      "flags": []
    },
    {
      "id": "c18",
      "unit_id": "u17",
      "start": 42.88,
      "end": 46.98,
      "text": "它是美国最大的投资银行之一，",
      "lines": [
        "它是美国最大的投资银行之一，"
      ],
      "source_text": "It was one of the largest investment banks in the United States",
      "chars": 14,
      "cps": 3.41,
      "duration": 4.1,
      "flags": []
    },
    {
      "id": "c19",
      "unit_id": "u17",
      "start": 47.04,
      "end": 49.5,
      "text": "经营了150多年，",
      "lines": [
        "经营了150多年，"
      ],
      "source_text": "and operated for over 150 years,",
      "chars": 9,
      "cps": 3.66,
      "duration": 2.46,
      "flags": []
    },
    {
      "id": "c20",
      "unit_id": "u18",
      "start": 49.76,
      "end": 51.04,
      "text": "而如今，它不复存在了。",
      "lines": [
        "而如今，它不复存在了。"
      ],
      "source_text": "and now it was gone.",
      "chars": 11,
      "cps": 8.59,
      "duration": 1.28,
      "flags": []
    },
    {
      "id": "c21",
      "unit_id": "u19",
      "start": 51.34,
      "end": 57.2,
      "text": "这被视为2008年金融危机的分水岭时刻，",
      "lines": [
        "这被视为2008年",
        "金融危机的分水岭时刻，"
      ],
      "source_text": "This has been regarded as the watershed moment of the 2008 financial crisis,",
      "chars": 20,
      "cps": 3.41,
      "duration": 5.86,
      "flags": []
    },
    {
      "id": "c22",
      "unit_id": "u20",
      "start": 57.32,
      "end": 59.5,
      "text": "但它的意义远不止于此，",
      "lines": [
        "但它的意义远不止于此，"
      ],
      "source_text": "but it is much more than just that,",
      "chars": 11,
      "cps": 5.05,
      "duration": 2.18,
      "flags": []
    },
    {
      "id": "c23",
      "unit_id": "u21",
      "start": 59.6,
      "end": 64.12,
      "text": "所以我才把它选为2000年代终结的那一天。",
      "lines": [
        "所以我才把它选为2000",
        "年代终结的那一天。"
      ],
      "source_text": "which is why it is my pick for the day the 2000s ended.",
      "chars": 21,
      "cps": 4.65,
      "duration": 4.52,
      "flags": []
    },
    {
      "id": "c24",
      "unit_id": "u22",
      "start": 64.48,
      "end": 67.88,
      "text": "雷曼兄弟的倒闭并不是2008年金融危机的",
      "lines": [
        "雷曼兄弟的倒闭并不是",
        "2008年金融危机的"
      ],
      "source_text": "The fall of Lehman Brothers did not cause the 2008 financial",
      "chars": 20,
      "cps": 5.88,
      "duration": 3.4,
      "flags": []
    },
    {
      "id": "c25",
      "unit_id": "u22",
      "start": 67.94,
      "end": 68.6,
      "text": "起因，",
      "lines": [
        "起因，"
      ],
      "source_text": "crisis,",
      "chars": 3,
      "cps": 4.55,
      "duration": 0.66,
      "flags": [
        {
          "code": "duration",
          "message": "字幕时长偏短"
        }
      ]
    },
    {
      "id": "c26",
      "unit_id": "u23",
      "start": 68.66,
      "end": 72.5,
      "text": "但它是一个具有历史意义的重大催化剂。",
      "lines": [
        "但它是一个具有历史意义的重大催化剂。"
      ],
      "source_text": "but it was a major catalyst of historical proportions.",
      "chars": 18,
      "cps": 4.69,
      "duration": 3.84,
      "flags": []
    },
    {
      "id": "c27",
      "unit_id": "u24",
      "start": 72.82,
      "end": 76.8,
      "text": "它是被推倒的最大一块多米诺骨牌，",
      "lines": [
        "它是被推倒的最大一块多米诺骨牌，"
      ],
      "source_text": "It was the biggest domino that was knocked over and got the",
      "chars": 16,
      "cps": 4.02,
      "duration": 3.98,
      "flags": []
    },
    {
      "id": "c28",
      "unit_id": "u24",
      "start": 76.86,
      "end": 80.16,
      "text": "由此引发了一整波新的变革，",
      "lines": [
        "由此引发了一整波新的变革，"
      ],
      "source_text": "ball rolling for a whole new wave of change that",
      "chars": 13,
      "cps": 3.94,
      "duration": 3.3,
      "flags": []
    },
    {
      "id": "c29",
      "unit_id": "u24",
      "start": 80.22,
      "end": 83.72,
      "text": "将从根本上改变流行文化，",
      "lines": [
        "将从根本上改变流行文化，"
      ],
      "source_text": "would fundamentally change pop culture,",
      "chars": 12,
      "cps": 3.43,
      "duration": 3.5,
      "flags": []
    },
    {
      "id": "c30",
      "unit_id": "u25",
      "start": 83.82,
      "end": 87.86,
      "text": "产生涟漪效应，影响持续了好几年。",
      "lines": [
        "产生涟漪效应，影响持续了好几年。"
      ],
      "source_text": "creating a ripple effect that would be felt for several years.",
      "chars": 16,
      "cps": 3.96,
      "duration": 4.04,
      "flags": []
    },
    {
      "id": "c31",
      "unit_id": "u26",
      "start": 88.08,
      "end": 91.02,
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
      "id": "c32",
      "unit_id": "u27",
      "start": 91.34,
      "end": 94.86,
      "text": "互联网、社交媒体，甚至音乐。",
      "lines": [
        "互联网、社交媒体，甚至音乐。"
      ],
      "source_text": "the internet, social media, and even music.",
      "chars": 14,
      "cps": 3.98,
      "duration": 3.52,
      "flags": []
    },
    {
      "id": "c33",
      "unit_id": "u28",
      "start": 95.06,
      "end": 97.82,
      "text": "所有定义2000年代这个十年的东西，",
      "lines": [
        "所有定义2000年代这个十年的东西，"
      ],
      "source_text": "Everything that defined the 2000s as a decade began",
      "chars": 18,
      "cps": 6.52,
      "duration": 2.76,
      "flags": []
    },
    {
      "id": "c34",
      "unit_id": "u28",
      "start": 97.88,
      "end": 99.46,
      "text": "都开始消失，",
      "lines": [
        "都开始消失，"
      ],
      "source_text": "to disappear,",
      "chars": 6,
      "cps": 3.8,
      "duration": 1.58,
      "flags": []
    },
    {
      "id": "c35",
      "unit_id": "u29",
      "start": 99.74,
      "end": 105.76,
      "text": "慢慢迎来一个最终定义2010年代的新时代。",
      "lines": [
        "慢慢迎来一个最终定义",
        "2010年代的新时代。"
      ],
      "source_text": "slowly ushering in the new era that would eventually define the 2010s.",
      "chars": 21,
      "cps": 3.49,
      "duration": 6.02,
      "flags": []
    },
    {
      "id": "c36",
      "unit_id": "u30",
      "start": 105.82,
      "end": 109.68,
      "text": "我首先想拆解一下2008年危机究竟是怎么",
      "lines": [
        "我首先想拆解一下",
        "2008年危机究竟是怎么"
      ],
      "source_text": "I first want to break down how exactly the 2008 crisis even",
      "chars": 20,
      "cps": 5.18,
      "duration": 3.86,
      "flags": []
    },
    {
      "id": "c37",
      "unit_id": "u30",
      "start": 109.74,
      "end": 111.0,
      "text": "发生的，",
      "lines": [
        "发生的，"
      ],
      "source_text": "happened,",
      "chars": 4,
      "cps": 3.17,
      "duration": 1.26,
      "flags": []
    },
    {
      "id": "c38",
      "unit_id": "u31",
      "start": 111.06,
      "end": 115.04,
      "text": "因为这能解释它为何对当时文化的塑造如此",
      "lines": [
        "因为这能解释它为何",
        "对当时文化的塑造如此"
      ],
      "source_text": "as it explains why it was so relevant in influencing the culture of",
      "chars": 19,
      "cps": 4.77,
      "duration": 3.98,
      "flags": []
    },
    {
      "id": "c39",
      "unit_id": "u31",
      "start": 115.1,
      "end": 115.98,
      "text": "关键。",
      "lines": [
        "关键。"
      ],
      "source_text": "the time.",
      "chars": 3,
      "cps": 3.41,
      "duration": 0.88,
      "flags": []
    },
    {
      "id": "c40",
      "unit_id": "u32",
      "start": 116.04,
      "end": 116.84,
      "text": "毕竟，",
      "lines": [
        "毕竟，"
      ],
      "source_text": "After all,",
      "chars": 3,
      "cps": 3.75,
      "duration": 0.8,
      "flags": []
    },
    {
      "id": "c41",
      "unit_id": "u32",
      "start": 116.9,
      "end": 120.02,
      "text": "它造成了自大萧条以来最严重的经济衰退",
      "lines": [
        "它造成了自大萧条以来最严重的经济衰退"
      ],
      "source_text": "it created the greatest economic downturn since the great",
      "chars": 18,
      "cps": 5.77,
      "duration": 3.12,
      "flags": []
    }
  ],
  "unitCount": 32,
  "cueCount": 41,
  "sourceCount": 32,
  "timingMode": "word_timed"
};
