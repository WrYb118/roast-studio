(() => {
  'use strict';

  const D = window.DEMO_DATA || {};
  const cues = Array.isArray(D.cues) ? D.cues : [];
  const $ = (id) => document.getElementById(id);
  const shell = $('playerShell');
  const video = $('demoVideo');
  const poster = $('playerPoster');
  const overlay = $('subtitleOverlay');
  const playBtn = $('playBtn');
  const seek = $('seek');
  const currentTime = $('currentTime');
  const playerMessage = $('playerMessage');
  const scriptList = $('scriptList');
  const fontSizeInput = $('fontSize');
  const bgToggle = $('bgToggle');
  const langSwitch = $('langSwitch');
  const welcomeView = $('welcomeView');
  const runView = $('runView');
  const resultView = $('resultView');
  const startBtn = $('startBtn');
  const startBtnText = $('startBtnText');
  const welcomeStartBtn = $('welcomeStartBtn');
  const stageList = $('stageList');
  const stageCount = $('stageCount');
  const runStage = $('runStage');
  const runLogs = $('runLogs');
  const runBar = $('runBar');
  const runPercent = $('runPercent');
  const MAX_TIME = 120;

  const STAGES = [
    {
      label: '解析视频 · 获取原字幕',
      logs: ['任务开始', '本地视频：The Year the 2000s Ended - 前 2 分钟', '画面字幕预检：没有明显字幕带，跳过 OCR', '本地 Whisper 识别完成：32 条片段，按词级时间戳切分。'],
      wait: 600,
    },
    {
      label: '理解内容 · 生成风格档案',
      logs: ['内容理解完成：文化评论 / 历史解说 / 14 个术语', '风格档案：口语化、有节奏、略带论辩感'],
      wait: 550,
    },
    {
      label: 'AI 翻译',
      logs: ['MQM 权重档案：教程 / 科普 / 课程（educational）', '翻译完成：32 段', '中文自然表达润色完成：2 段调整'],
      wait: 600,
    },
    {
      label: 'MQM 诊断与修复',
      logs: ['翻译记忆：300 条高质量示例可供诊断 / 修复检索', '审校完成：诊断 0 个问题（0 个重要），定向修复 0 段，只读验收通过 0 条', 'MQM 加权：剩余加权罚分 0.0'],
      wait: 700,
    },
    {
      label: '对轴与断行',
      logs: ['对轴完成：41 条字幕（词级时间切分，每块 ≤20 字，每行 ≤18 字，最多 2 行）'],
      wait: 550,
    },
    {
      label: '质量检查',
      logs: ['人工复核分诊：强制 0 条，建议 0 条（建议上限 2 条）', '质量检查通过：时间轴无重叠 · 无空字幕 · 行宽符合限制'],
      wait: 550,
    },
    {
      label: '生成导出文件',
      logs: ['已生成 SRT、双语 SRT、VTT、ASS、双语 ASS 导出文件', '整条流水线完成，可以预览和导出了'],
      wait: 500,
    },
  ];

  const state = {
    mode: 'zh',
    fontSize: 24,
    time: 0,
    started: false,
    playing: false,
    ended: false,
    currentCueId: '',
    raf: 0,
    running: false,
  };

  const html = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));

  const fmt = (seconds) => {
    const value = Math.max(0, Number(seconds) || 0);
    const minutes = Math.floor(value / 60);
    return `${minutes}:${String(Math.floor(value % 60)).padStart(2, '0')}`;
  };

  const sleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = value;
  }

  function initMeta() {
    setText('unitCount', D.unitCount || 0);
    setText('cueCount', D.cueCount || cues.length);
    setText('glossaryCount', (D.glossary || []).length);
    setText('glossaryBadge', `${(D.glossary || []).length} 项`);
    setText('issueBadge', `${(D.issues || []).length} 项已修复`);
    const qaPassed = Boolean(D.qa && D.qa.passed);
    setText('qaStatus', qaPassed ? '通过' : '需复核');
    setText('modelName', (D.models && D.models.translate) || '—');
    setText('reviewModelName', (D.models && D.models.review) || (D.models && D.models.translate) || '—');
    setText('mqmLabel', (D.mqm && D.mqm.label) || '—');
    document.querySelectorAll('.status-badge').forEach((node) => {
      node.textContent = qaPassed ? '通过' : '需复核';
      node.style.color = qaPassed ? 'var(--success)' : 'var(--warn)';
    });
  }

  function renderGlossary() {
    const list = D.glossary || [];
    $('glossaryList').innerHTML = list.map((item) => `
      <div class="glossary-item">
        <strong>${html(item.source)} <b>→ ${html(item.target)}</b></strong>
        <span>${html(item.note || '统一译名')}</span>
      </div>`).join('') || '<div class="glossary-item">没有术语条目</div>';
  }

  function renderQA() {
    const checks = (D.qa && D.qa.checks) || [];
    $('qaList').innerHTML = checks.map((check) => `
      <div class="qa-row ${check.passed ? '' : 'warn'}">
        <i></i>
        <div>
          <strong>${html(check.label)}</strong>
          <span>${html(check.detail || '')}</span>
        </div>
      </div>`).join('') || '<div class="qa-row"><i></i><div><strong>质量检查</strong><span>没有检查记录</span></div></div>';
  }

  function renderIssues() {
    const issues = D.issues || [];
    $('issueList').innerHTML = issues.map((issue) => `
      <div class="issue-item">
        <b>${html(issue.severity || 'major')}</b> · ${html(issue.category || issue.type || '')}
        <div>${html(issue.note || '')}</div>
        ${issue.after ? `<span class="issue-fix">已修正：${html(issue.after)}</span>` : '<span class="issue-fix">已修复</span>'}
      </div>`).join('') || '<div class="issue-item">没有诊断问题</div>';
  }

  function renderScript() {
    scriptList.innerHTML = cues.map((cue, index) => `
      <button class="script-row" type="button" role="listitem" data-cue-index="${index}">
        <span class="script-time">${fmt(cue.start)}</span>
        <span class="script-text">
          <p class="script-source">${html(cue.source_text || '')}</p>
          <p class="script-zh">${html(cue.text || '')}</p>
        </span>
      </button>`).join('');
    scriptList.querySelectorAll('[data-cue-index]').forEach((row) => {
      row.addEventListener('click', () => {
        const cue = cues[Number(row.dataset.cueIndex)];
        if (cue) seekTo(cue.start);
      });
    });
  }

  function renderStages() {
    stageList.innerHTML = STAGES.map((stage, index) => `
      <li class="stage-item" data-stage="${index}">
        <span class="stage-number">${index + 1}</span>
        <span class="stage-label">${html(stage.label)}</span>
        <span class="stage-check" aria-hidden="true">✓</span>
      </li>`).join('');
    stageCount.textContent = `0 / ${STAGES.length}`;
  }

  function appendLog(line) {
    const row = document.createElement('div');
    row.className = 'run-log';
    row.innerHTML = `<span></span>${html(line)}`;
    runLogs.appendChild(row);
    runView.scrollTop = runView.scrollHeight;
  }

  function resetPlayer() {
    if (!video) return;
    video.pause();
    try { video.currentTime = 0; } catch (error) { /* no-op */ }
    state.time = 0;
    state.started = false;
    state.playing = false;
    state.ended = false;
    state.currentCueId = '';
    if (shell) shell.classList.remove('is-live', 'is-playing');
    if (poster) poster.hidden = false;
    if (overlay) {
      overlay.classList.add('is-placeholder');
      overlay.innerHTML = '<span>点击播放，字幕会叠加在视频上</span>';
    }
    if (playBtn) playBtn.setAttribute('aria-label', '播放');
    showMessage('');
    updateTimeUI();
    highlightRow('');
  }

  async function runDemo() {
    if (state.running) return;
    state.running = true;
    startBtn.disabled = true;
    startBtnText.textContent = '模拟运行中…';
    resetPlayer();
    welcomeView.hidden = true;
    resultView.hidden = true;
    runView.hidden = false;
    runLogs.innerHTML = '';
    if (runBar) runBar.style.width = '0%';
    if (runPercent) runPercent.textContent = '0%';
    renderStages();
    const rows = Array.from(stageList.querySelectorAll('[data-stage]'));

    for (let index = 0; index < STAGES.length; index += 1) {
      if (!state.running) return;
      const stage = STAGES[index];
      const row = rows[index];
      row.classList.add('active');
      runStage.textContent = stage.label;
      for (const line of stage.logs) {
        appendLog(line);
        await sleep(230);
      }
      await sleep(stage.wait);
      row.classList.remove('active');
      row.classList.add('done');
      const done = index + 1;
      stageCount.textContent = `${done} / ${STAGES.length}`;
      if (runBar) runBar.style.width = `${Math.round((done / STAGES.length) * 100)}%`;
      if (runPercent) runPercent.textContent = `${Math.round((done / STAGES.length) * 100)}%`;
    }

    await sleep(320);
    runView.hidden = true;
    resultView.hidden = false;
    state.running = false;
    startBtn.disabled = false;
    startBtnText.textContent = '重新演示';
    resetPlayer();
  }

  function currentCue() {
    return cues.find((cue) => state.time >= Number(cue.start) && state.time < Number(cue.end));
  }

  function highlightRow(id) {
    scriptList.querySelectorAll('.script-row.is-current').forEach((row) => row.classList.remove('is-current'));
    if (!id) return;
    const index = cues.findIndex((cue) => (cue.id || String(cue.start)) === id);
    if (index >= 0) {
      const row = scriptList.querySelector(`[data-cue-index="${index}"]`);
      if (row) row.classList.add('is-current');
    }
  }

  function renderOverlay() {
    if (!state.started) return;
    const cue = currentCue();
    if (!cue) {
      state.currentCueId = '';
      overlay.classList.add('is-placeholder');
      overlay.innerHTML = '<span>· · ·</span>';
      highlightRow('');
      return;
    }
    state.currentCueId = cue.id || String(cue.start);
    overlay.classList.remove('is-placeholder');
    const source = state.mode === 'bilingual'
      ? `<div class="sub-source">${html(cue.source_text || '')}</div>` : '';
    overlay.innerHTML = `${source}<div class="sub-zh">${html(cue.text || '')}</div>`;
    highlightRow(state.currentCueId);
  }

  function updateTimeUI() {
    if (currentTime) currentTime.textContent = fmt(state.time);
    if (seek) seek.value = String(Math.min(MAX_TIME, state.time));
  }

  function applySubtitleStyle() {
    if (!overlay) return;
    overlay.style.setProperty('--sub-size', `${state.fontSize}px`);
    overlay.style.setProperty('--sub-bg', bgToggle && bgToggle.checked ? 'rgba(0,0,0,.58)' : 'transparent');
  }

  function showMessage(message) {
    if (!playerMessage) return;
    playerMessage.hidden = !message;
    playerMessage.textContent = message || '';
  }

  function hidePoster() {
    if (poster) poster.hidden = true;
    state.started = true;
    if (shell) shell.classList.add('is-live');
    applySubtitleStyle();
    renderOverlay();
  }

  function setPlaying(playing) {
    state.playing = playing;
    if (shell) shell.classList.toggle('is-playing', playing);
    if (playBtn) playBtn.setAttribute('aria-label', playing ? '暂停' : '播放');
  }

  function startTicker() {
    if (state.raf) return;
    const tick = () => {
      state.raf = 0;
      if (!state.playing) return;
      syncTime();
      if (state.playing) state.raf = requestAnimationFrame(tick);
    };
    state.raf = requestAnimationFrame(tick);
  }

  function syncTime() {
    if (!video) return;
    const t = Number(video.currentTime || 0);
    if (t >= MAX_TIME || video.ended) {
      state.time = MAX_TIME;
      state.ended = true;
      setPlaying(false);
      showMessage('前 2 分钟测试结束。点击播放可从头重看。');
      updateTimeUI();
      renderOverlay();
      return;
    }
    state.time = Math.max(0, t);
    state.ended = false;
    updateTimeUI();
    renderOverlay();
  }

  function seekTo(time) {
    const target = Math.max(0, Math.min(MAX_TIME, Number(time) || 0));
    state.time = target;
    state.ended = false;
    showMessage('');
    if (video) video.currentTime = target;
    hidePoster();
    updateTimeUI();
    renderOverlay();
  }

  function togglePlayback() {
    if (!video || resultView.hidden) return;
    if (state.ended || state.time >= MAX_TIME - 0.05) {
      state.ended = false;
      video.currentTime = 0;
      state.time = 0;
    }
    if (video.paused) {
      hidePoster();
      showMessage('');
      const promise = video.play();
      if (promise && typeof promise.catch === 'function') {
        promise.catch(() => showMessage('浏览器拦截了自动播放，请再点一次播放按钮。'));
      }
    } else {
      video.pause();
    }
  }

  function bindPlayer() {
    $('posterPlayBtn').addEventListener('click', (event) => {
      event.stopPropagation();
      togglePlayback();
    });
    poster.addEventListener('click', togglePlayback);
    playBtn.addEventListener('click', togglePlayback);
    seek.addEventListener('input', () => {
      state.time = Math.max(0, Math.min(MAX_TIME, Number(seek.value || 0)));
      state.ended = false;
      showMessage('');
      if (video) video.currentTime = state.time;
      if (!state.started) hidePoster();
      updateTimeUI();
      renderOverlay();
    });
    video.addEventListener('play', () => {
      hidePoster();
      showMessage('');
      setPlaying(true);
      startTicker();
    });
    video.addEventListener('pause', () => {
      setPlaying(false);
      syncTime();
    });
    video.addEventListener('timeupdate', syncTime);
    video.addEventListener('seeked', syncTime);
    video.addEventListener('loadedmetadata', () => {
      if (Number.isFinite(video.duration)) {
        seek.max = String(Math.min(MAX_TIME, video.duration));
      }
      updateTimeUI();
    });
    video.addEventListener('ended', syncTime);
    video.addEventListener('error', () => {
      showMessage('演示片段加载失败。可以点击“打开原视频”查看原视频。');
    });
  }

  function bindOptions() {
    langSwitch.addEventListener('click', (event) => {
      const button = event.target.closest('[data-mode]');
      if (!button) return;
      state.mode = button.dataset.mode;
      langSwitch.querySelectorAll('[data-mode]').forEach((item) => {
        item.classList.toggle('active', item === button);
      });
      renderOverlay();
    });
    fontSizeInput.addEventListener('input', () => {
      state.fontSize = Number(fontSizeInput.value) || 24;
      $('fontSizeValue').textContent = `${state.fontSize} px`;
      applySubtitleStyle();
    });
    bgToggle.addEventListener('change', applySubtitleStyle);
  }

  function bindSourceTabs() {
    const urlTab = $('urlSourceTab');
    const localTab = $('localSourceTab');
    if (!urlTab || !localTab) return;
    const setTab = (which) => {
      const isUrl = which === 'url';
      urlTab.classList.toggle('active', isUrl);
      localTab.classList.toggle('active', !isUrl);
      urlTab.setAttribute('aria-selected', String(isUrl));
      localTab.setAttribute('aria-selected', String(!isUrl));
      $('urlSourcePanel').hidden = !isUrl;
      $('localSourcePanel').hidden = isUrl;
    };
    urlTab.addEventListener('click', () => setTab('url'));
    localTab.addEventListener('click', () => setTab('local'));
  }

  function initTheme() {
    const button = $('themeBtn');
    const current = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    button.setAttribute('aria-label', current === 'light' ? '切换到暗色主题' : '切换到亮色主题');
    button.addEventListener('click', () => {
      const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('subtitleTheme', next); } catch (error) { /* no-op */ }
      button.setAttribute('aria-label', next === 'light' ? '切换到暗色主题' : '切换到亮色主题');
    });
  }

  initMeta();
  renderGlossary();
  renderQA();
  renderIssues();
  renderScript();
  renderStages();
  bindPlayer();
  bindOptions();
  bindSourceTabs();
  initTheme();
  applySubtitleStyle();
  updateTimeUI();
  startBtn.addEventListener('click', runDemo);
  if (welcomeStartBtn) welcomeStartBtn.addEventListener('click', runDemo);
})();
