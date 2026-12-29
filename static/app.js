/* Roast Studio front end — dependency-free vanilla JS */
(() => {
  'use strict';

  const STAGES = [
    { key: 'ingest', label: '解析视频 · 获取原字幕', hint: '原字幕轨 → 画面字幕 OCR → ASR' },
    { key: 'understand', label: '理解内容 · 生成风格档案', hint: '生成风格档案、术语与场景上下文' },
    { key: 'translate', label: 'AI 翻译', hint: '按场景分块翻译，保留时间锚点' },
    { key: 'review', label: '诊断与修复', hint: 'MQM 诊断，定向修复，只读验收' },
    { key: 'timing', label: '对轴与断行', hint: '锁定时间、断行与阅读速度' },
    { key: 'qa', label: '质量检查', hint: '检查重叠、行宽、空字幕' },
    { key: 'export', label: '生成导出文件', hint: '写出 SRT / VTT / ASS' },
  ];

  const MODEL_VENDORS = {
    openai: {
      label: 'OpenAI',
      base_url: 'https://api.openai.com/v1',
      models: ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1', 'o4-mini'],
    },
    deepseek: {
      label: 'DeepSeek',
      base_url: 'https://api.deepseek.com/v1',
      models: ['deepseek-chat', 'deepseek-reasoner'],
    },
    qwen: {
      label: '通义千问',
      base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      models: ['qwen-plus', 'qwen-max', 'qwen-turbo'],
    },
    zhipu: {
      label: '智谱 GLM',
      base_url: 'https://open.bigmodel.cn/api/paas/v4',
      models: ['glm-4-flash', 'glm-4-plus', 'glm-4-air'],
    },
    moonshot: {
      label: 'Moonshot',
      base_url: 'https://api.moonshot.cn/v1',
      models: ['moonshot-v1-8k', 'moonshot-v1-32k', 'moonshot-v1-128k'],
    },
    siliconflow: {
      label: '硅基流动',
      base_url: 'https://api.siliconflow.cn/v1',
      models: ['deepseek-ai/DeepSeek-V3', 'deepseek-ai/DeepSeek-R1', 'Qwen/Qwen2.5-72B-Instruct'],
    },
    gemini: {
      label: 'Google Gemini',
      base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/',
      models: ['gemini-2.0-flash', 'gemini-1.5-pro', 'gemini-1.5-flash'],
    },
    custom: { label: '自定义', base_url: '', models: [] },
  };

  const DEFAULT_SUBTITLE_STYLE = {
    font_family: 'Microsoft YaHei',
    font_size: 5.2,
    color: '#ffffff',
    bold: true,
    outline: 0.24,
    alignment: 'center',
    margin_v: 5.5,
    margin_h: 6.0,
    fade_enabled: true,
    fade_ms: 200,
  };
  const SUBTITLE_FONTS = {
    'Microsoft YaHei': '微软雅黑',
    SimHei: '黑体',
    SimSun: '宋体',
    KaiTi: '楷体',
  };

  const state = {
    settings: null,
    job: null,
    pollTimer: null,
    starting: false,
    activeTab: 'script',
    sourceMode: 'url',
    localFile: null,
    uploadProgress: 0,
    player: { playing: false, t: 0, raf: 0, videoRaf: 0, lastTs: 0, duration: 0, video: null },
    subtitleStyle: { ...DEFAULT_SUBTITLE_STYLE },
    styleSaving: false,
    render: { timer: null, jobId: null },
    qaConfirm: null,
  };

  const $ = (id) => document.getElementById(id);
  const main = $('mainContent');
  const stageList = $('stageList');
  const stageCount = $('stageCount');
  const jobForm = $('jobForm');
  const urlInput = $('urlInput');
  const styleSelect = $('styleSelect');
  const startBtn = $('startBtn');
  const startBtnText = $('startBtnText');
  const demoBtn = $('demoBtn');
  const clearUrlBtn = $('clearUrlBtn');
  const themeToggleBtn = $('themeToggleBtn');
  const quickModeInput = $('quickModeInput');
  const firstTwoMinutesInput = $('firstTwoMinutesInput');
  const sourceUrlTab = $('sourceUrlTab');
  const sourceLocalTab = $('sourceLocalTab');
  const urlSourcePanel = $('urlSourcePanel');
  const localSourcePanel = $('localSourcePanel');
  const localFileInput = $('localFileInput');
  const localDropzone = $('localDropzone');
  const localFileTitle = $('localFileTitle');
  const localFileMeta = $('localFileMeta');
  const clearLocalFileBtn = $('clearLocalFileBtn');
  const uploadProgress = $('uploadProgress');
  const uploadProgressBar = $('uploadProgressBar');
  const uploadStatus = $('uploadStatus');
  const settingsModal = $('settingsModal');
  const apiPill = $('apiPill');
  const apiDot = $('apiDot');
  const apiStatusText = $('apiStatusText');
  const apiCardDot = $('apiCardDot');
  const apiCardText = $('apiCardText');
  const apiCardHint = $('apiCardHint');
  const apiCardBtn = $('apiCardBtn');
  const settingsStatus = $('settingsStatus');
  const saveSettingsBtn = $('saveSettingsBtn');
  const captureModal = $('captureModal');
  const captureModalTitle = $('captureModalTitle');
  const captureModalText = $('captureModalText');
  const captureModalStatus = $('captureModalStatus');
  const captureStepBrowser = $('captureStepBrowser');
  const captureBrowserRow = $('captureBrowserRow');
  const captureBrowserBtn = $('captureBrowserBtn');
  const captureBrowserBtnText = $('captureBrowserBtnText');
  const captureBrowserNote = $('captureBrowserNote');
  const renderModal = $('renderModal');
  const renderTitle = $('renderTitle');
  const renderText = $('renderText');
  const renderProgressBar = $('renderProgressBar');
  const renderStatus = $('renderStatus');
  const renderPercent = $('renderPercent');
  const renderDownloadBtn = $('renderDownloadBtn');
  const renderCloseBtn = $('renderCloseBtn');
  const qaConfirmModal = $('qaConfirmModal');
  const qaConfirmTitle = $('qaConfirmTitle');
  const qaConfirmText = $('qaConfirmText');
  const qaConfirmCancelBtn = $('qaConfirmCancelBtn');
  const qaConfirmProceedBtn = $('qaConfirmProceedBtn');

  // ------------------------------------------------------------------
  // Helpers
  // ------------------------------------------------------------------

  function icon(name, extra = '') {
    return `<svg class="${extra}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function fmtTime(seconds, decimals = 0) {
    const factor = 10 ** decimals;
    const scaled = Math.round(Math.max(0, Number(seconds) || 0) * factor);
    const whole = Math.floor(scaled / factor);
    const mins = Math.floor(whole / 60);
    const secs = whole % 60;
    let result = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (decimals > 0) {
      result += `.${String(scaled - whole * factor).padStart(decimals, '0')}`;
    }
    return result;
  }

  function pad2(value) {
    return String(value).padStart(2, '0');
  }

  function clientSubtitleStyle(raw) {
    const source = raw && typeof raw === 'object' ? raw : {};
    const clampNumber = (value, fallback, low, high) => {
      const number = Number(value);
      if (!Number.isFinite(number)) return fallback;
      return Math.min(high, Math.max(low, number));
    };
    return {
      font_family: SUBTITLE_FONTS[source.font_family] ? source.font_family : DEFAULT_SUBTITLE_STYLE.font_family,
      font_size: clampNumber(source.font_size, DEFAULT_SUBTITLE_STYLE.font_size, 3, 10),
      color: /^#[0-9a-fA-F]{6}$/.test(String(source.color || '')) ? String(source.color).toLowerCase() : '#ffffff',
      bold: source.bold === undefined ? true : Boolean(source.bold),
      outline: clampNumber(source.outline, DEFAULT_SUBTITLE_STYLE.outline, 0, 1),
      alignment: ['left', 'center', 'right'].includes(source.alignment) ? source.alignment : 'center',
      margin_v: clampNumber(source.margin_v, DEFAULT_SUBTITLE_STYLE.margin_v, 1, 50),
      margin_h: clampNumber(source.margin_h, DEFAULT_SUBTITLE_STYLE.margin_h, 3, 15),
      fade_enabled: source.fade_enabled === undefined ? false : Boolean(source.fade_enabled),
      fade_ms: clampNumber(source.fade_ms, DEFAULT_SUBTITLE_STYLE.fade_ms, 0, 1000),
    };
  }

  function iconButton(kind) {
    return icon(kind === 'info' ? 'info' : kind === 'success' ? 'check' : kind === 'error' ? 'alert' : 'sparkles');
  }

  function toast(message, type = 'info') {
    const stack = $('toastStack');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.innerHTML = `${iconButton(type)}<span>${esc(message)}</span>`;
    stack.appendChild(el);
    window.setTimeout(() => {
      el.classList.add('out');
      window.setTimeout(() => el.remove(), 240);
    }, 4300);
  }

  function applyTheme(theme) {
    const mode = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = mode;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', mode === 'light' ? '#f4ecdf' : '#0c0a09');
    if (themeToggleBtn) {
      const nextLabel = mode === 'light' ? '切换到夜间模式' : '切换到日间模式';
      themeToggleBtn.innerHTML = icon(mode === 'light' ? 'moon' : 'sun');
      themeToggleBtn.title = nextLabel;
      themeToggleBtn.setAttribute('aria-label', nextLabel);
    }
    try { window.localStorage.setItem('subtitleTheme', mode); } catch (error) { /* ignore */ }
  }

  async function api(path, options = {}) {
    const request = { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } };
    if (request.body && typeof request.body !== 'string') {
      request.headers['Content-Type'] = 'application/json';
      request.body = JSON.stringify(request.body);
    }
    let response;
    try {
      response = await fetch(path, request);
    } catch (error) {
      throw new Error('本地服务没有响应，请确认服务仍在运行');
    }
    const raw = await response.text();
    let data = null;
    if (raw) {
      try { data = JSON.parse(raw); } catch (error) { data = null; }
    }
    if (!response.ok) {
      let detail = data && (data.detail || data.message);
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || JSON.stringify(item)).join('；');
      throw new Error(detail || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  // ------------------------------------------------------------------
  // Sidebar + API status
  // ------------------------------------------------------------------

  function renderStages(job) {
    const stages = job && Array.isArray(job.stages) && job.stages.length
      ? job.stages
      : STAGES.map((stage) => ({ ...stage, status: 'pending', detail: '', short: '' }));
    const done = stages.filter((stage) => stage.status === 'done').length;
    stageCount.textContent = `${done} / ${stages.length}`;
    stageList.innerHTML = stages.map((stage, index) => {
      const status = stage.status || 'pending';
      const label = stage.label || STAGES[index]?.label || '阶段';
      const hint = STAGES[index]?.hint || '';
      const detail = status === 'pending'
        ? hint
        : (stage.detail || (status === 'done' ? '已完成' : status === 'error' ? '执行失败' : '正在处理…'));
      const marker = status === 'done' ? icon('check')
        : status === 'error' ? icon('x')
          : `<span>${index + 1}</span>`;
      return `<li class="stage-item ${status}">
        <span class="stage-marker">${marker}</span>
        <div class="stage-body">
          <div class="stage-name">${esc(label)}</div>
          <div class="stage-detail" title="${esc(detail)}">${esc(detail)}</div>
        </div>
      </li>`;
    }).join('');
  }

  function renderApiStatus() {
    const settings = state.settings || {};
    const configured = Boolean(settings.configured);
    const dotClass = configured ? 'status-dot ok' : 'status-dot warn';
    apiDot.className = dotClass;
    apiCardDot.className = dotClass;
    apiPill.classList.toggle('configured', configured);
    apiStatusText.textContent = configured ? `API 已就绪 · ${settings.model}` : '模型 API 未配置';
    apiCardText.textContent = configured ? '模型 API 已就绪' : '模型 API 未配置';
    apiCardHint.textContent = configured
      ? `${settings.model} · 可处理链接和本地视频`
      : '配置 Key 后处理链接和本地视频；演示模式随时可用';
    apiCardBtn.innerHTML = `${configured ? '修改模型配置' : '配置 API'} <span>→</span>`;
  }

  // ------------------------------------------------------------------
  // Empty hero
  // ------------------------------------------------------------------

  function renderEmpty() {
    main.innerHTML = `
      <section class="hero">
        <div class="hero-grid">
          <div class="hero-copy">
            <div class="eyebrow hero-kicker"><span class="line"></span> AI SUBTITLE WORKBENCH <span class="line"></span></div>
            <h1 class="hero-title">把外文视频，<br><span class="nowrap">汉化成<span class="accent">中文字幕</span>。</span></h1>
            <p class="hero-en">From any link to subtitles that land.</p>
            <p class="hero-desc">粘贴一个链接，或拖入本地视频，剩下的交给流水线：读取原字幕或语音识别、理解视频风格、翻译、MQM 诊断与受约束修复、对轴断行，最后导出可直接上传的 SRT / VTT / ASS。</p>
            <div class="hero-actions">
              <button class="btn btn-primary" type="button" data-action="demo">
                ${icon('play')}<span>看一遍全流程演示</span><span class="btn-spark">约 3 秒</span>
              </button>
              <button class="btn btn-ghost" type="button" data-action="open-settings">
                ${icon('settings')}<span>配置真实 API</span>
              </button>
            </div>
            <div class="hero-meta">
              <span class="hero-meta-item">${icon('target')} 7 步自动流水线</span>
              <span class="hero-meta-item">${icon('book')} 风格档案 + 术语表</span>
              <span class="hero-meta-item">${icon('download')} SRT / VTT / ASS</span>
            </div>
          </div>
          <div class="hero-art" aria-hidden="true">
            <div class="art-glow"></div>
            <div class="art-card art-card-1">
              <div class="art-card-head"><span>SOURCE · EN</span><span>00:05</span></div>
              <div class="art-text-en">It's not about the tools. It's about turning a complicated idea into a story people can follow.</div>
            </div>
            <div class="art-card art-card-3">
              <div class="art-card-head"><span>STYLE PROFILE</span><span>AI</span></div>
              <div class="art-pills"><span>科技解说</span><span>口语化</span><span>保留 AI</span></div>
              <div class="art-check">${icon('check')} 第二个模型逐句审校</div>
              <div class="art-check">${icon('check')} 时间轴锚定真实语音</div>
            </div>
            <div class="art-card art-card-2">
              <div class="art-card-head"><span>FINAL · 中文</span><span>00:05 → 00:09</span></div>
              <div class="art-text-zh">关键不在工具，而在于把复杂的想法，讲成一个让人跟得上的故事。</div>
            </div>
          </div>
        </div>
        <div class="hero-foot">
          <div class="hero-foot-steps">
            <span><i>01</i> 获取原字幕</span>
            <span><i>02</i> 理解风格</span>
            <span><i>03</i> AI 翻译</span>
            <span><i>04</i> 诊断与修复</span>
            <span><i>05</i> 对轴断行</span>
            <span><i>06</i> 一键导出</span>
          </div>
          <span class="stamp">LOCAL-FIRST · BYOK</span>
        </div>
      </section>`;
  }

  // ------------------------------------------------------------------
  // Job views
  // ------------------------------------------------------------------

  function stopPolling() {
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function schedulePoll() {
    stopPolling();
    const id = state.job && state.job.id;
    if (!id) return;
    state.pollTimer = window.setTimeout(async () => {
      if (!state.job || state.job.id !== id) return;
      try {
        const job = await api(`/api/jobs/${encodeURIComponent(id)}`);
        if (state.job && state.job.id === job.id) attachJob(job);
      } catch (error) {
        toast(error.message, 'error');
        schedulePoll();
      }
    }, 620);
  }

  function attachJob(job) {
    state.job = job;
    cancelPlayback();
    renderStages(job);
    if (job.status === 'done' && job.result) {
      stopPolling();
      renderResult(job);
      setupPlayer(0);
    } else if (job.status === 'error') {
      stopPolling();
      renderError(job);
    } else {
      renderRunning(job);
      schedulePoll();
    }
  }

  function applyRefreshedJob(job, resumeTime = 0, keepTab = false) {
    const tab = state.activeTab;
    cancelPlayback();
    state.job = job;
    if (!keepTab) state.activeTab = 'script';
    renderStages(job);
    renderResult(job);
    setupPlayer(resumeTime || 0);
  }

  function renderRunning(job) {
    const stages = job.stages || [];
    const done = stages.filter((stage) => stage.status === 'done').length;
    const running = stages.find((stage) => stage.status === 'running');
    const percent = Math.min(99, Math.round(((done + (running ? 0.45 : 0)) / Math.max(1, stages.length)) * 100));
    const isLocal = Boolean(job.input && job.input.type === 'local');
    const sourceHint = isLocal ? (job.input.filename || job.url || '') : (job.url || '');
    const logs = (job.logs || []).map((entry) => `
      <div class="term-line ${esc(entry.level || 'info')}">
        <span class="term-time">${esc(entry.time || '--:--:--')}</span>
        <span class="term-msg">${esc(entry.message || '')}</span>
      </div>`).join('') || '<div class="term-line"><span class="term-time">--:--:--</span><span class="term-msg">等待第一行日志…</span></div>';
    main.innerHTML = `
      <section class="card run-card">
        <div class="run-top">
          <div class="eyebrow"><span class="eyebrow-num">●</span> ${job.demo ? 'DEMO MODE' : (isLocal ? 'LOCAL VIDEO' : 'PROCESSING')}</div>
          <div class="job-title-row">
            <span class="status-pill">${icon('refresh')} ${job.status === 'queued' ? '排队中' : '正在处理'}</span>
            ${job.demo ? '<span class="demo-badge">演示样片 · 模拟 AI</span>' : ''}
          </div>
        </div>
        <div>
          <h1 class="run-title">${job.demo ? '正在处理这份演示样片' : (isLocal ? '正在处理你的本地视频' : '正在处理你的视频')}</h1>
          <p class="run-sub">${esc(sourceHint)}</p>
        </div>
        <div class="run-progress-wrap">
          <div class="run-progress"><div class="run-progress-bar" style="width: ${percent}%"></div></div>
          <div class="run-progress-meta"><span>STAGE ${Math.min(done + 1, stages.length || 1)} / ${stages.length || 0}</span><strong>${percent}%</strong></div>
        </div>
        <div class="run-current">
          <span class="spinner"></span>
          <div>
            <div class="run-current-name">${esc(running ? running.label : '准备开始')}</div>
            <div class="run-current-detail">${esc(running?.detail || (job.status === 'queued' ? '任务已创建，马上开始。' : '正在切换到下一阶段…'))}</div>
          </div>
        </div>
        <div class="run-body">
          <div>
            <div class="section-label">实时日志</div>
            <div class="terminal" id="runLog">${logs}</div>
          </div>
          <div class="run-aside">
            <div class="eq" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>
            <div class="run-facts">
              <span class="chip">${icon('target')} ${stages.length} 个阶段</span>
              <span class="chip">${icon('clock')} ${job.demo ? '约 3 秒' : '本机继续执行'}</span>
              <span class="chip">${icon('sparkles')} 自动对轴</span>
            </div>
            <div class="run-tip"><strong>流程自动推进。</strong>${job.demo ? ' 演示模式使用内置样片和模拟 AI，不消耗 API。' : ' 可以切到别的窗口，任务会在本地继续，完成后回到这里查看。'}</div>
          </div>
        </div>
      </section>`;
    const log = $('runLog');
    if (log) log.scrollTop = log.scrollHeight;
  }

  function renderError(job) {
    const message = job.error || '处理过程中遇到了一些问题。';
    const isLocal = Boolean(job.input && job.input.type === 'local');
    const hint = isLocal
      ? '本地视频会优先读取内嵌文本字幕；没有可用字幕时，先用 OCR 识别画面字幕，再退回本地 Whisper 识别语音，之后调用模型 API 翻译、校对。可以到设置里检查模型配置后重新选择文件。'
      : '真实链接需要配置兼容 OpenAI 的翻译模型；如果视频没有原字幕，还会调用音频转写。遇到 YouTube 登录校验时，在设置里重新点“读取当前 Chrome 登录”或导入 cookies.txt。也可以先跑演示，看完整流程和导出效果。';
    main.innerHTML = `
      <section class="error-panel">
        <div class="error-icon">${icon('alert')}</div>
        <div class="eyebrow">TASK INTERRUPTED</div>
        <h1 class="error-title">遇到了一些问题。</h1>
        <p class="error-desc">${esc(message)}</p>
        <p class="error-hint">${hint}</p>
        <div class="error-actions">
          <button class="btn btn-primary btn-small" type="button" data-action="open-settings">${icon('settings')}<span>打开设置</span></button>
          <button class="btn btn-ghost btn-small" type="button" data-action="demo">${icon('refresh')}<span>重跑演示</span></button>
        </div>
        <div class="error-id">TASK ${esc(job.id || '')} · ${esc(job.finished_at || '')}</div>
      </section>`;
  }

  // ------------------------------------------------------------------
  // Result
  // ------------------------------------------------------------------

  function styleCard(style) {
    const rules = Array.isArray(style.rules) ? style.rules : [];
    const dnt = Array.isArray(style.dnt) ? style.dnt : [];
    return `<aside class="side-card">
      <div class="side-title">${icon('sparkles')}<span>AI 风格档案</span><span class="side-badge">${esc(style.preset_label || '自动')}</span></div>
      <div class="style-field"><div class="style-key">GENRE</div><div class="style-val">${esc(style.genre || '—')}</div></div>
      <div class="style-field"><div class="style-key">REGISTER</div><div class="style-val">${esc(style.register || '—')}</div></div>
      <div class="style-field"><div class="style-key">AUDIENCE</div><div class="style-val">${esc(style.audience || '—')}</div></div>
      ${style.summary ? `<div class="style-field"><div class="style-key">SUMMARY</div><div class="style-val">${esc(style.summary)}</div></div>` : ''}
      ${rules.length ? `<div class="style-field"><div class="style-key">RULES</div><ul class="rule-list">${rules.map((rule) => `<li>${esc(rule)}</li>`).join('')}</ul></div>` : ''}
      ${dnt.length ? `<div class="style-tags">${dnt.map((term) => `<span class="chip">${esc(term)}</span>`).join('')}</div>` : ''}
    </aside>`;
  }

  function glossaryCard(glossary) {
    const items = Array.isArray(glossary) ? glossary : [];
    return `<details class="side-card fold-card">
      <summary class="fold-summary">
        <span class="side-title">${icon('book')}<span>术语与实体</span><span class="side-badge">${items.length} TERMS</span></span>
        <span class="fold-chevron">${icon('chevron')}</span>
      </summary>
      <div class="fold-body">
        ${items.length ? items.map((item) => `
          <div class="glossary-item">
            <div class="glossary-src">${esc(item.source || '')}</div>
            <div class="glossary-target">${esc(item.target || '')}</div>
            ${item.note ? `<div class="glossary-note">${esc(item.note)}</div>` : ''}
          </div>`).join('') : '<div class="empty-note">这次内容没有提取出固定术语。</div>'}
      </div>
    </details>`;
  }

  function cueIssues(result) {
    const cues = result?.cues || [];
    const issues = [];
    cues.forEach((cue, index) => {
      const flags = Array.isArray(cue.flags) ? cue.flags : [];
      flags.forEach((flag) => {
        issues.push({
          index,
          code: flag.code || 'issue',
          message: flag.message || '需要留意',
        });
      });
      if (!String(cue.text || '').trim()) {
        issues.push({ index, code: 'empty', message: '空字幕' });
      }
    });
    return issues;
  }

  function findCueIndexForCheck(result, key) {
    const cues = result?.cues || [];
    if (key === 'timeline') {
      for (let i = 1; i < cues.length; i += 1) {
        if (Number(cues[i].start) < Number(cues[i - 1].end) - 0.002) return i;
      }
      return -1;
    }
    if (key === 'empty') {
      return cues.findIndex((cue) => !String(cue.text || '').trim());
    }
    const codeMap = { line_width: 'line_width', reading: 'cps', duration: 'duration' };
    const code = codeMap[key];
    if (!code) return -1;
    return cues.findIndex((cue) => (cue.flags || []).some((flag) => flag.code === code));
  }

  function firstQaIssueIndex(result, warningOnly = false) {
    const allowed = warningOnly ? new Set(['cps', 'duration']) : null;
    for (let index = 0; index < (result?.cues || []).length; index += 1) {
      const cue = result.cues[index];
      if (!String(cue.text || '').trim()) return index;
      if (index > 0 && Number(cue.start) < Number(result.cues[index - 1].end) - 0.002) return index;
      if ((cue.flags || []).some((flag) => !allowed || allowed.has(flag.code))) return index;
    }
    return -1;
  }

  function jumpToCue(cueIndex) {
    const result = state.job?.result;
    const cue = (result?.cues || [])[cueIndex];
    if (!cue) return;
    if (state.activeTab !== 'cues') {
      state.activeTab = 'cues';
      updateTabView();
    }
    requestAnimationFrame(() => {
      const row = Array.from(document.querySelectorAll('.cue-row'))
        .find((item) => item.dataset.cueIndex === String(cueIndex));
      if (!row) return;
      row.scrollIntoView({ behavior: 'smooth', block: 'center' });
      row.classList.add('qa-highlight');
      window.setTimeout(() => row.classList.remove('qa-highlight'), 2200);
    });
    if (state.player.video) {
      try { state.player.video.pause(); } catch (error) { /* detached */ }
    }
    state.player.playing = false;
    state.player.t = clamp(Number(cue.start) || 0, 0, state.player.duration || 0);
    if (state.player.video) {
      try { state.player.video.currentTime = state.player.t; } catch (error) { /* metadata not ready */ }
    }
    updatePlayerUI();
  }

  function canExtendShortCues(result) {
    const cues = result?.cues || [];
    const layout = result?.qa?.layout || result?.layout || {};
    const minDuration = Number(layout.min_duration ?? 0.7);
    const gap = Number(layout.gap ?? 0.06);
    const videoDuration = Number(result?.meta?.duration) || 0;
    for (let index = 0; index < cues.length; index += 1) {
      const cue = cues[index];
      const duration = Number(cue.end) - Number(cue.start);
      if (duration >= minDuration - 0.005) continue;
      const minStart = index > 0 ? Number(cues[index - 1].end) + gap : 0;
      const maxEnd = index + 1 < cues.length
        ? Number(cues[index + 1].start) - gap
        : (videoDuration || Number.POSITIVE_INFINITY);
      if (Number(cue.start) > minStart + 0.001 || Number(cue.end) < maxEnd - 0.001) return true;
    }
    return false;
  }

  function qaCard(qa, result) {
    const checks = Array.isArray(qa.checks) ? qa.checks : [];
    const layout = qa.layout || {};
    const issues = cueIssues(result);
    const durationCount = issues.filter((issue) => issue.code === 'duration').length;
    const canExtend = canExtendShortCues(result);
    const ai = result?.ai_alignment;
    const badgeText = !qa.passed ? 'REVIEW' : (issues.length ? 'WARN' : 'PASSED');
    const badgeClass = !qa.passed ? 'bad' : (issues.length ? 'warn' : '');
    return `<details class="side-card qa-card fold-card" ${qa.passed ? '' : 'open'}>
      <summary class="fold-summary">
        <span class="side-title">${icon('target')}<span>质量检查</span><span class="side-badge ${badgeClass}">${badgeText}</span></span>
        <span class="fold-chevron">${icon('chevron')}</span>
      </summary>
      <div class="fold-body">
      ${checks.map((check) => {
        const index = !check.passed ? findCueIndexForCheck(result, check.key) : -1;
        const tag = index >= 0 ? 'button' : 'div';
        const attrs = index >= 0 ? ` type="button" data-qa-cue="${index}"` : '';
        return `<${tag} class="qa-row ${index >= 0 ? 'qa-link' : ''}"${attrs}>
          <span class="qa-icon ${check.passed ? 'good' : 'bad'}">${icon(check.passed ? 'check' : 'alert')}</span>
          <div class="qa-text">${esc(check.label || '')}<span class="qa-detail">${esc(check.detail || '')}</span></div>
        </${tag}>`;
      }).join('')}
      ${ai ? `<div class="qa-row qa-ai">
        <span class="qa-icon ${ai.fallback_units ? 'bad' : 'good'}">${icon(ai.fallback_units ? 'alert' : 'check')}</span>
        <div class="qa-text">AI 对轴覆盖<span class="qa-detail">${esc(ai.aligned_units ?? 0)}/${esc(ai.unit_count ?? 0)} 段 · ${esc(ai.fallback_units ?? 0)} 段回退 · ${esc(ai.model || 'Qwen3-ForcedAligner')}</span></div>
      </div>` : ''}
      ${issues.length ? `
        <div class="qa-issue-head"><span>可定位的字幕提示</span><span>${issues.length} 条</span></div>
        <div class="qa-issue-list">
          ${issues.map((issue) => `
            <button class="qa-issue ${issue.code === 'line_width' ? 'bad' : ''}" type="button" data-qa-cue="${issue.index}">
              <span class="qa-issue-index">#${pad2(issue.index + 1)}</span>
              <span>${esc(issue.message)}</span>
            </button>`).join('')}
        </div>` : `<div class="qa-clean">${icon('check')} 没有可读性提示</div>`}
      ${durationCount && canExtend ? `<button class="btn btn-ghost btn-small qa-fix-btn" type="button" data-qa-fix>${icon('target')}延长过短字幕（${durationCount}）</button>` : ''}
      <div class="qa-foot">版式默认值：每行 ≤ ${esc(layout.max_line_chars ?? 18)} 字 · 每块 ≤ ${esc(layout.max_cue_chars ?? 20)} 字 · 最多 ${esc(layout.max_lines ?? 2)} 行 · 阅读速度上限 ${esc(layout.max_cps ?? 10)} 字/秒</div>
      </div>
    </details>`;
  }

  function renderScriptTab(result) {
    const units = result.units || [];
    if (!units.length) return '<div class="empty-note">这次任务没有可展示的原文段落。</div>';
    const reviewSummary = result.review_summary || null;
    const reviewSummaryHtml = reviewSummary && reviewSummary.total
      ? `<div class="review-queue-summary">
          <span class="chip">人工复核分诊</span>
          <strong>必须 ${Number(reviewSummary.mandatory || 0)} 条 · 建议 ${Number(reviewSummary.recommended || 0)} 条</strong>
          <span class="review-queue-hint">仅标记高置信度风险，普通风格润色不进入队列</span>
        </div>`
      : '';
    return `${reviewSummaryHtml}${units.map((unit, index) => {
      const reviewBadge = unit.review_level === 'mandatory'
        ? `<span class="chip bad">${icon('alert')} 必须复核</span>`
        : unit.review_level === 'recommended'
          ? `<span class="chip warm">${icon('alert')} 建议复核</span>`
          : '';
      const badge = unit.manual
        ? `<span class="chip warm">${icon('sparkles')} 人工校正</span>`
        : reviewBadge
          ? reviewBadge
          : unit.unresolved_count
            ? `<span class="chip warm">${icon('alert')} 待复核</span>`
            : unit.changed
              ? `<span class="chip warm">${icon('sparkles')} 定向修复</span>`
              : `<span class="chip good">${icon('check')} 初稿通过</span>`;
      return `
      <div class="unit-row" data-unit-row="${esc(unit.id)}">
        <div class="unit-time"><strong>#${pad2(index + 1)}</strong>${fmtTime(unit.start, 0)}<br>→ ${fmtTime(unit.end, 0)}</div>
        <div class="unit-content">
          <div class="unit-source">${esc(unit.source || '')}</div>
          <div class="unit-translation" data-unit-translation>${esc(unit.translation || '')}</div>
          <div class="unit-editor" data-unit-editor hidden>
            <textarea class="unit-textarea" rows="2" spellcheck="false" aria-label="编辑译文">${esc(unit.translation || '')}</textarea>
            <div class="unit-editor-actions">
              <button class="btn btn-primary btn-small" type="button" data-save-unit="${esc(unit.id)}">保存修改</button>
              <button class="btn btn-ghost btn-small" type="button" data-cancel-unit="${esc(unit.id)}">取消</button>
              <span class="unit-editor-hint">保存后重新对轴，并更新字幕导出与配字幕视频</span>
            </div>
          </div>
          <div class="unit-meta">
            ${badge}
            ${unit.issue_count ? `<span class="chip">${esc(unit.issue_count)} 条诊断</span>` : ''}
            ${unit.unresolved_count ? `<span class="chip">${esc(unit.unresolved_count)} 条未修复</span>` : ''}
            <button class="unit-edit-trigger" type="button" data-edit-unit="${esc(unit.id)}">编辑译文</button>
          </div>
          ${unit.review_reasons && unit.review_reasons.length ? `<div class="review-reasons">${unit.review_reasons.map((reason) => `<span class="review-reason">${esc(reason)}</span>`).join('')}</div>` : ''}
          ${unit.review_note ? `<div class="review-note">${esc(unit.review_note)}</div>` : ''}
          ${(unit.changed || unit.manual) && unit.draft ? `<details class="draft-details"><summary>查看 AI 初稿</summary><p>${esc(unit.draft)}</p></details>` : ''}
        </div>
      </div>`;
    }).join('')}`;
  }

  function renderCuesTab(result) {
    const cues = result.cues || [];
    if (!cues.length) return '<div class="empty-note">这次任务没有生成字幕。</div>';
    return cues.map((cue, index) => {
      const flags = Array.isArray(cue.flags) ? cue.flags : [];
      const lines = Array.isArray(cue.lines) && cue.lines.length ? cue.lines : [cue.text || ''];
      return `<div class="cue-row" data-cue-index="${index}">
        <span class="cue-index">${pad2(index + 1)}</span>
        <div class="cue-time">${fmtTime(cue.start, 2)}<br>→ ${fmtTime(cue.end, 2)}</div>
        <div class="cue-content">
          <div class="cue-text">${esc(lines.join('\n'))}</div>
          ${flags.length ? `<div class="cue-flags">${flags.map((flag) => `<span class="chip ${flag.code === 'line_width' ? 'bad' : 'warm'}">${esc(flag.message || '需要留意')}</span>`).join('')}</div>` : ''}
        </div>
        <div class="cue-stat"><strong>${Number(cue.cps || 0).toFixed(1)}</strong>字/秒</div>
      </div>`;
    }).join('');
  }

  function renderIssuesTab(result) {
    const issues = result.issues || [];
    const units = result.units || [];
    const mqm = result.mqm || null;
    let mqmNote = '';
    if (mqm && mqm.weights) {
      const weights = mqm.weights;
      const dimensionLabels = { accuracy: '准确', terminology: '术语', fluency: '流畅', style: '风格' };
      const parts = ['accuracy', 'terminology', 'fluency', 'style'].map((key) => {
        const value = Number(weights[key] ?? 1).toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
        return `${dimensionLabels[key]} ×${value}`;
      }).join(' · ');
      mqmNote = `<div class="mqm-weight-note">
        <span class="chip">MQM 权重</span>
        <strong>${esc(mqm.label || mqm.profile || 'balanced')}</strong>
        <span>${parts}</span>
        ${mqm.penalty_per_100_units !== undefined ? `<span class="mqm-penalty">剩余加权罚分 ${esc(mqm.penalty_per_100_units)} / 100 段</span>` : ''}
      </div>`;
    }
    if (!issues.length) {
      return `${mqmNote}<div class="empty-note"><strong>审校没有提出修改</strong>初稿在这一轮通过。可以直接导出，也可以人工抽查。</div>`;
    }
    return `${mqmNote}${issues.map((issue) => {
      const unit = units.find((item) => item.id === issue.unit_id);
      const verifyLabels = {
        resolved: '验收通过',
        partial: '部分解决',
        unresolved: '验收未通过',
        not_repaired: '未修复',
      };
      const verifyLabel = issue.verification_status
        ? (verifyLabels[issue.verification_status] || issue.verification_status)
        : (issue.resolved === false ? '未修复' : (issue.resolved ? '已修复' : ''));
      const verifyClass = issue.verification_status === 'resolved'
        ? 'good'
        : (issue.verification_status && verifyLabels[issue.verification_status] ? 'warm' : '');
      return `<div class="issue-card">
        <div class="issue-head">
          <span class="issue-type">${esc(issue.category || issue.type || '审校意见')}</span>
          <span class="chip ${issue.severity === 'major' ? 'warm' : ''}">${issue.severity === 'major' ? '重要' : '轻微'}</span>
          ${verifyLabel ? `<span class="chip ${verifyClass}">${esc(verifyLabel)}</span>` : ''}
          ${issue.source === 'verification' ? '<span class="chip">验收发现</span>' : ''}
          ${unit ? `<span class="chip">#${esc(issue.unit_id)} · ${fmtTime(unit.start, 0)}</span>` : ''}
          ${issue.evidence_ids && issue.evidence_ids.length ? `<span class="chip">证据：${esc(issue.evidence_ids.join('、'))}</span>` : ''}
        </div>
        <div class="issue-note">${esc(issue.note || '')}</div>
        ${issue.verification_note ? `<div class="issue-verification-note">验收：${esc(issue.verification_note)}</div>` : ''}
        ${(issue.span || issue.suggested_edit) ? `<div class="issue-diagnosis">
          ${issue.span ? `<span class="issue-span">${esc(issue.span)}</span>` : '<span class="issue-span">（漏译/插入）</span>'}
          ${issue.suggested_edit ? `<span class="issue-arrow">→</span><span class="issue-edit">${esc(issue.suggested_edit === '[DELETE]' ? '删除' : issue.suggested_edit)}</span>` : ''}
        </div>` : ''}
        ${issue.after ? `<div class="issue-diff">
          ${issue.before ? `<div class="issue-before">${esc(issue.before)}</div>` : ''}
          <div class="issue-after">${esc(issue.after)}</div>
        </div>` : ''}
      </div>`;
    }).join('')}`;
  }

  function renderTabBody(job, tab) {
    const result = job.result || {};
    if (tab === 'cues') return renderCuesTab(result);
    if (tab === 'issues') return renderIssuesTab(result);
    return renderScriptTab(result);
  }

  function updateTabView() {
    if (!state.job || state.job.status !== 'done') return;
    const body = $('tabBody');
    if (!body) return;
    document.querySelectorAll('.tab').forEach((btn) => {
      const active = btn.dataset.tab === state.activeTab;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    body.innerHTML = renderTabBody(state.job, state.activeTab);
  }

  function sourceKindLabel(kind) {
    const labels = {
      manual: '平台字幕',
      auto: '平台自动字幕',
      asr: '语音识别',
      local_subtitle: '内嵌字幕',
      local_ocr: '画面字幕 OCR',
      ocr: '画面字幕 OCR',
      local_asr: '本地识别',
      demo: 'DEMO',
    };
    return labels[kind] || String(kind || 'AUTO').toUpperCase();
  }

  function renderResult(job) {
    const result = job.result || {};
    const meta = result.meta || {};
    const units = result.units || [];
    const cues = result.cues || [];
    const issues = result.issues || [];
    const style = result.style || {};
    const glossary = result.glossary || [];
    const qa = result.qa || { passed: true, checks: [], warnings: [], stats: {}, layout: {} };
    const exports = result.exports || {};
    const duration = Number(meta.duration) || 0;
    const sourceLabel = result.source?.label || meta.source_label || '';
    const sourceKind = result.source?.kind || '';
    const hasSourceCueTiming = ['manual', 'auto', 'local_subtitle', 'ocr', 'local_ocr'].includes(sourceKind);
    const changed = Number(result.changed_count ?? units.filter((unit) => unit.changed).length);
    const averageCps = qa.stats?.avg_cps ?? (cues.length ? cues.reduce((sum, cue) => sum + Number(cue.cps || 0), 0) / cues.length : 0);
    const title = meta.title || '未命名视频';
    const modelLabel = result.demo ? '模拟 AI' : (result.models?.translate || 'AI');
    state.subtitleStyle = clientSubtitleStyle(result.subtitle_style);
    const tabs = [
      ['script', '双语脚本', units.length],
      ['cues', '字幕时间轴', cues.length],
      ['issues', '审校记录', issues.length],
    ];

    const metaItems = [
      meta.uploader ? `<span class="job-meta-item">${icon('info')}<span>${esc(meta.uploader)}</span></span>` : '',
      sourceLabel ? `<span class="job-meta-item">${icon('book')}<span>${esc(sourceLabel)}</span></span>` : '',
      duration ? `<span class="job-meta-item">${icon('clock')}<span>${esc(fmtTime(duration, 0))}</span></span>` : '',
      `<span class="job-meta-item">${icon('sparkles')}<span>${esc(modelLabel)}</span></span>`,
      result.ai_alignment
        ? `<span class="job-meta-item">${icon('target')}<span>${esc(`AI 对轴 · ${result.ai_alignment.model || 'Qwen3-ForcedAligner'}`)}</span></span>`
        : '',
    ].filter(Boolean).join('');

    const videoButtons = result.video_url ? `
      <button class="export-btn primary" type="button" data-video-export="zh" title="把当前中文字幕烧录进原视频">
        ${icon('video')}<span>配字幕视频</span>
      </button>
      <button class="export-btn" type="button" data-video-export="bilingual" title="生成中文 + 原文的双语硬字幕视频">
        ${icon('video')}<span>双语视频</span>
      </button>` : '';
    const subtitleButtons = [
      ['srt', 'SRT', true],
      ['bilingual_srt', '双语 SRT', false],
      ['vtt', 'VTT', false],
      ['ass', 'ASS', false],
      ['zip', '全部打包', false],
    ].filter(([key]) => Boolean(exports[key])).map(([key, label, primary]) => `
      <a class="export-btn ${primary && !result.video_url ? 'primary' : ''}" href="${esc(exports[key])}" download data-export-key="${key}" title="下载 ${esc(label)}">
        ${icon('download')}<span>${label}</span>
      </a>`).join('');
    const aiAlignButton = !result.demo && !hasSourceCueTiming ? `
      <button class="export-btn" type="button" data-ai-align title="${result.ai_alignment ? '重新用本地 Qwen3-ForcedAligner 对轴（测试版）' : '使用本地 Qwen3-ForcedAligner 重新做句级对轴（测试版，CPU 运行需要等待）'}">
        ${icon('target')}<span>${result.ai_alignment ? '重新 AI 对轴' : 'AI 对轴（测试）'}</span>
      </button>` : '';
    const aiRevertButton = result.ai_alignment ? `
      <button class="export-btn" type="button" data-ai-revert title="恢复默认对轴，移除 AI 时间轴">
        ${icon('refresh')}<span>恢复默认对轴</span>
      </button>` : '';
    const exportButtons = videoButtons + aiAlignButton + aiRevertButton + subtitleButtons;

    const header = `
      <header class="job-header">
        <div class="job-heading">
          <div class="job-title-row">
            <span class="status-pill done">${icon('check')} 已完成</span>
            ${job.demo ? '<span class="demo-badge">演示样片 · 模拟 AI</span>' : ''}
            <span class="soft-badge">${esc(sourceKindLabel(result.source?.kind))}</span>
          </div>
          <h1 class="job-title">${esc(title)}</h1>
          <div class="job-meta">${metaItems}</div>
        </div>
        <div class="export-bar" aria-label="导出视频与字幕">${exportButtons}</div>
      </header>`;

    const stats = `
      <div class="stat-strip">
        <div class="stat-card">
          <div class="stat-label">字幕条数</div>
          <div class="stat-value">${cues.length}<small>条</small></div>
          <div class="stat-sub">平均 ${Number(averageCps || 0).toFixed(1)} 字/秒</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">原文段落</div>
          <div class="stat-value">${units.length}<small>段</small></div>
          <div class="stat-sub">${esc(sourceLabel || '自动获取')}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">定向修复</div>
          <div class="stat-value">${changed}<small>处</small></div>
          <div class="stat-sub">${issues.length} 条诊断记录</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">质量检查</div>
          <div class="stat-value ${qa.passed ? 'good' : 'warn'}">${qa.passed ? '通过' : '需留意'}</div>
          <div class="stat-sub">${qa.stats?.overlap_count ?? 0} 处重叠 · ${qa.stats?.empty_count ?? 0} 条空字幕</div>
        </div>
      </div>`;

    const hasLocalVideo = Boolean(result.video_url);
    const preview = `
      <section class="preview-card">
        <div class="preview-frame ${hasLocalVideo ? 'has-video' : ''}">
          ${hasLocalVideo
            ? `<video class="preview-video" id="localVideo" src="${esc(result.video_url)}" playsinline preload="metadata"></video>`
            : `${meta.thumbnail ? `<img class="preview-bg" src="${esc(meta.thumbnail)}" alt="" loading="lazy" onerror="this.remove()">` : ''}
               <div class="preview-grade"></div>
               <div class="preview-watermark" aria-hidden="true">汉化工坊</div>
               <div class="preview-title">${esc(title)}</div>`}
          <div class="preview-top">
            <span class="preview-chip live">${hasLocalVideo ? '原视频 · 字幕叠加预览' : '字幕时间轴预演'}</span>
            <span class="preview-chip">${esc(result.demo ? 'DEMO SAMPLE' : (meta.source_label || 'SOURCE'))}</span>
          </div>
          <div class="preview-subtitle-layer" id="previewSubtitleLayer">
            <div class="preview-subtitle" id="previewSubtitle"><span class="placeholder">${hasLocalVideo ? '点击播放，字幕会叠加在视频上' : '点击播放，预演字幕节奏'}</span></div>
          </div>
        </div>
        <div class="preview-controls">
          <button class="play-btn" id="playBtn" type="button" aria-label="播放">${icon('play')}</button>
          <span class="time-label" id="playerTime">00:00.0 / 00:00.0</span>
          <div class="timeline-track">
            <input id="timelineRange" type="range" min="0" max="1" step="0.01" value="0" aria-label="时间轴">
          </div>
        </div>
        <div class="preview-footnote">
          <span>${hasLocalVideo ? '原视频原画播放，字幕按最终时间轴和当前样式实时叠加。' : '当前任务没有原视频画面，这里预演字幕节奏与样式。'}</span>
          <span class="mono">${cues.length} CUES · ${fmtTime(duration, 0)}</span>
        </div>
      </section>`;

    const tabsHtml = `
      <div class="content-grid">
        <section class="panel tab-panel">
          <div class="tabs" role="tablist" aria-label="字幕内容">
            ${tabs.map(([key, label, count]) => `
              <button class="tab ${state.activeTab === key ? 'active' : ''}" type="button" role="tab" aria-selected="${state.activeTab === key}" data-tab="${key}">
                ${label}<span class="count">${count}</span>
              </button>`).join('')}
          </div>
          <div class="panel-body" id="tabBody">${renderTabBody(job, state.activeTab)}</div>
        </section>
        <div class="side-stack">
          ${styleCard(style)}
          ${glossaryCard(glossary)}
          ${qaCard(qa, result)}
        </div>
      </div>`;

    main.innerHTML = [header, stats, preview, stylePanelHtml(), tabsHtml].join('');
    initStyleEditor();
  }

  // ------------------------------------------------------------------
  // Subtitle style editor
  // ------------------------------------------------------------------

  function stylePanelHtml() {
    const style = state.subtitleStyle;
    const fontOptions = Object.entries(SUBTITLE_FONTS).map(([value, label]) => `
      <option value="${value}" ${style.font_family === value ? 'selected' : ''}>${label}</option>`).join('');
    const colors = ['#ffffff', '#ffe27a', '#8fe3ff', '#ffd1dc', '#d7ff9e', '#ffb86b'];
    const swatches = colors.map((color) => `
      <button class="style-swatch ${style.color === color ? 'active' : ''}" type="button" data-style-color="${color}"
        style="--swatch:${color}" title="使用 ${color}" aria-label="字幕颜色 ${color}"></button>`).join('');
    return `
      <section class="subtitle-style-panel" aria-label="字幕样式调整">
        <div class="style-panel-head">
          <div>
            <div class="eyebrow"><span class="eyebrow-num">STYLE</span></div>
            <h3>字幕样式</h3>
          </div>
          <span class="style-save-status" id="styleSaveStatus">样式已应用</span>
        </div>
        <div class="style-controls">
          <label class="style-control">
            <span>字体</span>
            <select data-style="font_family" aria-label="字幕字体">${fontOptions}</select>
          </label>
          <label class="style-control">
            <span>字号 <b id="subFontSizeVal">${Number(style.font_size).toFixed(1)}%</b></span>
            <input type="range" data-style="font_size" min="3" max="10" step="0.1" value="${style.font_size}" aria-label="字幕字号">
          </label>
          <div class="style-control">
            <span>对齐</span>
            <div class="style-align" role="group" aria-label="字幕水平对齐">
              ${[['left', '左'], ['center', '中'], ['right', '右']].map(([value, label]) => `
                <button class="style-align-btn ${style.alignment === value ? 'active' : ''}" type="button"
                  data-style-align="${value}" aria-pressed="${style.alignment === value}">${label}</button>`).join('')}
            </div>
          </div>
          <label class="style-control">
            <span>距底部 <b id="subMarginVVal">${Number(style.margin_v).toFixed(1)}%</b></span>
            <input type="range" data-style="margin_v" min="1" max="50" step="0.5" value="${style.margin_v}" aria-label="字幕距底部距离">
          </label>
          <label class="style-control">
            <span>描边 <b id="subOutlineVal">${Number(style.outline).toFixed(2)}%</b></span>
            <input type="range" data-style="outline" min="0" max="1" step="0.02" value="${style.outline}" aria-label="字幕描边">
          </label>
          <div class="style-control">
            <span>颜色</span>
            <div class="style-color-row">
              <input type="color" data-style="color" value="${style.color}" aria-label="自定义字幕颜色">
              ${swatches}
            </div>
          </div>
          <div class="style-control">
            <span>字重</span>
            <button class="style-toggle ${style.bold ? 'active' : ''}" type="button" data-style-bold
              aria-pressed="${style.bold}">加粗</button>
          </div>
          <div class="style-control">
            <span>动画</span>
            <button class="style-toggle ${style.fade_enabled ? 'active' : ''}" type="button" data-style-fade
              aria-pressed="${style.fade_enabled ? 'true' : 'false'}">淡入淡出</button>
          </div>
          <label class="style-control">
            <span>淡入淡出时长 <b id="subFadeMsVal">${Number(style.fade_ms).toFixed(0)}ms</b></span>
            <input type="range" data-style="fade_ms" min="0" max="1000" step="25" value="${style.fade_ms}" aria-label="字幕淡入淡出时长">
          </label>
        </div>
      </section>`;
  }

  function setStyleSaveStatus(text, tone = '') {
    const node = $('styleSaveStatus');
    if (!node) return;
    node.textContent = text;
    node.className = `style-save-status ${tone}`.trim();
  }

  function setStyleControlsDisabled(disabled) {
    document.querySelectorAll('.subtitle-style-panel input, .subtitle-style-panel select, .subtitle-style-panel button')
      .forEach((control) => { control.disabled = disabled; });
  }

  function updateStyleLabels() {
    const style = state.subtitleStyle;
    const size = $('subFontSizeVal');
    const marginV = $('subMarginVVal');
    const outline = $('subOutlineVal');
    const fadeMs = $('subFadeMsVal');
    if (size) size.textContent = `${Number(style.font_size).toFixed(1)}%`;
    if (marginV) marginV.textContent = `${Number(style.margin_v).toFixed(1)}%`;
    if (outline) outline.textContent = `${Number(style.outline).toFixed(2)}%`;
    if (fadeMs) fadeMs.textContent = `${Number(style.fade_ms).toFixed(0)}ms`;
  }

  function readStyleControl(control) {
    const field = control.dataset.style;
    if (!field) return;
    const value = field === 'font_family' || field === 'color' ? control.value : Number(control.value);
    state.subtitleStyle = clientSubtitleStyle({ ...state.subtitleStyle, [field]: value });
  }

  function initStyleEditor() {
    const panel = document.querySelector('.subtitle-style-panel');
    if (!panel) return;
    panel.addEventListener('input', (event) => {
      const control = event.target.closest('[data-style]');
      if (!control) return;
      readStyleControl(control);
      updateStyleLabels();
      setStyleSaveStatus('未应用');
      applySubtitlePreviewStyle();
      updatePlayerUI();
    });
    panel.addEventListener('change', (event) => {
      const control = event.target.closest('[data-style]');
      if (!control) return;
      readStyleControl(control);
      updateStyleLabels();
      applySubtitlePreviewStyle();
      updatePlayerUI();
      saveSubtitleStyle();
    });
    panel.addEventListener('click', (event) => {
      const alignButton = event.target.closest('[data-style-align]');
      if (alignButton) {
        state.subtitleStyle = clientSubtitleStyle({ ...state.subtitleStyle, alignment: alignButton.dataset.styleAlign });
        panel.querySelectorAll('[data-style-align]').forEach((button) => {
          const active = button.dataset.styleAlign === state.subtitleStyle.alignment;
          button.classList.toggle('active', active);
          button.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        setStyleSaveStatus('未应用');
        applySubtitlePreviewStyle();
        saveSubtitleStyle();
        return;
      }
      const colorButton = event.target.closest('[data-style-color]');
      if (colorButton) {
        const color = colorButton.dataset.styleColor;
        state.subtitleStyle = clientSubtitleStyle({ ...state.subtitleStyle, color });
        const input = panel.querySelector('[data-style="color"]');
        if (input) input.value = color;
        panel.querySelectorAll('[data-style-color]').forEach((button) => {
          button.classList.toggle('active', button.dataset.styleColor === color.toLowerCase());
        });
        setStyleSaveStatus('未应用');
        applySubtitlePreviewStyle();
        saveSubtitleStyle();
        return;
      }
      const boldButton = event.target.closest('[data-style-bold]');
      if (boldButton) {
        state.subtitleStyle = clientSubtitleStyle({ ...state.subtitleStyle, bold: !state.subtitleStyle.bold });
        boldButton.classList.toggle('active', state.subtitleStyle.bold);
        boldButton.setAttribute('aria-pressed', state.subtitleStyle.bold ? 'true' : 'false');
        setStyleSaveStatus('未应用');
        applySubtitlePreviewStyle();
        saveSubtitleStyle();
        return;
      }
      const fadeButton = event.target.closest('[data-style-fade]');
      if (fadeButton) {
        const enabled = !state.subtitleStyle.fade_enabled;
        state.subtitleStyle = clientSubtitleStyle({ ...state.subtitleStyle, fade_enabled: enabled });
        fadeButton.classList.toggle('active', enabled);
        fadeButton.setAttribute('aria-pressed', enabled ? 'true' : 'false');
        setStyleSaveStatus('未应用');
        applySubtitlePreviewStyle();
        updatePlayerUI();
        saveSubtitleStyle();
      }
    });
    applySubtitlePreviewStyle();
  }

  async function saveSubtitleStyle() {
    if (!state.job || state.job.status !== 'done' || state.styleSaving) return;
    const jobId = state.job.id;
    const resumeTime = state.player.t;
    state.styleSaving = true;
    setStyleControlsDisabled(true);
    setStyleSaveStatus('正在应用…', 'saving');
    try {
      const updated = await api(`/api/jobs/${jobId}/subtitle-style`, {
        method: 'POST',
        body: clientSubtitleStyle(state.subtitleStyle),
      });
      state.styleSaving = false;
      applyRefreshedJob(updated, resumeTime, true);
    } catch (error) {
      state.styleSaving = false;
      setStyleControlsDisabled(false);
      setStyleSaveStatus('保存失败', 'error');
      toast(error.message, 'error');
    }
  }

  // ------------------------------------------------------------------
  // Preview player
  // ------------------------------------------------------------------

  function cancelPlayback() {
    if (state.player.raf) cancelAnimationFrame(state.player.raf);
    state.player.raf = 0;
    if (state.player.videoRaf) cancelAnimationFrame(state.player.videoRaf);
    state.player.videoRaf = 0;
    const video = state.player.video;
    if (video) {
      try { video.pause(); } catch (error) { /* element already detached */ }
    }
    state.player.video = null;
    state.player.playing = false;
  }

  function playerDuration(result) {
    const metaDuration = Number(result?.meta?.duration) || 0;
    const cueEnd = Math.max(0, ...(result?.cues || []).map((cue) => Number(cue.end) || 0));
    return Math.max(metaDuration, cueEnd + 0.8, 4);
  }

  function layoutVideoOverlay() {
    const layer = $('previewSubtitleLayer');
    if (!layer) return;
    const frame = layer.closest('.preview-frame');
    const video = $('localVideo');
    if (!video || !frame) {
      layer.style.left = '0px';
      layer.style.top = '0px';
      layer.style.width = '100%';
      layer.style.height = '100%';
      applySubtitlePreviewStyle();
      return;
    }
    const cw = frame.clientWidth;
    const ch = frame.clientHeight;
    const meta = state.job?.result?.meta || {};
    const vw = video.videoWidth || Number(meta.video_width) || 0;
    const vh = video.videoHeight || Number(meta.video_height) || 0;
    if (vw > 0 && vh > 0 && cw > 0 && ch > 0) {
      const scale = Math.min(cw / vw, ch / vh);
      const width = vw * scale;
      const height = vh * scale;
      layer.style.left = `${(cw - width) / 2}px`;
      layer.style.top = `${(ch - height) / 2}px`;
      layer.style.width = `${width}px`;
      layer.style.height = `${height}px`;
    } else {
      layer.style.left = '0px';
      layer.style.top = '0px';
      layer.style.width = '100%';
      layer.style.height = '100%';
    }
    applySubtitlePreviewStyle();
  }

  function applySubtitlePreviewStyle() {
    const layer = $('previewSubtitleLayer');
    const subtitle = $('previewSubtitle');
    if (!layer || !subtitle) return;
    const style = clientSubtitleStyle(state.subtitleStyle);
    let width = layer.clientWidth;
    let height = layer.clientHeight;
    if (!width || !height) {
      const frame = layer.parentElement;
      width = frame?.clientWidth || 0;
      height = frame?.clientHeight || 0;
    }
    const fontPx = Math.max(10, height * style.font_size / 100);
    const outlinePx = Math.max(0, height * style.outline / 100);
    subtitle.style.fontFamily = `"${style.font_family}", "Microsoft YaHei", sans-serif`;
    subtitle.style.fontSize = `${fontPx}px`;
    subtitle.style.color = style.color;
    subtitle.style.fontWeight = style.bold ? '800' : '500';
    subtitle.style.webkitTextStroke = outlinePx > 0 ? `${outlinePx}px #000` : '0';
    subtitle.style.textShadow = outlinePx > 0
      ? `0 ${Math.max(1, outlinePx * 0.35)}px ${Math.max(2, outlinePx * 1.5)}px rgba(0,0,0,.9)`
      : '0 2px 10px rgba(0,0,0,.85)';
    subtitle.style.left = `${style.margin_h}%`;
    subtitle.style.right = `${style.margin_h}%`;
    subtitle.style.bottom = `${style.margin_v}%`;
    subtitle.classList.toggle('align-left', style.alignment === 'left');
    subtitle.classList.toggle('align-center', style.alignment === 'center');
    subtitle.classList.toggle('align-right', style.alignment === 'right');
  }

  function setupPlayer(resumeTime = 0) {
    cancelPlayback();
    const result = state.job?.result;
    const playBtn = $('playBtn');
    const range = $('timelineRange');
    if (!result || !playBtn || !range) return;
    const video = $('localVideo');
    state.player.video = video || null;
    state.player.duration = playerDuration(result);
    state.player.t = clamp(Number(resumeTime) || 0, 0, state.player.duration);
    state.player.lastTs = 0;
    range.max = String(state.player.duration);
    range.value = String(state.player.t);
    if (video) {
      const applyVideoDuration = () => {
        if (Number.isFinite(video.duration) && video.duration > 0) {
          state.player.duration = video.duration;
          range.max = String(video.duration);
          state.player.t = clamp(state.player.t, 0, video.duration);
          updatePlayerUI();
        }
      };
      const applyResumeTime = () => {
        layoutVideoOverlay();
        if (state.player.t > 0.05) {
          try {
            video.currentTime = Math.min(state.player.t, Math.max(0, (video.duration || state.player.t) - 0.05));
          } catch (error) { /* metadata not ready yet */ }
        }
        updatePlayerUI();
      };
      applyVideoDuration();
      if (video.readyState >= 1) applyResumeTime();
      else video.addEventListener('loadedmetadata', applyResumeTime, { once: true });
      video.addEventListener('loadedmetadata', () => { applyVideoDuration(); layoutVideoOverlay(); });
      video.addEventListener('durationchange', applyVideoDuration);
      video.addEventListener('timeupdate', () => {
        state.player.t = video.currentTime || 0;
        updatePlayerUI();
      });
      const videoTick = () => {
        state.player.videoRaf = 0;
        if (!state.player.video) return;
        const currentVideo = state.player.video;
        state.player.t = currentVideo.currentTime || 0;
        updatePlayerUI();
        if (!currentVideo.paused && !currentVideo.ended) {
          state.player.videoRaf = requestAnimationFrame(videoTick);
        }
      };
      const startVideoTick = () => {
        if (state.player.videoRaf) cancelAnimationFrame(state.player.videoRaf);
        state.player.videoRaf = requestAnimationFrame(videoTick);
      };
      const stopVideoTick = () => {
        if (state.player.videoRaf) cancelAnimationFrame(state.player.videoRaf);
        state.player.videoRaf = 0;
      };
      video.addEventListener('play', () => {
        state.player.playing = true;
        updatePlayerUI();
        startVideoTick();
      });
      video.addEventListener('pause', () => {
        state.player.playing = false;
        stopVideoTick();
        updatePlayerUI();
      });
      video.addEventListener('ended', () => {
        state.player.playing = false;
        stopVideoTick();
        updatePlayerUI();
      });
      video.addEventListener('click', togglePlayback);
      video.addEventListener('error', () => {
        toast('原视频加载失败，可能是浏览器不支持这个视频编码；字幕仍可正常导出。', 'error');
      });
      range.addEventListener('input', () => {
        const target = clamp(Number(range.value) || 0, 0, state.player.duration || 0);
        state.player.t = target;
        try { video.currentTime = target; } catch (error) { /* metadata not ready */ }
        updatePlayerUI();
      });
    } else {
      range.addEventListener('input', () => {
        state.player.t = clamp(Number(range.value) || 0, 0, state.player.duration || 0);
        updatePlayerUI();
      });
    }
    layoutVideoOverlay();
    applySubtitlePreviewStyle();
    playBtn.addEventListener('click', togglePlayback);
    updatePlayerUI();
  }

  function togglePlayback() {
    const player = state.player;
    if (player.video) {
      const video = player.video;
      if (video.paused) {
        if (player.t >= player.duration - 0.04) {
          try { video.currentTime = 0; } catch (error) { /* ignore */ }
        }
        const promise = video.play();
        if (promise && typeof promise.catch === 'function') {
          promise.catch(() => toast('浏览器没有开始播放视频，请再点一次播放按钮。', 'error'));
        }
      } else {
        video.pause();
      }
      return;
    }
    if (player.playing) {
      cancelPlayback();
      updatePlayerUI();
      return;
    }
    if (player.t >= player.duration - 0.03) player.t = 0;
    player.playing = true;
    player.lastTs = performance.now();
    updatePlayerUI();
    player.raf = requestAnimationFrame(playerTick);
  }

  function playerTick(timestamp) {
    const player = state.player;
    if (!player.playing) return;
    if (!player.lastTs) player.lastTs = timestamp;
    const delta = clamp((timestamp - player.lastTs) / 1000, 0, 0.25);
    player.lastTs = timestamp;
    player.t = Math.min(player.duration, player.t + delta);
    if (player.t >= player.duration) {
      cancelPlayback();
      updatePlayerUI();
      return;
    }
    updatePlayerUI();
    player.raf = requestAnimationFrame(playerTick);
  }

  function updatePlayerUI() {
    const result = state.job?.result;
    if (!result) return;
    const player = state.player;
    const range = $('timelineRange');
    const timeLabel = $('playerTime');
    const playBtn = $('playBtn');
    const subtitle = $('previewSubtitle');
    if (!range || !timeLabel || !playBtn || !subtitle) return;
    range.value = String(player.t);
    if (player.duration > 0) range.max = String(player.duration);
    range.style.setProperty('--p', `${player.duration ? clamp((player.t / player.duration) * 100, 0, 100) : 0}%`);
    timeLabel.textContent = `${fmtTime(player.t, 1)} / ${fmtTime(player.duration, 1)}`;
    const cue = (result.cues || []).find((item) => player.t >= item.start && player.t < item.end);
    if (cue) {
      const lines = Array.isArray(cue.lines) && cue.lines.length ? cue.lines : [cue.text || ''];
      const cueKey = `${cue.start}|${cue.end}|${lines.join('\n')}`;
      if (subtitle.dataset.cueKey !== cueKey) {
        subtitle.innerHTML = `<span class="cue-text">${esc(lines.join('\n'))}</span>`;
        subtitle.dataset.cueKey = cueKey;
      }
      const style = clientSubtitleStyle(state.subtitleStyle);
      let opacity = 1;
      if (style.fade_enabled && style.fade_ms > 0) {
        const cueDuration = Math.max(0, Number(cue.end) - Number(cue.start));
        const fadeSeconds = Math.min(Number(style.fade_ms) / 1000, cueDuration / 2);
        if (fadeSeconds > 0) {
          opacity = Math.min(
            clamp((player.t - cue.start) / fadeSeconds, 0, 1),
            clamp((cue.end - player.t) / fadeSeconds, 0, 1),
          );
        }
      }
      subtitle.style.opacity = String(opacity);
    } else {
      const placeholder = player.video ? '点击播放，字幕会叠加在视频上' : '点击播放，预演字幕节奏';
      const placeholderKey = `placeholder|${player.playing ? 'playing' : 'idle'}|${placeholder}`;
      if (subtitle.dataset.cueKey !== placeholderKey) {
        subtitle.innerHTML = `<span class="placeholder">${player.playing ? '· · ·' : placeholder}</span>`;
        subtitle.dataset.cueKey = placeholderKey;
      }
      subtitle.style.opacity = '1';
    }
    const iconName = player.playing ? 'pause' : 'play';
    if (playBtn.dataset.iconName !== iconName) {
      playBtn.innerHTML = icon(iconName);
      playBtn.dataset.iconName = iconName;
    }
    const target = player.video ? '本地视频' : '时间轴预演';
    playBtn.setAttribute('aria-label', player.playing ? `暂停${target}` : `播放${target}`);
  }

  // ------------------------------------------------------------------
  // Settings modal
  // ------------------------------------------------------------------

  const fields = {
    baseUrl: $('baseUrlInput'),
    apiKey: $('apiKeyInput'),
    model: $('modelInput'),
    reviewBaseUrl: $('reviewBaseUrlInput'),
    reviewApiKey: $('reviewApiKeyInput'),
    reviewModel: $('reviewModelInput'),
    asrModel: $('asrModelInput'),
    ocrEnabled: $('ocrEnabledInput'),
  };

  const cookieControls = {
    mode: $('cookiesModeSelect'),
    fileInput: $('cookiesFileInput'),
    removeBtn: $('removeCookiesBtn'),
    status: $('cookiesStatus'),
    uploadBtn: document.querySelector('.cookie-upload-btn'),
    loginBtn: $('openLoginBtn'),
  };

  function setCookieStatus(message, type = '') {
    cookieControls.status.textContent = message;
    cookieControls.status.className = `cookie-status ${type}`.trim();
  }

  function refreshCookieControls(message = null, messageType = '') {
    const saved = state.settings || {};
    const fileExists = Boolean(saved.cookies_file_exists);
    const fileOption = cookieControls.mode.querySelector('option[value="file"]');
    if (fileOption) {
      fileOption.disabled = !fileExists;
      fileOption.textContent = fileExists
        ? '使用已导入的 cookies.txt'
        : '使用已导入的 cookies.txt（先导入）';
    }
    const mode = cookieControls.mode.value;
    if (mode === 'file' && !fileExists) {
      cookieControls.mode.value = 'none';
    }
    const activeMode = cookieControls.mode.value;
    const hasSaved = Boolean(fileExists || (saved.cookies_mode && saved.cookies_mode !== 'none'));
    if (cookieControls.removeBtn) cookieControls.removeBtn.hidden = !hasSaved;
    if (message !== null) {
      setCookieStatus(message, messageType);
      return;
    }
    if (activeMode === 'managed') {
      const browserLabel = (currentBrowserInfo() || {}).label || '浏览器';
      setCookieStatus(`可用“打开登录窗口”另开窗口登录，或直接用下方“读取当前 ${browserLabel} 登录”。`);
    } else if (activeMode === 'file') {
      setCookieStatus(`已导入 ${saved.cookies_file_name || 'cookies.txt'}，可直接使用。`, 'success');
    } else {
      setCookieStatus('未使用浏览器登录信息。');
    }
  }

  function saveDraftInputs() {
    try {
      window.localStorage.setItem('roastDraftUrl', urlInput.value);
      window.localStorage.setItem('roastDraftStyle', styleSelect.value);
    } catch (error) {
      // Draft restoration is a convenience; storage can be unavailable.
    }
  }

  function restoreDraftInputs() {
    try {
      const savedUrl = window.localStorage.getItem('roastDraftUrl') || '';
      if (savedUrl && !urlInput.value) {
        urlInput.value = savedUrl;
        clearUrlBtn.hidden = false;
      }
      const savedStyle = window.localStorage.getItem('roastDraftStyle') || '';
      if (['auto', 'tech', 'doc', 'casual', 'news'].includes(savedStyle)) {
        styleSelect.value = savedStyle;
      }
    } catch (error) {
      // Ignore unavailable storage.
    }
  }

  function currentBrowserInfo() {
    const ua = navigator.userAgent || '';
    if (/Edg\//.test(ua)) return { key: 'edge', label: 'Edge' };
    if (/Chrome\//.test(ua)) return { key: 'chrome', label: 'Chrome' };
    return null;
  }

  function updateCaptureButton() {
    const info = currentBrowserInfo();
    if (!info) {
      captureBrowserRow.hidden = true;
      return;
    }
    captureBrowserRow.hidden = false;
    captureBrowserBtnText.textContent = `读取当前 ${info.label} 登录（自动关闭浏览器）`;
    captureBrowserNote.textContent = `点击后会自动关闭 ${info.label} 并清除后台进程；新版浏览器限制读取时，请改用“打开登录窗口”。`;
  }

  async function handleCaptureBrowser() {
    const info = currentBrowserInfo();
    if (!info || captureBrowserBtn.disabled) return;
    captureBrowserBtn.disabled = true;
    try {
      const data = await api('/api/capture-browser', {
        method: 'POST',
        body: { app_url: `${window.location.origin}/` },
      });
      const label = data.label || info.label;
      captureStepBrowser.textContent = label;
      captureModalTitle.textContent = `正在自动关闭 ${label}`;
      captureModalText.textContent = `应用会自动关闭所有 ${label} 窗口和后台进程，然后读取登录状态并重新打开工作台。请先保存浏览器里未提交的内容。`;
      captureModalStatus.textContent = '正在自动关闭浏览器并读取…';
      captureModal.hidden = false;
      document.body.classList.add('modal-open');
    } catch (error) {
      setCookieStatus(error.message, 'error');
      toast(error.message, 'error');
    } finally {
      captureBrowserBtn.disabled = false;
    }
  }

  async function closeCaptureModal() {
    captureModal.hidden = true;
    if (settingsModal.hidden) document.body.classList.remove('modal-open');
    try {
      await api('/api/capture-browser/cancel', { method: 'POST', body: {} });
    } catch (error) {
      // The page stays usable even if cancellation raced with browser shutdown.
    }
    setCookieStatus('已取消读取当前浏览器登录状态。', '');
  }

  async function checkCaptureStatusOnLoad() {
    try {
      const status = await api('/api/capture-browser/status');
      if (!status || !status.updated_at) return;
      const seenKey = 'roastCaptureStatusSeen';
      if (window.localStorage.getItem(seenKey) === status.updated_at) return;
      if (status.state === 'success') {
        window.localStorage.setItem(seenKey, status.updated_at);
        try {
          state.settings = await api('/api/settings');
          renderApiStatus();
        } catch (error) {
          // Settings will be refreshed on the next modal open anyway.
        }
        toast(status.message || '已读取浏览器登录状态，可以开始任务了。', 'success');
      } else if (status.state === 'error') {
        window.localStorage.setItem(seenKey, status.updated_at);
        toast(status.message || '读取浏览器登录状态失败。', 'error');
      }
    } catch (error) {
      // Non-blocking on startup.
    }
  }

  function modelVendorList(kind) {
    const vendors = Object.entries(MODEL_VENDORS).map(([id, value]) => ({ id, ...value }));
    if (kind === 'review') {
      vendors.unshift({
        id: 'inherit',
        label: '沿用翻译模型',
        base_url: '',
        models: [],
        hint: '留空时复用翻译模型与翻译 API',
      });
    }
    return vendors;
  }

  function detectModelVendor(kind, model, baseUrl) {
    const normalizedBase = String(baseUrl || '').trim().replace(/\/+$/, '');
    const normalizedModel = String(model || '').trim();
    if (kind === 'review' && !normalizedBase && !normalizedModel) return 'inherit';
    for (const [id, vendor] of Object.entries(MODEL_VENDORS)) {
      if (id === 'custom' || !vendor.base_url) continue;
      if (vendor.base_url.replace(/\/+$/, '') === normalizedBase) return id;
    }
    for (const [id, vendor] of Object.entries(MODEL_VENDORS)) {
      if (id !== 'custom' && (vendor.models || []).includes(normalizedModel)) return id;
    }
    return 'custom';
  }

  function modelVendorLabel(vendorId) {
    if (vendorId === 'inherit') return '沿用翻译模型';
    return MODEL_VENDORS[vendorId]?.label || '自定义';
  }

  function modelPanelHtml(kind, vendorId, currentModel) {
    if (vendorId === 'inherit') {
      return `<button type="button" class="model-picker-model ${currentModel ? '' : 'active'}" data-model-choice="">沿用翻译模型</button>
        <div class="model-picker-empty">留空时复用翻译 API、API Key 和翻译模型。</div>`;
    }
    const vendor = MODEL_VENDORS[vendorId] || MODEL_VENDORS.custom;
    if (!vendor.models || !vendor.models.length) {
      return `<div class="model-picker-empty">直接在上方输入模型名，并在下方填写 Base URL。自定义接口只需兼容 OpenAI Chat Completions。</div>`;
    }
    return vendor.models.map((model) => `
      <button type="button" class="model-picker-model ${model === currentModel ? 'active' : ''}" data-model-choice="${esc(model)}">${esc(model)}</button>`).join('');
  }

  function modelMenuHtml(kind, activeVendor, currentModel) {
    const vendors = modelVendorList(kind);
    const vendorHtml = vendors.map((vendor) => `
      <button type="button" class="model-picker-vendor ${vendor.id === activeVendor ? 'active' : ''}" data-model-vendor="${esc(vendor.id)}">
        <span>${esc(vendor.label)}</span>
        <span class="model-picker-arrow">${icon('chevron')}</span>
      </button>`).join('');
    return `<div class="model-picker-vendors">
        <div class="model-picker-caption">选择厂家</div>
        ${vendorHtml}
      </div>
      <div class="model-picker-models">
        <div class="model-picker-caption">${esc(modelVendorLabel(activeVendor))}</div>
        ${modelPanelHtml(kind, activeVendor, currentModel)}
      </div>`;
  }

  function closeModelMenus(except = null) {
    document.querySelectorAll('.model-picker').forEach((picker) => {
      if (picker === except) return;
      const menu = picker.querySelector('.model-picker-menu');
      const toggle = picker.querySelector('.model-picker-toggle');
      if (menu) menu.hidden = true;
      if (toggle) toggle.setAttribute('aria-expanded', 'false');
    });
  }

  function setupModelPickers() {
    document.querySelectorAll('.model-picker').forEach((picker) => {
      const kind = picker.dataset.modelPicker;
      const input = picker.querySelector('input');
      const toggle = picker.querySelector('.model-picker-toggle');
      const menu = picker.querySelector('.model-picker-menu');
      if (!input || !toggle || !menu) return;
      let activeVendor = 'custom';

      const updateVendor = (vendorId) => {
        activeVendor = vendorId;
        menu.querySelectorAll('[data-model-vendor]').forEach((button) => {
          button.classList.toggle('active', button.dataset.modelVendor === vendorId);
        });
        const panel = menu.querySelector('.model-picker-models');
        if (panel) {
          panel.innerHTML = `<div class="model-picker-caption">${esc(modelVendorLabel(vendorId))}</div>${modelPanelHtml(kind, vendorId, input.value.trim())}`;
        }
      };

      toggle.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!menu.hidden) {
          menu.hidden = true;
          toggle.setAttribute('aria-expanded', 'false');
          return;
        }
        closeModelMenus(picker);
        const baseInput = kind === 'translate' ? fields.baseUrl : fields.reviewBaseUrl;
        activeVendor = detectModelVendor(kind, input.value.trim(), baseInput?.value.trim() || '');
        menu.innerHTML = modelMenuHtml(kind, activeVendor, input.value.trim());
        menu.hidden = false;
        toggle.setAttribute('aria-expanded', 'true');
      });

      menu.addEventListener('mouseover', (event) => {
        const vendorButton = event.target.closest('[data-model-vendor]');
        if (vendorButton) {
          const vendorId = vendorButton.dataset.modelVendor;
          if (vendorId !== activeVendor) updateVendor(vendorId);
        }
      });

      menu.addEventListener('click', (event) => {
        const modelButton = event.target.closest('[data-model-choice]');
        if (modelButton) {
          const model = modelButton.dataset.modelChoice || '';
          input.value = model;
          const baseInput = kind === 'translate' ? fields.baseUrl : fields.reviewBaseUrl;
          if (kind === 'review' && activeVendor === 'inherit') {
            if (baseInput) baseInput.value = '';
          } else if (activeVendor !== 'custom' && baseInput) {
            baseInput.value = MODEL_VENDORS[activeVendor]?.base_url || '';
          }
          menu.hidden = true;
          toggle.setAttribute('aria-expanded', 'false');
          return;
        }
        const vendorButton = event.target.closest('[data-model-vendor]');
        if (vendorButton) {
          const vendorId = vendorButton.dataset.modelVendor;
          updateVendor(vendorId);
          if (vendorId === 'custom') {
            menu.hidden = true;
            toggle.setAttribute('aria-expanded', 'false');
            input.focus();
          }
        }
      });
    });
    document.addEventListener('click', (event) => {
      if (!(event.target instanceof Element) || !event.target.closest('.model-picker')) {
        closeModelMenus();
      }
    });
  }

  function setSettingsStatus(message, type = '') {
    settingsStatus.textContent = message;
    settingsStatus.className = `modal-status ${type}`.trim();
  }

  function openSettings(note = '') {
    closeModelMenus();
    const settings = state.settings || {};
    fields.baseUrl.value = settings.base_url || MODEL_VENDORS.openai.base_url;
    fields.model.value = settings.model || MODEL_VENDORS.openai.models[0];
    fields.reviewBaseUrl.value = settings.review_base_url || '';
    fields.reviewApiKey.value = '';
    fields.reviewApiKey.placeholder = settings.review_api_key_set
      ? `已保存（${settings.review_api_key_hint}），留空保持不变`
      : '留空复用翻译 API Key';
    const reviewKeyHint = $('reviewApiKeyHint');
    if (reviewKeyHint) {
      reviewKeyHint.textContent = settings.review_api_key_set
        ? '独立 Key 只保存在本机；修改校对 Base URL 后如留空会自动清除旧 Key。'
        : '留空则复用翻译 API Key；Key 只保存在本机。';
    }
    fields.reviewModel.value = settings.review_model || '';
    fields.asrModel.value = settings.asr_model || 'whisper-1';
    fields.ocrEnabled.checked = settings.ocr_enabled !== false;
    let cookieMode = settings.cookies_mode || 'none';
    if (cookieMode === 'file' && !settings.cookies_file_exists) cookieMode = 'none';
    if (['edge', 'chrome', 'firefox'].includes(cookieMode)) cookieMode = 'managed';
    if (!['none', 'managed', 'file'].includes(cookieMode)) cookieMode = 'none';
    cookieControls.mode.value = cookieMode;
    refreshCookieControls();
    updateCaptureButton();
    fields.apiKey.value = '';
    fields.apiKey.placeholder = settings.api_key_set
      ? `已保存（${settings.api_key_hint}），留空保持不变`
      : 'sk-...';
    setSettingsStatus(note || (settings.api_key_set ? '' : '真实链接需要先配置 API；演示模式随时可用。'));
    settingsModal.hidden = false;
    document.body.classList.add('modal-open');
    startManagedStatusPolling();
    window.setTimeout(() => {
      (settings.api_key_set ? fields.model : fields.apiKey).focus();
    }, 60);
  }

  function closeSettings() {
    closeModelMenus();
    stopManagedStatusPolling();
    settingsModal.hidden = true;
    if (captureModal.hidden) document.body.classList.remove('modal-open');
    setSettingsStatus('');
  }

  async function handleSaveSettings(event) {
    event.preventDefault();
    const patch = {
      base_url: fields.baseUrl.value.trim(),
      model: fields.model.value.trim(),
      review_base_url: fields.reviewBaseUrl.value.trim(),
      review_model: fields.reviewModel.value.trim(),
      asr_model: fields.asrModel.value.trim(),
      ocr_enabled: fields.ocrEnabled.checked ? '1' : '0',
      cookies_mode: cookieControls.mode.value,
    };
    if (!patch.base_url) {
      setSettingsStatus('先填写 API Base URL。', 'error');
      fields.baseUrl.focus();
      return;
    }
    if (!patch.model) {
      setSettingsStatus('先填写翻译模型名称。', 'error');
      fields.model.focus();
      return;
    }
    if (patch.cookies_mode === 'file' && !state.settings?.cookies_file_exists) {
      setSettingsStatus('还没有导入 cookies.txt，先点“导入 cookies.txt”选择文件。', 'error');
      return;
    }
    const newKey = fields.apiKey.value.trim();
    const oldBase = String(state.settings?.base_url || '').trim().replace(/\/+$/, '');
    const newBase = patch.base_url.replace(/\/+$/, '');
    if (newKey) patch.api_key = newKey;
    else if (newBase !== oldBase && state.settings?.api_key_set) patch.clear_api_key = true;
    const newReviewKey = fields.reviewApiKey.value.trim();
    const oldReviewBase = String(state.settings?.review_base_url || '').trim().replace(/\/+$/, '');
    const newReviewBase = patch.review_base_url.replace(/\/+$/, '');
    if (newReviewKey) patch.review_api_key = newReviewKey;
    else if (newReviewBase !== oldReviewBase && state.settings?.review_api_key_set) patch.clear_review_api_key = true;
    saveSettingsBtn.disabled = true;
    setSettingsStatus('正在保存…');
    try {
      const saved = await api('/api/settings', { method: 'POST', body: patch });
      state.settings = saved;
      renderApiStatus();
      refreshCookieControls();
      setSettingsStatus('已保存。', 'success');
      toast('设置已保存', 'success');
      window.setTimeout(closeSettings, 380);
    } catch (error) {
      setSettingsStatus(error.message, 'error');
      toast(error.message, 'error');
    } finally {
      saveSettingsBtn.disabled = false;
    }
  }

  async function handleCookieUpload(event) {
    const input = event.target;
    const file = input.files && input.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setCookieStatus('cookies 文件超过 2 MB，内容可能不对。', 'error');
      input.value = '';
      return;
    }
    cookieControls.uploadBtn.classList.add('busy');
    setCookieStatus('正在导入 cookies.txt…');
    try {
      const content = await file.text();
      const saved = await api('/api/cookies', { method: 'POST', body: { filename: file.name, content } });
      state.settings = saved;
      renderApiStatus();
      cookieControls.mode.value = 'file';
      refreshCookieControls(`已导入 ${file.name} 并自动保存，可直接使用。`, 'success');
      toast('cookies.txt 已导入，不用再填路径', 'success');
    } catch (error) {
      setCookieStatus(error.message, 'error');
      toast(error.message, 'error');
    } finally {
      cookieControls.uploadBtn.classList.remove('busy');
      input.value = '';
    }
  }

  async function handleOpenLogin() {
    if (cookieControls.loginBtn.disabled) return;
    cookieControls.loginBtn.disabled = true;
    setCookieStatus('正在打开应用内登录窗口…');
    try {
      const data = await api('/api/browser-login', { method: 'POST', body: {} });
      state.settings = data.settings;
      renderApiStatus();
      cookieControls.mode.value = 'managed';
      const message = data.capture?.message
        || `已打开 ${data.label} 登录窗口：登录 YouTube 后关闭窗口，应用会自动保存登录状态。`;
      managedStatusSeen = data.capture?.updated_at || '';
      refreshCookieControls(message, 'success');
      startManagedStatusPolling();
      toast(`已打开 ${data.label} 登录窗口`, 'success');
    } catch (error) {
      setCookieStatus(error.message, 'error');
      toast(error.message, 'error');
    } finally {
      cookieControls.loginBtn.disabled = false;
    }
  }

  let managedPollTimer = null;
  let managedStatusSeen = '';

  async function pollManagedLoginStatus() {
    if (settingsModal.hidden) return;
    try {
      const status = await api('/api/browser-login/status');
      if (!status || !status.updated_at || status.updated_at === managedStatusSeen) return;
      managedStatusSeen = status.updated_at;
      if (status.state === 'waiting') {
        setCookieStatus(status.message || '等待登录窗口关闭…', '');
      } else if (status.state === 'success') {
        state.settings = await api('/api/settings');
        renderApiStatus();
        cookieControls.mode.value = state.settings.cookies_mode || 'managed';
        refreshCookieControls(status.message, 'success');
        toast(status.message || '登录状态已自动保存', 'success');
        stopManagedStatusPolling();
      } else if (status.state === 'error') {
        setCookieStatus(status.message, 'error');
        toast(status.message, 'error');
        stopManagedStatusPolling();
      }
    } catch (error) {
      // The settings modal can stay open while the local server restarts.
    }
  }

  function startManagedStatusPolling() {
    if (managedPollTimer) return;
    pollManagedLoginStatus();
    managedPollTimer = window.setInterval(pollManagedLoginStatus, 2000);
  }

  function stopManagedStatusPolling() {
    if (!managedPollTimer) return;
    window.clearInterval(managedPollTimer);
    managedPollTimer = null;
  }

  async function handleRemoveCookies() {
    cookieControls.removeBtn.disabled = true;
    try {
      const saved = await api('/api/cookies', { method: 'DELETE' });
      state.settings = saved;
      renderApiStatus();
      cookieControls.mode.value = 'none';
      refreshCookieControls('Cookies 已移除。');
      toast('Cookies 设置已移除', 'success');
    } catch (error) {
      setCookieStatus(error.message, 'error');
      toast(error.message, 'error');
    } finally {
      cookieControls.removeBtn.disabled = false;
    }
  }

  // ------------------------------------------------------------------
  // Starting jobs
  // ------------------------------------------------------------------

  const ALLOWED_LOCAL_EXTS = new Set([
    '.mp4', '.m4v', '.mkv', '.mov', '.webm', '.avi', '.ts', '.flv',
    '.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg', '.opus',
  ]);
  const MAX_LOCAL_BYTES = 5 * 1024 * 1024 * 1024;

  function formatBytes(bytes) {
    const value = Number(bytes) || 0;
    if (value >= 1024 * 1024 * 1024) return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
    if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
    if (value >= 1024) return `${Math.round(value / 1024)} KB`;
    return `${value} B`;
  }

  function setUploadStatus(message, type = '', percent = null) {
    uploadStatus.textContent = message || '';
    uploadStatus.className = `upload-status ${type}`.trim();
    if (percent === null || percent === undefined) {
      uploadProgress.hidden = true;
      uploadProgressBar.style.width = '0%';
    } else {
      uploadProgress.hidden = false;
      uploadProgressBar.style.width = `${Math.max(0, Math.min(100, percent))}%`;
    }
  }

  function updateLocalFileUI() {
    const file = state.localFile;
    if (!file) {
      localFileTitle.textContent = '拖入视频，或点击选择文件';
      localFileMeta.textContent = '支持 MP4 / MKV / MOV / WebM / MP3 / WAV，最大 5GB';
      clearLocalFileBtn.hidden = true;
      return;
    }
    localFileTitle.textContent = file.name;
    localFileMeta.textContent = `${formatBytes(file.size)} · 点击可更换文件`;
    clearLocalFileBtn.hidden = false;
  }

  function setLocalFile(file) {
    if (!file) return;
    const extMatch = file.name.match(/\.[^.]+$/);
    const ext = extMatch ? extMatch[0].toLowerCase() : '';
    if (!ALLOWED_LOCAL_EXTS.has(ext)) {
      toast('这种本地文件格式暂未支持，请选择常见视频或音频文件。', 'error');
      return;
    }
    if (file.size > MAX_LOCAL_BYTES) {
      toast('本地视频超过 5 GB 上限。', 'error');
      return;
    }
    state.localFile = file;
    updateLocalFileUI();
    setUploadStatus('');
    if (state.sourceMode !== 'local') setSourceMode('local');
  }

  function clearLocalFile() {
    state.localFile = null;
    localFileInput.value = '';
    updateLocalFileUI();
    setUploadStatus('');
  }

  function setSourceMode(mode) {
    state.sourceMode = mode === 'local' ? 'local' : 'url';
    const isLocal = state.sourceMode === 'local';
    sourceUrlTab.classList.toggle('active', !isLocal);
    sourceLocalTab.classList.toggle('active', isLocal);
    sourceUrlTab.setAttribute('aria-selected', isLocal ? 'false' : 'true');
    sourceLocalTab.setAttribute('aria-selected', isLocal ? 'true' : 'false');
    urlSourcePanel.hidden = isLocal;
    localSourcePanel.hidden = !isLocal;
    if (quickModeInput) {
      quickModeInput.disabled = isLocal;
      if (isLocal) quickModeInput.checked = false;
    }
    if (!state.starting) startBtnText.textContent = '开始汉化';
  }

  function uploadLocalFile(file, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/uploads');
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
      };
      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText || 'null'); } catch (error) { data = null; }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data);
          return;
        }
        let detail = data && (data.detail || data.message);
        if (Array.isArray(detail)) detail = detail.map((item) => item.msg || JSON.stringify(item)).join('；');
        reject(new Error(detail || `上传失败（HTTP ${xhr.status}）`));
      };
      xhr.onerror = () => reject(new Error('上传失败，请确认本地服务仍在运行'));
      const form = new FormData();
      form.append('file', file, file.name);
      xhr.send(form);
    });
  }

  async function submitLocalJob() {
    if (state.starting) return;
    if (!state.localFile) {
      toast('先选择一个本地视频或音频文件。', 'error');
      localFileInput.click();
      return;
    }
    if (!state.settings?.configured) {
      toast('还没有配置模型 API。可以先看演示，或者现在配置。', 'error');
      openSettings('配置 API 后即可翻译本地视频。');
      return;
    }
    const file = state.localFile;
    setStarting(true);
    setUploadStatus('正在准备上传…', '', 0);
    startBtnText.textContent = '上传中…';
    try {
      const uploaded = await uploadLocalFile(file, (percent) => {
        state.uploadProgress = percent;
        setUploadStatus(`正在上传 ${percent}%`, '', percent);
        startBtnText.textContent = `上传中 ${percent}%`;
      });
      setUploadStatus('上传完成，正在启动 AI 流水线…', 'success', 100);
      startBtnText.textContent = '正在处理…';
      const job = await api('/api/jobs', {
        method: 'POST',
        body: {
          upload_id: uploaded.upload_id,
          style_preset: styleSelect.value,
          limit_seconds: firstTwoMinutesInput?.checked ? 120 : 0,
        },
      });
      state.activeTab = 'script';
      state.localFile = null;
      localFileInput.value = '';
      updateLocalFileUI();
      setUploadStatus('');
      attachJob(job);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      setUploadStatus(error.message, 'error');
      toast(error.message, 'error');
      if (/API|模型|Key/i.test(error.message)) openSettings(error.message);
    } finally {
      setStarting(false);
    }
  }

  function setStarting(busy) {
    state.starting = busy;
    startBtn.disabled = busy;
    demoBtn.disabled = busy;
    sourceUrlTab.disabled = busy;
    sourceLocalTab.disabled = busy;
    localDropzone.classList.toggle('disabled', busy);
    startBtnText.textContent = busy ? '正在处理…' : '开始汉化';
  }

  async function submitJob(payload) {
    if (state.starting) return;
    setStarting(true);
    try {
      const job = await api('/api/jobs', { method: 'POST', body: payload });
      state.activeTab = 'script';
      attachJob(job);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      toast(error.message, 'error');
      if (!payload.demo && /API|模型|Key/i.test(error.message)) {
        openSettings(error.message);
      }
    } finally {
      setStarting(false);
    }
  }

  function startDemo() {
    return submitJob({ url: '', demo: true, style_preset: styleSelect.value });
  }

  // ------------------------------------------------------------------
  // Manual transcript editing
  // ------------------------------------------------------------------

  function findUnitRow(unitId) {
    return Array.from(document.querySelectorAll('[data-unit-row]'))
      .find((row) => row.dataset.unitRow === unitId) || null;
  }

  function openUnitEditor(unitId) {
    const row = findUnitRow(unitId);
    if (!row) return;
    const view = row.querySelector('[data-unit-translation]');
    const editor = row.querySelector('[data-unit-editor]');
    if (!view || !editor) return;
    view.hidden = true;
    editor.hidden = false;
    const textarea = editor.querySelector('.unit-textarea');
    if (textarea) {
      textarea.focus();
      textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    }
  }

  function closeUnitEditor(unitId) {
    const row = findUnitRow(unitId);
    if (!row) return;
    const view = row.querySelector('[data-unit-translation]');
    const editor = row.querySelector('[data-unit-editor]');
    if (!view || !editor) return;
    editor.hidden = true;
    view.hidden = false;
    const textarea = editor.querySelector('.unit-textarea');
    if (textarea) textarea.value = view.textContent || '';
  }

  async function saveUnitEdit(unitId, button) {
    const row = findUnitRow(unitId);
    if (!row || !state.job) return;
    const textarea = row.querySelector('.unit-textarea');
    const text = textarea ? textarea.value.trim() : '';
    if (!text) {
      toast('译文不能为空，先输入要修改的内容。', 'error');
      if (textarea) textarea.focus();
      return;
    }
    if (button) button.disabled = true;
    const resumeTime = state.player.t;
    try {
      const updated = await api(`/api/jobs/${state.job.id}/units/${encodeURIComponent(unitId)}`, {
        method: 'POST',
        body: { translation: text },
      });
      applyRefreshedJob(updated, resumeTime, true);
      toast('译文已更新，时间轴、字幕导出和配字幕视频会使用新译文。', 'success');
    } catch (error) {
      if (button) button.disabled = false;
      toast(error.message, 'error');
    }
  }

  // ------------------------------------------------------------------
  // Burned video export
  // ------------------------------------------------------------------

  function setRenderModalVisible(visible) {
    renderModal.hidden = !visible;
    if (visible) {
      renderModal.classList.add('open');
      document.body.classList.add('modal-open');
    } else {
      renderModal.classList.remove('open');
      if (captureModal.hidden && settingsModal.hidden) {
        document.body.classList.remove('modal-open');
      }
    }
  }

  function stopRenderPolling() {
    if (state.render.timer) {
      clearTimeout(state.render.timer);
      state.render.timer = null;
    }
  }

  function closeRenderModal() {
    stopRenderPolling();
    setRenderModalVisible(false);
  }

  function scheduleRenderPoll(jobId) {
    stopRenderPolling();
    state.render.timer = setTimeout(async () => {
      if (renderModal.hidden || !state.job || state.job.id !== jobId) return;
      try {
        const status = await api(`/api/jobs/${jobId}/render-video/status`);
        if (!state.job || state.job.id !== jobId) return;
        updateRenderModal(status);
      } catch (error) {
        showRenderError(error.message);
      }
    }, 900);
  }

  function showRenderError(message) {
    stopRenderPolling();
    if (!renderTitle) return;
    renderTitle.textContent = '视频生成失败';
    renderText.textContent = '当前字幕仍然可以正常导出为 SRT / ASS，稍后可以重新尝试生成视频。';
    renderProgressBar.style.width = '0%';
    renderPercent.textContent = '—';
    renderStatus.textContent = message || '渲染失败';
    renderDownloadBtn.hidden = true;
    renderCloseBtn.textContent = '关闭';
  }

  function updateRenderModal(status) {
    if (!renderTitle) return;
    const kind = status.kind || state.render.kind || 'zh';
    const kindLabel = kind === 'bilingual' ? '中文 + 原文双语' : '中文字幕';
    renderText.textContent = `把当前${kindLabel}字幕烧录进原视频，生成 MP4 文件。`;
    if (status.status === 'done') {
      stopRenderPolling();
      renderTitle.textContent = '配字幕视频已生成';
      renderText.textContent = '视频已经合成完成，可以直接下载 MP4。';
      renderProgressBar.style.width = '100%';
      renderPercent.textContent = '100%';
      renderStatus.textContent = status.message || '视频已生成，可以下载。';
      renderDownloadBtn.href = status.download_url || '#';
      renderDownloadBtn.hidden = false;
      renderCloseBtn.textContent = '关闭';
    } else if (status.status === 'error') {
      stopRenderPolling();
      renderTitle.textContent = '视频生成失败';
      renderText.textContent = '当前字幕仍然可以正常导出为 SRT / ASS，稍后可以重新尝试生成视频。';
      renderProgressBar.style.width = '0%';
      renderPercent.textContent = '—';
      renderStatus.textContent = status.message || '渲染失败';
      renderDownloadBtn.hidden = true;
      renderCloseBtn.textContent = '关闭';
    } else if (status.status === 'rendering') {
      const progress = Math.max(0, Math.min(99, Number(status.progress) || 0));
      renderTitle.textContent = '正在生成配字幕视频';
      renderProgressBar.style.width = `${progress}%`;
      renderPercent.textContent = `${progress}%`;
      renderStatus.textContent = status.message || '正在合成配字幕视频…';
      renderDownloadBtn.hidden = true;
      renderCloseBtn.textContent = '后台继续';
      if (state.job && state.job.id === state.render.jobId) scheduleRenderPoll(state.render.jobId);
    } else {
      renderStatus.textContent = status.message || '还没有开始生成视频';
      renderDownloadBtn.hidden = true;
    }
  }

  async function handleVideoExport(kind) {
    if (!state.job || state.job.status !== 'done') return;
    const label = kind === 'bilingual' ? '导出双语视频' : '导出配字幕视频';
    const allowed = await confirmQaBeforeExport(label);
    if (!allowed) return;
    const jobId = state.job.id;
    state.render.kind = kind;
    state.render.jobId = jobId;
    stopRenderPolling();
    renderTitle.textContent = '正在准备视频';
    renderText.textContent = '正在把当前字幕样式和译文交给渲染器…';
    renderProgressBar.style.width = '0%';
    renderPercent.textContent = '0%';
    renderStatus.textContent = '正在提交渲染任务…';
    renderDownloadBtn.hidden = true;
    renderCloseBtn.textContent = '后台继续';
    setRenderModalVisible(true);
    try {
      const status = await api(`/api/jobs/${jobId}/render-video`, {
        method: 'POST',
        body: { kind },
      });
      if (!state.job || state.job.id !== jobId) return;
      updateRenderModal(status);
    } catch (error) {
      showRenderError(error.message);
      toast(error.message, 'error');
    }
  }

  // ------------------------------------------------------------------
  // QA export gate and quick fixes
  // ------------------------------------------------------------------

  function setQaConfirmVisible(visible) {
    qaConfirmModal.hidden = !visible;
    if (visible) {
      qaConfirmModal.classList.add('open');
      document.body.classList.add('modal-open');
    } else {
      qaConfirmModal.classList.remove('open');
      if (captureModal.hidden && settingsModal.hidden && renderModal.hidden) {
        document.body.classList.remove('modal-open');
      }
    }
  }

  function settleQaConfirm(proceed) {
    const pending = state.qaConfirm;
    state.qaConfirm = null;
    setQaConfirmVisible(false);
    if (pending) pending.resolve(Boolean(proceed));
  }

  function openQaConfirm(label, warningCount) {
    return new Promise((resolve) => {
      state.qaConfirm = { resolve };
      qaConfirmTitle.textContent = `${label}前有可读性警告`;
      qaConfirmText.textContent = `质量检查还有 ${warningCount} 条语速/时长提示。继续导出会保留这些问题；可以先返回检查并一键延长短字幕。`;
      setQaConfirmVisible(true);
      qaConfirmCancelBtn.focus();
    });
  }

  async function confirmQaBeforeExport(label) {
    const result = state.job?.result;
    if (!result || result.demo) return true;
    const qa = result.qa || {};
    const checks = Array.isArray(qa.checks) ? qa.checks : [];
    const hardChecks = checks.filter(
      (check) => ['timeline', 'empty', 'line_width'].includes(check.key) && !check.passed,
    );
    if (qa.passed === false || qa.hard_pass === false || hardChecks.length) {
      const detail = hardChecks.length
        ? hardChecks.map((check) => `${check.label}：${check.detail || ''}`).join('；')
        : '存在硬错误';
      toast(`质量检查还有硬错误：${detail}。先修复再导出。`, 'error');
      const firstIndex = firstQaIssueIndex(result);
      if (firstIndex >= 0) jumpToCue(firstIndex);
      else document.querySelector('.qa-card')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return false;
    }
    const warningCount = (qa.warnings || []).length
      || cueIssues(result).filter((issue) => issue.code === 'cps' || issue.code === 'duration').length;
    if (warningCount > 0) {
      const proceed = await openQaConfirm(label, warningCount);
      if (!proceed) {
        const firstIndex = firstQaIssueIndex(result, true);
        if (firstIndex >= 0) window.setTimeout(() => jumpToCue(firstIndex), 60);
        else document.querySelector('.qa-card')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      return proceed;
    }
    return true;
  }

  async function runQaFix(button) {
    if (!state.job || state.job.status !== 'done') return;
    const jobId = state.job.id;
    const resumeTime = state.player.t;
    const originalHtml = button.innerHTML;
    button.disabled = true;
    button.classList.add('busy');
    button.innerHTML = `${icon('refresh')}<span>正在延长…</span>`;
    try {
      const updated = await api(`/api/jobs/${jobId}/qa-fix`, { method: 'POST' });
      applyRefreshedJob(updated, resumeTime, true);
      const count = updated.result?.qa_fix?.extended_cues;
      toast(`已延长 ${count ?? 0} 条过短字幕，质量检查已更新。`, 'success');
    } catch (error) {
      button.disabled = false;
      button.classList.remove('busy');
      button.innerHTML = originalHtml;
      toast(error.message, 'error');
    }
  }

  // ------------------------------------------------------------------
  // Qwen3 forced-alignment test mode
  // ------------------------------------------------------------------

  async function runAiAlign(button) {
    if (!state.job || state.job.status !== 'done') return;
    const jobId = state.job.id;
    const resumeTime = state.player.t;
    const originalHtml = button.innerHTML;
    button.disabled = true;
    button.classList.add('busy');
    button.innerHTML = `${icon('refresh')}<span>AI 对轴中…</span>`;
    toast('AI 对轴（测试）开始：本地 Qwen3-ForcedAligner 需要加载模型，首次约十几秒到几十秒。', 'info');
    try {
      const updated = await api(`/api/jobs/${jobId}/ai-align`, { method: 'POST' });
      applyRefreshedJob(updated, resumeTime, true);
      const info = updated.result?.ai_alignment || {};
      toast(
        `AI 对轴完成：${info.aligned_units ?? 0}/${info.unit_count ?? 0} 段完成句级对齐，`
        + `${info.fallback_units ?? 0} 段保留原时间。`,
        'success',
      );
    } catch (error) {
      button.disabled = false;
      button.classList.remove('busy');
      button.innerHTML = originalHtml;
      toast(error.message, 'error');
    }
  }

  async function revertAiAlign(button) {
    if (!state.job || state.job.status !== 'done') return;
    const jobId = state.job.id;
    const resumeTime = state.player.t;
    const originalHtml = button.innerHTML;
    button.disabled = true;
    button.classList.add('busy');
    button.innerHTML = `${icon('refresh')}<span>恢复中…</span>`;
    try {
      const updated = await api(`/api/jobs/${jobId}/ai-align/revert`, { method: 'POST' });
      applyRefreshedJob(updated, resumeTime, true);
      toast('已恢复默认对轴（确定性时间分配）。', 'success');
    } catch (error) {
      button.disabled = false;
      button.classList.remove('busy');
      button.innerHTML = originalHtml;
      toast(error.message, 'error');
    }
  }

  // ------------------------------------------------------------------
  // Events + init
  // ------------------------------------------------------------------

  function handleMainClick(event) {
    const qaCue = event.target.closest('[data-qa-cue]');
    if (qaCue) {
      jumpToCue(Number(qaCue.dataset.qaCue));
      return;
    }
    const qaFix = event.target.closest('[data-qa-fix]');
    if (qaFix) {
      runQaFix(qaFix);
      return;
    }
    const zipLink = event.target.closest('[data-export-key="zip"]');
    if (zipLink) {
      event.preventDefault();
      confirmQaBeforeExport('打包导出').then((allowed) => {
        if (allowed) window.location.href = zipLink.href;
      });
      return;
    }
    const aiAlign = event.target.closest('[data-ai-align]');
    if (aiAlign) {
      runAiAlign(aiAlign);
      return;
    }
    const aiRevert = event.target.closest('[data-ai-revert]');
    if (aiRevert) {
      revertAiAlign(aiRevert);
      return;
    }
    const videoExport = event.target.closest('[data-video-export]');
    if (videoExport) {
      handleVideoExport(videoExport.dataset.videoExport);
      return;
    }
    const editButton = event.target.closest('[data-edit-unit]');
    if (editButton) {
      openUnitEditor(editButton.dataset.editUnit);
      return;
    }
    const cancelButton = event.target.closest('[data-cancel-unit]');
    if (cancelButton) {
      closeUnitEditor(cancelButton.dataset.cancelUnit);
      return;
    }
    const saveButton = event.target.closest('[data-save-unit]');
    if (saveButton) {
      saveUnitEdit(saveButton.dataset.saveUnit, saveButton);
      return;
    }
    const tab = event.target.closest('[data-tab]');
    if (tab) {
      state.activeTab = tab.dataset.tab;
      updateTabView();
      return;
    }
    const action = event.target.closest('[data-action]');
    if (!action) return;
    if (action.dataset.action === 'demo') startDemo();
    if (action.dataset.action === 'open-settings') openSettings();
  }

  function bindEvents() {
    jobForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (state.sourceMode === 'local') {
        submitLocalJob();
        return;
      }
      const url = urlInput.value.trim();
      if (!url) {
        toast('先粘贴一个视频链接，或者切换到“本地视频”选择文件。', 'error');
        urlInput.focus();
        return;
      }
      if (!state.settings?.configured) {
        toast('还没有配置模型 API。可以先看演示，或者现在配置。', 'error');
        openSettings('配置 API 后即可处理真实视频链接。');
        return;
      }
      submitJob({
        url,
        demo: false,
        style_preset: styleSelect.value,
        quick_mode: Boolean(quickModeInput?.checked),
        limit_seconds: firstTwoMinutesInput?.checked ? 120 : 0,
      });
    });
    demoBtn.addEventListener('click', startDemo);
    [sourceUrlTab, sourceLocalTab].forEach((tab) => {
      tab.addEventListener('click', () => {
        if (!state.starting) setSourceMode(tab.dataset.source);
      });
    });
    localFileInput.addEventListener('change', (event) => {
      const file = event.target.files && event.target.files[0];
      if (file) setLocalFile(file);
      event.target.value = '';
    });
    clearLocalFileBtn.addEventListener('click', clearLocalFile);
    ['dragenter', 'dragover'].forEach((name) => {
      localDropzone.addEventListener(name, (event) => {
        event.preventDefault();
        if (!state.starting) localDropzone.classList.add('dragover');
      });
    });
    ['dragleave', 'drop'].forEach((name) => {
      localDropzone.addEventListener(name, (event) => {
        event.preventDefault();
        localDropzone.classList.remove('dragover');
      });
    });
    localDropzone.addEventListener('drop', (event) => {
      if (state.starting) return;
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (file) setLocalFile(file);
    });
    urlInput.addEventListener('input', () => {
      clearUrlBtn.hidden = !urlInput.value;
      saveDraftInputs();
    });
    styleSelect.addEventListener('change', saveDraftInputs);
    clearUrlBtn.addEventListener('click', () => {
      urlInput.value = '';
      clearUrlBtn.hidden = true;
      saveDraftInputs();
      urlInput.focus();
    });
    if (themeToggleBtn) {
      themeToggleBtn.addEventListener('click', () => {
        const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
        applyTheme(next);
      });
    }
    $('settingsBtn').addEventListener('click', () => openSettings());
    apiPill.addEventListener('click', () => openSettings());
    apiCardBtn.addEventListener('click', () => openSettings());
    $('closeSettingsBtn').addEventListener('click', closeSettings);
    $('cancelSettingsBtn').addEventListener('click', closeSettings);
    settingsModal.addEventListener('click', (event) => {
      if (event.target === settingsModal) closeSettings();
    });
    cookieControls.mode.addEventListener('change', () => refreshCookieControls());
    cookieControls.loginBtn.addEventListener('click', handleOpenLogin);
    cookieControls.fileInput.addEventListener('change', handleCookieUpload);
    cookieControls.removeBtn.addEventListener('click', handleRemoveCookies);
    captureBrowserBtn.addEventListener('click', handleCaptureBrowser);
    $('captureCancelBtn').addEventListener('click', closeCaptureModal);
    captureModal.addEventListener('click', (event) => {
      if (event.target === captureModal) closeCaptureModal();
    });
    renderCloseBtn.addEventListener('click', closeRenderModal);
    renderModal.addEventListener('click', (event) => {
      if (event.target === renderModal) closeRenderModal();
    });
    qaConfirmCancelBtn.addEventListener('click', () => settleQaConfirm(false));
    qaConfirmProceedBtn.addEventListener('click', () => settleQaConfirm(true));
    qaConfirmModal.addEventListener('click', (event) => {
      if (event.target === qaConfirmModal) settleQaConfirm(false);
    });
    window.addEventListener('resize', () => {
      if ($('previewSubtitleLayer')) layoutVideoOverlay();
    });
    $('settingsForm').addEventListener('submit', handleSaveSettings);
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      if (!qaConfirmModal.hidden) settleQaConfirm(false);
      else if (!renderModal.hidden) closeRenderModal();
      else if (!captureModal.hidden) closeCaptureModal();
      else if (!settingsModal.hidden) closeSettings();
    });
    main.addEventListener('click', handleMainClick);
  }

  async function init() {
    applyTheme(window.localStorage.getItem('subtitleTheme') || 'dark');
    bindEvents();
    setupModelPickers();
    restoreDraftInputs();
    renderStages(null);
    updateCaptureButton();
    try {
      const [settings, jobs] = await Promise.all([api('/api/settings'), api('/api/jobs')]);
      state.settings = settings;
      renderApiStatus();
      const latest = (jobs.jobs || [])[0];
      if (latest) {
        if (!urlInput.value && typeof latest.url === 'string' && /^https?:\/\//i.test(latest.url)) {
          urlInput.value = latest.url;
          clearUrlBtn.hidden = false;
        }
        const job = await api(`/api/jobs/${encodeURIComponent(latest.id)}`);
        attachJob(job);
      } else {
        renderEmpty();
      }
      await checkCaptureStatusOnLoad();
    } catch (error) {
      renderEmpty();
      toast(`初始化失败：${error.message}`, 'error');
    }
  }

  init();
})();
