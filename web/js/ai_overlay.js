/*!
 * AI 算法图鉴 · 应用内全屏面板（不新开标签 / 不跳页）
 * ---------------------------------------------------------------------------
 * 本地完整版（web/index.html，经 server.py 提供）与 GitHub Pages 静态版
 * （docs/index.html，由 Lead 从 web/index.html 构建）共用本文件。
 *
 * 用法：
 *   openAICodex()                 打开图鉴面板（默认首页）
 *   openAICodex('ai=GPT-破阵')    打开并深链到指定 AI（也支持 '#ai=ID' / 'ID' / '#catalog'）
 *   openAICodex({ ai: 'GPT-破阵' })
 *   closeAICodex()                关闭面板并回到原界面
 *   window.AI_CODEX_OVERLAY.getState()  调试 / 自动化测试用状态
 *
 * 设计：
 *  - 面板用同源 iframe 加载 `./ai.html?embed=1`：
 *      本地 /            → /ai.html?embed=1 → server.py 302 → /web/ai.html?embed=1
 *      本地 /web/...     → /web/ai.html?embed=1
 *      静态 docs/        → ./ai.html?embed=1（docs/ai.html）
 *    因此两种环境都能用同一相对地址，无需改构建脚本。
 *  - 打开时把 .app 设为 inert 并在 window 捕获阶段拦截游戏快捷键；iframe 内的
 *    键盘事件属于独立文档，不会冒泡到游戏。关闭后恢复焦点与原界面。
 *  - 不触碰游戏状态 / 回放进度 / 父页 location.hash；overlay 自身不产生父页历史记录。
 *  - 与图鉴页的 postMessage 协议（详见 docs/ai.html）：
 *      父→子：{type:'ai-codex-escape'} 先关详情（无详情则子页回发 close）
 *              {type:'ai-codex-open', hash:'ai=ID'} 已打开时切深链
 *              {type:'ai-codex-ping'}
 *      子→父：{type:'ai-codex-ready', ok, total}、{type:'ai-codex-state', detail}
 *              {type:'ai-codex-close'}
 */
(function () {
  'use strict';

  var OVERLAY_ID = 'aiCodexOverlay';
  var FRAME_ID = 'aiCodexFrame';
  var STYLE_ID = 'aiCodexOverlayStyle';
  var URL_BASE = './ai.html?embed=1';
  var BOOT_TIMEOUT = 12000;   /* 首次打开最长等待 */
  var LOAD_GRACE = 2200;      /* iframe load 后仍未收到 ready 的宽限 */

  var state = {
    open: false,
    ready: false,
    loaded: false,
    detail: null,
    hash: '',
    retry: 0,
    url: '',
    overlay: null,
    frame: null,
    prevFocus: null,
    bg: [],
    bootTimer: 0,
    graceTimer: 0
  };

  /* ==================== 样式（自包含，注入到 <head>） ==================== */
  var CSS = [
    'html.ai-codex-open,html.ai-codex-open body{overflow:hidden!important}',
    '#' + OVERLAY_ID + '{position:fixed;left:0;top:0;right:0;bottom:0;z-index:2147483000;display:flex;flex-direction:column;height:100vh;height:100dvh;background:radial-gradient(900px 420px at 50% -10%,rgba(255,184,77,.08),transparent 70%),#050a11;color:#e9f1f6;font-family:"Microsoft YaHei","PingFang SC","Noto Sans SC",system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased;overscroll-behavior:contain}',
    '#' + OVERLAY_ID + '[hidden]{display:none!important}',
    '#' + OVERLAY_ID + ' *{box-sizing:border-box}',
    '#' + OVERLAY_ID + ' button{font-family:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}',
    '.ai-codex-top{flex:none;display:flex;align-items:center;gap:10px;min-height:50px;padding:8px 14px;padding-top:calc(8px + env(safe-area-inset-top,0px));background:linear-gradient(180deg,rgba(10,19,29,.98),rgba(5,10,17,.96));border-bottom:1px solid rgba(99,230,255,.15);box-shadow:0 10px 30px rgba(0,0,0,.42);position:relative;z-index:5}',
    '.ai-codex-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;flex:none;border:1px solid #2d485e;background:rgba(14,27,41,.9);color:#d9e9f2;padding:8px 12px;border-radius:9px;font-size:12.5px;font-weight:700;line-height:1.2;letter-spacing:.2px;white-space:nowrap;transition:background .15s,border-color .15s,color .15s,transform .12s}',
    '.ai-codex-btn:hover{background:#173046;border-color:#4d7896;color:#fff}',
    '.ai-codex-btn:active{transform:translateY(1px)}',
    '.ai-codex-btn:focus-visible{outline:2px solid #63e6ff;outline-offset:2px}',
    '.ai-codex-back{color:#ffe2a6;border-color:rgba(255,192,92,.44);background:rgba(255,192,92,.08)}',
    '.ai-codex-back:hover{color:#fff;border-color:#ffd27a;background:rgba(255,192,92,.17)}',
    '.ai-codex-close{color:#d6e6f0}',
    '.ai-codex-close:hover{color:#fff;border-color:rgba(255,120,104,.72);background:rgba(255,107,92,.16)}',
    '.ai-codex-title{flex:1;min-width:0;display:flex;align-items:center;justify-content:center;gap:8px;font-size:15px;font-weight:900;letter-spacing:.4px;color:#f2f8fb;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.ai-codex-ico{flex:none;font-size:15px;line-height:1;filter:drop-shadow(0 0 8px rgba(255,184,77,.5))}',
    '.ai-codex-sub{font:700 9.5px/1 Consolas,"Courier New",monospace;letter-spacing:1.1px;color:#7f9cb0;font-weight:700;overflow:hidden;text-overflow:ellipsis}',
    '.ai-codex-stage{position:relative;flex:1;min-height:0;background:#050a11;overflow:hidden}',
    '.ai-codex-frame{position:absolute;inset:0;width:100%;height:100%;border:0;display:block;background:#050a11}',
    '.ai-codex-loader{position:absolute;inset:0;z-index:3;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;background:radial-gradient(700px 360px at 50% 42%,rgba(30,62,88,.36),transparent 72%),#050a11;color:#b9cddb;font-size:13px;font-weight:700;letter-spacing:.4px;text-align:center;padding:24px}',
    '.ai-codex-loader[hidden],.ai-codex-error[hidden]{display:none!important}',
    '.ai-codex-spinner{width:36px;height:36px;border-radius:50%;border:3px solid rgba(99,230,255,.16);border-top-color:#ffb84d;border-right-color:rgba(255,184,77,.45);animation:aiCodexSpin .8s linear infinite}',
    '.ai-codex-loader small{font:700 9.5px/1.8 Consolas,"Courier New",monospace;letter-spacing:1.2px;color:#647c91}',
    '.ai-codex-error{position:absolute;inset:0;z-index:4;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:radial-gradient(700px 360px at 50% 42%,rgba(60,34,20,.4),transparent 72%),#050a11;text-align:center;padding:26px}',
    '.ai-codex-error-ico{font-size:34px;line-height:1;filter:grayscale(.12)}',
    '.ai-codex-error-title{font-size:18px;font-weight:900;color:#f2f8fb;letter-spacing:.3px}',
    '.ai-codex-error-msg{max-width:560px;font-size:12.5px;line-height:1.85;color:#a9c0d1;overflow-wrap:anywhere}',
    '.ai-codex-error-actions{display:flex;gap:9px;flex-wrap:wrap;justify-content:center;margin-top:8px}',
    '.ai-codex-retry{color:#231807;border-color:#ffc85a;background:linear-gradient(110deg,#ffd778,#ffa533);font-weight:900;box-shadow:0 6px 22px rgba(255,168,48,.24)}',
    '.ai-codex-retry:hover{color:#231807;border-color:#ffd27a;background:linear-gradient(110deg,#ffd778,#ffa533);filter:brightness(1.07)}',
    '@keyframes aiCodexSpin{to{transform:rotate(360deg)}}',
    '@media(max-width:640px){',
    '  .ai-codex-top{min-height:52px;padding:6px 8px;padding-top:calc(6px + env(safe-area-inset-top,0px));gap:6px}',
    '  .ai-codex-btn{padding:10px 10px;font-size:12px;border-radius:8px;min-height:38px}',
    '  .ai-codex-title{font-size:13.5px;gap:5px}',
    '  .ai-codex-sub{display:none}',
    '  .ai-codex-error-title{font-size:16px}',
    '  .ai-codex-error-msg{font-size:12px}',
    '}',
    '@media(max-width:359px){.ai-codex-ico{display:none}}',
    '@media(prefers-reduced-motion:reduce){.ai-codex-spinner{animation:none}}'
  ].join('\n');

  var MARKUP = [
    '<div id="' + OVERLAY_ID + '" class="ai-codex-overlay" role="dialog" aria-modal="true" aria-labelledby="aiCodexTitle" hidden>',
    '  <div class="ai-codex-top">',
    '    <button type="button" class="ai-codex-btn ai-codex-back" id="aiCodexBack" title="关闭图鉴并返回游戏（Esc）">← 返回游戏</button>',
    '    <div class="ai-codex-title" id="aiCodexTitle"><span class="ai-codex-ico" aria-hidden="true">🧠</span><span>AI 算法图鉴</span><span class="ai-codex-sub">64 个 AI · 实现 / 能力 / 情境响应 / 段位</span></div>',
    '    <button type="button" class="ai-codex-btn ai-codex-close" id="aiCodexClose" aria-label="关闭 AI 算法图鉴" title="关闭（Esc）">✕ 关闭</button>',
    '  </div>',
    '  <div class="ai-codex-stage" id="aiCodexStage" aria-busy="true">',
    '    <div class="ai-codex-loader" id="aiCodexLoader" role="status" aria-live="polite"><span class="ai-codex-spinner" aria-hidden="true"></span><span>正在打开 AI 算法图鉴…</span><small>ALGORITHM CODEX · LOADING</small></div>',
    '    <div class="ai-codex-error" id="aiCodexError" role="alert" hidden>',
    '      <div class="ai-codex-error-ico" aria-hidden="true">🛰</div>',
    '      <div class="ai-codex-error-title">图鉴面板未能打开</div>',
    '      <div class="ai-codex-error-msg" id="aiCodexErrorMsg">请检查本地服务是否正在运行，然后重试。</div>',
    '      <div class="ai-codex-error-actions">',
    '        <button type="button" class="ai-codex-btn ai-codex-retry" id="aiCodexRetry">↻ 重试</button>',
    '        <button type="button" class="ai-codex-btn" id="aiCodexErrClose">返回游戏</button>',
    '      </div>',
    '    </div>',
    '  </div>',
    '</div>'
  ].join('\n');

  /* ==================== 小工具 ==================== */
  function $(id) { return document.getElementById(id); }
  function nowOrigin() {
    try { return (location.origin && location.origin !== 'null') ? location.origin : 'null'; } catch (e) { return 'null'; }
  }
  function sameOrigin(origin) {
    return (origin === location.origin) || (origin === 'null' && location.origin === 'null');
  }
  function injectStyles() {
    if ($(STYLE_ID)) return;
    var st = document.createElement('style');
    st.id = STYLE_ID;
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }
  function buildUrl(hash, retry) {
    var url = URL_BASE;
    if (retry) url += '&_r=' + retry;
    if (hash) url += hash;
    return url;
  }
  /**
   * 归一化深链参数：
   *   'ai=GPT-破阵' / '#ai=GPT-破阵' → '#ai=GPT-破阵'
   *   'GPT-破阵'                    → '#ai=GPT-%E7%A0%B4%E9%98%B5'
   *   '#catalog' / '#tiers'         → 原样作为锚点（需带 #）
   */
  function normalizeHash(hash) {
    if (hash == null) return '';
    if (typeof hash === 'object') {
      if (typeof hash.hash === 'string') return normalizeHash(hash.hash);
      if (hash.ai != null) return '#ai=' + encodeURIComponent(String(hash.ai));
      if (hash.id != null) return '#ai=' + encodeURIComponent(String(hash.id));
      return '';
    }
    var raw = String(hash).trim();
    if (!raw) return '';
    var isAnchor = raw.charAt(0) === '#';
    var s = isAnchor ? raw.slice(1) : raw;
    if (!s) return '';
    if (/^ai=/.test(s)) return '#' + s;
    if (isAnchor) return '#' + s;
    return '#ai=' + encodeURIComponent(s);
  }
  function clearTimers() {
    if (state.bootTimer) { clearTimeout(state.bootTimer); state.bootTimer = 0; }
    if (state.graceTimer) { clearTimeout(state.graceTimer); state.graceTimer = 0; }
  }

  /* ==================== overlay DOM & 事件 ==================== */
  function ensureOverlay() {
    if (state.overlay && state.overlay.parentNode) return state.overlay;
    injectStyles();
    if (!$(OVERLAY_ID)) {
      var host = document.createElement('div');
      host.innerHTML = MARKUP;
      document.body.appendChild(host.firstElementChild || host.firstChild);
    }
    state.overlay = $(OVERLAY_ID);
    bindOverlayEvents();
    return state.overlay;
  }

  function bindOverlayEvents() {
    var ov = state.overlay;
    if (!ov || ov.getAttribute('data-ai-codex-bound') === '1') return;
    ov.setAttribute('data-ai-codex-bound', '1');
    var back = $('aiCodexBack'), close = $('aiCodexClose');
    var retry = $('aiCodexRetry'), errClose = $('aiCodexErrClose');
    if (back) back.addEventListener('click', function () { closeAICodex(); });
    if (close) close.addEventListener('click', function () { closeAICodex(); });
    if (retry) retry.addEventListener('click', function () { retryLoad(); });
    if (errClose) errClose.addEventListener('click', function () { closeAICodex(); });
    /* 点击面板外露的背景区域关闭（全屏时一般不可见，保留兜底） */
    ov.addEventListener('click', function (e) { if (e.target === ov) closeAICodex(); });
  }

  /* ==================== iframe 管理 ==================== */
  function removeFrame() {
    var f = state.frame;
    state.frame = null;
    if (!f) return;
    try { f.removeEventListener('load', onFrameLoad); } catch (e) {}
    try { f.removeEventListener('error', onFrameError); } catch (e2) {}
    try { if (f.parentNode) f.parentNode.removeChild(f); } catch (e3) {}
  }

  function loadFrame() {
    var stage = $('aiCodexStage');
    if (!stage) return;
    removeFrame();
    clearTimers();
    state.ready = false;
    state.loaded = false;
    state.detail = null;
    showLoader();
    hideError();
    stage.setAttribute('aria-busy', 'true');

    var url = buildUrl(state.hash, state.retry);
    state.url = url;
    var f = document.createElement('iframe');
    f.id = FRAME_ID;
    f.className = 'ai-codex-frame';
    f.title = 'AI 算法图鉴';
    /* 同源 + 脚本即可：允许图鉴页运行脚本、history/hash 深链与 postMessage；不开弹窗/顶层跳转 */
    f.setAttribute('sandbox', 'allow-same-origin allow-scripts');
    f.setAttribute('referrerpolicy', 'same-origin');
    f.addEventListener('load', onFrameLoad);
    f.addEventListener('error', onFrameError);
    state.frame = f;
    f.src = url;
    stage.insertBefore(f, stage.firstChild);

    state.bootTimer = setTimeout(function () {
      if (state.open && !state.ready) {
        showError('图鉴面板加载超时（' + Math.round(BOOT_TIMEOUT / 1000) + ' 秒）。请确认本地服务已启动（python server.py），或点击重试。');
      }
    }, BOOT_TIMEOUT);
  }

  function onFrameLoad() {
    if (!state.open || !state.frame) return;
    state.loaded = true;
    if (state.ready) return;
    if (state.graceTimer) { clearTimeout(state.graceTimer); state.graceTimer = 0; }
    state.graceTimer = setTimeout(function () {
      if (state.open && !state.ready) {
        showError('图鉴页面已加载，但未收到就绪信号（可能被旧缓存或代理拦截）。请点击重试，或强刷页面（Ctrl+F5）。');
      }
    }, LOAD_GRACE);
  }

  function onFrameError() {
    if (!state.open || !state.frame) return;
    showError('图鉴页面加载失败。请确认本地服务正在运行（python server.py），或检查网络后重试。');
  }

  function postToFrame(msg) {
    if (!state.frame || !state.frame.contentWindow) return;
    try { state.frame.contentWindow.postMessage(msg, '*'); } catch (e) {}
  }

  function handleEscape() {
    if (state.ready && state.frame && state.frame.contentWindow) {
      /* 先让图鉴页处理 Esc：详情开着 → 只关详情；无详情 → 图鉴页回发 ai-codex-close */
      postToFrame({ type: 'ai-codex-escape' });
    } else {
      closeAICodex();
    }
  }

  function onMessage(e) {
    if (!state.open || !state.frame || !state.frame.contentWindow) return;
    if (e.source !== state.frame.contentWindow) return;
    if (!sameOrigin(e.origin)) return;
    var d = e.data;
    if (!d || typeof d !== 'object') return;
    if (d.type === 'ai-codex-ready') onFrameReady(d);
    else if (d.type === 'ai-codex-state') state.detail = d.detail ? String(d.detail) : null;
    else if (d.type === 'ai-codex-close') closeAICodex();
  }

  function onFrameReady(d) {
    if (!state.open) return;
    state.ready = true;
    state.loaded = true;
    state.detail = (d && d.detail) ? String(d.detail) : null;
    clearTimers();
    hideLoader();
    hideError();
    var stage = $('aiCodexStage');
    if (stage) stage.setAttribute('aria-busy', 'false');
    focusFrame();
  }

  function focusFrame() {
    if (!state.open || !state.frame) return;
    try { state.frame.focus({ preventScroll: true }); }
    catch (e) { try { state.frame.focus(); } catch (e2) {} }
  }

  /* ==================== 加载 / 错误 UI ==================== */
  function showLoader() {
    var l = $('aiCodexLoader');
    if (l) l.hidden = false;
  }
  function hideLoader() {
    var l = $('aiCodexLoader');
    if (l) l.hidden = true;
  }
  function showError(msg) {
    if (!state.open) return;
    clearTimers();
    hideLoader();
    state.ready = false;
    var err = $('aiCodexError'), m = $('aiCodexErrorMsg');
    if (m) m.textContent = msg || '请稍后重试。';
    if (err) err.hidden = false;
    var stage = $('aiCodexStage');
    if (stage) stage.setAttribute('aria-busy', 'false');
    try { var r = $('aiCodexRetry'); if (r) r.focus({ preventScroll: true }); } catch (e) {}
  }
  function hideError() {
    var err = $('aiCodexError');
    if (err) err.hidden = true;
  }
  function retryLoad() {
    if (!state.open) return;
    state.retry += 1;
    loadFrame();
    var stage = $('aiCodexStage');
    if (stage) stage.setAttribute('aria-busy', 'true');
  }

  /* ==================== 背景锁定 / 焦点管理 ==================== */
  function lockBackground() {
    /* 游戏界面分布在 .app（顶栏/作战室/棋盘/弹窗）与 #front（主菜单，位于 .app 之外）；
       主菜单打开时 render3d 已把 .app 设为 inert，因此要逐元素记录原状态并在关闭时还原。 */
    var nodes = [document.querySelector('.app'), document.getElementById('front')];
    state.bg = [];
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el) continue;
      state.bg.push({ el: el, inert: !!el.inert, aria: el.getAttribute('aria-hidden') });
      try { el.inert = true; } catch (e) { el.setAttribute('inert', ''); }
      el.setAttribute('aria-hidden', 'true');
    }
    document.documentElement.classList.add('ai-codex-open');
  }
  function unlockBackground() {
    var list = state.bg || [];
    state.bg = [];
    for (var i = 0; i < list.length; i++) {
      var rec = list[i];
      var el = rec && rec.el;
      if (!el) continue;
      if (!rec.inert) {
        try { el.inert = false; } catch (e) {}
        if (el.hasAttribute('inert')) el.removeAttribute('inert');
      }
      if (rec.aria == null) el.removeAttribute('aria-hidden');
      else el.setAttribute('aria-hidden', rec.aria);
    }
    document.documentElement.classList.remove('ai-codex-open');
  }

  /* ==================== 打开 / 关闭 ==================== */
  function openAICodex(hash) {
    if (!document.body) {
      var h0 = hash;
      document.addEventListener('DOMContentLoaded', function () { openAICodex(h0); }, { once: true });
      return;
    }
    var h = normalizeHash(hash);
    if (state.open) {
      if (h && h !== state.hash) {
        state.hash = h;
        if (state.ready && state.frame && state.frame.contentWindow) postToFrame({ type: 'ai-codex-open', hash: h });
        else { state.retry += 1; loadFrame(); }
      } else if (h && state.ready) {
        postToFrame({ type: 'ai-codex-open', hash: h });
      }
      focusFrame();
      return;
    }

    state.open = true;
    state.hash = h;
    state.retry = 0;
    state.ready = false;
    state.loaded = false;
    state.detail = null;
    state.url = '';

    var active = document.activeElement;
    state.prevFocus = (active && active !== document.body && active !== document.documentElement) ? active : null;

    /* 打开瞬间清掉可能还按住中的游戏按键（app.js: window blur → clearInput），
       避免面板打开后坦克/回放继续响应旧按键；不触碰游戏其它状态。 */
    try { window.dispatchEvent(new Event('blur')); } catch (e) {}

    var ov = ensureOverlay();
    ov.hidden = false;
    lockBackground();
    loadFrame();
    /* 初始焦点放在“返回游戏”，iframe ready 后自动移入 iframe（Esc 在 iframe 内生效） */
    try { var b = $('aiCodexBack'); if (b) b.focus({ preventScroll: true }); } catch (e2) {}
  }

  function closeAICodex() {
    if (!state.open) return;
    state.open = false;
    clearTimers();
    removeFrame();
    hideLoader();
    hideError();
    if (state.overlay) state.overlay.hidden = true;
    unlockBackground();
    state.prevFocus = null;
    state.ready = false;
    state.loaded = false;
    state.detail = null;
    state.hash = '';
    state.retry = 0;
    state.url = '';
    /* 回到原界面：把焦点交给战场画布（#cv），保证 WASD / 空格 / 方向键立刻恢复给游戏；
       不把焦点还给入口按钮，否则关闭后按 Space/Enter 会把按钮再次触发（重新打开面板）。
       主菜单下 .app（含 #cv）仍由游戏自身保持 inert，此时退回 body，避免焦点落到面板按钮上。 */
    var cv = $('cv');
    var cvBlocked = false;
    try { cvBlocked = !!(cv && cv.closest && cv.closest('[inert]')); } catch (e0) {}
    if (cv && !cvBlocked && typeof cv.focus === 'function') {
      try { cv.focus({ preventScroll: true }); }
      catch (e) { try { cv.focus(); } catch (e2) {} }
    } else {
      try { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); } catch (e3) {}
    }
  }

  /* ==================== 键盘隔离 / 焦点兜底 ==================== */
  function onWindowKeyCapture(e) {
    if (!state.open) return;
    var key = e.key;
    if (key === 'Escape' || key === 'Esc') {
      if (e.type === 'keyup') return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (e.type === 'keydown') handleEscape();
      return;
    }
    /* 只放行 keyup：游戏 onKeyUp 只做清键（避免按住的键卡住），不触发任何游戏动作 */
    if (e.type === 'keyup') return;
    /* 其余 keydown / keypress（WASD、Space、Q/E、R、方向键等）不传给游戏 */
    e.stopImmediatePropagation();
  }

  function onFocusIn(e) {
    if (!state.open) return;
    var ov = state.overlay;
    if (ov && e.target && ov.contains(e.target)) return;
    /* 背景已 inert；若浏览器不支持 inert，兜底把焦点拉回面板 */
    try { var b = $('aiCodexBack'); if (b) b.focus({ preventScroll: true }); } catch (err) {}
  }

  /* 若入口按钮没有被内联 onclick 接上（例如静态构建改写了属性），自动兜底绑定 */
  function autoBindEntries() {
    var nodes;
    try { nodes = document.querySelectorAll('#btnAI, #quickAI, [data-ai-codex-open]'); } catch (e) { return; }
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el || el.getAttribute('data-ai-codex-bound') === '1') continue;
      el.setAttribute('data-ai-codex-bound', '1');
      if (el.hasAttribute('onclick')) continue; /* 已有内联 openAICodex() */
      el.addEventListener('click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        var h = this.getAttribute('data-ai-codex-hash') || undefined;
        openAICodex(h);
      });
    }
  }

  /* ==================== 初始化 ==================== */
  function init() {
    injectStyles();
    window.addEventListener('keydown', onWindowKeyCapture, true);
    window.addEventListener('keypress', onWindowKeyCapture, true);
    window.addEventListener('keyup', onWindowKeyCapture, true);
    window.addEventListener('message', onMessage, false);
    document.addEventListener('focusin', onFocusIn, true);
    autoBindEntries();
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', autoBindEntries);
  }

  window.openAICodex = openAICodex;
  window.closeAICodex = closeAICodex;
  window.AI_CODEX_OVERLAY = {
    open: openAICodex,
    close: closeAICodex,
    isOpen: function () { return !!state.open; },
    getState: function () {
      return {
        open: state.open,
        ready: state.ready,
        loaded: state.loaded,
        detail: state.detail,
        hash: state.hash,
        url: state.url,
        frameHref: (function () {
          try { return (state.frame && state.frame.contentWindow && state.frame.contentWindow.location) ? state.frame.contentWindow.location.href : ''; }
          catch (e) { return ''; }
        })(),
        retry: state.retry,
        frameId: FRAME_ID,
        origin: nowOrigin()
      };
    }
  };

  init();
})();
