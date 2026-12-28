/* static_shim.js —— GitHub Pages 静态版主线程垫片（经典脚本，在 app.js 之前加载）
 *
 * 职责：
 *   1) 同步安装 window.fetch，拦截同源 /api/*：普通接口转发给 Pyodide Worker（static_worker.js）；
 *   2) 实时对局 / 训练 / 排位由主线程做 prepare + 启动 live + SAB 输入 + 本地 /api/live/state 流式状态；
 *   3) 持久化：把 Worker 回传的 players.json / ai_ranks.json / ranks.json 写入 localStorage，启动时回灌；
 *   4) 诊断：window.__staticEngine（只读状态/耗时），便于测试与排查。
 *
 * 依赖（与 static_worker.js 一致的 SAB 布局，见 worker 顶部注释）：
 *   <script src="./static_shim.js"></script> 放在 app.js 之前；worker 同目录 ./static_worker.js。
 * 跨源隔离（SharedArrayBuffer）由 ./coi-serviceworker.js 提供；无 SAB 时普通接口仍可用，
 * 实时/训练/排位返回清晰的 503 错误。
 */
(function () {
  'use strict';
  if (window.fetch && window.fetch.__staticEnginePatched) return;

  var SHIM_SRC = (document.currentScript && document.currentScript.src) || location.href;
  var WORKER_URL = new URL('./static_worker.js', SHIM_SRC).href;
  var PREFIX = 'tankbattle_static_v1:';
  var PERSIST_FILES = ['players.json', 'ai_ranks.json', 'ranks.json'];
  var JSON_CT = 'application/json; charset=utf-8';
  var VERSION = 'static-engine/1.0';
  var COI_MSG = '实时对局需要跨源隔离（SharedArrayBuffer）。页面正在启用隔离，请稍候刷新重试；' +
    'AI 推演 / 大战场 / 吃鸡 / 循环赛 / 世界赛 / 玩家档案不受影响。';

  // SAB 布局（与 static_worker.js 保持一致）
  var SAB_SIZE = 512;
  var I_SEQ = 0, I_FLAGS = 1, I_STOP = 2, I_HAS_AIM = 3;
  var I_ACT_W = 4, I_ACT_R = 5, I_SK_W = 6, I_SK_R = 7;
  var I_ACT_BASE = 8, ACT_CAP = 16;
  var I_SK_BASE = 24, SK_CAP = 32;
  var F32_BYTE = 256;
  var ACTION_CODES = { full_energy: 1, toggle_moving: 2, heal_dummies: 3 };

  var HAS_SAB = (typeof SharedArrayBuffer === 'function') && !!self.crossOriginIsolated;
  var sab = null, i32 = null, f32 = null;
  if (HAS_SAB) {
    try {
      sab = new SharedArrayBuffer(SAB_SIZE);
      i32 = new Int32Array(sab);
      f32 = new Float32Array(sab, F32_BYTE, 8);
    } catch (err) {
      HAS_SAB = false; sab = null; i32 = null; f32 = null;
      console.warn('[static-engine] SharedArrayBuffer 创建失败，实时对局将不可用:', String(err));
    }
  }

  var diag = {
    version: VERSION,
    ready: false, fatal: '', bootMs: 0, phases: null,
    coi: !!self.crossOriginIsolated, sab: HAS_SAB,
    armorReady: false, workerUrl: WORKER_URL,
    rpcLog: [], liveLog: [], persistAt: 0, error: '',
    getLive: function (id) {
      var lv = lives.get(id);
      if (!lv) return null;
      return {
        id: lv.id, kind: lv.kind, done: lv.done, error: lv.error,
        evSeq: lv.evSeq, events: lv.events.length, ticks: lv.ticks,
        hasSnap: !!lv.latestSnap, snapRev: lv.latestSnap ? lv.latestSnap.rev : null,
        result: lv.result ? true : false, seed: lv.seed, timeLimit: lv.timeLimit,
        training: !!lv.training, stopRequested: lv.stopRequested,
      };
    },
    getLives: function () {
      var out = [];
      lives.forEach(function (lv, id) { out.push(diag.getLive(id)); });
      return out;
    },
  };
  window.__staticEngine = diag;

  // ---------------- 工具 ----------------
  function now() { return (window.performance && performance.now) ? performance.now() : Date.now(); }
  function abortError() {
    try { return new DOMException('The operation was aborted.', 'AbortError'); } catch (e) {
      var err = new Error('aborted'); err.name = 'AbortError'; return err;
    }
  }
  function withAbort(p, signal) {
    if (!signal) return p;
    if (signal.aborted) return Promise.reject(abortError());
    return new Promise(function (resolve, reject) {
      var done = false;
      function onAbort() { if (!done) { done = true; reject(abortError()); } }
      signal.addEventListener('abort', onAbort, { once: true });
      p.then(function (v) {
        if (!done) { done = true; signal.removeEventListener('abort', onAbort); resolve(v); }
      }, function (e) {
        if (!done) { done = true; signal.removeEventListener('abort', onAbort); reject(e); }
      });
    });
  }
  function jsonResponse(status, body) {
    var text = typeof body === 'string' ? body : JSON.stringify(body);
    return new Response(text, {
      status: status || 200,
      headers: { 'Content-Type': JSON_CT, 'Cache-Control': 'no-store' },
    });
  }
  function errResponse(status, msg) {
    return jsonResponse(status || 500, { ok: false, error: String(msg == null ? '未知错误' : msg) });
  }
  function parseBody(text) {
    if (text == null || text === '') return {};
    if (typeof text === 'object') return text;
    try { var v = JSON.parse(text); return (v && typeof v === 'object') ? v : {}; } catch (e) { return {}; }
  }
  function num(v, d) { var n = Number(v); return isFinite(n) ? n : d; }
  function logRpc(entry) {
    diag.rpcLog.push(entry);
    if (diag.rpcLog.length > 120) diag.rpcLog.splice(0, diag.rpcLog.length - 120);
  }
  function genId() {
    return 's' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  }

  // ---------------- 持久化 ----------------
  function readPersist() {
    var out = {};
    for (var i = 0; i < PERSIST_FILES.length; i++) {
      var fn = PERSIST_FILES[i];
      try {
        var txt = localStorage.getItem(PREFIX + fn);
        if (typeof txt === 'string' && txt.length) out[fn] = txt;
      } catch (e) { /* 隐私模式 / localStorage 不可用：忽略，使用 zip 默认值 */ }
    }
    return out;
  }
  function savePersist(persist) {
    if (!persist || typeof persist !== 'object') return;
    var any = false;
    for (var i = 0; i < PERSIST_FILES.length; i++) {
      var fn = PERSIST_FILES[i];
      var txt = persist[fn];
      if (typeof txt !== 'string') continue;
      try { localStorage.setItem(PREFIX + fn, txt); any = true; } catch (e) {
        console.warn('[static-engine] localStorage 写入失败（' + fn + '）:', String(e));
      }
    }
    if (any) { diag.persistAt = Date.now(); }
  }

  // ---------------- Worker 与 RPC ----------------
  var worker = null;
  var ready = false;
  var fatalError = '';
  var rpcSeq = 0;
  var pending = new Map();      // id -> {resolve, reject, entry}
  var queuedRpc = [];           // ready 之前排队的消息
  var armorCache = null;
  var armorWaiters = [];
  var readyWaiters = [];
  var bootStarted = now();
  var lives = new Map();
  var activeLiveId = null;

  function postNow(rec) {
    var t0 = now();
    rec.t0 = t0;
    try {
      worker.postMessage(rec.msg);
    } catch (err) {
      pending.delete(rec.msg.id);
      rec.reject(new Error('Worker 消息发送失败: ' + String(err)));
    }
  }
  function rpc(msg, signal, meta) {
    return new Promise(function (resolve, reject) {
      if (fatalError) { reject(new Error('引擎加载失败: ' + fatalError)); return; }
      var id = ++rpcSeq;
      var rec = {
        msg: Object.assign({}, msg, { id: id }),
        resolve: resolve, reject: reject, meta: meta || {},
      };
      pending.set(id, rec);
      if (ready && worker) postNow(rec); else queuedRpc.push(rec);
    });
  }
  function flushQueued() {
    var q = queuedRpc; queuedRpc = [];
    for (var i = 0; i < q.length; i++) {
      if (fatalError) { pending.delete(q[i].msg.id); q[i].reject(new Error('引擎加载失败: ' + fatalError)); }
      else postNow(q[i]);
    }
  }
  function failAll(err) {
    var e = err || new Error('引擎加载失败: ' + fatalError);
    pending.forEach(function (rec) { try { rec.reject(e); } catch (x) {} });
    pending.clear();
    var q = queuedRpc; queuedRpc = [];
    for (var i = 0; i < q.length; i++) { try { q[i].reject(e); } catch (x) {} }
    armorWaiters.splice(0).forEach(function (w) { try { w.reject(e); } catch (x) {} });
  }
  function waitReady() {
    if (ready) return Promise.resolve();
    if (fatalError) return Promise.reject(new Error('引擎加载失败: ' + fatalError));
    return new Promise(function (resolve, reject) { readyWaiters.push({ resolve: resolve, reject: reject }); });
  }
  function waitArmor(signal) {
    if (armorCache) return Promise.resolve(armorCache);
    if (fatalError) return Promise.reject(new Error('引擎加载失败: ' + fatalError));
    var p = new Promise(function (resolve, reject) { armorWaiters.push({ resolve: resolve, reject: reject }); });
    return withAbort(p, signal);
  }
  /* GitHub Pages 首次冷启动：Pyodide 下载/解压 + 导入后端通常需要 8–15 秒（本地回环 2–3 秒），
     而前端 loadCatalog() 给 /api/armor 只留了 4 秒超时。若直接沿用该 AbortSignal，首屏必然误报
     「车型数据加载失败」且车型下拉全是「未载入」。这里不让 4 秒短超时打断等待，改为最多等 45 秒；
     引擎 ready 后 armor 会提前推送过来，首屏随后自动补齐车型表。真正卡死时仍会报错并保留重试按钮。 */
  function waitArmorBoot() {
    if (armorCache) return Promise.resolve(armorCache);
    if (fatalError) return Promise.reject(new Error('引擎加载失败: ' + fatalError));
    return new Promise(function (resolve, reject) {
      var done = false;
      var timer = setTimeout(function () {
        if (done) return;
        done = true;
        reject(new Error('车型数据加载超时（引擎仍在启动，请稍后点「重试」）'));
      }, 45000);
      armorWaiters.push({
        resolve: function (v) { if (done) return; done = true; clearTimeout(timer); resolve(v); },
        reject: function (e) { if (done) return; done = true; clearTimeout(timer); reject(e); },
      });
    });
  }

  function bootWorker() {
    try {
      worker = new Worker(WORKER_URL, { type: 'module' });
    } catch (err) {
      fatalError = 'Worker 创建失败: ' + String(err);
      diag.fatal = fatalError;
      console.error('[static-engine]', fatalError);
      failAll(new Error(fatalError));
      return;
    }
    worker.onmessage = function (ev) {
      var msg = ev.data;
      if (!msg || typeof msg !== 'object') return;
      switch (msg.type) {
        case 'armor': {
          if (!armorCache && typeof msg.data === 'string') {
            armorCache = msg.data;
            diag.armorReady = true;
            armorWaiters.splice(0).forEach(function (w) { try { w.resolve(armorCache); } catch (x) {} });
          }
          break;
        }
        case 'ready': {
          ready = true;
          diag.ready = true;
          diag.bootMs = msg.bootMs || Math.round(now() - bootStarted);
          diag.phases = msg.phases || null;
          diag.version = msg.version || VERSION;
          console.info('[static-engine] ready in ' + diag.bootMs + 'ms',
            JSON.stringify(diag.phases || {}), 'coi=' + !!self.crossOriginIsolated, 'sab=' + HAS_SAB);
          readyWaiters.splice(0).forEach(function (w) { try { w.resolve(); } catch (x) {} });
          flushQueued();
          break;
        }
        case 'fatal': {
          fatalError = String(msg.error || 'unknown');
          diag.fatal = fatalError;
          diag.error = fatalError;
          console.error('[static-engine] worker fatal:', fatalError);
          readyWaiters.splice(0).forEach(function (w) { try { w.reject(new Error('引擎加载失败: ' + fatalError)); } catch (x) {} });
          armorWaiters.splice(0).forEach(function (w) { try { w.reject(new Error('引擎加载失败: ' + fatalError)); } catch (x) {} });
          failAll(new Error('引擎加载失败: ' + fatalError));
          lives.forEach(function (lv) { if (!lv.done) { lv.done = true; lv.error = '引擎加载失败: ' + fatalError; } });
          break;
        }
        case 'res': {
          var rec = pending.get(msg.id);
          if (rec) {
            pending.delete(msg.id);
            var ms = Math.round(now() - (rec.t0 || now()));
            logRpc({ kind: 'req', method: rec.msg.method, path: rec.msg.path, ms: ms, status: msg.status,
              bytes: msg.data ? msg.data.length : 0, persist: msg.persist ? Object.keys(msg.persist) : null });
            rec.resolve(msg);
          }
          break;
        }
        case 'prepare_res': {
          var pr = pending.get(msg.id);
          if (pr) {
            pending.delete(msg.id);
            var pms = Math.round(now() - (pr.t0 || now()));
            logRpc({ kind: 'prepare', kindName: pr.msg.kind, method: 'POST', path: '/api/' + pr.msg.kind + '/start',
              ms: pms, status: msg.status, persist: msg.persist ? Object.keys(msg.persist) : null });
            pr.resolve(msg);
          }
          break;
        }
        case 'live_tick': onLiveTick(msg.id, msg.data); break;
        case 'live_done': onLiveDone(msg.id, msg.data); break;
        default: break;
      }
    };
    worker.onerror = function (ev) {
      var detail = (ev && (ev.message || ev.filename || ev.error)) ? (ev.message || String(ev.error)) : 'worker error';
      fatalError = String(detail);
      diag.fatal = fatalError;
      console.error('[static-engine] worker.onerror:', detail);
      failAll(new Error('Worker 运行失败: ' + detail));
      lives.forEach(function (lv) { if (!lv.done) { lv.done = true; lv.error = 'Worker 运行失败: ' + detail; } });
    };
    worker.onmessageerror = function (ev) {
      console.error('[static-engine] worker messageerror:', ev && ev.data);
    };
    // init 必须在任何业务消息之前到达 worker：传 SAB 与 localStorage 持久化
    try {
      worker.postMessage({ type: 'init', sab: sab, files: readPersist() });
    } catch (err) {
      console.error('[static-engine] init post failed:', String(err));
    }
  }

  // ---------------- SAB 写入 ----------------
  function resetSab() {
    if (!i32) return;
    for (var k = 0; k < 56; k++) i32[k] = 0;
    f32[0] = 0; f32[1] = 0; f32[2] = 0;
  }
  function pushRing(base, cap, wIdx, rIdx, val) {
    if (!i32) return false;
    var w = Atomics.load(i32, wIdx);
    var r = Atomics.load(i32, rIdx);
    if (w - r >= cap) return false;
    i32[base + (w % cap)] = val;
    Atomics.store(i32, wIdx, w + 1);
    return true;
  }
  function writeInput(body) {
    if (!i32) return;
    var mx = num(body.mx, 0), my = num(body.my, 0);
    var aimRaw = body.aim;
    var aim = (aimRaw == null || aimRaw === '') ? null : Number(aimRaw);
    f32[0] = mx; f32[1] = my;
    if (aim != null && isFinite(aim)) { f32[2] = aim; i32[I_HAS_AIM] = 1; } else { i32[I_HAS_AIM] = 0; }
    i32[I_FLAGS] = body.fire ? 1 : 0;
    var sk = body.skill;
    if (sk === 0 || sk === 1 || sk === 2) pushRing(I_SK_BASE, SK_CAP, I_SK_W, I_SK_R, sk);
    Atomics.store(i32, I_SEQ, (Atomics.load(i32, I_SEQ) + 1) | 0);
  }
  function writeStop() {
    if (!i32) return;
    Atomics.store(i32, I_STOP, 1);
  }

  // ---------------- 实时状态机 ----------------
  function makeLive(id, prep, resp) {
    var spec = prep.spec || {};
    var lv = {
      id: id, kind: spec.kind || 'live',
      seed: resp.seed != null ? resp.seed : spec.seed,
      timeLimit: resp.time_limit != null ? resp.time_limit : (spec.time_limit != null ? spec.time_limit : 90),
      size: spec.size || resp.size || 'medium',
      training: resp.training || spec.training || null,
      hasPlayer: !!spec.has_player,
      playerName: resp.player_name || resp.name || spec.player_name || '',
      events: [], evSeq: 0, latestSnap: null, gridCache: null,
      done: false, result: null, error: '', stopRequested: false,
      startedAt: Date.now(), ticks: 0, snapBytes: 0,
      doneWaiters: [],
    };
    lives.set(id, lv);
    if (lives.size > 12) {
      var old = [];
      lives.forEach(function (v, k) { if (v.done && k !== id) old.push(k); });
      old.sort(function (a, b) { return (lives.get(a).startedAt || 0) - (lives.get(b).startedAt || 0); });
      for (var i = 0; i < old.length && lives.size > 8; i++) lives.delete(old[i]);
    }
    return lv;
  }
  function onLiveTick(id, jsonText) {
    var lv = lives.get(id);
    if (!lv || typeof jsonText !== 'string') return;
    var msg;
    try { msg = JSON.parse(jsonText); } catch (e) { return; }
    var snap = msg && msg.snap;
    if (snap && typeof snap === 'object') {
      if (Array.isArray(snap.g)) {
        lv.gridCache = { rev: snap.rev, g: snap.g, terrain: snap.terrain, heights: snap.heights };
      } else if (lv.gridCache && (snap.rev == null || snap.rev === lv.gridCache.rev)) {
        // Worker 在网格 rev 未变时省略 g/terrain/heights，用缓存补全成完整快照（供 /api/live/state 使用）
        if (snap.g == null && lv.gridCache.g != null) snap.g = lv.gridCache.g;
        if (snap.terrain == null && lv.gridCache.terrain != null) snap.terrain = lv.gridCache.terrain;
        if (snap.heights == null && lv.gridCache.heights != null) snap.heights = lv.gridCache.heights;
        delete snap.grid_unchanged;
      } else if (snap.g == null && lv.latestSnap && lv.latestSnap.g != null) {
        snap.g = lv.latestSnap.g;
        if (snap.terrain == null && lv.latestSnap.terrain != null) snap.terrain = lv.latestSnap.terrain;
        if (snap.heights == null && lv.latestSnap.heights != null) snap.heights = lv.latestSnap.heights;
      }
      lv.latestSnap = snap;
    }
    var evs = msg && Array.isArray(msg.events) ? msg.events : [];
    for (var i = 0; i < evs.length; i++) {
      var e = evs[i];
      if (e && e.seq != null) {
        lv.events.push(e);
        if (e.seq > lv.evSeq) lv.evSeq = e.seq;
      }
    }
    if (lv.events.length > 320) lv.events.splice(0, lv.events.length - 320);
    if (msg && msg.ev_seq != null && msg.ev_seq > lv.evSeq) lv.evSeq = msg.ev_seq;
    lv.ticks++;
    if (jsonText) lv.snapBytes += jsonText.length;
  }
  function onLiveDone(id, jsonText) {
    var lv = lives.get(id);
    if (!lv) return;
    var out;
    try { out = JSON.parse(jsonText); } catch (e) { out = { result: null, error: '结果解析失败: ' + String(e), persist: null }; }
    lv.done = true;
    lv.result = out && out.result ? out.result : null;
    lv.error = (out && out.error) ? String(out.error) : '';
    lv.endedAt = Date.now();
    if (out && out.persist) savePersist(out.persist);
    if (activeLiveId === id) activeLiveId = null;
    diag.liveLog.push({ id: id, kind: lv.kind, ms: lv.endedAt - lv.startedAt, ticks: lv.ticks,
      bytes: lv.snapBytes, done: true, error: lv.error });
    if (diag.liveLog.length > 30) diag.liveLog.splice(0, diag.liveLog.length - 30);
    var ws = lv.doneWaiters.splice(0);
    for (var i = 0; i < ws.length; i++) { try { ws[i](); } catch (e) {} }
  }
  function waitLiveDone(lv, timeoutMs) {
    if (!lv || lv.done) return Promise.resolve();
    return new Promise(function (resolve) {
      var done = false;
      function finish() { if (done) return; done = true; clearTimeout(timer); resolve(); }
      var timer = setTimeout(finish, timeoutMs || 2500);
      lv.doneWaiters.push(finish);
    });
  }

  async function startLiveFlow(kind, body, signal) {
    if (!HAS_SAB || !sab || !i32) {
      return errResponse(503, COI_MSG);
    }
    // 旧对局仍在跑：先停旧局，等它退出后再重置 SAB（避免新旧输入串线）
    if (activeLiveId) {
      var prev = lives.get(activeLiveId);
      if (prev && !prev.done) {
        prev.stopRequested = true;
        writeStop();
        await waitLiveDone(prev, 2500);
      }
    }
    resetSab();
    var prep;
    try {
      prep = await withAbort(rpc({ type: 'prepare', kind: kind, body: body || {} }), signal);
    } catch (err) {
      if (err && err.name === 'AbortError') throw err;
      return errResponse(500, friendlyError(err));
    }
    if (prep && prep.persist) savePersist(prep.persist);
    if (!prep || prep.ok === false || !prep.response || !prep.spec) {
      return errResponse((prep && prep.status) || 400, (prep && prep.error) || '启动失败');
    }
    var id = genId();
    var resp = Object.assign({}, prep.response, { ok: true, id: id });
    var lv = makeLive(id, prep, resp);
    activeLiveId = id;
    try {
      worker.postMessage({ type: 'live_start', id: id, spec: prep.spec });
    } catch (err) {
      lv.done = true; lv.error = '启动实时对局失败: ' + String(err);
      activeLiveId = null;
      return errResponse(500, lv.error);
    }
    return jsonResponse(200, resp);
  }

  function handleLiveState(u) {
    var id = u.searchParams.get('id') || '';
    var lv = lives.get(id);
    if (!lv) return errResponse(404, '对局不存在');
    var hasSince = u.searchParams.has('since_seq');
    var sinceSeq = hasSince ? parseInt(u.searchParams.get('since_seq'), 10) : null;
    if (hasSince && !isFinite(sinceSeq)) sinceSeq = null;
    var gridRev = u.searchParams.has('grid_rev') ? parseInt(u.searchParams.get('grid_rev'), 10) : null;
    if (gridRev != null && !isFinite(gridRev)) gridRev = null;
    var snap = lv.latestSnap;
    if (snap && gridRev != null && snap.rev === gridRev) {
      snap = Object.assign({}, snap);
      delete snap.g; delete snap.terrain; delete snap.heights;
      snap.grid_unchanged = true;
    }
    var events;
    if (sinceSeq != null) {
      events = [];
      for (var i = 0; i < lv.events.length; i++) if (lv.events[i].seq > sinceSeq) events.push(lv.events[i]);
    } else {
      events = lv.events.slice();
    }
    var payload = {
      ok: true, id: id, done: !!lv.done,
      snap: snap || null, result: lv.result || null, error: lv.error || '',
      seed: lv.seed, time_limit: lv.timeLimit, size: lv.size,
      training: lv.training || null, ev_seq: lv.evSeq, events: events,
    };
    return jsonResponse(200, payload);
  }
  function handleLiveInput(body) {
    var id = String((body && body.id) || '');
    var lv = lives.get(id);
    if (!lv) return errResponse(404, '对局不存在');
    if (!lv.hasPlayer) return errResponse(400, '这局没有玩家坦克');
    if (lv.done) return jsonResponse(200, { ok: true });
    writeInput(body || {});
    return jsonResponse(200, { ok: true });
  }
  function handleLiveStop(body) {
    var id = String((body && body.id) || '');
    var lv = lives.get(id);
    writeStop();
    if (lv && !lv.done) lv.stopRequested = true;
    return jsonResponse(200, { ok: true });
  }
  function handleTrainingAction(body) {
    var id = String((body && body.id) || '');
    var lv = lives.get(id);
    if (!lv || !lv.training) return errResponse(404, '训练对局不存在');
    var act = String((body && body.action) || '');
    var code = ACTION_CODES[act];
    if (!code) return errResponse(400, '未知训练指令');
    pushRing(I_ACT_BASE, ACT_CAP, I_ACT_W, I_ACT_R, code);
    return jsonResponse(200, { ok: true, action: act });
  }

  async function armorResponse(signal) {
    if (!armorCache) {
      try { await waitArmorBoot(); } catch (err) {
        return errResponse(500, friendlyError(err));
      }
    }
    if (armorCache) return jsonResponse(200, armorCache);
    try {
      var res = await withAbort(rpc({ type: 'req', method: 'GET', path: '/api/armor', body: {} }), signal);
      if (res.persist) savePersist(res.persist);
      return new Response(res.data, { status: res.status || 200, headers: { 'Content-Type': JSON_CT, 'Cache-Control': 'no-store' } });
    } catch (err) {
      if (err && err.name === 'AbortError') throw err;
      return errResponse(500, friendlyError(err));
    }
  }

  function friendlyError(err) {
    if (!err) return '未知错误';
    if (err.name === 'AbortError') return '请求超时';
    return String(err.message || err);
  }

  // ---------------- fetch 路由 ----------------
  var origFetch = window.fetch ? window.fetch.bind(window) : null;
  var patchedFetch = async function staticFetch(input, init) {
    var urlStr = '';
    var method = 'GET';
    var reqSignal = null;
    var bodyText = null;
    var isRequest = false;
    try {
      if (typeof input === 'string' || (typeof URL !== 'undefined' && input instanceof URL)) {
        urlStr = String(input);
      } else if (input && typeof input === 'object' && typeof input.url === 'string') {
        urlStr = input.url; method = input.method || 'GET'; isRequest = true;
        if (input.signal) reqSignal = input.signal;
      } else {
        urlStr = String(input);
      }
      if (init && init.method) method = String(init.method);
      method = method.toUpperCase();
      if (init && init.signal) reqSignal = init.signal;
    } catch (e) {
      return origFetch ? origFetch(input, init) : Promise.reject(new TypeError('Invalid fetch input'));
    }
    var u;
    try { u = new URL(urlStr, location.href); } catch (e) { u = null; }
    if (!u || u.origin !== location.origin || u.pathname.indexOf('/api/') !== 0) {
      return origFetch ? origFetch(input, init) : Promise.reject(new TypeError('fetch unavailable'));
    }
    // 读取 body
    try {
      if (init && init.body != null) {
        bodyText = (typeof init.body === 'string') ? init.body : String(init.body);
      } else if (isRequest && input && typeof input.clone === 'function') {
        try { bodyText = await input.clone().text(); } catch (e2) { bodyText = null; }
      }
    } catch (e3) { bodyText = null; }
    if (method === 'GET' || method === 'HEAD') bodyText = null;

    try {
      if (method === 'GET' && u.pathname === '/api/armor') return await armorResponse(reqSignal);
      if (method === 'POST' && u.pathname === '/api/live/start') return await startLiveFlow('live', parseBody(bodyText), reqSignal);
      if (method === 'POST' && u.pathname === '/api/training/start') return await startLiveFlow('training', parseBody(bodyText), reqSignal);
      if (method === 'POST' && u.pathname === '/api/ranked/start') return await startLiveFlow('ranked', parseBody(bodyText), reqSignal);
      if (u.pathname === '/api/live/state') return handleLiveState(u);
      if (method === 'POST' && u.pathname === '/api/live/input') return handleLiveInput(parseBody(bodyText));
      if (method === 'POST' && u.pathname === '/api/live/stop') return handleLiveStop(parseBody(bodyText));
      if (method === 'POST' && u.pathname === '/api/training/action') return handleTrainingAction(parseBody(bodyText));

      var res = await withAbort(rpc({
        type: 'req', method: method, path: u.pathname + u.search,
        body: method === 'GET' ? {} : parseBody(bodyText),
      }), reqSignal);
      if (res && res.persist) savePersist(res.persist);
      return new Response(res.data, {
        status: res.status || 200,
        headers: { 'Content-Type': JSON_CT, 'Cache-Control': 'no-store' },
      });
    } catch (err) {
      if (err && err.name === 'AbortError') throw err;
      return errResponse(500, friendlyError(err));
    }
  };
  patchedFetch.__staticEnginePatched = true;
  window.fetch = patchedFetch;

  // 暴露少量内部 API 供测试/诊断（不改变游戏行为）
  diag._resetSab = resetSab;
  diag._readPersist = readPersist;
  diag._writer = worker || null;

  bootWorker();
})();
