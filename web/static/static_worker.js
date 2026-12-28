/* static_worker.js —— Pyodide 全量引擎 Worker（ES module）
 *
 * 部署约定（Lead 的 docs 静态构建）：本文件位于站点根（docs/），同目录有
 *   ./pyodide/{pyodide.mjs, pyodide.asm.mjs, pyodide.asm.wasm, python_stdlib.zip, pyodide-lock.json}
 *   ./game_py.zip   （根 .py、bots/*.py、ranks.json、ai_ranks.json、players.json、static_bridge.py）
 * 所有路径相对本 worker URL，天然支持 GitHub Pages 子路径。
 *
 * 消息协议（主线程 static_shim.js <-> worker）：
 *   -> {type:'init', sab: SharedArrayBuffer|null, files:{'players.json':text,...}}
 *   <- {type:'armor', data:'<json>'}                 提前返回车型表（不等全量 import）
 *   <- {type:'ready', bootMs, phases, version}       Worker 就绪
 *   <- {type:'fatal', error}                         加载失败
 *   -> {type:'req', id, method, path, body}          <- {type:'res', id, status, data:'<json>', persist}
 *   -> {type:'prepare', id, kind, body}              <- {type:'prepare_res', id, ok, status, error?, response?, spec?, persist}
 *   -> {type:'live_start', id, spec}
 *   <- {type:'live_tick', id, data:'<json>'}         每 tick 快照（含 events / ev_seq）
 *   <- {type:'live_done', id, data:'<json>'}         {result, error, persist}
 *
 * SAB 布局（主线程写、worker 内 JS 读函数读；Python 只调用 JS 函数，不直接碰 SAB）：
 *   Int32 视图：
 *     [0] input seq   [1] flags(bit0=fire)  [2] stop  [3] has_aim
 *     [4] action_w    [5] action_r          [6] skill_w [7] skill_r
 *     [8..23]  action ring（1=full_energy 2=toggle_moving 3=heal_dummies）
 *     [24..55] skill ring（0/1/2）
 *   Float32 视图（字节偏移 256）：[0]=mx [1]=my [2]=aim(度)
 */
const WORKER_URL = new URL(import.meta.url);
const PYODIDE_BASE = new URL('./pyodide/', WORKER_URL).href;
const ZIP_URL = new URL('./game_py.zip', WORKER_URL).href;

const SAB_SIZE = 512;
const I_SEQ = 0, I_FLAGS = 1, I_STOP = 2, I_HAS_AIM = 3;
const I_ACT_W = 4, I_ACT_R = 5, I_SK_W = 6, I_SK_R = 7;
const I_ACT_BASE = 8, ACT_CAP = 16;
const I_SK_BASE = 24, SK_CAP = 32;
const F32_BYTE = 256;

let py = null;
let bridge = null;
let sabI32 = null;
let sabF32 = null;
let initData = null;
let ready = false;
let fatal = '';
let currentLiveId = null;
const hold = [];
const initWaiters = [];
const bootT0 = performance.now();
const phases = {};

function mark(name) {
  phases[name] = Math.round(performance.now() - bootT0);
}

/* ---------------- SAB 读函数（暴露给 Python: from js import readLiveInput ...） ---------------- */
function drainRing(i32, base, cap, rIdx, wIdx, mapFn) {
  if (!i32) return [];
  const out = [];
  let r = Atomics.load(i32, rIdx);
  const w = Atomics.load(i32, wIdx);
  let guard = 0;
  while (r < w && guard < cap * 2) {
    const raw = i32[base + (r % cap)];
    const v = mapFn ? mapFn(raw) : raw;
    if (v !== undefined && v !== null) out.push(v);
    r++;
    guard++;
  }
  if (r !== Atomics.load(i32, rIdx)) Atomics.store(i32, rIdx, r);
  return out;
}

self.readLiveInput = function readLiveInput() {
  if (!sabI32 || !sabF32) return '{}';
  const skills = drainRing(sabI32, I_SK_BASE, SK_CAP, I_SK_R, I_SK_W, (v) => (v === 0 || v === 1 || v === 2 ? v : null));
  // 主线程先写字段、最后写 seq；这里用 seq 前后一致性做一次重读，避免读到半个输入帧
  let seq = 0, hasAim = false, fire = false, mx = 0, my = 0, aim = 0;
  for (let tries = 0; tries < 3; tries++) {
    seq = Atomics.load(sabI32, I_SEQ);
    hasAim = sabI32[I_HAS_AIM] !== 0;
    fire = (sabI32[I_FLAGS] & 1) !== 0;
    mx = sabF32[0]; my = sabF32[1]; aim = sabF32[2];
    if (Atomics.load(sabI32, I_SEQ) === seq) break;
  }
  return JSON.stringify({
    mx: mx || 0,
    my: my || 0,
    aim: hasAim ? aim : null,
    fire,
    skills,
    seq,
  });
};

const ACTION_NAMES = { 1: 'full_energy', 2: 'toggle_moving', 3: 'heal_dummies' };
self.readLiveAction = function readLiveAction() {
  const acts = drainRing(sabI32, I_ACT_BASE, ACT_CAP, I_ACT_R, I_ACT_W, (v) => ACTION_NAMES[v] || null);
  return JSON.stringify(acts);
};

self.readLiveStop = function readLiveStop() {
  return !!(sabI32 && Atomics.load(sabI32, I_STOP) !== 0);
};

self.postLiveTick = function postLiveTick(json) {
  if (currentLiveId == null) return;
  self.postMessage({ type: 'live_tick', id: currentLiveId, data: String(json) });
};

function setupSab(sab) {
  if (!sab) { sabI32 = null; sabF32 = null; return; }
  try {
    sabI32 = new Int32Array(sab);
    sabF32 = new Float32Array(sab, F32_BYTE, 8);
  } catch (err) {
    sabI32 = null;
    sabF32 = null;
    console.error('[static-engine] SAB setup failed:', String(err));
  }
}

/* ---------------- 消息入口 ---------------- */
self.onmessage = function onmessage(e) {
  const msg = e.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'init') {
    if (!initData) initData = { sab: msg.sab || null, files: msg.files || {} };
    while (initWaiters.length) { try { initWaiters.shift()(); } catch (err) {} }
    return;
  }
  if (!ready) { hold.push(msg); return; }
  dispatch(msg);
};

function waitInit() {
  if (initData) return Promise.resolve(initData);
  return new Promise((resolve) => initWaiters.push(() => resolve(initData)));
}

function flushHold() {
  while (hold.length) {
    const msg = hold.shift();
    try { dispatch(msg); } catch (err) { console.error('[static-engine] dispatch error:', String(err)); }
    if (currentLiveId != null) break; // live_start 阻塞后，剩余消息等 live 结束再处理（浏览器会继续排队）
  }
}

/* ---------------- 业务分发 ---------------- */
function dispatch(msg) {
  const type = msg.type;
  if (type === 'req') return handleReq(msg);
  if (type === 'prepare') return handlePrepare(msg);
  if (type === 'live_start') return handleLiveStart(msg);
  if (type === 'ping') { self.postMessage({ type: 'pong', id: msg.id }); return; }
  return undefined;
}

function bodyJsonOf(body) {
  if (typeof body === 'string') return body || '{}';
  try { return JSON.stringify(body || {}); } catch (err) { return '{}'; }
}

function handleReq(msg) {
  try {
    const out = bridge.handle(String(msg.method || 'GET'), String(msg.path || '/'), bodyJsonOf(msg.body));
    const p = JSON.parse(out);
    self.postMessage({
      type: 'res', id: msg.id, status: p.status != null ? p.status : 200,
      data: p.json, persist: (p.persist && Object.keys(p.persist).length) ? p.persist : null,
    });
  } catch (err) {
    const e = String((err && err.stack) || err);
    console.error('[static-engine] req error:', e);
    self.postMessage({
      type: 'res', id: msg.id, status: 500,
      data: JSON.stringify({ ok: false, error: '引擎处理失败: ' + e }),
      persist: null,
    });
  }
}

function handlePrepare(msg) {
  try {
    const out = bridge.prepare(String(msg.kind || 'live'), bodyJsonOf(msg.body));
    const p = JSON.parse(out);
    if (!p.persist || !Object.keys(p.persist).length) p.persist = null;
    self.postMessage(Object.assign({ type: 'prepare_res', id: msg.id }, p));
  } catch (err) {
    const e = String((err && err.stack) || err);
    console.error('[static-engine] prepare error:', e);
    self.postMessage({
      type: 'prepare_res', id: msg.id, ok: false, status: 500,
      error: '准备对局失败: ' + e, persist: null,
    });
  }
}

function handleLiveStart(msg) {
  currentLiveId = msg.id;
  let out;
  try {
    const specJson = bodyJsonOf(msg.spec);
    out = bridge.run_live(specJson, String(msg.id || ''));
    if (typeof out !== 'string') out = JSON.stringify(out);
  } catch (err) {
    const e = String((err && err.stack) || err);
    console.error('[static-engine] live error:', e);
    out = JSON.stringify({ result: null, error: '实时对局失败: ' + e, persist: null });
  }
  currentLiveId = null;
  self.postMessage({ type: 'live_done', id: msg.id, data: out });
}

/* ---------------- 启动 ---------------- */
async function boot() {
  try {
    const { loadPyodide } = await import(PYODIDE_BASE + 'pyodide.mjs');
    mark('pyodide_module');
    py = await loadPyodide({ indexURL: PYODIDE_BASE });
    mark('pyodide_loaded');
    const resp = await fetch(ZIP_URL);
    if (!resp.ok) throw new Error('game_py.zip 加载失败: HTTP ' + resp.status);
    const buf = await resp.arrayBuffer();
    py.FS.writeFile('/game.zip', new Uint8Array(buf));
    py.runPython([
      'import zipfile, os, sys',
      "zipfile.ZipFile('/game.zip').extractall('/game')",
      "os.chdir('/game')",
      "if '/game' not in sys.path: sys.path.insert(0, '/game')",
    ].join('\n'));
    mark('unzipped');

    py.runPython('import static_bridge');
    bridge = py.globals.get('static_bridge');
    mark('bridge_imported');

    // 1) 车型表先回主线程：app.js 的 /api/armor 只有 4s 超时，不能等全量后端 import
    try {
      const armorJson = bridge.armor_payload();
      self.postMessage({ type: 'armor', data: String(armorJson) });
      mark('armor_sent');
    } catch (err) {
      console.error('[static-engine] armor early payload failed:', String(err));
    }

    // 2) 等主线程 init（SAB + localStorage 持久化恢复），恢复必须先于任何后端读取
    const init = await waitInit();
    setupSab(init.sab);
    try {
      bridge.init(JSON.stringify(init.files || {}));
    } catch (err) {
      console.error('[static-engine] init files failed:', String(err));
    }
    mark('files_restored');

    // 3) 预热全部后端模块（server/engine/...）
    bridge.warm();
    mark('warm');
    ready = true;
    let version = '';
    try { version = String(bridge.version()); } catch (err) {}
    self.postMessage({ type: 'ready', bootMs: Math.round(performance.now() - bootT0), phases, version });
    console.info('[static-engine] worker ready in ' + Math.round(performance.now() - bootT0) + 'ms', JSON.stringify(phases));
    flushHold();
  } catch (err) {
    fatal = String((err && err.stack) || err);
    console.error('[static-engine] boot failed:', fatal);
    self.postMessage({ type: 'fatal', error: fatal });
  }
}

boot();
