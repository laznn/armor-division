(function(){
"use strict";

/* ======================================================================
 * 0. 常量
 * ==================================================================== */
var ARENA_W = 960, ARENA_H = 640, TILE = 32, COLS = 30, ROWS = 20; // 动态场地，随对局尺寸更新
var DEFAULT_ARENA = { cols: 30, rows: 20, tile: 32 };
var SIZE_OPTIONS = [
  { id: 'small', label: '小 24×16', short: '小', cols: 24, rows: 16 },
  { id: 'medium', label: '中 30×20', short: '中', cols: 30, rows: 20 },
  { id: 'large', label: '大 40×26', short: '大', cols: 40, rows: 26 },
  { id: 'huge', label: '超大 48×30', short: '超大', cols: 48, rows: 30 },
  { id: 'front', label: '前线 60×38', short: '前线', cols: 60, rows: 38 },
  { id: 'theater', label: '战区 76×48', short: '战区', cols: 76, rows: 48 }
];
var T_EMPTY = 0, T_BRICK = 1, T_STEEL = 2, T_WATER = 3, T_GRASS = 4;
var TERRAIN_NONE = 0, TERRAIN_MUD = 1, TERRAIN_ICE = 2, TERRAIN_BOOST = 3;
var TERRAIN_META = {
  1: { name: '泥沼', desc: '移速 ×0.62', color: '#b08a52' },
  2: { name: '冰面', desc: '移速 ×1.22', color: '#7fdcff' },
  3: { name: '加速带', desc: '移速 ×1.55', color: '#ffb454' }
};
var TAU = Math.PI * 2;
var TEAM_COLORS = ['#ffb84d', '#4db8ff'];
var PLAYER_ID = 'player';
var PLAYER_COLOR = '#ffd166';
var PLAYER_PREF_KEY = 'tankbattle_player';
var STEEL_PREF_KEY = 'tankbattle_steel_v1';
var TANK_HP = 120;          // 与引擎 TANK_HP 对齐（血量 120）
var SHIELD_CAP = 70;        // 护盾上限 70
var POWERUP_TTL = 18.0;
var LIVE_POLL_MS = 33;      // 约 30Hz 轮询
var LIVE_INPUT_MS = 33;     // 约 30Hz 上报输入
var FX_LOOKBACK = 58;       // 回放特效回溯 tick 数（最长特效 0.8s ≈ 48 tick）
var POS_PALETTE = ['#ff5c4d', '#4db8ff', '#ffb84d', '#6ee7a8', '#c792ea', '#ff7ac0', '#4dd0e1', '#ffd166', '#9ad66f', '#ff8a65'];
var POWERUP_META = [
  { key: 'speed',  name: '疾速', icon: '⚡', color: '#63e6ff', desc: '移速 ×1.45' },
  { key: 'fire',   name: '速射', icon: '🔥', color: '#ff9f6e', desc: '冷却 ×0.6' },
  { key: 'damage', name: '强化', icon: '💥', color: '#ff7ac0', desc: '伤害 ×1.5' },
  { key: 'heal',   name: '治疗', icon: '❤️', color: '#ff6b81', desc: '+45 生命' },
  { key: 'shield', name: '护盾', icon: '🛡️', color: '#7fd8ff', desc: '吸收 35 伤害' },
  { key: 'bounce', name: '弹射', icon: '🔁', color: '#c792ea', desc: '钢墙反弹 +2' },
  { key: 'spread', name: '散射', icon: '🔱', color: '#7ef0c6', desc: '三向齐射 8s' },
  { key: 'freeze', name: '冰冻', icon: '❄️', color: '#9fe3ff', desc: '命中减速 8s' },
  { key: 'invincible', name: '无敌', icon: '✨', color: '#ffe066', desc: '4 秒无敌' },
  { key: 'magnet', name: '磁力', icon: '🧲', color: '#ff9f6e', desc: '吸附道具 10s' }
];
var POWERUP_KEYS = POWERUP_META.map(function(m){ return m.key; });
var FX_DUR = { fire: 0.09, hit: 0.17, brick: 0.33, bounce: 0.14, death: 0.8, pickup: 0.6, powerup_spawn: 0.5, wall: 0.2 };
var PRESETS = [
  {"label":"GPT 二代 低级","id":"gptV2_0","a":["GPT-近卫猛攻","GPT-补枪","GPT-护卫哨","GPT-炮台"],"b":["GPT-直击","GPT-定点","GPT-绕行","GPT-跟枪"]},
  {"label":"GPT 二代 中级","id":"gptV2_1","a":["GPT-游骑追猎","GPT-破阵锤","GPT-护卫反制","GPT-鹰眼猎手"],"b":["GPT-截击","GPT-拆墙","GPT-补给","GPT-反压"]},
  {"label":"GPT 二代 高级","id":"gptV2_2","a":["GPT-指挥协击","GPT-弹球折射","GPT-救援拦截","GPT-侧袭猎隼"],"b":["GPT-统筹","GPT-破阵","GPT-侧袭","GPT-救援"]},
  {"label":"GPT 低级","id":"gpt0","a":["GPT-直击","GPT-定点","GPT-绕行","GPT-跟枪"],"b":["猛攻","铁壁","鹰眼","游骑兵"]},
  {"label":"GPT 中级","id":"gpt1","a":["GPT-截击","GPT-拆墙","GPT-补给","GPT-反压"],"b":["GPT-直击","GPT-定点","GPT-绕行","GPT-跟枪"]},
  {"label":"GPT 高级","id":"gpt2","a":["GPT-统筹","GPT-破阵","GPT-侧袭","GPT-救援"],"b":["指挥官","全能_均衡","弹球手","全能_大师"]},
  { id: 'classic', label: '经典 2v2', a: ['全能_均衡', '鹰眼'], b: ['全能_大师', '铁壁'] },
  { id: 'assault', label: '突击 4v4', a: ['猛攻', '游骑兵', '爆破手', '伏击者'], b: ['铁壁', '鹰眼', '拾荒者', '弹球手'] },
  { id: 'synergy', label: '协同 4v4', a: ['指挥官', '护卫', '鹰眼', '拾荒者'], b: ['指挥官', '护卫', '爆破手', '猛攻'] },
  { id: 'special', label: '特色 4v4', a: ['爆破手', '拾荒者', '伏击者', '弹球手'], b: ['猛攻', '游骑兵', '铁壁', '鹰眼'] },
  { id: 'rookie', label: '新锐 4v4', a: ['觉醒', '夜枭', '影刃', '游隼'], b: ['壁垒', '火花', '重炮', '猎犬'] },
  { id: 'formation', label: 'GPT 分队 10v10', formation:true },
  { id: 'mega', label: '10v10 大乱斗', mega: true },
  { id: 'train0', label: '训练 · 简单', train: true, a: ['player'], b: ['训练_简单'] },
  { id: 'train1', label: '训练 · 中等', train: true, a: ['player'], b: ['训练_中等'] },
  { id: 'train2', label: '训练 · 困难', train: true, a: ['player'], b: ['训练_困难'] }
];
/* 段位（默认值；/api/config 返回的 ranks 会覆盖它，也可直接改 ranks.json） */
var RANK_TIERS = [
  { id:'巅峰', color:'#ff7198', desc:'王者选拔前三 · 限 3 个算法' },
  { id: '王者', color: '#ffd166', desc: '统治级 · 顶级协作/战术，几乎无人能敌' },
  { id: '大师', color: '#c792ea', desc: '顶尖 · 老牌全能王牌，稳居前列' },
  { id: '钻石', color: '#4db8ff', desc: '精锐 · 稳定强势，专精到家' },
  { id: '铂金', color: '#4dd0e1', desc: '中坚 · 有明确战术，能打能扛' },
  { id: '黄金', color: '#ffb84d', desc: '进阶 · 有亮点，但短板明显' },
  { id: '白银', color: '#b6c2d4', desc: '新手 · 基础 AI，靠本能打' },
  { id: '青铜', color: '#c98a5a', desc: '训练 · 陪练人机，专门给玩家练手' }
];
var RANK_DEFAULT_NOTE = '当前 64 个 AI 全部已定级（含 3 个训练人机）：巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12。v18 全量重评：61 个常规 AI 每人 80 场 5v5 排位模拟（ranked.py 规则，seed 20261229，4880 seat / 488 局）+ 按最终 LP 排序的固定名额定段（王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 9）；保留巅峰 3（GPT-救援 / GPT-破阵 / GPT-统筹，3v3 选拔赛前三，本轮不重选）；12 个新 V3 按 role 临时起点后全部定级；训练人机固定青铜。每个 AI 的「怎么实现 / 能干什么 / 面对什么怎么响应」见 AI 算法图鉴（/web/ai.html）；详细榜单见 ai_rating.json。改 ranks.json 后刷新页面即可更新（在线以 /api/config 的 ranks / rank_note / rank_ladder 为准）。';
function rankList(){ return (state.ranks && state.ranks.length) ? state.ranks : RANK_TIERS; }
function rankMeta(name){
  if (!name) return null;
  var list = rankList();
  for (var i = 0; i < list.length; i++) if (list[i].id === name) return list[i];
  return null;
}
function rankColor(name){
  var m = rankMeta(name);
  return m && m.color ? m.color : '#9fb3c8';
}
function rankOrder(name){
  var list = rankList();
  for (var i = 0; i < list.length; i++) if (list[i].id === name) return i;
  return list.length + 1;
}
function displayMicro(profiles){
  const rows = $('microRows');
  rows.replaceChildren();
  const ms = frames => Math.round(frames * 1000 / 60) + ' ms';
  for(const tier of rankList()){
    const profile = profiles[tier.id];
    if(!profile) continue;
    const [move,horizon,dirs,bank,aim] = profile;
    const row = document.createElement('tr');
    for(const value of [tier.id,ms(move),ms(aim),ms(horizon),dirs,bank+' 次']){
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    }
    row.firstChild.style.color=tier.color;
    rows.append(row);
  }
  $('microInfo').hidden = !rows.children.length;
}
function loadConfig(){
  try {
    return fetch('/api/config', { cache: 'no-store' }).then(function(r){ return r.json(); }).then(function(cfg){
      if (cfg && Array.isArray(cfg.ranks) && cfg.ranks.length) state.ranks = cfg.ranks;
      if (cfg && cfg.rank_note) state.rankNote = cfg.rank_note;
      if (cfg && Array.isArray(cfg.rank_ladder) && cfg.rank_ladder.length) state.rankLadder = cfg.rank_ladder;
      if (cfg && cfg.tactics_meta && typeof cfg.tactics_meta === 'object') state.tacticsMeta = cfg.tactics_meta;
      if (cfg && cfg.bigbattle_meta && typeof cfg.bigbattle_meta === 'object') state.bigMeta = cfg.bigbattle_meta;
      if (cfg && cfg.royale_meta && typeof cfg.royale_meta === 'object') state.royaleMeta = cfg.royale_meta;
      // v15 按段位自动选图：tier_maps || ranked.size_by_tier || 本地兜底（tierMapTable）
      state.tierMaps = null;
      if (cfg && cfg.tier_maps && typeof cfg.tier_maps === 'object') state.tierMaps = cfg.tier_maps;
      else if (cfg && cfg.ranked && typeof cfg.ranked === 'object' && (cfg.ranked.size_by_tier || cfg.ranked.tier_size_note)) state.tierMaps = { size_by_tier: cfg.ranked.size_by_tier || null, note: cfg.ranked.tier_size_note || '' };
      else if (cfg && cfg.size_by_tier && typeof cfg.size_by_tier === 'object') state.tierMaps = { size_by_tier: cfg.size_by_tier, note: cfg.tier_size_note || '' };
      if (cfg && cfg.bounty_meta && typeof cfg.bounty_meta === 'object') state.bountyMeta = cfg.bounty_meta;
      try { refreshTierMapState(); } catch (eTierMap) {}
      try { updateBountyNote(); } catch (eBountyNote) {}
      $('peakNotice').hidden=!!tierMix('巅峰') && !!cfg.micro_profiles;
      if (cfg.micro_profiles) displayMicro(cfg.micro_profiles);
      try { syncTierWarTitles(); } catch (e) {}
      try { updateTacticsNotes(); } catch (e) {}
      var p = $('rankBoard');
      if (p && p.open) buildRankBoard();
    }).catch(function(){});
  } catch (e) { return null; }
}
var AUDIO_LIMITS = { fire: 70, hit: 70, brick: 80, bounce: 85, wall: 70, death: 110, pickup: 120, powerup_spawn: 120 };
var audio = { ctx: null, master: null, noiseBuf: null, enabled: true, unlocked: false, last: {}, prefKey: 'tankbattle_sound_v1', replayCursor: -1 };
try {
  if (typeof localStorage !== 'undefined' && localStorage) {
    var savedSound = localStorage.getItem(audio.prefKey);
    if (savedSound === '0') audio.enabled = false;
  }
} catch (eSoundInit) {}

/* ======================================================================
 * 1. 全局状态
 * ==================================================================== */
var state = {
  bots: [],
  botsLoaded: false,
  botsError: '',
  slots: { A: [null], B: [null] },
  mode: 'idle',          // idle | replay | live
  busy: null,            // null | match | live | tournament
  loading: false,
  replay: null,
  prep: null,
  tactical: true,
  mapSize: 'medium',     // small | medium | large | huge | front | theater
  tierMaps: null,        // v15 /api/config.tier_maps（按段位自动选图；缺失时本地兜底）
  tierMapNote: '',
  bountyMeta: null,      // v15 /api/config.bounty_meta（5v5 歼灭赏金制）
  mapAuto: null,         // {source:'tier-war'|'armor5', tier, size, manual} 当前自动地图来源
  mapManual: false,      // 用户手动覆盖自动地图（切档位/重新选人/切阵容恢复自动）
  tierWarTier: null,     // 段位内战当前档位（自动地图）
  steel: 50,             // 钢墙数量 0..100（默认 50）
  player: null,          // 当前登录玩家档案（免密登录）
  leaderboard: [],
  worlds: null,          // 最近一次世界赛数据
  worldsLoading: false,
  worldsError: '',
  ranked: null,          // 最近一次排位数据（{name, ranked, lobby, ladder, rules, tier_order}）
  rankedLoading: false,
  rankedError: '',
  rankedName: '',
  rankedTestTL: null,    // 仅测试用：__tankApi.startRanked({timeLimit}) 记住的时长
  lastRanked: false,     // 当前结算是否排位（决定「再来一局」走排位）
  frame: 0,
  playing: false,
  speed: 1,
  live: null,
  overlayVisible: false,
  resultShown: false,
  mapEpoch: 0,
  camMode: 'overview',   // overview | follow（AI 回放默认全景；实时玩家默认跟随）
  camLock: null,         // {key, team, slot} 锁定的坦克；覆盖自动跟随
  camFollow: { key: null, since: null },  // 自动跟随目标 + 粘性起始时间（按对局时间）
  spectate: 'all',       // all | A | B（回放观战迷雾视角）
  cam: { x: 0, y: 0, cx: 0, cy: 0, tcx: 0, tcy: 0, zoom: 1, tzoom: 1, init: false, manual: false, lastT: 0 },
  bigStage: false,       // 🖥 大屏模式：隐藏左侧配置，画布铺满
  tour: null,
  loopError: '',
  ranks: [],
  rankNote: '',
  rankLadder: [],
  tacticsMeta: null,
  bigMeta: null,        // /api/config.bigbattle_meta（可选）
  royaleMeta: null,     // /api/config.royale_meta（可选）
  bigOpts: null,        // 最近一次大战场请求（再来一局）
  royaleOpts: null,     // 最近一次吃鸡请求（再来一局）
  resultKind: null      // 'big' | 'royale' | 'match'
};

var input = {
  keys: { up: false, down: false, left: false, right: false, fire: false },
  mouse: { x: 480, y: 320, cx: null, cy: null, inside: false, seen: false, down: false }
};
var KEYMAP = { KeyW: 'up', ArrowUp: 'up', KeyS: 'down', ArrowDown: 'down', KeyA: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right', Space: 'fire' };

var els = {};
var ctx = null;
var lastCssW = 0;
var lastDpr = 0;
var lastTick = 0;
var frameCount = 0;
var booted = false;
var toastTimer = null;
var botsReqSeq = 0;
var botsRetryTimer = 0;
var botsRetryCount = 0;
var lastAutoBotsAt = 0;
var BOTS_RETRY_DELAYS = [800, 1600, 3000, 5000, 8000];
var playerReqSeq = 0;
var playerBusy = false;
var worldsReqSeq = 0;
var worldsAbort = null;
var rankReqSeq = 0;
var camNow = null;                 // 当前帧镜头：{mode,x,y,w,h,sx,sy,ox,oy,cssW,cssH}
var miniMapCache = { key: '', canvas: null };
var miniMapRect = null;            // 小地图屏幕矩形（CSS 像素），供点击移动镜头
var camDrag = { active: false, sx: 0, sy: 0, cx: 0, cy: 0, moved: false, t: 0 };
var camBtnSig = '';
var spectateSig = '';
var camFollowLog = [];             // 自动跟随切目标记录（调试/测试：{t,key,reason}）
var tacticsSig = '';               // 战术条 DOM 缓存签名

/* ======================================================================
 * 2. 小工具
 * ==================================================================== */
function $(id){ return document.getElementById(id); }
function on(target, ev, fn){ if (target && target.addEventListener) target.addEventListener(ev, fn); }
function esc(s){
  return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  });
}
function clamp(v, a, b){ return v < a ? a : (v > b ? b : v); }
function num(v, d){
  var n = Number(v);
  return isFinite(n) ? n : (d || 0);
}
function normAngle(a){
  a = a % 360;
  if (a < 0) a += 360;
  return a;
}
function shortestAngle(a, b){
  var d = ((b - a) % 360 + 540) % 360 - 180;
  return d;
}
function lerpAngle(a, b, t){
  return a + shortestAngle(a, b) * t;
}
function fmtClock(sec){
  sec = Math.max(0, Math.floor((Number(sec) || 0) + 1e-6));
  var m = Math.floor(sec / 60), s = sec % 60;
  return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
}
function fmtSec(sec){
  return (Number(sec) || 0).toFixed(1);
}
function hexA(hex, a){
  var h = String(hex == null ? '' : hex).replace('#', '');
  if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
  if (h.length !== 6) return 'rgba(255,255,255,' + a + ')';
  var r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
  if (!isFinite(r) || !isFinite(g) || !isFinite(b)) return 'rgba(255,255,255,' + a + ')';
  return 'rgba(' + r + ',' + g + ',' + b + ',' + a + ')';
}
var toneCache = {};
function tone(hex, f){
  var key = String(hex) + '|' + f;
  if (toneCache[key]) return toneCache[key];
  var h = String(hex || '#ffb84d').replace('#', '');
  if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
  var r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
  if (!isFinite(r) || !isFinite(g) || !isFinite(b)) { r = 255; g = 184; b = 77; }
  var rr, gg, bb;
  if (f >= 0) { rr = r + (255 - r) * f; gg = g + (255 - g) * f; bb = b + (255 - b) * f; }
  else { var k = 1 + f; rr = r * k; gg = g * k; bb = b * k; }
  var out = 'rgb(' + Math.round(rr) + ',' + Math.round(gg) + ',' + Math.round(bb) + ')';
  toneCache[key] = out;
  return out;
}
function tileHash(x, y){
  var h = ((x | 0) * 73856093) ^ ((y | 0) * 19349663);
  h = (h ^ (h >>> 13)) >>> 0;
  return h;
}
function puKey(x, y, typeIdx){
  return Math.round(num(x, 0)) + ',' + Math.round(num(y, 0)) + ',' + (typeIdx | 0);
}
function powerupMetaOf(t){
  if (typeof t === 'number') return POWERUP_META[t] || POWERUP_META[0];
  for (var i = 0; i < POWERUP_META.length; i++) if (POWERUP_META[i].key === t) return POWERUP_META[i];
  return POWERUP_META[0];
}
function tileAt(grid, x, y){
  if (!grid) return 0;
  var c = Math.floor(x / TILE), r = Math.floor(y / TILE);
  if (c < 0 || c >= COLS || r < 0 || r >= ROWS) return T_STEEL;
  return grid[r * COLS + c];
}
function nearSteel(grid, x, y, rad){
  if (!grid) return false;
  if (tileAt(grid, x, y) === T_STEEL) return true;
  return tileAt(grid, x + rad, y) === T_STEEL || tileAt(grid, x - rad, y) === T_STEEL ||
         tileAt(grid, x, y + rad) === T_STEEL || tileAt(grid, x, y - rad) === T_STEEL;
}
function roundRect(g, x, y, w, h, r){
  if (w < 0) { x += w; w = -w; }
  if (h < 0) { y += h; h = -h; }
  if (w < 2 * r) r = w / 2;
  if (h < 2 * r) r = h / 2;
  if (r < 0) r = 0;
  g.beginPath();
  g.moveTo(x + r, y);
  g.arcTo(x + w, y, x + w, y + h, r);
  g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r);
  g.arcTo(x, y, x + w, y, r);
  g.closePath();
}
function mkEl(tag, cls, text){
  var e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

/* ---------- 动态场地尺寸（小/中/大/超大/前线/战区） ---------- */
function sizeMeta(id){
  for (var i = 0; i < SIZE_OPTIONS.length; i++) if (SIZE_OPTIONS[i].id === id) return SIZE_OPTIONS[i];
  return null;
}
function mapSizeLabel(id){
  var m = sizeMeta(id);
  return m ? m.label : String(id || '');
}
function setArena(cols, rows, tile, force){
  cols = clamp(Math.round(num(cols, DEFAULT_ARENA.cols)), 8, 200);
  rows = clamp(Math.round(num(rows, DEFAULT_ARENA.rows)), 8, 150);
  tile = clamp(Math.round(num(tile, DEFAULT_ARENA.tile)), 8, 64);
  var changed = cols !== COLS || rows !== ROWS || tile !== TILE;
    COLS = cols; ROWS = rows; TILE = tile;
    ARENA_W = COLS * TILE; ARENA_H = ROWS * TILE;
    if (changed || force) {
      // 画布视口固定 3:2（960×640 逻辑坐标），地图变大不再改变画布比例/把单位缩小。
      if (els.cv && els.cv.style) { try { els.cv.style.aspectRatio = '3 / 2'; } catch (e) {} }
      resizeCanvas();
    }
    if (changed) { state.cam.init = false; state.cam.manual = false; state.cam.lastT = 0; camDrag.active = false; camNow = null; miniMapRect = null; }
  }
function resetArena(){ setArena(DEFAULT_ARENA.cols, DEFAULT_ARENA.rows, DEFAULT_ARENA.tile, true); }
function applyReplayArena(rep, prep){
  var cols = 0, rows = 0, tile = 0;
  if (rep) {
    cols = num(rep.cols, 0); rows = num(rep.rows, 0); tile = num(rep.tile, 0);
    if ((!cols || !rows) && rep.size) { var sm = sizeMeta(rep.size); if (sm) { cols = sm.cols; rows = sm.rows; } }
  } else if (prep && prep.arena) {
    cols = prep.arena.cols; rows = prep.arena.rows; tile = prep.arena.tile;
  }
  setArena(cols || DEFAULT_ARENA.cols, rows || DEFAULT_ARENA.rows, tile || DEFAULT_ARENA.tile, true);
}
function setMapSize(id){
  var m = sizeMeta(id);
  if (!m) return false;
  state.mapSize = m.id;
  updateMapSizeUI();
  return true;
}
  function updateMapSizeUI(){
    if (!els.mapSizeRow) return;
    try {
      var btns = document.querySelectorAll('#mapSizeRow [data-size]');
      for (var i = 0; i < btns.length; i++) btns[i].classList.toggle('on', btns[i].getAttribute('data-size') === state.mapSize);
    } catch (e) {}
    updateMapModeHint();
  }
  function updateMapModeHint(){
    var el = els.mapModeHint;
    if (!el) return;
    var m = sizeMeta(state.mapSize);
    if (!m) return;
    el.textContent = '当前：' + m.label + ' · 观战默认全景 / 实时跟随玩家；滚轮缩放 0.75×~3× · 点坦克或 A1/B1 编号锁定 · 点小地图移动' +
      ' · 待机固定 3:2' + (state.bigStage ? '' : '；🖥 大屏可放大');
  }
  /* ---------- v15 按段位自动选图（5v5 段位内战 / 联合作战 5v5 / 排位） ---------- */
  var TIER_MAP_FALLBACK = { '青铜': 'small', '白银': 'small', '黄金': 'medium', '铂金': 'medium', '钻石': 'large', '大师': 'large', '王者': 'huge', '巅峰': 'huge' };
  var TIER_LEVEL = { '青铜': 0, '白银': 1, '黄金': 2, '铂金': 3, '钻石': 4, '大师': 5, '王者': 6, '巅峰': 7 };
  var AUTO_MAP_ORDER = ['small', 'medium', 'large', 'huge'];
  var TIER_MAP_GROUPS_FALLBACK = [
    { tiers: ['青铜', '白银'], size: 'small', size_label: '小 24×16', label: '青铜/白银' },
    { tiers: ['黄金', '铂金'], size: 'medium', size_label: '中 30×20', label: '黄金/铂金' },
    { tiers: ['钻石', '大师'], size: 'large', size_label: '大 40×26', label: '钻石/大师' },
    { tiers: ['王者', '巅峰'], size: 'huge', size_label: '超大 48×30', label: '王者/巅峰' }
  ];
  function tierMapGroupsRaw(){
    if (state.tierMaps && Array.isArray(state.tierMaps.groups) && state.tierMaps.groups.length) {
      var out = state.tierMaps.groups.filter(function(g){ return g && Array.isArray(g.tiers) && g.tiers.length && sizeMeta(g.size || (TIER_MAP_FALLBACK[g.tiers[0]])); });
      if (out.length) return out;
    }
    return TIER_MAP_GROUPS_FALLBACK;
  }
  function tierMapTable(){
    var out = {}, k;
    for (k in TIER_MAP_FALLBACK) out[k] = TIER_MAP_FALLBACK[k];
    var src = null;
    if (state.tierMaps && state.tierMaps.size_by_tier && typeof state.tierMaps.size_by_tier === 'object') src = state.tierMaps.size_by_tier;
    else if (state.ranked && state.ranked.rules && state.ranked.rules.size_by_tier && typeof state.ranked.rules.size_by_tier === 'object') src = state.ranked.rules.size_by_tier;
    if (src) {
      for (k in src) if (TIER_MAP_FALLBACK.hasOwnProperty(k) && sizeMeta(src[k])) out[k] = src[k];
    } else if (state.tierMaps && Array.isArray(state.tierMaps.groups) && state.tierMaps.groups.length) {
      state.tierMaps.groups.forEach(function(g){
        if (!g || !Array.isArray(g.tiers) || !sizeMeta(g.size)) return;
        g.tiers.forEach(function(t){ if (out.hasOwnProperty(t)) out[t] = g.size; });
      });
    }
    return out;
  }
  function tierMapSize(tier){ var t = String(tier || '').trim(); var tb = tierMapTable(); return (tb[t] && sizeMeta(tb[t])) ? tb[t] : null; }
  function tierMapLabel(tier){ var s = tierMapSize(tier); return s ? mapSizeLabel(s) : ''; }
  function tierMapGroupsText(){
    return tierMapGroupsRaw().map(function(g){
      var sz = sizeMeta(g.size) || sizeMeta(tierMapSize(g.tiers[0]) || 'medium');
      var lbl = g.size_label || (sz ? sz.label : mapSizeLabel(g.size));
      return g.tiers.join('/') + ' ' + lbl;
    }).join(' / ');
  }
  function tierMapNoteText(){ return '地图按段位：' + tierMapGroupsText(); }
  function tierMapConfigNote(){
    return (state.tierMaps && state.tierMaps.note) || (state.ranked && state.ranked.rules && state.ranked.rules.tier_size_note) || state.tierMapNote || '';
  }
  function rankTierMapLine(lb, rules){
    rules = rules || {};
    var size = (lb && lb.size) || rules.size || 'medium';
    if (!sizeMeta(size)) size = 'medium';
    var out = tierMapNoteText() + '；本局：' + mapSizeLabel(size) + '（' + size + '）';
    // 后端 rules.tier_size_note 里若有额外说明（如世界赛/巅峰选拔沿用各自地图），补充在括号里
    var extra = String(rules.tier_size_note || '');
    var em = extra.match(/（([^（）]*(?:世界赛|选拔)[^（）]*)）/);
    if (em) out += '（' + em[1] + '）';
    return out;
  }
  function mapAutoConditions(){
    if (state.mode === 'live') return false;
    if (state.live && state.live.ranked && !state.live.done) return false;
    return !!(state.tactical && state.slots && state.slots.A && state.slots.B && state.slots.A.length === 5 && state.slots.B.length === 5);
  }
  function teamTierAvg(slots){
    var sum = 0, n = 0;
    (slots || []).forEach(function(id){
      if (!id || id === PLAYER_ID) return;
      var b = getBot(id); var r = b && b.rank;
      if (r && TIER_LEVEL[r] != null) { sum += TIER_LEVEL[r]; n++; }
    });
    return n ? sum / n : null;
  }
  function armor5AutoMap(){
    var a = teamTierAvg(state.slots.A), b = teamTierAvg(state.slots.B);
    var vals = []; if (a != null) vals.push(a); if (b != null) vals.push(b);
    if (!vals.length) return null;
    var m = Math.floor(Math.max.apply(Math, vals) / 2);
    return AUTO_MAP_ORDER[clamp(m, 0, 3)];
  }
  function updateMapIntroHints(){
    var note = $('mapTierNote');
    if (note) {
      var base = tierMapNoteText() + '；5v5 联合作战按阵容段位自动选图（可手动改）；前线/战区 = 自定义/大乱斗；' + bountyRuleShortText() + '。';
      if (note.textContent !== base) note.textContent = base;
    }
    var el = $('mapAutoHint'); if (!el) return;
    var txt = '', cls = '';
    if (state.tierWarTier) {
      var tl = tierMapLabel(state.tierWarTier) || mapSizeLabel(state.mapSize);
      if (state.mapManual && state.mapAuto && state.mapAuto.source === 'tier-war' && state.mapAuto.manual) {
        txt = '🎯 段位内战：' + state.tierWarTier + ' 档地图为 ' + tl + '；已手动改为 ' + mapSizeLabel(state.mapSize) + '（切换档位 / 重新选人恢复自动）'; cls = 'manual';
      } else {
        txt = '🎯 段位内战：' + state.tierWarTier + ' 档 → 自动地图 ' + tl + '（可手动改）'; cls = 'auto';
      }
    } else if (mapAutoConditions()) {
      var am = armor5AutoMap();
      var manual = !!(state.mapManual && state.mapAuto && state.mapAuto.source === 'armor5' && state.mapAuto.manual);
      if (manual) { txt = '🎯 5v5 联合作战：已手动改为 ' + mapSizeLabel(state.mapSize) + '（切阵容 / 模式 / 人数恢复按段位自动）'; cls = 'manual'; }
      else if (am) { txt = '🎯 5v5 联合作战按阵容段位自动选图：' + mapSizeLabel(am) + '（可手动改）'; cls = 'auto'; }
      else { txt = '🎯 5v5 联合作战按阵容段位自动选图（当前阵容段位不足/未定级，保持手动地图；可手动改）'; }
    }
    el.textContent = txt; el.hidden = !txt;
    el.className = 'map-auto-hint' + (cls ? ' ' + cls : '');
  }
  function updateTierWarHint(){
    var el = $('tierWarHint'); if (!el) return;
    var base = '点段位 = 该档 5v5 排位局内战（无玩家）；自动选图：青铜/白银 小 24×16 · 黄金/铂金 中 30×20 · 钻石/大师 大 40×26 · 王者/巅峰 超大 48×30（可手动改，切档位恢复自动）；' + bountyRuleShortText() + '；AI 池与本档构成按当前 ranks.json 动态读取；选完可继续调钢墙，再点「开始对局」。';
    if (state.tierWarTier) {
      var tl = tierMapLabel(state.tierWarTier) || mapSizeLabel(state.mapSize);
      if (state.mapManual && state.mapAuto && state.mapAuto.source === 'tier-war' && state.mapAuto.manual) {
        el.textContent = '已选 ' + state.tierWarTier + ' 局内战；地图已手动改为 ' + mapSizeLabel(state.mapSize) + '（切换档位 / 重新选人恢复按段位自动：' + state.tierWarTier + ' → ' + tl + '）；' + bountyRuleShortText() + '。';
      } else {
        el.textContent = '已选 ' + state.tierWarTier + ' 局内战；自动地图：' + tl + '（可手动改，切档位恢复自动）；' + bountyRuleShortText() + '。';
      }
    } else el.textContent = base;
  }
  function applyAutoMap(source, tier, opts){
    opts = opts || {};
    var id = null, tierTxt = '';
    if (source === 'tier-war') { tierTxt = String(tier || state.tierWarTier || ''); id = tierMapSize(tierTxt); }
    else if (source === 'armor5') { id = armor5AutoMap(); }
    if (!id || !sizeMeta(id)) {
      if (source === 'tier-war') { state.mapAuto = null; state.mapManual = false; }
      updateMapIntroHints(); updateTierWarHint();
      return null;
    }
    state.mapManual = false;
    state.mapAuto = { source: source, tier: tierTxt || null, size: id, manual: false };
    if (state.mapSize !== id) setMapSize(id); else updateMapSizeUI();
    updateMapIntroHints(); updateTierWarHint();
    return id;
  }
  function refreshArmorAutoMap(opts){
    opts = opts || {};
    if (state.tierWarTier) {
      if (!(state.mapManual && state.mapAuto && state.mapAuto.source === 'tier-war' && state.mapAuto.manual)) applyAutoMap('tier-war', state.tierWarTier, { quiet: true });
      updateMapIntroHints(); updateTierWarHint();
      return;
    }
    if (mapAutoConditions()) {
      if (state.mapManual && state.mapAuto && state.mapAuto.source === 'armor5' && state.mapAuto.manual) { updateMapIntroHints(); return; }
      applyAutoMap('armor5', null, { quiet: true });
    } else if (state.mapAuto && state.mapAuto.source === 'armor5') {
      state.mapAuto = null; state.mapManual = false;
      updateMapIntroHints(); updateTierWarHint();
    } else { updateMapIntroHints(); updateTierWarHint(); }
  }
  function onLineupModeChange(source){
    source = source || 'lineup';
    // 重新选人 / 切换模式 / 应用预设：退出段位内战自动与手动覆盖，按新阵容重新判断装甲 5v5 自动选图
    if (state.tierWarTier || (state.mapAuto && state.mapAuto.source === 'tier-war')) {
      state.tierWarTier = null; state.mapAuto = null; state.mapManual = false;
    } else if (source === 'preset' || (state.mapAuto && state.mapAuto.source === 'armor5')) {
      state.mapAuto = null; state.mapManual = false;
    }
    refreshArmorAutoMap({ quiet: true });
    updateMapIntroHints(); updateTierWarHint();
  }
  function onUserMapClick(id){
    var m = sizeMeta(id); if (!m) return;
    var autoActive = !!(state.mapAuto && (state.mapAuto.source === 'tier-war' || state.mapAuto.source === 'armor5'));
    setMapSize(id);
    if (autoActive) {
      state.mapManual = true;
      if (state.mapAuto) state.mapAuto.manual = true;
      var restore = (state.mapAuto && state.mapAuto.source === 'tier-war') ? '切换档位 / 重新选人' : '切换阵容 / 模式 / 人数';
      toast('地图已手动改为 ' + m.label + '（' + restore + '后恢复按段位自动）');
    }
    updateMapIntroHints(); updateTierWarHint();
  }
  function refreshTierMapState(){
    try { syncTierWarTitles(); } catch (e) {}
    if (state.tierWarTier) {
      if (!(state.mapManual && state.mapAuto && state.mapAuto.source === 'tier-war' && state.mapAuto.manual)) applyAutoMap('tier-war', state.tierWarTier, { quiet: true });
    } else refreshArmorAutoMap({ quiet: true });
    updateMapIntroHints(); updateTierWarHint();
  }
  function setBigStage(on){
    on = !!on;
    if (state.bigStage === on) return;
    state.bigStage = on;
    document.body.classList.toggle('big-stage', on);
    if (els.btnBig) {
      els.btnBig.textContent = on ? '🖥 标准视图' : '🖥 大屏';
      els.btnBig.classList.toggle('on', on);
      els.btnBig.title = on ? '退出大屏，恢复左侧配置' : '大屏模式：隐藏左侧配置，把战场画布放到最大（再点退出）';
    }
    state.cam.init = false;
    state.cam.manual = false;
    try { resizeCanvas(); } catch (e) {}
    updateMapModeHint();
    renderOnce();
    toast(on ? '已进入大屏：画布放大（再点「🖥 标准视图」恢复左侧配置）' : '已退出大屏：恢复左侧配置');
  }
function arenaInfo(){ return { cols: COLS, rows: ROWS, tile: TILE, w: ARENA_W, h: ARENA_H, mapSize: state.mapSize }; }
function ensureDefaultArena(){
  if (ARENA_W !== 960 || ARENA_H !== 640 || TILE !== 32 || COLS !== 30 || ROWS !== 20) resetArena();
}

/* ======================================================================
 * 3. toast / 加载遮罩 / 网络
 * ==================================================================== */
function toast(msg, isErr){
  if (!els.toast) return;
  els.toast.textContent = String(msg == null ? '' : msg);
  els.toast.className = 'toast show' + (isErr ? ' err' : '');
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(function(){
    if (els.toast) els.toast.className = 'toast' + (isErr ? ' err' : '');
  }, 3000);
}
function setLoading(v, text, sub){
  state.loading = !!v;
  if (!els.loadVeil) return;
  els.loadVeil.hidden = !v;
  if (v) {
    if (text != null && els.loadText) els.loadText.textContent = text;
    if (els.loadSub) els.loadSub.textContent = sub != null ? sub : '';
  } else if (els.loadSub) {
    els.loadSub.textContent = '';
  }
}
async function fetchJSON(url, opts, timeoutMs){
  var ctrl = null, timer = 0;
  if (typeof AbortController !== 'undefined' && timeoutMs) {
    ctrl = new AbortController();
    timer = setTimeout(function(){ try { ctrl.abort(); } catch (e) {} }, timeoutMs);
  }
  var options = Object.assign({ cache: 'no-store' }, opts || {});
  if (ctrl) options.signal = ctrl.signal;
  try {
    var resp = await fetch(url, options);
    var data = null;
    try { data = await resp.json(); } catch (e) {
      throw new Error('服务返回异常（HTTP ' + (resp && resp.status != null ? resp.status : '?') + '）');
    }
    return data;
  } catch (err) {
    if (err && err.name === 'AbortError') throw new Error('请求超时');
    throw err;
  } finally {
    if (timer) clearTimeout(timer);
  }
}
function getJSON(url, timeoutMs){ return fetchJSON(url, { method: 'GET' }, timeoutMs || 15000); }
function postJSON(url, body, timeoutMs){ return fetchJSON(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }, timeoutMs || 30000); }

/* ======================================================================
 * 3.5 音效与回放事件分发（委托给 web/js/audio.js 与 web/js/juice.js）
 * ==================================================================== */
function updateSoundBtn(){
  if (!els.btnSound) return;
  var on = window.TankAudio ? window.TankAudio.isEnabled() : audio.enabled;
  audio.enabled = on;
  els.btnSound.textContent = on ? '🔊' : '🔇';
  els.btnSound.title = on ? '音效：开（点击静音）' : '音效：关（点击开启）';
  els.btnSound.setAttribute('aria-pressed', on ? 'true' : 'false');
  els.btnSound.classList.toggle('muted', !on);
}
function unlockAudio(){
  audio.unlocked = true;
  if (window.TankAudio) window.TankAudio.unlock();
}
function setSoundEnabled(v, silent){
  audio.enabled = !!v;
  if (window.TankAudio) window.TankAudio.setEnabled(audio.enabled, silent);
  updateSoundBtn();
}
function playEventSound(type, opts){
  if (window.TankAudio) window.TankAudio.play(type, opts);
}
function playResultSound(winner, playerTeam){
  var type;
  if (winner === 0 || winner === 1) type = (playerTeam != null && winner !== playerTeam) ? 'lose' : 'win';
  else type = 'draw';
  playEventSound(type, null);
}
function replayAudioAdvance(){
  var prep = state.prep;
  if (!prep) return;
  var maxF = prep.maxFrame;
  var cur = Math.min(maxF, Math.floor(state.frame + 1e-6));
  if (cur < audio.replayCursor) { audio.replayCursor = cur; return; }
  var tanksRef = state.lastDraw ? state.lastDraw.tanks : null;
  for (var k = audio.replayCursor + 1; k <= cur; k++) {
    var evs = prep.eventsByTick.get(k);
    if (!evs) continue;
    for (var i = 0; i < evs.length; i++) {
      var e = evs[i];
      if (!e || !e.type) continue;
      playEventSound(e.type, e);
      if (window.TankJuice) window.TankJuice.onEvent(e, { playerIdx: -1, tanks: tanksRef });
    }
  }
  audio.replayCursor = cur;
}

/* ======================================================================
 * 4. 阵容配置
 * ==================================================================== */
function getBot(id){
  if (!id) return null;
  for (var i = 0; i < state.bots.length; i++) if (state.bots[i].id === id) return state.bots[i];
  return null;
}
function findPlayerSlot(exceptTeam, exceptIdx){
  var teams = ['A', 'B'];
  for (var t = 0; t < teams.length; t++) {
    var team = teams[t];
    var arr = state.slots[team] || [];
    for (var i = 0; i < arr.length; i++) {
      if (team === exceptTeam && i === exceptIdx) continue;
      if (arr[i] === PLAYER_ID) return { team: team, idx: i };
    }
  }
  return null;
}
function collectUsed(){
  var s = {};
  ['A', 'B'].forEach(function(team){
    (state.slots[team] || []).forEach(function(v){ if (v && v !== PLAYER_ID) s[v] = true; });
  });
  return s;
}
function pickDefaultBot(used){
  var ok = state.bots.filter(function(b){ return b.ok !== false && !b.train; });
  var any = ok.length ? ok : state.bots;
  if (!any.length) return null;
  for (var i = 0; i < any.length; i++) if (!used || !used[any[i].id]) return any[i].id;
  return any[0].id;
}
function botsFailedCount(){
  var n = 0;
  for (var i = 0; i < state.bots.length; i++) if (state.bots[i].ok === false) n++;
  return n;
}
function repairSlots(){
  ['A', 'B'].forEach(function(team){
    if (!state.slots[team] || !state.slots[team].length) state.slots[team] = [null];
    if (state.slots[team].length > 10) state.slots[team].length = 10;
  });
  var used = collectUsed();
  ['A', 'B'].forEach(function(team){
    var arr = state.slots[team];
    for (var i = 0; i < arr.length; i++) {
      var v = arr[i];
      if (v === PLAYER_ID) continue;
      var b = v ? getBot(v) : null;
      if (v && (!b || b.ok === false)) {
        delete used[v];
        var rep = pickDefaultBot(used);
        arr[i] = rep;
        if (rep) used[rep] = true;
      } else if (!v && state.bots.length) {
        var rep2 = pickDefaultBot(used);
        arr[i] = rep2;
        if (rep2) used[rep2] = true;
      } else if (!v && !state.bots.length) {
        arr[i] = null;
      }
    }
  });
}
function lineupInfo(){
  var A = (state.slots.A || []).slice(), B = (state.slots.B || []).slice();
  var info = { ok: false, error: '', a: [], b: [], hasPlayer: false, playerCount: 0 };
  if (!state.bots.length) {
    info.error = state.botsError ? ('算法库加载失败：' + state.botsError) : (state.botsLoaded ? '算法库为空，请把 .py 放进 bots/ 后重新扫描' : '算法库尚未加载完成');
    return info;
  }
  var players = 0;
  var specs = [['A', A, info.a], ['B', B, info.b]];
  for (var s = 0; s < specs.length; s++) {
    var team = specs[s][0], arr = specs[s][1], out = specs[s][2];
    if (!arr.length) { info.error = team + ' 队没有坦克'; return info; }
    for (var i = 0; i < arr.length; i++) {
      var id = arr[i];
      if (!id) { info.error = team + ' 队 ' + (i + 1) + ' 号位还没选择算法'; return info; }
      if (id === PLAYER_ID) { players++; out.push(id); continue; }
      var bot = getBot(id);
      if (!bot) { info.error = '算法「' + id + '」已不存在，请重新选择'; return info; }
      if (bot.ok === false) { info.error = '算法「' + bot.name + '」加载失败：' + (bot.error || '未知错误'); return info; }
      out.push(id);
    }
  }
  if (players > 1) { info.error = '全场最多只能有 1 台玩家坦克'; return info; }
  info.playerCount = players;
  info.hasPlayer = players === 1;
  info.ok = true;
  return info;
}
function validateLineup(){
  var info = lineupInfo();
  if (!info.ok) { toast(info.error || '阵容不可用', true); return null; }
  return { a: info.a, b: info.b, hasPlayer: info.hasPlayer };
}
function metaFromLineup(lineup){
  var out = [];
  var seq = 0;
  [['a', 0], ['b', 1]].forEach(function(pair){
    var key = pair[0], team = pair[1];
    (lineup[key] || []).forEach(function(id, slot){
      if (id === PLAYER_ID) {
        out.push({ idx: seq++, team: team, slot: slot, name: playerName() || '玩家', tag: '玩家', color: PLAYER_COLOR, is_player: true, id: PLAYER_ID });
      } else {
        var b = getBot(id);
        out.push({
          idx: seq++, team: team, slot: slot,
          name: b ? b.name : id, tag: b ? (b.tag || '') : '',
          color: b && b.color ? b.color : POS_PALETTE[seq % POS_PALETTE.length],
          is_player: false, id: id
        });
      }
    });
  });
  return out;
}
function normalizeMeta(raw, count){
  count = Math.max(0, count | 0);
  var arr = new Array(count);
  var i;
  for (i = 0; i < count; i++) arr[i] = null;
  (raw || []).forEach(function(m, k){
    if (!m) return;
    var idx = (typeof m.idx === 'number' && isFinite(m.idx)) ? m.idx : k;
    if (idx < 0 || idx >= count) return;
    var team = m.team === 1 ? 1 : 0;
    arr[idx] = {
      idx: idx, team: team,
      slot: m.slot != null ? m.slot : k,
      name: m.name || m.id || ('坦克 ' + (idx + 1)),
  tag: m.tag || '',
  color: m.color || POS_PALETTE[idx % POS_PALETTE.length],
  is_player: !!m.is_player,
  id: m.id || '',
  rank: m.rank || '',
  max_hp: m.max_hp != null ? m.max_hp : null
  };
  });
  for (i = 0; i < count; i++) {
    if (!arr[i]) {
      arr[i] = {
        idx: i, team: i < Math.ceil(count / 2) ? 0 : 1, slot: i,
        name: '坦克 ' + (i + 1), tag: '', color: POS_PALETTE[i % POS_PALETTE.length],
        is_player: false, id: ''
      };
    }
  }
  return arr;
}
function previewTanksFromSlots(){
  var out = [];
  var seq = 0;
  [['A', 0], ['B', 1]].forEach(function(pair){
    var team = pair[0], teamIdx = pair[1];
    (state.slots[team] || []).forEach(function(id, slot){
      if (!id) return;
      var meta;
      if (id === PLAYER_ID) meta = { name: playerName() || '玩家', tag: '玩家', color: PLAYER_COLOR, is_player: true, id: PLAYER_ID };
      else {
        var b = getBot(id);
        if (!b) return;
        meta = { name: b.name, tag: b.tag || '', color: b.color || POS_PALETTE[seq % POS_PALETTE.length], is_player: false, id: id };
      }
      out.push(Object.assign({}, meta, { idx: seq++, team: teamIdx, slot: slot, hp: TANK_HP, max_hp: TANK_HP, shield: 0, alive: true }));
    });
  });
  return out;
}
function previewTanksFromMeta(meta){
  return (meta || []).map(function(m){
    return Object.assign({}, m, { hp: TANK_HP, max_hp: TANK_HP, shield: 0, alive: true });
  });
}

var countBtns = { A: [], B: [] };
function buildCountButtons(){
  ['A', 'B'].forEach(function(team){
    var wrap = team === 'A' ? els.countA : els.countB;
    if (!wrap) return;
    wrap.innerHTML = '';
    countBtns[team] = [];
    for (var n = 1; n <= 10; n++) {
      (function(nn){
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = String(nn);
        b.title = '每队 ' + nn + ' 台坦克';
        b.addEventListener('click', function(){ setTeamCount(team, nn); });
        wrap.appendChild(b);
        countBtns[team].push(b);
      })(n);
    }
  });
}
function setTeamCount(team, n){
  n = clamp(n | 0, 1, 10);
  var arr = state.slots[team];
  var used = collectUsed();
  const requested=$('level'+team).dataset;
  const pool=requested.last && requested.common===requested.last ? state.bots.filter(b=>b.ok!==false && matchesLevel(b,requested.last)) : [];
  let start=arr.filter(id=>id!==PLAYER_ID).length;
  while (arr.length < n) {
    var rep = pool.length?pool[start++%pool.length].id:pickDefaultBot(used);
    arr.push(rep);
    if (rep) used[rep] = true;
  }
  if (arr.length > n) arr.length = n;
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  try { onLineupModeChange('lineup'); } catch (eLineup) {}
}
function setSlot(team, idx, value){
  var arr = state.slots[team];
  if (!arr || idx < 0 || idx >= arr.length) return;
  if (value === PLAYER_ID && findPlayerSlot(team, idx)) {
    toast('全场只能有 1 台玩家坦克，请先取消另一台 🎮 玩家', true);
    renderConfig();
    syncStatusUI();
    return;
  }
  arr[idx] = value || null;
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  try { onLineupModeChange('lineup'); } catch (eLineup) {}
}
function onSlotChange(team, idx, value){
  setSlot(team, idx, value);
}
const gptSeason = {"GPT-侧袭猎隼":{"wins":92,"losses":108,"draws":0,"games":200,"lp":0,"mmr":-200,"peak_lp":261,"tier":"青铜"},"GPT-破阵锤":{"wins":101,"losses":99,"draws":0,"games":200,"lp":319,"mmr":335,"peak_lp":446,"tier":"铂金"},"GPT-炮台":{"wins":101,"losses":99,"draws":0,"games":200,"lp":314,"mmr":315,"peak_lp":490,"tier":"铂金"},"GPT-鹰眼猎手":{"wins":106,"losses":94,"draws":0,"games":200,"lp":481,"mmr":515,"peak_lp":481,"tier":"钻石"},"GPT-近卫猛攻":{"wins":104,"losses":96,"draws":0,"games":200,"lp":381,"mmr":375,"peak_lp":468,"tier":"铂金"},"GPT-护卫哨":{"wins":108,"losses":92,"draws":0,"games":200,"lp":629,"mmr":615,"peak_lp":1021,"tier":"王者"},"GPT-护卫反制":{"wins":106,"losses":94,"draws":0,"games":200,"lp":499,"mmr":505,"peak_lp":693,"tier":"钻石"},"GPT-救援拦截":{"wins":110,"losses":90,"draws":0,"games":200,"lp":710,"mmr":725,"peak_lp":815,"tier":"王者"},"GPT-游骑追猎":{"wins":102,"losses":98,"draws":0,"games":200,"lp":419,"mmr":425,"peak_lp":472,"tier":"钻石"},"GPT-补枪":{"wins":99,"losses":101,"draws":0,"games":200,"lp":329,"mmr":335,"peak_lp":669,"tier":"铂金"},"GPT-弹球折射":{"wins":105,"losses":95,"draws":0,"games":200,"lp":476,"mmr":485,"peak_lp":639,"tier":"钻石"},"GPT-指挥协击":{"wins":143,"losses":57,"draws":0,"games":200,"lp":2402,"mmr":2435,"peak_lp":2402,"tier":"王者"}};
var groups = [
  ['经典阵容', '#ffbe70', ['全能_大师','全能_均衡','鹰眼','游骑兵','铁壁','猛攻']],
  ['职能专精', '#75caff', ['指挥官','护卫','弹球手','爆破手','拾荒者','伏击者']],
  ['GPT · 低级', '#70e5bc', ['GPT-直击','GPT-定点','GPT-绕行','GPT-跟枪']],
  ['GPT · 中级', '#80aaff', ['GPT-截击','GPT-拆墙','GPT-补给','GPT-反压']],
  ['GPT · 高级', '#ce9aff', ['GPT-统筹','GPT-破阵','GPT-侧袭','GPT-救援']],
  ["GPT 二代 · 低级","#7edfb2",["GPT-近卫猛攻","GPT-补枪","GPT-护卫哨","GPT-炮台"]],
  ["GPT 二代 · 中级","#78b5ff",["GPT-游骑追猎","GPT-破阵锤","GPT-护卫反制","GPT-鹰眼猎手"]],
  ["GPT 二代 · 高级","#d299f9",["GPT-指挥协击","GPT-弹球折射","GPT-救援拦截","GPT-侧袭猎隼"]],
  ['新锐挑战', '#ff9f6e', ['觉醒','夜枭','影刃','游隼','壁垒','火花','重炮','猎犬','狂澜','新星','老兵','铁砧']],
  ['训练 AI', '#f4a261', ['训练_简单','训练_中等','训练_困难']]
];
function botGroup(id){ return groups.find(group => group[2].includes(id)); }
// 驾驶员和车型分开；车型绑定车位。选车库和排位使用同一份服务器参数。
var fleet={A:[],B:[]}, catalog={types:{},skills:{}};
function armorOpts(){
  if (!$('armorOn').checked || !state.tactical) return null;
  return {mode:$('mission').value,fog:[$('fogA').checked,$('fogB').checked],hills:$('hillOn').checked,
    picks:['A','B'].flatMap(t=>state.slots[t].map((id,i)=>fleet[t][i]||''))};
}
function spec(name){
  const v=catalog.types[name];
  if (!v) return '按驾驶风格和队伍已有车型自动搭配';
  return '生命 '+v[0]+'　车速 '+v[1]+'　炮伤 '+v[2]+(name==='双星'?' ×2':'')+'　装填 '+v[3]+'s　射程 '+v[4]+'　弹射 '+v[6]+'　正甲 '+Math.round(v[7]*100)+'%　穿深 '+Math.round(v[8]*100)+'%　视野 '+v[9];
}
function abilities(name){
  return (catalog.types[name]||[]).slice(10).map((skill,k)=>{
    const [cd,desc]=catalog.skills[skill];
    return ['Q','E','空格'][k]+' '+skill+' · '+desc+(cd?' / '+cd+'s 冷却':'');
  }).join('　');
}
let currentGarage;
const rolesByHull={游骑:'机动突击',铁卫:'重甲前锋',双星:'双炮齐射',苍鹰:'远程狙击',回声:'多次弹射',白鲸:'医疗支援',蛛网:'减速控制',夜行:'高速侦察',雷鸣:'重炮爆发',蜂群:'近距速射',堡垒:'装甲支援',指挥:'全队增益'};
const difficult=['训练·简单','训练·中等','训练·困难','GPT·低级','GPT·中级','GPT·高级','GPT二代·低级','GPT二代·中级','GPT二代·高级',...RANK_TIERS.map(t=>t.id).reverse()];
function matchesLevel(b,v){
  if(!v)return true;
  if(v.startsWith('训练·'))return b.id===v.replace('·','_');
  if(v.startsWith('GPT·')||v.startsWith('GPT二代·'))return botGroup(b.id)?.[0].replace(/ /g,'')===v;
  return b.rank===v;
}
function fillLevel(team,level){
  if(!level || rankedLockInfo())return;
  const pool=state.bots.filter(b=>b.ok!==false && matchesLevel(b,level));
  if(!pool.length){ toast('没有符合条件的驾驶员，请重新扫描算法',true);return; }
  let i=0;
  state.slots[team]=state.slots[team].map(id=>id===PLAYER_ID?id:pool[i++%pool.length].id);
  renderConfig(); updateIdlePreviewHud();syncStatusUI();
  toast(team+' 队 · '+(i?'已配备 '+i+' 名'+level+' AI'+(i>pool.length?'（同档不足，重复选用）':''):'仅有玩家，增加坦克数后可配队友'));
}
function installLevels(){
  for(const team of ['A','B']){
    const sel=$('level'+team);
    difficult.forEach(v=>sel.add(new Option(v,v)));
    sel.onchange=()=>{sel.dataset.last=sel.value;fillLevel(team,sel.value);sel.value=''};
  }
  difficult.forEach(v=>$('driverFilter').add(new Option(v,v)));
}
function setVehicle(team,i,name){
  fleet[team][i]=name;
  if(name){$('armorOn').checked=true;setPace(true);$('missionBlock').hidden=false}
  renderConfig();

}
function vehicleSelect(team,i){
  const sel=mkEl('select','seatVehicle');
  if(!Object.keys(catalog.types).length){sel.add(new Option('未载入',''));sel.disabled=true;return sel}
  sel.setAttribute('aria-label',team+(i+1)+' 车型');
  sel.add(new Option(state.tactical&&$('armorOn').checked?'自动车型':'标准车',''));
  for(const name in catalog.types)sel.add(new Option(name,name));
  sel.value=state.tactical&&$('armorOn').checked?(fleet[team][i]||''):'';
  sel.title=sel.value?spec(sel.value)+'\n'+abilities(sel.value):'指定车型将开启战术重炮与联合作战';
  sel.onchange=()=>setVehicle(team,i,sel.value);
  return sel;
}
function showBook(selected,apply){
  const dlg=$('hullBook'),list=$('hullList'),compare=$('compareHull'),use=$('useHull');
  const names=Object.keys(catalog.types);
  if(!names.length){toast('车型尚未载入，请检查游戏服务',true);return}
  let active=names.includes(selected)?selected:names[0];
  compare.replaceChildren(new Option('选择对比车型',''));
  names.forEach(n=>compare.add(new Option(n,n)));
  function stats(name){
    const v=catalog.types[name];
    return [v[0],v[1],v[2]*(name==='双星'?2:1),v[3],v[4],v[5],v[6],Math.round(v[7]*100),Math.round(v[8]*100),v[9]];
  }
  function sheet(name){
    const values=stats(name),v=catalog.types[name],panel=mkEl('section','hullSheet');
    const title=mkEl('h2','',name); title.append(mkEl('small','',rolesByHull[name]));panel.append(title);
    const use3D = !!(window.Forge && Forge.config && Forge.config.deluxe && Forge.renderInspect);
    const artWrap=mkEl('div','hull-art-wrap' + (use3D ? ' is3d' : ''));
    const artCv=document.createElement('canvas'); artCv.className='hull-art';
    artCv.width = use3D ? 600 : 480; artCv.height = use3D ? 300 : 220;
    artCv.setAttribute('aria-label',name+' 外观预览');
    const tag=mkEl('span','hull-art-tag',rolesByHull[name]||''); tag.style.color=ARMOR_COLORS[name]||'#ffd166';
    artWrap.append(artCv,tag); panel.append(artWrap);
    if (use3D) {
      let ang = 2.44, zoom = 1.15, gunOff = 0.24, dragX = null;
      const bar = mkEl('div', 'inspect-bar');
      const bOut = mkEl('button', '', '−'), bPct = mkEl('button', '', '115%'), bIn = mkEl('button', '', '+'), bTur = mkEl('button', '', '转炮塔'), bRst = mkEl('button', '', '重置');
      [bOut, bPct, bIn, bTur, bRst].forEach(b => { b.type = 'button'; bar.append(b); });
      const hint = mkEl('span', 'inspect-hint', '拖动旋转 · 滚轮放大看细节');
      artWrap.append(hint, bar);
      const paint3d = () => {
        bPct.textContent = Math.round(zoom * 100) + '%';
        if (!Forge.renderInspect(artCv, name, ang, zoom, gunOff)) drawArmorPreview(artCv, name);
      };
      bOut.onclick = e => { e.stopPropagation(); zoom = clamp(zoom - 0.25, 0.75, 2.6); paint3d(); };
      bIn.onclick = e => { e.stopPropagation(); zoom = clamp(zoom + 0.25, 0.75, 2.6); paint3d(); };
      bPct.onclick = e => { e.stopPropagation(); zoom = zoom > 1.8 ? 1.15 : 2.1; paint3d(); };
      bTur.onclick = e => { e.stopPropagation(); gunOff = (gunOff + 0.75) % TAU; paint3d(); };
      bRst.onclick = e => { e.stopPropagation(); ang = 2.44; zoom = 1.15; gunOff = 0.24; paint3d(); };
      artWrap.onpointerdown = e => { if (e.target.closest('.inspect-bar')) return; dragX = e.clientX; artWrap.setPointerCapture(e.pointerId); };
      artWrap.onpointermove = e => { if (dragX !== null) { ang += (e.clientX - dragX) * 0.014; dragX = e.clientX; paint3d(); } };
      artWrap.onlostpointercapture = () => { dragX = null; };
      artWrap.addEventListener('wheel', e => {
        e.preventDefault();
        zoom = clamp(zoom + (e.deltaY < 0 ? 0.18 : -0.18), 0.75, 2.6);
        paint3d();
      }, { passive: false });
      requestAnimationFrame(paint3d);
    } else {
      drawArmorPreview(artCv,name);
    }
    const metrics=mkEl('div','hullMetrics');
    ['生命','车速','单轮炮伤','装填时间','射程','弹速','反弹','正面减伤','穿深','视距'].forEach((label,i)=>{
      const row=mkEl('div','measure'), num=values[i];
      row.append(mkEl('span','',label),mkEl('b','',i===2&&name==='双星'?v[2]+' × 2':num+(['',' px/s','',' s',' px',' px/s',' 次','%','%',' px'][i])));
      const bar=mkEl('i');bar.style.setProperty('--fill',(100*num/Math.max(...names.map(n=>stats(n)[i])))+'%');row.append(bar);metrics.append(row);
    });
    panel.append(metrics);
    v.slice(10).forEach((s,i)=>{
      let [cd,desc]=catalog.skills[s],line=mkEl('div','skillLine');
      line.append(mkEl('kbd','',['Q','E','空格'][i]),mkEl('b','',s),mkEl('em','',cd?cd+' 秒冷却':'100 能量'),mkEl('p','',desc));panel.append(line);
    });
    return panel;
  }
  function draw(){
    list.replaceChildren();
    names.forEach(n=>{
      let btn=mkEl('button','');
      const icon=document.createElement('canvas'); icon.className='hull-ico'; icon.width=138; icon.height=90;
      drawArmorPreview(icon,n);
      const txt=mkEl('span','hull-btn-text');
      txt.append(mkEl('b','',n),mkEl('small','',rolesByHull[n]||''));
      btn.append(icon,txt);
      btn.setAttribute('aria-pressed',n===active);
      btn.onclick=()=>{active=n;draw()};list.append(btn);
    });
    if(compare.value===active)compare.value='';
    for(const opt of compare.options)opt.disabled=opt.value===active;
    $('hullSheets').replaceChildren(sheet(active));
    if(compare.value)$('hullSheets').append(sheet(compare.value));
    use.hidden=!apply;use.textContent='选用 '+active;
  }
  use.onclick=()=>{dlg.close();apply?.(active)};
  compare.onchange=draw;
  draw();dlg.showModal();dlg.scrollTop=0;
}
async function loadCatalog(){
  try{
    const data=await getJSON('/api/armor',4000);
    if(!data?.types||!data.skills||!Object.keys(data.types).length)throw Error();
    catalog=data;
    window._chassisCd = {};
    for(const cn in catalog.types) window._chassisCd[cn] = catalog.types[cn][3] || 1.2;
    const sel=$('bodyChoice'),rank=$('rankBodyChoice');
    sel.replaceChildren(new Option('AI 自动选型',''));rank.replaceChildren();
    for(const name in catalog.types)for(const dom of [sel,rank])dom.add(new Option(name,name));
    rank.value='游骑';
    rank.onchange=()=>{
      $('rankSpec').textContent=spec(rank.value)+'　'+abilities(rank.value);
      const rp=$('rankBodyPreview'); if(rp) drawArmorPreview(rp,rank.value);
    };
    rank.onchange();if($('garage').open)loadBody(...currentGarage);$('serviceNotice').hidden=true;
    renderConfig();
  }catch(err){
    $('serviceNotice').hidden=false;
    if(location.hostname==='127.0.0.1' && location.port==='8765'){
      try{
        const info=await getJSON('http://127.0.0.1:8766/api/armor',1500);
        if(info?.types?.['游骑'] && info.skills?.['屏障']) $('newService').hidden=false;
      }catch(ignore){}
    }
  }
}
function initArmor(){
  installLevels();
  $('retryCatalog').onclick=loadCatalog;
  $('btnBook').onclick=()=>showBook();
  $('rankBook').onclick=()=>showBook($('rankBodyChoice').value,n=>{$('rankBodyChoice').value=n;$('rankBodyChoice').onchange()});
  $('bookDone').onclick=()=>$('hullBook').close();
  loadCatalog();
  $('mission').onchange=()=>{
    $('goalNote').textContent={
      '歼灭':'全歼敌方；时间到先比战功，再比剩余生命（赏金制）；击杀 +100 战功，悬赏 +100/杀（上限 500），击杀悬赏目标 = 100+悬赏；逆风方（人数或战功落后）每次击杀 → 2s 后 60% 血增援（每队 2 次），领先方击杀只拿战功。',
      '三点争夺':'占领 2 秒后每点每秒 +1，先得 60 分。',
      '搜打撤':'拾箱后回己方撤离圈独占 2 秒存货。阵亡掉包，先存 5 箱获胜。',
      '夺旗突袭':'独占对方旗区 4 秒，或全歼敌人。'
    }[$('mission').value];
    if($('mission').value==='搜打撤'){
      try{$('goalNote').textContent+=' 本地仓库 '+(localStorage.getItem('armor.depot.'+(playerName()||'guest'))||0)+' 箱。'}catch(e){}
    }
  };
  $('mission').onchange();
  $('armorOn').onchange=()=>{
    setPace(state.tactical);
    $('missionBlock').hidden=!$('armorOn').checked;
    renderConfig();
  };
  $('pilotQuick').onclick=()=>{
    if (!findPlayerSlot()) setSlot('A',0,PLAYER_ID);
    const t=state.slots.A.includes(PLAYER_ID)?'A':'B';
    openGarage(t,state.slots[t].indexOf(PLAYER_ID));
  };
}
function loadBody(team,index){
  currentGarage=[team,index];const select=$('bodyChoice');
  $('garageBook').onclick=()=>showBook(select.value,n=>{select.value=n;select.onchange()});
  select.value=fleet[team][index]||'';
  function details(){
    $('bodySpec').textContent=spec(select.value);
    $('bodySkills').textContent=abilities(select.value);
    const bp=$('bodyPreview'); if(bp) drawArmorPreview(bp,select.value);
  }
  select.onchange=()=>{
    setVehicle(team,index,select.value);
    details();
  };
  details();
}
/* ================= 木桩训练：配置弹窗 / 统计 / HUD ================= */
var TRAIN_PREF_KEY='tankbattle_train_v1';
var trainPref={hull:'游骑',dummies:3,hp:3000,powerups:false};
function loadTrainPref(){
  try{
    var raw=localStorage.getItem(TRAIN_PREF_KEY); if(!raw) return;
    var p=JSON.parse(raw); if(!p || typeof p!=='object') return;
    if(typeof p.hull==='string') trainPref.hull=p.hull;
    if([1,2,3,5].indexOf(p.dummies|0)>=0) trainPref.dummies=p.dummies|0;
    if([100,1000,3000,9999].indexOf(p.hp|0)>=0) trainPref.hp=p.hp|0;
    trainPref.powerups=!!p.powerups;
  }catch(e){}
}
function saveTrainPref(cfg){
  trainPref=Object.assign({},trainPref,cfg||{});
  try{ localStorage.setItem(TRAIN_PREF_KEY,JSON.stringify(trainPref)); }catch(e){}
}
function fillTrainHullOptions(selected){
  var sel=$('trainHull'); if(!sel) return;
  var names=Object.keys(catalog.types||{});
  if(!names.length) return;
  if(sel.options.length!==names.length){
    sel.replaceChildren();
    for(var i=0;i<names.length;i++) sel.add(new Option(names[i]+' · '+(rolesByHull[names[i]]||''),names[i]));
  }
  if(selected && catalog.types[selected]) sel.value=selected;
  else if(!catalog.types[sel.value]) sel.value=names[0];
}
function syncTrainDlg(cfg){
  cfg=Object.assign({},trainPref,cfg||{});
  fillTrainHullOptions(cfg.hull);
  var hull=$('trainHull').value||'游骑';
  $('trainHp').value=String(cfg.hp||3000);
  $('trainPowerups').checked=!!cfg.powerups;
  var cnt=cfg.dummies||3;
  document.querySelectorAll('#trainCountRow [data-train-count]').forEach(function(b){ b.classList.toggle('on',(b.getAttribute('data-train-count')|0)===cnt); });
  var cv=$('trainPreview'); if(cv) drawArmorPreview(cv,hull);
  var sp=$('trainSpec');
  if(sp) sp.innerHTML='<b>'+esc(hull)+'</b> · '+esc(rolesByHull[hull]||'')+'<br>'+esc(spec(hull))+'<br>'+esc(abilities(hull));
}
function readTrainCfg(){
  var hull=$('trainHull').value||'游骑';
  var hp=parseInt($('trainHp').value,10)||3000;
  var cnt=trainPref.dummies||3;
  document.querySelectorAll('#trainCountRow [data-train-count]').forEach(function(b){ if(b.classList.contains('on')) cnt=parseInt(b.getAttribute('data-train-count'),10)||cnt; });
  return {hull:hull,dummies:cnt,hp:hp,powerups:!!$('trainPowerups').checked};
}
function openTrainDlg(){
  if(state.busy){ toast('当前有对局正在启动/推演，稍候再试',true); return false; }
  if(rankedLockInfo && rankedLockInfo()){ toast('排位对局进行中，请先结束本局',true); return false; }
  if(state.mode==='live' && state.live && !state.live.done && !state.live.training){ toast('请先结束当前实时对局，再进入木桩训练',true); return false; }
  if(document.querySelector('dialog[open]')){ toast('请先关闭当前弹窗',true); return false; }
  if(!Object.keys(catalog.types||{}).length){ toast('车型尚未载入，请稍候或点击重试',true); return false; }
  var cfg=(state.live && state.live.training) ? Object.assign({},state.live.training) : Object.assign({},trainPref);
  syncTrainDlg(cfg);
  resetInputState();
  $('trainDlg').showModal();
  return true;
}
function closeTrainDlg(){ var d=$('trainDlg'); if(d && d.open) d.close(); }
function initTraining(){
  loadTrainPref();
  $('btnTrain').onclick=openTrainDlg;
  $('trainClose').onclick=closeTrainDlg;
  $('trainCancel').onclick=closeTrainDlg;
  $('trainHull').onchange=function(){ syncTrainDlg(readTrainCfg()); };
  $('trainHp').onchange=function(){ syncTrainDlg(readTrainCfg()); };
  $('trainPowerups').onchange=function(){ syncTrainDlg(readTrainCfg()); };
  $('trainCountRow').onclick=function(e){ var b=e.target.closest && e.target.closest('[data-train-count]'); if(!b) return; document.querySelectorAll('#trainCountRow [data-train-count]').forEach(function(x){ x.classList.toggle('on',x===b); }); syncTrainDlg(readTrainCfg()); };
  $('trainGo').onclick=function(){ startTraining(readTrainCfg()); };
  $('trainDlg').addEventListener('click',function(e){ if(e.target===$('trainDlg')) closeTrainDlg(); });
  if(els.trainHud) els.trainHud.onclick=function(e){
    var b=e.target.closest && e.target.closest('[data-train-act]'); if(!b) return;
    var act=b.getAttribute('data-train-act'), live=state.live;
    if(!live || !live.training) return;
    if(act==='clear'){ clearTrainStats(live); }
    else if(act==='reset'){ var cfg=Object.assign({},live.training); toast('已重置木桩与统计'); startTraining(cfg,true); }
    else if(act==='swap'){ openTrainDlg(); }
    else if(act==='full_energy' || act==='toggle_moving' || act==='heal_dummies'){
      postJSON('/api/training/action',{id:live.id,action:act},5000).then(function(){
        if(act==='full_energy') toast('⚡ 能量已充满且技能冷却重置');
        else if(act==='toggle_moving') toast('🎯 已切换木桩移动状态');
        else toast('♥ 木桩耐久已回满');
      }).catch(function(){});
    }
  };
}
function trainDisplay(live){
  var t=(live && live.train)||{}, b=(live && live.trainBase)||{};
  var damage=Math.max(0,num(t.damage,0)-num(b.damage,0));
  var hits=Math.max(0,num(t.hits,0)-num(b.hits,0));
  var shots=Math.max(0,num(t.shots,0)-num(b.shots,0));
  var kills=Math.max(0,num(t.kills,0)-num(b.kills,0));
  var elapsed=Math.max(0,num(t.elapsed,0)-num(b.elapsed,0));
  return {damage:damage,hits:hits,shots:shots,kills:kills,elapsed:elapsed,maxHit:num(t.max_hit,0),
    dps:elapsed>=0.25?damage/elapsed:0, dummies:(t.dummies||[]), dummyHp:num(t.dummy_hp,(live&&live.training&&live.training.hp)||3000),
    moving:!!t.moving, acc:shots?hits/shots*100:0};
}
function clearTrainStats(live){
  if(!live) return;
  var t=live.train||{};
  live.trainBase={damage:num(t.damage,0),hits:num(t.hits,0),shots:num(t.shots,0),kills:num(t.kills,0),elapsed:num(t.elapsed,0)};
  live._trainSig='';
  updateTrainHud(state.live && state.live.lastView);
  toast('统计已清空（木桩血量不变）');
}
function updateTrainHud(view){
  var live=state.live, box=els.trainHud;
  if(!box) return;
  if(!live || !live.training || live.done){ box.hidden=true; return; }
  box.hidden=false;
  var d=trainDisplay(live);
  var ds=d.dummies||[], aliveN=0, sumHp=0, sumCap=0;
  for(var i=0;i<ds.length;i++){ if(ds[i].alive) aliveN++; sumHp+=num(ds[i].hp,0); sumCap+=num(ds[i].cap,0); }
  var mvBtn = box.querySelector('[data-train-act="toggle_moving"]');
  if (mvBtn) { mvBtn.textContent = d.moving ? '🎯 移动靶：开' : '🎯 移动靶：关'; mvBtn.classList.toggle('on', d.moving); }
  var sig=[Math.round(d.damage),d.hits,d.shots,d.kills,Math.round(d.maxHit),(d.elapsed||0).toFixed(1),aliveN,Math.round(sumHp),Math.round(sumCap),d.moving?1:0].join('|');
  if(live._trainSig===sig) return;
  live._trainSig=sig;
  var stat=$('trainStats'); if(!stat) return;
  stat.innerHTML='<span class="tr-badge">🎯 靶场</span>'+
    '<span class="tr-stat" title="本次统计总伤害 ÷ 统计时长">DPS<b class="g">'+(d.elapsed>=0.25?d.dps.toFixed(1):'0.0')+'</b></span>'+
    '<span class="tr-stat">总伤害<b>'+Math.round(d.damage)+'</b></span>'+
    '<span class="tr-stat">命中/开火<b>'+d.hits+'/'+d.shots+'</b></span>'+
    '<span class="tr-stat">命中率<b>'+d.acc.toFixed(0)+'%</b></span>'+
    '<span class="tr-stat">最高单发<b>'+Math.round(d.maxHit)+'</b></span>'+
    '<span class="tr-stat">击破<b>'+d.kills+'</b></span>'+
    '<span class="tr-stat">木桩<b class="c">'+aliveN+'/'+ds.length+'</b> · 剩余 '+Math.round(sumHp)+'/'+Math.round(sumCap)+'</span>'+
    '<span class="tr-stat">时长<b>'+(d.elapsed||0).toFixed(1)+'s</b></span>';
}
/* ---------- v15 赏金制（战功/悬赏/击杀播报）；仅 5v5 歼灭（battle.bounty_on）显示 ---------- */
var bountyFeedSig = '';
function bountyRuleText(){
  var m = state.bountyMeta && typeof state.bountyMeta === 'object' ? state.bountyMeta : null;
  if (m && m.note) return String(m.note);
  var base = m && m.base != null ? num(m.base, 100) : 100;
  var per = m && m.per_kill != null ? num(m.per_kill, 100) : 100;
  var cap = m && m.cap != null ? num(m.cap, 500) : 500;
  var rmax = m && m.revive_max != null ? num(m.revive_max, 2) : 2;
  var rdelay = m && m.revive_delay != null ? num(m.revive_delay, 2) : 2;
  var rhp = Math.round((m && m.revive_hp_frac != null ? num(m.revive_hp_frac, 0.6) : 0.6) * 100);
  return '5v5 歼灭赏金制：击杀 +' + Math.round(base) + ' 战功；每次击杀使击杀者悬赏 +' + Math.round(per) + '（上限 ' + Math.round(cap) + '）；击杀悬赏目标 = ' + Math.round(base) + '+悬赏；逆风方（人数或战功落后）每次击杀 → ' + rdelay + 's 后一名阵亡队友 ' + rhp + '% 血增援（每队≤' + rmax + ' 次）；领先方击杀只拿战功；时间到先比战功再比血量；除增援归队外无任何属性/护盾/能量/回血奖励';
}
function bountyRuleShortText(){
  var m = state.bountyMeta && typeof state.bountyMeta === 'object' ? state.bountyMeta : null;
  var base = m && m.base != null ? num(m.base, 100) : 100;
  var per = m && m.per_kill != null ? num(m.per_kill, 100) : 100;
  var cap = m && m.cap != null ? num(m.cap, 500) : 500;
  var rmax = m && m.revive_max != null ? num(m.revive_max, 2) : 2;
  var rdelay = m && m.revive_delay != null ? num(m.revive_delay, 2) : 2;
  var rhp = Math.round((m && m.revive_hp_frac != null ? num(m.revive_hp_frac, 0.6) : 0.6) * 100);
  return '5v5 歼灭赏金制：击杀 +' + Math.round(base) + ' 战功、击杀者悬赏 +' + Math.round(per) + '（上限 ' + Math.round(cap) + '）；击杀悬赏目标 = ' + Math.round(base) + '+悬赏；逆风方（人数或战功落后）每次击杀 → ' + rdelay + 's 后 ' + rhp + '% 血增援（每队 ' + rmax + ' 次），领先方击杀只拿战功；时间到先比战功再比血量（除增援归队外无属性奖励）';
}
function updateBountyNote(){
  var txt = bountyRuleText();
  var el = $('bountyNote');
  if (el) { el.textContent = txt ? ('💰 ' + txt) : ''; el.hidden = !txt; }
  var bn = $('bountyRuleNote');
  if (bn) { bn.textContent = txt ? ('💰 ' + txt) : ''; bn.hidden = !txt; }
}
function hideBountyUi(){
  var el = $('bountyFeed');
  if (el) { if (!el.hidden) el.hidden = true; if (el.innerHTML) el.innerHTML = ''; }
  bountyFeedSig = '';
}
function bountyState(view){
  var b = view && view.battle;
  var out = { on: false, war: [0, 0], bounty: [], max: 0, teamBounty: [0, 0], revives: [0, 0], reviveMax: 2, pending: [] };
  if (!b || !b.bounty_on || !Array.isArray(b.war_score)) return out;
  out.on = true;
  out.war = [num(b.war_score[0], 0), num(b.war_score[1], 0)];
  out.bounty = Array.isArray(b.bounty) ? b.bounty : [];
  out.revives = Array.isArray(b.revives) ? [num(b.revives[0], 0), num(b.revives[1], 0)] : [0, 0];
  out.reviveMax = Math.max(1, Math.round(num(b.revive_max, 2) || 2));
  out.pending = Array.isArray(b.revive_pending) ? b.revive_pending : [];
  var tanks = (view && view.tanks) || [], max = 0, tb = [0, 0];
  for (var i = 0; i < tanks.length; i++) {
    var t = tanks[i]; if (!t) continue;
    var ti = t.idx != null ? t.idx : i;
    var bv = Math.max(0, num(out.bounty[ti], 0));
    if (t.alive !== false && num(t.hp, 0) > 0.01) {
      var tm = t.team === 1 ? 1 : 0;
      tb[tm] += bv;
      if (bv > max) max = bv;
    }
  }
  out.max = max; out.teamBounty = tb;
  return out;
}
function bountyTankInfo(view, idx){
  var st = bountyState(view);
  if (!st.on) return { on: false, bounty: 0, isMax: false };
  var t = view && view.tanks ? view.tanks[idx] : null;
  var ti = (t && t.idx != null) ? t.idx : idx;
  var bv = Math.max(0, num(st.bounty[ti], 0));
  return { on: true, bounty: bv, isMax: bv > 0 && bv === st.max };
}
function bountyBadgeText(view, idx){
  var bi = bountyTankInfo(view, idx);
  if (!bi.on || bi.bounty <= 0) return '';
  return (bi.isMax ? '🎯 ' : '') + '悬赏 ' + Math.round(bi.bounty);
}
function tankShort(t, idx){
  if (!t) return '#' + ((idx | 0) + 1);
  return (t.team === 1 ? 'B' : 'A') + ((t.slot != null ? t.slot : idx) + 1);
}
function tankReviveTag(view, idx){
  var b = view && view.battle;
  if (!b || !b.bounty_on || !Array.isArray(b.units)) return '';
  var u = b.units[idx];
  if (!u || !Array.isArray(u.state)) return '';
  var hasR = u.state.indexOf('增援') >= 0, hasI = u.state.indexOf('无敌') >= 0;
  if (hasR && hasI) return '增援 · 无敌';
  if (hasR) return '增援';
  if (hasI) return '无敌';
  return '';
}
function drawReviveBadge(g, tk, idx, view){
  var txt = tankReviveTag(view, idx);
  if (!txt) return;
  var arSkin = tk.kit && ARMOR_ART[tk.kit];
  var baseR = arSkin ? (arSkin.ring || 21) : 17.6;
  var yy = tk.y - baseR - (bountyBadgeText(view, idx) ? 70 : 52);
  g.save();
  g.translate(tk.x, yy);
  g.font = '900 9px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  var w = g.measureText(txt).width + 12;
  g.fillStyle = 'rgba(8,36,30,.94)';
  roundRect(g, -w / 2, -8.5, w, 17, 6); g.fill();
  g.strokeStyle = 'rgba(126,255,220,.9)'; g.lineWidth = 1.2;
  roundRect(g, -w / 2, -8.5, w, 17, 6); g.stroke();
  g.fillStyle = '#9bffe6';
  g.fillText(txt, 0, 0.4);
  g.restore();
}
function updateBountyFeed(view){
  var el = $('bountyFeed'); if (!el) return;
  var b = view && view.battle, st = bountyState(view);
  if (!b || !st.on || !Array.isArray(b.bounty_feed)) { if (!el.hidden || el.innerHTML) hideBountyUi(); return; }
  var t = num(view.time, 0), items = [];
  for (var i = 0; i < b.bounty_feed.length; i++) {
    var e = b.bounty_feed[i]; if (!e) continue;
    var age = t - num(e.t, 0);
    if (age < -0.35 || age > 2.6) continue;
    items.push({ e: e, age: age });
  }
  if (!items.length) { hideBountyUi(); return; }
  items.sort(function(a, c){ return num(a.e.t, 0) - num(c.e.t, 0); });
  items = items.slice(-3);
  function nm(k){ var tk = view.tanks && view.tanks[k]; return tk ? tankLabel(tk, k) : ('#' + ((k | 0) + 1)); }
  var html = '';
  items.forEach(function(it){
    var e = it.e;
    var tm = e.team != null ? num(e.team, 0) : ((view.tanks && view.tanks[e.killer] && view.tanks[e.killer].team === 1) ? 1 : 0);
    var txt;
    if (e.kind === 'revive') {
      var rt = view.tanks && view.tanks[e.tank];
      var rhp = Math.round(num(state.bountyMeta && state.bountyMeta.revive_hp_frac, 0.6) * 100) || 60;
      txt = '赏金增援 · <b>' + esc(tankShort(rt, e.tank)) + '</b> 归队（' + rhp + '% 血）';
    } else {
      var kname = nm(e.killer), vname = nm(e.victim);
      var bv = Math.max(0, num(e.bounty, 0));
      var amt = Math.max(0, num(e.amount, bv > 0 ? 100 + bv : 100));
      txt = '<b>' + esc(kname) + '</b> 击杀 <b>' + esc(vname) + '</b> · ' + (bv > 0 ? ('击杀悬赏目标 <b>+' + Math.round(amt) + ' 战功</b>（悬赏 ' + Math.round(bv) + '）') : ('击杀 <b>+' + Math.round(amt) + ' 战功</b>'));
      if (e.revive != null) {
        var rv = view.tanks && view.tanks[e.revive];
        var rdue = num(e.revive_due, 0) - num(e.t, 0);
        if (!(rdue > 0)) rdue = num(state.bountyMeta && state.bountyMeta.revive_delay, 2) || 2;
        txt += ' · <b>增援 ' + esc(tankShort(rv, e.revive)) + '</b>（' + Math.max(1, Math.round(rdue)) + 's）';
      }
    }
    var op = it.age <= 1.8 ? 1 : clamp((2.6 - it.age) / 0.8, 0, 1);
    html += '<div class="bf-line ' + (tm === 1 ? 'bf-b' : 'bf-a') + '" style="opacity:' + Math.round(op * 100) / 100 + '">' + txt + '<small>' + (Math.round(num(e.t, 0) * 10) / 10).toFixed(1) + 's</small></div>';
  });
  if (bountyFeedSig !== html) { bountyFeedSig = html; el.innerHTML = html; }
  el.hidden = false;
}
function drawBountyBadge(g, tk, idx, view){
  var txt = bountyBadgeText(view, idx);
  if (!txt) return;
  var arSkin = tk.kit && ARMOR_ART[tk.kit];
  var baseR = arSkin ? (arSkin.ring || 21) : 17.6;
  var yy = tk.y - baseR - 52;
  g.save();
  g.translate(tk.x, yy);
  g.font = '900 9px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  var w = g.measureText(txt).width + 12;
  g.fillStyle = 'rgba(42,28,6,.94)';
  roundRect(g, -w / 2, -8.5, w, 17, 6); g.fill();
  g.strokeStyle = 'rgba(255,209,102,.9)'; g.lineWidth = 1.2;
  roundRect(g, -w / 2, -8.5, w, 17, 6); g.stroke();
  g.fillStyle = '#ffe08a';
  g.fillText(txt, 0, 0.4);
  g.restore();
}
function drawBattle(g,view){
  const b=view.battle,bar=$('battleHud');
  if (window.TankJuice) window.TankJuice.renderSkillBar(bar, view, catalog, esc);
  else if (bar) bar.hidden=!b;
  if (!b) { hideBountyUi(); return; }
  updateBountyFeed(view);
  const mask=b.mask?new Set(b.mask):null;
  g.save();
  const heights=view.heights;
  for(let i=0;i<COLS*ROWS;i++){
    const x=i%COLS*32,y=Math.floor(i/COLS)*32,h=heights?.[i]||0;
    if (h && ![1,2,3].includes(view.grid[i])){
      g.fillStyle='rgba(178,175,100,'+(.065*h)+')';g.fillRect(x,y,32,32);
      g.strokeStyle='#e3dca688';g.lineWidth=1;g.beginPath();
      if(heights[i-1]<h){g.moveTo(x,y);g.lineTo(x,y+32)}
      if(heights[i+1]<h){g.moveTo(x+32,y);g.lineTo(x+32,y+32)}
      if(heights[i-COLS]<h){g.moveTo(x,y);g.lineTo(x+32,y)}
      if(heights[i+COLS]<h){g.moveTo(x,y+32);g.lineTo(x+32,y+32)}
      g.stroke();
      if(h===4){g.fillStyle='#f7e7ae';g.fillText('▲',x+9,y+20)}
    }
    if(mask&&!mask.has(i)){g.fillStyle='#020817b8';g.fillRect(x,y,32,32)}
  }
  g.textAlign='center';g.font='bold 14px sans-serif';
  for(const [x,y] of b.ghosts){g.fillStyle='#b2c7dc88';g.fillText('？',x,y)}
  // 中立赏金箱地面占领圈与双队进度弧
  const nb = b.neutral && b.neutral.box;
  if (nb && isFinite(nb.x) && isFinite(nb.y)) {
    const r = nb.radius || 90;
    g.save();
    g.beginPath(); g.arc(nb.x, nb.y, r, 0, TAU);
    g.fillStyle = nb.contested ? 'rgba(255,140,80,.10)' : 'rgba(255,209,102,.08)';
    g.fill();
    g.strokeStyle = nb.contested ? '#ff8b5c' : 'rgba(255,209,102,.65)';
    g.lineWidth = 2; g.setLineDash([8, 6]); g.stroke(); g.setLineDash([]);
    const pr = nb.progress || [0, 0];
    for (let s = 0; s < 2; s++) {
      if (pr[s] > 0.02) {
        g.strokeStyle = TEAM_COLORS[s]; g.lineWidth = 4.5;
        g.beginPath(); g.arc(nb.x, nb.y, r - 5, -Math.PI / 2, -Math.PI / 2 + TAU * Math.min(1, pr[s] / 3)); g.stroke();
      }
    }
    g.fillStyle = '#ffe58f'; g.font = '800 11px "Microsoft YaHei",sans-serif';
    g.fillText(nb.contested ? '⚔ 赏金箱争夺中' : ('💰 赏金箱 ' + (nb.ttl != null ? nb.ttl.toFixed(0) + 's' : '')), nb.x, nb.y - 24);
    g.restore();
  }
  for(const z of b.zones){
    let radius=z.kind==='箱'?17:51;
    let c=TEAM_COLORS[z.team]||'#77ecd6';
    g.beginPath();g.arc(z.x,z.y,radius,0,TAU);g.fillStyle=hexA(c,.14);g.fill();
    g.strokeStyle=c;g.lineWidth=2;g.stroke();
    if(z.p){
      g.strokeStyle=z.kind==='旗'?TEAM_COLORS[1-z.team]:TEAM_COLORS[z.p>0?0:1];
      g.lineWidth=5;g.beginPath();g.arc(z.x,z.y,radius-4,-Math.PI/2,TAU*Math.abs(z.p)/(z.kind==='旗'?240:120)-Math.PI/2);g.stroke();
    }
    g.fillStyle='#fff';g.fillText(z.kind,z.x,z.y+5);
  }
  g.restore();
}
/* ---------- 联合作战：17 种技能各自的特效 + 持续增益光环 ---------- */
var SKILL_FX_COLORS = {
  '冲刺':'#8fffd8','抢修':'#7dffb0','加速装填':'#ffd166','侦测':'#63e6ff','牵引网':'#b59cff',
  '穿甲':'#e8f6ff','屏障':'#7fe3ff','维修波':'#7dffb0','猎杀':'#ff5c6c','弹幕':'#ffb347',
  '钢铁长城':'#ffd166','战地医院':'#6cffc0','脉冲场':'#b18cff','全域扫描':'#5ff5e0',
  '震荡炮':'#ff8a5c','超频':'#ffe066','总攻':'#ffcf5c','赏金增援':'#ffd166'
};
function skColor(name){ return SKILL_FX_COLORS[name] || '#9fe8ff'; }
function skAng(a){ return (a.turret || 0) * Math.PI / 180; }
function skMuzzle(a, lead){ lead = lead || 19; var r = skAng(a); return [a.x + Math.cos(r) * lead, a.y + Math.sin(r) * lead]; }
function skRing(g, x, y, r, color, lw, alpha, start, end){
  if (!(r > 0.5)) return;
  g.save(); g.globalAlpha = clamp(alpha == null ? 1 : alpha, 0, 1); g.strokeStyle = color; g.lineWidth = lw || 2;
  g.beginPath(); g.arc(x, y, r, start == null ? 0 : start, end == null ? TAU : end); g.stroke(); g.restore();
}
function skLine(g, x1, y1, x2, y2, color, lw, alpha, dash){
  g.save(); g.globalAlpha = clamp(alpha == null ? 1 : alpha, 0, 1); g.strokeStyle = color; g.lineWidth = lw || 2; g.lineCap = 'round';
  if (dash) g.setLineDash(dash);
  g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke(); g.restore();
}
function skPlus(g, x, y, s, color, lw){
  g.save(); g.strokeStyle = color; g.lineWidth = lw || 2.6; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x - s, y); g.lineTo(x + s, y); g.moveTo(x, y - s); g.lineTo(x, y + s); g.stroke(); g.restore();
}
function skChev(g, x, y, ang, s, color, lw){
  g.save(); g.translate(x, y); g.rotate(ang); g.strokeStyle = color; g.lineWidth = lw || 2.4; g.lineJoin = 'round'; g.lineCap = 'round';
  g.beginPath(); g.moveTo(-s * 0.5, -s); g.lineTo(s * 0.5, 0); g.lineTo(-s * 0.5, s); g.stroke(); g.restore();
}
function skHex(g, x, y, r, color, lw, alpha, rot){
  g.save(); g.globalAlpha = clamp(alpha == null ? 1 : alpha, 0, 1); g.strokeStyle = color; g.lineWidth = lw || 2; g.beginPath();
  for (var i = 0; i < 6; i++) { var a = (rot || 0) + i * TAU / 6; var px = x + Math.cos(a) * r, py = y + Math.sin(a) * r; if (i) g.lineTo(px, py); else g.moveTo(px, py); }
  g.closePath(); g.stroke(); g.restore();
}
function skBolt(g, x1, y1, x2, y2, color, lw, seed, alpha){
  g.save(); g.globalAlpha = clamp(alpha == null ? 1 : alpha, 0, 1); g.strokeStyle = color; g.lineWidth = lw || 2; g.lineJoin = 'round'; g.lineCap = 'round';
  var dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len, pts = 5;
  g.beginPath(); g.moveTo(x1, y1);
  for (var i = 1; i < pts; i++) { var t = i / pts, off = Math.sin((seed + i * 7.3) * 2.7) * Math.min(12, len * 0.12); g.lineTo(x1 + dx * t + nx * off, y1 + dy * t + ny * off); }
  g.lineTo(x2, y2); g.stroke(); g.restore();
}
function skStar(g, x, y, r1, r2, color, n, rot, fill){
  g.save(); g.beginPath(); n = n || 5;
  for (var i = 0; i < n * 2; i++) { var r = i % 2 ? r2 : r1, a = (rot || 0) + i * Math.PI / n; var px = x + Math.cos(a) * r, py = y + Math.sin(a) * r; if (i) g.lineTo(px, py); else g.moveTo(px, py); }
  g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } g.strokeStyle = color; g.lineWidth = 1.5; g.stroke(); g.restore();
}
function skWrench(g, x, y, s, color, rot){
  g.save(); g.translate(x, y); g.rotate(rot || 0); g.strokeStyle = color; g.lineWidth = Math.max(2, s * 0.30); g.lineCap = 'round';
  g.beginPath(); g.moveTo(-s * 0.7, s * 0.6); g.lineTo(s * 0.3, -s * 0.42); g.stroke();
  g.beginPath(); g.arc(s * 0.58, -s * 0.64, s * 0.36, 0.55, 4.5); g.stroke();
  g.restore();
}
function skNet(g, x, y, r, color, rot){
  g.save(); g.translate(x, y); g.rotate(rot || 0);
  g.strokeStyle = colA(color, 0.92); g.lineWidth = 1.5;
  g.beginPath(); g.arc(0, 0, r, 0, TAU); g.stroke();
  for (var k = 0.42; k < 0.95; k += 0.3) { g.beginPath(); g.arc(0, 0, r * k, 0, TAU); g.stroke(); }
  for (var i = 0; i < 8; i++) { var a = i * TAU / 8; g.beginPath(); g.moveTo(Math.cos(a) * 2, Math.sin(a) * 2); g.lineTo(Math.cos(a) * r, Math.sin(a) * r); g.stroke(); }
  g.strokeStyle = colA('#ffffff', 0.55); g.lineWidth = 1;
  for (var j = 0; j < 8; j++) { var a1 = j * TAU / 8, a2 = (j + 1) * TAU / 8; g.beginPath(); g.moveTo(Math.cos(a1) * r * 0.42, Math.sin(a1) * r * 0.42); g.lineTo(Math.cos(a2) * r * 0.72, Math.sin(a2) * r * 0.72); g.stroke(); }
  g.restore();
}
function skAllies(view, a, maxD){
  var out = [], ts = view.tanks || [];
  for (var i = 0; i < ts.length; i++) {
    var t = ts[i];
    if (t && t.alive && !t.hidden && t.team === a.team && t !== a && Math.hypot(t.x - a.x, t.y - a.y) <= maxD) out.push(t);
  }
  return out;
}
function skEnemies(view, a, maxD){
  var out = [], ts = view.tanks || [];
  for (var i = 0; i < ts.length; i++) {
    var t = ts[i];
    if (t && t.alive && !t.hidden && t.team !== a.team && Math.hypot(t.x - a.x, t.y - a.y) <= maxD) out.push(t);
  }
  return out;
}
function skNearestEnemy(view, a, maxD){
  var best = null, bd = (maxD || 9999) * (maxD || 9999), ts = view.tanks || [];
  for (var i = 0; i < ts.length; i++) {
    var t = ts[i];
    if (!t || !t.alive || t.hidden || t.team === a.team) continue;
    var d2 = (t.x - a.x) * (t.x - a.x) + (t.y - a.y) * (t.y - a.y);
    if (d2 <= bd) { bd = d2; best = t; }
  }
  return best;
}
function drawBuffAuras(g, tk, unit, time){
  if (Forge.active) return;
  var st = unit.state || [];
  if (!st.length) return;
  var team = TEAM_COLORS[tk.team] || '#ffb84d';
  var baseR = (tk.kit && ARMOR_ART[tk.kit]) ? (ARMOR_ART[tk.kit].ring || 21) : 18;
  var c = Math.cos((tk.angle || 0) * Math.PI / 180), s = Math.sin((tk.angle || 0) * Math.PI / 180);
  g.save();
  if (st.indexOf('冲') >= 0) {
    for (var i = 0; i < 3; i++) {
      var off = (i - 1) * 7, len = 13 + i * 3;
      skLine(g, tk.x - c * (baseR + 3) - s * off, tk.y - s * (baseR + 3) + c * off, tk.x - c * (baseR + len) - s * off, tk.y - s * (baseR + len) + c * off, colA('#8fffd8', 0.55), 2, 0.75);
    }
  }
  if (st.indexOf('盾') >= 0) { skHex(g, tk.x, tk.y, baseR + 4.5, colA('#7fe3ff', 0.8), 1.6, 0.8, time * 0.6); }
  if (st.indexOf('猎') >= 0) { skRing(g, tk.x, tk.y, baseR + 4 + Math.sin(time * 7) * 1.2, colA('#ff5c6c', 0.92), 2.2, 0.9); }
  if (st.indexOf('穿') >= 0) {
    var r = skAng(tk); skLine(g, tk.x + Math.cos(r) * (baseR - 2), tk.y + Math.sin(r) * (baseR - 2), tk.x + Math.cos(r) * (baseR + 14), tk.y + Math.sin(r) * (baseR + 14), colA('#e8f6ff', 0.9), 2.2, 0.85);
    skStar(g, tk.x + Math.cos(r) * (baseR + 15), tk.y + Math.sin(r) * (baseR + 15), 4.5, 1.8, '#e8f6ff', 4, time * 2, colA('#e8f6ff', 0.8));
  }
  if (st.indexOf('震') >= 0) {
    var rr = skAng(tk);
    skBolt(g, tk.x + Math.cos(rr) * (baseR + 4), tk.y + Math.sin(rr) * (baseR + 4), tk.x + Math.cos(rr) * (baseR + 18), tk.y + Math.sin(rr) * (baseR + 18), '#ff8a5c', 1.8, time * 3, 0.8);
    skBolt(g, tk.x - Math.cos(rr) * 8, tk.y - Math.sin(rr) * 8, tk.x - Math.cos(rr) * (baseR + 10) - Math.sin(rr) * 6, tk.y - Math.sin(rr) * (baseR + 10) + Math.cos(rr) * 6, '#ff8a5c', 1.6, time * 5 + 2, 0.7);
  }
  if (st.indexOf('急') >= 0) { skRing(g, tk.x, tk.y, baseR + 4, colA('#ff9f43', 0.75 + 0.2 * Math.sin(time * 8)), 1.8, 0.85); }
  if (st.indexOf('雷达') >= 0 || st.indexOf('全图') >= 0) {
    var ra = time * 3.2;
    g.save(); g.strokeStyle = colA('#63e6ff', 0.75); g.lineWidth = 1.6;
    g.beginPath(); g.arc(tk.x, tk.y, baseR + 7, ra, ra + 1.1); g.stroke();
    g.beginPath(); g.arc(tk.x, tk.y, baseR + 12, ra + 1.6, ra + 1.8); g.stroke();
    g.restore();
  }
  if (st.indexOf('履带') >= 0) {
    var rl = Math.max(10, baseR * 0.85);
    skLine(g, tk.x - rl, tk.y - baseR * 0.8, tk.x + rl, tk.y - baseR * 0.8, 'rgba(190,205,220,.55)', 2, 0.9, [4, 5]);
    skLine(g, tk.x - rl, tk.y + baseR * 0.8, tk.x + rl, tk.y + baseR * 0.8, 'rgba(190,205,220,.55)', 2, 0.9, [4, 5]);
  }
  if (st.indexOf('炮塔') >= 0) {
    var ta = (tk.turret || 0) * Math.PI / 180;
    skRing(g, tk.x, tk.y, baseR + 2, colA('#ffd166', 0.85), 2, 0.85, ta - 0.8, ta + 0.8);
  }
  if (st.indexOf('弹架') >= 0) {
    for (var k = 0; k < 3; k++) { var aa = time * 1.6 + k * 2.1; skLine(g, tk.x + Math.cos(aa) * (baseR + 2), tk.y + Math.sin(aa) * (baseR + 2), tk.x + Math.cos(aa) * (baseR + 8), tk.y + Math.sin(aa) * (baseR + 8), colA('#ff9f43', 0.85), 2, 0.85); }
  }
  if (st.indexOf('爬坡') >= 0) { skChev(g, tk.x - c * (baseR + 6), tk.y - s * (baseR + 6), (tk.angle || 0) * Math.PI / 180, 5, colA('#b6e36a', 0.8), 1.8); }
  if (st.indexOf('下坡') >= 0) { skChev(g, tk.x + c * (baseR + 6), tk.y + s * (baseR + 6), ((tk.angle || 0) + 180) * Math.PI / 180, 5, colA('#8fd8ff', 0.8), 1.8); }
  g.restore();
}
function drawSkillFx(g, name, a, age, view, b, col){
  if (Forge.active) return;
  var fa = clamp(0.94 - age * 0.72, 0.12, 1);
  var ang = skAng(a), mx = skMuzzle(a, 20);
  var team = TEAM_COLORS[a.team === 1 ? 1 : 0] || '#ffb84d';
  if (name === '冲刺') {
    var ba = (a.angle || 0) * Math.PI / 180, bc = Math.cos(ba), bs = Math.sin(ba);
    for (var i = 0; i < 6; i++) {
      var off = (i - 2.5) * 5.2, ln = 18 + age * 34 + (i % 2) * 8;
      skLine(g, a.x - bc * 12 - bs * off, a.y - bs * 12 + bc * off, a.x - bc * (12 + ln) - bs * off, a.y - bs * (12 + ln) + bc * off, colA(col, 0.85), 2.2, fa * 0.9);
    }
    skChev(g, a.x + bc * (22 + age * 28), a.y + bs * (22 + age * 28), ba, 8, col, 2.4);
    skChev(g, a.x + bc * (34 + age * 32), a.y + bs * (34 + age * 32), ba, 6, colA(col, 0.6), 2);
    skRing(g, a.x, a.y, 18 + age * 24, colA(col, 0.55), 2, fa);
  } else if (name === '抢修') {
    skRing(g, a.x, a.y, 13 + age * 18, col, 2.4, fa);
    skRing(g, a.x, a.y, 22 + age * 10, colA('#ffffff', 0.5), 1.2, fa * 0.7);
    skWrench(g, a.x - 14, a.y - 20 - age * 12, 9, col, -0.6 + age * 0.8);
    skWrench(g, a.x + 16, a.y - 26 - age * 8, 6.5, colA(col, 0.8), 0.5 - age * 0.5);
    for (var i = 0; i < 5; i++) { var pa = i * 1.27 + 0.4; skPlus(g, a.x + Math.cos(pa) * (20 + age * 16), a.y + Math.sin(pa) * (20 + age * 16) - age * 8, 3.2, colA(col, 0.9), 2); }
    skStar(g, a.x, a.y, 7 + age * 4, 2.5, '#ffffff', 4, 0.4, colA('#7dffb0', .85));
  } else if (name === '加速装填') {
    var ra = -Math.PI / 2 + age * 2.8;
    g.save(); g.strokeStyle = col; g.lineWidth = 3; g.lineCap = 'round'; g.globalAlpha = fa;
    g.beginPath(); g.arc(a.x, a.y, 22 + age * 3, ra, ra + TAU * (0.85 - age * 0.55)); g.stroke(); g.restore();
    skRing(g, a.x, a.y, 13 + age * 22, colA(col, 0.6), 1.8, fa * 0.8);
    for (var i = 0; i < 4; i++) {
      var sx = mx[0] + Math.cos(ang + (i - 1.5) * 0.35) * (14 + age * 26), sy = mx[1] + Math.sin(ang + (i - 1.5) * 0.35) * (14 + age * 26) - age * 12;
      g.save(); g.translate(sx, sy); g.rotate(ang + (i - 1.5) * 0.35); g.globalAlpha = fa;
      artR(g, -3, -1.5, 6, 3, 1.4, '#ffd166', colA('#6b4a12', .8), 1); g.restore();
    }
    for (var j = 0; j < 3; j++) skChev(g, a.x + Math.cos(ang) * (20 + j * 11 + age * 20), a.y + Math.sin(ang) * (20 + j * 11 + age * 20), ang + Math.PI, 5, colA('#ffe6a0', 0.9), 1.8);
  } else if (name === '侦测') {
    for (var i = 0; i < 3; i++) { var rr = (i * 0.3 + age * 0.9) % 1; skRing(g, a.x, a.y, 16 + rr * 86, colA(col, 0.75 * (1 - rr)), 2, 0.9, 0, TAU); }
    g.save(); var sa = age * TAU * 0.85; g.strokeStyle = colA(col, 0.9); g.lineWidth = 2.4; g.globalAlpha = fa;
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(a.x + Math.cos(sa) * 86, a.y + Math.sin(sa) * 86); g.stroke();
    g.fillStyle = colA(col, 0.16); g.beginPath(); g.moveTo(a.x, a.y); g.arc(a.x, a.y, 86, sa - 0.5, sa); g.closePath(); g.fill(); g.restore();
    for (var gi = 0; gi < (b.ghosts || []).length; gi++) { var gh = b.ghosts[gi]; skRing(g, gh[0], gh[1], 10 + age * 8, colA(col, 0.8), 1.6, fa); }
    skHex(g, a.x, a.y, 11 + age * 5, colA(col, 0.8), 1.4, fa, 0);
  } else if (name === '牵引网') {
    var wa = ang, wd = 46 + age * 330;
    var wx = a.x + Math.cos(wa) * wd, wy = a.y + Math.sin(wa) * wd;
    skLine(g, a.x + Math.cos(wa) * 18, a.y + Math.sin(wa) * 18, wx, wy, colA(col, 0.65), 2, fa, [5, 4]);
    skLine(g, a.x + Math.cos(wa) * 18, a.y + Math.sin(wa) * 18, wx + Math.cos(wa + 0.3) * 6, wy + Math.sin(wa + 0.3) * 6, colA('#ffffff', 0.35), 1.2, fa);
    skNet(g, wx, wy, 9 + age * 11, col, age * 2.6);
    skRing(g, wx, wy, 12 + age * 14, colA(col, 0.55), 1.6, fa * 0.8);
    for (var i = 0; i < 4; i++) { var na = wa + (i - 1.5) * 0.35; skLine(g, a.x + Math.cos(na) * 16, a.y + Math.sin(na) * 16, a.x + Math.cos(na) * 34, a.y + Math.sin(na) * 34, colA(col, 0.6), 1.4, fa); }
  } else if (name === '穿甲') {
    var ex = a.x + Math.cos(ang) * (64 + age * 170), ey = a.y + Math.sin(ang) * (64 + age * 170);
    skLine(g, mx[0], mx[1], ex, ey, colA('#ffffff', 0.85), 3.2, fa);
    skLine(g, mx[0], mx[1], ex, ey, colA(col, 0.6), 7, fa * 0.5);
    for (var k = 0; k < 3; k++) {
      var ox = -Math.sin(ang) * (k - 1) * 5, oy = Math.cos(ang) * (k - 1) * 5;
      skLine(g, mx[0] + ox, mx[1] + oy, ex + ox * 0.5, ey + oy * 0.5, colA(col, 0.55), 1.2, fa);
    }
    skChev(g, ex - Math.cos(ang) * 8, ey - Math.sin(ang) * 8, ang, 7, '#ffffff', 2.4);
    for (var i = 0; i < 5; i++) { var pa = ang + (i - 2) * 0.42, pd = 40 + age * 70 + i * 6; artP(g, [[ex + Math.cos(pa) * pd, ey + Math.sin(pa) * pd], [ex + Math.cos(pa) * (pd + 5), ey + Math.sin(pa) * (pd + 5)], [ex + Math.cos(pa + 0.15) * (pd + 3), ey + Math.sin(pa + 0.15) * (pd + 3)]], colA('#ffffff', 0.7), null); }
  } else if (name === '屏障') {
    skHex(g, a.x, a.y, 26 + age * 10, colA(col, 0.95), 2.6, fa, 0);
    skHex(g, a.x, a.y, 20 + age * 6, colA('#ffffff', 0.75), 1.6, fa * 0.85, Math.PI / 6);
    skRing(g, a.x, a.y, 15 + age * 6, colA(col, 0.55), 2, fa);
    for (var i = 0; i < 6; i++) { var aa = i * TAU / 6 + 0.4; skLine(g, a.x + Math.cos(aa) * 20, a.y + Math.sin(aa) * 20, a.x + Math.cos(aa) * (26 + age * 10), a.y + Math.sin(aa) * (26 + age * 10), colA(col, 0.55), 1.4, fa * 0.8); }
    skStar(g, a.x, a.y, 8 + age * 4, 3.5, '#ffffff', 4, 0.79, colA(col, 0.9));
  } else if (name === '维修波') {
    var al = skAllies(view, a, 180);
    skRing(g, a.x, a.y, 180 * (0.18 + 0.82 * age), col, 2.6, fa);
    skRing(g, a.x, a.y, 180 * (0.10 + 0.82 * age), colA('#ffffff', 0.45), 1.4, fa * 0.8);
    for (var i = 0; i < al.length; i++) {
      var t = al[i];
      skLine(g, a.x, a.y, t.x, t.y, colA(col, 0.42), 2, fa * 0.9, [4, 6]);
      skPlus(g, t.x, t.y - 28 - age * 12, 5.5, col, 2.8);
      skRing(g, t.x, t.y, 16 + age * 10, colA(col, 0.7), 1.8, fa);
    }
    skPlus(g, a.x, a.y - 30 - age * 10, 7, col, 3.2);
  } else if (name === '猎杀') {
    var tg = skNearestEnemy(view, a, 900);
    skRing(g, a.x, a.y, 22 + Math.sin(age * 9) * 2, colA(col, 0.95), 2.6, fa);
    skRing(g, a.x, a.y, 28 + age * 14, colA(col, 0.5), 1.6, fa * 0.8);
    if (tg) {
      skLine(g, a.x, a.y, tg.x, tg.y, colA(col, 0.65), 1.8, fa, [7, 5]);
      var rr = 19 + Math.sin(age * 12) * 1.6;
      skRing(g, tg.x, tg.y, rr, col, 2.4, fa);
      skRing(g, tg.x, tg.y, rr + 5, colA(col, 0.5), 1.2, fa * 0.8, 0.2, 2.95);
      for (var k = 0; k < 4; k++) { var ca = k * Math.PI / 2 + Math.PI / 4; skLine(g, tg.x + Math.cos(ca) * (rr + 3), tg.y + Math.sin(ca) * (rr + 3), tg.x + Math.cos(ca) * (rr + 11), tg.y + Math.sin(ca) * (rr + 11), col, 2.2, fa); }
      skChev(g, (a.x + tg.x) / 2, (a.y + tg.y) / 2, Math.atan2(tg.y - a.y, tg.x - a.x), 7, col, 2.4);
    } else {
      skChev(g, a.x + Math.cos(ang) * 32, a.y + Math.sin(ang) * 32, ang, 8, col, 2.4);
    }
  } else if (name === '弹幕') {
    for (var k = -1; k <= 1; k++) {
      var ka = ang + k * 0.20, kd = 52 + age * 95;
      skLine(g, mx[0], mx[1], mx[0] + Math.cos(ka) * kd, mx[1] + Math.sin(ka) * kd, colA(col, 0.85), 2.6, fa);
      skLine(g, mx[0] + Math.cos(ka) * 6, mx[1] + Math.sin(ka) * 6, mx[0] + Math.cos(ka) * (kd * 0.8), mx[1] + Math.sin(ka) * (kd * 0.8), colA('#ffffff', 0.5), 1.2, fa);
      skChev(g, mx[0] + Math.cos(ka) * kd, mx[1] + Math.sin(ka) * kd, ka, 6, col, 2.2);
      g.save(); g.translate(mx[0] + Math.cos(ka) * (kd * 0.55), mx[1] + Math.sin(ka) * (kd * 0.55)); g.rotate(ka); g.globalAlpha = fa; artR(g, -4, -1.8, 8, 3.6, 1.6, '#ffe0a0', colA('#7a4b12', .8), 1); g.restore();
    }
    skRing(g, a.x, a.y, 17 + age * 16, colA(col, 0.6), 2, fa);
    skStar(g, mx[0], mx[1], 9 + age * 5, 3, '#ffd9a0', 6, age * 2, colA(col, 0.9));
  } else if (name === '钢铁长城') {
    var al = skAllies(view, a, 220);
    skRing(g, a.x, a.y, 220 * (0.18 + 0.82 * age), col, 2.6, fa);
    skRing(g, a.x, a.y, 220 * (0.10 + 0.82 * age), colA('#ffffff', 0.4), 1.3, fa * 0.8);
    g.save(); g.translate(a.x, a.y); g.rotate(ang); g.strokeStyle = col; g.lineWidth = 6; g.lineCap = 'round'; g.globalAlpha = fa;
    g.beginPath(); g.arc(0, 0, 40 + age * 8, -0.95, 0.95); g.stroke();
    g.strokeStyle = colA('#fff2c8', 0.8); g.lineWidth = 2; g.beginPath(); g.arc(0, 0, 46 + age * 8, -0.95, 0.95); g.stroke();
    for (var k = -2; k <= 2; k++) { g.save(); g.rotate(k * 0.38); artR(g, 37, -4, 12, 8, 2, colA(col, .8), colA('#5a3f0d', .8), 1); g.restore(); }
    g.restore();
    for (var i = 0; i < al.length; i++) {
      var t = al[i];
      skLine(g, a.x, a.y, t.x, t.y, colA(col, 0.45), 2, fa, [5, 5]);
      skHex(g, t.x, t.y, 17 + age * 7, colA(col, 0.9), 2, fa, Math.PI / 6);
      skStar(g, t.x, t.y - 28 - age * 8, 6, 2.6, col, 4, 0.79, colA(col, 0.82));
    }
    skStar(g, a.x, a.y - 30 - age * 8, 8, 3.4, col, 6, age, colA(col, 0.85));
  } else if (name === '战地医院') {
    var al = skAllies(view, a, 260);
    var R = 260 * (0.16 + 0.84 * age);
    skRing(g, a.x, a.y, R, col, 2.8, fa);
    skRing(g, a.x, a.y, R * 0.66, colA('#ffffff', 0.55), 1.8, fa * 0.85);
    skRing(g, a.x, a.y, R * 0.34, colA(col, 0.6), 1.6, fa * 0.7);
    g.save(); g.globalAlpha = fa; g.strokeStyle = col; g.lineWidth = 5; g.lineCap = 'round';
    g.beginPath(); g.moveTo(a.x - 12, a.y - 34 - age * 8); g.lineTo(a.x + 12, a.y - 34 - age * 8); g.moveTo(a.x, a.y - 46 - age * 8); g.lineTo(a.x, a.y - 22 - age * 8); g.stroke(); g.restore();
    for (var i = 0; i < al.length; i++) {
      var t = al[i];
      skLine(g, a.x, a.y, t.x, t.y, colA(col, 0.45), 2, fa, [4, 6]);
      for (var k = 0; k < 2; k++) skPlus(g, t.x + (k ? 9 : -8), t.y - 24 - age * 16 - k * 9, 4.5, col, 2.4);
      skRing(g, t.x, t.y, 17 + age * 8, colA(col, 0.7), 1.8, fa);
    }
    skStar(g, a.x, a.y - 34 - age * 8, 10, 4, '#ffffff', 6, 0, colA(col, 0.9));
  } else if (name === '脉冲场') {
    var R = 240 * (0.14 + 0.86 * age);
    var en = skEnemies(view, a, 240);
    g.save(); g.globalAlpha = fa;
    for (var k = 0; k < 2; k++) {
      g.strokeStyle = k ? colA('#ffffff', 0.5) : col; g.lineWidth = k ? 1.6 : 2.8; g.beginPath();
      for (var i = 0; i <= 28; i++) { var aa = i * TAU / 28, rr = R * (k ? 0.72 : 1) * (1 + 0.05 * Math.sin(i * 3 + age * 9)); var px = a.x + Math.cos(aa) * rr, py = a.y + Math.sin(aa) * rr; if (i) g.lineTo(px, py); else g.moveTo(px, py); }
      g.closePath(); g.stroke();
    }
    g.restore();
    for (var i = 0; i < en.length; i++) {
      var t = en[i];
      skBolt(g, a.x, a.y, t.x, t.y, colA(col, 0.85), 2, i + age * 5, fa);
      skRing(g, t.x, t.y, 18 + age * 12, colA(col, 0.85), 2, fa);
      for (var k = 0; k < 2; k++) skChev(g, t.x + (k ? 7 : -7), t.y - 26 - age * 8, Math.PI / 2, 5, colA('#d9c8ff', 0.85), 2);
      g.save(); g.translate(t.x, t.y); g.rotate(age * 2.4); g.globalAlpha = fa; skHex(g, 0, 0, 12, colA(col, 0.75), 1.6, 1, 0); g.restore();
    }
    skHex(g, a.x, a.y, 20 + age * 8, colA(col, 0.85), 2, fa, age * 1.5);
    skStar(g, a.x, a.y, 9 + age * 5, 3.2, '#ffffff', 4, 0.79, colA(col, 0.85));
  } else if (name === '全域扫描') {
    var cv = camNow || { x: 0, y: 0, w: ARENA_W, h: ARENA_H };
    var sweep = cv.y + ((age * 1.15) % 1) * cv.h;
    g.save(); g.globalAlpha = fa * 0.9; g.lineWidth = 1.2;
    for (var k = 0; k < 7; k++) { g.strokeStyle = colA(col, 0.48 * (1 - k / 8)); g.beginPath(); g.moveTo(cv.x, sweep - k * 10); g.lineTo(cv.x + cv.w, sweep - k * 10); g.stroke(); }
    g.strokeStyle = colA(col, 0.75); g.lineWidth = 1; for (var x = cv.x; x <= cv.x + cv.w; x += 64) { g.beginPath(); g.moveTo(x, cv.y); g.lineTo(x, cv.y + cv.h); g.stroke(); }
    g.restore();
    for (var i = 0; i < 3; i++) { var rr = (i * 0.33 + age) % 1; skRing(g, a.x, a.y, 18 + rr * 66, colA(col, 0.7 * (1 - rr)), 2, 0.9); }
    g.save(); g.translate(a.x, a.y); g.rotate(age * TAU * 0.7); g.strokeStyle = col; g.lineWidth = 2; g.globalAlpha = fa;
    g.beginPath(); g.moveTo(0, -52); g.lineTo(0, 0); g.lineTo(42, 0); g.stroke(); g.restore();
    skHex(g, a.x, a.y, 16 + age * 5, colA('#ffffff', 0.8), 1.6, fa, Math.PI / 6);
    for (var gi = 0; gi < (b.ghosts || []).length; gi++) { var gh = b.ghosts[gi]; skRing(g, gh[0], gh[1], 12 + age * 10, colA(col, 0.85), 1.8, fa); }
  } else if (name === '震荡炮') {
    var ox = mx[0], oy = mx[1];
    for (var k = 0; k < 3; k++) {
      var rr = 18 + age * (70 + k * 22);
      skRing(g, ox + Math.cos(ang) * (age * 36), oy + Math.sin(ang) * (age * 36), rr, colA(k ? '#ffd0a0' : col, 0.85 - k * 0.2), 2.8 - k * 0.5, fa, ang - 0.85, ang + 0.85);
    }
    for (var k = 0; k < 2; k++) skBolt(g, ox, oy, a.x + Math.cos(ang) * (70 + age * 110), a.y + Math.sin(ang) * (70 + age * 110) + (k ? 12 : -12), col, 2, k * 5 + age * 7, fa);
    skStar(g, ox, oy, 13 + age * 6, 4.5, '#ffe2b8', 7, age * 2, colA(col, 0.9));
    skRing(g, a.x + Math.cos(ang) * (86 + age * 24), a.y + Math.sin(ang) * (86 + age * 24), 16 + age * 14, colA('#ffd0a0', 0.75), 2, fa);
  } else if (name === '超频') {
    skRing(g, a.x, a.y, 17 + Math.sin(age * 12) * 2 + age * 6, col, 2.8, fa);
    skRing(g, a.x, a.y, 24 + age * 12, colA('#ff9f43', 0.7), 2, fa * 0.85);
    for (var k = 0; k < 4; k++) {
      var ba = k * TAU / 4 + age * 7.5 + k * 0.8;
      skBolt(g, a.x + Math.cos(ba) * 15, a.y + Math.sin(ba) * 15, a.x + Math.cos(ba) * (30 + age * 10), a.y + Math.sin(ba) * (30 + age * 10), k % 2 ? '#ffe066' : '#ff8a5c', 2.2, k + age * 6 + k * 1.3, fa);
    }
    for (var j = 0; j < 2; j++) skChev(g, a.x + Math.cos(ang) * (22 + j * 11 + age * 18), a.y + Math.sin(ang) * (22 + j * 11 + age * 18), ang, 5.5, col, 2);
    skStar(g, a.x, a.y - 30 - age * 8, 8, 3.2, '#ffffff', 5, 0.3 + age * 2, colA('#ffe066', 0.88));
  } else if (name === '总攻') {
    var al = skAllies(view, a, 260);
    var R = 260 * (0.16 + 0.84 * age);
    skRing(g, a.x, a.y, R, col, 2.8, fa);
    skRing(g, a.x, a.y, R * 0.68, colA('#fff3c4', 0.6), 1.8, fa * 0.85);
    skRing(g, a.x, a.y, R * 0.36, colA(col, 0.6), 1.6, fa * 0.75);
    g.save(); g.globalAlpha = fa; g.strokeStyle = '#ffe6a8'; g.lineWidth = 2.2; g.lineCap = 'round';
    g.beginPath(); g.moveTo(a.x - 16, a.y - 26 - age * 10); g.lineTo(a.x - 16, a.y - 56 - age * 10); g.stroke();
    g.fillStyle = col; g.beginPath(); g.moveTo(a.x - 16, a.y - 56 - age * 10); g.lineTo(a.x + 16 + Math.sin(age * 8) * 4, a.y - 49 - age * 10); g.lineTo(a.x - 16, a.y - 40 - age * 10); g.closePath(); g.fill(); g.restore();
    for (var i = 0; i < al.length; i++) {
      var t = al[i];
      skLine(g, a.x, a.y, t.x, t.y, colA(col, 0.48), 2, fa, [5, 6]);
      for (var k = 0; k < 2; k++) skChev(g, t.x, t.y - 30 - age * 14 - k * 8, -Math.PI / 2, 5.5, col, 2.2);
      skRing(g, t.x, t.y, 18 + age * 7, colA(col, 0.7), 1.8, fa);
    }
    skStar(g, a.x, a.y - 28 - age * 8, 9, 3.5, col, 5, 0, colA(col, 0.85));
  }
}
function drawAbilities(g,view){
  let b=view.battle;
  if(!b)return;
  var tanks = view.tanks || [];
  var units = b.units || [];
  var time = view.time || 0;
  g.save();
  // 1) 持续增益/减益光环（来自技能）
  for (var ui = 0; ui < tanks.length; ui++) {
    var ut = tanks[ui], un = units[ui];
    if (!ut || !ut.alive || ut.hidden || ut.is_dummy || !un || !un.state || !un.state.length) continue;
    drawBuffAuras(g, ut, un, time);
  }
  // 2) 主动技能施放特效：17 种技能各自不同
  for (var ci = 0; ci < b.casts.length; ci++) {
    var cast = b.casts[ci];
    if (!cast) continue;
    var t = cast[0], idx = cast[1], name = cast[2];
    var a = tanks[idx];
    if (!a || !a.alive || a.hidden) continue;
    var age = time - t;
    if (age < 0 || age > 1.25) continue;
    var col = skColor(name);
    drawSkillFx(g, name, a, clamp(age, 0, 1), view, b, col);
    // 技能名浮字（每种技能固定配色 + 深色描边，远处也读得清）
    var baseR = (a.kit && ARMOR_ART[a.kit]) ? (ARMOR_ART[a.kit].ring || 21) : 18;
    var ly = a.y - baseR - 34 - clamp(age, 0, 1) * 20;
    g.save();
    g.globalAlpha = clamp(1.12 - age * 0.72, 0.25, 1);
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.font = '900 15px "Microsoft YaHei","PingFang SC",sans-serif';
    g.lineWidth = 4.5; g.strokeStyle = 'rgba(3,7,12,.9)'; g.lineJoin = 'round';
    g.strokeText(name, a.x, ly);
    g.fillStyle = col; g.fillText(name, a.x, ly);
    g.restore();
  }
  g.restore();
}

function openGarage(team, index){
  $('driverFilter').value='';$('driverFilter').onchange=build;
  var panel=$('garage'), seats=$('garageSlots'), grid=$('garageGrid');
  var color=team==='A'?'#ffbe60':'#69c7ff';
  panel.style.setProperty('--accent',color);
  function select(id){
    setSlot(team,index,id);
    if ($('garageNext').checked && index+1<state.slots[team].length) {
      index++;
      build();
    } else panel.close();
  }
  function build(){
    loadBody(team,index);
    var current=state.slots[team][index];
    $('garageTitle').textContent=team+' 队 · '+(index+1)+' 号位';
    seats.replaceChildren();
    state.slots[team].forEach(function(id,i){
      var entry=mkEl('button','',team+(i+1)+'  '+(id===PLAYER_ID?'玩家':getBot(id)?.name||'待选'));
      entry.setAttribute('aria-pressed',i===index);
      entry.onclick=function(){ index=i; build(); };
      seats.append(entry);
    });
    var player=$('garagePlayer');
    player.disabled=!!findPlayerSlot(team,index);
    player.setAttribute('aria-pressed',current===PLAYER_ID);
    player.onclick=function(){select(PLAYER_ID);};
    var extra=state.bots.filter(bot=>!botGroup(bot.id)).map(bot=>bot.id);
    grid.replaceChildren();
    groups.concat([['其他算法','#bed0e5',extra]]).forEach(function([label,tint,ids]){
      var bots=ids.map(id=>getBot(id)).filter(b=>b&&matchesLevel(b,$('driverFilter').value));
      if (!bots.length) return;
      bots.sort(function(a,b){ return rankOrder(a.rank) - rankOrder(b.rank); });   // 段位高的排前面
      var col=mkEl('section'), heading=mkEl('h3','',label);
      col.style.setProperty('--accent',tint);
      heading.append(mkEl('small','',String(bots.length).padStart(2,'0')));
      col.append(heading);
      bots.forEach(function(bot){
        var card=mkEl('button','tank-card');
        card.style.setProperty('--paint',bot.color||tint);
        card.setAttribute('aria-pressed',current===bot.id);
        card.dataset.bot=bot.id;
        card.disabled=bot.ok===false;
        var nameEl=mkEl('b','',bot.name||bot.id);
        if (bot.rank) {
          var rt=mkEl('em','rank-tag',bot.rank);
          rt.style.color=rankColor(bot.rank);
          nameEl.append(rt);
        }
        card.append(nameEl,mkEl('small','',card.disabled?'加载失败':bot.desc||bot.tag));
        const rec=gptSeason[bot.id];
        if(rec)card.append(mkEl('small','season-line','排位实测 · '+rec.wins+' 胜 / '+rec.games+' 局 · '+rec.lp+' LP'));
        card.title=[bot.error||bot.desc||bot.name, bot.rank ? ('段位 '+bot.rank) : ''].filter(Boolean).join(' · ');
        card.onclick=function(){select(bot.id);};
        col.append(card);
      });
      grid.append(col);
    });
    if(!grid.children.length)grid.append(mkEl('p','','当前难度没有驾驶员'));
    var active=seats.children[index];
    if (panel.open && active) {
      active.focus({preventScroll:true});
      seats.scrollLeft=active.offsetLeft-seats.clientWidth/2;
    }
  }
  panel.onclose=function(){
    var wrap=team==='A'?els.slotsA:els.slotsB;
    wrap.querySelectorAll('.slot-select')[index]?.focus({preventScroll:true});
  };
  panel.onclick=function(e){if(e.target===panel) panel.close();};
  $('garageClose').onclick=()=>panel.close();
  build();
  panel.showModal();
  panel.scrollTop=0;
  seats.scrollLeft=seats.children[index].offsetLeft-seats.clientWidth/2;
}
function openRankBoard(){
  var panel=$('rankBoard');
  if (!panel || !panel.showModal) return;
  buildRankBoard();
  panel.showModal();
  panel.scrollTop=0;
}
function buildRankBoard(){
  var grid=$('rankGrid');
  if (!grid) return;
  var note=$('rankNote');
  if (note) note.textContent=state.rankNote||RANK_DEFAULT_NOTE;
  var tnote=$('tacticsNote');
  if (tnote) { var tt=tacticsNoteText(); tnote.textContent=tt; tnote.hidden=!tt; }
  var bnote=$('bountyRuleNote');
  if (bnote) { var btxt=bountyRuleText(); bnote.textContent=btxt ? ('💰 ' + btxt) : ''; bnote.hidden=!btxt; }
  var tiers=rankList();
  var placed={};
  grid.replaceChildren();
  tiers.forEach(function(t){
    var bots=state.bots.filter(function(b){ return b.rank===t.id; });
    if (!bots.length) return;
    bots.forEach(function(b){ placed[b.id]=true; });
    bots.sort(function(a,b){ return (a.name||'').localeCompare(b.name||'','zh'); });
    var col=mkEl('section','rank-col');
    col.style.setProperty('--rank',t.color||'#ffb84d');
    var h=mkEl('h3','',t.id);
    h.append(mkEl('small','',String(bots.length).padStart(2,'0')));
    col.append(h, mkEl('p','',t.desc||''));
    var wrap=mkEl('div','rank-bots');
    bots.forEach(function(b){
      var chip=mkEl('span','rank-bot'+(b.train?' is-train':''));
      chip.style.setProperty('--paint',b.color||'#888');
      chip.append(mkEl('i',''), mkEl('span','',b.name||b.id));
      if (b.tag) chip.append(mkEl('em','',b.tag));
      chip.title=[b.name,b.rank,b.tag,b.desc].filter(Boolean).join(' · ');
      wrap.append(chip);
    });
    col.append(wrap);
    grid.append(col);
  });
  var rest=state.bots.filter(function(b){ return !placed[b.id]; });
  if (rest.length) {
    var col2=mkEl('section','rank-col');
    col2.style.setProperty('--rank','#8598b1');
    var h2=mkEl('h3','','未定级');
    h2.append(mkEl('small','',String(rest.length).padStart(2,'0')));
    col2.append(h2, mkEl('p','','新加入 / 还没写进 ranks.json 的 AI'));
    var wrap2=mkEl('div','rank-bots');
    rest.forEach(function(b){
      var chip=mkEl('span','rank-bot'+(b.train?' is-train':''));
      chip.style.setProperty('--paint',b.color||'#888');
      chip.append(mkEl('i',''), mkEl('span','',b.name||b.id));
      wrap2.append(chip);
    });
    col2.append(wrap2);
    grid.append(col2);
  }
}
function renderConfig(){
  ['A', 'B'].forEach(function(team){
    var btns = countBtns[team] || [];
    for (var b = 0; b < btns.length; b++) btns[b].classList.toggle('on', b + 1 === state.slots[team].length);
    var wrap = team === 'A' ? els.slotsA : els.slotsB;
    if (!wrap) return;
    wrap.innerHTML = '';
    var slots = state.slots[team] || [];
    wrap.classList.toggle('dense', slots.length > 4);
    const picker=$('level'+team),drivers=slots.filter(id=>id!==PLAYER_ID).map(getBot);
    const common=drivers.length && [picker.dataset.last,...difficult].find(v=>v&&drivers.every(b=>b&&matchesLevel(b,v)));
    picker.options[0].textContent=common||'整队 AI 难度';
    picker.dataset.common=common||'';
    picker.title=team+' 队 · 批量设置 AI 难度，保留玩家和车型';
    var denseOpt = slots.length > 4;
    slots.forEach(function(val, i){
      var row = document.createElement('div');
      row.className = 'slot-row' + (val === PLAYER_ID ? ' is-player' : '');
      var idxEl = document.createElement('span');
      idxEl.className = 'slot-idx';
      idxEl.textContent = team + (i + 1);
      var dot = document.createElement('span');
      dot.className = 'slot-dot';
      var color = '#5f748c';
      if (val === PLAYER_ID) color = PLAYER_COLOR;
      else { var cb = getBot(val); if (cb && cb.color) color = cb.color; }
      dot.style.background = color;
      dot.style.color = color;

      var selWrap = document.createElement('div');
      selWrap.className = 'slot-select-wrap';
      var sel = mkEl('button','slot-select');
      sel.type='button';
      sel.setAttribute('aria-haspopup','dialog');
      var bot=getBot(val), group=botGroup(val);
      var name=val===PLAYER_ID?'🎮 玩家':bot?.name||'选择坦克';
      var level=group && group[0].startsWith('GPT') ? group[0].slice(-2) : '';
      var rank=bot?.rank||'';
      sel.style.setProperty('--accent',group?.[1]||'#96abc0');
      sel.append(mkEl('span','',name));

      var smallTxt=rank||level||(denseOpt?'':(bot?.tag||''));
      if (smallTxt) {
        var sm=mkEl('small','',smallTxt);
        if (rank) sm.style.color=rankColor(rank);
        sel.append(sm);
      }
      sel.title=[name,rank,level,bot?.desc].filter(Boolean).join(' · ');
      sel.setAttribute('aria-label',team+(i+1)+' '+sel.title);
      sel.onclick=function(){openGarage(team,i);};
      selWrap.appendChild(sel);
      row.appendChild(idxEl);
      row.appendChild(dot);
      row.appendChild(selWrap);
      row.appendChild(vehicleSelect(team,i));
      wrap.appendChild(row);
    });
  });
}
function applyDemoLineup(){
  var ok = state.bots.filter(function(b){ return b.ok !== false && !b.train; });
  var pool = ok.length >= 2 ? ok : state.bots;
  if (!pool.length) return false;
  if (pool.length >= 4) {
    // 演示阵容：两支「全能」分居两队 + 两台特色车，保证有看点
    state.slots = {
      A: [pool[0].id, pool[2].id],
      B: [pool[1].id, pool[3].id]
    };
  } else {
    state.slots = {
      A: [pool[0].id],
      B: [(pool[1] || pool[0]).id]
    };
  }
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  try { onLineupModeChange('lineup'); } catch (eLineup) {}
  return true;
}
function randomLineupAndStart(){
  if (rankedLockInfo()) { toast('排位对局进行中，请先结束本局', true); return false; }
  if (state.busy || (state.mode === 'live' && state.live && !state.live.done)) return false;
  if (!state.bots.length) { toast('算法库为空：先把 .py 放进 bots/ 再点「重新扫描算法」', true); return false; }
  var ok = state.bots.filter(function(b){ return b.ok !== false && !b.train; });
  var pool = (ok.length ? ok : state.bots).slice();
  for (var i = pool.length - 1; i > 0; i--) {
    var j = Math.floor(Math.random() * (i + 1));
    var tmp = pool[i]; pool[i] = pool[j]; pool[j] = tmp;
  }
  var maxPer = Math.max(1, Math.min(10, Math.floor(pool.length / 2)));
  if (pool.length === 1) maxPer = 1;
  var na = 1 + Math.floor(Math.random() * maxPer);
  var nb = 1 + Math.floor(Math.random() * maxPer);
  var total = na + nb;
  var picks = [];
  for (var k = 0; k < total; k++) picks.push(pool[k % pool.length].id);
  if (na === 1 && nb === 1 && picks[0] === picks[1] && pool.length > 1) picks[1] = pool[1].id;
  state.slots = { A: picks.slice(0, na), B: picks.slice(na, na + nb) };
  try { onLineupModeChange('lineup'); } catch (eLineup) {}
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  startFight();
  return true;
}
function availBotIds(){
  var out = [];
  for (var i = 0; i < state.bots.length; i++) if (state.bots[i].ok !== false) out.push(state.bots[i].id);
  return out;
}
function presetTeam(want, target, globalUsed){
  var avail = availBotIds().filter(function(id){ var bb = getBot(id); return bb && !bb.train; });
  var out = [];
  var i;
  (want || []).forEach(function(id){
    if (out.length < target && avail.indexOf(id) >= 0 && out.indexOf(id) < 0) out.push(id);
  });
  for (i = 0; i < avail.length && out.length < target; i++) {
    if (!globalUsed[avail[i]] && out.indexOf(avail[i]) < 0) out.push(avail[i]);
  }
  for (i = 0; i < avail.length && out.length < target; i++) {
    if (out.indexOf(avail[i]) < 0) out.push(avail[i]);
  }
  return out;
}
function applyPreset(id){
  if (rankedLockInfo()) { toast('排位对局进行中，预设本局不生效，请先结束本局', true); return false; }
  var preset = null;
  for (var pi = 0; pi < PRESETS.length; pi++) if (PRESETS[pi].id === id) { preset = PRESETS[pi]; break; }
  if (!preset) return false;
  var avail = availBotIds();
  if (!avail.length) {
    toast(state.botsError ? ('算法库加载失败，暂时无法应用预设：' + state.botsError) : '算法库为空或加载中，暂时无法应用预设', true);
    if (!state.bots.length) { botsRetryCount = 0; refreshBots(false, true); }
    return false;
  }
  var A, B, missing = [];
  if (preset.train) {
    // 训练人机：玩家 vs 指定难度的训练 AI（1v1，中图）
    A = [PLAYER_ID];
    B = (preset.b || []).filter(function(x){ return avail.indexOf(x) >= 0; });
    (preset.b || []).forEach(function(x){ if (avail.indexOf(x) < 0 && missing.indexOf(x) < 0) missing.push(x); });
    if (!B.length) {
      toast('训练 AI 未就绪（缺少 ' + (preset.b || []).join('、') + '），请点「重新扫描算法」后重试', true);
      return false;
    }
    setPace(false);
  } else if (preset.formation) {
    A='侧袭 破阵 救援 破阵 统筹 侧袭 救援 侧袭 破阵 救援'.split(' ').map(role=>'GPT-'+role);
    if (A.some(id=>!avail.includes(id))) { toast('缺少 GPT 高级坦克，请重新扫描',true); return false; }
    B=A.slice().reverse();
    setPace(true);
  } else if (preset.mega) {
    var noTrain = avail.filter(function(id){ var bb = getBot(id); return bb && !bb.train; });
    A = noTrain.slice(0, 10);
    B = noTrain.length > 10 ? noTrain.slice(-10) : noTrain.slice();
  } else {
    var globalUsed = {};
    A = presetTeam(preset.a, preset.a.length, globalUsed);
    A.forEach(function(x){ globalUsed[x] = true; });
    B = presetTeam(preset.b, preset.b.length, globalUsed);
    preset.a.concat(preset.b).forEach(function(x){ if (avail.indexOf(x) < 0 && missing.indexOf(x) < 0) missing.push(x); });
  }
  var presetSize = (preset.mega || preset.formation) ? 'front' : 'medium';
  setMapSize(presetSize);
  state.slots = { A: A, B: B };
  try { onLineupModeChange('preset'); } catch (ePresetMap) {}
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  var msg = '已应用预设：' + preset.label + '（A ' + A.length + ' 台 / B ' + B.length + ' 台 · 地图 ' + mapSizeLabel(state.mapSize) + (state.mapAuto && state.mapAuto.source === 'armor5' ? ' · 按阵容段位自动' : '') + '）';
  if (missing.length) msg += ' · 缺少 ' + missing.join('、') + '，已尽量补位';
  toast(msg);
  return true;
}

/* ---------- 段位内战：按排位局构成一键填 A/B 各 5 台 AI（无玩家） ----------
 * v12：AI 池与每档构成全部读 /api/config 的 rank_ladder（后端 ranked.ladder 动态计算，随 ranks.json 更新），
 * 前端不再写死任何档位人数/构成。 */
var TIER_WAR_ORDER = ['巅峰', '王者', '大师', '钻石', '铂金', '黄金', '白银', '青铜'];
function tierWarComps(){
  var out = {};
  var lad = state.rankLadder || [];
  for (var i = 0; i < lad.length; i++) {
    var row = lad[i];
    if (row && row.tier && row.comp && typeof row.comp === 'object') out[row.tier] = row.comp;
  }
  return out;
}
function tierMix(tier){
  return (state.rankLadder||[]).find(r=>r.tier===tier)?.mix;
}
function mixHint(tier){
  const rule=tierMix(tier);
  return rule?'（'+Math.round(rule.chance*100)+'% 换入 1 位'+rule.guest+'）':'';
}
function syncTierWarTitles(){
  var comps = tierWarComps();
  var btns = document.querySelectorAll('#tierWarRow button[data-tier-war]');
  for (var i = 0; i < btns.length; i++) {
    var tier = btns[i].getAttribute('data-tier-war');
    var comp = comps[tier];
    if (!comp) continue;
    var txt = TIER_WAR_ORDER.filter(function(t){ return comp[t]; }).map(function(t){ return comp[t] + ' ' + t; }).join(' + ');
    btns[i].title = tier + '局：' + txt + mixHint(tier);
  }
}
function shuffleArr(a){
  for (var i = a.length - 1; i > 0; i--) {
    var j = Math.floor(Math.random() * (i + 1));
    var t = a[i]; a[i] = a[j]; a[j] = t;
  }
  return a;
}
function tierWarCompText(comp){
  return TIER_WAR_ORDER.filter(function(t){ return comp[t]; }).map(function(t){ return comp[t] + ' ' + t; }).join(' + ');
}
function tierWarLineup(tier){
  if (tier === '定位赛') {
    var pending = [];
    for (var pi = 0; pi < state.bots.length; pi++) {
      var pb = state.bots[pi];
      if (!pb || pb.ok === false || pb.tag === '训练') continue;
      if ((pb.placement_left || 0) > 0 || !pb.rank) pending.push(pb);
    }
    if (!pending.length) return null;
    // 优先抽取已在定级途中（打过 1~4 把）的新 AI，最多放 2 台（A/B 各 1 台），其余 8~9 席用目标段位老 AI 填充
    pending.sort(function(a, b){ return (a.placement_left || 5) - (b.placement_left || 5); });
    var lead = pending[0];
    var targetTier = lead.placement_tier || '黄金';
    var sameTier = pending.filter(function(b){ return (b.placement_tier || '黄金') === targetTier; });
    var chosen = sameTier.slice(0, 2);
    // 用目标段位（黄金/铂金/钻石/白银/青铜）的标准段位内战构成生成 10 席老 AI，再把 1~2 台待定级 AI 放入 A1/B1
    var baseLu = tierWarLineup(targetTier);
    if (!baseLu) {
      var fallback = state.bots.filter(function(b){ return b && b.ok !== false && b.rank && b.tag !== '训练'; }).map(function(b){ return b.id; });
      shuffleArr(fallback);
      if (fallback.length < 10) return null;
      baseLu = { A: fallback.slice(0, 5), B: fallback.slice(5, 10), comp: {} };
    }
    baseLu.A[0] = chosen[0].id;
    if (chosen.length >= 2) baseLu.B[0] = chosen[1].id;
    return { A: baseLu.A, B: baseLu.B, comp: baseLu.comp, targetTier: targetTier, placementBots: chosen };
  }
  var comp = tierWarComps()[tier];
  if (!comp) return null;
  var pools = {};
  for (var i = 0; i < state.bots.length; i++) {
    var b = state.bots[i];
    if (!b || b.ok === false || !b.rank) continue;
    (pools[b.rank] = pools[b.rank] || []).push(b.id);
  }
  const rule=tierMix(tier);
  comp={...comp};
  if(rule && pools[rule.guest]?.length && Math.random()<rule.chance){
    comp[tier]--;
    comp[rule.guest]=1;
  }
  var A = [], B = [], seatIdx = 0;
  TIER_WAR_ORDER.forEach(function(t){
    var n = comp[t] || 0;
    if (!n) return;
    var pool = (pools[t] || []).slice();
    if (!pool.length) return;
    shuffleArr(pool);
    for (var k = 0; k < n; k++) {
      var bot = pool[k % pool.length];
      if (seatIdx % 2 === 0) A.push(bot);
      else B.push(bot);
      seatIdx++;
    }
  });
  if(A.length!==5||B.length!==5)return null;
  if(rule && Math.random()<.5)[A,B]=[B,A];
  return { A: A, B: B, comp:comp };
}
function applyTierWar(tier){
  if (rankedLockInfo()) { toast('排位对局进行中，段位内战请先结束本局', true); return false; }
  if (tier !== '定位赛' && !tierWarComps()[tier]) { toast('段位构成仍在加载（读取 ranks.json），请稍候再试', true); return false; }
  if (!state.bots.length) {
    toast(state.botsError ? ('算法库加载失败：' + state.botsError) : '算法库为空或加载中，暂时无法选人', true);
    return false;
  }
  var lu = tierWarLineup(tier);
  if (!lu || !lu.A.length || !lu.B.length) {
    toast(tier === '定位赛' ? '当前所有 AI 均已完成 5 场定级，可直接点击各段位内战！' : (tier + '局缺少可用 AI，请刷新算法库后再试'), true);
    return false;
  }
  state.slots = { A: lu.A, B: lu.B };
  state.tierWarTier = tier;
  state.mapManual = false;
  state.mapAuto = null;
  var mapTier = tier === '定位赛' ? (lu.targetTier || '黄金') : tier;
  applyAutoMap('tier-war', mapTier, { quiet: true });
  renderConfig();
  updateIdlePreviewHud();
  syncStatusUI();
  var tierMapLbl = tierMapLabel(mapTier) || mapSizeLabel(state.mapSize);
  if (tier === '定位赛') {
    var namesTxt = (lu.placementBots || []).map(function(b){ return b.id + '(第' + (6 - (b.placement_left || 5)) + '/5把)'; }).join('、');
    toast('🎯 定位赛 → ' + mapTier + '局（地图 ' + tierMapLbl + '）· 待定级：' + namesTxt + ' + 老 AI 陪考');
  } else {
    toast('已选人：' + tier + '局内战（' + tierWarCompText(lu.comp) + '）· 地图：' + tierMapLbl + ' · 完赛实时结算 LP 与段位');
  }
  return true;
}

/* ======================================================================
 * 5. 模式 / HUD / 状态栏
 * ==================================================================== */
function modeInfo(){
  if (state.mode === 'replay' && state.replay) {
    if (state.overlayVisible) return { text: '结算', cls: 'over' };
    return state.playing ? { text: '回放', cls: 'replay' } : { text: '暂停', cls: 'replay' };
  }
    if (state.mode === 'live' && state.live) {
      if (state.live.training) {
        if (state.live.done) return { text: '训练结束', cls: 'over' };
        if (state.live.stopRequested) return { text: '结束中', cls: 'live' };
        return { text: '木桩训练', cls: 'live' };
      }
      if (state.live.done) return { text: '结算', cls: 'over' };
    if (state.live.stopRequested) return { text: '结算中', cls: 'live' };
    if (state.live.ranked) {
      var rkInfo = state.live.ranked;
      if (rkInfo.placement) return { text: '⚔ 定位赛 ' + (rkInfo.game || 1) + '/' + (rkInfo.total || 5), cls: 'ranked' };
      return { text: '⚔ 排位 · ' + (rkInfo.tier || '') + '局', cls: 'ranked' };
    }
    return { text: '实时对战', cls: 'live' };
  }
  if (state.loading) return { text: '准备中', cls: 'replay' };
  return { text: '待命', cls: '' };
}

var hudState = {
  A: { sig: null, refs: null },
  B: { sig: null, refs: null },
  mode: null, modeCls: null, time: null, total: null, seed: null
};
function hudTeamSig(list){
  return list.map(function(t){
    return [t.idx, t.team, t.slot, t.name || '', t.is_player ? 1 : 0, t.color || '', t.hidden ? 1 : 0].join('~');
  }).join('|');
}
function buildHudSide(side, list){
  var root = side === 'A' ? els.hudA : els.hudB;
  if (!root) return null;
  root.innerHTML = '';
  root.classList.toggle('dense', list.length > 4);
  var sideCls = side.toLowerCase();
  var head = mkEl('div', 'hud-team-head');
  var badge = mkEl('span', 'team-badge ' + sideCls, side);
  var nameEl = mkEl('span', 'hud-team-name');
  var aliveEl = mkEl('span', 'hud-alive');
  var warEl = mkEl('span', 'hud-war');
  warEl.hidden = true;
  var hpNumEl = mkEl('span', 'hud-hpnum');
  head.appendChild(badge);
  head.appendChild(nameEl);
  head.appendChild(aliveEl);
  head.appendChild(warEl);
  head.appendChild(hpNumEl);
  var barWrap = mkEl('div', 'hud-totalbar');
  var barFill = mkEl('i');
  barWrap.appendChild(barFill);
  var chipsEl = mkEl('div', 'hud-chips');
  var chips = [];
  list.forEach(function(t, i){
    var hideEnemy = !!(t.hidden && !t.is_player);
    var chip = mkEl('div', 'hud-chip' + (t.is_player ? ' is-player' : '') + (hideEnemy ? ' is-hidden' : ''));
    chip.dataset.team = t.team === 1 ? '1' : '0';
    chip.dataset.slot = String(t.slot != null ? t.slot : i);
    chip.dataset.idx = String(t.idx != null ? t.idx : i);
    var dot = mkEl('span', 'dot');
    dot.style.background = t.color || '#8ea3ba';
    dot.style.color = t.color || '#8ea3ba';
    var idxEl = mkEl('span', 'chip-idx', (t.team === 1 ? 'B' : 'A') + ((t.slot != null ? t.slot : i) + 1));
    var nameC = mkEl('span', 'chip-name', (t.is_player ? '🎮 ' : '') + (hideEnemy ? '?' : (t.name || '?')));
    var bar = mkEl('span', 'chip-bar');
    var fill = mkEl('i');
    bar.appendChild(fill);
    var shieldEl = mkEl('span', 'chip-shield');
    chip.appendChild(dot);
    chip.appendChild(idxEl);
    chip.appendChild(nameC);
    chip.appendChild(bar);
    chip.appendChild(shieldEl);
    chip.title = hideEnemy ? '未在当前视野内（无信息）；点击无法锁定' :
      ('点击锁定镜头：' + (t.is_player ? '玩家' : (t.name || '')) + (t.tag ? ' · ' + t.tag : '') + '（再点其他坦克切换）');
    chipsEl.appendChild(chip);
    chips.push({ chip: chip, fill: fill, bar: bar, shieldEl: shieldEl, lastPct: -1, lastCls: null, lastShield: -1, lastAlive: null });
  });
  root.appendChild(head);
  root.appendChild(barWrap);
  root.appendChild(chipsEl);
  return {
    root: root, nameEl: nameEl, aliveEl: aliveEl, hpNumEl: hpNumEl, barWrap: barWrap, barFill: barFill, chips: chips,
    warEl: warEl, lastName: null, lastAlive: null, lastHpNum: null, lastPct: -1, lastLow: null, lastWar: null
  };
}
function updateHud(tanks, time, timeLimit, seed, battle){
  var abHud0 = document.getElementById('abHud');
  if (abHud0 && abHud0.hidden) abHud0.hidden = false;
  hideCustomReplayHud();
  var all = Array.isArray(tanks) ? tanks : [];
  var groups = { A: [], B: [] };
  all.forEach(function(t){ if (!t) return; (t.team === 1 ? groups.B : groups.A).push(t); });
  var bst = bountyState({ battle: battle || null, tanks: all });
  ['A', 'B'].forEach(function(side){
    var list = groups[side];
    var sig = hudTeamSig(list);
    var cache = hudState[side];
    if (cache.sig !== sig || !cache.refs) {
      cache.sig = sig;
      cache.refs = buildHudSide(side, list);
    }
    var refs = cache.refs;
    if (!refs) return;
    var masked = list.some(t => t.hidden);
    var totalHp = 0, maxHp = 0, aliveN = 0;
    for (var i = 0; i < list.length; i++) {
      var t = list[i];
      if (masked && t.hidden) continue;
      var hp = Math.max(0, num(t.hp, 0));
      totalHp += hp;
      maxHp += num(t.max_hp, TANK_HP) || TANK_HP;
      if (t.alive !== false && hp > 0.01) aliveN++;
    }
    var fullNames = list.map(function(x){
      if (masked && x.hidden) return '?';
      return x.is_player ? ('🎮 ' + (x.name || '玩家')) : (x.name || '?');
    }).join(' + ');
    var pChipName = null;
    for (var pci = 0; pci < list.length; pci++) if (list[pci].is_player) { pChipName = list[pci].name || '玩家'; break; }
    var compact = list.length > 4;
    var name = list.length ? (compact ? ((side === 'A' ? 'A 队' : 'B 队') + (pChipName ? ' · 🎮 ' + pChipName : '') + ' · ' + list.length + ' 台') : fullNames) : (side === 'A' ? 'A 队' : 'B 队');
    if (refs.lastName !== name) { refs.nameEl.textContent = name; refs.nameEl.title = compact ? ((side === 'A' ? 'A 队' : 'B 队') + '：' + fullNames) : name; refs.lastName = name; }
    var idlePreview = state.mode === 'idle' && !state.loading;
    var aliveTxt = masked ? '可见 '+aliveN+'/'+list.length : list.length ? ((idlePreview ? '就绪 ' : '存活 ') + aliveN + '/' + list.length) : '待命';
    if (refs.lastAlive !== aliveTxt) { refs.aliveEl.textContent = aliveTxt; refs.lastAlive = aliveTxt; }
    var hpNum = masked ? '视野受限' : list.length ? (Math.round(totalHp) + ' / ' + maxHp) : '—';
    if (refs.lastHpNum !== hpNum) { refs.hpNumEl.textContent = hpNum; refs.lastHpNum = hpNum; }
    var sideIdx = side === 'A' ? 0 : 1;
    var warShow = !!bst.on;
    var warTxt = '';
    if (warShow) {
      warTxt = '战功 ' + Math.round(bst.war[sideIdx]) + ' · 悬赏 ' + Math.round(bst.teamBounty[sideIdx]) + ' · 增援 ' + Math.round(num(bst.revives[sideIdx], 0)) + '/' + bst.reviveMax;
      var pMin = null;
      for (var pi = 0; pi < bst.pending.length; pi++) {
        var pp = bst.pending[pi];
        if (!pp || (pp.team === 1 ? 1 : 0) !== sideIdx) continue;
        var pd = Math.max(0, num(pp.due, 0));
        if (pMin == null || pd < pMin) pMin = pd;
      }
      if (pMin != null) warTxt += ' · ⏳增援 ' + pMin.toFixed(1) + 's';
    }
    if (refs.lastWar !== warTxt) { if (refs.warEl) refs.warEl.textContent = warTxt; refs.lastWar = warTxt; }
    if (refs.warEl) {
      if (refs.warEl.hidden === warShow) refs.warEl.hidden = !warShow;
      if (warShow) refs.warEl.title = '战功：击杀 +100；击杀悬赏目标 = 100 + 目标悬赏；击杀者悬赏 +100（上限 500）；时间到先比战功再比剩余血量。悬赏 = 己方存活坦克当前悬赏之和（对手击杀可拿到的赏金）。增援：逆风方（人数或战功落后）每次击杀且己方有阵亡队友 → 2s 后增援一名阵亡队友（60% 血、1.6s 无敌），每队最多 2 次；领先方击杀只拿战功。';
    }
    var pct = maxHp > 0 ? clamp(totalHp / maxHp * 100, 0, 100) : 0;
    if (refs.lastPct !== pct) { refs.barFill.style.width = pct.toFixed(1) + '%'; refs.lastPct = pct; }
    var low = list.length > 0 && pct <= 30;
    if (refs.lastLow !== low) { refs.barWrap.classList.toggle('low', low); refs.lastLow = low; }
    for (var k = 0; k < list.length; k++) {
      var item = refs.chips[k];
      if (!item) continue;
      var tk = list[k];
      var hp2 = Math.max(0, num(tk.hp, 0));
      var max2 = num(tk.max_hp, TANK_HP) || TANK_HP;
      var cpct = clamp(hp2 / max2 * 100, 0, 100);
      var alive = tk.hidden || (tk.alive !== false && hp2 > 0.01);
      item.chip.style.opacity=tk.hidden?'.45':'';
      if (item.lastPct !== cpct) { item.fill.style.width = cpct.toFixed(1) + '%'; item.lastPct = cpct; }
      var cls = cpct <= 28 ? 'low' : (cpct <= 55 ? 'mid' : '');
      if (item.lastCls !== cls) { item.bar.className = 'chip-bar' + (cls ? ' ' + cls : ''); item.lastCls = cls; }
      if (item.lastAlive !== alive) { item.chip.classList.toggle('dead', !alive); item.lastAlive = alive; }
      var sh = tk.hidden?-1:Math.round(num(tk.shield, 0));
      if (item.lastShield !== sh) { item.shieldEl.textContent = sh<0?'?':sh > 0 ? ('🛡' + sh) : ''; item.lastShield = sh; }
    }
  });
  // 中央
  var mi = modeInfo();
  if (hudState.mode !== mi.text) { if (els.hudMode) { els.hudMode.textContent = mi.text; els.hudMode.className = 'hud-mode' + (mi.cls ? ' ' + mi.cls : ''); } hudState.mode = mi.text; }
  if (hudState.modeCls !== mi.cls) { if (els.hudMode) els.hudMode.className = 'hud-mode' + (mi.cls ? ' ' + mi.cls : ''); hudState.modeCls = mi.cls; }
  var curTxt = fmtClock(time);
  if (hudState.time !== curTxt) { if (els.hudTime) els.hudTime.textContent = curTxt; hudState.time = curTxt; }
  var totTxt = (state.mode === 'live' && state.live && state.live.training) ? '不限' : fmtClock(timeLimit || 0);
  if (hudState.total !== totTxt) { if (els.hudTotal) els.hudTotal.textContent = totTxt; hudState.total = totTxt; }
  var seedTxt = (seed != null && isFinite(seed)) ? ('种子 #' + seed) : '种子 —';
  if (hudState.seed !== seedTxt) { if (els.hudSeed) els.hudSeed.textContent = seedTxt; hudState.seed = seedTxt; }
}
function updateIdlePreviewHud(){
  if (state.mode !== 'idle') return;
  updateHud(previewTanksFromSlots(), 0, 90, null);
}
var uiCache = { sig: null, noteKind: null, botCount: null };
function syncBotCount(){
  var el = els.botCount;
  if (!el) return;
  var txt, cls;
  var failed = botsFailedCount();
  var retrying = !!botsRetryTimer;
  if (!state.botsLoaded && !state.botsError) { txt = '算法库扫描中…'; cls = 'bot-count'; }
  else if (state.botsError && !state.bots.length) { txt = retrying ? '算法库重试中…' : '算法库加载失败'; cls = retrying ? 'bot-count' : 'bot-count err'; }
  else if (state.botsLoaded && !state.bots.length) { txt = '算法库为空'; cls = 'bot-count err'; }
  else if (state.bots.length && failed > 0) { txt = '算法库 ' + state.bots.length + ' 个 · ' + failed + ' 个失败' + (retrying ? ' · 重试中' : ''); cls = 'bot-count err'; }
  else if (state.bots.length) {
    var nTrain = 0;
    for (var ti = 0; ti < state.bots.length; ti++) if (state.bots[ti].train) nTrain++;
    txt = '算法库 ' + state.bots.length + ' 个' + (nTrain ? '（含训练 ' + nTrain + '）' : '');
    cls = 'bot-count ok';
  }
  else { txt = '算法库扫描中…'; cls = 'bot-count'; }
  var key = txt + '|' + cls;
  if (uiCache.botCount !== key) { el.textContent = txt; el.className = cls; uiCache.botCount = key; }
}
function syncStatusUI(){
  syncBotCount();
  var mi = modeInfo();
  var info = lineupInfo();
  var live = state.live;
  syncRankedLockUI();
  var rLock = rankedLockInfo();
  var liveActive = !!(state.mode === 'live' && live && !live.done);
  var block = state.busy === 'match' || state.busy === 'live' || state.busy === 'tournament';
  var sig = [
    mi.text, mi.cls, state.busy || '', liveActive ? 1 : 0, state.mode,
    info.ok ? 1 : 0, info.hasPlayer ? 1 : 0, state.playing ? 1 : 0,
    state.bots.length, state.botsLoaded ? 1 : 0, state.overlayVisible ? 1 : 0,
    botsFailedCount(), botsRetryTimer ? 1 : 0,
    live ? (live.done ? 2 : (live.stopRequested ? 1 : 0)) : 0,
    state.replay ? 1 : 0, rLock ? 1 : 0
  ].join('|');
  if (uiCache.sig === sig) return;
  uiCache.sig = sig;

  if (els.modePill) { els.modePill.textContent = mi.text; els.modePill.className = 'mode-pill' + (mi.cls ? ' ' + mi.cls : ''); }

  var noteKind = info.hasPlayer ? 'live' : 'replay';
  if (uiCache.noteKind !== noteKind) {
    uiCache.noteKind = noteKind;
    if (els.cfgNote) {
      els.cfgNote.className = 'cfg-note ' + noteKind;
      els.cfgNote.innerHTML = info.hasPlayer
        ? '🎮 <b>实时模式</b>：你将驾驶玩家坦克 —— <b>WASD / 方向键</b> 移动，<b>鼠标</b> 瞄准，<b>鼠标左键 / 空格</b> 开火'
        : '▶ <b>回放模式</b>：双方 AI 自动推演并录制，可暂停、倍速、拖动进度条复盘';
    }
  }

  var isLive = state.mode === 'live' && !!live;
  if (els.liveBar) els.liveBar.hidden = !isLive;
  if (els.playBar) els.playBar.hidden = isLive;
  if (els.canvasWrap) els.canvasWrap.classList.toggle('is-live', isLive && !live.done && !live.stopRequested);
  if (els.liveBar) els.liveBar.classList.toggle('done', !!(live && live.done));
  if (els.trainHud) els.trainHud.hidden = !(isLive && live && live.training && !live.done);
  if (els.liveTitle) {
    var lt = '实时对战';
    if (live) {
      if (live.training) lt = live.done ? '训练结束' : (live.stopRequested ? '正在结束训练' : '木桩训练 · 靶场');
      else if (live.done) lt = '本局结束';
      else if (live.stopRequested) lt = '正在结算';
      else if (live.ranked) lt = live.ranked.placement ? ('⚔ 排位 · 定位赛 ' + (live.ranked.game || 1) + '/' + (live.ranked.total || 5) + ' · ' + (live.ranked.tier || '青铜') + '局（玩家 + 4 AI vs 5 AI）') : ('⚔ 排位 · ' + (live.ranked.tier || '') + '局（玩家 + 4 AI vs 5 AI）');
      else lt = '实时对战';
    }
    if (els.liveTitle.textContent !== lt) els.liveTitle.textContent = lt;
  }

  var isReplay = state.mode === 'replay' && !!state.replay;
  if (els.btnPlay) {
    var disPlay = !isReplay || block;
    if (els.btnPlay.disabled !== disPlay) els.btnPlay.disabled = disPlay;
    var icon = state.playing ? '⏸' : '▶';
    if (els.btnPlay.textContent !== icon) els.btnPlay.textContent = icon;
    els.btnPlay.title = state.playing ? '暂停（空格）' : '播放（空格）';
  }
  if (els.btnRestart) { var disRe = !isReplay || block; if (els.btnRestart.disabled !== disRe) els.btnRestart.disabled = disRe; }
  if (els.seek) { var disSeek = !isReplay || block; if (els.seek.disabled !== disSeek) els.seek.disabled = disSeek; }

  var fightLabel = '▶ 开始对局';
  var fightDisabled = block || !info.ok;
  if (rLock) { fightLabel = '⚔ 排位对局进行中…'; fightDisabled = true; }
  else if (liveActive && live && live.training) { fightLabel = '🎯 木桩训练进行中'; fightDisabled = true; }
  else if (state.busy === 'match') fightLabel = '⏳ AI 推演中…';
  else if (state.busy === 'live') fightLabel = '⏳ 启动实时对局…';
  else if (state.busy === 'tournament') fightLabel = '▶ 开始对局';
  else if (liveActive && info.hasPlayer) { fightLabel = '↻ 重新开始实时对战'; fightDisabled = false; }
  else if (info.hasPlayer) fightLabel = '▶ 开始实时对战';
  if (els.btnFight) {
    if (els.btnFight.textContent !== fightLabel) els.btnFight.textContent = fightLabel;
    if (els.btnFight.disabled !== fightDisabled) els.btnFight.disabled = fightDisabled;
  }
  if (els.btnRandom) { var disRnd = block || liveActive || state.bots.length === 0 || !!rLock; if (els.btnRandom.disabled !== disRnd) els.btnRandom.disabled = disRnd; }
  var tourDisabled = block || liveActive || state.bots.length === 0 || !!rLock;
  if (els.btnTournament) {
    var tourTxt = state.busy === 'tournament' ? '⏳ 循环赛中…' : '🏆 循环赛';
    if (els.btnTournament.textContent !== tourTxt) els.btnTournament.textContent = tourTxt;
    if (els.btnTournament.disabled !== tourDisabled) els.btnTournament.disabled = tourDisabled;
  }
  if (els.btnTourGo) { if (els.btnTourGo.disabled !== tourDisabled) els.btnTourGo.disabled = tourDisabled; }
  if (els.btnWorlds) {
    var wDis = !!rLock;
    if (els.btnWorlds.disabled !== wDis) els.btnWorlds.disabled = wDis;
    var wTitle = wDis ? '排位对局进行中，请先结束本局' : '世界赛：16 队 5v5 · 小组赛 + 淘汰赛，可看每场回放';
    if (els.btnWorlds.title !== wTitle) els.btnWorlds.title = wTitle;
  }
  if (els.btnRank) { var kDis = !!rLock; if (els.btnRank.disabled !== kDis) els.btnRank.disabled = kDis; }
  if (els.btnRefresh) { if (els.btnRefresh.disabled !== !!rLock) els.btnRefresh.disabled = !!rLock; }
  if (els.btnStopLive && live) {
    var stopTxt = '■ 结束本局', stopDis = false;
    if (live.training) {
      stopTxt = '■ 结束训练';
      if (live.done) { stopTxt = '✓ 训练已结束'; stopDis = true; }
      else if (live.stopRequested) { stopTxt = '结束中…'; stopDis = true; }
    } else {
      if (live.done) { stopTxt = '✓ 本局已结束'; stopDis = true; }
      else if (live.stopRequested) { stopTxt = '结算中…'; stopDis = true; }
    }
    if (els.btnStopLive.textContent !== stopTxt) els.btnStopLive.textContent = stopTxt;
    if (els.btnStopLive.disabled !== stopDis) els.btnStopLive.disabled = stopDis;
  }
}

/* ======================================================================
 * 6. 覆盖层
 * ==================================================================== */
function hideOverlay(){
  if (els.overlay) {
    els.overlay.classList.remove('show');
    els.overlay.innerHTML = '';
  }
  state.overlayVisible = false;
  state.resultShown = false;
  syncStatusUI();
}
function showResult(payload){
  var overlay = els.overlay;
  if (!overlay) return;
  payload = payload || {};
  var r = payload.result || {};
  var tanks = Array.isArray(payload.tanks) ? payload.tanks : [];
  var stats = Array.isArray(payload.stats) ? payload.stats : [];
  var statMap = {};
  stats.forEach(function(s){ if (s && s.idx != null) statMap[s.idx] = s; });
  var winner = (r.winner === 0 || r.winner === 1) ? r.winner : null;
  var winColor = winner === 0 ? TEAM_COLORS[0] : (winner === 1 ? TEAM_COLORS[1] : '#cfd9e6');
  var title = winner === 0 ? 'A 队 获胜' : (winner === 1 ? 'B 队 获胜' : '平局');
  var playerTeam = null;
  tanks.forEach(function(t){ if (t && t.is_player) playerTeam = t.team === 1 ? 1 : 0; });
  var hp = Array.isArray(r.hp) ? r.hp : [0, 0];
  var battle = payload.battle || (state.lastDraw && state.lastDraw.battle) || null;
  var bountyOn = (r.bounty_on != null) ? !!r.bounty_on : ((payload.bounty_on != null) ? !!payload.bounty_on : !!(battle && battle.bounty_on));
  var war = Array.isArray(r.war_score) ? r.war_score : (Array.isArray(payload.war_score) ? payload.war_score : ((battle && Array.isArray(battle.war_score)) ? battle.war_score : null));
  var isWarTimeout = false;
  var reason = '对局结束';
  if (r.reason === 'kill') reason = '全灭对手';
  else if (r.reason === 'double_ko') reason = '同归于尽';
  else if (r.reason === 'timeout') {
    if (payload.endedEarly) reason = '手动结束 · 比血量';
    else if (bountyOn && war && war.length >= 2) {
      isWarTimeout = true;
      reason = '时间到 · 战功判定 A ' + Math.round(num(war[0], 0)) + ' : B ' + Math.round(num(war[1], 0)) + '（再比剩余血量）';
      if (Math.round(num(war[0], 0)) === Math.round(num(war[1], 0))) reason = '时间到 · 战功持平 A ' + Math.round(num(war[0], 0)) + ' : B ' + Math.round(num(war[1], 0)) + '（再比剩余血量）';
    }
    else reason = Math.abs(num(hp[0], 0) - num(hp[1], 0)) < 0.05 ? '时间到 · 血量持平' : '时间到 · 血量高者胜';
  } else if (r.reason) reason = String(r.reason)+(r.score?' '+r.score.join(' : '):'');

  var groups = { 0: [], 1: [] };
  tanks.slice().sort(function(a, b){ return num(a.idx, 0) - num(b.idx, 0); }).forEach(function(t){
    if (t) groups[t.team === 1 ? 1 : 0].push(t);
  });
  var kitDup = {}, tankPaint = {}, maxDmg = 1, teamDmg = [0, 0], mvpIdx = -1, mvpScore = -1, mvpTank = null;
  tanks.slice().sort(function(a, b){ return num(a.idx, 0) - num(b.idx, 0); }).forEach(function(t){
    if (!t) return;
    if (t.kit) {
      var v = kitDup[t.kit] || 0; kitDup[t.kit] = v + 1;
      tankPaint[t.idx] = armorColor(t.kit, v);
    }
    var st = statMap[t.idx] || {};
    var d = num(st.damage, 0);
    if (d > maxDmg) maxDmg = d;
    teamDmg[t.team === 1 ? 1 : 0] += d;
    var sc = num(st.kills, 0) * 100 + d + num(st.repair, 0) * 0.5 + (winner === t.team ? 35 : 0);
    if (sc > mvpScore) { mvpScore = sc; mvpIdx = t.idx; mvpTank = t; }
  });

  var twSettle = payload.tierWarSettlement || null;
  var twMap = {};
  if (twSettle && Array.isArray(twSettle.rows)) {
    twSettle.rows.forEach(function(rw){ if (rw && rw.idx != null) twMap[rw.idx] = rw; });
  }
  function tankRow(t){
    var s = statMap[t.idx] || {};
    var paint = tankPaint[t.idx] || t.color || '#888';
    var hits = num(s.hits, 0), shots = num(s.shots, 0);
    var acc = s.accuracy != null ? num(s.accuracy, 0) : (shots ? hits / shots * 100 : 0);
    var dmg = Math.round(num(s.damage, 0));
    var dmgPct = Math.round(Math.min(100, (dmg / Math.max(1, maxDmg)) * 100));
    var kills = num(s.kills, 0);
    var slotTxt = (t.team === 1 ? 'B' : 'A') + ((t.slot != null ? t.slot : 0) + 1);
    var err = s.errors ? '<span class="err" title="决策报错次数">⚠' + s.errors + '</span>' : '';
    var tw = twMap[t.idx] || null;
    var isMvp = tw ? (tw.badge === 'MVP') : (t.idx === mvpIdx && mvpScore > 0);
    var isSvp = !!(tw && tw.badge === 'SVP');
    var lpHtml = '';
    if (tw) {
      var dStr = (tw.delta > 0 ? '+' : '') + tw.delta;
      var cls = tw.delta > 0 ? 'up' : (tw.delta < 0 ? 'dn' : 'eq');
      var extra = tw.placement_done ? (' → 定级 ' + tw.new_tier) : (tw.placement_left > 0 ? (' 定位' + (5 - tw.placement_left) + '/5') : (tw.old_tier !== tw.new_tier ? (' → ' + tw.new_tier) : ''));
      lpHtml = '<span class="tw-lp ' + cls + '" title="实时积分变动">' + dStr + ' (' + tw.new_lp + 'LP' + esc(extra) + ')</span>';
    }
    return '<tr' + (isMvp ? ' class="mvp-row"' : '') + '>' +
      '<td><span class="t-name' + (t.is_player ? ' is-player' : '') + '">' +
        '<span class="dot" style="background:' + esc(paint) + ';color:' + esc(paint) + '"></span>' +
        '<span class="slot-chip">' + esc(slotTxt) + '</span>' +
        (t.is_player ? '🎮 ' : '') + esc(t.name || t.id || '?') +
        (t.kit ? '<span class="kit-chip">' + esc(t.kit) + '</span>' : '') +
        (isMvp ? '<span class="mvp-badge">👑 MVP' + (tw ? ' +3' : '') + '</span>' : '') +
        (isSvp ? '<span class="svp-badge">🛡 SVP 少扣3</span>' : '') +
        lpHtml +
      '</span>' + err + '</td>' +
      '<td>' + hits + ' / ' + shots + '</td>' +
      '<td class="dmg"><div class="dmg-cell"><span>' + dmg + (s.repair?' · 修 '+s.repair:'')+(s.bank?' · 撤 '+s.bank:'') + '</span><i class="dmg-bar" style="width:' + dmgPct + '%"></i></div></td>' +
      '<td>' + kills + '</td>' +
      '<td class="acc">' + acc.toFixed(1) + '%</td>' +
    '</tr>';
  }
  function teamSection(teamIdx){
    var list = groups[teamIdx];
    if (!list.length) return '';
    var col = TEAM_COLORS[teamIdx];
    var names = list.map(function(t){ return t.is_player ? ('🎮 ' + (t.name || '玩家')) : (t.name || '?'); }).join(' + ');
    var teamTxt = (teamIdx === 0 ? 'A 队' : 'B 队') + ' · ' + (list.length > 4 ? (list.length + ' 台') : names);
    return '<tr class="res-team-row" style="color:' + col + '">' +
      '<td colspan="5"><span class="dot" style="background:' + col + ';color:' + col + '"></span>' +
      esc(teamTxt) +
      '<em>总伤害 ' + Math.round(teamDmg[teamIdx]) + ' · 剩余血量 ' + Math.round(num(hp[teamIdx], 0)) + '</em></td></tr>' +
      list.map(tankRow).join('');
  }
  var totD = Math.max(1, teamDmg[0] + teamDmg[1]);
  var dmgBarHTML = '<div class="res-dmg-cmp"><span class="a">A 总伤 ' + Math.round(teamDmg[0]) + '</span><div class="res-dmg-track"><i style="width:' + Math.round(teamDmg[0] / totD * 100) + '%"></i></div><span class="b">B 总伤 ' + Math.round(teamDmg[1]) + '</span></div>';
  var mvpHTML = (mvpTank && mvpScore > 0) ? (function(){
    var ms = statMap[mvpIdx] || {};
    return '<div class="res-mvp">👑 本局 MVP：<b>' + esc((mvpTank.is_player ? '🎮 ' : '') + (mvpTank.name || mvpTank.id || '?')) + '</b>' +
      (mvpTank.kit ? (' · ' + esc(mvpTank.kit)) : '') + ' · 伤害 ' + Math.round(num(ms.damage, 0)) + ' · 击杀 ' + num(ms.kills, 0) + '</div>';
  })() : '';
  var manyCls = tanks.length > 6 ? ' many' : '';
  var table = '<div class="res-table-wrap"><table class="res-table' + manyCls + '"><thead><tr><th>坦克</th><th>命中 / 开火</th><th>伤害</th><th>击杀</th><th>命中率</th></tr></thead><tbody>' +
    teamSection(0) + teamSection(1) + '</tbody></table></div>';
  var pInfo = payload.player || null;
  var playerLine = '';
  if (pInfo && pInfo.name) {
    var pRes = pInfo.win ? '胜' : (pInfo.draw ? '平' : '负');
    var pCls = pInfo.win ? 'win' : (pInfo.draw ? 'draw' : 'lose');
    playerLine = '<div class="res-player">🎮 <b>' + esc(pInfo.name) + '</b>：<span class="rp-tag ' + pCls + '">' + pRes + '</span> · 击杀 ' + num(pInfo.kills, 0) + ' · 伤害 ' + Math.round(num(pInfo.damage, 0)) + ' · 已计入战绩</div>';
  }
  var rankedHTML = rankedResultHTML(payload.ranked);
  var html =
    '<div class="res-card' + (payload.ranked ? ' ranked' : '') + '" style="--win:' + winColor + '">' +
      '<div class="res-eyebrow">对局结束' + (payload.seed != null ? ' · 种子 #' + esc(String(payload.seed)) : '') + '</div>' +
      '<div class="res-title">' + esc(title) + '</div>' +
      '<div class="res-sub">' + esc(reason) + ' · 用时 <b>' + fmtSec(r.time) + '</b> 秒</div>' +
      '<div class="res-score"><span class="sc a">A ' + (isWarTimeout ? Math.round(num(war[0], 0)) : Math.round(num(hp[0], 0))) + '</span><span class="vs">' + (isWarTimeout ? '战功' : '剩余血量') + '</span><span class="sc b">' + (isWarTimeout ? Math.round(num(war[1], 0)) : Math.round(num(hp[1], 0))) + ' B</span></div>' +
      dmgBarHTML + mvpHTML +
      table +
      rankedHTML +
      playerLine +
      '<div class="res-actions">' +
        '<button class="btn primary" type="button" data-act="again">↻ 再来一局</button>' +
        (!payload.ranked ? '<button class="btn ghost" type="button" data-act="random">🎲 随机再战</button>' : '') +
        (payload.mode === 'replay' ? '<button class="btn ghost" type="button" data-act="replay">↺ 重播回放</button>' : '') +
        '<button class="btn ghost" type="button" data-act="close">查看棋盘</button>' +
      '</div>' +
      (payload.mode === 'live' && !pInfo ? '<div class="res-note">未登录玩家名，本局未计入战绩（右上角 👤 登录后再战即可记录）</div>' : '') +
      (payload.endedEarly ? '<div class="res-note">本局由玩家手动结束，按当前剩余血量判定胜负</div>' : '') +
    '</div>';
  overlay.innerHTML = html;
  overlay.classList.add('show');
  if (overlay.scrollTop != null) overlay.scrollTop = 0;
  state.overlayVisible = true;
  state.resultShown = true;
  state.lastRanked = !!payload.ranked;
  playResultSound(winner, playerTeam);
  syncStatusUI();
}
function closeTrainingSession(){
  hideOverlay();
  var live = state.live;
  if (els.trainHud) els.trainHud.hidden = true;
  if (els.battleHud) els.battleHud.hidden = true;
  if (live && live.training) disposeLive();
}
function onOverlayClick(e){
  var t = e && e.target;
  var btn = null;
  if (t && t.closest) {
    try { btn = t.closest('button[data-act]'); } catch (err) { btn = null; }
  } else if (t && t.getAttribute && t.getAttribute('data-act')) {
    btn = t;
  }
    if (!btn) {
      if (t === els.overlay) {
        if (state.live && state.live.training && state.live.done) closeTrainingSession();
        else hideOverlay();
      }
      return;
    }
  var act = btn.getAttribute('data-act');
  if (act === 'again') {
    hideOverlay();
    if (state.lastRanked) startRanked({ timeLimit: state.rankedTestTL });
    else if (state.resultKind === 'big' && state.bigOpts) startBigBattle(state.bigOpts);
    else if (state.resultKind === 'royale' && state.royaleOpts) startRoyale(state.royaleOpts);
    else if (state.tierWarTier) { if (applyTierWar(state.tierWarTier)) startFight(); }
    else startFight();
  }
    else if (act === 'random') { hideOverlay(); randomLineupAndStart(); }
    else if (act === 'replay') { hideOverlay(); if (window.TankJuice) window.TankJuice.reset(); restartReplay(); }
    else if (act === 'big-again') { hideOverlay(); startBigBattle(state.bigOpts || null); }
    else if (act === 'royale-again') { hideOverlay(); startRoyale(state.royaleOpts || null); }
    else if (act === 'big-config') { hideOverlay(); openBigDlg(); }
    else if (act === 'royale-config') { hideOverlay(); openRoyaleDlg(); }
    else if (act === 'close') { hideOverlay(); }
    else if (act === 'train-again') {
      var tcfg = state.live && state.live.training ? Object.assign({}, state.live.training) : null;
      hideOverlay();
      if (tcfg) startTraining(tcfg, true);
      else openTrainDlg();
    }
    else if (act === 'train-config') {
      var ccfg = state.live && state.live.training ? Object.assign({}, state.live.training) : null;
      hideOverlay();
      if (ccfg) {
        trainPref = Object.assign({}, trainPref, ccfg);
        if (els.trainHud) els.trainHud.hidden = true;
        if (els.battleHud) els.battleHud.hidden = true;
        disposeLive();
      }
      openTrainDlg();
    }
    else if (act === 'train-close') { closeTrainingSession(); }
  }

/* ======================================================================
 * 7. 回放
 * ==================================================================== */
function replayGridAt(tick){
  var prep = state.prep;
  if (!prep) return null;
  var changes = prep.changes;
  var cache = prep.gridCache;
  if (cache && cache.tick === tick) return cache;
  var g, i;
  if (cache && tick > cache.tick) {
    g = cache.grid;
    i = cache.applied;
    while (i < changes.length && changes[i].t <= tick) {
      g[changes[i].r * COLS + changes[i].c] = 0;
      i++;
    }
    cache.tick = tick; cache.applied = i;
    return cache;
  }
  g = prep.grid0.slice();
  i = 0;
  while (i < changes.length && changes[i].t <= tick) {
    g[changes[i].r * COLS + changes[i].c] = 0;
    i++;
  }
  prep.gridCache = { tick: tick, applied: i, grid: g };
  return prep.gridCache;
}
function buildReplayView(frameFloat){
  var prep = state.prep;
  if (!prep || !prep.frames.length) return null;
  var frames = prep.frames;
  var fps = num(prep.fps, 60) || 60;
  var maxF = prep.maxFrame;
  var f = clamp(Number(frameFloat) || 0, 0, maxF);
  var f0 = Math.floor(f);
  var f1 = Math.min(maxF, f0 + 1);
  var alpha = f1 === f0 ? 0 : (f - f0);
  var A = frames[f0] || [[], [], []];
  var B = frames[f1] || A;
  var ta = A[0] || [], tb = B[0] || [];
  var meta = prep.meta;
  var tanks = new Array(meta.length);
  for (var i = 0; i < meta.length; i++) {
    var a = ta[i] || [0, 0, 0, 0, 0, 0];
    var b = tb[i] || a;
    var hp = num(a[4], 0) + (num(b[4], 0) - num(a[4], 0)) * alpha;
    tanks[i] = Object.assign({}, meta[i], {
      x: num(a[0], 0) + (num(b[0], 0) - num(a[0], 0)) * alpha,
      y: num(a[1], 0) + (num(b[1], 0) - num(a[1], 0)) * alpha,
      angle: lerpAngle(num(a[2], 0), num(b[2], 0), alpha),
      turret: lerpAngle(num(a[3], 0), num(b[3], 0), alpha),
      hp: Math.max(0, hp),
      max_hp: A[4]?.units[i]?.cap || meta[i].max_hp || TANK_HP,
      shield: Math.max(0, num(b[5], 0)),
      alive: hp > 0.05,
      vx: (num(b[0], 0) - num(a[0], 0)) * fps,
      vy: (num(b[1], 0) - num(a[1], 0)) * fps
    });
  }
  // 子弹：A 帧匹配 B 帧，逐帧插值；消失的淡出、新出现的淡入
  var ba = A[1] || [], bb = B[1] || [];
  var bullets = [];
  if (A === B || f0 === maxF) {
    for (var j0 = 0; j0 < ba.length; j0++) {
      var b0 = ba[j0];
      bullets.push({ x: num(b0[0], 0), y: num(b0[1], 0), team: b0[2] === 1 ? 1 : 0, vx: 0, vy: 0, alpha: 1 });
    }
  } else {
    var matchedB = new Array(bb.length);
    for (var m = 0; m < bb.length; m++) matchedB[m] = false;
    var matchedA = new Array(ba.length);
    for (var n = 0; n < ba.length; n++) matchedA[n] = false;
    for (var p = 0; p < ba.length; p++) {
      var ap = ba[p];
      var ateam = ap[2] === 1 ? 1 : 0;
      var best = -1, bestD2 = 42 * 42;
      for (var q = 0; q < bb.length; q++) {
        if (matchedB[q]) continue;
        var bp = bb[q];
        if ((bp[2] === 1 ? 1 : 0) !== ateam) continue;
        var dx = num(bp[0], 0) - num(ap[0], 0), dy = num(bp[1], 0) - num(ap[1], 0);
        var d2 = dx * dx + dy * dy;
        if (d2 <= bestD2) { bestD2 = d2; best = q; }
      }
      if (best >= 0) {
        matchedA[p] = true; matchedB[best] = true;
        var ab = bb[best];
        var ax = num(ap[0], 0), ay = num(ap[1], 0);
        var bx = num(ab[0], 0), by = num(ab[1], 0);
        bullets.push({
          x: ax + (bx - ax) * alpha, y: ay + (by - ay) * alpha,
          team: ateam, vx: (bx - ax) * fps, vy: (by - ay) * fps, alpha: 1
        });
      } else if (alpha < 0.98) {
        bullets.push({ x: num(ap[0], 0), y: num(ap[1], 0), team: ateam, vx: 0, vy: 0, alpha: Math.max(0, 1 - alpha * 1.25) });
      }
    }
    for (var r = 0; r < bb.length; r++) {
      if (matchedB[r]) continue;
      if (alpha > 0.02) {
        var nb = bb[r];
        bullets.push({ x: num(nb[0], 0), y: num(nb[1], 0), team: nb[2] === 1 ? 1 : 0, vx: 0, vy: 0, alpha: Math.min(1, alpha * 1.3) });
      }
    }
  }
  // 道具
  var pa = A[2] || [], pb = B[2] || [];
  var mapA = {}, mapB = {};
  pa.forEach(function(x){ mapA[puKey(x[0], x[1], x[2])] = x; });
  pb.forEach(function(x){ mapB[puKey(x[0], x[1], x[2])] = x; });
  var powerups = [];
  function addPU(p, a2){
    if (a2 <= 0.02) return;
    var typeIdx = p[2] | 0;
    var key = puKey(p[0], p[1], typeIdx);
    var spawnTick = null;
    var list = prep.puSpawns.get(key);
    if (list && list.length) {
      for (var si = 0; si < list.length; si++) {
        if (list[si] <= f0 + 0.5) spawnTick = list[si];
      }
      if (spawnTick == null) spawnTick = list[0];
    }
    if (spawnTick == null) spawnTick = f0;
    var remaining = POWERUP_TTL - Math.max(0, (f - spawnTick) / fps);
    remaining = clamp(remaining, 0, POWERUP_TTL);
    powerups.push({ x: num(p[0], 0), y: num(p[1], 0), type: typeIdx, remaining: remaining, alpha: a2 });
  }
  pa.forEach(function(p){
    var key = puKey(p[0], p[1], p[2]);
    addPU(p, mapB[key] ? 1 : (1 - alpha));
  });
  pb.forEach(function(p){
    var key = puKey(p[0], p[1], p[2]);
    if (!mapA[key]) addPU(p, alpha);
  });
  // 地图
  var gc = replayGridAt(f0);
  var grid = gc ? gc.grid : null;
  var mapKey = 'r' + prep.epoch + ':' + (gc ? gc.applied : 0) + ':' + ARENA_W + 'x' + ARENA_H;
  // 特效：本帧前后窗口内的事件
  var fx = [];
  var startK = Math.max(0, f0 - Math.round(fps * FX_LOOKBACK / 60));
  for (var k = startK; k <= f0; k++) {
    var evs = prep.eventsByTick.get(k);
    if (evs) for (var e = 0; e < evs.length; e++) fx.push(evs[e]);
  }
  // 镜头自动跟随用：近 4 秒事件（比视觉特效窗口宽，避免 1 秒就切目标）
  var camEvents = [];
  var camK0 = Math.max(0, f0 - Math.round(fps * 4));
  for (var ck = camK0; ck <= f0; ck++) {
    var cevs = prep.eventsByTick.get(ck);
    if (cevs) for (var cei = 0; cei < cevs.length; cei++) camEvents.push(cevs[cei]);
  }
  var focusA = Array.isArray(A[3]) ? A[3] : [-1, -1];
  var vout = {
    mode: 'replay', kind: prep.kind || 'match', fps: fps, done: false, battle:A[4], heights:prep.heights,
    time: f / fps, timeLimit: prep.kind === 'big' ? num(prep.big && prep.big.time_limit, prep.duration) : (prep.streaming ? state.replay.time_limit : prep.duration), seed: prep.seed,
    tanks: tanks, bullets: bullets, powerups: powerups,
    grid: grid, terrain: prep.terrain, mapKey: mapKey, fx: fx, meta: meta,
    camEvents: camEvents,
    playerIdx: prep.playerIdx,
    focus: [num(focusA[0], -1), num(focusA[1], -1)]
  };
  if (prep.kind === 'big') {
    var respawnDur = num(prep.big && prep.big.respawn, 4) || 4;
    var kills = [0, 0], aliveN = [0, 0], killFeed = [];
    for (var bti = 0; bti < tanks.length; bti++) { var btk = tanks[bti]; if (btk.alive) aliveN[btk.team === 1 ? 1 : 0]++; }
    var kevs = prep.killEvents || [];
    for (var kei = 0; kei < kevs.length; kei++) {
      var kev = kevs[kei];
      if (kev.t > f0 + 0.001) continue;
      var kby = num(kev.by, -1), kt = -1;
      if (kby >= 0 && meta[kby]) kt = meta[kby].team === 1 ? 1 : 0;
      else if (num(kev.killer_team, -1) === 0 || num(kev.killer_team, -1) === 1) kt = num(kev.killer_team, 0);
      if (kt === 0 || kt === 1) kills[kt]++;
      if (kev.t >= f0 - fps * 9) killFeed.push(kev);
    }
    var dticks = prep.deathTicks || [];
    for (var dti = 0; dti < tanks.length; dti++) {
      var dtk2 = tanks[dti];
      if (dtk2.alive) { dtk2.respawnIn = 0; dtk2.deathTick = null; continue; }
      var arr = dticks[dti] || [], dtick = null;
      for (var dai = 0; dai < arr.length; dai++) if (arr[dai] <= f0 + 0.001) dtick = arr[dai];
      dtk2.deathTick = dtick;
      dtk2.respawnIn = dtick != null ? Math.max(0, respawnDur - (f0 - dtick) / fps) : 0;
    }
    vout.big = prep.big || null;
    vout.bigScore = { kills: kills, alive: aliveN };
    vout.killFeed = killFeed;
    vout.respawn = respawnDur;
  }
  return vout;
}
function updateReplayTimeUI(time){
  var prep = state.prep;
  if (!prep) return;
  var fps = num(prep.fps, 60) || 60;
  var cur = clamp(state.frame, 0, prep.maxFrame);
  var curSec = time != null ? time : cur / fps;
  if (els.timeLabel) {
    var txt = curSec.toFixed(1) + (prep.streaming ? 's · 推演中' : ' / ' + prep.duration.toFixed(1) + 's');
    if (els.timeLabel.textContent !== txt) els.timeLabel.textContent = txt;
  }
  if (els.seek) {
    var active = null;
    try { active = document.activeElement; } catch (e) { active = null; }
    if (active !== els.seek) {
      var v = String(Math.floor(cur + 0.0001));
      if (els.seek.value !== v) els.seek.value = v;
    }
  }
}
function indexEvents(events, eventsByTick, puSpawns){
  events.forEach(function(ev){
    if (!ev || typeof ev.t !== 'number') return;
    var arr = eventsByTick.get(ev.t);
    if (!arr) { arr = []; eventsByTick.set(ev.t, arr); }
    arr.push(ev);
    if (ev.type === 'powerup_spawn') {
      var ti = POWERUP_KEYS.indexOf(ev.ptype);
      if (ti >= 0) {
        var key = puKey(ev.x, ev.y, ti);
        var list = puSpawns.get(key);
        if (!list) { list = []; puSpawns.set(key, list); }
        list.push(ev.t);
      }
    }
  });
}
function loadReplay(rep){
  if (!rep || !Array.isArray(rep.frames) || !rep.frames.length) throw new Error('回放数据为空');
  // 程序化回放（自检/回放 API）若从车库首页直接载入，先离开首页，否则高级画面/镜头不会启动
  try { if (window.Forge && Forge.menu && Forge.enterGame) Forge.enterGame(); } catch (e) {}
  if (rep.mode === 'royale') return loadRoyaleReplay(rep);
  applyReplayArena(rep, null);
  resetCamera(false, defaultReplayCam(rep));
  state.spectate = 'all';
  var frames = rep.frames;
  var isBig = !!(rep.big || rep.mode === 'big' || (rep.result && rep.result.reason === 'big'));
  var fps = num(rep.fps, 60) || 60;
  var count = (frames[0] && frames[0][0]) ? frames[0][0].length : 0;
  var meta = normalizeMeta(rep.tanks, count);
  var events = Array.isArray(rep.events) ? rep.events.slice() : [];
  var rawChanges = Array.isArray(rep.grid_changes) ? rep.grid_changes.slice() : [];
  var changes = rawChanges.filter(function(c){
    return c && c.t != null && c.r >= 0 && c.r < ROWS && c.c >= 0 && c.c < COLS;
  }).sort(function(a, b){ return num(a.t, 0) - num(b.t, 0); });
  var grid0 = new Int8Array(COLS * ROWS);
  if (Array.isArray(rep.grid0)) {
    for (var r = 0; r < ROWS && r < rep.grid0.length; r++) {
      var row = rep.grid0[r];
      if (!row) continue;
      for (var c = 0; c < COLS && c < row.length; c++) grid0[r * COLS + c] = row[c] | 0;
    }
  }
  var terrain = null;
  if (Array.isArray(rep.terrain) && rep.terrain.length === COLS * ROWS) {
    terrain = new Int8Array(COLS * ROWS);
    for (var tri = 0; tri < terrain.length; tri++) terrain[tri] = rep.terrain[tri] | 0;
  }
  var eventsByTick = new Map();
  var puSpawns = new Map();
  indexEvents(events, eventsByTick, puSpawns);
  // 若事件里没有 powerup_spawn（旧数据），扫描帧补充
  if (!puSpawns.size) {
    var active = {};
    for (var t = 0; t < frames.length; t++) {
      var fr = frames[t];
      var ps = (fr && fr[2]) || [];
      var seenNow = {};
      ps.forEach(function(p){
        var key = puKey(p[0], p[1], p[2]);
        seenNow[key] = true;
        if (!active[key]) {
          active[key] = t;
          var list = puSpawns.get(key);
          if (!list) { list = []; puSpawns.set(key, list); }
          list.push(t);
        }
      });
      Object.keys(active).forEach(function(key){ if (!seenNow[key]) delete active[key]; });
    }
  }
  state.mapEpoch = (state.mapEpoch || 0) + 1;
  var deathTicks = [], killEvents = [];
  if (isBig) {
    deathTicks = meta.map(function(){ return []; });
    events.forEach(function(ev){
      if (!ev || ev.type !== 'death') return;
      var wi = num(ev.who, -1);
      if (wi >= 0 && wi < deathTicks.length) deathTicks[wi].push(num(ev.t, 0));
      if (num(ev.by, -1) >= 0) killEvents.push(ev);
    });
    killEvents.sort(function(a, b){ return num(a.t, 0) - num(b.t, 0); });
    deathTicks.forEach(function(a){ a.sort(function(x, y){ return x - y; }); });
  }
  var prep = { heights:rep.heights,
    epoch: state.mapEpoch,
    arena: { cols: COLS, rows: ROWS, tile: TILE },
    kind: isBig ? 'big' : 'match', fps: fps, big: rep.big || null, killEvents: killEvents, deathTicks: deathTicks,
    frames: frames, meta: meta, events: events,
    eventsByTick: eventsByTick, changes: changes, grid0: grid0,
    terrain: terrain,
    puSpawns: puSpawns,
    duration: frames.length / fps,
    maxFrame: frames.length - 1,
    result: rep.result || null,
    stats: Array.isArray(rep.stats) ? rep.stats : [],
    seed: rep.seed != null ? rep.seed : null,
    gridCache: null,
    playerIdx: -1
  };
  for (var mi = 0; mi < meta.length; mi++) if (meta[mi].is_player) { prep.playerIdx = mi; break; }
  state.replay = rep;
  state.prep = prep;
  state.mode = 'replay';
  state.resultKind = isBig ? 'big' : 'match';
  state.frame = 0;
  state.playing = true;
  state.speed = 1;
  state.overlayVisible = false;
  state.resultShown = false;
  state.busy = null;
  state.loading = false;
  audio.replayCursor = -1;
  playEventSound('start');
  setSpeedUI();
  if (els.seek) { els.seek.max = String(prep.maxFrame); els.seek.value = '0'; }
  if (els.overlay) { els.overlay.classList.remove('show'); els.overlay.innerHTML = ''; }
  lastTick = 0;
  var view = buildReplayView(0);
  if (view) {
    drawScene(view);
    if (isBig) updateBigHud(view);
    else updateHud(view.tanks, 0, view.timeLimit, view.seed, view.battle);
    updateReplayTimeUI(0);
  }
  syncStatusUI();
}
var replayRequest = null;
function cancelReplayStream(){
  if (replayRequest) replayRequest.abort();
  replayRequest = null;
  if (state.prep) state.prep.streaming = false;
}
function receiveBatch(batch){
  if (batch.error) throw new Error(batch.error);
  if (batch.offset === 0) {
    // 流式首批不带 steel（完整回放才有）；用本次请求参数补齐，保证回放元信息完整
    var reqMeta = (replayRequest && replayRequest.reqMeta) || null;
    if (reqMeta) {
      if (batch.steel == null && reqMeta.steel != null) batch.steel = reqMeta.steel;
      if (batch.seed == null && reqMeta.seed != null) batch.seed = reqMeta.seed;
      if (batch.tactical == null && reqMeta.tactical != null) batch.tactical = reqMeta.tactical;
      if (batch.size == null && reqMeta.size != null) batch.size = reqMeta.size;
      if (batch.time_limit == null && reqMeta.time_limit != null) batch.time_limit = reqMeta.time_limit;
    }
    loadReplay(batch);
    state.prep.streaming = true;
    setLoading(false);
    return;
  }
  var p = state.prep;
  if (!p || !p.streaming) throw new Error('回放流缺少首帧');
  if (batch.done) {
    if (batch.result.ticks !== p.frames.length) throw new Error('回放帧数不完整');
    p.streaming = false;
    p.result = batch.result;
    p.stats = batch.stats;
    if (batch.tier_war_settlement) {
      p.tierWarSettlement = batch.tier_war_settlement;
      refreshBots(false);
      loadConfig();
    }
    Object.assign(state.replay, batch);
    return;
  }
  if (batch.offset !== p.frames.length) throw new Error('回放帧不连续');
  p.frames.push(...batch.frames);
  p.changes.push(...batch.grid_changes);
  state.replay.grid_changes.push(...batch.grid_changes);
  state.replay.events.push(...batch.events);
  p.events.push(...batch.events);
  indexEvents(batch.events, p.eventsByTick, p.puSpawns);
  p.maxFrame = p.frames.length - 1;
  p.duration = p.frames.length / 60;
  els.seek.max = String(p.maxFrame);
}
async function startReplayMatch(lineup){
  cancelReplayStream();
  var request = replayRequest = new AbortController();
  state.busy = 'match';
  setLoading(true, '准备战场…', '正在载入首批画面');
  syncStatusUI();
  try {
    var reqSize = (lineup.size && sizeMeta(lineup.size)) ? lineup.size : state.mapSize;
    var reqTac = (lineup.tactical != null) ? !!lineup.tactical : state.tactical;
    var reqSteel = (lineup.steel != null && lineup.steel !== '') ? Math.round(clamp(num(lineup.steel, state.steel), 0, 100)) : state.steel;
    var reqBody = { a: lineup.a, b: lineup.b, size: reqSize, tactical: reqTac, stream: true, steel: reqSteel };
    if (state.tierWarTier && lineup.a.length === 5 && lineup.b.length === 5 && lineup.a.indexOf(PLAYER_ID) < 0 && lineup.b.indexOf(PLAYER_ID) < 0) reqBody.tier_war = state.tierWarTier;
    if (lineup.timeLimit==null && reqTac) reqBody.armor=armorOpts();
    if (lineup.seed != null && isFinite(Number(lineup.seed))) reqBody.seed = Math.floor(Number(lineup.seed));
    if (lineup.timeLimit != null && isFinite(Number(lineup.timeLimit))) reqBody.time_limit = Number(lineup.timeLimit);
    request.reqMeta = reqBody;
    var res = await fetch('/api/match', {
      method:'POST', signal:request.signal, headers:{'Content-Type':'application/json'},
      body:JSON.stringify(reqBody)
    });
    if (!res.headers.get('content-type')?.includes('ndjson')) {
      var full = await res.json();
      if (!res.ok || full.error) throw new Error(full.error || '推演失败');
      if (full.steel == null && reqBody.steel != null) full.steel = reqBody.steel;
      if (request === replayRequest) loadReplay(full);
      return;
    }
    var reader = res.body.getReader(), decoder = new TextDecoder(), pending = '';
    while (true) {
      var part = await reader.read();
      if (request !== replayRequest) return;
      if (part.done) break;
      var lines = (pending + decoder.decode(part.value, {stream:true})).split('\n');
      pending = lines.pop();
      for (var line of lines) if (line) receiveBatch(JSON.parse(line));
    }
    if (pending || !state.prep || state.prep.streaming) throw new Error('回放传输中断');
  } catch (err) {
    if (request !== replayRequest) return;
    if (state.prep) state.prep.streaming = false;
    toast('对局失败：' + err.message, true);
    restoreAfterFailure();
  } finally {
    if (request === replayRequest) {
      replayRequest = null;
      state.busy = null;
      setLoading(false);
      syncStatusUI();
    }
  }
}
function restoreAfterFailure(){
  state.busy = null;
  setLoading(false);
  if (state.mode === 'replay' && state.replay && state.prep) {
    state.playing = false;
    applyReplayArena(null, state.prep);
  } else {
    state.mode = 'idle';
    state.playing = false;
    resetArena();
  }
  lastTick = 0;
  syncStatusUI();
  renderOnce();
}
function togglePlay(){
  if (state.mode !== 'replay' || !state.replay || !state.prep) return;
  var maxF = state.prep.maxFrame;
  if (!state.playing && !state.prep.streaming && state.frame >= maxF - 0.001) {
    state.frame = 0;
    audio.replayCursor = -1;
    playEventSound('start');
    hideOverlay();
  }
  state.playing = !state.playing;
  lastTick = 0;
  syncStatusUI();
}
function restartReplay(){
  if (state.mode !== 'replay' || !state.replay || !state.prep) return;
  hideOverlay();
  resetCamera(false, defaultReplayCam(state.replay));
  state.spectate = 'all';
  state.frame = 0;
  audio.replayCursor = -1;
  playEventSound('start');
  state.playing = true;
  lastTick = 0;
  syncStatusUI();
  renderOnce();
}
function setSpeedUI(){
  var map = [[0.5, els.sp05], [1, els.sp1], [2, els.sp2], [4, els.sp4]];
  for (var i = 0; i < map.length; i++) {
    if (map[i][1]) map[i][1].classList.toggle('on', Math.abs(state.speed - map[i][0]) < 1e-6);
  }
}
function setSpeed(sp){
  var v = Number(sp);
  if (v !== 0.5 && v !== 1 && v !== 2 && v !== 4) v = 1;
  state.speed = v;
  setSpeedUI();
}
function onSeekInput(){
  if (state.mode !== 'replay' || !state.prep || !els.seek) return;
  var v = parseFloat(els.seek.value);
  state.frame = clamp(isFinite(v) ? v : 0, 0, state.prep.maxFrame);
  audio.replayCursor = Math.min(state.prep.maxFrame, Math.floor(state.frame + 1e-6));
  state.playing = false;
  lastTick = 0;
  hideOverlay();
  resetCamera(true);
  syncStatusUI();
  renderOnce();
}
function onReplayEnd(){
  var prep = state.prep;
  if (!prep) return;
  syncStatusUI();
  if (state.overlayVisible) return;
  if (!prep.result) { toast('回放播放结束'); return; }
  if (prep.kind === 'big') { showBigResult(); return; }
  if (prep.kind === 'royale') { showRoyaleResult(); return; }
  showResult({
    result: prep.result,
    stats: prep.stats,
    tanks: prep.meta,
    seed: prep.seed,
    endedEarly: false,
    mode: 'replay',
    battle: (state.lastDraw && state.lastDraw.battle) || null,
    tierWarSettlement: prep.tierWarSettlement || (state.replay && state.replay.tier_war_settlement) || null
  });
}

/* ======================================================================
 * 8. 实时（玩家）
 * ==================================================================== */
function stopLiveTimers(live){
  if (!live) return;
  if (live.pollTimer) { clearInterval(live.pollTimer); live.pollTimer = 0; }
  if (live.inputTimer) { clearInterval(live.inputTimer); live.inputTimer = 0; }
  if (live.bootTimer) { clearTimeout(live.bootTimer); live.bootTimer = 0; }
  if (live.stopWait) { clearTimeout(live.stopWait); live.stopWait = 0; }
}
function clearLive(){
  var live = state.live;
  if (!live) {
    if (state.mode === 'live') { state.mode = 'idle'; resetArena(); }
    return;
  }
  stopLiveTimers(live);
  if (live.id && !live.done) postJSON('/api/live/stop', { id: live.id }, 5000).catch(function(){});
  if (state.live === live) state.live = null;
  if (state.mode === 'live') { state.mode = 'idle'; resetArena(); }
}
function disposeLive(){
  var live = state.live;
  if (!live) return;
  stopLiveTimers(live);
  if (live.id && !live.done) postJSON('/api/live/stop', { id: live.id }, 5000).catch(function(){});
  if (state.live === live) state.live = null;
  if (live.training) {
    if (els.trainHud) els.trainHud.hidden = true;
    if (els.battleHud) els.battleHud.hidden = true;
    if (els.overlay) { els.overlay.classList.remove('show'); els.overlay.innerHTML = ''; }
    state.overlayVisible = false;
    state.resultShown = false;
  }
  if (state.mode === 'live') {
    if (state.replay && state.prep) { state.mode = 'replay'; state.playing = false; applyReplayArena(null, state.prep); }
    else { state.mode = 'idle'; resetArena(); }
  }
  if (state.mode === 'idle') { try { updateIdlePreviewHud(); } catch (e) {} }
  state.busy = null;
  setLoading(false);
  lastTick = 0;
  syncStatusUI();
}
function resetInputState(){
  input.keys.up = input.keys.down = input.keys.left = input.keys.right = input.keys.fire = false;
  input.mouse.down = false;
  input.mouse.inside = false;
  input.mouse.seen = false;
}
function clearInput(){
  input.keys.up = input.keys.down = input.keys.left = input.keys.right = input.keys.fire = false;
  input.mouse.down = false;
  input.mouse.inside = false;
}
async function startLive(lineup, rankedOpts){
  cancelReplayStream();
  var isRankedStart = !!(rankedOpts && rankedOpts.ranked);
  state.busy = 'live';
  var rkLobbySize = (rankedOpts && rankedOpts.lobby && rankedOpts.lobby.size) || '';
  var rkMapSub = rkLobbySize && sizeMeta(rkLobbySize) ? (' · 本局地图：' + mapSizeLabel(rkLobbySize) + '（按段位自动）') : '';
  setLoading(true, isRankedStart ? '排位匹配中…' : '启动实时对局…', isRankedStart ? ('正在按段位与隐藏分匹配 5v5 对手' + rkMapSub) : '正在生成迷宫并连接战场');
  syncStatusUI();
  try {
    var res, meta, pname = playerName(), rankedInfo = null, lobby = null;
    if (isRankedStart) {
      var rb = { name: rankedOpts.name || pname, chassis:$('rankBodyChoice').value||'游骑' };
      if (rankedOpts.seed != null) rb.seed = rankedOpts.seed;
      if (rankedOpts.timeLimit != null) rb.time_limit = rankedOpts.timeLimit;
      res = await postJSON('/api/ranked/start', rb, 30000);
      if (!res || res.ok === false || !res.id) throw new Error((res && res.error) || '排位启动失败');
      lobby = res.lobby || rankedOpts.lobby || {};
      if (!lobby.size && res.size) lobby.size = res.size;
      pname = res.name || rb.name || pname;
      meta = metaFromRankedLobby(lobby);
      rankedInfo = {
        placement: !!lobby.placement, tier: lobby.tier || '', player_tier: lobby.player_tier || '',
        game: lobby.game != null ? lobby.game : null, total: lobby.total != null ? lobby.total : 5,
        comp: lobby.comp || {}, offset: num(lobby.offset, 0), streak_tag: lobby.streak_tag || '',
        seed: lobby.seed != null ? lobby.seed : res.seed, time_limit: lobby.time_limit,
        a: Array.isArray(lobby.a) ? lobby.a : [], b: Array.isArray(lobby.b) ? lobby.b : []
      };
    } else {
      var liveBody = { armor:state.tactical?armorOpts():null, a: lineup.a, b: lineup.b, size: state.mapSize, tactical: state.tactical, steel: state.steel };
      if (pname) liveBody.player_name = pname;
      res = await postJSON('/api/live/start', liveBody, 20000);
      if (!res || res.ok === false || !res.id) throw new Error((res && res.error) || '实时对局启动失败');
      meta = metaFromLineup(lineup);
    }
    var initialTL = rankedInfo ? num(lobby && lobby.time_limit, 90) : 90;
    var live = {
      id: res.id,
      seed: res.seed != null ? res.seed : null,
      lineup: lineup,
      meta: meta,
      playerName: pname,
      ranked: rankedInfo,
      snapshots: [],
      effects: [],
      puSeen: {},
      grid: null,
      gridRev: -1,
      done: false,
      stopRequested: false,
      polling: false,
      errors: 0,
      timeLimit: initialTL,
      playerIdx: -1,
      lastView: null,
      pollTimer: 0,
      inputTimer: 0,
      bootTimer: 0,
      stopWait: 0,
      mapEpoch: 0
    };
    for (var i = 0; i < meta.length; i++) if (meta[i].is_player) { live.playerIdx = i; break; }
    state.mapEpoch = (state.mapEpoch || 0) + 1;
    live.mapEpoch = state.mapEpoch;
    state.live = live;
    state.mode = 'live';
    state.spectate = 'all';
    state.busy = null;
    state.playing = false;
    state.overlayVisible = false;
    state.resultShown = false;
    state.loading = true; // 等第一帧快照
    resetArena(); // 首帧快照到达后再按 snap.cols/rows/tile 切换场地
      resetCamera(false, defaultCamMode());
      resetInputState();
    if (els.overlay) { els.overlay.classList.remove('show'); els.overlay.innerHTML = ''; }
    updateHud(previewTanksFromMeta(meta), 0, initialTL, live.seed);
    syncStatusUI();
    // 聚焦画布，避免空格误触按钮
    try {
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
      if (els.cv && els.cv.focus) { try { els.cv.focus({ preventScroll: true }); } catch (e1) { try { els.cv.focus(); } catch (e2) {} } }
    } catch (e3) {}
    live.bootTimer = setTimeout(function(){
      if (state.live === live && !live.snapshots.length && !live.done) {
        setLoading(false);
        toast(isRankedStart ? '排位启动超时，请重试' : '实时对局启动超时，请重试', true);
        disposeLive();
      }
    }, 6000);
    live.pollTimer = setInterval(function(){ pollLiveState(live); }, LIVE_POLL_MS);
    live.inputTimer = setInterval(function(){ sendLiveInput(live); }, LIVE_INPUT_MS);
    pollLiveState(live);
    sendLiveInput(live);
  } catch (err) {
    var msg = (err && err.message) ? err.message : String(err);
    state.busy = null;
    setLoading(false);
    toast((isRankedStart ? '排位启动失败：' : '实时对局启动失败：') + msg, true);
    restoreAfterFailure();
  }
}
async function startTraining(cfg, silent){
  if(state.busy && state.busy!=='live'){ toast('当前有对局正在处理，稍候再试',true); return; }
  if(rankedLockInfo && rankedLockInfo()){ toast('排位对局进行中，请先结束本局',true); return; }
  cfg=Object.assign({hull:'游骑',dummies:3,hp:3000,powerups:false},cfg||{});
  var names=Object.keys(catalog.types||{});
  if(!names.length){ toast('车型尚未载入，请稍候再试',true); return; }
  if(!catalog.types[cfg.hull]) cfg.hull=names[0];
  cfg.dummies=[1,2,3,5].indexOf(cfg.dummies|0)>=0?cfg.dummies|0:3;
  cfg.hp=[100,1000,3000,9999].indexOf(cfg.hp|0)>=0?cfg.hp|0:3000;
  cfg.powerups=!!cfg.powerups;
  if(state.live) disposeLive();
  cancelReplayStream();
  closeTrainDlg();
  state.busy='live';
  setLoading(true,'布置靶场…','木桩不还手 · 不计战绩 · 无时间限制');
  syncStatusUI();
  try{
    var res=await postJSON('/api/training/start',{chassis:cfg.hull,dummies:cfg.dummies,hp:cfg.hp,powerups:!!cfg.powerups},20000);
    if(!res || res.ok===false || !res.id) throw new Error((res&&res.error)||'训练启动失败');
    saveTrainPref(cfg);
    var meta=Array.isArray(res.meta)?res.meta.map(function(m){ return Object.assign({},m); }):[];
    if(!meta.length){
      meta=[{id:'player',name:'玩家',tag:'玩家',color:PLAYER_COLOR,is_player:true,team:0,slot:0,kit:cfg.hull,dummy:false}];
      for(var k=0;k<cfg.dummies;k++) meta.push({id:'dummy',name:'木桩 '+(k+1),tag:'训练靶',color:'#c9a37a',is_player:false,team:1,slot:k,kit:'铁卫',dummy:true});
    }
    var myName=playerName()||'玩家';
    meta.forEach(function(m){ if(m.is_player) m.name=myName; m.dummy=!!m.dummy; m.is_player=!!m.is_player; m.team=m.team===1?1:0; m.slot=num(m.slot,0); m.color=m.color||(m.dummy?'#c9a37a':PLAYER_COLOR); });
    var live={id:res.id,seed:res.seed!=null?res.seed:null,lineup:null,meta:meta,playerName:'',ranked:null,
      snapshots:[],effects:[],puSeen:{},grid:null,gridRev:-1,done:false,stopRequested:false,polling:false,errors:0,
      timeLimit:num(res.time_limit,3600),playerIdx:0,lastView:null,pollTimer:0,inputTimer:0,bootTimer:0,stopWait:0,
      mapEpoch:0,training:cfg,train:null,trainBase:{damage:0,hits:0,shots:0,kills:0,elapsed:0},_trainSig:''};
    state.mapEpoch=(state.mapEpoch||0)+1; live.mapEpoch=state.mapEpoch;
    state.live=live; state.mode='live'; state.busy=null; state.playing=false; state.overlayVisible=false; state.resultShown=false; state.loading=true;
    state.spectate = 'all';
    resetArena(); resetCamera(false, 'follow'); resetInputState();
    if(els.overlay){ els.overlay.classList.remove('show'); els.overlay.innerHTML=''; }
    updateHud(previewTanksFromMeta(meta),0,0,live.seed);
    updateTrainHud(null);
    syncStatusUI();
    try{ if(document.activeElement&&document.activeElement.blur) document.activeElement.blur(); if(els.cv&&els.cv.focus) els.cv.focus({preventScroll:true}); }catch(e){}
    live.bootTimer=setTimeout(function(){ if(state.live===live && !live.snapshots.length && !live.done){ setLoading(false); toast('训练启动超时，请重试',true); disposeLive(); } },7000);
    live.pollTimer=setInterval(function(){ pollLiveState(live); },LIVE_POLL_MS);
    live.inputTimer=setInterval(function(){ sendLiveInput(live); },LIVE_INPUT_MS);
    pollLiveState(live);
    sendLiveInput(live);
    if(!silent) toast('进入木桩训练：'+cfg.hull+' · '+cfg.dummies+' 个木桩（'+cfg.hp+' HP）');
  }catch(err){
    state.busy=null; setLoading(false);
    toast('训练启动失败：'+((err&&err.message)||err),true);
    restoreAfterFailure();
  }
}
async function pollLiveState(live){
  if (!live || state.live !== live || live.done || live.polling) return;
  live.polling = true;
  try {
    var q = '/api/live/state?id=' + encodeURIComponent(live.id) + '&since_seq=' + (live.evSeq || 0);
    if (live.grid && live.gridRev >= 0) q += '&grid_rev=' + live.gridRev;
    var res = await getJSON(q, 6000);
    if (state.live !== live) return;
    if (!res || res.ok === false) {
      var e = new Error((res && res.error) || '实时对局状态读取失败');
      e.fatal = true;
      throw e;
    }
    live.errors = 0;
    handleLiveState(live, res);
  } catch (err) {
    if (state.live !== live) return;
    if (err && err.fatal) {
      toast('实时对局中断：' + (err.message || '连接失效'), true);
      disposeLive();
      return;
    }
    live.errors = (live.errors || 0) + 1;
    if (live.errors === 1 || live.errors % 5 === 0) toast('实时连接波动，正在重试…（' + live.errors + '）', false);
    if (live.errors >= 12) {
      toast('实时连接失败，已退出实时对局', true);
      disposeLive();
    }
  } finally {
    live.polling = false;
  }
}
function handleLiveState(live, res){
  if (state.live !== live) return;
  if (res.time_limit) live.timeLimit = num(res.time_limit, live.timeLimit) || live.timeLimit;
  if (res.ev_seq != null) live.evSeq = Math.max(live.evSeq || 0, num(res.ev_seq, 0));
  if (res.snap) {
    if (res.snap.cols && res.snap.rows) setArena(num(res.snap.cols, 30), num(res.snap.rows, 20), num(res.snap.tile, 32));
    else if (res.size) { var sm = sizeMeta(res.size); if (sm) setArena(sm.cols, sm.rows, 32); }
    ingestLiveSnapshot(live, res.snap, Array.isArray(res.events) ? res.events : null);
    if (state.loading) setLoading(false);
    if (live.bootTimer) { clearTimeout(live.bootTimer); live.bootTimer = 0; }
  }
  if (res.done) finishLive(live, res);
}
function ingestLiveSnapshot(live, snap, authEvents){
  var prev = live.snapshots.length ? live.snapshots[live.snapshots.length - 1] : null;
  if (!live.snapshots.length) {
    if (window.TankJuice) window.TankJuice.reset();
    playEventSound('start');
  }
  var nowSec = performance.now() / 1000;
  var t = Number.isFinite(snap.tick) ? snap.tick/60 : num(snap.time,0);
  var dt = prev ? (t - prev.t) : 0;
  var hasPrev = !!(prev && dt > 0.0005);
  var n = live.meta.length;
  var focusIn = Array.isArray(snap.focus) ? [num(snap.focus[0], -1), num(snap.focus[1], -1)] : [-1, -1];
  var rawT = Array.isArray(snap.t) ? snap.t : [];
  var aliveRaw = Array.isArray(snap.alive) ? snap.alive : null;
  var tanks = [];
  var i;
  for (i = 0; i < n; i++) {
    var a = rawT[i] || [0, 0, 0, 0, 0, 0];
    var hp = num(a[4], 0);
    var aliveFlag = aliveRaw ? aliveRaw[i] !== false : true;
    var alive = aliveFlag && hp > 0.01;
    tanks.push({
      x: num(a[0], 0), y: num(a[1], 0),
      angle: num(a[2], 0), turret: num(a[3], 0),
      hp: alive ? hp : 0, shield: Math.max(0, num(a[5], 0)), alive: alive
    });
  }
  // 地图（增量缓存：未变更时复用上一帧 Int8Array，省去约 85% 传输开销）
  var grid = null;
  if (Array.isArray(snap.g) && snap.g.length === COLS * ROWS) {
    grid = new Int8Array(COLS * ROWS);
    for (i = 0; i < grid.length; i++) grid[i] = snap.g[i] | 0;
  } else if (prev && prev.grid) grid = prev.grid;
  var terrain = null;
  if (Array.isArray(snap.terrain) && snap.terrain.length === COLS * ROWS) {
    terrain = new Int8Array(COLS * ROWS);
    for (i = 0; i < terrain.length; i++) terrain[i] = snap.terrain[i] | 0;
  } else if (prev && prev.terrain) terrain = prev.terrain;
  var heights = snap.heights != null ? snap.heights : (prev ? prev.heights : null);
  var rev = snap.rev != null ? (snap.rev | 0) : (prev ? prev.rev : 0);

  // 子弹（优先使用服务端权威速度 [x,y,team,vx,vy]，零猜速度伪影）
  var rawB = Array.isArray(snap.b) ? snap.b : [];
  var curB = [];
  for (i = 0; i < rawB.length; i++) {
    var rb = rawB[i] || [];
    curB.push({
      x: num(rb[0], 0), y: num(rb[1], 0), team: rb[2] === 1 ? 1 : 0,
      hasVel: rb.length >= 5, vx: rb.length >= 5 ? num(rb[3], 0) : 0, vy: rb.length >= 5 ? num(rb[4], 0) : 0
    });
  }
  var bullets = [];
  if (hasPrev) {
    var used = new Array(prev.bullets.length);
    var maxDist = Math.min(170, 36 + 500 * dt * 1.6);
    for (var ci = 0; ci < curB.length; ci++) {
      var cb = curB[ci];
      var best = -1, bestD2 = maxDist * maxDist;
      for (var pj = 0; pj < prev.bullets.length; pj++) {
        if (used[pj]) continue;
        var pb = prev.bullets[pj];
        if (pb.team !== cb.team) continue;
        var dx = cb.x - pb.x, dy = cb.y - pb.y;
        var d2 = dx * dx + dy * dy;
        if (d2 <= bestD2) { bestD2 = d2; best = pj; }
      }
      if (best >= 0) {
        used[best] = true;
        var mp = prev.bullets[best];
        bullets.push({
          x: cb.x, y: cb.y, team: cb.team,
          vx: cb.hasVel ? cb.vx : (cb.x - mp.x) / dt,
          vy: cb.hasVel ? cb.vy : (cb.y - mp.y) / dt,
          hasPrev: true, prevIdx: best
        });
      } else {
        bullets.push({ x: cb.x, y: cb.y, team: cb.team, vx: cb.vx, vy: cb.vy, hasPrev: cb.hasVel, prevIdx: -1 });
      }
    }
  } else {
    for (i = 0; i < curB.length; i++) {
      bullets.push({ x: curB[i].x, y: curB[i].y, team: curB[i].team, vx: curB[i].vx, vy: curB[i].vy, hasPrev: curB[i].hasVel, prevIdx: -1 });
    }
  }

  // 道具跟踪（供剩余时间环显示）
  var rawP = Array.isArray(snap.p) ? snap.p : [];
  var curP = [], curPKeys = {};
  for (i = 0; i < rawP.length; i++) {
    var rp = rawP[i] || [];
    var prec = { x: num(rp[0], 0), y: num(rp[1], 0), type: rp[2] | 0 };
    curP.push(prec);
    var pkey = puKey(prec.x, prec.y, prec.type);
    curPKeys[pkey] = true;
    if (!live.puSeen[pkey]) live.puSeen[pkey] = { x: prec.x, y: prec.y, type: prec.type, spawnT: t };
  }
  Object.keys(live.puSeen).forEach(function(k){ if (!curPKeys[k]) delete live.puSeen[k]; });

  // 权威事件消费（服务端递增 seq 缓冲，零漏事件、零双响、精准炮口角度/后坐/暴击/音效）
  var incoming = authEvents !== null ? authEvents : (Array.isArray(snap.ev) ? snap.ev : []);
  var jCtx = { playerIdx: live.playerIdx, tanks: tanks };
  for (i = 0; i < incoming.length; i++) {
    var ev = incoming[i];
    if (!ev || !ev.type) continue;
    var fxRec = Object.assign({}, ev, { at: ev.at != null ? num(ev.at, t) : t });
    if (ev.type === 'hit') {
      fxRec.color = (ev.shielded > 0.5 || ev.inv) ? '#7fd8ff' : (ev.crit ? '#ff6b5c' : '#ffd166');
    } else if (ev.type === 'death') {
      var mm = live.meta[ev.who] || {};
      fxRec.color = mm.dummy ? '#e8c170' : (mm.color || '#ff8f3a');
      fxRec.dummy = !!mm.dummy;
    }
    live.effects.push(fxRec);
    playEventSound(ev.type, Object.assign({}, ev, { isPlayer: live.playerIdx >= 0 && (ev.who === live.playerIdx || ev.by === live.playerIdx) }));
    if (window.TankJuice) window.TankJuice.onEvent(ev, jCtx);
  }
  live.effects = live.effects.filter(function(e){ return e.at > t - 1.45; });
  if (live.effects.length > 140) live.effects.splice(0, live.effects.length - 140);

  // 速度（用于平滑外推）
  var tankVel = [];
  for (i = 0; i < n; i++) {
    if (hasPrev && prev.tanks[i] && prev.tanks[i].x >= 0 && tanks[i].x >= 0) {
      var pv = prev.tanks[i], cv = tanks[i];
      tankVel.push({
        vx: (cv.x - pv.x) / dt, vy: (cv.y - pv.y) / dt,
        dAng: shortestAngle(pv.angle, cv.angle) / dt,
        dTur: shortestAngle(pv.turret, cv.turret) / dt
      });
    } else tankVel.push(null);
  }
  var rec = {
    battle: snap.battle, heights: heights,
    t: t, tick: snap.tick != null ? snap.tick : Math.round(t * 60),
    timeLeft: snap.time_left,
    tanks: tanks, bullets: bullets, powerups: curP,
    grid: grid, terrain: terrain, rev: rev, gotAt: nowSec, tankVel: tankVel, focus: focusIn,
    train: snap.train || null
  };
  if (snap.train) live.train = snap.train;
  live.snapshots.push(rec);
  while (live.snapshots.length > 8) live.snapshots.shift();
  live.grid = grid;
  live.gridRev = rev;
}
function buildLiveView(renderT){
  var live = state.live;
  if (!live || !live.snapshots.length) return null;
  var snaps = live.snapshots;
  var last = snaps[snaps.length - 1];
  var done = !!live.done;
  var a, b, alpha = 1, ex = 0;
  if (done) {
    a = b = last;
  } else if (snaps.length === 1 || renderT >= last.t) {
    a = snaps.length > 1 ? snaps[snaps.length - 2] : last;
    b = last;
    ex = Math.max(0, Math.min(0.16, renderT - last.t));
  } else if (renderT <= snaps[0].t) {
    a = b = snaps[0];
  } else {
    var seg = 0;
    for (var k = 0; k < snaps.length - 1; k++) {
      if (snaps[k].t <= renderT && renderT <= snaps[k + 1].t) { seg = k; break; }
      if (snaps[k + 1].t < renderT) seg = k + 1;
    }
    a = snaps[seg];
    b = snaps[Math.min(snaps.length - 1, seg + 1)];
    var span = b.t - a.t;
    alpha = span > 1e-6 ? clamp((renderT - a.t) / span, 0, 1) : 1;
  }
  var n = live.meta.length;
  var tanks = new Array(n);
  for (var i = 0; i < n; i++) {
    var ta = a.tanks[i] || { x: 0, y: 0, angle: 0, turret: 0, hp: 0, shield: 0, alive: false };
    var tb = b.tanks[i] || ta;
    if(ta.x<0 || tb.x<0) ta=tb=last.tanks[i];
    var x, y, angle, turret, hp, shield;
    if (ex > 0) {
      var v = b.tankVel ? b.tankVel[i] : null;
      x = tb.x + (v ? v.vx * ex : 0);
      y = tb.y + (v ? v.vy * ex : 0);
      angle = tb.angle + (v ? clamp(v.dAng || 0, -720, 720) * ex : 0);
      turret = tb.turret + (v ? clamp(v.dTur || 0, -340, 340) * ex : 0);
      hp = tb.hp; shield = tb.shield;
    } else if (a === b) {
      x = tb.x; y = tb.y; angle = tb.angle; turret = tb.turret; hp = tb.hp; shield = tb.shield;
    } else {
      x = ta.x + (tb.x - ta.x) * alpha;
      y = ta.y + (tb.y - ta.y) * alpha;
      angle = lerpAngle(ta.angle, tb.angle, alpha);
      turret = lerpAngle(ta.turret, tb.turret, alpha);
      hp = ta.hp + (tb.hp - ta.hp) * alpha;
      shield = ta.shield + (tb.shield - ta.shield) * alpha;
    }
    if (!isFinite(x)) x = tb.x;
    if (!isFinite(y)) y = tb.y;
    tanks[i] = Object.assign({}, live.meta[i], {
      x: clamp(x, 8, ARENA_W - 8), y: clamp(y, 8, ARENA_H - 8),
      angle: normAngle(isFinite(angle) ? angle : 0),
      turret: normAngle(isFinite(turret) ? turret : 0),
      hp: Math.max(0, hp), max_hp: last.battle?.units[i]?.cap||TANK_HP, shield: Math.max(0, shield),
      alive: hp > 0.05
    });
  }
  // 子弹
  var bullets = [];
  var bb, j;
  if (ex > 0) {
    for (j = 0; j < b.bullets.length; j++) {
      bb = b.bullets[j];
      var bvx = bb.hasPrev ? bb.vx : 0, bvy = bb.hasPrev ? bb.vy : 0;
      bullets.push({ x: bb.x + bvx * ex, y: bb.y + bvy * ex, team: bb.team, vx: bvx, vy: bvy, alpha: 1 });
    }
  } else if (a === b) {
    for (j = 0; j < b.bullets.length; j++) {
      bb = b.bullets[j];
      bullets.push({ x: bb.x, y: bb.y, team: bb.team, vx: bb.vx || 0, vy: bb.vy || 0, alpha: 1 });
    }
  } else {
    var matchedA = {};
    for (j = 0; j < b.bullets.length; j++) {
      bb = b.bullets[j];
      if (bb.hasPrev && a.bullets[bb.prevIdx]) {
        var pa2 = a.bullets[bb.prevIdx];
        matchedA[bb.prevIdx] = true;
        bullets.push({
          x: pa2.x + (bb.x - pa2.x) * alpha, y: pa2.y + (bb.y - pa2.y) * alpha,
          team: bb.team, vx: bb.vx || 0, vy: bb.vy || 0, alpha: 1
        });
      } else if (alpha > 0.02) {
        bullets.push({ x: bb.x, y: bb.y, team: bb.team, vx: 0, vy: 0, alpha: Math.min(1, alpha * 1.4) });
      }
    }
    for (j = 0; j < a.bullets.length; j++) {
      if (!matchedA[j] && alpha < 0.98) {
        var pba = a.bullets[j];
        bullets.push({ x: pba.x, y: pba.y, team: pba.team, vx: pba.vx || 0, vy: pba.vy || 0, alpha: Math.max(0, 1 - alpha * 1.1) });
      }
    }
  }
  // 道具（静态，来自最新快照）
  var powerups = [];
  var lp = last.powerups || [];
  for (var pi = 0; pi < lp.length; pi++) {
    var pp = lp[pi];
    var pkey = puKey(pp.x, pp.y, pp.type);
    var pseen = live.puSeen[pkey];
    var spawnT = pseen ? pseen.spawnT : last.t;
    var rem = clamp(POWERUP_TTL - (renderT - spawnT), 0, POWERUP_TTL);
    powerups.push({ x: pp.x, y: pp.y, type: pp.type, remaining: rem, alpha: 1 });
  }
  // 地图：取最近一帧的网格
  var grid = null, mapKey = '';
  for (var gi = snaps.length - 1; gi >= 0; gi--) {
    if (snaps[gi].grid) {
      grid = snaps[gi].grid;
      mapKey = 'l' + live.mapEpoch + ':' + snaps[gi].rev + ':' + ARENA_W + 'x' + ARENA_H;
      break;
    }
  }
  var displayTime = done ? last.t : clamp(renderT, 0, live.timeLimit || 90);
  var fSrc = (ex > 0 || a === b || alpha >= 0.5) ? (b.focus || [-1, -1]) : (a.focus || [-1, -1]);
  var terrain = null;
  for (var gti = snaps.length - 1; gti >= 0; gti--) {
    if (snaps[gti].terrain) { terrain = snaps[gti].terrain; break; }
  }
  return {
    mode: 'live', done: done, battle:last.battle, heights:last.heights,
    time: displayTime, timeLimit: live.timeLimit || 90, seed: live.seed,
    tanks: tanks, bullets: bullets, powerups: powerups,
    grid: grid, terrain: terrain, mapKey: mapKey, fx: live.effects || [], meta: live.meta,
    playerIdx: live.playerIdx,
    focus: [num(fSrc[0], -1), num(fSrc[1], -1)],
    training: !!live.training, train: live.train || null
  };
}
function renderLiveFrame(nowMs){
  var live = state.live;
  var nowSec = (typeof nowMs === 'number' && isFinite(nowMs) ? nowMs : performance.now()) / 1000;
  if (!live) { drawIdle(nowSec); return; }
  if (!live.snapshots.length) {
    drawIdle(nowSec);
    updateHud(previewTanksFromMeta(live.meta), 0, live.timeLimit || 90, live.seed);
    return;
  }
  var latest = live.snapshots[live.snapshots.length - 1];
  var renderT;
  if (live.done) {
    renderT = latest.t;
  } else {
    var prev = live.snapshots.length > 1 ? live.snapshots[live.snapshots.length - 2] : null;
    var span = prev ? Math.max(0.001, latest.t - prev.t) : 0.045;
    var delay = live.delay = .85*(live.delay || .033) + .15*clamp(span,.017,.055);
    var extra = clamp(nowSec - latest.gotAt, 0, 0.16);
    renderT = latest.t + extra - delay;
    if (live.lastRender != null && nowSec-live.lastClock < .12) {
      var predicted = live.lastRender + nowSec-live.lastClock;
      renderT = Math.min(latest.t+.06,Math.max(live.lastRender,predicted+clamp(renderT-predicted,-.002,.002)));
    }
    live.lastClock=nowSec;
    live.lastRender=renderT;
    if (!isFinite(renderT)) renderT = latest.t;
  }
  var view = buildLiveView(renderT);
  if (!view) { drawIdle(nowSec); return; }
  live.lastView = view;
  drawScene(view);
  updateHud(view.tanks, view.time, view.timeLimit, view.seed, view.battle);
  if (live.training) updateTrainHud(view);
  else if (els.trainHud && !els.trainHud.hidden) els.trainHud.hidden = true;
}
function sendLiveInput(live,skill){
  if (!live || state.live !== live || live.done || live.stopRequested) return;
  if (!live.id) return;
  var mx = (input.keys.right ? 1 : 0) - (input.keys.left ? 1 : 0);
  var my = (input.keys.down ? 1 : 0) - (input.keys.up ? 1 : 0);
  var fire = !!(input.keys.fire || input.mouse.down);
  var aim = null;
  refreshMouseWorld();
  var view = live.lastView;
  if (input.mouse.seen && input.mouse.inside && view && live.playerIdx >= 0) {
    var pt = view.tanks[live.playerIdx];
    if (pt) {
      aim = Math.atan2(input.mouse.y - pt.y, input.mouse.x - pt.x) * 180 / Math.PI;
      aim = Math.round(normAngle(aim) * 10) / 10;
    }
  }
  postJSON('/api/live/input', { id: live.id, mx: mx, my: my, aim: aim, fire: fire, skill:skill }, 4000).catch(function(){});
}
function stopLiveByUser(){
  var live = state.live;
  if (!live || live.done || live.stopRequested) return;
  live.stopRequested = true;
  if (live.inputTimer) { clearInterval(live.inputTimer); live.inputTimer = 0; }
  input.mouse.down = false;
  input.keys.fire = false;
  postJSON('/api/live/stop', { id: live.id }, 5000).catch(function(){});
  if (live.stopWait) clearTimeout(live.stopWait);
  live.stopWait = setTimeout(function(){
    if (state.live === live && !live.done) {
      toast('结束对局超时，已断开实时连接', true);
      disposeLive();
    }
  }, 6000);
  toast(live.training ? '正在结束训练并生成小结…' : '正在结束对局并结算…');
  syncStatusUI();
}
function finishLive(live, res){
  if (!live || live.done) return;
  live.done = true;
  stopLiveTimers(live);
  setLoading(false);
  if (live.bootTimer) { clearTimeout(live.bootTimer); live.bootTimer = 0; }
  var result = res && res.result ? res.result : null;
  if (live.training) {
    if (result) {
      live.finalResult = result;
      showTrainingSummary(live, result);
    } else {
      if (res && res.error) toast('训练异常：' + res.error, true);
      else toast('训练已结束');
      disposeLive();
      return;
    }
    state.busy = null;
    lastTick = 0;
    syncStatusUI();
    return;
  }
  if (result) {
    const bank=result.stats?.[live.playerIdx]?.bank;
    if(bank){
      try{
        const key='armor.depot.'+(live.playerName||'guest');
        const total=Number(localStorage.getItem(key)||0)+bank;
        localStorage.setItem(key,String(total));
        toast('本局运回 '+bank+' 箱 · 本地仓库 '+total+' 箱');
      } catch(e){}
    }
    live.finalResult = result;
    var metaRaw = (Array.isArray(result.tanks) && result.tanks.length) ? result.tanks : live.meta;
    var meta = normalizeMeta(metaRaw, live.meta.length);
    if (live.playerName) {
      for (var pmi = 0; pmi < meta.length; pmi++) if (meta[pmi].is_player) meta[pmi].name = live.playerName;
    }
    live.finalMeta = meta;
    showResult({
      result: { winner: result.winner, reason: result.reason, score: result.score, hp: result.hp, time: result.time,
        war_score: result.war_score, bounty_on: result.bounty_on, bounty: result.bounty, timeout_rule: result.timeout_rule },
      stats: Array.isArray(result.stats) ? result.stats : [],
      tanks: meta,
      seed: live.seed,
      endedEarly: !!live.stopRequested && result.reason === 'timeout',
      mode: 'live',
      battle: (live.lastView && live.lastView.battle) || (state.lastDraw && state.lastDraw.battle) || null,
      player: result.player || null,
      profile: result.profile || null,
      ranked: result.ranked || null
    });
    if (result.player && result.player.name) {
      var pn = result.player.name;
      if (result.profile && result.profile.name === pn && state.player && state.player.name === pn) {
        applyPlayerProfile(result.profile);
      } else if (state.player && state.player.name === pn) {
        refreshPlayerProfile(pn);
      }
      loadLeaderboard();
    }
    if (result.ranked) {
      var rkName = live.playerName || playerName();
      if (result.ranked.state && rkName && state.ranked && state.ranked.name === rkName) {
        state.ranked.ranked = result.ranked.state;
        updatePlayerBtn();
      }
      refreshRanked(rkName);
    }
  } else {
    if (res && res.error) toast('实时对局异常：' + res.error, true);
    else if (live.stopRequested) toast('对局已结束');
    else toast('实时对局已结束');
    disposeLive();
    return;
  }
  state.busy = null;
  lastTick = 0;
  syncStatusUI();
}

function showTrainingSummary(live, result){
  if (!els.overlay) return;
  var d = trainDisplay(live);
  var cfg = live.training || {};
  var rt = result && result.training ? result.training : {};
  var time = d.elapsed > 0 ? d.elapsed : num(rt.time, 0);
  var dps = time >= 0.25 ? d.damage / time : 0;
  var acc = d.shots ? (d.hits / d.shots * 100) : 0;
  var hull = cfg.hull || rt.chassis || '游骑';
  var n = num(cfg.dummies, num(rt.dummies, 0));
  var hp = num(cfg.hp, num(rt.dummy_hp, 3000));
  var html =
    '<div class="res-card train-card" style="--win:#e8c170">' +
      '<div class="res-eyebrow">训练结束 · 不计战绩</div>' +
      '<div class="res-title">🎯 木桩训练</div>' +
      '<div class="res-sub">' + esc(hull) + ' · ' + n + ' 个木桩（' + Math.round(hp) + ' HP）· 用时 <b>' + time.toFixed(1) + '</b> 秒' + (cfg.powerups ? ' · 随机补给' : '') + '</div>' +
      '<div class="tr-grid">' +
        '<div class="tr-cell"><small>总伤害</small><b>' + Math.round(d.damage) + '</b></div>' +
        '<div class="tr-cell"><small>DPS（统计时长）</small><b class="g">' + (d.elapsed >= 0.25 ? dps.toFixed(1) : '0.0') + '</b></div>' +
        '<div class="tr-cell"><small>最高单发</small><b>' + Math.round(d.maxHit) + '</b></div>' +
        '<div class="tr-cell"><small>命中 / 开火</small><b>' + d.hits + ' / ' + d.shots + '</b></div>' +
        '<div class="tr-cell"><small>命中率</small><b>' + acc.toFixed(1) + '%</b></div>' +
        '<div class="tr-cell"><small>木桩击破</small><b>' + d.kills + '</b></div>' +
      '</div>' +
      '<div class="res-actions">' +
        '<button class="btn primary" type="button" data-act="train-again">↻ 再来一次</button>' +
        '<button class="btn ghost" type="button" data-act="train-config">🎯 换车 / 改配置</button>' +
        '<button class="btn ghost" type="button" data-act="train-close">返回大厅</button>' +
      '</div>' +
      '<div class="res-note">木桩 0 护甲、不还手、约 1.2 秒自动重生；训练不写入玩家档案 / 排位 / 排行榜。</div>' +
    '</div>';
  els.overlay.innerHTML = html;
  els.overlay.classList.add('show');
  state.overlayVisible = true;
  state.resultShown = true;
  if (els.trainHud) els.trainHud.hidden = true;
}

/* ======================================================================
 * 8.5 钢墙数量 / 玩家档案 / 世界赛
 * ==================================================================== */
function steelLabel(v){
  v = Math.round(clamp(num(v, 50), 0, 100) / 5) * 5;
  if (v <= 0) return '无钢墙';
  if (v >= 100) return '拉满 · 钢墙迷宫';
  if (v === 50) return '标准 50%';
  return v + '%';
}
function updateSteelUI(){
  if (els.steelRange) { try { els.steelRange.value = String(state.steel); } catch (e) {} }
  if (els.steelVal) els.steelVal.textContent = steelLabel(state.steel);
}
function setSteel(v, opts){
  state.steel = Math.round(clamp(num(v, 50), 0, 100) / 5) * 5;
  updateSteelUI();
  if (!opts || !opts.silent) {
    try { if (typeof localStorage !== 'undefined' && localStorage) localStorage.setItem(STEEL_PREF_KEY, String(state.steel)); } catch (e) {}
  }
}
function initSteelUI(){
  var v = 50;
  try {
    if (typeof localStorage !== 'undefined' && localStorage) {
      var s = localStorage.getItem(STEEL_PREF_KEY);
      if (s != null && s !== '') v = Number(s);
    }
  } catch (e) {}
  state.steel = Math.round(clamp(isFinite(v) ? v : 50, 0, 100) / 5) * 5;
  updateSteelUI();
}

/* ---------- 玩家档案（免密） ---------- */
var playerSwitchFrom = '';
function fmtStamp(ts){
  ts = Number(ts);
  if (!isFinite(ts) || ts <= 0) return '—';
  var d = new Date(ts * 1000);
  function p2(n){ return (n < 10 ? '0' : '') + n; }
  return p2(d.getMonth() + 1) + '-' + p2(d.getDate()) + ' ' + p2(d.getHours()) + ':' + p2(d.getMinutes());
}
function playerWinRate(p){
  p = p || {};
  var g = num(p.games, 0);
  return g > 0 ? (num(p.wins, 0) / g * 100) : null;
}
function playerName(){ return (state.player && state.player.name) ? state.player.name : ''; }
function rankedTierText(){
  var r = state.ranked;
  if (!r || !r.ranked || r.name !== playerName()) return '';
  return r.ranked.tier || '';
}
function updatePlayerBtn(){
  var b = els.btnPlayer;
  if (!b) return;
  var p = state.player;
  if (p && p.name) {
    var wr = playerWinRate(p);
    var rTier = rankedTierText();
    var rk = rTier ? state.ranked.ranked : null;
    var rkTxt = '';
    if (rk) rkTxt = rk.tier === '定位中' ? ('排位 定位中（剩 ' + num(rk.placement_left, 0) + ' 场）') : ('排位 ' + rk.tier + ' ' + num(rk.lp, 0) + ' LP');
    b.textContent = '👤 ' + p.name + (rTier ? ' · ' + rTier : '');
    b.title = '场次 ' + num(p.games, 0) + ' · 胜 ' + num(p.wins, 0) + ' / 负 ' + num(p.losses, 0) + ' / 平 ' + num(p.draws, 0) +
      ' · 胜率 ' + (wr == null ? '—' : wr.toFixed(1) + '%') + ' · 击杀 ' + num(p.kills, 0) + (rkTxt ? ' · ' + rkTxt : '') + ' · 点击查看 / 管理玩家档案';
    b.classList.add('logged');
  } else {
    b.textContent = '👤 未登录';
    b.title = '点击登录玩家档案（免密，输入名字即可保存战绩）';
    b.classList.remove('logged');
  }
  if (els.btnRank) {
    var rt = rankedTierText();
    els.btnRank.title = '5v5 排位：玩家 + 4 AI 队友 vs 5 AI' + (rt ? ' · 当前 ' + rt : '') + (rt === '定位中' ? '（定位赛）' : '');
  }
}
function playerReminderHTML(){
  if (state.player && state.player.name) {
    return '<div class="pl-remind ok">✅ 已登录 <b>' + esc(state.player.name) + '</b>：用 🎮 玩家坦克开局会自动记录战绩（实时对局结束后写入档案）。</div>';
  }
  return '<div class="pl-remind warn">⚠ 未登录玩家名时，选 🎮 玩家坦克仍可开局，但本局<b>不计入战绩</b>；先在这里输入名字即可开始记录。</div>';
}
function statCell(label, val, cls){
  return '<div class="pl-stat"><small>' + esc(label) + '</small><b class="' + (cls || '') + '">' + esc(String(val)) + '</b></div>';
}
function renderLeaderboard(){
  var box = $('playerBoard');
  if (!box) return;
  var rows = Array.isArray(state.leaderboard) ? state.leaderboard : [];
  var me = playerName();
  var html = '<div class="pl-lb"><h4>🏆 玩家排行榜 <small>前 5 名 · 实时对局战绩</small></h4>';
  if (!rows.length) {
    html += '<div class="pl-empty">还没有玩家上榜：登录后打一局实时对战即可留下战绩。</div>';
  } else {
    html += '<table><thead><tr><th class="lb-rank">#</th><th>玩家</th><th class="num">场次</th><th class="num">胜</th><th class="num">负</th><th class="num">平</th><th class="num">胜率</th><th class="num">击杀</th><th class="num">最高单杀</th></tr></thead><tbody>';
    rows.slice(0, 5).forEach(function(r, i){
      var cls = (me && r.name === me) ? ' class="me"' : '';
      var wr = num(r.win_rate, 0);
      html += '<tr' + cls + '><td class="lb-rank">' + (i === 0 ? '🥇' : (i === 1 ? '🥈' : (i === 2 ? '🥉' : String(i + 1)))) + '</td>' +
        '<td>' + esc(r.name || '?') + '</td>' +
        '<td class="num">' + num(r.games, 0) + '</td>' +
        '<td class="num">' + num(r.wins, 0) + '</td>' +
        '<td class="num">' + num(r.losses, 0) + '</td>' +
        '<td class="num">' + num(r.draws, 0) + '</td>' +
        '<td class="num">' + wr.toFixed(1) + '%</td>' +
        '<td class="num">' + num(r.kills, 0) + '</td>' +
        '<td class="num">' + num(r.best_kills, 0) + '</td></tr>';
    });
    html += '</tbody></table>';
  }
  html += '</div>';
  box.innerHTML = html;
}
function renderPlayerMain(errMsg){
  var box = $('playerMain');
  if (!box) return;
  var p = state.player;
  var html = '';
  if (!p || !p.name) {
    html += '<div class="pl-lead">不用密码，输入名字就会保存 / 读取这个人的战绩。名字最长 16 个字；同名玩家共用一份档案。</div>';
    html += '<div class="pl-form"><input class="pl-input" id="playerNameInput" type="text" maxlength="16" autocomplete="off" spellcheck="false" placeholder="输入玩家名，例如：阿强" value="' + esc(playerSwitchFrom || '') + '" aria-label="玩家名"><button class="btn primary" type="button" data-pl-act="login" id="playerLoginBtn">登录 / 开始</button></div>';
    html += '<div class="pl-err" id="playerErr">' + esc(errMsg || '') + '</div>';
    html += playerReminderHTML();
  } else {
    var wr = playerWinRate(p);
    html += '<div class="pl-who"><span class="pl-avatar">👤</span><div><b>' + esc(p.name) + '</b><small>已登录 · 档案自动保存' + (p.created ? ' · 创建于 ' + esc(fmtStamp(p.created)) : '') + '</small></div></div>';
    html += '<div class="pl-stats">' +
      statCell('场次', num(p.games, 0), '') +
      statCell('胜', num(p.wins, 0), 'win') +
      statCell('负', num(p.losses, 0), 'lose') +
      statCell('平', num(p.draws, 0), 'draw') +
      statCell('胜率', wr == null ? '—' : wr.toFixed(1) + '%', '') +
      statCell('总击杀', num(p.kills, 0), '') +
      statCell('最高单杀', num(p.best_kills, 0), '') +
      statCell('总伤害', Math.round(num(p.damage, 0)), '') +
    '</div>';
    html += playerReminderHTML();
    var recent = Array.isArray(p.recent) ? p.recent.slice(0, 15) : [];
    html += '<div class="pl-recent"><h4>🕘 最近战绩 <small>' + recent.length + ' / 15 条 · 实时对局</small></h4>';
    if (!recent.length) {
      html += '<div class="pl-empty">还没有战绩：选 🎮 玩家坦克打一局实时对战试试。</div>';
    } else {
      html += '<div class="pl-recents">';
      recent.forEach(function(r){
        var tag = r.win ? '胜' : (r.draw ? '平' : '负');
        var cls = r.win ? 'win' : (r.draw ? 'draw' : 'lose');
        var opp = (Array.isArray(r.opponents) && r.opponents.length) ? r.opponents.join('、') : '—';
        html += '<div class="pl-rec">' +
          '<span class="pl-tag ' + cls + '">' + tag + '</span>' +
          '<span class="opp" title="对手：' + esc(opp) + '">对手：' + esc(opp) + '</span>' +
          '<span class="meta">击杀 ' + num(r.kills, 0) + ' · 伤害 ' + Math.round(num(r.damage, 0)) + ' · ' + fmtSec(r.time) + 's · ' + esc(fmtStamp(r.t)) + '</span>' +
        '</div>';
      });
      html += '</div>';
    }
    html += '</div>';
    html += '<div class="pl-actions"><button class="btn ghost" type="button" data-pl-act="switch">↪ 切换玩家</button><button class="btn ghost" type="button" data-pl-act="reset">🗑 重置战绩</button><button class="btn primary" type="button" data-pl-act="close">完成</button></div>';
    html += '<div class="pl-err" id="playerErr">' + esc(errMsg || '') + '</div>';
  }
  box.innerHTML = html;
  renderLeaderboard();
}
async function loadLeaderboard(){
  try {
    var res = await getJSON('/api/leaderboard', 10000);
    if (res && res.ok !== false && Array.isArray(res.rows)) {
      state.leaderboard = res.rows;
      var dlg = $('playerDlg');
      if (dlg && dlg.open) renderLeaderboard();
    }
  } catch (e) {}
}
function applyPlayerProfile(profile){
  if (!profile || !profile.name) return;
  state.player = profile;
  try { if (typeof localStorage !== 'undefined' && localStorage) localStorage.setItem(PLAYER_PREF_KEY, profile.name); } catch (e) {}
  updatePlayerBtn();
  updateIdlePreviewHud();
  var dlg = $('playerDlg');
  if (dlg && dlg.open) renderPlayerMain('');
}
async function refreshPlayerProfile(name){
  if (!name) return;
  var seq = ++playerReqSeq;
  try {
    var res = await getJSON('/api/player?name=' + encodeURIComponent(name), 10000);
    if (seq !== playerReqSeq) return;
    if (res && res.ok !== false && res.player && res.player.name === name && state.player && state.player.name === name) {
      state.player = res.player;
      updatePlayerBtn();
      updateIdlePreviewHud();
      var dlg = $('playerDlg');
      if (dlg && dlg.open) renderPlayerMain('');
    }
  } catch (e) {}
}
async function restorePlayer(){
  var name = '';
  try { if (typeof localStorage !== 'undefined' && localStorage) name = String(localStorage.getItem(PLAYER_PREF_KEY) || '').trim(); } catch (e) {}
  if (!name) { updatePlayerBtn(); return; }
  var seq = ++playerReqSeq;
  try {
    var res = await postJSON('/api/player/login', { name: name }, 12000);
    if (seq !== playerReqSeq) return;
    if (res && res.ok !== false && res.player && res.player.name) {
      state.player = res.player;
      updatePlayerBtn();
      updateIdlePreviewHud();
      refreshRanked(res.player.name);
      var dlg = $('playerDlg');
      if (dlg && dlg.open) renderPlayerMain('');
      if (name !== res.player.name) { try { if (typeof localStorage !== 'undefined' && localStorage) localStorage.setItem(PLAYER_PREF_KEY, res.player.name); } catch (e) {} }
    } else {
      updatePlayerBtn();
    }
  } catch (e) {
    updatePlayerBtn();
  }
}
async function doPlayerLogin(){
  if (playerBusy) return;
  var inp = $('playerNameInput');
  var errEl = $('playerErr');
  var name = inp ? String(inp.value || '').trim() : '';
  if (!name) {
    if (errEl) errEl.textContent = '请输入玩家名（不能为空，最多 16 字）';
    if (inp) { try { inp.focus(); } catch (e) {} }
    return;
  }
  if (name.length > 16) name = name.slice(0, 16);
  playerBusy = true;
  var btn = $('playerLoginBtn');
  if (btn) { btn.disabled = true; btn.textContent = '登录中…'; }
  if (errEl) errEl.textContent = '';
  try {
    var res = await postJSON('/api/player/login', { name: name }, 12000);
    if (!res || res.ok === false || !res.player) throw new Error((res && res.error) || '登录失败');
    playerReqSeq++;
    playerSwitchFrom = '';
    var prof = res.player;
    state.player = prof;
    try { if (typeof localStorage !== 'undefined' && localStorage) localStorage.setItem(PLAYER_PREF_KEY, prof.name); } catch (e) {}
    updatePlayerBtn();
    updateIdlePreviewHud();
    refreshRanked(prof.name);
    renderPlayerMain('');
    loadLeaderboard();
    toast('已登录玩家：' + prof.name + (prof.games ? '（已有 ' + prof.games + ' 场战绩）' : '（新玩家，打一局实时对战开始记录）'));
  } catch (err) {
    var msg = (err && err.message) ? err.message : String(err);
    var e2 = $('playerErr');
    if (e2) e2.textContent = '登录失败：' + msg;
    var b2 = $('playerLoginBtn');
    if (b2) { b2.disabled = false; b2.textContent = '登录 / 开始'; }
  } finally {
    playerBusy = false;
  }
}
function switchPlayer(){
  playerSwitchFrom = state.player ? state.player.name : '';
  state.player = null;
  state.ranked = null;
  state.rankedName = '';
  rankReqSeq++;
  playerReqSeq++;
  try { if (typeof localStorage !== 'undefined' && localStorage) localStorage.removeItem(PLAYER_PREF_KEY); } catch (e) {}
  updatePlayerBtn();
  updateIdlePreviewHud();
  renderPlayerMain('');
  setTimeout(function(){ var inp = $('playerNameInput'); if (inp) { try { inp.focus(); inp.select(); } catch (e) {} } }, 30);
}
async function resetPlayer(){
  var p = state.player;
  if (!p || !p.name) return;
  if (typeof confirm === 'function' && !confirm('确定清空玩家「' + p.name + '」的全部战绩？此操作不可恢复。')) return;
  var errEl = $('playerErr');
  try {
    var res = await postJSON('/api/player/reset', { name: p.name }, 12000);
    if (!res || res.ok === false || !res.player) throw new Error((res && res.error) || '重置失败');
    state.player = res.player;
    updatePlayerBtn();
    updateIdlePreviewHud();
    renderPlayerMain('');
    loadLeaderboard();
    toast('已重置玩家「' + res.player.name + '」的战绩');
  } catch (err) {
    var msg = (err && err.message) ? err.message : String(err);
    var e2 = $('playerErr');
    if (e2) e2.textContent = '重置失败：' + msg;
    toast('重置失败：' + msg, true);
  }
}
function openPlayerDialog(){
  var dlg = $('playerDlg');
  if (!dlg || !dlg.showModal) return;
  playerSwitchFrom = '';
  renderPlayerMain('');
  renderLeaderboard();
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  loadLeaderboard();
  if (state.player && state.player.name) refreshPlayerProfile(state.player.name);
  else setTimeout(function(){ var inp = $('playerNameInput'); if (inp) { try { inp.focus(); } catch (e) {} } }, 30);
}
function onPlayerDlgClick(e){
  var dlg = $('playerDlg');
  if (!dlg) return;
  var t = e && e.target;
  if (t === dlg) { dlg.close(); return; }
  var btn = (t && t.closest) ? t.closest('[data-pl-act]') : null;
  if (!btn) return;
  var act = btn.getAttribute('data-pl-act');
  if (act === 'login') doPlayerLogin();
  else if (act === 'switch') switchPlayer();
  else if (act === 'reset') resetPlayer();
  else if (act === 'close') dlg.close();
}
function onPlayerDlgKey(e){
  if (e && e.key === 'Enter' && e.target && e.target.id === 'playerNameInput') {
    if (e.preventDefault) e.preventDefault();
    doPlayerLogin();
  }
}

/* ---------- 世界赛（5v5 · 16 队 · S16 赛制） ---------- */
function worldTeamMap(data){
  var map = {};
  (data && Array.isArray(data.teams) ? data.teams : []).forEach(function(t){ if (t && t.id) map[t.id] = t; });
  return map;
}
function worldTeamName(tm, id){
  var t = tm[id];
  return t ? (t.name || t.id || id) : (id || '?');
}
function worldRosterChips(tm, id, extraCls){
  var t = tm[id];
  if (!t) return '';
  var list = (Array.isArray(t.players) && t.players.length) ? t.players : ((Array.isArray(t.roster) ? t.roster : []).map(function(bid){ return { id: bid, name: bid, color: '#8ea3ba', rank: '' }; }));
  var out = '';
  list.forEach(function(p){
    var col = p.color || '#8ea3ba';
    var rk = p.rank ? '<em style="color:' + esc(rankColor(p.rank)) + '">' + esc(p.rank) + '</em>' : '';
    out += '<span class="wchip" title="' + esc((p.name || p.id || '?') + (p.rank ? ' · ' + p.rank : '')) + '"><i style="background:' + esc(col) + ';color:' + esc(col) + '"></i>' + esc(p.name || p.id || '?') + rk + '</span>';
  });
  return '<span class="' + (extraCls || 'wg-roster') + '">' + out + '</span>';
}
function worldGroupMatchesHTML(g, tm){
  var ms = Array.isArray(g.matches) ? g.matches : [];
  if (!ms.length) return '';
  var lines = ms.map(function(m){
    var a = worldTeamName(tm, m.a), b = worldTeamName(tm, m.b);
    var hp = Array.isArray(m.hp) ? m.hp : [0, 0];
    var wa = m.winner === m.a;
    return '<div class="wm-line"><span><b class="' + (wa ? 'wml-win' : '') + '">' + esc(a) + '</b> ' + Math.round(num(hp[0], 0)) + ' : ' + Math.round(num(hp[1], 0)) + ' <b class="' + (!wa ? 'wml-win' : '') + '">' + esc(b) + '</b></span><span>' + num(m.time, 0).toFixed(1) + 's</span></div>';
  }).join('');
  return '<details class="wg-matches"><summary>' + ms.length + ' 场比分</summary>' + lines + '</details>';
}
function worldMatchCard(m, tm, roundIdx, matchIdx){
  var a = worldTeamName(tm, m.a), b = worldTeamName(tm, m.b);
  var winnerA = m.winner === m.a;
  var hp = Array.isArray(m.hp) ? m.hp : [0, 0];
  var diff = Math.abs(num(hp[0], 0) - num(hp[1], 0));
  var t = num(m.time, 0);
  return '<div class="wm">' +
    '<div class="wm-team' + (winnerA ? ' win' : '') + '"><span class="wcheck' + (winnerA ? '' : ' off') + '">✓</span><b>' + esc(a) + '</b><span class="wid">' + esc(m.a || '') + '</span><span class="wscore">' + Math.round(num(hp[0], 0)) + '</span></div>' +
    '<div class="wm-team' + (!winnerA ? ' win' : '') + '"><span class="wcheck' + (!winnerA ? '' : ' off') + '">✓</span><b>' + esc(b) + '</b><span class="wid">' + esc(m.b || '') + '</span><span class="wscore">' + Math.round(num(hp[1], 0)) + '</span></div>' +
    '<div class="wm-foot"><small>净胜 +' + Math.round(diff) + ' · ' + t.toFixed(1) + 's</small><button class="wm-play" type="button" data-wm-round="' + roundIdx + '" data-wm-match="' + matchIdx + '">▶ 看回放</button></div>' +
  '</div>';
}
function renderWorlds(){
  var body = $('worldBody'), meta = $('worldMeta');
  var rerun = $('worldRerun');
  var loading = !!state.worldsLoading;
  if (rerun) { rerun.disabled = loading; rerun.textContent = loading ? '抽签 & 比赛进行中…' : '↻ 再办一届'; }
  if (!body) return;
  if (loading) {
    if (meta) meta.textContent = '抽签 & 小组赛进行中…';
    body.innerHTML = '<div class="world-loading"><div class="spinner"></div><div><b>抽签 & 小组赛进行中…</b> 约 10~20 秒<small>16 队 · 5v5 · 24 场小组赛 + 7 场淘汰赛，全部真实对局；请稍候，不要关闭页面。</small></div></div>';
    return;
  }
  if (state.worldsError) {
    if (meta) meta.textContent = '世界赛失败';
    body.innerHTML = '<div class="world-error">❌ 世界赛失败：' + esc(state.worldsError) + '<br><button class="btn ghost" type="button" id="worldRetry">↻ 重试</button></div>';
    return;
  }
  var w = state.worlds;
  if (!w) {
    body.innerHTML = '<div class="world-loading"><div class="spinner"></div><div><b>抽签 & 小组赛进行中…</b> 约 10~20 秒</div></div>';
    return;
  }
  var tm = worldTeamMap(w);
  var groups = Array.isArray(w.groups) ? w.groups : [];
  var bracket = Array.isArray(w.bracket) ? w.bracket : [];
  var champ = tm[w.champion] || { name: w.champion || '?', id: '', players: [] };
  var runner = tm[w.runner_up] || { name: w.runner_up || '?', id: '', players: [] };
  if (meta) meta.textContent = '5v5 · 16 队 · 种子 #' + (w.seed != null ? w.seed : '—') + ' · 地图 ' + mapSizeLabel(w.size) + ' · 钢墙 ' + steelLabel(w.steel) + ' · 单局 ' + num(w.time_limit, 45) + 's';
  var html = '';
  html += '<div class="world-champ"><span class="wc-cup">🏆</span><div class="wc-main"><b>冠军 ' + esc(champ.name) + '</b><span class="wc-id">' + esc(champ.id || '') + '</span><span class="wc-run">🥈 亚军 <b>' + esc(runner.name) + '</b> <span class="wc-id">' + esc(runner.id || '') + '</span></span></div>' + worldRosterChips(tm, champ.id, 'wc-roster') + '<div class="wc-seed">S16 世界赛 · 种子 #' + esc(String(w.seed != null ? w.seed : '—')) + ' · 用时 ' + esc(String(w.elapsed != null ? w.elapsed : '?')) + 's · 冠军阵容 5 台</div></div>';
  html += '<div class="world-section"><h4>📋 小组赛 <small>4 组 × 4 队 · 单循环 BO1 · 每组前 2 晋级</small></h4><div class="world-groups">';
  groups.forEach(function(g){
    var st = Array.isArray(g.standings) ? g.standings : [];
    html += '<section class="wgroup"><div class="wgroup-head"><b>' + esc(g.name || '?') + ' 组</b><small>前 2 名晋级八强</small></div>';
    st.forEach(function(row){
      var t = tm[row.team] || { name: row.team, id: row.team, players: [] };
      var q = num(row.rank, 9) <= 2;
      var diff = num(row.hp_diff, 0);
      html += '<div class="wg-row' + (q ? ' qual' : '') + '">' +
        '<span class="wg-rank">' + num(row.rank, 0) + '</span>' +
        '<div class="wg-team"><div class="wg-line"><span class="wg-name">' + esc(t.name) + '</span><span class="wg-id">' + esc(t.id) + '</span>' + (q ? '<span class="wg-q">晋级</span>' : '') + '</div>' + worldRosterChips(tm, row.team, 'wg-roster') + '</div>' +
        '<div class="wg-rec"><b>' + num(row.wins, 0) + ' 胜 ' + num(row.losses, 0) + ' 负</b><small>净胜血 ' + (diff >= 0 ? '+' : '') + Math.round(diff) + '</small></div>' +
      '</div>';
    });
    html += worldGroupMatchesHTML(g, tm);
    html += '</section>';
  });
  html += '</div></div>';
  html += '<div class="world-section"><h4>⚔ 淘汰赛 <small>八强 → 四强 → 决赛 · BO1 · 可看每场回放</small></h4><div class="wb-grid">';
  bracket.forEach(function(rd, ri){
    var ms = Array.isArray(rd.matches) ? rd.matches : [];
    html += '<div class="wb-col"><h5>' + esc(rd.label || rd.round || '?') + ' <small>' + esc(rd.round || '') + ' · ' + ms.length + ' 场</small></h5>';
    ms.forEach(function(m, mi){ html += worldMatchCard(m, tm, ri, mi); });
    html += '</div>';
  });
  html += '</div></div>';
  body.innerHTML = html;
}
async function runWorlds(seed){
  if (state.worldsLoading) return false;
  var seq = ++worldsReqSeq;
  if (worldsAbort) { try { worldsAbort.abort(); } catch (e) {} }
  var ctrl = null;
  try { if (typeof AbortController !== 'undefined') ctrl = new AbortController(); } catch (e) {}
  worldsAbort = ctrl;
  state.worldsLoading = true;
  state.worldsError = '';
  renderWorlds();
  var timer = setTimeout(function(){ if (ctrl) { try { ctrl.abort(); } catch (e) {} } }, 180000);
  try {
    var body = { size: state.mapSize || 'medium', steel: state.steel };
    if (seed != null && isFinite(Number(seed))) body.seed = Math.floor(Number(seed));
    var opts = { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store' };
    if (ctrl) opts.signal = ctrl.signal;
    var resp = await fetch('/api/worlds', opts);
    var res = null;
    try { res = await resp.json(); } catch (e) { throw new Error('服务返回异常（HTTP ' + (resp && resp.status != null ? resp.status : '?') + '）'); }
    if (seq !== worldsReqSeq) return false;
    if (!resp.ok || !res || res.ok === false) throw new Error((res && res.error) || '世界赛失败');
    state.worlds = res;
    state.worldsLoading = false;
    state.worldsError = '';
    renderWorlds();
    return true;
  } catch (err) {
    if (seq !== worldsReqSeq) return false;
    state.worldsLoading = false;
    state.worldsError = (err && err.name === 'AbortError') ? '请求超时，请重试' : ((err && err.message) || String(err));
    renderWorlds();
    return false;
  } finally {
    clearTimeout(timer);
    if (worldsAbort === ctrl) worldsAbort = null;
  }
}
function openWorlds(){
  if (rankedLockInfo()) { toast('排位对局进行中，请先结束本局', true); return; }
  var dlg = $('worldDlg');
  if (!dlg || !dlg.showModal) return;
  renderWorlds();
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  if (!state.worlds && !state.worldsLoading && !state.worldsError) runWorlds(null);
}
function closeWorlds(){
  var dlg = $('worldDlg');
  worldsReqSeq++;
  if (worldsAbort) { try { worldsAbort.abort(); } catch (e) {} worldsAbort = null; }
  state.worldsLoading = false;
  if (dlg && dlg.open) dlg.close();
}
function onWorldDlgClose(){
  worldsReqSeq++;
  if (worldsAbort) { try { worldsAbort.abort(); } catch (e) {} worldsAbort = null; }
  state.worldsLoading = false;
}
function playWorldMatch(roundIdx, matchIdx){
  var w = state.worlds;
  if (!w) return false;
  var rd = (w.bracket || [])[roundIdx];
  var m = rd && (rd.matches || [])[matchIdx];
  if (!m) return false;
  var tm = worldTeamMap(w);
  var ta = tm[m.a], tb = tm[m.b];
  if (!ta || !tb || !Array.isArray(ta.roster) || !Array.isArray(tb.roster)) { toast('世界赛数据缺少阵容，无法回放', true); return false; }
  closeWorlds();
  hideOverlay();
  clearLive();
  setMapSize(w.size);
  setSteel(w.steel);
  toast('世界赛回放：' + (ta.name || m.a) + ' vs ' + (tb.name || m.b));
  startReplayMatch({
    a: ta.roster.slice(), b: tb.roster.slice(),
    seed: m.seed, steel: w.steel, size: w.size,
    timeLimit: w.time_limit, tactical: false
  });
  return true;
}
function onWorldDlgClick(e){
  var dlg = $('worldDlg');
  if (!dlg) return;
  var t = e && e.target;
  if (t === dlg) { closeWorlds(); return; }
  if (!t || !t.closest) return;
  var play = t.closest('[data-wm-round]');
  if (play) { playWorldMatch(num(play.getAttribute('data-wm-round'), 0), num(play.getAttribute('data-wm-match'), 0)); return; }
  if (t.closest('[data-world-close]')) { closeWorlds(); return; }
  if (t.closest('#worldRetry')) { runWorlds(null); return; }
  if (t.closest('#worldRerun')) {
    if (!state.worldsLoading) runWorlds(Math.floor(Math.random() * 900000) + 100000);
  }
}

/* ======================================================================
 * 8.6 5v5 排位（Rank）
 * ==================================================================== */
var RANK_TIER_ICON = { '定位中': '🎯', '青铜': '🥉', '白银': '🥈', '黄金': '🥇', '铂金': '💠', '钻石': '💎', '大师': '🔮', '王者': '👑', '巅峰':'🏆' };
function rankTierColor(tier){
  var ladder = (state.ranked && Array.isArray(state.ranked.ladder)) ? state.ranked.ladder : [];
  for (var i = 0; i < ladder.length; i++) if (ladder[i].tier === tier && ladder[i].color) return ladder[i].color;
  return tier === '定位中' ? '#9fb3c8' : rankColor(tier);
}
function rankTierIcon(tier){ return RANK_TIER_ICON[tier] || '🏅'; }
function rankRuleMaxTier(){
  var r = state.ranked && state.ranked.rules;
  return (r && r.max_placement_tier) || '铂金';
}
function formatRankComp(comp, tier){
  comp = comp || {};
  var order = (state.ranked && Array.isArray(state.ranked.tier_order)) ? state.ranked.tier_order : ['青铜','白银','黄金','铂金','钻石','大师','王者','巅峰'];
  var entries = Object.keys(comp).map(function(k){ return { tier: k, n: num(comp[k], 0) }; }).filter(function(x){ return x.n > 0; });
  entries.sort(function(a, b){
    if (b.n !== a.n) return b.n - a.n;
    return order.indexOf(b.tier) - order.indexOf(a.tier);
  });
  var txt = entries.map(function(x){ return x.n + ' ' + x.tier; }).join(' + ');

  return txt;
}
function rankTierRange(row){
  if (!row) return '';
  if (row.next == null) return num(row.floor, 0) + '+';
  return num(row.floor, 0) + '~' + num(row.next, 0);
}
function rankStat(label, val, cls){
  return '<div class="rk-stat"><small>' + esc(label) + '</small><b class="' + (cls || '') + '">' + esc(String(val)) + '</b></div>';
}
function rankLobbyPlayerChip(p){
  p = p || {};
  var isP = !!p.player;
  var col = p.color || (isP ? PLAYER_COLOR : '#8ea3ba');
  var tier = p.tier || '';
  var tc = rankTierColor(tier);
  return '<span class="rk-p' + (isP ? ' me' : '') + '" title="' + esc((p.name || p.bot || '?') + (tier ? ' · ' + tier : '') + (isP ? ' · 你' : '')) + '"><i style="background:' + esc(col) + ';color:' + esc(col) + '"></i><b>' + esc(p.name || p.bot || '?') + '</b>' + (isP ? '<em class="rk-you">你</em>' : '') + (tier ? '<em class="rk-ptier" style="color:' + esc(tc) + '">' + esc(tier) + '</em>' : '') + '</span>';
}
function rankedResultHTML(rk){
  if (!rk) return '';
  if (rk.placement) {
    var tag = rk.win ? '胜' : (rk.draw ? '平' : '负');
    var cls = rk.win ? 'win' : (rk.draw ? 'draw' : 'lose');
    if (!rk.done) {
      var game = num(rk.game, 1), total = num(rk.total, 5);
      return '<div class="res-ranked"><div class="rr-main">⚔ 定位赛 ' + game + '/' + total + '：<span class="rr-tag ' + cls + '">' + tag + '</span> · 击杀 ' + num(rk.kills, 0) + ' · 伤害 ' + Math.round(num(rk.damage, 0)) + ' <span style="font-weight:600;color:#c9d7e8">（本局不计 LP）</span></div>' +
        '<div class="rr-sub">已完成 ' + game + ' / ' + total + ' 场 · 还剩 ' + num(rk.placement_left, 0) + ' 场定级 · 定位赛最高定到 ' + esc(rankRuleMaxTier()) + '</div></div>';
    }
    var pr = rk.placement_result || {};
    var st = rk.state || {};
    var after = rk.after || {};
    var winN = num(pr.wins != null ? pr.wins : st.wins, 0), loseN = num(st.losses, 0), drawN = num(st.draws, 0);
    var tierTxt = after.tier || pr.tier || '';
    var lpN = after.lp != null ? after.lp : pr.lp;
    var next = rk.next;
    return '<div class="res-ranked"><div class="rr-main">⚔ 定位完成：<b>' + esc(tierTxt) + ' · LP ' + num(lpN, 0) + '</b></div>' +
      '<div class="rr-sub">（' + winN + ' 胜 ' + loseN + ' 负' + (drawN ? ' ' + drawN + ' 平' : '') + ' · 场均击杀 ' + num(pr.avg_kills, 0) + ' / 伤害 ' + Math.round(num(pr.avg_damage, 0)) + ' · 定位赛最高定到 ' + esc(rankRuleMaxTier()) + '）</div>' +
      (next ? '<div class="rr-next">下一局：胜 <b>+' + num(next.win, 0) + '</b> / 负 <b>' + num(next.loss, 0) + '</b> LP</div>' : '') + '</div>';
  }
  var delta = num(rk.delta, 0);
  var before = rk.before || {}, after2 = rk.after || {};
  var streak = num(rk.streak, 0);
  var streakTxt = streak > 0 ? (' · ' + streak + ' 连胜') : (streak < 0 ? (' · ' + (-streak) + ' 连败') : ' · 平局');
  var deltaTxt = (delta > 0 ? '+' + delta : String(delta)) + ' LP';
  var promo = rk.promoted ? '<div><span class="rr-promo">⬆ 晋级 ' + esc(after2.tier || '') + '！</span></div>' : (rk.demoted ? '<div><span class="rr-demo">⬇ 掉到 ' + esc(after2.tier || '') + '</span></div>' : '');
  var next2 = rk.next ? '<div class="rr-next">下一局：胜 <b>+' + num(rk.next.win, 0) + '</b> / 负 <b>' + num(rk.next.loss, 0) + '</b> LP</div>' : '';
  var hidden = (rk.hidden && rk.hidden.hint) ? '<div class="rr-next">🧠 ' + esc(rk.hidden.hint) + '</div>' : '';
  return '<div class="res-ranked"><div class="rr-main">⚔ 排位 ' + deltaTxt + ' → <b>' + esc(after2.tier || '') + ' ' + num(after2.lp, 0) + '</b>' + esc(streakTxt) + '</div>' +
    '<div class="rr-sub">（' + esc(before.tier || '') + ' ' + num(before.lp, 0) + ' → ' + esc(after2.tier || '') + ' ' + num(after2.lp, 0) + '） · 击杀 ' + num(rk.kills, 0) + ' · 伤害 ' + Math.round(num(rk.damage, 0)) + ' · 匹配 ' + esc(rk.match_tier || '') + '局</div>' + promo + next2 + hidden + '</div>';
}
function metaFromRankedLobby(lobby){
  var out = [], seq = 0;
  var a = (lobby && Array.isArray(lobby.a)) ? lobby.a : [];
  var b = (lobby && Array.isArray(lobby.b)) ? lobby.b : [];
  a.forEach(function(s, slot){
    var isP = !!(s && (s.player || s.bot === PLAYER_ID));
    var bot = (!isP && s) ? getBot(s.bot) : null;
    out.push({
      idx: seq++, team: 0, slot: slot,
      name: isP ? ((s && s.name) || playerName() || '玩家') : ((s && s.name) || (bot && bot.name) || (s && s.bot) || '?'),
      tag: isP ? '玩家' : ((s && s.tier) ? (s.tier + '段') : ((bot && bot.tag) || '')),
      color: (s && s.color) || (isP ? PLAYER_COLOR : ((bot && bot.color) || POS_PALETTE[seq % POS_PALETTE.length])),
      is_player: isP, id: (s && s.bot) || (isP ? PLAYER_ID : '')
    });
  });
  b.forEach(function(s, slot){
    var bot = s ? getBot(s.bot) : null;
    out.push({
      idx: seq++, team: 1, slot: slot,
      name: (s && s.name) || (bot && bot.name) || (s && s.bot) || '?',
      tag: (s && s.tier) ? (s.tier + '段') : ((bot && bot.tag) || ''),
      color: (s && s.color) || (bot && bot.color) || POS_PALETTE[seq % POS_PALETTE.length],
      is_player: false, id: (s && s.bot) || ''
    });
  });
  return out;
}
async function startRanked(opts){
  if(!$('peakNotice').hidden){toast('请用启动.bat 打开新版服务',true);return false}
  opts = opts || {};
  var name = playerName();
  if (!name) {
    toast('排位需要先输入玩家名', true);
    openPlayerDialog();
    return false;
  }
  if (state.busy === 'match' || state.busy === 'live' || state.busy === 'tournament') {
    toast('当前有对局/任务进行中，请稍候', true);
    return false;
  }
  var tl = null;
  if (opts.timeLimit != null) {
    tl = Number(opts.timeLimit);
    if (!isFinite(tl)) tl = null;
    else tl = Math.max(10, Math.min(180, tl));
  }
  state.rankedTestTL = tl;
  var rdlg = $('rankDlg');
  if (rdlg && rdlg.open) { try { rdlg.close(); } catch (e) {} }
  hideOverlay();
  clearLive();
  state.busy = 'live';
  syncStatusUI();
  try {
    var st = await getJSON('/api/ranked?name=' + encodeURIComponent(name), 15000);
    if (!st || st.ok === false || !st.ranked || !st.lobby) throw new Error((st && st.error) || '排位状态读取失败');
    state.ranked = st;
    state.rankedName = name;
    updatePlayerBtn();
    var lb = st.lobby;
    var lineup = {
      a: (lb.a || []).map(function(x){ return x.bot; }),
      b: (lb.b || []).map(function(x){ return x.bot; }),
      hasPlayer: true
    };
    state.busy = null;
    await startLive(lineup, { ranked: true, name: name, seed: lb.seed, timeLimit: tl, lobby: lb });
    return true;
  } catch (err) {
    state.busy = null;
    setLoading(false);
    toast('排位启动失败：' + ((err && err.message) || String(err)), true);
    restoreAfterFailure();
    return false;
  }
}
function renderRankDlg(){
  var body = $('rankBody'), sub = $('rankSub');
  var startBtn = $('rankStartBtn'), resetBtn = $('rankResetBtn');
  var loading = !!state.rankedLoading;
  var name = playerName();
  var hasData = !!(state.ranked && state.ranked.ranked && state.ranked.name === name);
  var canAct = !loading && !state.rankedError && hasData;
  if (startBtn) {
    startBtn.disabled = !canAct;
    var stxt = loading ? '⏳ 读取排位…' : '⚔ 开始排位';
    if (startBtn.textContent !== stxt) startBtn.textContent = stxt;
  }
  if (resetBtn) resetBtn.disabled = !canAct;
  var subSize = sizeMeta((state.ranked && state.ranked.lobby && state.ranked.lobby.size) || 'medium') || sizeMeta('medium');
  if (sub) sub.textContent = (name ? ('玩家：' + name + ' · ') : '') + '5v5 · 玩家 + 4 AI vs 5 AI · 地图按段位自动（本局 ' + subSize.label + '） / 钢墙 50% / 战术重炮 / 90 秒';
  if (!body) return;
  if (loading) {
    body.innerHTML = '<div class="rankd-loading"><div class="spinner"></div><div><b>读取排位数据…</b><small>正在获取段位、LP、隐藏分与下一局匹配…</small></div></div>';
    return;
  }
  if (state.rankedError) {
    body.innerHTML = '<div class="rankd-error">❌ 排位数据加载失败：' + esc(state.rankedError) + '<br><button class="btn ghost" type="button" id="rankRetry">↻ 重试</button></div>';
    return;
  }
  if (!hasData) {
    body.innerHTML = '<div class="rankd-loading"><div class="spinner"></div><div><b>读取排位数据…</b></div></div>';
    return;
  }
  var d = state.ranked, rk = d.ranked, lb = d.lobby || {}, ladder = Array.isArray(d.ladder) ? d.ladder : [], rules = d.rules || {};
  var tier = rk.tier || '定位中';
  var isPlacement = tier === '定位中' || num(rk.placement_left, 0) > 0;
  var tc = rankTierColor(tier);
  var icon = rankTierIcon(tier);
  var total = num(rk.placement_total, rules.placement_games || 5) || 5;
  var prs = Array.isArray(rk.placement_results) ? rk.placement_results : [];
  var html = '<div class="rank-cols"><div class="rk-left">';
  // 1) 顶部段位卡
  html += '<div class="rk-tier" style="--tc:' + esc(tc) + '"><div class="rk-tier-top"><div class="rk-badge">' + icon + '</div><div class="rk-tinfo"><div class="rk-tname"><b>' + esc(isPlacement ? '定位中' : tier) + '</b>';
  if (isPlacement) {
    html += '<span class="rk-lp">剩 ' + num(rk.placement_left, 0) + ' 场</span></div><div class="rk-tsub">已完成 ' + prs.length + ' / ' + total + ' 场定位赛 · 最高定到 ' + esc(rankRuleMaxTier()) + ' · 不计 LP，按胜场 + 场均表现定级</div></div></div>';
    html += '<div class="rk-prog"><i style="width:' + (total ? Math.round(prs.length / total * 100) : 0) + '%"></i></div><div class="rk-plabels"><span>已定级 <b>' + prs.length + '</b> / ' + total + ' 场</span><span>完成 ' + total + ' 场后出初始段位</span></div>';
    html += '<div class="rk-slots">';
    for (var si = 0; si < total; si++) {
      var pr = prs[si];
      if (pr) {
        var rcls = pr.win ? 'win' : (pr.draw ? 'draw' : 'lose');
        html += '<span class="rk-slot ' + rcls + '">' + (pr.win ? '胜' : (pr.draw ? '平' : '负')) + '</span>';
      } else if (si === prs.length) {
        html += '<span class="rk-slot cur">待定</span>';
      } else {
        html += '<span class="rk-slot">待定</span>';
      }
    }
    html += '</div><div class="rk-thint">定位赛 ' + total + ' 场 · 最高定到 ' + esc(rankRuleMaxTier()) + ' · 不计 LP，按胜场 + 场均表现定级（5 胜→铂金；4 胜看场均；3 胜/2 胜看表现）。</div>';
  } else {
    var nextName = '';
    for (var li = 0; li < ladder.length; li++) if (ladder[li].floor === rk.tier_next) nextName = ladder[li].tier;
    var isTop = rk.tier_next == null;
    html += '<span class="rk-lp">' + esc(tier) + ' · ' + num(rk.lp, 0) + ' LP</span></div><div class="rk-tsub">' + (isTop ? '巅峰 · 已达最高段位（' + num(rk.lp, 0) + '+ LP）' : ('下一档 ' + esc(nextName) + ' ' + num(rk.tier_next, 0) + ' · 还差 ' + Math.max(0, num(rk.tier_next, 0) - num(rk.lp, 0)) + ' LP')) + ' · 历史最高 ' + esc(rk.peak_tier || '') + ' ' + num(rk.peak_lp, 0) + ' LP</div></div></div>';
    html += '<div class="rk-prog"><i style="width:' + clamp(num(rk.progress, 0), 0, 100).toFixed(1) + '%"></i></div><div class="rk-plabels"><span>' + esc(tier) + ' <b>' + num(rk.tier_floor, 0) + '</b></span><span>' + (isTop ? '巅峰 <b>' + num(rk.lp, 0) + '</b>' : ('下一档 ' + esc(nextName) + ' <b>' + num(rk.tier_next, 0) + '</b>')) + '</span></div>';
  }
  html += '</div>';
  // 2) 战绩行
  var wr = num(rk.games, 0) ? (num(rk.wins, 0) / num(rk.games, 0) * 100) : null;
  var curStreak = num(rk.win_streak, 0) > 0 ? ('🔥 ' + rk.win_streak + ' 连胜') : (num(rk.loss_streak, 0) > 0 ? ('❄ ' + rk.loss_streak + ' 连败') : '—');
  html += '<div class="rk-stats">' +
    rankStat('场次', num(rk.games, 0), '') +
    rankStat('胜', num(rk.wins, 0), 'win') +
    rankStat('负', num(rk.losses, 0), 'lose') +
    rankStat('平', num(rk.draws, 0), '') +
    rankStat('胜率', wr == null ? '—' : wr.toFixed(1) + '%', '') +
    rankStat('当前连胜/连败', curStreak, num(rk.win_streak, 0) > 0 ? 'streak' : '') +
    rankStat('最高连胜', '🔥 ' + num(rk.best_win_streak, 0), '') +
    rankStat('历史最高段位', (rk.peak_tier || '青铜') + ' ' + num(rk.peak_lp, 0) + 'LP', '') +
  '</div>';
  // 3) 下一局匹配预览（核心）
  var matchTier = lb.tier || '青铜';
  var mtc = rankTierColor(matchTier);
  var plGame = lb.game != null ? lb.game : Math.min(total, prs.length + 1);
  var plTotal = lb.total != null ? lb.total : total;
  html += '<div class="rk-card"><h4>🎯 下一局预览 <small>' + (lb.placement ? ('定位赛第 ' + plGame + '/' + plTotal + ' 场') : '按段位 + 连胜偏移匹配') + '</small></h4>';
  html += '<div class="rk-prev-head"><b>下一局：' + esc(matchTier) + '局</b><span class="rk-comp" style="color:' + esc(mtc) + '">构成：' + esc(formatRankComp(lb.comp, matchTier)) + '</span>' + (lb.streak_tag ? '<span class="rk-streak">🔥 ' + esc(lb.streak_tag) + '</span>' : '') + (lb.offset ? '<span class="rk-comp">偏移 ' + (lb.offset > 0 ? '+' : '') + num(lb.offset, 0) + ' 档</span>' : '') + '</div>';
  var sm = sizeMeta(lb.size || 'medium');
  var mapTxt = sm ? (sm.label + '（' + sm.id + '）') : ('地图 ' + (lb.size || 'medium'));
  var steelTxt = lb.steel === 0 ? '无钢墙' : ('钢墙 ' + num(lb.steel, 50) + '%');
  html += '<div class="rk-prev-meta">本局：' + esc(mapTxt) + ' · 地图按段位自动 · ' + esc(steelTxt) + ' · ' + (lb.tactical ? '战术重炮' : '经典速射') + ' · ' + num(lb.time_limit, 90) + ' 秒 · 玩家 + 4 AI 队友 vs 5 AI</div>';
  var aList = Array.isArray(lb.a) ? lb.a : [], bList = Array.isArray(lb.b) ? lb.b : [];
  html += '<div class="rk-teams"><div class="rk-team-row"><span class="rk-team-lab"><b>A 队</b> · 你 + ' + Math.max(0, aList.length - 1) + ' AI</span><span class="rk-players">' + aList.map(rankLobbyPlayerChip).join('') + '</span></div>' +
    '<div class="rk-team-row"><span class="rk-team-lab opp"><b>B 队</b> · ' + bList.length + ' AI 对手</span><span class="rk-players">' + bList.map(rankLobbyPlayerChip).join('') + '</span></div></div>';
  if (lb.placement) {
    html += '<div class="rk-next-line">⚔ <span class="rk-pl">定位赛第 ' + plGame + '/' + plTotal + ' 场 · 本局不计 LP</span><span style="color:#93a7bd">定级后按表现给初始段位（最高 ' + esc(rankRuleMaxTier()) + '）</span></div>';
  } else {
    var nx = rk.next || lb.next;
    html += '<div class="rk-next-line">' + (nx ? ('预期：<span class="rk-win">胜 +' + num(nx.win, 0) + ' LP</span> / <span class="rk-loss">负 ' + num(nx.loss, 0) + ' LP</span>') : '') + (lb.streak_tag ? ' <span style="color:#93a7bd">· 连胜/连败偏移已计入匹配</span>' : '') + '</div>';
  }
  if (rk.hidden && rk.hidden.hint) html += '<div class="rk-hidden">🧠 隐藏分：' + esc(rk.hidden.hint) + (rk.hidden.gap != null ? ('（隐藏分差 ' + (rk.hidden.gap > 0 ? '+' : '') + num(rk.hidden.gap, 0) + '）') : '') + '</div>';
  html += '</div>';
  // 7) 最近排位战绩
  var hist = Array.isArray(rk.history) ? rk.history.slice(0, 10) : [];
  html += '<div class="rk-card"><h4>🕘 最近排位战绩 <small>' + hist.length + ' / 10 条 · 最新在前</small></h4>';
  if (!hist.length) {
    html += '<div class="pl-empty">还没有排位记录：点下方「⚔ 开始排位」打第一场。</div>';
  } else {
    html += '<div class="rk-hist">';
    hist.forEach(function(h){
      var tag = h.win ? '胜' : (h.draw ? '平' : '负');
      var cls = h.win ? 'win' : (h.draw ? 'draw' : 'lose');
      var delta = num(h.delta, 0);
      var isPl = !!h.placement;
      var donePl = !!h.placement_done;
      var deltaCls = delta > 0 ? ' up' : (delta < 0 ? ' down' : '');
      var tierTxt = isPl ? (donePl ? (h.tier || h.tier_after || '') : '定位中') : (h.tier || h.tier_after || '定位中');
      var deltaTxt = isPl ? '0 LP' : ((delta > 0 ? '+' : '') + delta + ' LP');
      var lpChg = isPl ? (donePl ? ('定级 ' + tierTxt + ' · LP ' + num(h.lp_after, 0)) : '定位赛 · 不计 LP') : ((h.lp_before != null ? num(h.lp_before, 0) : '—') + ' → ' + num(h.lp_after, 0) + ' LP');
      var stTxt = num(h.streak, 0) > 0 ? ('🔥 ' + h.streak + ' 连胜') : (num(h.streak, 0) < 0 ? ('❄ ' + (-h.streak) + ' 连败') : '');
      var promo = h.promoted ? '<em class="rk-promo">⬆ 晋级</em>' : (h.demoted ? '<em class="rk-demo">⬇ 降级</em>' : '');
      html += '<div class="rk-rec"><span class="pl-tag ' + cls + '">' + tag + '</span><div class="rk-mid"><div class="rk-l1"><b style="color:' + esc(rankTierColor(tierTxt)) + '">' + esc(tierTxt) + '</b><span style="color:#8ea3ba">· 匹配 ' + esc(h.match_tier || '—') + '局</span>' + promo + '</div><div class="rk-l2">击杀 ' + num(h.kills, 0) + ' · 伤害 ' + Math.round(num(h.damage, 0)) + (stTxt ? ' · ' + stTxt : '') + ' · ' + esc(fmtStamp(h.t)) + '</div></div><div class="rk-right"><div class="rk-delta' + deltaCls + '">' + esc(deltaTxt) + '</div><div class="rk-lpchg">' + esc(lpChg) + '</div></div></div>';
    });
    html += '</div>';
  }
  html += '</div></div>';
// 右列：段位一览（v18：排位模拟 LP 排序 + 固定名额定段）+ 规则；AI 池人数实时读后端 ladder
  html += '<div class="rk-right"><div class="rk-card"><h4>🏅 段位一览（含巅峰） <small>' + ladder.length + ' 档 · LP / AI 池 / 本档匹配构成</small></h4><table class="rk-ladder"><thead><tr><th>段位</th><th>LP 区间</th><th style="text-align:center">AI 池</th><th>本档匹配构成</th></tr></thead><tbody>';
  ladder.forEach(function(row){
    var col = row.color || rankTierColor(row.tier);
    var meCls = (!isPlacement && row.tier === tier) ? ' class="me"' : '';
    html += '<tr' + meCls + '><td><span class="rkl-tier" style="color:' + esc(col) + '"><i style="background:' + esc(col) + ';color:' + esc(col) + '"></i>' + esc(row.tier) + '</span></td><td class="rkl-range">' + esc(rankTierRange(row)) + ' LP</td><td class="rkl-pool">' + num(row.pool, 0) + ' 人</td><td class="rkl-comp">' + esc(formatRankComp(row.comp, row.tier) + mixHint(row.tier)) + '</td></tr>';
  });
  html += '</tbody></table>';
  var rt = rules || {};
  var rulesTxt = '新定级隐藏分领先 → 首局 +30/-10；输 ' + num(rt.loss_penalty_from, 4) + ' 把起加速扣隐藏分、' + num(rt.loss_penalty_deep, 10) + ' 连败重扣（低于这个水平）；每局 ±' + Math.round(num(rt.base, 20)) + ' 上下收敛到平衡；' + num(rt.win_streak_1, 4) + ' 连胜匹配 +1 档、' + num(rt.win_streak_2, 10) + ' 连胜 +2 档、' + num(rt.loss_streak_down, 10) + ' 连败 -1 档；定位赛 ' + num(rt.placement_games, 5) + ' 场最高' + (rt.max_placement_tier || '铂金') + '；大师及以上不跨档跳局。大师局 10% 混入 1 位王者，王者局 20% 混入 1 位巅峰，巅峰局 10% 混入 1 位王者。巅峰 AI 限 3 个算法，同档不足时循环使用。';
  var poolTxt = ladder.map(function(row){ return row.tier + ' ' + num(row.pool, 0); }).join(' / ');
  var poolTotal = 0;
  ladder.forEach(function(row){ poolTotal += num(row.pool, 0); });
  var rankMapNote = rankTierMapLine(lb, rules);
  var rankMapRuleTxt = rankMapNote.indexOf('地图按段位：') === 0 ? rankMapNote.slice('地图按段位：'.length) : rankMapNote;
  html += '<div class="rk-rules-note"><b>规则：</b>' + esc(rulesTxt) +
    '<br><b>排位 AI 池：</b>当前 ' + poolTotal + ' 台 · ' + esc(poolTxt) +
    '。'+esc(state.rankNote||RANK_DEFAULT_NOTE) +
    '；隐藏分差决定每局 ±10~32 LP，赢多输少会向上收敛。<br><b>地图按段位：</b>' + esc(rankMapRuleTxt) +
    '<br><b>💰 5v5 歼灭赏金制：</b>' + esc(bountyRuleText().replace(/^.*?赏金制[：:]\s*/, '')) +
    '<br>' + esc(tacticsNoteText()) + '</div>';
  html += '</div></div></div>';
  body.innerHTML = html;
}
function openRankDlg(){
  if (rankedLockInfo()) { toast('排位对局进行中，请先结束本局', true); return; }
  var dlg = $('rankDlg');
  if (!dlg || !dlg.showModal) return;
  if (!playerName()) {
    toast('排位需要先输入玩家名', true);
    openPlayerDialog();
    return;
  }
  if (state.ranked && state.ranked.name !== playerName()) state.ranked = null;
  state.rankedLoading = true;
  state.rankedError = '';
  renderRankDlg();
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  loadRanked();
}
function closeRankDlg(){
  var dlg = $('rankDlg');
  rankReqSeq++;
  state.rankedLoading = false;
  if (dlg && dlg.open) dlg.close();
}
function onRankDlgClose(){
  rankReqSeq++;
  state.rankedLoading = false;
}
async function loadRanked(){
  var name = playerName();
  if (!name) return null;
  var seq = ++rankReqSeq;
  state.rankedLoading = true;
  state.rankedError = '';
  renderRankDlg();
  try {
    var res = await getJSON('/api/ranked?name=' + encodeURIComponent(name), 15000);
    if (seq !== rankReqSeq) return null;
    if (!res || res.ok === false || !res.ranked || !res.lobby) throw new Error((res && res.error) || '排位数据读取失败');
    state.ranked = res;
    state.rankedName = name;
    state.rankedLoading = false;
    state.rankedError = '';
    updatePlayerBtn();
    renderRankDlg();
    return res;
  } catch (err) {
    if (seq !== rankReqSeq) return null;
    state.rankedLoading = false;
    state.rankedError = (err && err.message) ? err.message : String(err);
    renderRankDlg();
    return null;
  }
}
async function refreshRanked(nameArg){
  var name = nameArg || playerName();
  if (!name) return null;
  var seq = ++rankReqSeq;
  try {
    var res = await getJSON('/api/ranked?name=' + encodeURIComponent(name), 12000);
    if (seq !== rankReqSeq) return null;
    if (!res || res.ok === false || !res.ranked || !res.lobby) return null;
    if (name !== playerName()) return null;
    state.ranked = res;
    state.rankedName = name;
    state.rankedError = '';
    state.rankedLoading = false;
    updatePlayerBtn();
    var dlg = $('rankDlg');
    if (dlg && dlg.open) renderRankDlg();
    return res;
  } catch (e) { return null; }
}
async function resetRanked(){
  var name = playerName();
  if (!name) return;
  if (typeof confirm === 'function' && !confirm('确定重置玩家「' + name + '」的排位数据？将清空 LP、隐藏分与定位赛进度，回到定位赛 5 场 / 青铜重新开始（玩家总战绩不受影响）。')) return;
  state.rankedLoading = true;
  state.rankedError = '';
  renderRankDlg();
  var seq = ++rankReqSeq;
  try {
    var res = await postJSON('/api/ranked/reset', { name: name }, 15000);
    if (seq !== rankReqSeq) return;
    if (!res || res.ok === false || !res.ranked || !res.lobby) throw new Error((res && res.error) || '重置失败');
    state.ranked = res;
    state.rankedName = name;
    state.rankedLoading = false;
    state.rankedError = '';
    state.lastRanked = false;
    state.rankedTestTL = null;
    updatePlayerBtn();
    renderRankDlg();
    toast('已重置排位：回到定位赛 5 场 / 青铜');
  } catch (err) {
    if (seq !== rankReqSeq) return;
    state.rankedLoading = false;
    state.rankedError = (err && err.message) ? err.message : String(err);
    renderRankDlg();
    toast('重置排位失败：' + state.rankedError, true);
  }
}
function onRankDlgClick(e){
  var dlg = $('rankDlg');
  if (!dlg) return;
  var t = e && e.target;
  if (t === dlg) { closeRankDlg(); return; }
  if (!t || !t.closest) return;
  if (t.closest('[data-rank-close]')) { closeRankDlg(); return; }
  if (t.closest('#rankRetry')) { loadRanked(); return; }
  if (t.closest('#rankStartBtn')) { if (!state.rankedLoading) startRanked(); return; }
  if (t.closest('#rankResetBtn')) { if (!state.rankedLoading) resetRanked(); return; }
}

/* ---------- 排位局：左侧槽位替换为只读「本局排位阵容」并锁定入口 ---------- */
function rankedLockInfo(){
  var l = state.live;
  if (!l || !l.ranked || state.mode !== 'live') return null;
  if (!l.done) return l;
  if (state.overlayVisible && state.lastRanked) return l;
  return null;
}
function rankedRosterHTML(l){
  var rk = (l && l.ranked) || {};
  var a = Array.isArray(rk.a) ? rk.a : [], b = Array.isArray(rk.b) ? rk.b : [];
  if ((!a.length || !b.length) && l && Array.isArray(l.meta)) {
    a = l.meta.filter(function(m){ return m.team === 0; }).map(function(m){ return { bot: m.id, name: m.name, tier: String(m.tag || '').replace(/段$/, ''), player: !!m.is_player, color: m.color }; });
    b = l.meta.filter(function(m){ return m.team === 1; }).map(function(m){ return { bot: m.id, name: m.name, tier: String(m.tag || '').replace(/段$/, ''), color: m.color }; });
  }
  var title = rk.placement
    ? ('⚔ 排位局 · 定位赛 ' + (rk.game || 1) + '/' + (rk.total || 5) + ' · ' + (rk.tier || '青铜') + '局')
    : ('⚔ 排位局 · ' + (rk.tier || '') + '局');
  function teamBlock(label, arr, cls, prefix){
    var h = '<div class="rr-team"><div class="rr-team-head' + (cls === 'opp' ? ' opp' : '') + '">' + label + '</div>';
    arr.forEach(function(p, i){
      var isP = !!(p && (p.player || p.bot === PLAYER_ID));
      var col = (p && p.color) || (isP ? PLAYER_COLOR : '#8ea3ba');
      var tier = (p && p.tier) || (isP ? '定位中' : '');
      var tc = rankTierColor(tier);
      h += '<div class="rr-row' + (isP ? ' me' : '') + (cls === 'opp' ? ' opp' : '') + '"><span class="rr-slot">' + prefix + (i + 1) + '</span><i class="rr-dot" style="background:' + esc(col) + ';color:' + esc(col) + '"></i><b class="rr-name">' + esc((p && p.name) || (p && p.bot) || '?') + '</b>' + (isP ? '<em class="rk-you">你</em>' : '') + (tier ? '<em class="rr-tier" style="color:' + esc(tc) + '">' + esc(tier) + '</em>' : '') + '</div>';
    });
    h += '</div>';
    return h;
  }
  return '<div class="rr-note"><b>' + esc(title) + (rk.streak_tag ? ' · 🔥 ' + esc(rk.streak_tag) : '') + '</b><span>本局阵容由排位匹配决定 · 左侧普通槽位 / 预设本局不生效，对局结束后自动恢复</span></div>' +
    teamBlock('A 队 · 玩家 + ' + Math.max(0, a.length - 1) + ' AI 队友', a, 'ally', 'A') +
    teamBlock('B 队 · ' + b.length + ' AI 对手', b, 'opp', 'B') +
    '<div class="rr-tip">⚔ 排位对局进行中：开始对局 / 随机开打 / 预设 / 循环赛 / 世界赛 已临时禁用；可用「■ 结束本局」提前结算。</div>';
}
function syncRankedLockUI(){
  var l = rankedLockInfo();
  var sig = l ? ('1|' + l.id + '|' + (l.ranked ? (l.ranked.placement ? ('p' + (l.ranked.game || 1)) : ('n' + (l.ranked.tier || ''))) : '') + '|' + (state.overlayVisible ? 1 : 0)) : '0';
  if (uiCache.rankedLock === sig) return;
  var was = uiCache.rankedLock;
  uiCache.rankedLock = sig;
  if (els.config) els.config.classList.toggle('ranked-lock', !!l);
  if (els.rankedRoster) {
    els.rankedRoster.hidden = !l;
    if (l) els.rankedRoster.innerHTML = rankedRosterHTML(l);
    else els.rankedRoster.innerHTML = '';
  }
  if (els.config) {
    var ctrls = els.config.querySelectorAll('.presets button, .mapsize button, .mapsize input, .slots select, .slots button, .count-row button');
    for (var i = 0; i < ctrls.length; i++) { if (ctrls[i].disabled !== !!l) ctrls[i].disabled = !!l; }
  }
  if (was !== undefined && l === null) updatePlayerBtn();
  if (l && els.btnRank) els.btnRank.title = '排位对局进行中，请先结束本局';
}

/* ======================================================================
 * 9. 对局入口
 * ==================================================================== */
function scheduleBotsRetry(delay){
  if (botsRetryTimer) clearTimeout(botsRetryTimer);
  botsRetryTimer = setTimeout(function(){
    botsRetryTimer = 0;
    if (state.busy === 'match' || state.busy === 'live' || state.busy === 'tournament' ||
        (state.mode === 'live' && state.live && !state.live.done)) {
      scheduleBotsRetry(1500);
      return;
    }
    refreshBots(false, true);
  }, delay);
  syncStatusUI();
}
function maybeAutoRefreshBots(){
  if (state.busy === 'match' || state.busy === 'live' || state.busy === 'tournament') return;
  if (state.mode === 'live' && state.live && !state.live.done) return;
  var bad = !state.bots.length || !state.botsLoaded || botsFailedCount() > 0;
  if (!bad) return;
  var now = Date.now();
  if (now - lastAutoBotsAt < 1500) return;
  lastAutoBotsAt = now;
  botsRetryCount = 0;
  refreshBots(false, true);
}
async function refreshBots(userAction, auto){
  if (botsRetryTimer) { clearTimeout(botsRetryTimer); botsRetryTimer = 0; }
  var seq = ++botsReqSeq;
  var hadLoadedBefore = state.botsLoaded;
  var hadError = !!state.botsError;
  var hadFailedBefore = botsFailedCount() > 0;
  try {
    var res = await getJSON('/api/bots', 20000);
    if (seq !== botsReqSeq) return;
    if (!res || res.ok === false) throw new Error((res && res.error) || '扫描算法失败');
    var list = Array.isArray(res.bots) ? res.bots : [];
    state.bots = list;
    state.botsLoaded = true;
    state.botsError = '';
    repairSlots();
    renderConfig();
    updateIdlePreviewHud();
    try { refreshTierMapState(); } catch (eTierBots) {}
    var failed = botsFailedCount();
    if (failed > 0) {
      // bot 文件可能正在被热更新：自动重试几次，期间仍展示可用算法
      if (botsRetryCount < BOTS_RETRY_DELAYS.length) {
        botsRetryCount++;
        scheduleBotsRetry(BOTS_RETRY_DELAYS[botsRetryCount - 1]);
        if (!auto || botsRetryCount === 1) toast('有 ' + failed + ' 个算法加载失败，正在自动重试（' + botsRetryCount + '/' + BOTS_RETRY_DELAYS.length + '）…', true);
      } else {
        botsRetryCount = 0;
        toast('仍有 ' + failed + ' 个算法加载失败；修复后请点「重新扫描算法」', true);
      }
      syncStatusUI();
      return;
    }
    botsRetryCount = 0;
    syncStatusUI();
    if (hadError || hadFailedBefore || (hadLoadedBefore && !list.length)) {
      if (list.length) toast('算法库已恢复：' + list.length + ' 个算法就绪');
      else toast('算法库仍为空：请把 .py 放进 bots/ 后点「重新扫描算法」', true);
    } else if (userAction) {
      if (list.length) toast('已重新扫描：发现 ' + list.length + ' 个算法');
      else toast('扫描完成，但 bots/ 里没有可用算法', true);
    }
  } catch (err) {
    if (seq !== botsReqSeq) return;
    var msg = (err && err.message) ? err.message : String(err);
    state.botsError = msg;
    if (!state.bots.length) {
      state.botsLoaded = false;
      repairSlots();
      renderConfig();
    }
    updateIdlePreviewHud();
    var canRetry = (!state.bots.length || botsFailedCount() > 0) && botsRetryCount < BOTS_RETRY_DELAYS.length;
    if (canRetry) {
      botsRetryCount++;
      scheduleBotsRetry(BOTS_RETRY_DELAYS[botsRetryCount - 1]);
      if (botsRetryCount === 1) toast('算法列表加载失败：' + msg + '，正在自动重试…', true);
      syncStatusUI();
      return;
    }
    botsRetryCount = 0;
    syncStatusUI();
    if (!state.bots.length) toast('算法列表加载失败：' + msg + '；请确认服务已启动后点「重新扫描算法」', true);
    else toast('算法列表刷新失败：' + msg + '（继续使用现有 ' + state.bots.length + ' 个算法）', true);
  }
}
function startFight(){
  if (rankedLockInfo()) { toast('排位对局进行中，请先结束本局', true); return; }
  if (state.busy === 'match' || state.busy === 'live' || state.busy === 'tournament') {
    if (state.busy === 'tournament') toast('循环赛进行中，稍候再开…');
    return;
  }
  var info = lineupInfo();
  if (!info.ok) {
    toast(info.error || '阵容不可用', true);
    // 算法失败/失效时顺手重新扫描一次，自愈后可直接再点开始
    if (/加载失败|不存在|算法库/.test(info.error || '')) { botsRetryCount = 0; refreshBots(false, true); }
    return;
  }
  var lineup = { a: info.a, b: info.b, hasPlayer: info.hasPlayer };
  if (lineup.hasPlayer && !playerName()) toast('未登录玩家名，本局不计入战绩（右上角 👤 可登录）');
  hideOverlay();
  clearLive();
  if (lineup.hasPlayer) startLive(lineup);
  else startReplayMatch(lineup);
  syncStatusUI();
}

/* ======================================================================
 * 10. 循环赛
 * ==================================================================== */
function renderBoard(res){
  if (!res) return;
  var standings = Array.isArray(res.standings) ? res.standings : [];
  var tm = state.tourMeta || {};
  var mpp = res.matches_per_pair != null ? res.matches_per_pair : (tm.mpp != null ? tm.mpp : '?');
  var tl = (res.static_degraded && res.time_cap != null) ? res.time_cap : (tm.tl != null ? tm.tl : (els.tourTime && els.tourTime.value ? els.tourTime.value : '?'));
  var staticNote = res.static_note ? (' · ' + res.static_note) : '';
  if (els.boardNote) {
    if (standings.length) {
      els.boardNote.textContent = '共 ' + standings.length + ' 台坦克 · 每对 ' + mpp + ' 场（先后手轮换）· 胜 3 / 平 1 / 负 0 · 单局 ' +
        tl + 's · 总用时 ' + (res.elapsed != null ? res.elapsed : '?') + ' 秒' +
        (res.seed != null ? ' · 种子 #' + res.seed : '') + staticNote;
    } else {
      els.boardNote.textContent = '没有可参赛的算法。';
    }
  }
  if (!els.boardBody) return;
  if (!standings.length) {
    els.boardBody.innerHTML = '<div class="board-empty">暂无战绩：算法库为空，或全部算法加载失败。</div>';
    return;
  }
  var rows = standings.map(function(row){
    var diff = num(row.hp_for, 0) - num(row.hp_against, 0);
    var rank = row.rank != null ? row.rank : 0;
    var medal = rank === 1 ? '🥇' : (rank === 2 ? '🥈' : (rank === 3 ? '🥉' : ''));
    var cls = rank >= 1 && rank <= 3 ? ' class="top' + rank + '"' : '';
    return '<tr' + cls + '>' +
      '<td class="rank">' + (medal ? '<span class="medal">' + medal + '</span>' : '') + '<span class="rno">' + rank + '</span></td>' +
      '<td><span class="tname"><span class="dot" style="background:' + esc(row.color || '#888') + ';color:' + esc(row.color || '#888') + '"></span>' + esc(row.name || row.id || '?') + '</span></td>' +
      '<td><span class="tag">' + esc(row.tag || '—') + '</span></td>' +
      '<td class="num">' + num(row.games, 0) + '</td>' +
      '<td class="num win">' + num(row.wins, 0) + '</td>' +
      '<td class="num draw">' + num(row.draws, 0) + '</td>' +
      '<td class="num lose">' + num(row.losses, 0) + '</td>' +
      '<td class="num pts">' + num(row.points, 0) + '</td>' +
      '<td class="num">' + (diff >= 0 ? '+' : '') + diff.toFixed(0) + '</td>' +
    '</tr>';
  }).join('');
  els.boardBody.innerHTML = '<table class="tour"><thead><tr><th>#</th><th>坦克</th><th>侧重</th><th class="num">场次</th><th class="num">胜</th><th class="num">平</th><th class="num">负</th><th class="num">积分</th><th class="num">血量差</th></tr></thead><tbody>' + rows + '</tbody></table>';
}
async function runTournament(){
  if (rankedLockInfo()) { toast('排位对局进行中，请先结束本局', true); return; }
  if (state.busy) {
    if (state.busy === 'tournament') toast('循环赛正在进行中，请稍候…');
    return;
  }
  if (state.mode === 'live' && state.live && !state.live.done) {
    toast('请先结束实时对局，再开循环赛');
    return;
  }
  if (!state.bots.length) {
    toast('算法库为空，无法开赛', true);
    return;
  }
  var mpp = 3, tl = 45;
  if (els.tourMpp) { var m1 = parseInt(els.tourMpp.value, 10); if (isFinite(m1)) mpp = clamp(m1, 1, 4); }
  if (els.tourTime) { var m2 = parseFloat(els.tourTime.value); if (isFinite(m2)) tl = clamp(m2, 10, 60); }
  var n = state.bots.length;
  var totalGames = Math.max(0, n * (n - 1) / 2) * mpp;
  state.tourMeta = { mpp: mpp, tl: tl };
  state.busy = 'tournament';
  syncStatusUI();
  if (els.board) els.board.hidden = false;
  if (els.boardNote) {
    els.boardNote.textContent = '循环赛进行中… 共 ' + n + ' 台 · 每对 ' + mpp + ' 场 · 单局 ' + tl + 's · 预计 ' + totalGames + ' 场，请稍候';
  }
  if (els.boardBody) els.boardBody.innerHTML = '<div class="board-loading"><span class="spinner small"></span> AI 正在两两厮杀，结算后自动刷新积分榜…</div>';
  if (els.board && els.board.scrollIntoView) {
    try { els.board.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {}
  }
  toast('循环赛开打：预计 ' + totalGames + ' 场，请稍候…');
  try {
    var res = await postJSON('/api/tournament', { matches_per_pair: mpp, time_limit: tl }, 300000);
    if (!res || res.ok === false) throw new Error((res && res.error) || '循环赛失败');
    state.tour = res;
    renderBoard(res);
    var top = res.standings && res.standings.length ? res.standings[0] : null;
    toast('循环赛结束：' + (top ? top.name + ' 登顶' : '已完成') + ' · 用时 ' + (res.elapsed != null ? res.elapsed : '?') + ' 秒');
  } catch (err) {
    var msg = (err && err.message) ? err.message : String(err);
    if (els.boardBody) els.boardBody.innerHTML = '<div class="board-empty">循环赛失败：' + esc(msg) + '</div>';
    if (els.boardNote) els.boardNote.textContent = '循环赛未能完成：' + msg;
    toast('循环赛失败：' + msg, true);
  } finally {
    state.busy = null;
    syncStatusUI();
  }
}

/* ======================================================================
 * 11. 绘制：底图 / 地块
 * ==================================================================== */
var layerCache = { key: '', canvas: null, ctx: null };
function ensureMapLayer(grid, mapKey){
  var key = String(mapKey || 'map') + '|' + ARENA_W + 'x' + ARENA_H;
  if (layerCache.key === key && layerCache.canvas && layerCache.canvas.width === ARENA_W && layerCache.canvas.height === ARENA_H) return layerCache.canvas;
  var off = layerCache.canvas;
  if (!off) {
    off = document.createElement('canvas');
    layerCache.canvas = off;
    layerCache.ctx = off.getContext ? off.getContext('2d') : null;
  }
  var g = layerCache.ctx;
  if (!g) return null;
  if (off.width !== ARENA_W || off.height !== ARENA_H) {
    off.width = ARENA_W;
    off.height = ARENA_H;
  }
  try { g.setTransform(1, 0, 0, 1, 0, 0); } catch (e) {}
  // 同一地图只有砖墙会变化，拖动回放时也能反向恢复。
  var epoch = key.split(':')[0] + '|' + ARENA_W + 'x' + ARENA_H;
  if (grid && layerCache.epoch === epoch && layerCache.tiles) {
    for (var i=0;i<grid.length;i++) {
      if (grid[i]===layerCache.tiles[i]) continue;
      var x=(i%COLS)*TILE, y=Math.floor(i/COLS)*TILE;
      g.drawImage(layerCache.floor,x,y,TILE,TILE,x,y,TILE,TILE);
      if (grid[i]===T_BRICK) drawBrickTile(g,x,y);
    }
  } else {
    drawFloorAndWalls(g, grid);
  }
  layerCache.epoch=epoch;
  layerCache.tiles=grid && grid.slice();
  layerCache.key = key;
  return off;
}
function drawFloorAndWalls(g, grid){
  g.clearRect(0, 0, ARENA_W, ARENA_H);
  var bg = g.createLinearGradient(0, 0, ARENA_W, ARENA_H);
  bg.addColorStop(0, '#0a1018');
  bg.addColorStop(0.5, '#0c1520');
  bg.addColorStop(1, '#080e15');
  g.fillStyle = bg;
  g.fillRect(0, 0, ARENA_W, ARENA_H);
  // 阵营出生区微光
  var gx0 = 80, gx1 = ARENA_W - 80, gy = ARENA_H / 2;
  var gr = 210;
  var lg = g.createRadialGradient(gx0, gy, 10, gx0, gy, gr);
  lg.addColorStop(0, 'rgba(255,184,77,.14)');
  lg.addColorStop(1, 'rgba(255,184,77,0)');
  g.fillStyle = lg;
  g.fillRect(0, gy - gr - 20, gx0 + gr, gr * 2 + 40);
  var rg = g.createRadialGradient(gx1, gy, 10, gx1, gy, gr);
  rg.addColorStop(0, 'rgba(77,184,255,.14)');
  rg.addColorStop(1, 'rgba(77,184,255,0)');
  g.fillStyle = rg;
  g.fillRect(gx1 - gr, gy - gr - 20, gr * 2 + 20, gr * 2 + 40);
  // 地格网格
  g.strokeStyle = 'rgba(110,150,200,.055)';
  g.lineWidth = 1;
  for (var c = 1; c < COLS; c++) {
    var xx = c * TILE + 0.5;
    g.beginPath(); g.moveTo(xx, 0); g.lineTo(xx, ARENA_H); g.stroke();
  }
  for (var r = 1; r < ROWS; r++) {
    var yy = r * TILE + 0.5;
    g.beginPath(); g.moveTo(0, yy); g.lineTo(ARENA_W, yy); g.stroke();
  }
  // 地板小标记
  for (var rr = 1; rr < ROWS - 1; rr++) {
    for (var cc = 1; cc < COLS - 1; cc++) {
      var idx = rr * COLS + cc;
      if (grid && grid[idx] !== T_EMPTY && grid[idx] !== T_GRASS) continue;
      var h = tileHash(cc, rr);
      if (h % 11 === 0) {
        var cx = cc * TILE + 16, cy = rr * TILE + 16;
        g.fillStyle = 'rgba(120,160,210,.10)';
        g.beginPath(); g.arc(cx, cy, 1.4, 0, TAU); g.fill();
        g.strokeStyle = 'rgba(120,160,210,.075)';
        g.lineWidth = 1;
        g.beginPath();
        g.moveTo(cx - 4, cy); g.lineTo(cx + 4, cy);
        g.moveTo(cx, cy - 4); g.lineTo(cx, cy + 4);
        g.stroke();
      }
    }
  }
  var floor = layerCache.floor || (layerCache.floor=document.createElement("canvas"));
  floor.width=ARENA_W; floor.height=ARENA_H;
  floor.getContext("2d").drawImage(g.canvas,0,0);
  // 砖墙 / 钢墙
  if (grid) {
    for (var br = 0; br < ROWS; br++) {
      var off = br * COLS;
      for (var bc = 0; bc < COLS; bc++) {
        var tt = grid[off + bc];
        if (tt === T_BRICK) drawBrickTile(g, bc * TILE, br * TILE);
        else if (tt === T_STEEL) drawSteelTile(g, bc * TILE, br * TILE);
        else if (COLS>=60 && tt===T_WATER) drawWaterTile(g,bc*TILE,br*TILE,0);
        else if (COLS>=60 && tt===T_GRASS) drawGrassTile(g,bc*TILE,br*TILE,0,false);
      }
    }
  }
  // 场地描边 + 四角强调
  g.strokeStyle = 'rgba(100,140,185,.32)';
  g.lineWidth = 2;
  g.strokeRect(1, 1, ARENA_W - 2, ARENA_H - 2);
  g.lineWidth = 2.5;
  g.strokeStyle = 'rgba(255,184,77,.58)';
  g.beginPath(); g.moveTo(4, 26); g.lineTo(4, 4); g.lineTo(26, 4); g.stroke();
  g.strokeStyle = 'rgba(77,184,255,.58)';
  g.beginPath(); g.moveTo(ARENA_W - 26, 4); g.lineTo(ARENA_W - 4, 4); g.lineTo(ARENA_W - 4, 26); g.stroke();
  g.strokeStyle = 'rgba(255,184,77,.32)';
  g.beginPath(); g.moveTo(4, ARENA_H - 26); g.lineTo(4, ARENA_H - 4); g.lineTo(26, ARENA_H - 4); g.stroke();
  g.strokeStyle = 'rgba(77,184,255,.32)';
  g.beginPath(); g.moveTo(ARENA_W - 26, ARENA_H - 4); g.lineTo(ARENA_W - 4, ARENA_H - 4); g.lineTo(ARENA_W - 4, ARENA_H - 26); g.stroke();
}
function drawTerrainTile(g, x, y, kind, time, alpha){
  var a = alpha == null ? 1 : alpha;
  if (!kind || a <= 0.01) return;
  var meta = TERRAIN_META[kind];
  if (!meta) return;
  time = time || 0;
  g.save();
  g.globalAlpha *= a*(Forge.active&&g===ctx ? .57:1);
  g.beginPath(); g.rect(x + 1, y + 1, TILE - 2, TILE - 2); g.clip();
  if (kind === TERRAIN_MUD) {
    g.fillStyle = 'rgba(88,68,36,.52)';
    g.fillRect(x, y, TILE, TILE);
    var mg = g.createRadialGradient(x + 16, y + 16, 2, x + 16, y + 16, 19);
    mg.addColorStop(0, 'rgba(180,142,84,.55)');
    mg.addColorStop(1, 'rgba(60,44,20,.10)');
    g.fillStyle = mg;
    g.fillRect(x, y, TILE, TILE);
    g.fillStyle = 'rgba(35,24,10,.46)';
    for (var i = 0; i < 3; i++) {
      var h = tileHash(Math.round(x / 32) * 7 + i, Math.round(y / 32) * 11 + i);
      g.beginPath();
      g.arc(x + 6 + (h % 20), y + 6 + ((h >> 3) % 20), 1.5 + (h % 2), 0, TAU);
      g.fill();
    }
    g.strokeStyle = 'rgba(206,172,108,.34)'; g.lineWidth = 1.2;
    g.beginPath(); g.moveTo(x + 4, y + 26); g.quadraticCurveTo(x + 15, y + 20, x + 28, y + 24); g.stroke();
  } else if (kind === TERRAIN_ICE) {
    g.fillStyle = 'rgba(64,150,190,.38)';
    g.fillRect(x, y, TILE, TILE);
    var ig = g.createLinearGradient(x, y, x + 32, y + 32);
    ig.addColorStop(0, 'rgba(190,245,255,.40)');
    ig.addColorStop(.55, 'rgba(110,205,240,.15)');
    ig.addColorStop(1, 'rgba(190,245,255,.30)');
    g.fillStyle = ig;
    g.fillRect(x, y, TILE, TILE);
    g.strokeStyle = 'rgba(230,250,255,.55)'; g.lineWidth = 1.2;
    g.beginPath(); g.moveTo(x + 7, y + 25); g.lineTo(x + 22, y + 7); g.stroke();
    g.strokeStyle = 'rgba(230,250,255,.30)';
    g.beginPath(); g.moveTo(x + 12, y + 28); g.lineTo(x + 27, y + 10); g.stroke();
    var sp = 0.5 + 0.5 * Math.sin(time * 2.2 + x * 0.08 + y * 0.05);
    g.fillStyle = 'rgba(255,255,255,' + (0.18 + 0.35 * sp) + ')';
    g.beginPath(); g.arc(x + 10 + sp * 7, y + 9 + sp * 3, 1.4, 0, TAU); g.fill();
  } else if (kind === TERRAIN_BOOST) {
    g.fillStyle = 'rgba(120,74,20,.36)';
    g.fillRect(x, y, TILE, TILE);
    var bgg = g.createLinearGradient(x, y, x + 32, y);
    bgg.addColorStop(0, 'rgba(255,170,60,.10)');
    bgg.addColorStop(.5, 'rgba(255,184,77,.28)');
    bgg.addColorStop(1, 'rgba(255,170,60,.10)');
    g.fillStyle = bgg;
    g.fillRect(x, y, TILE, TILE);
    var pulse = 0.62 + 0.38 * Math.sin(time * 4.5 + x * 0.06);
    g.strokeStyle = 'rgba(255,190,90,' + (0.45 + 0.40 * pulse) + ')';
    g.lineWidth = 2; g.lineJoin = 'round';
    for (var k = 0; k < 2; k++) {
      var ox = x + 9 + k * 9;
      g.beginPath(); g.moveTo(ox, y + 9); g.lineTo(ox + 8, y + 16); g.lineTo(ox, y + 23); g.stroke();
    }
    g.strokeStyle = 'rgba(255,220,150,.55)'; g.lineWidth = 1;
    g.beginPath(); g.moveTo(x + 4, y + 16); g.lineTo(x + 28, y + 16); g.stroke();
  }
  g.restore();
}
function drawTerrainLayer(g, terrain, time){
  if (Forge.active) return;
  if (!terrain || !terrain.length) return;
  for (var r = 0; r < ROWS; r++) {
    var off = r * COLS;
    for (var c = 0; c < COLS; c++) {
      var k = terrain[off + c] | 0;
      if (k) drawTerrainTile(g, c * TILE, r * TILE, k, time, 1);
    }
  }
}
function drawBrickTile(g, x, y){
  g.save();
  g.beginPath(); g.rect(x, y, TILE, TILE); g.clip();
  g.fillStyle = '#2a1511';
  g.fillRect(x, y, TILE, TILE);
  var h = tileHash(Math.round(x / 32), Math.round(y / 32));
  var cols = ['#b4523a', '#a4462f', '#bd5a41', '#983d29', '#ad4c35', '#8f3826'];
  for (var row = 0; row < 4; row++) {
    var ry = y + row * 8;
    var starts = (row % 2) ? [x - 8, x + 8, x + 24] : [x, x + 16];
    for (var k = 0; k < starts.length; k++) {
      var bx = starts[k] + 1;
      var bw = 14;
      var ci = (h + row * 7 + k * 13) % cols.length;
      g.fillStyle = cols[ci];
      g.fillRect(bx, ry + 1, bw, 6);
      g.fillStyle = 'rgba(255,205,175,.27)';
      g.fillRect(bx, ry + 1, bw, 1.2);
      g.fillStyle = 'rgba(0,0,0,.32)';
      g.fillRect(bx, ry + 6, bw, 1);
      g.fillStyle = 'rgba(255,220,190,.15)';
      g.fillRect(bx + 2 + (ci % 4), ry + 2, 4, 1);
    }
  }
  g.strokeStyle = 'rgba(0,0,0,.34)';
  g.lineWidth = 2;
  g.strokeRect(x + 1, y + 1, 30, 30);
  g.restore();
}
function drawSteelTile(g, x, y){
  g.save();
  g.fillStyle = '#111a25';
  g.fillRect(x, y, TILE, TILE);
  var og = g.createLinearGradient(x, y, x + 32, y + 32);
  og.addColorStop(0, '#9db2c7');
  og.addColorStop(0.42, '#64798f');
  og.addColorStop(1, '#3a4a5c');
  g.fillStyle = og;
  roundRect(g, x + 2, y + 2, 28, 28, 4.5); g.fill();
  g.strokeStyle = 'rgba(235,246,255,.42)';
  g.lineWidth = 1.2;
  roundRect(g, x + 2.6, y + 2.6, 26.8, 26.8, 4); g.stroke();
  var ig = g.createLinearGradient(x + 6, y + 6, x + 26, y + 26);
  ig.addColorStop(0, '#566b82');
  ig.addColorStop(0.5, '#7d94ab');
  ig.addColorStop(1, '#46586b');
  g.fillStyle = ig;
  roundRect(g, x + 6, y + 6, 20, 20, 2.5); g.fill();
  g.strokeStyle = 'rgba(8,14,20,.68)';
  g.lineWidth = 1.2;
  roundRect(g, x + 6, y + 6, 20, 20, 2.5); g.stroke();
  g.save();
  roundRect(g, x + 6, y + 6, 20, 20, 2.5); g.clip();
  g.strokeStyle = 'rgba(255,255,255,.22)';
  g.lineWidth = 3;
  g.beginPath(); g.moveTo(x + 7, y + 25); g.lineTo(x + 25, y + 7); g.stroke();
  g.strokeStyle = 'rgba(255,255,255,.10)';
  g.lineWidth = 1.4;
  g.beginPath(); g.moveTo(x + 7, y + 20); g.lineTo(x + 20, y + 7); g.stroke();
  g.restore();
  var riv = [[10.5, 10.5], [21.5, 10.5], [10.5, 21.5], [21.5, 21.5]];
  for (var i = 0; i < riv.length; i++) {
    var rx = x + riv[i][0], ry = y + riv[i][1];
    g.fillStyle = 'rgba(8,13,19,.78)';
    g.beginPath(); g.arc(rx, ry + 0.7, 1.9, 0, TAU); g.fill();
    g.fillStyle = '#c8d8e7';
    g.beginPath(); g.arc(rx, ry, 1.6, 0, TAU); g.fill();
    g.fillStyle = 'rgba(255,255,255,.75)';
    g.beginPath(); g.arc(rx - 0.5, ry - 0.5, 0.7, 0, TAU); g.fill();
  }
  g.restore();
}
function drawWaterTile(g, x, y, time){
  if (Forge.active) return;
  g.save();
  g.beginPath(); g.rect(x, y, TILE, TILE); g.clip();
  var wg = g.createLinearGradient(x, y, x, y + 32);
  wg.addColorStop(0, '#1a5c88');
  wg.addColorStop(0.5, '#12466c');
  wg.addColorStop(1, '#0c3352');
  g.fillStyle = wg;
  g.fillRect(x, y, TILE, TILE);
  for (var k = 0; k < 3; k++) {
    var yy = y + 7 + k * 9 + Math.sin(time * 1.7 + x * 0.05 + k * 1.3) * 2;
    g.strokeStyle = k === 0 ? 'rgba(150,230,255,.55)' : 'rgba(90,185,235,.36)';
    g.lineWidth = k === 0 ? 1.7 : 1.2;
    g.beginPath();
    for (var xx = 0; xx <= 32; xx += 4) {
      var py = yy + Math.sin(time * 2.2 + (x + xx) * 0.2 + k * 1.6 + y * 0.03) * 1.8;
      if (xx === 0) g.moveTo(x + xx, py); else g.lineTo(x + xx, py);
    }
    g.stroke();
  }
  for (var s = 0; s < 2; s++) {
    var ph = (time * 0.7 + s * 0.5 + (x * 0.013 + y * 0.017)) % 1;
    g.globalAlpha = Math.max(0, Math.sin(ph * Math.PI) * 0.55);
    g.fillStyle = '#c9f2ff';
    g.beginPath(); g.arc(x + 8 + s * 14, y + 9 + s * 13, 1.2, 0, TAU); g.fill();
  }
  g.restore();
  g.strokeStyle = 'rgba(6,24,40,.5)';
  g.lineWidth = 1;
  g.strokeRect(x + 0.5, y + 0.5, 31, 31);
}
function drawGrassTile(g, x, y, time, covered){
  if (Forge.active) return;
  g.save();
  g.globalAlpha = covered ? 0.58 : 0.97;
  g.fillStyle = '#173a22';
  g.fillRect(x, y, TILE, TILE);
  var gg = g.createLinearGradient(x, y, x, y + 32);
  gg.addColorStop(0, '#2f6f3b');
  gg.addColorStop(0.55, '#235630');
  gg.addColorStop(1, '#163d24');
  g.fillStyle = gg;
  roundRect(g, x + 1, y + 1, 30, 30, 6); g.fill();
  // 草丛高光块
  g.fillStyle = 'rgba(130,205,125,.13)';
  g.beginPath(); g.arc(x + 12, y + 11, 9, 0, TAU); g.fill();
  var h = tileHash(x >> 5, y >> 5);
  var cols = ['#58b862', '#3f9b4d', '#6fcc74', '#2f7a3c', '#4aab57'];
  g.lineCap = 'round';
  for (var i = 0; i < 12; i++) {
    var bx = x + 4 + ((h + i * 37) % 24);
    var by = y + 27 - ((h + i * 19) % 10);
    var sway = Math.sin(time * 1.3 + i * 0.9 + (x + y) * 0.02) * 1.6;
    var bh = 6 + ((h + i * 11) % 7);
    g.strokeStyle = cols[(h + i) % cols.length];
    g.lineWidth = 1.6;
    g.beginPath();
    g.moveTo(bx, by);
    g.quadraticCurveTo(bx + sway * 0.5, by - bh * 0.6, bx + sway + (i % 2 ? 1.6 : -1.6), by - bh);
    g.stroke();
  }
  g.fillStyle = 'rgba(196,248,170,.5)';
  for (var j = 0; j < 4; j++) {
    var tx = x + 6 + ((h + j * 53) % 20);
    var ty = y + 8 + ((h + j * 29) % 10);
    g.beginPath(); g.arc(tx, ty, 0.9, 0, TAU); g.fill();
  }
  g.restore();
}

/* ======================================================================
 * 12. 绘制：坦克 / 子弹 / 道具 / 特效
 * ==================================================================== */

/* ---------- 12 车型矢量外观（委托至 web/js/hulls2d.js） ---------- */
var ARMOR_ART = window.TankHulls2D.ARMOR_ART;
var ARMOR_COLORS = window.TankHulls2D.ARMOR_COLORS;
var armorColor = window.TankHulls2D.armorColor;
var drawArmorPreview = window.TankHulls2D.drawArmorPreview;
var drawDummyTank = window.TankHulls2D.drawDummyTank;
var drawDummyOverlay = window.TankHulls2D.drawDummyOverlay;
var drawDummyRespawn = window.TankHulls2D.drawDummyRespawn;
var drawDummyWreck = window.TankHulls2D.drawDummyWreck;
var drawWreck = window.TankHulls2D.drawWreck;
var colA = window.TankHulls2D.colA;
var hueShift = window.TankHulls2D.hueShift;
// 车体和炮塔分别缓存，旋转时只提交两次贴图。
var sprites = new Map();
function sprite(key, paint){
  if (!sprites.has(key)) {
    var image = document.createElement('canvas');
    image.width = image.height = 144;
    var pen = image.getContext('2d');
    pen.setTransform(2,0,0,2,72,72);
    paint(pen);
    if (sprites.size > 320) sprites.clear();
    sprites.set(key, image);
  }
  return sprites.get(key);
}
function drawTankBody(g, tk, time, inGrass){
  if(Forge.active)return;
  if (tk.is_dummy || tk.dummy) { drawDummyTank(g, tk, time); return; }
  var skin = tk.kit && ARMOR_ART[tk.kit];
  var key = skin ? ('a|' + tk.kit + '|' + tk.team + '|' + tk.color) : (tk.team + ':' + tk.color);
  var hull = sprite('h'+key, pen => skin ? skin.hull(pen, tk) : paintHull(pen,tk));
  var gun = sprite('g'+key, pen => skin ? skin.gun(pen, tk) : paintGun(pen,tk.color || '#ffb84d'));
  g.save();
  if (inGrass) g.globalAlpha = .85;
  g.translate(tk.x,tk.y);
  g.rotate(tk.angle*Math.PI/180);
  const scale=clamp(Math.sqrt((tk.max_hp||120)/120),.85,1.22);
  g.drawImage(hull,-36*scale,-36*scale,72*scale,72*scale);
  g.rotate((tk.turret-tk.angle)*Math.PI/180);
  if (skin) {
    g.drawImage(gun, -36 - (tk.kick || 0), -36, 72, 72);
  } else {
    g.drawImage(gun,-36-(tk.kick||0),-36,72,72);
  }
  g.restore();
}
function drawBullet(g,b,time){
  if (Forge.active) return;
  if(Forge.config.deluxe&&Forge.config.fx>0){
    g.save();g.translate(b.x,b.y);g.rotate(Math.atan2(b.vy||0,b.vx||0));
    g.globalCompositeOperation='lighter';g.globalAlpha=(b.alpha??1)*.76;
    let len=6+Forge.config.fx*5;let tail=g.createLinearGradient(-len,0,0,0);
    tail.addColorStop(0,'#ff980000');tail.addColorStop(1,b.team?'#74eaff':'#ffac47');
    g.fillStyle=tail;g.fillRect(-len,-1.25,len,2.5);g.restore();
  }
  var moving = Math.hypot(b.vx,b.vy)>30;
  var img = sprite('b'+b.team+moving, pen => paintBullet(pen,
    {x:0,y:0,vx:moving?500:0,vy:0,alpha:1,team:b.team}));
  g.save();
  g.translate(b.x,b.y);
  g.rotate(Math.atan2(b.vy||0,b.vx||0));
  g.globalAlpha = b.alpha == null ? 1 : b.alpha;
  g.drawImage(img,-36,-36,72,72);
  g.restore();
}
function paintHull(g,tk){
  var x = tk.x, y = tk.y;
  var color = tk.color || '#ffb84d';
  var teamColor = TEAM_COLORS[tk.team === 1 ? 1 : 0];
  g.save();

  // 车底氛围光
  var glow = g.createRadialGradient(0, 0, 5, 0, 0, 27);
  glow.addColorStop(0, hexA(color, 0.34));
  glow.addColorStop(1, hexA(color, 0));
  g.fillStyle = glow;
  g.beginPath(); g.arc(0, 0, 27, 0, TAU); g.fill();
  // 车体
  g.save();

  g.fillStyle = '#0a1018';
  roundRect(g, -15.5, -13.5, 31, 7.2, 3.2); g.fill();
  roundRect(g, -15.5, 6.3, 31, 7.2, 3.2); g.fill();
  g.strokeStyle = 'rgba(150,175,205,.32)';
  g.lineWidth = 1;
  for (var i = -12; i <= 12; i += 5.5) {
    g.beginPath(); g.moveTo(i, -12.8); g.lineTo(i, -6.8); g.stroke();
    g.beginPath(); g.moveTo(i, 6.8); g.lineTo(i, 12.8); g.stroke();
  }
  g.save();
  g.shadowColor = hexA(color, 0.8);
  g.shadowBlur = 9;
  var hg = g.createLinearGradient(0, -10, 0, 10);
  hg.addColorStop(0, tone(color, 0.42));
  hg.addColorStop(0.48, color);
  hg.addColorStop(1, tone(color, -0.38));
  g.fillStyle = hg;
  roundRect(g, -13.5, -10, 27, 20, 5.5); g.fill();
  g.restore();
  g.fillStyle = 'rgba(255,255,255,.24)';
  roundRect(g, -10.5, -8.2, 21, 4.4, 2.2); g.fill();
  g.fillStyle = 'rgba(0,0,0,.24)';
  roundRect(g, -10.5, 4.2, 21, 4.4, 2.2); g.fill();
  g.fillStyle = teamColor;
  roundRect(g, 10.2, -6.4, 4, 12.8, 2); g.fill();
  g.fillStyle = 'rgba(255,255,255,.35)';
  roundRect(g, 10.6, -5.6, 1.4, 11.2, 0.7); g.fill();
  g.restore();
  g.restore();
}
function paintGun(g,color){
  g.save();
  g.save();
  g.fillStyle = '#0b131d';
  roundRect(g, 4, -3.5, 19, 7, 3.2); g.fill();
  g.fillStyle = '#cfdbeb';
  roundRect(g, 5, -2.4, 17, 4.8, 2.4); g.fill();
  g.fillStyle = 'rgba(255,255,255,.62)';
  roundRect(g, 6.5, -2.1, 13, 1.4, 0.7); g.fill();
  g.fillStyle = color;
  roundRect(g, 21.5, -3.2, 4, 6.4, 1.8); g.fill();
  var tg = g.createRadialGradient(-2.6, -3.2, 1, 0, 0, 10);
  tg.addColorStop(0, tone(color, 0.62));
  tg.addColorStop(0.5, color);
  tg.addColorStop(1, tone(color, -0.42));
  g.fillStyle = tg;
  g.beginPath(); g.arc(0, 0, 9.2, 0, TAU); g.fill();
  g.strokeStyle = 'rgba(6,10,15,.7)';
  g.lineWidth = 1.4;
  g.beginPath(); g.arc(0, 0, 9.2, 0, TAU); g.stroke();
  g.fillStyle = 'rgba(255,255,255,.3)';
  g.beginPath(); g.arc(-2.8, -3.1, 3.1, 0, TAU); g.fill();
  g.fillStyle = 'rgba(0,0,0,.28)';
  g.beginPath(); g.arc(0, 0, 2.3, 0, TAU); g.fill();
  g.restore();
  g.restore();
}
function drawTankOverlay(g, tk, time, opts){
  if (tk.is_dummy || tk.dummy) { drawDummyOverlay(g, tk, time); return; }
  if (opts && opts.dense) { drawDenseTankOverlay(g, tk, time, opts); return; }
  var x = tk.x, y = tk.y;
  var teamColor = TEAM_COLORS[tk.team === 1 ? 1 : 0];
  var arSkin = tk.kit && ARMOR_ART[tk.kit];
  var baseR = arSkin ? (arSkin.ring || 21) : 17.6;
  g.save();
  g.translate(x, y);
  // 队伍识别环
  g.strokeStyle = hexA(teamColor, 0.82);
  g.lineWidth = 1.7;
  g.beginPath(); g.arc(0, 0, baseR, 0, TAU); g.stroke();
  // 护盾环
  if ((tk.shield || 0) > 0.5) {
    var sfrac = clamp(tk.shield / SHIELD_CAP, 0.08, 1);
    g.save();
    g.rotate(time * 1.8);
    g.strokeStyle = 'rgba(127,227,255,.92)';
    g.lineWidth = 2.4;
    g.shadowColor = '#63e6ff';
    g.shadowBlur = 11;
    g.beginPath(); g.arc(0, 0, baseR + 3.4, 0, TAU * (0.35 + 0.65 * sfrac)); g.stroke();
    g.globalAlpha = 0.4;
    g.shadowBlur = 0;
    g.lineWidth = 1;
    g.beginPath(); g.arc(0, 0, baseR + 6, 0, TAU); g.stroke();
    g.restore();
  }
  // 玩家虚线环
  if (tk.is_player) {
    var pulse = 0.5 + 0.5 * Math.sin(time * 5);
    g.save();
    g.strokeStyle = 'rgba(255,225,120,' + (0.55 + 0.35 * pulse) + ')';
    g.lineWidth = 2;
    g.setLineDash([5, 4]);
    g.lineDashOffset = -time * 22;
    g.beginPath(); g.arc(0, 0, baseR + 6.9 + pulse * 1.2, 0, TAU); g.stroke();
    g.setLineDash([]);
    g.restore();
  }
  g.restore();

  // 血条 / 护盾条 / 编号
  var bw = COLS>=60 ? 38 : 42, bh = 5;
  var bx = x - bw / 2, by = y - (arSkin ? 45 : 38);
  g.save();
  g.fillStyle = 'rgba(3,6,10,.82)';
  roundRect(g, bx - 1.5, by - 1.5, bw + 3, bh + 3, 3.5); g.fill();
  g.strokeStyle = 'rgba(160,185,215,.22)';
  g.lineWidth = 1;
  roundRect(g, bx - 1.5, by - 1.5, bw + 3, bh + 3, 3.5); g.stroke();
  var frac = clamp((tk.hp || 0) / (tk.max_hp || TANK_HP), 0, 1);
  if (frac > 0) {
    var hpCol = frac > 0.55 ? '#5fe08c' : (frac > 0.28 ? '#ffc857' : '#ff5c5c');
    g.fillStyle = hpCol;
    roundRect(g, bx, by, Math.max(1.2, bw * frac), bh, 2.5); g.fill();
    g.fillStyle = 'rgba(255,255,255,.25)';
    roundRect(g, bx + 0.8, by + 0.8, Math.max(0.5, bw * frac - 1.6), 1.4, 0.7); g.fill();
  }
  if ((tk.shield || 0) > 0.5) {
    var sf2 = clamp(tk.shield / SHIELD_CAP, 0, 1);
    var sy = by - 5.5;
    g.fillStyle = 'rgba(3,6,10,.82)';
    roundRect(g, bx - 1, sy - 1, bw + 2, 4.5, 2.2); g.fill();
    g.fillStyle = '#7fe3ff';
    g.shadowColor = '#63e6ff';
    g.shadowBlur = 6;
    roundRect(g, bx, sy, Math.max(1.2, bw * sf2), 2.6, 1.3); g.fill();
    g.shadowBlur = 0;
  }
  var isPlayer = !!tk.is_player;
  if (!isPlayer && COLS>=60) {
    g.fillStyle=teamColor;
    g.font='bold 16px monospace';g.textAlign='center';g.textBaseline='bottom';
    g.fillText((tk.team===1?'B':'A')+(tk.slot+1),x,by-3);
    g.restore();return;
  }
  var label = isPlayer ? '玩家' : (tk.team === 1 ? 'B' : 'A') + ((tk.slot != null ? tk.slot : 0) + 1);
  g.font = '900 8px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  var tw = Math.max(16, g.measureText(label).width + 8);
  var px = bx + bw + 3, py = by - 6.5;
  g.fillStyle = isPlayer ? '#ffd166' : teamColor;
  if (isPlayer) { g.shadowColor = 'rgba(255,209,102,.85)'; g.shadowBlur = 8; }
  roundRect(g, px, py, tw, 12, 4); g.fill();
  g.shadowBlur = 0;
  g.fillStyle = isPlayer ? '#221a07' : (tk.team === 1 ? '#04182b' : '#241505');
  g.fillText(label, px + tw / 2, py + 6.5);
  if (isPlayer) {
    var pulse2 = 0.5 + 0.5 * Math.sin(time * 5 + 1);
    g.save();
    g.translate(x, y - (arSkin ? 57 : 50) - pulse2 * 2.5);
    g.fillStyle = '#ffe14d';
    g.shadowColor = '#ffd166';
    g.shadowBlur = 9;
    g.beginPath(); g.moveTo(0, 6.5); g.lineTo(-5.5, -2); g.lineTo(5.5, -2); g.closePath(); g.fill();
    g.restore();
  }
  g.restore();
}
function paintBullet(g, b){
  var color = TEAM_COLORS[b.team === 1 ? 1 : 0] || '#ffd166';
  var vx = b.vx || 0, vy = b.vy || 0;
  var tx = b.x, ty = b.y;
  var sp = Math.hypot(vx, vy);
  var trail = sp > 30 ? 9 : 0;
  if (sp > 1) {
    tx = b.x - vx / sp * trail;
    ty = b.y - vy / sp * trail;
  }
  g.save();
  g.globalAlpha = b.alpha != null ? clamp(b.alpha, 0, 1) : 1;
  g.globalCompositeOperation = 'lighter';
  var lg = g.createLinearGradient(tx, ty, b.x, b.y);
  lg.addColorStop(0, hexA(color, 0));
  lg.addColorStop(0.7, hexA(color, 0.62));
  lg.addColorStop(1, hexA(color, 1));
  g.strokeStyle = lg;
  g.lineWidth = 2.4;
  g.lineCap = 'round';
  g.shadowColor = color;
  g.shadowBlur = 3;
  g.beginPath(); g.moveTo(tx, ty); g.lineTo(b.x, b.y); g.stroke();
  g.fillStyle = hexA(color, 0.9);
  g.beginPath(); g.arc(b.x, b.y, 4.5, 0, TAU); g.fill();
  g.fillStyle = '#ffffff';
  g.beginPath(); g.arc(b.x, b.y, 1.65, 0, TAU); g.fill();
  g.restore();
}
function drawPowerup(g, p, time){
  if (!p) return;
  var meta = POWERUP_META[p.type] || POWERUP_META[0];
  var rem = typeof p.remaining === 'number' ? Math.max(0, p.remaining) : POWERUP_TTL;
  var alpha = p.alpha != null ? p.alpha : 1;
  if (alpha <= 0.02) return;
  var x = p.x, y = p.y;
  var pulse = 0.5 + 0.5 * Math.sin(time * 4 + (x + y) * 0.05);
  g.save();
  g.globalAlpha *= alpha;
  g.translate(x, y);
  var halo = g.createRadialGradient(0, 0, 2, 0, 0, 27);
  halo.addColorStop(0, hexA(meta.color, 0.42));
  halo.addColorStop(1, hexA(meta.color, 0));
  g.fillStyle = halo;
  g.beginPath(); g.arc(0, 0, 27, 0, TAU); g.fill();
  g.fillStyle = 'rgba(5,9,14,.88)';
  g.beginPath(); g.arc(0, 0, 13.5, 0, TAU); g.fill();
  g.lineWidth = 2.2;
  g.strokeStyle = meta.color;
  g.shadowColor = meta.color;
  g.shadowBlur = 9 + pulse * 5;
  g.beginPath(); g.arc(0, 0, 13, 0, TAU); g.stroke();
  g.shadowBlur = 0;
  var frac = clamp(rem / POWERUP_TTL, 0, 1);
  g.strokeStyle = 'rgba(255,255,255,.88)';
  g.lineWidth = 2.4;
  g.lineCap = 'round';
  g.beginPath(); g.arc(0, 0, 17.2, -Math.PI / 2, -Math.PI / 2 + TAU * frac); g.stroke();
  g.font = '14px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji","Microsoft YaHei",sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillStyle = '#ffffff';
  g.fillText(meta.icon, 0, 1);
  var label = meta.name + ' ' + Math.ceil(rem) + 's';
  g.font = '700 8.5px "Microsoft YaHei","PingFang SC",sans-serif';
  var tw = g.measureText(label).width + 12;
  g.fillStyle = 'rgba(4,8,13,.84)';
  roundRect(g, -tw / 2, 19, tw, 13, 6); g.fill();
  g.strokeStyle = hexA(meta.color, 0.55);
  g.lineWidth = 1;
  roundRect(g, -tw / 2 + 0.5, 19.5, tw - 1, 12, 6); g.stroke();
  g.fillStyle = meta.color;
  g.fillText(label, 0, 26);
  g.restore();
}
function drawEffect(g, e, age, view){
  if (Forge.active) return;
  if (!e || !(age >= 0)) return;
  var dur = FX_DUR[e.type] || 0.3;
  if (age >= dur) return;
  Forge.fx(g,e,age,dur);
  var t = age / dur, fade = 1 - t;
  if (e.type==='bounce' || e.type==='wall' || e.type==='hit'){
    // 短促火星取代大面积发光圆环，保留命中的队色反馈。
    g.save();
    g.translate(e.x,e.y);
    g.globalAlpha=fade;
    g.strokeStyle=e.color || (e.type==='hit'?'#ffe2a0':'#dde5ef');
    g.lineWidth=2;
    for (var j=0;j<5;j++){
      var a=j*2.4+e.x, r=3+t*(8+2*j);
      g.beginPath(); g.moveTo(Math.cos(a)*r,Math.sin(a)*r);
      g.lineTo(Math.cos(a)*(r+5),Math.sin(a)*(r+5));g.stroke();
    }
    g.restore();
    return;
  }
  var x = num(e.x, 0), y = num(e.y, 0);
  var i, ang, d, px, py, size, h, cols;
  if (e.type === 'fire') {
    var fcol = '#ffd166';
    if (e.team === 0 || e.team === 1) fcol = TEAM_COLORS[e.team];
    else if (e.who != null && view && view.meta && view.meta[e.who]) fcol = TEAM_COLORS[view.meta[e.who].team === 1 ? 1 : 0];
    g.save();
    g.translate(x, y);
    if (typeof e.a === 'number') g.rotate(e.a * Math.PI / 180);
    g.globalCompositeOperation = 'lighter';
    g.globalAlpha = fade;
    var fr = 6 + t * 9;
    var fg = g.createRadialGradient(0, 0, 0, 0, 0, fr);
    fg.addColorStop(0, 'rgba(255,255,255,' + (0.95 * fade) + ')');
    fg.addColorStop(0.35, hexA(fcol, 0.85 * fade));
    fg.addColorStop(1, hexA(fcol, 0));
    g.fillStyle = fg;
    g.beginPath(); g.arc(0, 0, fr, 0, TAU); g.fill();
    g.strokeStyle = hexA(fcol, 0.9 * fade);
    g.lineWidth = 2.6;
    g.lineCap = 'round';
    g.beginPath(); g.moveTo(7, 0); g.lineTo(10 + t * 5, 0); g.stroke();
    g.restore();
  } else if (e.type === 'brick') {
    g.save();
    g.translate(x, y);
    h = tileHash(Math.round(x * 7), Math.round(y * 11));
    g.globalAlpha = fade * 0.8;
    var dust = g.createRadialGradient(0, 0, 2, 0, 0, 12 + t * 16);
    dust.addColorStop(0, 'rgba(210,150,120,.42)');
    dust.addColorStop(1, 'rgba(210,150,120,0)');
    g.fillStyle = dust;
    g.beginPath(); g.arc(0, 0, 12 + t * 16, 0, TAU); g.fill();
    cols = ['#c26046', '#a4462f', '#b4523a', '#8f3826', '#d07a5c'];
    for (i = 0; i < 10; i++) {
      ang = i * 2.399 + (h % 13) * 0.4;
      d = 3 + t * (16 + ((h + i * 37) % 22));
      px = Math.cos(ang) * d;
      py = Math.sin(ang) * d + t * t * 18;
      size = 2.2 + ((h + i * 7) % 3);
      g.save();
      g.translate(px, py);
      g.rotate(ang + t * 4 * (i % 2 ? 1 : -1));
      g.globalAlpha = Math.max(0, fade * 1.15);
      g.fillStyle = cols[(h + i) % cols.length];
      g.fillRect(-size / 2, -size / 2, size, size * 0.8);
      g.restore();
    }
    if (t < 0.35) {
      g.globalAlpha = (1 - t / 0.35) * 0.5;
      g.fillStyle = '#ffe0b8';
      g.beginPath(); g.arc(0, 0, 10 + t * 16, 0, TAU); g.fill();
    }
    g.restore();
  } else if (e.type === 'death') {
    var dcol = e.color || '#ff8f3a';
    g.save();
    g.translate(x, y);
    g.globalCompositeOperation = 'lighter';
    g.globalAlpha = fade;
    var dr = 10 + t * 34;
    var dfg = g.createRadialGradient(0, 0, 0, 0, 0, dr);
    dfg.addColorStop(0, 'rgba(255,250,220,' + (0.95 * fade) + ')');
    dfg.addColorStop(0.3, 'rgba(255,190,90,' + (0.85 * fade) + ')');
    dfg.addColorStop(0.65, 'rgba(255,110,40,' + (0.55 * fade) + ')');
    dfg.addColorStop(1, 'rgba(255,60,10,0)');
    g.fillStyle = dfg;
    g.beginPath(); g.arc(0, 0, dr, 0, TAU); g.fill();
    g.globalAlpha = fade * 0.9;
    g.strokeStyle = 'rgba(255,190,110,' + (0.8 * fade) + ')';
    g.lineWidth = 3;
    g.beginPath(); g.arc(0, 0, 10 + t * 48, 0, TAU); g.stroke();
    g.strokeStyle = 'rgba(255,255,255,' + (0.5 * fade) + ')';
    g.lineWidth = 1.6;
    g.beginPath(); g.arc(0, 0, 5 + t * 30, 0, TAU); g.stroke();
    g.globalCompositeOperation = 'source-over';
    h = tileHash(Math.round(x * 3), Math.round(y * 5));
    for (i = 0; i < 12; i++) {
      ang = i * 0.524 + (h % 9) * 0.2;
      d = 6 + t * (26 + ((h + i * 29) % 26));
      px = Math.cos(ang) * d;
      py = Math.sin(ang) * d + t * t * 12;
      g.save();
      g.translate(px, py);
      g.rotate(ang + t * 3);
      g.globalAlpha = Math.max(0, fade * 1.1);
      g.fillStyle = i % 3 === 0 ? '#ffcf6e' : (i % 3 === 1 ? dcol : '#4a3a34');
      size = 2.4 + ((h + i * 13) % 3);
      g.fillRect(-size / 2, -size / 2, size, size);
      g.restore();
    }
    for (i = 0; i < 5; i++) {
      ang = i * 1.257 + (h % 7);
      d = 6 + t * (12 + i * 5);
      g.globalAlpha = Math.max(0, (1 - t) * 0.3);
      g.fillStyle = '#aab6c4';
      g.beginPath();
      g.arc(Math.cos(ang) * d, Math.sin(ang) * d - t * 16, 5 + t * 9, 0, TAU);
      g.fill();
    }
    g.restore();
  } else if (e.type === 'pickup' || e.type === 'powerup_spawn') {
    var pm = powerupMetaOf(e.ptype);
    var isSpawn = e.type === 'powerup_spawn';
    g.save();
    g.translate(x, y);
    g.globalAlpha = fade;
    g.strokeStyle = pm.color;
    g.lineWidth = 2.4;
    g.shadowColor = pm.color;
    g.shadowBlur = 12;
    var pr0 = isSpawn ? 7 + t * 18 : 8 + t * 28;
    g.beginPath(); g.arc(0, 0, pr0, 0, TAU); g.stroke();
    g.shadowBlur = 0;
    var sparks = isSpawn ? 6 : 8;
    for (i = 0; i < sparks; i++) {
      ang = i * (TAU / sparks) + 0.3;
      d = pr0 * (0.55 + 0.35 * ((i % 3) / 2));
      g.fillStyle = i % 2 ? '#ffffff' : pm.color;
      g.beginPath(); g.arc(Math.cos(ang) * d, Math.sin(ang) * d - t * 8, 2.2 * fade + 0.6, 0, TAU); g.fill();
    }
    if (!isSpawn) {
      g.font = '700 11px "Microsoft YaHei","PingFang SC",sans-serif';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      var ptext = pm.icon + ' ' + pm.name;
      var ptw = g.measureText(ptext).width + 14;
      var pyy = -26 - t * 20;
      g.fillStyle = 'rgba(4,8,13,.78)';
      roundRect(g, -ptw / 2, pyy - 9, ptw, 18, 9); g.fill();
      g.strokeStyle = hexA(pm.color, 0.7);
      g.lineWidth = 1;
      roundRect(g, -ptw / 2 + 0.5, pyy - 8.5, ptw - 1, 17, 9); g.stroke();
      g.fillStyle = pm.color;
      g.fillText(ptext, 0, pyy + 0.5);
    }
    g.restore();
  }
}

/* ======================================================================
 * 12.5 镜头（v11：默认全景观战 / 平滑缩放 0.75×~3× / 点坦克或 HUD 锁定 / 小地图点击 / 观战迷雾）
 * ==================================================================== */
function camAvailable(){ return state.mode === 'replay' || state.mode === 'live'; }
function perfNow(){ return (typeof performance !== 'undefined' && performance.now) ? performance.now() / 1000 : Date.now() / 1000; }
function camEffectiveMode(){ return state.camLock ? 'follow' : (state.camMode === 'overview' ? 'overview' : 'follow'); }
function camBaseSize(mode){ return mode === 'overview' ? { w: ARENA_W, h: ARENA_H } : { w: Math.min(960, ARENA_W), h: Math.min(640, ARENA_H) }; }
function clampCamCenter(cx, cy, w, h){
  var minx = w >= ARENA_W ? ARENA_W / 2 : w / 2, maxx = w >= ARENA_W ? ARENA_W / 2 : ARENA_W - w / 2;
  var miny = h >= ARENA_H ? ARENA_H / 2 : h / 2, maxy = h >= ARENA_H ? ARENA_H / 2 : ARENA_H - h / 2;
  return [clamp(cx, minx, maxx), clamp(cy, miny, maxy)];
}
function defaultCamMode(){
  if (window.Forge && Forge.config && Forge.config.deluxe) return 'follow'; // 高级画面默认跟随，展示车模/特效（可点“全景”切回）
  if (state.mode === 'live' && state.live && state.live.playerIdx >= 0) return 'follow';
  return 'overview';
}
function defaultReplayCam(rep){
  // 高级画面：5v5/经典用跟随镜头展示 3D 车模与特效；32v32 与吃鸡仍默认全景（可手动跟随/缩放）
  if (window.Forge && Forge.config && Forge.config.deluxe && !(rep && (rep.big || rep.mode === 'big' || rep.mode === 'royale' || (rep.result && rep.result.reason === 'big')))) return 'follow';
  return 'overview';
}
function tankKey(t, i){
  if (!t) return '';
  return (t.team === 1 ? 1 : 0) + ':' + (t.slot != null ? t.slot : (t.idx != null ? t.idx : i));
}
function findTankIndexByKey(view, key){
  if (!view || !view.tanks || !key) return -1;
  for (var i = 0; i < view.tanks.length; i++){
    var t = view.tanks[i];
    if (t && tankKey(t, i) === key) return i;
  }
  return -1;
}
function tankLabel(t, idx){
  if (!t) return '';
  if (t.dummy) return t.name || ('木桩 ' + ((t.slot | 0) + 1));
  if (t.ffa) return String(t.name || t.id || ('#' + ((idx | 0) + 1)));
  var base = String(t.name || t.id || '?').split(' · ')[0];
  var letter = t.team === 1 ? 'B' : 'A';
  var num = (t.slot != null ? t.slot : (t.idx != null ? t.idx : idx)) + 1;
  return letter + num + ' ' + base;
}
function currentViewForCam(){ return state.lastDraw || (state.live && state.live.lastView) || null; }
function resetCamera(snapOnly, mode){
  var c = state.cam;
  c.init = false; c.manual = false; c.lastT = 0;
  camDrag.active = false; camDrag.moved = false;
  if (!snapOnly) {
    state.camMode = (mode === 'overview' || mode === 'follow') ? mode : defaultCamMode();
    state.camLock = null;
    state.camFollow = { key: null, since: null };
    c.zoom = 1; c.tzoom = 1;
    c.tcx = ARENA_W / 2; c.tcy = ARENA_H / 2;
    c.cx = ARENA_W / 2; c.cy = ARENA_H / 2;
    camFollowLog = [];
  } else {
    state.camFollow = { key: null, since: null };
  }
  camBtnSig = '';
  camNow = null;
}

/* ---------- 观战迷雾：A/B 队视野（回放） ---------- */
function buildSpectateSpec(view){
  if (!view || view.mode !== 'replay' || !view.battle) return null;
  var b = view.battle, fog = b.fog;
  if (!Array.isArray(fog) || (!fog[0] && !fog[1])) return null;
  var sel = state.spectate;
  if (sel !== 'A' && sel !== 'B') return null;
  var side = sel === 'B' ? 1 : 0;
  if (!fog[side]) return { side: side, full: true, visSet: null, ghosts: [], fogOn: false, label: sel };
  var full = !!(b.vfull && b.vfull[side]);
  var vis = (Array.isArray(b.vis) && Array.isArray(b.vis[side])) ? b.vis[side] : null;
  if (!vis) return { side: side, full: true, visSet: null, ghosts: [], fogOn: true, label: sel };
  var visSet = new Set(vis.map(Number));
  var ghosts = (Array.isArray(b.vghosts) && Array.isArray(b.vghosts[side])) ? b.vghosts[side] : [];
  return { side: side, full: full, visSet: visSet, ghosts: full ? [] : ghosts, fogOn: true, label: sel, eyes: [], enemyTanks: [] };
}
function applySpecHidden(view, spec){
  var tanks = (view && view.tanks) || [];
  for (var i = 0; i < tanks.length; i++) {
    var t = tanks[i];
    if (!t) continue;
    t.specHidden = false;
    if (!spec || spec.full) continue;
    if (t.team !== spec.side) {
      var idx = t.idx != null ? t.idx : i;
      if (!(t.alive && spec.visSet && spec.visSet.has(idx))) t.specHidden = true;
    }
  }
}
function buildSpecEyes(view, spec){
  spec.eyes = []; spec.enemyTanks = [];
  if (!spec || spec.full || !spec.fogOn) return;
  var tanks = view.tanks || [], kits = (view.battle && view.battle.kits) || [], units = (view.battle && view.battle.units) || [];
  var radar = false;
  for (var i = 0; i < tanks.length; i++) {
    var t = tanks[i];
    if (!t || !t.alive || t.team !== spec.side) continue;
    if (view.battle && units[i] === null) continue;
    if (view.battle && Array.isArray(view.battle.hidden) && view.battle.hidden.indexOf(i) >= 0) continue;
    var kit = t.kit || kits[i] || (units[i] && units[i].name) || '';
    var sight = (catalog.types[kit] && catalog.types[kit][9]) || 320;
    if (units[i] && Array.isArray(units[i].state) && units[i].state.indexOf('雷达') >= 0) radar = true;
    spec.eyes.push({ x: t.x, y: t.y, r: sight });
  }
  if (radar) for (var j = 0; j < spec.eyes.length; j++) spec.eyes[j].r = Math.max(spec.eyes[j].r, 650);
  for (var k = 0; k < tanks.length; k++) {
    var e = tanks[k];
    if (!e || !e.alive || e.team === spec.side) continue;
    var eidx = e.idx != null ? e.idx : k;
    if (spec.visSet && spec.visSet.has(eidx) && !e.specHidden) spec.enemyTanks.push(e);
  }
}
function specSeesPoint(spec, x, y, view){
  if (!spec || spec.full || !spec.fogOn) return true;
  var eyes = spec.eyes || [];
  for (var i = 0; i < eyes.length; i++) {
    var e = eyes[i];
    if (Math.hypot(x - e.x, y - e.y) <= e.r) return true;
  }
  var et = spec.enemyTanks || [];
  for (var j = 0; j < et.length; j++) {
    var t = et[j];
    if (Math.hypot(x - t.x, y - t.y) <= 300) return true;
  }
  return false;
}
/* ---------- v13 战术 / 职责 / 阵容显示（只读 battle.tactics；缺失/训练/经典自动隐藏） ---------- */
function tacticListOf(view){
  if (!view || view.training || !view.battle) return null;
  var t = view.battle.tactics;
  return Array.isArray(t) ? t : null;
}
function livePlayerTeam(view){
  if (!view || view.mode !== 'live' || view.playerIdx == null || view.playerIdx < 0) return -1;
  var p = view.tanks && view.tanks[view.playerIdx];
  return p ? (p.team === 1 ? 1 : 0) : -1;
}
function tacticTeamObj(view, team){
  var list = tacticListOf(view);
  var t = list ? list[team] : null;
  return (t && typeof t === 'object') ? t : null;
}
function tacticTeamVisible(view, team, spec){
  var list = tacticListOf(view);
  if (!list) return false;
  if (view.mode === 'live') {
    var pt = livePlayerTeam(view);
    return pt === team && !!tacticTeamObj(view, team);
  }
  if (view.mode === 'replay') {
    if (spec) return spec.side === team;
    return !!tacticTeamObj(view, team);
  }
  return false;
}
/* roles 用全局 tank idx（A=0..nA-1, B=nA..）；兼容旧队内局部下标；隐藏/未分配/短数组→None */
function tacticRoleInfo(view, idx, spec){
  var t = view && view.tanks && view.tanks[idx];
  if (!t) return { role: null, hidden: false, assigned: false };
  var team = t.team === 1 ? 1 : 0;
  if (!tacticTeamVisible(view, team, spec)) {
    var hidden = (view.mode === 'live') || !!spec;
    return { role: null, hidden: hidden, assigned: false };
  }
  var o = tacticTeamObj(view, team), roles = (o && Array.isArray(o.roles)) ? o.roles : null, r = null;
  if (roles) {
    if (roles[idx] != null && roles[idx] !== '') r = String(roles[idx]);
    else if (roles.length !== (view.tanks || []).length) {
      var local = 0;
      for (var i = 0; i < idx; i++) if (view.tanks[i] && (view.tanks[i].team === 1 ? 1 : 0) === team) local++;
      if (roles[local] != null && roles[local] !== '') r = String(roles[local]);
    }
  }
  return { role: r, hidden: false, assigned: !!r };
}
function tankLockLabel(view, idx, spec){
  var t = view && view.tanks && view.tanks[idx];
  if (!t) return { base: '', role: null, roleHidden: false, label: '', bounty: 0, isMax: false };
  var base = tankLabel(t, idx);
  var ri = tacticRoleInfo(view, idx, spec);
  var bi = bountyTankInfo(view, idx);
  var btxt = (bi.on && bi.bounty > 0) ? (' · ' + (bi.isMax ? '🎯 ' : '') + '悬赏 ' + Math.round(bi.bounty)) : '';
  var rtag = tankReviveTag(view, idx);
  var rtxt = rtag ? (' · ' + rtag) : '';
  return { base: base, role: ri.role, roleHidden: ri.hidden, label: base + (ri.role ? ' · ' + ri.role : '') + btxt + rtxt, bounty: bi.bounty || 0, isMax: !!bi.isMax, revive: rtag || '' };
}
function tacticsLockInfo(view, spec){
  if (!state.camLock || !view || !view.tanks) return null;
  var idx = findTankIndexByKey(view, state.camLock.key);
  if (idx < 0) return null;
  var t = view.tanks[idx];
  if (!t) return null;
  var li = tankLockLabel(view, idx, spec);
  return { idx: idx, team: t.team === 1 ? 1 : 0, base: li.base, role: li.role, roleHidden: li.roleHidden };
}
function tacticsBarHide(bar){
  if (!bar) return;
  if (!bar.hidden) bar.hidden = true;
  if (bar.innerHTML) bar.innerHTML = '';
  tacticsSig = '';
}
function syncTacticsBar(view, spec){
  var bar = els.tacticsBar;
  if (!bar) return;
  spec = spec || (view && view._spec) || null;
  if (!view || view.mode === 'idle' || view.training) { tacticsBarHide(bar); return; }
  var list = tacticListOf(view);
  if (!list || !list.some(function(x){ return !!x; })) { tacticsBarHide(bar); return; }
  var live = view.mode === 'live', ownTeam = live ? livePlayerTeam(view) : -1;
  if (live && (ownTeam < 0 || !tacticTeamObj(view, ownTeam))) { tacticsBarHide(bar); return; }
  function tTitle(t){
    return [t.name || '', t.desc || '', (t.phase_label || t.phase || '')].filter(Boolean).join(' · ');
  }
  function teamPill(team, hidden){
    var cls = team === 1 ? 'b' : 'a', letter = team === 1 ? 'B' : 'A';
    if (hidden) return '<span class="tc-pill ' + cls + ' is-hidden" data-team="' + team + '"><b>' + letter + ' 队</b> · <span class="tc-hidden">？隐藏</span></span>';
    var t = list[team];
    if (!t || !t.name) return '<span class="tc-pill ' + cls + ' is-free" data-team="' + team + '"><b>' + letter + ' 队</b> · <span class="tc-hidden">自由交战</span></span>';
    var tier = t.tier_label || t.tier || '', phase = t.phase_label || t.phase || '';
    return '<span class="tc-pill ' + cls + '" data-team="' + team + '" data-tactic-id="' + esc(t.id || '') + '" title="' + esc(tTitle(t)) + '"><b>' + letter + ' 队</b> · <span class="tc-name">' + esc(t.name) + '</span>' +
      (tier ? '<em class="tc-tier">（' + esc(tier) + '）</em>' : '') + (phase ? ' <span class="tc-phase">· ' + esc(phase) + '</span>' : '') + '</span>';
  }
  function ownPill(team){
    var t = list[team]; if (!t || !t.name) return '';
    var tier = t.tier_label || t.tier || '', phase = t.phase_label || t.phase || '';
    return '<span class="tc-pill tc-own" data-team="' + team + '" data-tactic-id="' + esc(t.id || '') + '" title="' + esc(tTitle(t)) + '"><b>我方战术</b>：<span class="tc-name">' + esc(t.name) + '</span>' +
      (tier ? '<em class="tc-tier">（' + esc(tier) + '）</em>' : '') + (phase ? ' <span class="tc-phase">· ' + esc(phase) + '</span>' : '') + '</span>';
  }
  function lockPill(lk){
    if (!lk) return '';
    var tail = lk.role ? (' · ' + esc(lk.role)) : (lk.roleHidden ? ' · 职责？' : ' · 职责未分配');
    return '<span class="tc-pill tc-role" data-role="lock" data-team="' + lk.team + '"><b>🔒 ' + esc(lk.base) + '</b>' + tail + '</span>';
  }
  var pills = [], note = '';
  if (live) {
    pills.push(ownPill(ownTeam));
    if (view.playerIdx != null && view.playerIdx >= 0) {
      var pri = tacticRoleInfo(view, view.playerIdx, spec);
      var pRole = pri.role ? pri.role : (pri.hidden ? '？' : '未分配');
      pills.push('<span class="tc-pill tc-player-role" data-role="player"><b>🎮 你的职责</b>：<span class="tc-role-val">' + esc(pRole) + '</span></span>');
    }
    var lk = tacticsLockInfo(view, spec);
    if (lk && lk.idx !== view.playerIdx) pills.push(lockPill(lk));
    note = '仅显示我方战术；敌方战术不可见';
  } else {
    for (var team = 0; team < 2; team++) {
      var hidden = !!(spec && spec.side !== team);
      pills.push(teamPill(team, hidden));
    }
    var lk2 = tacticsLockInfo(view, spec);
    if (lk2) pills.push(lockPill(lk2));
    if (spec) note = '当前仅显示 ' + (spec.side === 1 ? 'B' : 'A') + ' 队战术；另一队 ？隐藏（切回全知查看双方）';
  }
  var html = '<span class="tc-lab">🎯 战术</span>' + pills.join('') + (note ? '<span class="tc-note">' + esc(note) + '</span>' : '');
  if (html === tacticsSig && !bar.hidden) return;
  tacticsSig = html;
  bar.innerHTML = html;
  bar.hidden = false;
}
function tacticsNoteText(){
  var m = state.tacticsMeta;
  if (m && typeof m.note === 'string' && m.note.trim()) return m.note.trim();
  var total = (m && m.total != null) ? m.total : 33;
  var tiers = (m && Array.isArray(m.tiers)) ? m.tiers : ((m && Array.isArray(m.tier_unlock)) ? m.tier_unlock : []);
  var tierTxt = '';
  if (tiers.length) {
    tierTxt = tiers.map(function(x){
      if (!x) return '';
      var lab = x.label || x.tier || '';
      var c = (x.count != null) ? x.count : ((x.total != null) ? x.total : ((x.new != null) ? x.new : (x.unlocked === false ? 0 : null)));
      if (!lab) return '';
      return lab + (c != null ? (' ' + c) : (x.unlocked === true ? ' ✓' : ''));
    }).filter(Boolean).join(' / ');
  }
  if (!tierTxt) tierTxt = '黄金 7 / 铂金累计 17 / 钻石累计 27 / 大师累计 31 / 王者 33';
  var pr = (m && m.pick_ratio && typeof m.pick_ratio === 'object') ? m.pick_ratio : null;
  var pickTxt = '';
  if (pr) {
    pickTxt = Object.keys(pr).map(function(k){
      var v = Number(pr[k]); if (!isFinite(v)) return '';
      var pct = v <= 1 ? Math.round(v * 100) : Math.round(v);
      if (pct <= 0) return '';
      return k + ' ' + pct + '%';
    }).filter(Boolean).join(' / ');
  }
  if (!pickTxt) pickTxt = '黄金 40% / 铂金 80% / 钻石 96% / 大师/王者/巅峰 100%';
  return '战术与阵容（v13）：段位越高战术越多（共 ' + total + ' 种；' + tierTxt + '；王者和巅峰全解锁+奇招），青铜/白银无战术、自由选车；围绕阵容选车：' + pickTxt + '（以 /api/config.tactics_meta 为准）。';
}
function updateTacticsNotes(){
  var el = els.tacticsNote || $('tacticsNote');
  if (!el) return;
  var txt = tacticsNoteText();
  if (el.textContent !== txt) el.textContent = txt;
  el.hidden = !txt;
}
function syncSpectateBar(view, spec){
  var bar = els.spectateBar;
  if (!bar) return;
  var b = view && view.battle, fog = b && Array.isArray(b.fog) ? b.fog : null;
  var can = !!(view && view.mode === 'replay' && b && fog && (fog[0] || fog[1]));
  if (!can) {
    if (state.spectate !== 'all') state.spectate = 'all';
    if (!bar.hidden) bar.hidden = true;
    spectateSig = '';
    return;
  }
  if (state.spectate === 'A' && !fog[0]) state.spectate = 'all';
  if (state.spectate === 'B' && !fog[1]) state.spectate = 'all';
  var sig = [state.spectate, fog[0] ? 1 : 0, fog[1] ? 1 : 0, spec && spec.full ? 1 : 0, view.mapKey || '', ARENA_W + 'x' + ARENA_H].join('|');
  if (spectateSig === sig && !bar.hidden) return;
  spectateSig = sig;
  bar.hidden = false;
  var btns = bar.querySelectorAll('button[data-spectate]');
  for (var i = 0; i < btns.length; i++) {
    var v = btns[i].getAttribute('data-spectate');
    var dis = (v === 'A' && !fog[0]) || (v === 'B' && !fog[1]);
    btns[i].disabled = dis;
    btns[i].classList.toggle('on', state.spectate === v);
    if (v !== 'all' && dis) btns[i].title = (v + ' 队未开启迷雾：该队视野等于全知，已置灰');
  }
  var note = els.spectateNote;
  if (note) {
    if (state.spectate === 'all') note.textContent = '全知：显示双方全部单位/子弹/道具/特效；可切 A/B 队视野，隐藏该队看不见的目标（4 秒敌踪显示 ?，视野按视距圆近似）';
    else {
      var side = state.spectate === 'B' ? 1 : 0;
      note.textContent = state.spectate + ' 队视野' + (spec && spec.full ? '（当前全知/全图扫描）' : '：隐藏该队看不见的敌方单位/子弹/道具/特效 · 4 秒敌踪 ? · 视野圆按视距近似') + (fog[side] ? '' : '（该队无雾）');
    }
  }
  view.spectate = spec ? { side: spec.side, full: spec.full } : null;
}
function drawSpectateVision(g, view, spec, time){
  if (!spec || spec.full || !spec.fogOn) return;
  var team = TEAM_COLORS[spec.side === 1 ? 1 : 0];
  var eyes = spec.eyes || [];
  g.save();
  for (var i = 0; i < eyes.length; i++) {
    var e = eyes[i];
    g.fillStyle = hexA(team, 0.04);
    g.beginPath(); g.arc(e.x, e.y, e.r, 0, TAU); g.fill();
    g.strokeStyle = hexA(team, 0.28);
    g.lineWidth = 1.3;
    g.setLineDash([6, 8]);
    g.lineDashOffset = -time * 14;
    g.beginPath(); g.arc(e.x, e.y, e.r, 0, TAU); g.stroke();
  }
  g.setLineDash([]);
  g.restore();
}
function drawSpectateGhosts(g, view, spec, time){
  if (!spec || spec.full || !spec.fogOn) return;
  var ghosts = spec.ghosts || [];
  if (!ghosts.length) return;
  g.save();
  g.textAlign = 'center'; g.textBaseline = 'middle';
  for (var i = 0; i < ghosts.length; i++) {
    var gh = ghosts[i];
    var gx = num(gh[0], 0), gy = num(gh[1], 0);
    var pulse = 0.5 + 0.5 * Math.sin(time * 4.2 + i * 1.3);
    g.fillStyle = 'rgba(8,13,20,.72)';
    g.beginPath(); g.arc(gx, gy, 11 + pulse * 1.2, 0, TAU); g.fill();
    g.strokeStyle = 'rgba(178,199,220,' + (0.45 + 0.35 * pulse) + ')';
    g.lineWidth = 1.5; g.setLineDash([4, 4]); g.beginPath(); g.arc(gx, gy, 11 + pulse * 1.2, 0, TAU); g.stroke(); g.setLineDash([]);
    g.font = '900 12px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillStyle = 'rgba(210,225,242,.92)';
    g.fillText('?', gx, gy + 0.5);
  }
  g.restore();
}

/* ---------- 自动跟随目标（粘性 ≥3s；仅死亡/久未交战且有别处战斗才切） ---------- */
function camEventTime(e){ return e.at != null ? e.at : (e.t != null ? e.t / 60 : 0); }
function camCollectEvents(view, now, win, spec){
  var src = view.camEvents || view.fx || [], out = [];
  for (var i = 0; i < src.length; i++) {
    var e = src[i];
    if (!e || e.x == null) continue;
    var type = e.type;
    var w = type === 'death' ? 4.2 : type === 'hit' ? 2.4 : type === 'fire' ? 1.0 : type === 'pickup' ? 0.8 : 0;
    if (!w) continue;
    var t = camEventTime(e), age = now - t;
    if (age < 0 || age > win) continue;
    if (spec && !spec.full && !specSeesPoint(spec, e.x, e.y, view)) continue;
    out.push({ x: num(e.x, 0), y: num(e.y, 0), t: t, age: age, w: w, who: e.who, by: e.by, type: type });
  }
  return out;
}
function camTankUsable(view, t, i, spec){
  if (!t || !t.alive) return false;
  if (t.hidden || t.specHidden) return false;
  if (spec && !spec.full && t.specHidden) return false;
  var units = view && view.battle && view.battle.units;
  if (units && i < units.length && units[i] == null) return false;
  return true;
}
function camPickFromEvent(view, ev, spec, avoidKey){
  var tanks = view.tanks || [], best = -1, bd = 1e18;
  var cands = [];
  for (var i = 0; i < tanks.length; i++) if (camTankUsable(view, tanks[i], i, spec)) cands.push(i);
  if (!cands.length) return null;
  var tries = [ev.who, ev.by];
  for (var k = 0; k < tries.length; k++) {
    var wi = tries[k];
    if (wi == null || wi < 0 || wi >= tanks.length) continue;
    if (cands.indexOf(wi) < 0) continue;
    var key = tankKey(tanks[wi], wi);
    if (avoidKey && key === avoidKey && cands.length > 1) continue;
    return { tank: tanks[wi], idx: wi };
  }
  for (var j = 0; j < cands.length; j++) {
    var ci = cands[j], d = Math.hypot(tanks[ci].x - ev.x, tanks[ci].y - ev.y);
    if (d < bd) { bd = d; best = ci; }
  }
  if (best >= 0 && bd <= 360) return { tank: tanks[best], idx: best };
  return null;
}
function camPickAutoFollow(view, now, spec){
  var tanks = view.tanks || [];
  if (view.mode === 'live' && view.playerIdx >= 0) {
    var p = tanks[view.playerIdx];
    if (camTankUsable(view, p, view.playerIdx, spec)) return { tank: p, idx: view.playerIdx, reason: 'player' };
  }
  var cands = [];
  for (var i = 0; i < tanks.length; i++) if (camTankUsable(view, tanks[i], i, spec)) cands.push(i);
  if (!cands.length) return null;
  // 1) 最近 3.2s 战斗事件：死亡/命中权重高；优先参与者
  var evs = camCollectEvents(view, now, 3.2, spec);
  if (evs.length) {
    var score = {}, best = -1, bs = -1;
    for (var a = 0; a < evs.length; a++) {
      var ev = evs[a], w = ev.w * (1 - Math.min(1, ev.age / 4.2));
      var hit = false;
      if (ev.who != null && cands.indexOf(ev.who) >= 0) { score[ev.who] = (score[ev.who] || 0) + w * (ev.type === 'fire' ? 0.7 : 1.15); hit = true; }
      if (ev.by != null && cands.indexOf(ev.by) >= 0) { score[ev.by] = (score[ev.by] || 0) + w; hit = true; }
      if (!hit) {
        var near = -1, nd = 260 * 260;
        for (var c = 0; c < cands.length; c++) {
          var cc = cands[c], d2 = (tanks[cc].x - ev.x) * (tanks[cc].x - ev.x) + (tanks[cc].y - ev.y) * (tanks[cc].y - ev.y);
          if (d2 < nd) { nd = d2; near = cc; }
        }
        if (near >= 0) score[near] = (score[near] || 0) + w * 0.8;
      }
    }
    for (var b = 0; b < cands.length; b++) {
      var ci = cands[b], sc = score[ci] || 0;
      if (sc > bs) { bs = sc; best = ci; }
    }
    if (best >= 0) return { tank: tanks[best], idx: best, reason: 'combat' };
  }
  // 2) 最近的一对敌人：接战距离内取其中点附近；否则跟 A 队前线
  var A = [], B = [];
  for (var e = 0; e < cands.length; e++) { var t = tanks[cands[e]]; (t.team === 0 ? A : B).push(cands[e]); }
  if (A.length && B.length) {
    var ba = -1, bb = -1, bd = 1e18;
    for (var x = 0; x < A.length; x++) for (var y = 0; y < B.length; y++) {
      var ta = tanks[A[x]], tb = tanks[B[y]], ddx = ta.x - tb.x, ddy = ta.y - tb.y, dd = ddx * ddx + ddy * ddy;
      if (dd < bd) { bd = dd; ba = A[x]; bb = B[y]; }
    }
    if (ba >= 0 && bb >= 0) {
      if (Math.sqrt(bd) <= 900) {
        var mx = (tanks[ba].x + tanks[bb].x) / 2, my = (tanks[ba].y + tanks[bb].y) / 2;
        var pick = Math.hypot(tanks[ba].x - mx, tanks[ba].y - my) <= Math.hypot(tanks[bb].x - mx, tanks[bb].y - my) ? ba : bb;
        return { tank: tanks[pick], idx: pick, reason: 'pair' };
      }
      return { tank: tanks[ba], idx: ba, reason: 'front' };
    }
  }
  var list = A.length ? A : (B.length ? B : cands);
  if (list.length) return { tank: tanks[list[0]], idx: list[0], reason: 'front' };
  return null;
}
function camSetFollowKey(key, now, reason){
  var prev = state.camFollow && state.camFollow.key;
  state.camFollow = { key: key, since: now };
  if (prev !== key || reason === 'dead') {
    camFollowLog.push({ t: Math.round(now * 100) / 100, key: key, reason: reason || 'switch' });
    if (camFollowLog.length > 160) camFollowLog.shift();
  }
}
function pickStickyFollow(view, now, spec){
  var tanks = view.tanks || [];
  if (view.kind === 'royale') {
    // 吃鸡 FFA：自动跟随当前领先者（存活且击杀/伤害最高）；锁定保持不改；被淘汰自动回领先者
    var f0 = state.camFollow || (state.camFollow = { key: null, since: null });
    var ci0 = f0.key != null ? findTankIndexByKey(view, f0.key) : -1;
    var cur0 = (ci0 >= 0 && camTankUsable(view, tanks[ci0], ci0, spec)) ? tanks[ci0] : null;
    if (cur0) {
      if (f0.since == null || !isFinite(f0.since)) f0.since = now;
      if (now - f0.since < 2.5) return cur0;
    }
    var li0 = view.leaderIdx != null ? view.leaderIdx : -1;
    if (li0 < 0 || !camTankUsable(view, tanks[li0], li0, spec)) {
      for (var ri0 = 0; ri0 < tanks.length; ri0++) if (camTankUsable(view, tanks[ri0], ri0, spec)) { li0 = ri0; break; }
    }
    if (li0 >= 0 && tanks[li0]) {
      var lk0 = tankKey(tanks[li0], li0);
      if (!cur0 || lk0 !== f0.key) camSetFollowKey(lk0, now, f0.key ? 'switch' : 'pick');
      return tanks[li0];
    }
    state.camFollow = { key: null, since: null };
    return null;
  }
  if (view.mode === 'live' && view.playerIdx >= 0) {
    var p = tanks[view.playerIdx];
    if (camTankUsable(view, p, view.playerIdx, spec)) {
      var pk = tankKey(p, view.playerIdx);
      if (!state.camFollow || state.camFollow.key !== pk) camSetFollowKey(pk, now, 'player');
      return p;
    }
  }
  var f = state.camFollow || (state.camFollow = { key: null, since: null });
  var curIdx = f.key != null ? findTankIndexByKey(view, f.key) : -1;
  var cur = (curIdx >= 0 && camTankUsable(view, tanks[curIdx], curIdx, spec)) ? tanks[curIdx] : null;
  if (cur) {
    if (f.since == null || !isFinite(f.since)) f.since = now;
    var held = now - f.since;
    if (held < 3.0) return cur;
    var evs = camCollectEvents(view, now, 3.2, spec);
    var nearAge = 99, other = null, otherAge = 99;
    for (var i = 0; i < evs.length; i++) {
      var ev = evs[i], d = Math.hypot(ev.x - cur.x, ev.y - cur.y);
      if (d <= 320) { if (ev.age < nearAge) nearAge = ev.age; }
      else if (d > 380 && ev.age <= 1.6 && ev.age < otherAge) { other = ev; otherAge = ev.age; }
    }
    // 当前目标长时间（>2.4s）无交战，且别处 1.6s 内正在交火 → 才切换；否则保持粘性。
    if (nearAge > 2.4 && other) {
      var picked = camPickFromEvent(view, other, spec, f.key);
      if (picked) {
        var nk = tankKey(picked.tank, picked.idx);
        if (nk !== f.key) { camSetFollowKey(nk, now, 'switch'); return picked.tank; }
      }
    }
    return cur;
  }
  var auto = camPickAutoFollow(view, now, spec);
  if (auto) {
    camSetFollowKey(tankKey(auto.tank, auto.idx), now, f.key ? 'dead' : 'pick');
    return auto.tank;
  }
  state.camFollow = { key: null, since: null };
  return null;
}
function resolveLockedTank(view, now, spec){
  var lk = state.camLock;
  if (!lk) return null;
  var tanks = view.tanks || [];
  var idx = findTankIndexByKey(view, lk.key);
  var t = idx >= 0 ? tanks[idx] : null;
  if (t && view.kind === 'big') {
    // 大战场：锁定目标阵亡时保持锁定，显示复活倒计时；增援后继续跟随
    lk.x = t.x; lk.y = t.y; lk.idx = idx;
    lk.lastLabel = tankLabel(t, idx) + (t.alive ? '' : (t.respawnIn > 0 ? ' · 复活 ' + t.respawnIn.toFixed(1) + 's' : ' · 增援中'));
    if (!state.camFollow || state.camFollow.key !== lk.key) state.camFollow = { key: lk.key, since: now };
    return t;
  }
  if (t && view.kind === 'royale' && !t.alive) {
    // 吃鸡 FFA：被淘汰则解除锁定，回到跟随领先者
    state.camLock = null; state.camMode = 'follow';
    state.camFollow = { key: null, since: null };
    camFollowLog.push({ t: Math.round(now * 100) / 100, key: '', reason: 'lock_release' });
    if (camFollowLog.length > 160) camFollowLog.shift();
    camBtnSig = '';
    return null;
  }
  if (t && camTankUsable(view, t, idx, spec)) {
    lk.x = t.x; lk.y = t.y; lk.idx = idx;
    lk.lastLabel = tankLockLabel(view, idx, spec).label;
    if (!state.camFollow || state.camFollow.key !== lk.key) state.camFollow = { key: lk.key, since: now };
    return t;
  }
  var lx = lk.x != null ? lk.x : ARENA_W / 2, ly = lk.y != null ? lk.y : ARENA_H / 2;
  var best = -1, bd = 1e18;
  for (var i = 0; i < tanks.length; i++) {
    var a = tanks[i];
    if (!a || a.team !== lk.team || i === idx) continue;
    if (!camTankUsable(view, a, i, spec)) continue;
    var d = Math.hypot(a.x - lx, a.y - ly);
    if (d < bd) { bd = d; best = i; }
  }
  if (best >= 0) {
    var al = tanks[best], nk = tankKey(al, best);
    state.camLock = { key: nk, team: al.team, slot: al.slot, idx: best, x: al.x, y: al.y, lastLabel: tankLockLabel(view, best, spec).label };
    state.camFollow = { key: nk, since: now };
    camFollowLog.push({ t: Math.round(now * 100) / 100, key: nk, reason: 'lock_switch' });
    if (camFollowLog.length > 160) camFollowLog.shift();
    camBtnSig = '';
    return al;
  }
  state.camLock = null; state.camMode = 'follow';
  state.camFollow = { key: null, since: null };
  camFollowLog.push({ t: Math.round(now * 100) / 100, key: '', reason: 'lock_release' });
  if (camFollowLog.length > 160) camFollowLog.shift();
  camBtnSig = '';
  return null;
}
function computeCamera(view){
  var cssW = (els.cv && els.cv.clientWidth) || 960;
  var cssH = (els.cv && els.cv.clientHeight) || 640;
  if (!cssW || !isFinite(cssW)) cssW = 960;
  if (!cssH || !isFinite(cssH)) cssH = 640;
  var c = state.cam, now = view.time || 0, spec = view._spec || null;
  var pnow = perfNow(), dt = c.lastT > 0 ? pnow - c.lastT : 1 / 60;
  dt = clamp(dt, 0.001, 0.09); c.lastT = pnow;
  var lockTank = null;
  if (state.camLock) lockTank = resolveLockedTank(view, now, spec);
  var eff = camEffectiveMode();
  var base = camBaseSize(eff);
  var zmin = eff === 'overview' ? 1 : 0.75, zmax = 3;
  c.tzoom = clamp(c.tzoom || 1, zmin, zmax);
  c.zoom = clamp(c.zoom || 1, eff === 'overview' ? 1 : 0.75, zmax);
  function vpAt(z, mode){
    if (mode === 'overview') {
      var s0 = Math.min(cssW / ARENA_W, cssH / ARENA_H);
      return { w: cssW / (s0 * z), h: cssH / (s0 * z) };
    }
    return { w: base.w / z, h: base.h / z };
  }
  var vp = vpAt(c.zoom, eff), tvp = vpAt(c.tzoom, eff);
  var tcx, tcy;
  if (eff === 'overview') {
    tcx = c.tcx; tcy = c.tcy;
    var cl0 = clampCamCenter(tcx, tcy, tvp.w, tvp.h); tcx = cl0[0]; tcy = cl0[1];
    if (c.tzoom <= 1.0001) { tcx = ARENA_W / 2; tcy = ARENA_H / 2; c.tcx = tcx; c.tcy = tcy; }
  } else if (lockTank) {
    tcx = lockTank.x; tcy = lockTank.y;
  } else if (c.manual) {
    var cl1 = clampCamCenter(c.tcx, c.tcy, vp.w, vp.h); tcx = cl1[0]; tcy = cl1[1];
  } else {
    var ft = pickStickyFollow(view, now, spec);
    if (ft) { tcx = ft.x; tcy = ft.y; }
    else { tcx = ARENA_W / 2; tcy = ARENA_H / 2; }
  }
  var k = (camDrag.active && camDrag.moved) ? 22 : 8;
  var a = 1 - Math.exp(-k * dt);
  if (!c.init) {
    c.zoom = c.tzoom; c.cx = tcx; c.cy = tcy; c.init = true;
  } else {
    c.zoom += (c.tzoom - c.zoom) * a;
    c.cx += (tcx - c.cx) * a;
    c.cy += (tcy - c.cy) * a;
  }
  c.zoom = clamp(c.zoom, eff === 'overview' ? 1 : 0.75, zmax);
  vp = vpAt(c.zoom, eff);
  var cl2 = clampCamCenter(c.cx, c.cy, vp.w, vp.h); c.cx = cl2[0]; c.cy = cl2[1];
  c.x = c.cx - vp.w / 2; c.y = c.cy - vp.h / 2; c.w = vp.w; c.h = vp.h;
  return { mode: eff, x: c.x, y: c.y, w: vp.w, h: vp.h, sx: cssW / vp.w, sy: cssH / vp.h, ox: 0, oy: 0,
    cssW: cssW, cssH: cssH, avail: true, zoom: c.zoom, tzoom: c.tzoom,
    locked: state.camLock ? { key: state.camLock.key, team: state.camLock.team, slot: state.camLock.slot, label: state.camLock.lastLabel || '' } : null };
}

/* ---------- 镜头操作：全景 / 跟随 / 锁定 / 缩放 / 小地图 / HUD 芯片 ---------- */
function camCurView(){ return currentViewForCam(); }
function camContinuityZoom(mode){
  var curW = camNow ? camNow.w : (mode === 'overview' ? ARENA_W : Math.min(960, ARENA_W));
  var base = camBaseSize(mode);
  return clamp(base.w / Math.max(1, curW), mode === 'overview' ? 1 : 0.75, 3);
}
function setCameraOverview(quiet){
  if (!camAvailable() || state.mode === 'idle') return false;
  var c = state.cam;
  c.zoom = camContinuityZoom('overview'); c.tzoom = 1;
  state.camMode = 'overview'; state.camLock = null; c.manual = false; camDrag.active = false;
  state.camFollow = { key: null, since: null };
  c.tcx = ARENA_W / 2; c.tcy = ARENA_H / 2; c.init = true;
  camBtnSig = '';
  if (!quiet) toast('镜头：全景（整图适配；滚轮缩放，放大后可拖拽/点小地图；点坦克或编号锁定）');
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function setCameraFollow(quiet){
  if (!camAvailable() || state.mode === 'idle') return false;
  var c = state.cam;
  var wasLocked = !!state.camLock, wasManual = !!c.manual;
  var wasFollow = state.camMode === 'follow' && !wasLocked && !wasManual;
  if (wasLocked) {
    state.camFollow = { key: state.camLock.key, since: (state.lastDraw && state.lastDraw.time) || 0 };
  } else if (!wasFollow) {
    state.camFollow = { key: null, since: null };
  }
  if (state.camMode === 'overview') {
    c.zoom = camContinuityZoom('follow'); c.tzoom = 1;
    c.tcx = ARENA_W / 2; c.tcy = ARENA_H / 2;
  }
  if (!wasFollow) camFollowLog = [];
  state.camMode = 'follow'; state.camLock = null; c.manual = false; camDrag.active = false; c.init = true;
  camBtnSig = '';
  if (!quiet) toast(wasLocked ? '已解除锁定，恢复自动跟随' : (wasManual ? '已恢复自动跟随' : '镜头：跟随（自动跟随交战/玩家，目标粘性 ≥3s）'));
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function unlockCamera(quiet){
  if (!state.camLock) return false;
  var key = state.camLock.key;
  state.camFollow = { key: key, since: (state.lastDraw && state.lastDraw.time) || 0 };
  state.camLock = null; state.camMode = 'follow';
  state.cam.manual = false; state.cam.init = true; camBtnSig = '';
  if (!quiet) toast('🔓 已解除锁定，恢复自动跟随');
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function toggleCamera(){ return camEffectiveMode() === 'overview' ? setCameraFollow() : setCameraOverview(); }
function lockTankByIndex(idx, quiet){
  var view = camCurView();
  if (!view || !view.tanks || !view.tanks[idx]) return false;
  var t = view.tanks[idx];
  if (!t || !t.alive || t.hidden || t.specHidden || (view.battle && view.battle.units && view.battle.units[idx] == null)) {
    toast('该目标当前不可见或已阵亡，无法锁定', true); return false;
  }
  var c = state.cam, key = tankKey(t, idx), eff = camEffectiveMode();
  if (eff === 'overview') {
    c.zoom = clamp(camContinuityZoom('follow'), 0.75, 3);
    c.tzoom = clamp(Math.max(1.6, c.zoom), 1.6, 3);
  } else {
    c.tzoom = clamp(Math.max(1.6, c.tzoom || 1), 1.6, 3);
  }
  state.camMode = 'follow';
  var lockLab = tankLockLabel(view, idx, view._spec || null).label;
  state.camLock = { key: key, team: t.team, slot: t.slot, idx: idx, x: t.x, y: t.y, lastLabel: lockLab };
  c.manual = false; camDrag.active = false; c.init = true;
  state.camFollow = { key: key, since: view.time || 0 };
  camBtnSig = '';
  if (!quiet) toast('🔒 已锁定 ' + lockLab + '（再点其他坦克切换，或点「解锁/全景」）');
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function onHudChipClick(team, slot){
  var view = camCurView();
  if (!view || !view.tanks) return false;
  var idx = -1;
  for (var i = 0; i < view.tanks.length; i++) {
    var t = view.tanks[i];
    if (t && (t.team === 1 ? 1 : 0) === team && (t.slot != null ? t.slot : i) === slot) { idx = i; break; }
  }
  if (idx < 0) return false;
  return lockTankByIndex(idx);
}
function setCameraZoom(z, quiet){
  if (!camAvailable() || state.mode === 'idle' || !camNow) return false;
  var eff = camEffectiveMode(), min = eff === 'overview' ? 1 : 0.75;
  var c = state.cam, nz = clamp(num(z, 1), min, 3);
  if (Math.abs(nz - (c.tzoom || 1)) < 1e-4) return false;
  c.tzoom = nz;
  camBtnSig = '';
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function zoomCamera(factor, clientX, clientY){
  if (!camAvailable() || state.mode === 'idle' || !camNow) return false;
  var eff = camEffectiveMode(), min = eff === 'overview' ? 1 : 0.75, max = 3;
  var c = state.cam;
  var cur = c.tzoom || 1, nz = clamp(cur * factor, min, max);
  if (Math.abs(nz - cur) < 1e-4) return false;
  var cssW = camNow.cssW || 960, cssH = camNow.cssH || 640;
  var rect = null; try { rect = els.cv.getBoundingClientRect(); } catch (e) {}
  var useMouse = clientX != null && clientY != null && rect && rect.width > 0;
  var fx = 0.5, fy = 0.5, wx = camNow.x + camNow.w / 2, wy = camNow.y + camNow.h / 2;
  if (useMouse) {
    fx = clamp((clientX - rect.left) / rect.width, 0, 1);
    fy = clamp((clientY - rect.top) / rect.height, 0, 1);
    wx = camNow.x + fx * camNow.w; wy = camNow.y + fy * camNow.h;
  }
  c.tzoom = nz;
  if (eff === 'overview') {
    var s0 = Math.min(cssW / ARENA_W, cssH / ARENA_H), s = s0 * nz;
    var vw = cssW / s, vh = cssH / s;
    var cl = clampCamCenter(wx + (0.5 - fx) * vw, wy + (0.5 - fy) * vh, vw, vh);
    c.tcx = cl[0]; c.tcy = cl[1]; c.manual = false;
  } else if (c.manual && !state.camLock) {
    var bw = Math.min(960, ARENA_W), bh = Math.min(640, ARENA_H);
    var vw2 = bw / nz, vh2 = bh / nz;
    var cl2 = clampCamCenter(wx + (0.5 - fx) * vw2, wy + (0.5 - fy) * vh2, vw2, vh2);
    c.tcx = cl2[0]; c.tcy = cl2[1];
  }
  camBtnSig = '';
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function resetCameraZoom(){
  if (!camAvailable() || state.mode === 'idle') return;
  var c = state.cam;
  c.tzoom = 1;
  if (camEffectiveMode() === 'overview') { c.tcx = ARENA_W / 2; c.tcy = ARENA_H / 2; }
  camBtnSig = '';
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
}
function canvasCssPoint(e){
  if (!els.cv || !e || e.clientX == null || e.clientY == null) return null;
  var r = null; try { r = els.cv.getBoundingClientRect(); } catch (err) {}
  if (!r || !r.width || !r.height) return null;
  return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height };
}
function inMiniMap(x, y){ return !!(miniMapRect && x >= miniMapRect.x && x <= miniMapRect.x + miniMapRect.w && y >= miniMapRect.y && y <= miniMapRect.y + miniMapRect.h); }
function onMinimapClick(cx, cy){
  if (!miniMapRect || !camNow || !camNow.cssW) return false;
  var wx = clamp((cx - miniMapRect.x) / miniMapRect.w, 0, 1) * ARENA_W;
  var wy = clamp((cy - miniMapRect.y) / miniMapRect.h, 0, 1) * ARENA_H;
  var c = state.cam, eff = camEffectiveMode();
  if (eff === 'overview') {
    if ((c.tzoom || 1) <= 1.02) c.tzoom = 1.6;
    var cssW = camNow.cssW, cssH = camNow.cssH;
    var s0 = Math.min(cssW / ARENA_W, cssH / ARENA_H), s = s0 * c.tzoom;
    var vw = cssW / s, vh = cssH / s;
    var cl = clampCamCenter(wx, wy, vw, vh);
    c.tcx = cl[0]; c.tcy = cl[1]; c.manual = false;
  } else {
    if (state.camLock) { state.camLock = null; state.camMode = 'follow'; state.camFollow = { key: null, since: null }; }
    c.manual = true;
    var cl2 = clampCamCenter(wx, wy, camNow.w, camNow.h);
    c.tcx = cl2[0]; c.tcy = cl2[1];
  }
  camBtnSig = '';
  syncCamView(true);
  if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
  return true;
}
function tryLockAtClient(clientX, clientY){
  if (!camNow || !state.lastDraw || state.lastDraw.mode !== 'replay') return false;
  var pt = canvasCssPoint({ clientX: clientX, clientY: clientY });
  if (!pt || inMiniMap(pt.x, pt.y)) return false;
  var wx = camNow.x + pt.x / pt.w * camNow.w;
  var wy = camNow.y + pt.y / pt.h * camNow.h;
  var view = state.lastDraw, best = -1, bd = 1e18;
  for (var i = 0; i < view.tanks.length; i++) {
    var t = view.tanks[i];
    if (!t || !t.alive || t.hidden || t.specHidden) continue;
    if (view.battle && view.battle.units && view.battle.units[i] == null) continue;
    var d = Math.hypot(t.x - wx, t.y - wy);
    var rad = t.is_dummy ? 26 : 23;
    if (d <= rad && d < bd) { bd = d; best = i; }
  }
  if (best >= 0) return lockTankByIndex(best);
  return false;
}
function setCamLockText(lock){
  if (!els.camLockText) return;
  var txt = lock ? ('🔒 已锁定 ' + (lock.lastLabel || lock.key)) : '🔒 已锁定';
  var m = txt.match(/^(.*?)( · (?:🎯 )?悬赏 .*)$/);
  if (m && els.camLockText.innerHTML !== undefined) {
    els.camLockText.innerHTML = esc(m[1]) + '<span class="cam-bounty">' + esc(m[2]) + '</span>';
  } else if (els.camLockText.textContent !== txt) {
    els.camLockText.textContent = txt;
  }
}
function syncCamView(show, view, lockTank){
  var tools = els.camTools;
  if (!tools) return;
  if (!show || state.mode === 'idle') {
    if (!tools.hidden) tools.hidden = true;
    if (els.spectateBar) els.spectateBar.hidden = true;
    return;
  }
  var viewNow = view || camCurView();
  var lock = state.camLock;
  if (lock && viewNow) {
    var li = findTankIndexByKey(viewNow, lock.key);
    if (li >= 0 && viewNow.tanks[li]) {
      var ltk = viewNow.tanks[li];
      if (viewNow.kind === 'big' && !ltk.alive) lock.lastLabel = tankLabel(ltk, li) + (ltk.respawnIn > 0 ? ' · 复活 ' + ltk.respawnIn.toFixed(1) + 's' : ' · 增援中');
      else lock.lastLabel = tankLockLabel(viewNow, li, viewNow._spec || null).label;
    }
  }
  var eff = camEffectiveMode();
  var sig = [eff, lock ? lock.key : '', lock ? (lock.lastLabel || '') : '', state.cam.manual ? 1 : 0, (state.cam.tzoom || 1).toFixed(2), show ? 1 : 0].join('|');
  if (camBtnSig === sig && !tools.hidden) return;
  camBtnSig = sig;
  tools.hidden = false;
  if (els.btnCamOverview) {
    els.btnCamOverview.classList.toggle('on', eff === 'overview' && !lock);
    els.btnCamOverview.title = '全景：整张地图适配视口；滚轮缩放（1×~3×），放大后可拖拽 / 点小地图平移';
  }
  if (els.btnCamFollow) {
    els.btnCamFollow.classList.toggle('on', eff === 'follow' && !state.cam.manual && !lock);
    els.btnCamFollow.title = lock ? '切换回自动跟随（会解除锁定）' : (state.cam.manual ? '回到自动跟随（当前为手动拖动）' : '跟随：自动跟随交战/玩家（目标粘性 ≥3s；可点坦克或 HUD 编号锁定）');
  }
  if (els.camLockInfo) els.camLockInfo.hidden = !lock;
  if (els.camLockText) setCamLockText(lock);
  if (els.camZoomLabel) els.camZoomLabel.textContent = Math.round((state.cam.tzoom || 1) * 100) + '%';
}
function syncCamBtn(show){ syncCamView(show, camCurView()); }
function drawLockMarker(g, view, time){
  if (!state.camLock || !view || !view.tanks) return;
  var idx = findTankIndexByKey(view, state.camLock.key);
  if (idx < 0) return;
  var t = view.tanks[idx];
  if (!t || t.hidden || t.specHidden) return;
  if (!t.alive) { drawBigDeadLock(g, t, time); return; }
  var pulse = 0.5 + 0.5 * Math.sin(time * 5.5);
  var r = 27 + pulse * 2.2, col = '#ffd166';
  g.save();
  g.translate(t.x, t.y);
  g.strokeStyle = 'rgba(255,209,102,.5)';
  g.lineWidth = 2; g.setLineDash([6, 6]); g.lineDashOffset = -time * 26;
  g.beginPath(); g.arc(0, 0, r + 6, 0, TAU); g.stroke();
  g.setLineDash([]);
  g.strokeStyle = col; g.lineWidth = 2.8; g.lineCap = 'round';
  g.shadowColor = col; g.shadowBlur = 9;
  for (var k = 0; k < 4; k++) {
    var ang = k * Math.PI / 2 + Math.PI / 4;
    g.beginPath(); g.arc(0, 0, r + 10, ang - 0.26, ang + 0.26); g.stroke();
  }
  g.shadowBlur = 0;
  var lbl = state.camLock.lastLabel || '';
  if (lbl) {
    g.font = '800 9px "Microsoft YaHei","PingFang SC",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    var tw = g.measureText('🔒 ' + lbl).width + 14;
    var ly = -r - 30 - pulse * 2;
    g.fillStyle = 'rgba(34,26,10,.9)';
    roundRect(g, -tw / 2, ly - 8, tw, 16, 5); g.fill();
    g.strokeStyle = 'rgba(255,209,102,.7)'; g.lineWidth = 1;
    roundRect(g, -tw / 2, ly - 8, tw, 16, 5); g.stroke();
    g.fillStyle = '#ffe6a8';
    g.fillText('🔒 ' + lbl, 0, ly + 0.5);
  }
  g.restore();
}
function initCameraControls(){
  function on(id, fn){ var el = $(id); if (el) el.onclick = fn; }
  on('btnCamOverview', function(){ setCameraOverview(); });
  on('btnCamFollow', function(){ setCameraFollow(); });
  on('btnUnlock', function(){ unlockCamera(); });
  on('btnZoomOut', function(){ zoomCamera(1 / 1.25); });
  on('btnZoomIn', function(){ zoomCamera(1.25); });
  on('camZoomLabel', function(){ resetCameraZoom(); });
  if (els.spectateBar) {
    els.spectateBar.addEventListener('click', function(e){
      var b = e.target && e.target.closest ? e.target.closest('button[data-spectate]') : null;
      if (!b || b.disabled) return;
      var v = b.getAttribute('data-spectate');
      if (v !== 'all' && v !== 'A' && v !== 'B') return;
      state.spectate = v;
      spectateSig = '';
      var eff = camEffectiveMode();
      if (v === 'all') toast('观战视角：全知（显示全部单位与特效）');
      else toast('观战视角：' + v + ' 队视野（隐藏 ' + v + ' 队看不见的目标；4 秒敌踪显示 ?）');
      if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} }
    });
  }
  ['hudA', 'hudB'].forEach(function(id){
    var el = $(id);
    if (!el) return;
    el.addEventListener('click', function(e){
      var chip = e.target && e.target.closest ? e.target.closest('.hud-chip') : null;
      if (!chip) return;
      onHudChipClick(num(chip.dataset.team, 0), num(chip.dataset.slot, 0));
    });
  });
  if (els.cv) {
    els.cv.addEventListener('wheel', function(e){
      if (!camAvailable() || state.mode === 'idle') return;
      if (e.preventDefault) e.preventDefault();
      zoomCamera(e.deltaY > 0 ? 1 / 1.12 : 1.12, e.clientX, e.clientY);
    }, { passive: false });
    els.cv.title = '回放：点坦克锁定镜头 / 拖拽平移 / 滚轮缩放 / 点小地图移动镜头；实时：HUD 编号芯片可锁定，左键开火';
  }
}

function drawMinimap(g, view, cam, cssW, cssH, spec){
  var mw = clamp(Math.round(cssW * 0.15), 112, 190);
  var mh = Math.max(64, Math.round(mw * ARENA_H / ARENA_W));
  var mx = cssW - mw - 10, my = 10;
  miniMapRect = { x: mx, y: my, w: mw, h: mh };
  var key = (view.mapKey || '') + '|' + ARENA_W + 'x' + ARENA_H + '|' + mw + 'x' + mh;
  if (miniMapCache.key !== key || !miniMapCache.canvas) {
    var off = document.createElement('canvas');
    off.width = mw; off.height = mh;
    var mg = off.getContext('2d');
    if (mg) {
      mg.fillStyle = '#0a1119'; mg.fillRect(0, 0, mw, mh);
      var grid = view.grid, cw = mw / COLS, ch = mh / ROWS;
      if (grid) {
        for (var r = 0; r < ROWS; r++) for (var c = 0; c < COLS; c++) {
          var t = grid[r * COLS + c];
          if (!t) continue;
          mg.fillStyle = t === T_BRICK ? '#a34a33' : (t === T_STEEL ? '#93a8bd' : (t === T_WATER ? '#2d6f9e' : (t === T_GRASS ? '#3f7f3f' : '#666')));
          mg.fillRect(c * cw, r * ch, Math.ceil(cw), Math.ceil(ch));
        }
      }
    }
    miniMapCache = { key: key, canvas: off };
  }
  g.save();
  g.fillStyle = 'rgba(5,9,14,.88)';
  roundRect(g, mx - 2, my - 2, mw + 4, mh + 4, 8); g.fill();
  g.strokeStyle = 'rgba(120,160,200,.42)'; g.lineWidth = 1;
  roundRect(g, mx - 1.5, my - 1.5, mw + 3, mh + 3, 8); g.stroke();
  g.drawImage(miniMapCache.canvas, mx, my, mw, mh);
  for (const z of view.battle?.zones || []) {
    g.strokeStyle = TEAM_COLORS[z.team] || '#80ffdd'; g.lineWidth = 1.5;
    g.strokeRect(mx + z.x / ARENA_W * mw - 3, my + z.y / ARENA_H * mh - 3, 6, 6);
  }
  // 当前视窗框（全景未放大时整图可见 → 不画框）
  var x0 = clamp(cam.x, 0, ARENA_W), y0 = clamp(cam.y, 0, ARENA_H);
  var x1 = clamp(cam.x + cam.w, 0, ARENA_W), y1 = clamp(cam.y + cam.h, 0, ARENA_H);
  var vwPx = (x1 - x0) / ARENA_W * mw, vhPx = (y1 - y0) / ARENA_H * mh;
  if (vwPx < mw - 1.5 || vhPx < mh - 1.5) {
    g.strokeStyle = 'rgba(255,214,130,.95)'; g.lineWidth = 1.4;
    g.strokeRect(mx + x0 / ARENA_W * mw, my + y0 / ARENA_H * mh, Math.max(2, vwPx), Math.max(2, vhPx));
  }
  var ps = view.powerups || [];
  for (var i = 0; i < ps.length; i++) {
    var pp = ps[i];
    if (spec && spec.fogOn && !spec.full && !specSeesPoint(spec, num(pp.x, 0), num(pp.y, 0), view)) continue;
    var pm = powerupMetaOf(pp.type);
    g.fillStyle = pm ? pm.color : '#fff';
    g.beginPath(); g.arc(mx + num(pp.x, 0) / ARENA_W * mw, my + num(pp.y, 0) / ARENA_H * mh, 2.2, 0, TAU); g.fill();
  }
  var ts = view.tanks || [];
  var lockIdx = state.camLock ? findTankIndexByKey(view, state.camLock.key) : -1;
  for (var j = 0; j < ts.length; j++) {
    var tk = ts[j];
    if (!tk || !tk.alive || tk.hidden || tk.specHidden) continue;
    g.fillStyle = tk.is_player ? '#ffe066' : (tk.kit && tk.color ? tk.color : (tk.team === 0 ? '#ffb84d' : '#4db8ff'));
    g.beginPath(); g.arc(mx + tk.x / ARENA_W * mw, my + tk.y / ARENA_H * mh, tk.is_player ? 3 : 2.2, 0, TAU); g.fill();
    if (tk.kit && !tk.is_player) { g.strokeStyle = tk.team === 0 ? '#ffb84d' : '#4db8ff'; g.lineWidth = 1.1; g.stroke(); }
    if (tk.is_player) { g.strokeStyle = '#fff'; g.lineWidth = 1; g.stroke(); }
    if (j === lockIdx) { g.strokeStyle = '#ffd166'; g.lineWidth = 1.5; g.beginPath(); g.arc(mx + tk.x / ARENA_W * mw, my + tk.y / ARENA_H * mh, 5, 0, TAU); g.stroke(); }
  }
  // 4 秒敌踪 ?（观战 A/B 视野用回放 vghosts；实时玩家用 battle.ghosts）
  var ghosts = [];
  if (spec && spec.fogOn && !spec.full) ghosts = spec.ghosts || [];
  else if (view.mode === 'live' && view.battle && Array.isArray(view.battle.ghosts)) ghosts = view.battle.ghosts;
  g.font = '900 8px "Microsoft YaHei","PingFang SC",sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  for (var gi = 0; gi < ghosts.length; gi++) {
    var gh = ghosts[gi];
    g.fillStyle = 'rgba(178,199,220,.85)';
    g.fillText('?', mx + num(gh[0], 0) / ARENA_W * mw, my + num(gh[1], 0) / ARENA_H * mh);
  }
  g.restore();
}

/* ======================================================================
 * 13. 绘制：场景 / 待机界面
 * ==================================================================== */
function drawLiveOverlay(g, view){
  if (window.TankJuice) return; // 动态准星与飘字由 TankJuice.drawWorldOverlay 统一接管
}
var VX_KITS = ['铁卫','双星','苍鹰','游骑','夜行','堡垒','白鲸','指挥','蜂群','蛛网','雷鸣','回声'];
function vxHash(str){
  var h = 2166136261 >>> 0;
  for (var i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  return h >>> 0;
}
/* v17 高级画面：把对局车辆外观（kit/配色/重复车换色）在 Forge.battle 之前准备好。 */
function prepareTankVisuals(view){
  if (!view || !view.tanks) return;
  var kits = (view.battle && view.battle.kits) || [];
  var meta = view.meta || [];
  var seen = {};
  for (var i = 0; i < view.tanks.length; i++) {
    var tk = view.tanks[i];
    if (!tk) continue;
    var m = meta[i] || {};
    var kit = kits[i] || m.kit || tk.kit || '';
    if (!kit || !ARMOR_COLORS[kit]) {
      var key = String(m.id || m.name || 'tank') + '|' + i;
      kit = VX_KITS[vxHash(key) % VX_KITS.length];
    }
    tk.kit = kit;
    var dup = seen[kit] || 0; seen[kit] = dup + 1;
    tk.dupIdx = dup;
    tk.chassisColor = ARMOR_COLORS[kit] || tk.color;
    tk.color = armorColor(kit, dup);
    if (ARMOR_ART[kit] && !tk.kitRing) tk.kitRing = ARMOR_ART[kit].ring;
  }
}
function drawScene(view){
  var g = ctx;
  if (!g || !view) return;
  var time = view.time || 0;
  var grid = view.grid;
  var layer;
  if (window.TankJuice) window.TankJuice.syncBattleCues(view);
  var spec = buildSpectateSpec(view);
  if (spec && spec.fogOn && !spec.full) { applySpecHidden(view, spec); buildSpecEyes(view, spec); }
  else { applySpecHidden(view, null); }
  view._spec = spec;
  view.spectate = spec ? { side: spec.side, full: spec.full } : null;
  syncSpectateBar(view, spec);
  syncTacticsBar(view, spec);
  var cam = computeCamera(view);
  var shk = window.TankJuice ? window.TankJuice.getShake() : { x: 0, y: 0 };
  cam.shakeX = shk.x; cam.shakeY = shk.y;
  camNow = cam;
  prepareTankVisuals(view);
  if (view.mode === 'live') refreshMouseWorld();
  var cwDev = (els.cv && els.cv.width) || 960, chDev = (els.cv && els.cv.height) || 640;
  var dpr = (els.cv && els.cv.clientWidth) ? (cwDev / els.cv.clientWidth) : 1;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, cwDev, chDev);
  const gpuFrame=Forge.battle(view,cam,COLS,ROWS,e=>!(spec&&spec.fogOn&&!spec.full)||specSeesPoint(spec,e.x,e.y,view));
  if(!gpuFrame){
    layer=ensureMapLayer(grid,view.mapKey||'map');
    g.fillStyle = '#060a10';g.fillRect(0,0,cwDev,chDev);
  }
  // 世界 → 画布（3D 与 2D 共享同一微震偏移，保证血条/准星零漂移）
  g.setTransform(cam.sx * dpr, 0, 0, cam.sy * dpr,
                 (cam.ox + shk.x - cam.x * cam.sx) * dpr, (cam.oy + shk.y - cam.y * cam.sy) * dpr);
  if (layer) g.drawImage(layer, 0, 0);
  else if(!gpuFrame) { g.fillStyle = '#0a1018'; g.fillRect(0, 0, ARENA_W, ARENA_H); }
  if (view.terrain) drawTerrainLayer(g, view.terrain, time);
  var r, c, idx;
  // 大图水草烘焙到静态层，只重绘车身上方的草。
  if (!gpuFrame && grid && COLS<60) {
    for (r = 0; r < ROWS; r++) {
      var off = r * COLS;
      for (c = 0; c < COLS; c++) {
        if (grid[off + c] === T_WATER) drawWaterTile(g, c * TILE, r * TILE, time);
      }
    }
  }
  drawBattle(g,view);
  if(view.battle){
    var kits=view.battle.kits||[];
    var seenKits={};
    view.tanks.forEach((tank,i)=>{
      var unit=view.battle.units[i];
      tank.hidden=!unit || !!tank.specHidden;
      tank.is_dummy=!!(tank.dummy || (view.meta && view.meta[i] && view.meta[i].dummy) || (unit && unit.name==='木桩'));
      var kit=kits[i]||(unit&&unit.name)||'';
      if(kit){
        var dup=seenKits[kit]||0;
        seenKits[kit]=dup+1;
        tank.kit=kit;
        tank.dupIdx=dup;
        tank.chassisColor=ARMOR_COLORS[kit]||tank.color;
        tank.color=armorColor(kit,dup);
        if(ARMOR_ART[kit] && !tank.kitRing) tank.kitRing=ARMOR_ART[kit].ring;
      }
      if(!unit) return;
      tank.shield+=unit.guard;
      if(!tank.is_dummy){ tank.name+=' · '+unit.name; tank.tag=unit.style; }
    });
  }
  drawSpectateVision(g, view, spec, time);
  drawSpectateGhosts(g, view, spec, time);
  // 记录草丛内坦克所在格
  var tankCells = {};
  for (var ti = 0; ti < view.tanks.length; ti++) {
    var tk0 = view.tanks[ti];
    if (!tk0) continue;
    var cc = Math.floor(tk0.x / TILE), rr = Math.floor(tk0.y / TILE);
    if (cc >= 0 && cc < COLS && rr >= 0 && rr < ROWS) tankCells[rr * COLS + cc] = true;
  }
  // 回放按实际开火帧计算炮管后坐，倒拖进度条时也能还原。
  for (var event of view.fx || []) {
    if (event.type!=='fire' || event.who==null || !view.tanks[event.who]) continue;
    var age=time-event.t/60;
    if (age>=0 && age<.18) view.tanks[event.who].kick=4*(1-age/.18);
  }
  // 残骸 + 车体
  for (var w = 0; w < view.tanks.length; w++) {
    var tw = view.tanks[w];
    if (tw && !tw.hidden && !tw.alive) drawWreck(g, tw, time);
  }
  for (var b = 0; b < view.tanks.length; b++) {
    var tb = view.tanks[b];
    if (!tb || tb.hidden || !tb.alive) continue;
    var cellB = Math.floor(tb.y / TILE) * COLS + Math.floor(tb.x / TILE);
    var inGrass = !!(tankCells[cellB] && grid && grid[cellB] === T_GRASS);
    drawTankBody(g, tb, time, inGrass);
  }
  // 草丛（盖在坦克上方）
  if (grid) {
    for (r = 0; r < ROWS; r++) {
      var off2 = r * COLS;
      for (c = 0; c < COLS; c++) {
        if (!gpuFrame && grid[off2 + c] === T_GRASS && (COLS < 60 || tankCells[off2+c])) drawGrassTile(g, c * TILE, r * TILE, time, !!tankCells[off2 + c]);
      }
    }
  }
  // 车顶信息（血条/护盾/编号/玩家标记）
  var denseKind = (view.kind === 'big' || view.kind === 'royale');
  var lockIdxC = state.camLock ? findTankIndexByKey(view, state.camLock.key) : -1;
  var followIdxC = (!state.camLock && state.camMode === 'follow' && state.camFollow && state.camFollow.key) ? findTankIndexByKey(view, state.camFollow.key) : -1;
  var focusIdxC = lockIdxC >= 0 ? lockIdxC : followIdxC;
  for (var o = 0; o < view.tanks.length; o++) {
    var to = view.tanks[o];
    if (to && to.alive && !to.hidden) {
      if (denseKind) drawTankOverlay(g, to, time, { dense:true, ffa:view.kind==='royale', idx:o, focus:(o === focusIdxC || o === lockIdxC), labels:!!(camNow && camNow.zoom >= 1.6), kind:view.kind });
      else drawTankOverlay(g, to, time);
      if (!denseKind && view.battle && view.battle.bounty_on) { drawBountyBadge(g, to, o, view); drawReviveBadge(g, to, o, view); }
    }
  }
  if (view.kind === 'big') {
    for (var bdi = 0; bdi < view.tanks.length; bdi++) {
      var bdt = view.tanks[bdi];
      if (bdt && !bdt.hidden && !bdt.alive) drawBigRespawnTag(g, bdt, time);
    }
  }
  if (view.training) {
    for (var di = 0; di < view.tanks.length; di++) {
      var dtk = view.tanks[di];
      if (dtk && dtk.is_dummy && !dtk.alive && !dtk.hidden) drawDummyRespawn(g, dtk, view, time);
    }
  }
  // 子弹
  for (var bi = 0; bi < view.bullets.length; bi++) {
    var b = view.bullets[bi];
    if (spec && spec.fogOn && !spec.full && b.team !== spec.side && !specSeesPoint(spec, b.x, b.y, view)) continue;
    drawBullet(g, b, time);
  }
  // 道具
  for (var pi = 0; pi < view.powerups.length; pi++) {
    var pp = view.powerups[pi];
    if (spec && spec.fogOn && !spec.full && !specSeesPoint(spec, pp.x, pp.y, view)) continue;
    drawPowerup(g, pp, time);
  }
  // 特效
  var fx = view.fx || [];
  for (var fi = 0; fi < fx.length; fi++) {
    var e = fx[fi];
    if (!e) continue;
    if (spec && spec.fogOn && !spec.full && e.x != null && !specSeesPoint(spec, e.x, e.y, view)) continue;
    var at = (e.at != null) ? e.at : ((e.t != null ? e.t : 0) / 60);
    drawEffect(g, e, time - at, view);
    if (view.training && e.type === 'hit' && num(e.dmg, 0) >= 0.5) {
      var da = time - at;
      if (da >= 0 && da < 1.1) {
        var dtxt = '-' + (Math.round(num(e.dmg, 0) * 10) / 10);
        g.save();
        g.globalAlpha = clamp(1 - da / 1.1, 0, 1);
        g.font = '900 15px "Microsoft YaHei","PingFang SC",sans-serif';
        g.textAlign = 'center'; g.textBaseline = 'middle';
        var ddy = (e.y || 0) - 15 - da * 28 - ((e.at || 0) * 131 % 7);
        g.lineWidth = 4; g.strokeStyle = 'rgba(3,7,12,.9)'; g.lineJoin = 'round';
        g.strokeText(dtxt, e.x || 0, ddy);
        g.fillStyle = e.color === '#7fd8ff' ? '#9fe8ff' : '#ffe08a';
        g.fillText(dtxt, e.x || 0, ddy);
        g.restore();
      }
    }
  }
  // 暗角（高级画面由 GPU 后处理负责）
  if (!Forge.active) {
  g.save();
  var vcx = cam.x + cam.w / 2, vcy = cam.y + cam.h / 2;
  var vr0 = Math.min(cam.w, cam.h) * 0.36;
  var vr1 = Math.max(cam.w, cam.h) * 0.72;
  var vg = g.createRadialGradient(vcx, vcy, vr0, vcx, vcy, vr1);
  vg.addColorStop(0, 'rgba(0,0,0,0)');
  vg.addColorStop(1, 'rgba(0,0,0,.36)');
  g.fillStyle = vg;
  g.fillRect(cam.x, cam.y, cam.w, cam.h);
  g.restore();
  }
  // 集火标记（协作者指定目标）
  drawFocusMarkers(g, view, time);
  drawAbilities(g,view);
  drawLockMarker(g, view, time);
  // 战斗打击感世界层（动态装填准星 / 命中 X 标 / 飘字伤害 / 赏金箱空投预告）
  if (window.TankJuice) window.TankJuice.drawWorldOverlay(g, view, view.mode === 'live' && !view.done ? input.mouse : null, ARENA_W, ARENA_H);
  // 屏幕层：受击红边 + 低血警报 + 血战边 + 战局横幅 + 小地图
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  if (window.TankJuice) window.TankJuice.drawScreenOverlay(g, cam.cssW, cam.cssH, view);
  if (cam.avail && view.mode !== 'idle') drawMinimap(g, view, cam, cam.cssW, cam.cssH, spec);
  else miniMapRect = null;
  syncCamView(true, view);
  state.lastDraw = view;
}
function drawFocusMarkers(g, view, time){
  var focus = view.focus;
  if (!focus || !view.tanks || !view.tanks.length) return;
  for (var team = 0; team < 2; team++) {
    var fi = Math.round(num(focus[team], -1));
    if (fi < 0 || fi >= view.tanks.length) continue;
    var tk = view.tanks[fi];
    if (!tk || !tk.alive || tk.team === team) continue;
    if (tk.hidden || tk.specHidden) continue;
    var col = TEAM_COLORS[team];
    var pulse = 0.5 + 0.5 * Math.sin(time * 6 + team * 1.7);
    if (view.tanks.length>8) {
      g.save();g.translate(tk.x,tk.y);
      g.strokeStyle=col;g.lineWidth=2.5;g.globalAlpha=.7+.3*pulse;
      for (var j=0;j<4;j++){
        g.rotate(Math.PI/2);g.beginPath();g.moveTo(13,23);g.lineTo(23,23);g.lineTo(23,13);g.stroke();
      }
      g.restore();continue;
    }
    // 目标环：脉冲虚线 + 四角括号
    g.save();
    g.translate(tk.x, tk.y);
    g.strokeStyle = hexA(col, 0.5 + 0.38 * pulse);
    g.lineWidth = 2.2;
    g.setLineDash([7, 6]);
    g.lineDashOffset = -time * 28;
    g.beginPath(); g.arc(0, 0, 27 + pulse * 2.2, 0, TAU); g.stroke();
    g.setLineDash([]);
    g.lineWidth = 2;
    g.strokeStyle = 'rgba(255,255,255,' + (0.5 + 0.35 * pulse) + ')';
    for (var k = 0; k < 4; k++) {
      var ang = k * Math.PI / 2 + Math.PI / 4;
      g.beginPath();
      g.arc(0, 0, 31 + pulse * 1.5, ang - 0.28, ang + 0.28);
      g.stroke();
    }
    g.restore();
    // 上方菱形准星 + 「集火」标签
    var my = Math.max(30, tk.y - 63 - pulse * 3);
    g.save();
    g.translate(tk.x, my);
    var sr = 8 + pulse * 1.8;
    g.shadowColor = col;
    g.shadowBlur = 12;
    g.fillStyle = col;
    g.beginPath();
    g.moveTo(0, -sr - 5);
    g.lineTo(sr, 0);
    g.lineTo(0, sr + 5);
    g.lineTo(-sr, 0);
    g.closePath();
    g.fill();
    g.shadowBlur = 0;
    g.strokeStyle = 'rgba(6,10,15,.72)';
    g.lineWidth = 1.3;
    g.stroke();
    g.strokeStyle = '#ffffff';
    g.lineWidth = 1.8;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(-4.6, 0); g.lineTo(4.6, 0);
    g.moveTo(0, -4.8); g.lineTo(0, 4.8);
    g.stroke();
    var label = '集火';
    g.font = '900 9px "Microsoft YaHei","PingFang SC",sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    var tw = g.measureText(label).width + 11;
    var rightSide = tk.x < ARENA_W - 78;
    var px = rightSide ? (sr + 7) : -(sr + 7 + tw);
    g.fillStyle = col;
    roundRect(g, px, -8, tw, 15, 4.5); g.fill();
    g.strokeStyle = 'rgba(6,10,15,.65)';
    g.lineWidth = 1;
    roundRect(g, px + 0.5, -7.5, tw - 1, 14, 4.5); g.stroke();
    g.fillStyle = team === 1 ? '#04182b' : '#241505';
    g.fillText(label, px + tw / 2, 0);
    g.restore();
  }
}
function drawPanel(g, x, y, w, h){
  g.save();
  g.fillStyle = 'rgba(9,15,24,.72)';
  roundRect(g, x, y, w, h, 14); g.fill();
  g.strokeStyle = 'rgba(52,78,105,.72)';
  g.lineWidth = 1;
  roundRect(g, x + 0.5, y + 0.5, w - 1, h - 1, 14); g.stroke();
  g.restore();
}
function drawIdle(time){
  var g = ctx;
  if (!g) return;
  var abHud1 = document.getElementById('abHud');
  if (abHud1 && abHud1.hidden) abHud1.hidden = false;
  hideCustomReplayHud();
  hideBountyUi();
  ensureDefaultArena();
  camNow = null;
  miniMapRect = null;
  syncCamView(false);
  syncSpectateBar(null, null);
  syncTacticsBar(null, null);
  if(Forge.idle(g,COLS,ROWS,fleet,state.slots,time))return;
  var cwDev = (els.cv && els.cv.width) || 960, chDev = (els.cv && els.cv.height) || 640;
  g.setTransform(cwDev / ARENA_W, 0, 0, chDev / ARENA_H, 0, 0);
  time = time || 0;
  g.save();
  g.clearRect(0, 0, ARENA_W, ARENA_H);
  var bg = g.createLinearGradient(0, 0, ARENA_W, ARENA_H);
  bg.addColorStop(0, '#0a111b');
  bg.addColorStop(0.5, '#0c1522');
  bg.addColorStop(1, '#080e16');
  g.fillStyle = bg;
  g.fillRect(0, 0, ARENA_W, ARENA_H);
  // 网格
  g.strokeStyle = 'rgba(110,150,200,.055)';
  g.lineWidth = 1;
  for (var x = 0; x <= ARENA_W; x += 40) {
    g.beginPath(); g.moveTo(x + 0.5, 0); g.lineTo(x + 0.5, ARENA_H); g.stroke();
  }
  for (var y = 0; y <= ARENA_H; y += 40) {
    g.beginPath(); g.moveTo(0, y + 0.5); g.lineTo(ARENA_W, y + 0.5); g.stroke();
  }
  // 中央光
  var glow = g.createRadialGradient(480, 250, 20, 480, 300, 520);
  glow.addColorStop(0, 'rgba(255,184,77,.12)');
  glow.addColorStop(0.45, 'rgba(77,184,255,.07)');
  glow.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = glow;
  g.fillRect(0, 0, ARENA_W, ARENA_H);
  // 四角
  g.lineWidth = 2.5;
  g.strokeStyle = 'rgba(255,184,77,.5)';
  g.beginPath(); g.moveTo(20, 46); g.lineTo(20, 20); g.lineTo(46, 20); g.stroke();
  g.strokeStyle = 'rgba(77,184,255,.5)';
  g.beginPath(); g.moveTo(ARENA_W - 46, 20); g.lineTo(ARENA_W - 20, 20); g.lineTo(ARENA_W - 20, 46); g.stroke();
  g.strokeStyle = 'rgba(255,184,77,.28)';
  g.beginPath(); g.moveTo(20, ARENA_H - 46); g.lineTo(20, ARENA_H - 20); g.lineTo(46, ARENA_H - 20); g.stroke();
  g.strokeStyle = 'rgba(77,184,255,.28)';
  g.beginPath(); g.moveTo(ARENA_W - 46, ARENA_H - 20); g.lineTo(ARENA_W - 20, ARENA_H - 20); g.lineTo(ARENA_W - 20, ARENA_H - 46); g.stroke();
  // 下局地图提示（待机画面固定 3:2，地图尺寸在开战后由全景/镜头跟随体现）
  var sm0 = sizeMeta(state.mapSize);
  if (sm0) {
    var hasPlayer = (state.slots.A || []).indexOf(PLAYER_ID) >= 0 || (state.slots.B || []).indexOf(PLAYER_ID) >= 0;
    g.textAlign = 'right';
    g.textBaseline = 'alphabetic';
    g.font = '700 10px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillStyle = '#ffcf8a';
    g.fillText('下局地图：' + sm0.label + (hasPlayer ? ' · 实时跟随玩家' : ' · 观战全景') + ' · 可缩放/锁定', ARENA_W - 26, 84);
  }
  // 标题
  g.textAlign = 'center';
  g.textBaseline = 'alphabetic';
  g.font = '700 11px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = 'rgba(255,184,77,.9)';
  g.fillText('T A N K   B A T T L E   ·   M A Z E   A R E N A', ARENA_W / 2, 126);
  g.font = '900 46px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#f4f8fd';
  g.shadowColor = 'rgba(255,184,77,.5)';
  g.shadowBlur = 28;
  g.fillText('准备开战', ARENA_W / 2, 186);
  g.shadowBlur = 0;
  g.font = '14px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#a9bbd0';
  g.fillText('在左侧配置 A / B 阵容（每队 1~10 台 · 地图可选 小/中/大/超大/前线/战区）→ 点击「开始对局」', ARENA_W / 2, 224);
  // 状态行
  var status, sc = '#8ea3ba';
  var failN = botsFailedCount();
  var retrying = !!botsRetryTimer;
  var maxRetry = BOTS_RETRY_DELAYS.length;
  if (!state.botsLoaded && !state.botsError) status = '正在读取算法库…';
  else if (state.botsError && !state.bots.length) {
    status = '算法库加载失败：' + String(state.botsError).slice(0, 40) +
      (retrying ? ' · 正在自动重试（' + botsRetryCount + '/' + maxRetry + '）…' : ' · 请点右上角「重新扫描算法」');
    sc = retrying ? '#ffcf8a' : '#ff9a8f';
  }
  else if (state.botsLoaded && !state.bots.length) { status = '算法库为空 · 把 .py 放进 bots/ 文件夹后点「重新扫描算法」'; sc = '#ffcf8a'; }
  else if (state.bots.length && failN > 0) {
    status = '有 ' + failN + ' 个算法加载失败' + (retrying ? ' · 正在自动重试（' + botsRetryCount + '/' + maxRetry + '）…' : ' · 修复后点「重新扫描算法」');
    sc = retrying ? '#ffcf8a' : '#ff9a8f';
  }
  else if (state.bots.length && state.botsError) { status = '算法库就绪 · 已发现 ' + state.bots.length + ' 个算法（最近一次刷新失败，仍使用旧列表）'; sc = '#ffcf8a'; }
  else if (state.bots.length) { status = '算法库就绪 · 已发现 ' + state.bots.length + ' 个算法 · 全 bot 自动回放 / 含 🎮 玩家实时对战'; sc = '#7f9bb5'; }
  else status = '等待算法库…';
  g.font = '12px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = sc;
  g.fillText(status, ARENA_W / 2, 254);
  // 地图元素
  drawPanel(g, 140, 280, 680, 114);
  g.textAlign = 'left';
  g.font = '700 12px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#ffb84d';
  g.fillText('🗺  地图元素（7 种 · 覆盖在空地上，不挡路）', 164, 305);
  var tiles = [
    { label: '砖墙 · 可碎', draw: function(px2, py2){ drawBrickTile(g, px2, py2); } },
    { label: '钢墙 · 弹射', draw: function(px2, py2){ drawSteelTile(g, px2, py2); } },
    { label: '水 · 可穿行', draw: function(px2, py2){ drawWaterTile(g, px2, py2, time); } },
    { label: '草丛 · 隐蔽', draw: function(px2, py2){ drawGrassTile(g, px2, py2, time, false); } },
    { label: '泥沼 · 减速', draw: function(px2, py2){ drawTerrainTile(g, px2, py2, TERRAIN_MUD, time, 1); } },
    { label: '冰面 · 提速', draw: function(px2, py2){ drawTerrainTile(g, px2, py2, TERRAIN_ICE, time, 1); } },
    { label: '加速带 · 冲刺', draw: function(px2, py2){ drawTerrainTile(g, px2, py2, TERRAIN_BOOST, time, 1); } }
  ];
  tiles.forEach(function(t, i){
    var cx = 140 + 680 * (i + 0.5) / tiles.length;
    t.draw(cx - 16, 322);
    g.textAlign = 'center';
    g.textBaseline = 'alphabetic';
    g.font = '600 10.5px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillStyle = '#b8c7d9';
    g.fillText(t.label, cx, 376);
  });
  // 道具
  drawPanel(g, 140, 408, 680, 108);
  g.textAlign = 'left';
  g.font = '700 12px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#c792ea';
  g.fillText('🎁  战场道具（每约 8s 刷新 1 个，存活 18s · 共 10 种）', 164, 433);
  POWERUP_META.forEach(function(meta, i){
    var cx = 140 + 680 * (i + 0.5) / POWERUP_META.length;
    var cy = 462;
    g.save();
    var halo = g.createRadialGradient(cx, cy, 1, cx, cy, 22);
    halo.addColorStop(0, hexA(meta.color, 0.35));
    halo.addColorStop(1, hexA(meta.color, 0));
    g.fillStyle = halo;
    g.beginPath(); g.arc(cx, cy, 22, 0, TAU); g.fill();
    g.fillStyle = 'rgba(5,9,14,.9)';
    g.beginPath(); g.arc(cx, cy, 12.5, 0, TAU); g.fill();
    g.strokeStyle = meta.color;
    g.lineWidth = 2;
    g.shadowColor = meta.color;
    g.shadowBlur = 8;
    g.beginPath(); g.arc(cx, cy, 12, 0, TAU); g.stroke();
    g.shadowBlur = 0;
    g.font = '13px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji","Microsoft YaHei",sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(meta.icon, cx, cy + 1);
    g.restore();
    g.textAlign = 'center';
    g.textBaseline = 'alphabetic';
    g.font = '700 10px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillStyle = meta.color;
    g.fillText(meta.name, cx, 491);
    g.font = '8.5px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillStyle = '#7f92a8';
    g.fillText(meta.desc, cx, 504);
  });
  // 底部提示
  g.textAlign = 'center';
  g.font = '600 11.5px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#a3b5c9';
  g.fillText('🎮 玩家操作：WASD / 方向键 移动  ·  鼠标瞄准  ·  左键开火 · Q / E 技能 · 空格大招', ARENA_W / 2, 548);
  g.font = '10.5px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = '#647a91';
  g.fillText('血量 120 · 重炮 24 / 速射 12 · 泥沼减速 / 冰面·加速带提速 · 10 种道具 · 90 秒时间到比总血量', ARENA_W / 2, 572);
  g.textAlign = 'right';
  g.font = '9px "Microsoft YaHei","PingFang SC",sans-serif';
  g.fillStyle = 'rgba(120,145,175,.55)';
  g.fillText('v2.0 · 4399 风格迷宫战场', ARENA_W - 24, ARENA_H - 16);
  g.restore();
}

/* ======================================================================
 * 14. 主循环 / 渲染入口
 * ==================================================================== */
function setupCanvas(){
  els.cv = els.cv || document.getElementById('cv');
  if (!els.cv) return;
  try { ctx = els.cv.getContext('2d', {alpha:true, willReadFrequently:false}); } catch (e) { ctx = null; }
  resizeCanvas();
}
function resizeCanvas(){
  if (!els.cv) return;
  var rect = null;
  try { rect = els.cv.getBoundingClientRect ? els.cv.getBoundingClientRect() : null; } catch (e) { rect = null; }
  var w = (rect && rect.width) ? rect.width : (els.cv.clientWidth || ARENA_W);
  if (!w || !isFinite(w)) w = ARENA_W;
    var d = Forge.ratio(window.devicePixelRatio||1,pixelCap);
    var tw = Math.max(240, Math.round(w * d));
    var th = Math.max(160, Math.round(w * 2 / 3 * d));
    if (els.cv.style) { try { els.cv.style.aspectRatio = '3 / 2'; } catch (e) {} }
  lastCssW = w;
  lastDpr = d;
  if (els.cv.width !== tw || els.cv.height !== th) {
    els.cv.width = tw;
    els.cv.height = th;
  }
    if (ctx) {
      // 画布固定 3:2 视口（960×640 逻辑坐标）；对局由 drawScene 按镜头重新设变换。
      try { ctx.setTransform(tw / 960, 0, 0, th / 640, 0, 0); } catch (e) {}
    }
}
function maybeResize(){
  if (!els.cv) return;
  var w = els.cv.clientWidth;
  var d = Forge.ratio(window.devicePixelRatio||1,pixelCap);
  if ((w && Math.abs(w - lastCssW) > 1) || d !== lastDpr) resizeCanvas();
}
function renderOnce(){
  var now = performance.now();
  try {
    if (Forge.menu) return;
    if (state.mode === 'replay' && state.replay && state.prep) {
      var prep0 = state.prep, kind0 = prep0.kind || 'match';
      var view = kind0 === 'royale' ? buildRoyaleView(state.frame) : buildReplayView(state.frame);
      if (view) {
        if (kind0 === 'royale') { drawRoyaleScene(view); updateRoyaleHud(view); }
        else {
          drawScene(view);
          if (kind0 === 'big') updateBigHud(view);
          else updateHud(view.tanks, view.time, view.timeLimit, view.seed, view.battle);
        }
        updateReplayTimeUI(view.time);
      } else drawIdle(now / 1000);
    } else if (state.mode === 'live' && state.live) {
      renderLiveFrame(now);
    } else {
      ensureDefaultArena();
      drawIdle(now / 1000);
      updateIdlePreviewHud();
    }
  } catch (err) {
    if (!state.loopError) {
      state.loopError = String((err && err.stack) || err);
      try { console.error('[tank] render error', err); } catch (e) {}
    }
  }
  syncStatusUI();
}
function tick(now){
  if (typeof now !== 'number' || !isFinite(now)) now = performance.now();
  if (!lastTick) lastTick = now - 16;
  var dt = (now - lastTick) / 1000;
  if (dt < 0.002) return;
  lastTick = now;
  if (dt > 0.12) dt = 0.12;
  frameCount++;
  try {
    if (state.mode === 'replay' && state.replay && state.prep) {
      if (state.playing && !state.loading) {
        var maxF = state.prep.maxFrame;
        state.frame += dt * ((state.prep && state.prep.fps) || 60) * state.speed;
        var ended = false;
        if (state.frame >= maxF) {
          state.frame = maxF;
          if (!state.prep.streaming) { state.playing = false; ended = true; }
        }
        replayAudioAdvance();
        if (ended) onReplayEnd();
      }
      var pkind = state.prep.kind || 'match';
      var view = pkind === 'royale' ? buildRoyaleView(state.frame) : buildReplayView(state.frame);
      if (view) {
        if (pkind === 'royale') { drawRoyaleScene(view); updateRoyaleHud(view); }
        else {
          drawScene(view);
          if (pkind === 'big') updateBigHud(view);
          else updateHud(view.tanks, view.time, view.timeLimit, view.seed, view.battle);
        }
        updateReplayTimeUI(view.time);
      } else {
        drawIdle(now / 1000);
      }
    } else if (state.mode === 'live' && state.live) {
      renderLiveFrame(now);
    } else {
      ensureDefaultArena();
      drawIdle(now / 1000);
      updateIdlePreviewHud();
    }
    if (frameCount%10===0) syncStatusUI();
    if ((frameCount % 20) === 0) maybeResize();
  } catch (err) {
    if (!state.loopError) {
      state.loopError = String((err && err.stack) || err);
      try { console.error('[tank] tick error', err); } catch (e) {}
    }
  }
}
var sampleStart=0, samples=0, pixelCap=2, lastPaint=0, slowSamples=0, steadySamples=0;
function loop(ts){
  requestAnimationFrame(loop);
  if (document.hidden) return;
  if(Forge.menu){Forge.paint(ts);lastTick=0;return}
  var active = state.mode==='live' ? state.live && !state.live.done : state.playing;
  const isDeluxe = !!Forge.config.deluxe;
  // 目标帧率：设置值受显示器刷新率上限约束（60Hz 屏不可能跑 120）；用累加器节拍，避免“跳过一帧就掉到半帧率”。
  // 经典 2D 画面保持旧节奏（按刷新率绘制，避免镜头平滑/测试行为变化）；高级画面才按目标帧率节拍。
  const target = (isDeluxe && Forge.config.cap) ? Forge.targetFps() : 0;
  const minGap = active ? (isDeluxe ? (target ? Math.max(0, 1000/target - 1.2) : 0) : 8.45) : 49;
  if (lastTick && ts - lastPaint < minGap) return;
  if (target) {
    lastPaint = Math.min(ts, lastPaint + 1000/target);
    if (ts - lastPaint > 1000/target) lastPaint = ts;
  } else lastPaint = ts;
  tick(ts);
  var meter=$('fpsReadout');
  if (!active || state.loading) {
    sampleStart=0;slowSamples=steadySamples=0;
    meter.hidden=true;
    return;
  }
  if (!sampleStart || ts-sampleStart>1800) { sampleStart=ts; samples=0; return; }
  samples++;
  if (ts-sampleStart>=1000) {
    var fps=Math.round(samples*1000/(ts-sampleStart));
    meter.hidden=!(Forge.config.fps || Forge.config.deluxe); // 高级画面默认显示 FPS/JS/GPU 性能条
    var pf=Forge.perf?Forge.perf():null;
    var tgtTxt=target?(target+' 目标'):'不限';
    var hzTxt=Forge.refresh?('屏 '+Forge.refresh()+'Hz'):'';
    var capNote=(Forge.config.cap && Forge.refresh && Forge.config.cap>Forge.refresh)?'（设置 '+Forge.config.cap+' 受屏上限）':'';
    if (Forge.config.deluxe && pf) {
      meter.textContent=fps+'/'+(target||'∞')+' FPS · JS '+(pf.cpuMs||0)+'ms'+(pf.gpuMs?(' · GPU '+pf.gpuMs+'ms'):'');
      meter.title='高级画面：WebGL2 HDR + Bloom + FXAA · 目标 '+tgtTxt+capNote+' · '+hzTxt+' · 渲染 '+((pf.res||[]).join('×'))+' · '+((pf.draws||0))+' draw · GPU '+((pf.gpu||'')||'');
    } else {
      meter.textContent=fps+' FPS';
      meter.title='经典画面（2D Canvas）';
    }
    // 持续掉帧时先减少超采样，不改变物理步长或鼠标坐标。
    var aim=Forge.config.deluxe?(target||60):60;
    if (!Forge.config.deluxe) {
      if(fps<52 && lastDpr>1){pixelCap=Math.max(.7,lastDpr-.25);resizeCanvas()}
    } else if (Forge.config.auto) {
      // 开局编译、窗口缩放时的短暂波动不降档。恢复时留足余量，避免反复切换。
      slowSamples=fps<aim-7 ? slowSamples+1 : 0;
      steadySamples=fps>=aim-2 ? steadySamples+1 : 0;
      const target=Forge.ratio(window.devicePixelRatio||1,2.5);
      if (slowSamples>=2 && lastDpr>.7) {
        pixelCap=Math.max(.7,lastDpr-.25);
        slowSamples=steadySamples=0;
        resizeCanvas();
      } else if (steadySamples>=8 && lastDpr<target) {
        pixelCap=Math.min(target,lastDpr+.25);
        slowSamples=steadySamples=0;
        resizeCanvas();
      }
    }
    sampleStart=ts;
    samples=0;
  }
}

/* ======================================================================
 * 15. 输入 / 事件绑定
 * ==================================================================== */
function refreshMouseWorld(){
  var m = input.mouse;
  if (m.cx == null) return;
  var c = camNow;
  if (c && c.sx) {
    m.x = clamp(c.x + (m.cx - c.ox) / c.sx, 0, ARENA_W);
    m.y = clamp(c.y + (m.cy - c.oy) / c.sy, 0, ARENA_H);
    return;
  }
  var el = els.cv;
  if (!el) return;
  var w = el.clientWidth || ARENA_W, h = el.clientHeight || ARENA_H;
  m.x = clamp(m.cx * ARENA_W / w, 0, ARENA_W);
  m.y = clamp(m.cy * ARENA_H / h, 0, ARENA_H);
}
function updateMouseFromEvent(e){
  if (!els.cv || !e) return;
  var rect = null;
  try { rect = els.cv.getBoundingClientRect ? els.cv.getBoundingClientRect() : null; } catch (err) { rect = null; }
  if (!rect) rect = { left: 0, top: 0, width: ARENA_W, height: ARENA_H };
  if (e.clientX != null && e.clientY != null) {
    input.mouse.cx = e.clientX - rect.left;
    input.mouse.cy = e.clientY - rect.top;
  }
  input.mouse.seen = true;
  input.mouse.inside = true;
  refreshMouseWorld();
}
function onCanvasPointerMove(e){
  if (camDrag.active && camNow) {
    if (e && e.clientX != null) {
      var dx = e.clientX - camDrag.sx, dy = e.clientY - camDrag.sy;
      if (!camDrag.moved && Math.hypot(dx, dy) >= 6) {
        camDrag.moved = true;
        if (state.camLock) { state.camLock = null; state.camMode = 'follow'; state.camFollow = { key: null, since: null }; }
      }
      if (camDrag.moved) {
        var cw = camNow.cssW || 1, ch = camNow.cssH || 1;
        var wdx = dx / cw * camNow.w, wdy = dy / ch * camNow.h;
        var cl = clampCamCenter(camDrag.cx - wdx, camDrag.cy - wdy, camNow.w, camNow.h);
        state.cam.tcx = cl[0]; state.cam.tcy = cl[1];
        state.cam.manual = camEffectiveMode() !== 'overview';
        state.cam.init = true;
        camBtnSig = '';
      }
    }
    if (e && e.preventDefault) e.preventDefault();
    return;
  }
  updateMouseFromEvent(e);
}
function onCanvasPointerLeave(){
  input.mouse.inside = false;
}
function onCanvasPointerDown(e){
  var pt = canvasCssPoint(e);
  if (pt && camNow && inMiniMap(pt.x, pt.y)) {
    onMinimapClick(pt.x, pt.y);
    if (e && e.preventDefault) e.preventDefault();
    return;
  }
  if (state.mode === 'replay' && camNow) {
    camDrag.active = true;
    camDrag.moved = false;
    camDrag.sx = (e && e.clientX != null) ? e.clientX : 0;
    camDrag.sy = (e && e.clientY != null) ? e.clientY : 0;
    camDrag.cx = camNow.x + camNow.w / 2;
    camDrag.cy = camNow.y + camNow.h / 2;
    input.mouse.down = false;
    if (e && e.preventDefault) e.preventDefault();
    try { if (els.cv && els.cv.focus) els.cv.focus({ preventScroll: true }); } catch (err) { try { if (els.cv && els.cv.focus) els.cv.focus(); } catch (e2) {} }
    return;
  }
  updateMouseFromEvent(e);
  if (e && (e.button === 0 || e.pointerType === 'touch' || e.button == null)) input.mouse.down = true;
  if (e && e.preventDefault) e.preventDefault();
  try { if (els.cv && els.cv.focus) els.cv.focus({ preventScroll: true }); } catch (err) { try { if (els.cv && els.cv.focus) els.cv.focus(); } catch (e2) {} }
}
function onWindowPointerUp(e){
  if (camDrag.active) {
    camDrag.active = false;
    if (!camDrag.moved && state.mode === 'replay' && e && e.clientX != null) { try { tryLockAtClient(e.clientX, e.clientY); } catch (err) {} }
    camDrag.moved = false;
  }
  input.mouse.down = false;
}
function onKeyDown(e){
  if(Forge.blocked())return;
  if($('hullBook').open)return;
    var gEl = $('garage'), pEl = $('playerDlg'), wEl = $('worldDlg'), rEl = $('rankDlg'), tEl = $('trainDlg');
    if ((gEl && gEl.open) || (pEl && pEl.open) || (wEl && wEl.open) || (rEl && rEl.open) || (tEl && tEl.open) || (e.code==='Space' && e.target?.classList?.contains('slot-select'))) return;
  var code = e && e.code;
  if (!code) return;
  var tag = (e.target && e.target.tagName) ? String(e.target.tagName).toUpperCase() : '';
  var editing = tag === 'SELECT' || tag === 'INPUT' || tag === 'TEXTAREA';
  if (code === 'Escape') {
    if (state.overlayVisible) { if (e.preventDefault) e.preventDefault(); hideOverlay(); return; }
  }
  if (editing) return;
  var liveActive = state.mode === 'live' && state.live && !state.live.done;
  if (liveActive) {
    var skill=['KeyQ','KeyE','Space'].indexOf(code);
    if (skill>=0 && state.live.lastView?.battle) {
      e.preventDefault();
      if(!e.repeat) sendLiveInput(state.live,skill);
      return;
    }
    var act = KEYMAP[code];
    if (act) {
      if (code === 'Space' || code.indexOf('Arrow') === 0) { if (e.preventDefault) e.preventDefault(); }
      input.keys[act] = true;
    }
    return;
  }
  if (state.mode === 'replay' && state.replay) {
    if (code === 'Space') {
      if (e.preventDefault) e.preventDefault();
      if (!e.repeat) togglePlay();
    } else if (code === 'KeyR' && !e.repeat) {
      restartReplay();
    }
  }
}
function onKeyUp(e){
  var code = e && e.code;
  if (!code) return;
  var act = KEYMAP[code];
  if (act) input.keys[act] = false;
}
function setPace(tactical){
  state.tactical=tactical;
  document.querySelector('.armor-panel').hidden=!tactical;
  document.querySelectorAll('#paceRow button').forEach(function(btn){
    var active=(btn.dataset.pace==='tactical')===tactical;
    btn.classList.toggle('on',active);
    btn.setAttribute('aria-pressed',String(active));
  });
  $('paceNote').textContent=tactical && $('armorOn').checked ? '联合作战 · 装填与伤害由车型决定' : tactical ? '1.2 秒装填 · 24 伤害 · 反弹 1 次' : '0.45 秒装填 · 12 伤害 · 反弹 2 次';
  try { onLineupModeChange('mode'); } catch (ePaceMap) {}
}
function bindEvents(){
  $('paceRow').onclick=function(e){
    if(e.target.dataset.pace){setPace(e.target.dataset.pace==='tactical');renderConfig()}
  };
  if (els.btnPlayer) els.btnPlayer.addEventListener('click', openPlayerDialog);
  if (els.btnRank) els.btnRank.addEventListener('click', openRankDlg);
  if (els.btnWorlds) els.btnWorlds.addEventListener('click', openWorlds);
  var pDlg = $('playerDlg'), wDlg = $('worldDlg'), rDlg = $('rankDlg');
  if (pDlg) {
    pDlg.addEventListener('click', onPlayerDlgClick);
    pDlg.addEventListener('keydown', onPlayerDlgKey);
  }
  if (wDlg) {
    wDlg.addEventListener('click', onWorldDlgClick);
    wDlg.addEventListener('close', onWorldDlgClose);
  }
  if (rDlg) {
    rDlg.addEventListener('click', onRankDlgClick);
    rDlg.addEventListener('close', onRankDlgClose);
  }
  if (els.steelRange) els.steelRange.addEventListener('input', function(){ setSteel(els.steelRange.value); });
  if (els.btnRefresh) els.btnRefresh.addEventListener('click', function(){ toast('正在重新扫描算法库…'); botsRetryCount = 0; refreshBots(true); });
  if (els.btnBig) els.btnBig.addEventListener('click', function(){ setBigStage(!state.bigStage); });
  if (els.btnSound) els.btnSound.addEventListener('click', function(){ setSoundEnabled(!audio.enabled); });
  if (els.btnTournament) els.btnTournament.addEventListener('click', runTournament);
  if (els.btnRanks) els.btnRanks.addEventListener('click', openRankBoard);
  if (els.rankClose) els.rankClose.addEventListener('click', function(){ var rp = $('rankBoard'); if (rp) rp.close(); });
  if (els.rankBoard) els.rankBoard.addEventListener('click', function(e){ if (e.target === els.rankBoard) els.rankBoard.close(); });
  if (els.btnTourGo) els.btnTourGo.addEventListener('click', runTournament);
  if (els.btnFight) els.btnFight.addEventListener('click', startFight);
  if (els.btnRandom) els.btnRandom.addEventListener('click', function(){ randomLineupAndStart(); });
  if (els.presetRow) els.presetRow.addEventListener('click', function(e){
    var t = e && e.target;
    var btn = (t && t.closest) ? t.closest('button[data-preset]') : null;
    if (!btn && t && t.getAttribute && t.getAttribute('data-preset')) btn = t;
    if (!btn) return;
    applyPreset(btn.getAttribute('data-preset'));
  });
  if (els.tierWarRow) els.tierWarRow.addEventListener('click', function(e){
    var t = e && e.target;
    var btn = (t && t.closest) ? t.closest('button[data-tier-war]') : null;
    if (!btn && t && t.getAttribute && t.getAttribute('data-tier-war')) btn = t;
    if (!btn) return;
    applyTierWar(btn.getAttribute('data-tier-war'));
  });
  if (els.mapSizeRow) els.mapSizeRow.addEventListener('click', function(e){
    var t = e && e.target;
    var btn = (t && t.closest) ? t.closest('button[data-size]') : null;
    if (!btn && t && t.getAttribute && t.getAttribute('data-size')) btn = t;
    if (!btn) return;
    onUserMapClick(btn.getAttribute('data-size'));
  });
  if (els.btnPlay) els.btnPlay.addEventListener('click', togglePlay);
  if (els.btnRestart) els.btnRestart.addEventListener('click', restartReplay);
  if (els.sp05) els.sp05.addEventListener('click', function(){ setSpeed(0.5); });
  if (els.sp1) els.sp1.addEventListener('click', function(){ setSpeed(1); });
  if (els.sp2) els.sp2.addEventListener('click', function(){ setSpeed(2); });
  if (els.sp4) els.sp4.addEventListener('click', function(){ setSpeed(4); });
  if (els.seek) els.seek.addEventListener('input', onSeekInput);
  if (els.btnStopLive) els.btnStopLive.addEventListener('click', stopLiveByUser);
  if (els.overlay) els.overlay.addEventListener('click', onOverlayClick);
  if (els.cv) {
    els.cv.addEventListener('pointermove', onCanvasPointerMove);
    els.cv.addEventListener('pointerenter', onCanvasPointerMove);
    els.cv.addEventListener('pointerleave', onCanvasPointerLeave);
    els.cv.addEventListener('pointerdown', onCanvasPointerDown);
    els.cv.addEventListener('contextmenu', function(e){ if (e && e.preventDefault) e.preventDefault(); });
  }
  on(window, 'pointerup', onWindowPointerUp);
  on(window, 'pointercancel', onWindowPointerUp);
  on(window, 'keydown', onKeyDown);
  on(window, 'keyup', onKeyUp);
  on(window, 'pointerdown', unlockAudio);
  on(window, 'keydown', unlockAudio);
  on(window, 'touchstart', unlockAudio);
  on(window, 'blur', clearInput);
  on(window, 'focus', maybeAutoRefreshBots);
  on(window, 'resize', function(){ resizeCanvas(); });
  on(document, 'visibilitychange', function(){ if (document.hidden) clearInput(); else maybeAutoRefreshBots(); });
}

/* ======================================================================
 * 16. 启动
 * ==================================================================== */
function cacheDom(){
    var ids = ['botCount','btnPlayer','btnRank','btnWorlds','btnRanks','btnSound','btnRefresh','btnBig','btnTournament','modePill','countA','countB','slotsA','slotsB','cfgNote','presetRow','tierWarRow','mapSizeRow','mapModeHint','steelRange','steelVal','steelHint','btnFight','btnRandom','rankedRoster',
      'hudA','hudB','hudMode','hudTime','hudTotal','hudSeed','canvasWrap','cv','overlay','loadVeil','loadText','loadSub',
      'playBar','btnPlay','btnRestart','sp05','sp1','sp2','sp4','seek','timeLabel','liveBar','liveTitle','btnStopLive','btnCam',
    'board','boardNote','boardBody','tourMpp','tourTime','btnTourGo','toast',
    'rankBoard','rankGrid','rankNote','rankClose','playerDlg','playerMain','playerBoard','worldDlg','worldBody','worldMeta','worldRerun','rankDlg','rankSub','rankBody','rankStartBtn','rankResetBtn',
    'btnTrain','trainDlg','trainHull','trainHp','trainPowerups','trainCountRow','trainPreview','trainSpec','trainGo','trainCancel','trainClose','trainHud','trainStats',
    'camTools','btnCamOverview','btnCamFollow','camLockInfo','camLockText','btnUnlock','btnZoomOut','camZoomLabel','btnZoomIn','spectateBar','spectateNote','tacticsBar','tacticsNote'];
  for (var i = 0; i < ids.length; i++) {
    var el = document.getElementById(ids[i]);
    if (el) els[ids[i]] = el;
  }
  try { els.config = document.querySelector('.config'); } catch (e) {}
}
function isDemo(){
  return /[?&]demo=1(?:&|$)/.test((location && location.search) || '');
}
function initUI(){
  if (booted) return;
  booted = true;
  cacheDom();
  buildCountButtons();
  bindEvents();
  setupCanvas();
  Forge.init({active:()=>state.mode==='live'&&state.live&&!state.live.done,playing:()=>state.playing,clear:clearInput,toast,
  resize:()=>{slowSamples=steadySamples=sampleStart=0;lastPaint=0;pixelCap=Forge.config.deluxe?2.5:2;resizeCanvas()}});
  updateSoundBtn();
  updateMapSizeUI();
  initSteelUI();
  initArmor();
  initTraining();
  initBigRoyale();
  initCameraControls();
  // 主菜单直达入口（快速实战 / 排位 / 靶场）与音量滑块
  var sv = $('soundVol');
  if (sv && window.TankAudio) {
    sv.value = Math.round(window.TankAudio.getVolume() * 100);
    sv.oninput = function(){ window.TankAudio.setVolume(Number(sv.value) / 100); };
  }
  var qp = $('quickPlay');
  if (qp) qp.onclick = function(){
    Forge.enterGame();
    if (!state.bots.length) { toast('算法库加载中，请稍候…'); return; }
    setPace(true);
    var aOn = $('armorOn'); if (aOn) aOn.checked = true;
    var pool = state.bots.filter(function(b){ return b.ok && b.tag !== '训练'; }).map(function(b){ return b.id; });
    if (pool.length < 4) pool = state.bots.filter(function(b){ return b.ok; }).map(function(b){ return b.id; });
    var pick = function(n){
      var res = [];
      for (var k = 0; k < n && pool.length; k++) res.push(pool[Math.floor(Math.random() * pool.length)]);
      return res;
    };
    state.slots.A = [PLAYER_ID].concat(pick(4));
    state.slots.B = pick(5);
    var heroTxt = ($('heroName') && $('heroName').textContent) || '';
    var heroKit = heroTxt.split(/\s+/)[0];
    if (heroKit && catalog && catalog.types && catalog.types[heroKit]) {
      fleet.A[0] = heroKit;
    }
    renderConfig();
    startFight();
  };
  var qr = $('quickRanked');
  if (qr) qr.onclick = function(){ Forge.enterGame(); openRankDlg(); };
  var qt = $('quickTrain');
  if (qt) qt.onclick = function(){ Forge.enterGame(); openTrainDlg(); };
  updatePlayerBtn();
  restorePlayer();
  loadConfig();
  if (!state.slots.A || !state.slots.A.length) state.slots.A = [null];
  if (!state.slots.B || !state.slots.B.length) state.slots.B = [null];
  renderConfig();
  try { refreshTierMapState(); } catch (eTierInit) {}
  try { updateBountyNote(); } catch (eBountyInit) {}
  setSpeedUI();
  updateIdlePreviewHud();
  syncStatusUI();
  try { drawIdle(performance.now() / 1000); } catch (e) {}
  requestAnimationFrame(loop);

  refreshBots(false).then(function(){
    if (!isDemo()) return;
    setTimeout(function(){
      if (state.mode === 'idle' && !state.live && !state.busy && state.bots.length) {
        if (applyDemoLineup()) startFight();
      }
    }, 300);
  });
}
function boot(){
  if (document.readyState === 'complete' || document.readyState === 'interactive') initUI();
  else on(document, 'DOMContentLoaded', initUI);
}

/* ======================================================================
 * 16. v14 大战场 32v32 / 吃鸡模式：入口、设置、回放、HUD、结果
 * ==================================================================== */
var BR_DEFAULT_TIERS = ['巅峰', '王者', '大师', '钻石', '铂金', '黄金', '白银', '青铜'];
var BR_COUNTS = [16, 24, 32, 40, 48];
var BR_SIZES = [
  { id: 'mega', label: '巨型 160×100', cols: 160, rows: 100 },
  { id: 'grand', label: '大 120×80', cols: 120, rows: 80 }
];
var brUi = { bigTiers: null, royaleTiers: null, bigTime: 60, royaleCount: 32, royaleSize: 'mega' };
var bigRosterOpen = false;
var bigHudSig = '', bigFeedSig = '', bigRosterSig = '', royHudSig = '', royFeedSig = '', royRankSig = '', royEquipSig = '', royBannerSig = '';

function brTierIds(){
  var list = rankList();
  var out = [];
  for (var i = 0; i < list.length; i++) if (list[i] && list[i].id) out.push(list[i].id);
  if (!out.length) out = BR_DEFAULT_TIERS.slice();
  return out;
}
function brTierCounts(){
  var counts = {};
  var ids = brTierIds();
  ids.forEach(function(t){ counts[t] = 0; });
  var bots = state.bots || [];
  for (var i = 0; i < bots.length; i++) {
    var b = bots[i];
    if (!b || b.ok === false || b.train) continue;
    if (!b.rank) continue;
    if (counts[b.rank] == null) counts[b.rank] = 0;
    counts[b.rank]++;
  }
  return counts;
}
function brSelected(which){
  if (!brUi[which]) brUi[which] = new Set(brTierIds());
  return brUi[which];
}
function brPoolFor(which){
  var counts = brTierCounts(), sel = brSelected(which), total = 0, tiers = [];
  brTierIds().forEach(function(t){ if (sel.has(t)) { total += counts[t] || 0; tiers.push(t); } });
  return { total: total, tiers: tiers, counts: counts };
}
function renderBrTiers(which){
  var box = $(which === 'big' ? 'bigTiers' : 'royaleTiers');
  if (!box) return;
  var ids = brTierIds(), counts = brTierCounts(), sel = brSelected(which);
  var allOn = ids.every(function(t){ return sel.has(t); });
  var html = '<button type="button" class="br-chip' + (allOn ? ' on' : '') + '" data-br-all="' + which + '">全部</button>';
  ids.forEach(function(t){
    var c = counts[t] || 0;
    html += '<button type="button" class="br-chip' + (sel.has(t) ? ' on' : '') + '" data-br-tier="' + which + '|' + esc(t) + '" title="' + esc(t) + '：' + c + ' 个非训练算法">' + esc(t) + '<small>' + c + '</small></button>';
  });
  box.innerHTML = html;
}
function brSetAll(which, on){
  var s = brSelected(which); s.clear();
  if (on) brTierIds().forEach(function(t){ s.add(t); });
}
function brUpdateBigUI(){
  var pool = brPoolFor('big');
  var el = $('bigPool'); if (el) el.innerHTML = '可选 <b>' + pool.total + '</b> 人（训练已排除）';
  var hint = $('bigHint'), go = $('bigGo');
  if (!pool.total) {
    if (hint) { hint.className = 'br-hint bad'; hint.textContent = '请至少选择 1 个有算法的段位（训练人机默认排除）。'; }
    if (go) go.disabled = true;
    return;
  }
  if (go) go.disabled = false;
  if (hint) {
    hint.className = 'br-hint';
    hint.textContent = pool.total < 32
      ? '所选池仅 ' + pool.total + ' 人：不足 32，将循环复用补齐（同一位算法会重复上场，双方仍对称选人）。'
      : '从 ' + pool.total + ' 人中自动对称选 32 + 32；点「开始大战场」后推演 32v32（无技能/无车型，阵亡 4 秒增援，限时比击杀）。';
  }
  // 时长按钮
  var btns = document.querySelectorAll('#bigTimeRow [data-big-time]');
  for (var i = 0; i < btns.length; i++) btns[i].classList.toggle('on', +btns[i].getAttribute('data-big-time') === brUi.bigTime);
}
function brRoyalePoolInfo(){
  var p = brPoolFor('royale');
  var counts = p.total;
  var valid = [];
  BR_COUNTS.forEach(function(c){ if (c <= counts) valid.push(c); });
  return { pool: p, valid: valid };
}
function brUpdateRoyaleUI(){
  var info = brRoyalePoolInfo(), pool = info.pool, valid = info.valid;
  var el = $('royalePool'); if (el) el.innerHTML = '可选 <b>' + pool.total + '</b> 人（训练已排除）';
  // 参赛人数按钮
  var row = $('royaleCountRow');
  if (row) {
    row.innerHTML = BR_COUNTS.map(function(c){
      var ok = c <= pool.total;
      return '<button type="button" class="preset-btn map-btn' + (c === brUi.royaleCount ? ' on' : '') + '" data-royale-count="' + c + '"' + (ok ? '' : ' disabled title="超过所选池 ' + pool.total + ' 人"') + '>' + c + ' 人</button>';
    }).join('');
  }
  if (brUi.royaleCount > pool.total) {
    // 自动降到池内最大可用人数（16/24/32/40/48）
    brUi.royaleCount = valid.length ? valid[valid.length - 1] : 0;
    var btns = document.querySelectorAll('#royaleCountRow [data-royale-count]');
    for (var i = 0; i < btns.length; i++) btns[i].classList.toggle('on', +btns[i].getAttribute('data-royale-count') === brUi.royaleCount);
  }
  // 地图按钮
  var srow = $('royaleSizeRow');
  if (srow && !srow.dataset.built) {
    srow.dataset.built = '1';
    srow.innerHTML = BR_SIZES.map(function(s){ return '<button type="button" class="preset-btn map-btn' + (s.id === brUi.royaleSize ? ' on' : '') + '" data-royale-size="' + s.id + '">' + esc(s.label) + '</button>'; }).join('');
  }
  var sbtns = document.querySelectorAll('#royaleSizeRow [data-royale-size]');
  for (var j = 0; j < sbtns.length; j++) sbtns[j].classList.toggle('on', sbtns[j].getAttribute('data-royale-size') === brUi.royaleSize);
  var sh = $('royaleSizeHint');
  if (sh) sh.textContent = brUi.royaleSize === 'mega' ? '12 区域 · 160×100 · 毒圈 5 阶段' : '12 区域 · 120×80 · 毒圈 5 阶段';
  var ch = $('royaleCountHint');
  if (ch) ch.innerHTML = brUi.royaleCount ? ('当前 <b>' + brUi.royaleCount + '</b> 人 / 池 ' + pool.total + ' 人') : '池不足';
  var hint = $('royaleHint'), go = $('royaleGo');
  if (pool.total < 16) {
    if (go) go.disabled = true;
    if (hint) { hint.className = 'br-hint bad'; hint.textContent = '所选池仅 ' + pool.total + ' 人，少于最少 16 人：请多选段位（或点「全部」）。'; }
    return;
  }
  if (go) go.disabled = false;
  if (hint) {
    hint.className = 'br-hint';
    hint.textContent = '从 ' + pool.total + ' 人中取 ' + brUi.royaleCount + ' 人开一局吃鸡（默认 32）；人数不能超过所选池，超出选项已禁用。';
  }
}
function openBigDlg(){
  if (!brUi.bigTiers) brSetAll('big', true);
  if (!state.bots.length) { try { refreshBots(false); } catch (e) {} }
  renderBrTiers('big'); brUpdateBigUI();
  var d = $('bigDlg'); if (d && d.showModal && !d.open) d.showModal();
}
function openRoyaleDlg(){
  if (!brUi.royaleTiers) brSetAll('royale', true);
  if (!state.bots.length) { try { refreshBots(false); } catch (e) {} }
  renderBrTiers('royale'); brUpdateRoyaleUI();
  var d = $('royaleDlg'); if (d && d.showModal && !d.open) d.showModal();
}
function closeBigDlg(){ var d = $('bigDlg'); if (d && d.open) d.close(); }
function closeRoyaleDlg(){ var d = $('royaleDlg'); if (d && d.open) d.close(); }
function brReadSeed(id, which){
  var el = $(id);
  var raw = el ? String(el.value || '').trim() : '';
  if (!raw) return { ok: true, seed: null };
  if (!/^-?\d+$/.test(raw)) { toast('种子需为整数（留空随机）', true); return { ok: false }; }
  var n = parseInt(raw, 10);
  if (!isFinite(n) || Math.abs(n) > 2147483647) { toast('种子超出范围', true); return { ok: false }; }
  return { ok: true, seed: n };
}
function initBigRoyale(){
  var bb = $('btnBigbattle'); if (bb) bb.addEventListener('click', openBigDlg);
  var rb = $('btnRoyale'); if (rb) rb.addEventListener('click', openRoyaleDlg);
  [['bigClose', closeBigDlg], ['bigCancel', closeBigDlg], ['royaleClose', closeRoyaleDlg], ['royaleCancel', closeRoyaleDlg]].forEach(function(p){
    var el = $(p[0]); if (el) el.addEventListener('click', p[1]);
  });
  var bigGo = $('bigGo'); if (bigGo) bigGo.addEventListener('click', function(){ startBigBattle(null); });
  var royGo = $('royaleGo'); if (royGo) royGo.addEventListener('click', function(){ startRoyale(null); });
  ['bigDlg', 'royaleDlg'].forEach(function(id){
    var d = $(id); if (!d) return;
    d.addEventListener('click', function(e){ if (e.target === d) d.close(); });
    d.addEventListener('click', function(e){
      var t = e.target;
      if (!t || !t.closest) return;
      var tierBtn = t.closest('[data-br-tier]');
      if (tierBtn) {
        var parts = tierBtn.getAttribute('data-br-tier').split('|'), which = parts[0], tier = parts[1];
        var s = brSelected(which);
        if (s.has(tier)) s.delete(tier); else s.add(tier);
        renderBrTiers(which);
        if (which === 'big') brUpdateBigUI(); else brUpdateRoyaleUI();
        return;
      }
      var allBtn = t.closest('[data-br-all]');
      if (allBtn) {
        var w = allBtn.getAttribute('data-br-all');
        brSetAll(w, true);
        renderBrTiers(w);
        if (w === 'big') brUpdateBigUI(); else brUpdateRoyaleUI();
        return;
      }
      if (id === 'bigDlg') {
        var tb = t.closest('[data-big-time]');
        if (tb) { brUi.bigTime = +tb.getAttribute('data-big-time') || 120; brUpdateBigUI(); }
      } else {
        var cb = t.closest('[data-royale-count]');
        if (cb && !cb.disabled) { brUi.royaleCount = +cb.getAttribute('data-royale-count') || 32; brUpdateRoyaleUI(); }
        var sb = t.closest('[data-royale-size]');
        if (sb) { brUi.royaleSize = sb.getAttribute('data-royale-size') || 'mega'; brUpdateRoyaleUI(); }
      }
    });
  });
}
function brLoading(on, title, sub){
  setLoading(!!on, title || '推演中…', sub || '');
  syncStatusUI();
}
async function startBigBattle(opts){
  var body;
  if (opts && Array.isArray(opts.tiers)) {
    body = { tiers: opts.tiers.slice() };
    if (opts.seed != null) body.seed = opts.seed;
    if (opts.time_limit != null) body.time_limit = opts.time_limit;
  } else {
    var p = brPoolFor('big');
    if (!p.total) { toast('请至少选择一个有算法的段位', true); return; }
    var seedR = brReadSeed('bigSeed', 'big'); if (!seedR.ok) return;
    body = { tiers: p.tiers, time_limit: brUi.bigTime || 60 };
    if (seedR.seed != null) body.seed = seedR.seed;
  }
  closeBigDlg();
  hideOverlay();
  cancelReplayStream();
  state.busy = 'match';
  state.resultKind = 'big';
  state.bigOpts = body;
  brLoading(true, '大战场推演中…', '32 vs 32 · 64 台坦克 · 120×80 大图 · 正在推演（约 10~25 秒）');
  try {
    var res = await postJSON('/api/bigbattle', body, 260000);
    if (!res || !Array.isArray(res.frames) || !res.frames.length || res.ok === false) throw new Error((res && res.error) || '大战场回放为空');
    state.busy = null;
    brLoading(false);
    loadReplay(res);
    toast('🛡 大战场 32v32 已开始：' + Math.round(res.frames.length / (res.fps || 60)) + ' 秒回放');
  } catch (e) {
    state.busy = null; brLoading(false);
    toast('大战场启动失败：' + ((e && e.message) || e), true);
  }
}
async function startRoyale(opts){
  var body;
  if (opts && Array.isArray(opts.tiers) && opts.count) {
    body = { tiers: opts.tiers.slice(), count: opts.count, size: opts.size || 'mega' };
    if (opts.seed != null) body.seed = opts.seed;
  } else {
    var info = brRoyalePoolInfo();
    if (!info.pool.total) { toast('请至少选择一个有算法的段位', true); return; }
    if (!info.valid.length) { toast('所选池不足 16 人，无法开始吃鸡', true); return; }
    var seedR = brReadSeed('royaleSeed', 'royale'); if (!seedR.ok) return;
    var cnt = brUi.royaleCount;
    if (!cnt || cnt > info.pool.total) cnt = info.valid[info.valid.length - 1];
    body = { tiers: info.pool.tiers, count: cnt, size: brUi.royaleSize || 'mega' };
    if (seedR.seed != null) body.seed = seedR.seed;
  }
  closeRoyaleDlg();
  hideOverlay();
  cancelReplayStream();
  state.busy = 'match';
  state.resultKind = 'royale';
  state.royaleOpts = body;
  brLoading(true, '吃鸡战场生成中…', '12 区域 · 空手开局 · 5 阶段毒圈 · 正在推演（约 10~25 秒）');
  try {
    var res = await postJSON('/api/royale', body, 260000);
    if (!res || res.mode !== 'royale' || !Array.isArray(res.frames) || !res.frames.length || res.ok === false) throw new Error((res && res.error) || '吃鸡回放为空');
    state.busy = null;
    brLoading(false);
    loadReplay(res);
    toast('🍗 吃鸡模式已开始：' + (res.size_label || (res.size === 'mega' ? '巨型 160×100' : '大 120×80')) + ' · ' + res.tanks.length + ' 人');
  } catch (e) {
    state.busy = null; brLoading(false);
    toast('吃鸡模式启动失败：' + ((e && e.message) || e), true);
  }
}
function hideBigUi(){
  bigRosterOpen = false;
  ['bigHud', 'bigFeed', 'bigRoster'].forEach(function(id){ var el = $(id); if (el) { el.hidden = true; if (id === 'bigRoster') el.innerHTML = ''; } });
  bigHudSig = ''; bigFeedSig = ''; bigRosterSig = '';
}
function hideRoyaleUi(){
  ['royaleHud', 'royaleFeed', 'royaleEquip', 'royaleRank', 'royaleBanner'].forEach(function(id){ var el = $(id); if (el) el.hidden = true; });
  royHudSig = ''; royFeedSig = ''; royRankSig = ''; royEquipSig = ''; royBannerSig = '';
}
function hideCustomReplayHud(){
  hideBigUi(); hideRoyaleUi();
  setV14Mode(null);
}
function setV14Mode(kind){
  var b = document.body;
  if (!b || !b.classList) return;
  b.classList.toggle('v14-big', kind === 'big');
  b.classList.toggle('v14-royale', kind === 'royale');
}
function drawBigRespawnTag(g, tk, time){
  var left = tk.respawnIn || 0;
  g.save();
  g.translate(tk.x, tk.y);
  g.globalAlpha = 0.92;
  g.strokeStyle = 'rgba(180,195,215,.55)'; g.lineWidth = 1.4; g.setLineDash([4, 4]);
  g.beginPath(); g.arc(0, 0, 16, 0, TAU); g.stroke(); g.setLineDash([]);
  var txt = left > 0.05 ? ('⏳ 复活 ' + left.toFixed(1) + 's') : '⏳ 增援中';
  g.font = '800 9px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  var tw = g.measureText(txt).width + 12;
  g.fillStyle = 'rgba(14,18,26,.9)'; roundRect(g, -tw / 2, -30, tw, 15, 5); g.fill();
  g.strokeStyle = 'rgba(180,200,225,.4)'; g.lineWidth = 1; roundRect(g, -tw / 2, -30, tw, 15, 5); g.stroke();
  g.fillStyle = '#d8e4f2'; g.fillText(txt, 0, -22.5);
  g.restore();
}
function drawBigDeadLock(g, tk, time){
  if (state.camLock && state.camLock.lastLabel) {
    var lbl = state.camLock.lastLabel;
    g.save();
    g.translate(tk.x, tk.y);
    g.strokeStyle = 'rgba(255,209,102,.55)'; g.lineWidth = 2; g.setLineDash([5, 5]); g.lineDashOffset = -time * 20;
    g.beginPath(); g.arc(0, 0, 25, 0, TAU); g.stroke(); g.setLineDash([]);
    g.font = '800 9px "Microsoft YaHei","PingFang SC",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    var tw = g.measureText('🔒 ' + lbl).width + 14;
    g.fillStyle = 'rgba(34,26,10,.92)'; roundRect(g, -tw / 2, -43, tw, 16, 5); g.fill();
    g.strokeStyle = 'rgba(255,209,102,.7)'; g.lineWidth = 1; roundRect(g, -tw / 2, -43, tw, 16, 5); g.stroke();
    g.fillStyle = '#ffe6a8'; g.fillText('🔒 ' + lbl, 0, -34.5);
    g.restore();
  }
}
function drawDenseTankOverlay(g, tk, time, o){
  var col = o.ffa ? (tk.color || '#ffd166') : (TEAM_COLORS[tk.team === 1 ? 1 : 0] || '#ffb84d');
  var x = tk.x, y = tk.y;
  g.save();
  g.translate(x, y);
  g.strokeStyle = hexA(col, o.focus ? 1 : 0.82);
  g.lineWidth = o.focus ? 2.4 : 1.5;
  g.beginPath(); g.arc(0, 0, 16, 0, TAU); g.stroke();
  if (o.focus) {
    g.strokeStyle = 'rgba(255,209,102,.9)'; g.lineWidth = 1.8;
    g.setLineDash([4, 4]); g.lineDashOffset = -time * 22;
    g.beginPath(); g.arc(0, 0, 21 + Math.sin(time * 5) * 1.2, 0, TAU); g.stroke();
    g.setLineDash([]);
  }
  if ((tk.shield || 0) > 0.5) {
    g.strokeStyle = 'rgba(127,227,255,.95)'; g.lineWidth = 2.2;
    g.beginPath(); g.arc(0, 0, 18.6, -Math.PI / 2, -Math.PI / 2 + TAU * clamp(tk.shield / 60, 0, 1)); g.stroke();
  }
  g.restore();
  // 紧凑血条（大战场 64 台 / 吃鸡用）
  var bw = 26, bh = 3.6, bx = x - bw / 2, by = y - 29;
  g.save();
  g.fillStyle = 'rgba(3,6,10,.82)'; roundRect(g, bx - 1.2, by - 1.2, bw + 2.4, bh + 2.4, 2.2); g.fill();
  var frac = clamp((tk.hp || 0) / (tk.max_hp || TANK_HP), 0, 1);
  if (frac > 0) {
    g.fillStyle = frac > 0.55 ? '#5fe08c' : (frac > 0.28 ? '#ffc857' : '#ff5c5c');
    roundRect(g, bx, by, Math.max(1, bw * frac), bh, 1.8); g.fill();
  }
  // 护甲小标（吃鸡）
  var armor = tk.armorLv || 0;
  if (o.ffa && armor > 0) {
    g.fillStyle = '#ffd166';
    for (var ai = 0; ai < armor; ai++) { g.fillRect(bx + ai * 4.5, by - 4.4, 3.2, 2.2); }
  }
  g.restore();
  if (!o.focus && !o.labels) return;
  // 编号/名字标签（锁定/跟随/放大时显示，避免 64 台/32 人全标）
  var label = o.ffa ? String(tk.name || tk.id || '?').slice(0, 10) : tankLabel(tk, o.idx);
  g.save();
  g.font = '800 ' + (o.focus ? 10 : 8.5) + 'px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  var tw = Math.max(20, g.measureText(label).width + 10);
  var px = x - tw / 2, py = y - (o.focus ? 47 : 41);
  g.fillStyle = o.focus ? 'rgba(34,26,10,.94)' : 'rgba(6,11,18,.88)';
  roundRect(g, px, py, tw, o.focus ? 15 : 13, 5); g.fill();
  g.strokeStyle = hexA(col, o.focus ? 0.9 : 0.55); g.lineWidth = 1;
  roundRect(g, px, py, tw, o.focus ? 15 : 13, 5); g.stroke();
  g.fillStyle = o.focus ? '#ffe6a8' : '#e6eff8';
  g.fillText(label, x, py + (o.focus ? 7.6 : 6.6));
  g.restore();
}

/* ---------- 大战场 32v32：HUD / 击杀播报 / 阵容 / 结果 ---------- */
function bigKillLine(ev, view){
  var meta = view.meta || [];
  var by = num(ev.by, -1), who = num(ev.who, -1);
  var wt = meta[who];
  if (!wt) return null;
  var wlab = tankLabel(wt, who);
  if (by >= 0 && meta[by]) {
    var kt = meta[by].team === 1 ? 1 : 0;
    return { text: tankLabel(meta[by], by) + ' 击杀 ' + wlab, cls: kt === 0 ? 'k-a' : 'k-b', t: num(ev.t, 0) / 60 };
  }
  return { text: wlab + ' 阵亡', cls: 'k-dead', t: num(ev.t, 0) / 60 };
}
function bigRosterHTML(view){
  var meta = view.tanks || view.meta || [], lockKey = state.camLock && state.camLock.key;
  function row(t, i){
    if (!t) return '';
    var kl = tankKey(t, i), dead = !t.alive;
    var hp = dead ? (t.respawnIn > 0.05 ? ('复活 ' + t.respawnIn.toFixed(1) + 's') : '增援中') : (Math.round(t.hp || 0) + '/' + Math.round(t.max_hp || 120));
    return '<div class="br-row' + (dead ? ' dead' : '') + (kl === lockKey ? ' lock' : '') + '" data-big-lock="' + i + '">' +
      '<span class="br-no">' + (t.team === 1 ? 'B' : 'A') + ((t.slot != null ? t.slot : i) + 1) + '</span>' +
      '<span class="br-nm">' + esc(t.name || '?') + '</span><span class="br-st">' + esc(hp) + '</span></div>';
  }
  var A = [], B = [];
  for (var i = 0; i < meta.length; i++) {
    var t = meta[i]; if (!t) continue;
    if (t.team === 1) B.push(row(t, i)); else A.push(row(t, i));
  }
  var aliveA = 0, aliveB = 0;
  for (var ai = 0; ai < meta.length; ai++) { var at = meta[ai]; if (at && at.alive) { if (at.team === 1) aliveB++; else aliveA++; } }
  return '<div class="br-head"><span>📋 阵容 · A/B 各 32 台（点击锁定 / 跟随）</span><button type="button" class="br-close" data-big-roster-close="1">✕</button></div>' +
    '<div class="br-cols"><div class="br-col a"><h5><span>A 队</span><span>存活 ' + aliveA + '/32</span></h5>' + A.join('') + '</div>' +
    '<div class="br-col b"><h5><span>B 队</span><span>存活 ' + aliveB + '/32</span></h5>' + B.join('') + '</div></div>';
}
function updateBigHud(view){
  if (!view || view.kind !== 'big') return;
  setV14Mode('big');
  hideBountyUi();
  var ab = document.getElementById('abHud'); if (ab) ab.hidden = true;
  hideRoyaleUi();
  var hud = $('bigHud'); if (hud) hud.hidden = false;
  var meta = view.meta || [], score = view.bigScore || { kills: [0, 0], alive: [0, 0] };
  var A = [], B = [];
  for (var i = 0; i < meta.length; i++) { var t = meta[i]; if (!t) continue; if (t.team === 1) B.push(t); else A.push(t); }
  var ka = score.kills[0] || 0, kb = score.kills[1] || 0;
  var aa = score.alive[0] || 0, abn = score.alive[1] || 0;
  var elapsed = view.time || 0, lim = view.timeLimit || 120;
  var timeTxt = Math.max(0, lim - elapsed).toFixed(1) + 's';
  var html = '<span class="bh-title">🛡 大战场 32v32</span>' +
    '<span class="bh-side a"><span class="bh-tag">A</span><span class="bh-sub">击杀</span><span class="bh-k">' + ka + '</span><span class="bh-sub">存活</span><b>' + aa + '</b><span class="bh-sub">/32</span></span>' +
    '<span class="bh-mid"><span class="bh-timer">' + esc(timeTxt) + '</span><span class="bh-pill">⏱ ' + fmtSec(elapsed) + ' / ' + fmtSec(lim) + '</span></span>' +
    '<span class="bh-side b"><span class="bh-tag">B</span><span class="bh-sub">击杀</span><span class="bh-k">' + kb + '</span><span class="bh-sub">存活</span><b>' + abn + '</b><span class="bh-sub">/32</span></span>' +
    '<span class="bh-pill">经典规则 · 阵亡 4s 增援 · 限时比击杀</span>' +
    '<button type="button" class="bh-btn' + (bigRosterOpen ? ' on' : '') + '" data-big-roster="1">📋 阵容 64</button>';
  if (bigHudSig !== html) { bigHudSig = html; if (hud) hud.innerHTML = html; }
  if (hud && !hud._brBound) {
    hud._brBound = true;
    hud.addEventListener('click', function(e){
      var b = e.target && e.target.closest ? e.target.closest('[data-big-roster]') : null;
      if (b) { bigRosterOpen = !bigRosterOpen; bigRosterSig = ''; drawBigRosterNow(); }
    });
  }
  // 击杀播报
  var feed = $('bigFeed');
  if (feed) {
    var lines = [];
    var kf = view.killFeed || [];
    for (var k = Math.max(0, kf.length - 5); k < kf.length; k++) {
      var ln = bigKillLine(kf[k], view); if (ln) lines.push('<div class="feed-line ' + ln.cls + '">' + esc(ln.text) + '<small>' + fmtSec(ln.t) + 's</small></div>');
    }
    var fhtml = lines.join('');
    if (bigFeedSig !== fhtml) { bigFeedSig = fhtml; feed.innerHTML = fhtml; feed.hidden = !fhtml; }
    else if (!fhtml) feed.hidden = true;
  }
  // 阵容
  if (bigRosterOpen) drawBigRosterNow(view); else { var r = $('bigRoster'); if (r) { r.hidden = true; r.innerHTML = ''; } }
  var rb = $('bigHud');
  if (rb && rb.querySelector) { var btn = rb.querySelector('[data-big-roster]'); if (btn) btn.classList.toggle('on', bigRosterOpen); }
}
function drawBigRosterNow(view){
  view = view || state.lastDraw;
  var r = $('bigRoster');
  if (!r || !view || view.kind !== 'big') return;
  if (!bigRosterOpen) { r.hidden = true; r.innerHTML = ''; return; }
  r.hidden = false;
  var sig = bigRosterSig;
  var lockKey = (state.camLock && state.camLock.key) || '';
  var parts = [lockKey, bigRosterOpen ? 1 : 0];
  for (var i = 0; i < view.tanks.length; i++) {
    var t = view.tanks[i]; if (!t) continue;
    parts.push(t.alive ? 1 : (t.respawnIn > 0.05 ? Math.ceil(t.respawnIn * 2) : 0));
  }
  sig = parts.join(',');
  if (sig === bigRosterSig && r.innerHTML) return;
  bigRosterSig = sig;
  r.innerHTML = bigRosterHTML(view);
  if (!r._brBound) {
    r._brBound = true;
    r.addEventListener('click', function(e){
      var t = e.target;
      if (!t || !t.closest) return;
      var c = t.closest('[data-big-roster-close]');
      if (c) { bigRosterOpen = false; bigRosterSig = ''; drawBigRosterNow(); var hud = $('bigHud'); if (hud && hud.querySelector('[data-big-roster]')) hud.querySelector('[data-big-roster]').classList.remove('on'); return; }
      var row = t.closest('[data-big-lock]');
      if (row) { var idx = +row.getAttribute('data-big-lock'); var v = camCurView(); if (v && v.tanks && v.tanks[idx]) { lockTankByIndex(idx, false); bigRosterSig = ''; drawBigRosterNow(v); if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (err) {} } } }
    });
  }
}
function bigMvpOf(teamIdx, prep){
  var r = prep.result || {}, mvp = Array.isArray(r.mvp) ? r.mvp : [];
  var idx = mvp[teamIdx];
  var meta = prep.meta || [], stats = prep.stats || [];
  var stMap = {}; stats.forEach(function(s){ if (s && s.idx != null) stMap[s.idx] = s; });
  if (idx == null || idx < 0 || !meta[idx] || (meta[idx].team === 1 ? 1 : 0) !== teamIdx) {
    var best = -1, bestScore = -1;
    meta.forEach(function(t, i){
      if (!t || (t.team === 1 ? 1 : 0) !== teamIdx) return;
      var s = stMap[i] || {};
      var sc = num(s.kills, 0) * 1000 + num(s.damage, 0);
      if (sc > bestScore) { bestScore = sc; best = i; }
    });
    idx = best;
  }
  if (idx == null || idx < 0) return null;
  var t = meta[idx], s = stMap[idx] || {};
  return { idx: idx, t: t, s: s };
}
function showBigResult(){
  var prep = state.prep;
  if (!prep || prep.kind !== 'big') return;
  var overlay = els.overlay; if (!overlay) return;
  bigRosterOpen = false;
  var brEl = $('bigRoster'); if (brEl) { brEl.hidden = true; brEl.innerHTML = ''; }
  var r = prep.result || {}, meta = prep.meta || [], stats = prep.stats || [];
  var statMap = {}; stats.forEach(function(s){ if (s && s.idx != null) statMap[s.idx] = s; });
  var winner = (r.winner === 0 || r.winner === 1) ? r.winner : null;
  var score = Array.isArray(r.score) ? r.score : [0, 0];
  var winColor = winner === 0 ? TEAM_COLORS[0] : (winner === 1 ? TEAM_COLORS[1] : '#cfd9e6');
  var title = winner === 0 ? 'A 队 获胜' : (winner === 1 ? 'B 队 获胜' : '平局');
  var reason = '限时比击杀';
  if (r.reason === 'big') reason = '限时比击杀 · 击杀多者胜';
  else if (r.reason) reason = String(r.reason);
  function mvpCard(teamIdx){
    var m = bigMvpOf(teamIdx, prep);
    if (!m) return '<div class="mvp-card ' + (teamIdx === 0 ? 'a' : 'b') + '"><h5><span>' + (teamIdx === 0 ? 'A 队' : 'B 队') + ' MVP</span></h5><div class="mvp-name">—</div></div>';
    var s = m.s || {};
    return '<div class="mvp-card ' + (teamIdx === 0 ? 'a' : 'b') + '"><h5><span>🏆 ' + (teamIdx === 0 ? 'A 队' : 'B 队') + ' MVP</span><span>#' + (m.idx + 1) + '</span></h5>' +
      '<div class="mvp-name"><span class="dot" style="display:inline-block;width:9px;height:9px;border-radius:50%;background:' + esc(m.t.team === 1 ? TEAM_COLORS[1] : TEAM_COLORS[0]) + '"></span>' + esc(m.t.name || '?') +
      (m.t.rank ? '<span class="rank">' + esc(m.t.rank) + '</span>' : '') + '</div>' +
      '<div class="mvp-stats"><span>击杀 <b>' + num(s.kills, 0) + '</b></span><span>伤害 <b>' + Math.round(num(s.damage, 0)) + '</b></span><span>命中率 <b>' + (s.accuracy != null ? num(s.accuracy, 0).toFixed(1) + '%' : '—') + '</b></span></div></div>';
  }
  function teamRows(teamIdx){
    var list = meta.map(function(t, i){ return { t: t, i: i, s: statMap[i] || {} }; }).filter(function(x){ return x.t && (x.t.team === 1 ? 1 : 0) === teamIdx; });
    list.sort(function(a, b){ return num(b.s.kills, 0) - num(a.s.kills, 0) || num(b.s.damage, 0) - num(a.s.damage, 0) || a.i - b.i; });
    return list.slice(0, 5).map(function(x, k){
      return '<tr><td><span class="slot-chip">' + (teamIdx === 0 ? 'A' : 'B') + ((x.t.slot != null ? x.t.slot : k) + 1) + '</span> ' + esc(x.t.name || '?') + (x.t.rank ? ' <span class="kit-chip">' + esc(x.t.rank) + '</span>' : '') + '</td><td>' + num(x.s.kills, 0) + '</td><td class="dmg">' + Math.round(num(x.s.damage, 0)) + '</td><td>' + (x.s.shots != null ? (num(x.s.hits, 0) + ' / ' + num(x.s.shots, 0)) : '—') + '</td></tr>';
    }).join('');
  }
  var table = '<div class="res-table-wrap"><table class="res-table many"><thead><tr><th>击杀榜前 5</th><th>击杀</th><th>伤害</th><th>命中 / 开火</th></tr></thead><tbody>' +
    '<tr class="res-team-row" style="color:' + TEAM_COLORS[0] + '"><td colspan="4"><span class="dot" style="background:' + TEAM_COLORS[0] + ';color:' + TEAM_COLORS[0] + '"></span>A 队 · 击杀 ' + score[0] + ' · 剩余血量 ' + (Array.isArray(r.hp) ? Math.round(num(r.hp[0], 0)) : '—') + '</td></tr>' + teamRows(0) +
    '<tr class="res-team-row" style="color:' + TEAM_COLORS[1] + '"><td colspan="4"><span class="dot" style="background:' + TEAM_COLORS[1] + ';color:' + TEAM_COLORS[1] + '"></span>B 队 · 击杀 ' + score[1] + ' · 剩余血量 ' + (Array.isArray(r.hp) ? Math.round(num(r.hp[1], 0)) : '—') + '</td></tr>' + teamRows(1) +
    '</tbody></table></div>';
  var html = '<div class="res-card wide" style="--win:' + winColor + '">' +
    '<div class="res-eyebrow">大战场 32 vs 32 · 对局结束' + (prep.seed != null ? ' · 种子 #' + esc(String(prep.seed)) : '') + '</div>' +
    '<div class="res-title">' + esc(title) + '</div>' +
    '<div class="res-sub">' + esc(reason) + ' · 用时 <b>' + fmtSec(r.time != null ? r.time : prep.duration) + '</b> 秒 · 剩余 ' + Math.round(num((r.hp || [0, 0])[0], 0)) + ' : ' + Math.round(num((r.hp || [0, 0])[1], 0)) + '</div>' +
    '<div class="res-score"><span class="sc a">A · 击杀 ' + num(score[0], 0) + '</span><span class="vs">限时比击杀</span><span class="sc b">击杀 ' + num(score[1], 0) + ' · B</span></div>' +
    '<div class="big-res-mvp">' + mvpCard(0) + mvpCard(1) + '</div>' + table +
    '<div class="res-actions"><button class="btn primary" type="button" data-act="big-again">↻ 再战一局</button><button class="btn ghost" type="button" data-act="big-config">⚙ 大战场设置</button><button class="btn ghost" type="button" data-act="replay">↺ 重播回放</button><button class="btn ghost" type="button" data-act="close">查看棋盘</button></div>' +
    '<div class="res-note">经典规则（无技能/无车型）· 阵亡 4 秒增援 · 限时比击杀 · 120×80 · 双方各 32 台；MVP 按击杀/伤害（result.mvp 优先）；前 5 名按击杀/伤害排序。</div>' +
    '</div>';
  overlay.innerHTML = html;
  overlay.classList.add('show');
  if (overlay.scrollTop != null) overlay.scrollTop = 0;
  state.overlayVisible = true; state.resultShown = true; state.lastRanked = false; state.resultKind = 'big';
  try { playResultSound(winner, null); } catch (e) {}
  syncStatusUI();
}

/* ---------- 吃鸡模式：数据准备 / 回放视图 ---------- */
function normalizeRoyaleMeta(raw, count){
  count = Math.max(0, count | 0);
  var arr = new Array(count), i;
  for (i = 0; i < count; i++) arr[i] = null;
  (raw || []).forEach(function(m, k){
    if (!m) return;
    var idx = (typeof m.idx === 'number' && isFinite(m.idx)) ? m.idx : k;
    if (idx < 0 || idx >= count) return;
    arr[idx] = {
      idx: idx, team: 0, slot: idx, ffa: true, is_player: false,
      name: m.name || m.id || ('选手 ' + (idx + 1)),
      tag: m.tag || '', rank: m.rank || '', id: m.id || '',
      color: m.color || POS_PALETTE[idx % POS_PALETTE.length],
      max_hp: m.max_hp != null ? num(m.max_hp, TANK_HP) : 0
    };
  });
  for (i = 0; i < count; i++) if (!arr[i]) arr[i] = { idx: i, team: 0, slot: i, ffa: true, is_player: false, name: '选手 ' + (i + 1), tag: '', rank: '', id: '', color: POS_PALETTE[i % POS_PALETTE.length], max_hp: 0 };
  return arr;
}
function royInvAt(extra, i){
  var inv = (extra && Array.isArray(extra.inv) && Array.isArray(extra.inv[i])) ? extra.inv[i] : [];
  return [num(inv[0], 0), num(inv[1], 0), num(inv[2], 0), num(inv[3], 0), num(inv[4], 0), num(inv[5], 0), num(inv[6], 0), num(inv[7], 0)];
}
function royRegionName(view, id){
  var rs = (view && view.regions) || [];
  for (var i = 0; i < rs.length; i++) if (String(rs[i].id) === String(id)) return rs[i].name || ('区域 ' + id);
  return id == null || id === '' ? '—' : ('区域 ' + id);
}
function royTierStars(tier){
  var n = Number(tier);
  if (isFinite(n) && n > 0) return new Array(Math.max(1, Math.min(5, Math.round(n))) + 1).join('★');
  return tier == null ? '' : String(tier);
}
function royLootDef(view, idx){
  var ls = (view && view.lootTypes) || [];
  return ls[idx] || { name: '补给', kind: 'loot', color: '#ffd166', icon: '📦', tier: 1, desc: '' };
}
function royEventLines(view, events, now, limit){
  var meta = view.meta || [], out = [], pickups = {}, seenStorm = {};
  for (var i = 0; i < events.length; i++) {
    var e = events[i]; if (!e || typeof e.t !== 'number' || e.t > now) continue;
    if (e.type === 'pickup') {
      var w = e.who != null ? meta[e.who] : null;
      var nm = e.name || (e.loot_idx != null && view.lootTypes && view.lootTypes[e.loot_idx] ? view.lootTypes[e.loot_idx].name : (e.loot || '补给'));
      if (w) out.push({ t: e.t, cls: 'k-loot', text: (w.name || '?') + ' 拾取了 ' + nm, loot: true });
      if (e.who != null) pickups[e.who] = (pickups[e.who] || 0) + 1;
    } else if (e.type === 'kill') {
      var k = e.killer != null ? meta[e.killer] : null, v = e.victim != null ? meta[e.victim] : null;
      if (k && v) out.push({ t: e.t, cls: 'k-ffa', text: (k.name || '?') + ' 淘汰 ' + (v.name || '?'), kill: true });
    } else if (e.type === 'storm_death') {
      var v2 = e.victim != null ? meta[e.victim] : null;
      if (v2) out.push({ t: e.t, cls: 'k-storm', text: (v2.name || '?') + ' 被风暴淘汰', storm: true });
    } else if (e.type === 'storm_phase') {
      var pkey = (e.phase != null ? e.phase : 'x') + '|' + (e.label || '');
      if (seenStorm[pkey]) continue;
      seenStorm[pkey] = 1;
      var pn = (e.phase != null ? num(e.phase, 0) : 0) + 1;
      var plab = e.label ? String(e.label) : '';
      var pextra = plab ? (plab.indexOf('阶段') >= 0 ? ' · ' + plab.replace(/^阶段\s*\d+\s*[·:：-]?\s*/, '') : '：' + plab) : '';
      out.push({ t: e.t, cls: 'k-storm', text: '风暴进入第 ' + pn + ' 阶段' + pextra + (e.dmg != null ? '（-' + e.dmg + '/s）' : '') });
    } else if (e.type === 'airdrop') {
      out.push({ t: e.t, cls: 'k-air', text: '✈ 空投补给降落' + (e.name ? '：' + e.name : '') + (e.loot_idx != null && view.lootTypes && view.lootTypes[e.loot_idx] ? '（' + view.lootTypes[e.loot_idx].name + '）' : '') });
    } else if (e.type === 'heal') {
      var hw = e.who != null ? meta[e.who] : null;
      if (hw) out.push({ t: e.t, cls: 'k-loot', text: (hw.name || '?') + ' 使用急救包 +' + Math.round(num(e.amount, 0)) });
    } else if (e.type === 'winner') {
      var ww = e.who != null ? meta[e.who] : null;
      if (ww) out.push({ t: e.t, cls: 'k-win', text: '🍗 ' + (ww.name || '?') + ' 大吉大利，今晚吃鸡！' });
    }
  }
  out.sort(function(a, b){ return a.t - b.t; });
  if (limit && out.length > limit) out = out.slice(out.length - limit);
  return { lines: out, pickups: pickups };
}
function loadRoyaleReplay(rep){
  applyReplayArena(rep, null);
  resetCamera(false, 'overview');
  state.spectate = 'all';
  var frames = rep.frames;
  var fps = num(rep.fps, 30) || 30;
  var count = (frames[0] && frames[0][0]) ? frames[0][0].length : 0;
  var meta = normalizeRoyaleMeta(rep.tanks, count);
  // 满血上限以首帧/实际帧 hp 为准（真实接口 120；旧契约 100 也能自适应）
  var baseHp = 0;
  try {
    for (var hi = 0; hi < count; hi++) {
      var hv = num(frames[0][0][hi] && frames[0][0][hi][4], 0);
      if (hv > baseHp) baseHp = hv;
    }
  } catch (e) {}
  if (!baseHp) baseHp = TANK_HP;
  meta.forEach(function(m){ if (m && !m.max_hp) m.max_hp = baseHp; });
  var events = Array.isArray(rep.events) ? rep.events.slice() : [];
  events.sort(function(a, b){ return num(a.t, 0) - num(b.t, 0); });
  var grid0 = new Int8Array(COLS * ROWS);
  if (Array.isArray(rep.grid0)) {
    for (var r = 0; r < ROWS && r < rep.grid0.length; r++) {
      var row = rep.grid0[r]; if (!row) continue;
      for (var c = 0; c < COLS && c < row.length; c++) grid0[r * COLS + c] = row[c] | 0;
    }
  }
  var terrain = null;
  if (Array.isArray(rep.terrain) && rep.terrain.length === COLS * ROWS) {
    terrain = new Int8Array(COLS * ROWS);
    for (var ti = 0; ti < terrain.length; ti++) terrain[ti] = rep.terrain[ti] | 0;
  }
  state.mapEpoch = (state.mapEpoch || 0) + 1;
  var rm = (rep.royale_meta && typeof rep.royale_meta === 'object') ? rep.royale_meta : {};
  var regions = Array.isArray(rep.regions) && rep.regions.length ? rep.regions.slice() : (Array.isArray(rm.regions) ? rm.regions.slice() : []);
  var lootTypes = Array.isArray(rep.loot_types) && rep.loot_types.length ? rep.loot_types.slice() : (Array.isArray(rm.loot_types) ? rm.loot_types.slice() : []);
  var prep = {
    heights: rep.heights || null,
    epoch: state.mapEpoch, kind: 'royale', fps: fps,
    arena: { cols: COLS, rows: ROWS, tile: TILE },
    frames: frames, meta: meta, events: events,
    eventsByTick: new Map(), changes: [], grid0: grid0, terrain: terrain,
    puSpawns: new Map(),
    duration: frames.length / fps, maxFrame: frames.length - 1,
    result: rep.result || null, stats: Array.isArray(rep.stats) ? rep.stats : [],
    seed: rep.seed != null ? rep.seed : null,
    gridCache: null, playerIdx: -1,
    royale_meta: rm, regions: regions, lootTypes: lootTypes,
    size: rep.size || 'mega', sizeLabel: rep.size_label || ''
  };
  state.replay = rep; state.prep = prep; state.mode = 'replay';
  state.resultKind = 'royale'; state.frame = 0; state.playing = true; state.speed = 1;
  if (els.overlay) { els.overlay.classList.remove('show'); els.overlay.innerHTML = ''; }
  state.overlayVisible = false; state.resultShown = false;
  lastTick = 0;
  if (els.seek) { els.seek.max = String(prep.maxFrame); els.seek.value = '0'; }
  var view = buildRoyaleView(0);
  if (view) { drawRoyaleScene(view); updateRoyaleHud(view); updateReplayTimeUI(view.time); }
  syncStatusUI();
}
function buildRoyaleView(frameFloat){
  var prep = state.prep;
  if (!prep || !prep.frames.length) return null;
  var frames = prep.frames, fps = prep.fps || 30, maxF = prep.maxFrame;
  var f = clamp(Number(frameFloat) || 0, 0, maxF);
  var f0 = Math.floor(f), f1 = Math.min(maxF, f0 + 1);
  var alpha = f1 === f0 ? 0 : (f - f0);
  var A = frames[f0] || [[], [], [], {}, {}], B = frames[f1] || A;
  var time = f / fps;
  var ta = A[0] || [], tb = B[0] || [], meta = prep.meta;
  var exA = A[4] || {};
  var tanks = new Array(meta.length);
  for (var i = 0; i < meta.length; i++) {
    var a = ta[i] || [0, 0, 0, 0, 0, 0], b = tb[i] || a;
    var hp = num(a[4], 0) + (num(b[4], 0) - num(a[4], 0)) * alpha;
    var inv = royInvAt(exA, i);
    tanks[i] = Object.assign({}, meta[i], {
      x: num(a[0], 0) + (num(b[0], 0) - num(a[0], 0)) * alpha,
      y: num(a[1], 0) + (num(b[1], 0) - num(a[1], 0)) * alpha,
      angle: lerpAngle(num(a[2], 0), num(b[2], 0), alpha),
      turret: lerpAngle(num(a[3], 0), num(b[3], 0), alpha),
      hp: Math.max(0, hp), max_hp: meta[i].max_hp || TANK_HP,
      shield: Math.max(0, num(a[5], 0) + (num(b[5], 0) - num(a[5], 0)) * alpha),
      alive: hp > 0.05, inv: inv, armorLv: inv[1] || 0,
      regionId: (exA.region && exA.region[i] != null) ? exA.region[i] : null,
      killCount: (exA.kills && exA.kills[i] != null) ? num(exA.kills[i], 0) : 0,
      dmgDone: (exA.damage && exA.damage[i] != null) ? num(exA.damage[i], 0) : 0,
      vx: (num(b[0], 0) - num(a[0], 0)) * fps, vy: (num(b[1], 0) - num(a[1], 0)) * fps
    });
  }
  var ba = A[1] || [], bb = B[1] || [], bullets = [];
  function ownerOf(bl){ return bl && bl[2] != null ? (num(bl[2], 0) | 0) : -1; }
  if (A === B || f0 === maxF) {
    for (var j0 = 0; j0 < ba.length; j0++) {
      var b0 = ba[j0], ow0 = ownerOf(b0), mt0 = meta[ow0];
      bullets.push({ x: num(b0[0], 0), y: num(b0[1], 0), owner: ow0, color: mt0 ? mt0.color : '#ffd166', vx: 0, vy: 0, alpha: 1 });
    }
  } else {
    var mb = new Array(bb.length), ma = new Array(ba.length), p, q;
    for (q = 0; q < bb.length; q++) mb[q] = false;
    for (p = 0; p < ba.length; p++) ma[p] = false;
    for (p = 0; p < ba.length; p++) {
      var ap = ba[p], aow = ownerOf(ap), best = -1, bd = 46 * 46;
      for (q = 0; q < bb.length; q++) {
        if (mb[q] || ownerOf(bb[q]) !== aow) continue;
        var dx0 = num(bb[q][0], 0) - num(ap[0], 0), dy0 = num(bb[q][1], 0) - num(ap[1], 0), d20 = dx0 * dx0 + dy0 * dy0;
        if (d20 <= bd) { bd = d20; best = q; }
      }
      var mtA = meta[aow];
      if (best >= 0) {
        ma[p] = true; mb[best] = true;
        var bx = num(bb[best][0], 0), by = num(bb[best][1], 0), ax = num(ap[0], 0), ay = num(ap[1], 0);
        bullets.push({ x: ax + (bx - ax) * alpha, y: ay + (by - ay) * alpha, owner: aow, color: mtA ? mtA.color : '#ffd166', vx: (bx - ax) * fps, vy: (by - ay) * fps, alpha: 1 });
      } else if (alpha < 0.98) {
        bullets.push({ x: num(ap[0], 0), y: num(ap[1], 0), owner: aow, color: mtA ? mtA.color : '#ffd166', vx: 0, vy: 0, alpha: Math.max(0, 1 - alpha * 1.25) });
      }
    }
    for (q = 0; q < bb.length; q++) {
      if (mb[q]) continue;
      if (alpha > 0.02) {
        var nb = bb[q], now2 = ownerOf(nb), mtB = meta[now2];
        bullets.push({ x: num(nb[0], 0), y: num(nb[1], 0), owner: now2, color: mtB ? mtB.color : '#ffd166', vx: 0, vy: 0, alpha: Math.min(1, alpha * 1.3) });
      }
    }
  }
  var crates = [], airMarks = [];
  for (var ae = 0; ae < prep.events.length; ae++) {
    var aev = prep.events[ae];
    if (aev && aev.type === 'airdrop' && num(aev.t, 0) <= time + 0.001) airMarks.push({ x: num(aev.x, 0), y: num(aev.y, 0) });
  }
  var crA = A[2] || [];
  for (var ci = 0; ci < crA.length; ci++) {
    var cr = crA[ci]; if (!cr) continue;
    var lt = royLootDef({ lootTypes: prep.lootTypes }, num(cr[2], 0));
    var air = false;
    for (var am = 0; am < airMarks.length; am++) if (Math.hypot(num(cr[0], 0) - airMarks[am].x, num(cr[1], 0) - airMarks[am].y) < 90) { air = true; break; }
    crates.push({ x: num(cr[0], 0), y: num(cr[1], 0), loot: num(cr[2], 0), def: lt, air: air });
  }
  var stRaw = A[3] || {};
  var storm = {
    cx: num(stRaw.cx, ARENA_W / 2), cy: num(stRaw.cy, ARENA_H / 2), r: num(stRaw.r, Math.min(ARENA_W, ARENA_H) * 0.45),
    dmg: num(stRaw.dmg, 1), phase: stRaw.phase != null ? stRaw.phase : 1, label: stRaw.label || '',
    next_cx: stRaw.next_cx != null ? num(stRaw.next_cx, ARENA_W / 2) : null, next_cy: stRaw.next_cy != null ? num(stRaw.next_cy, ARENA_H / 2) : null,
    next_r: stRaw.next_r != null ? num(stRaw.next_r, 0) : 0, shrink_in: num(stRaw.shrink_in, 0), shrinking: !!stRaw.shrinking
  };
  var aliveIdx = [], aliveSet = {};
  if (Array.isArray(exA.alive_idx)) aliveIdx = exA.alive_idx.map(Number).filter(function(x){ return x >= 0 && x < meta.length; });
  else for (var ai = 0; ai < tanks.length; ai++) if (tanks[ai].alive) aliveIdx.push(ai);
  for (var asi = 0; asi < aliveIdx.length; asi++) aliveSet[aliveIdx[asi]] = true;
  var deathTime = {};
  for (var ei = 0; ei < prep.events.length; ei++) {
    var ee = prep.events[ei]; if (!ee || typeof ee.t !== 'number' || ee.t > time + 0.001) continue;
    if ((ee.type === 'kill' || ee.type === 'storm_death') && ee.victim != null) deathTime[ee.victim] = ee.t;
  }
  var pickInfo = royEventLines({ meta: meta, lootTypes: prep.lootTypes }, prep.events, time, 0);
  var pickups = pickInfo.pickups;
  var rankLive = meta.map(function(t, i){
    var isAlive = !!aliveSet[i] || tanks[i].alive;
    return { idx: i, name: t.name, color: t.color, rank: t.rank, alive: isAlive, kills: num(tanks[i].killCount, 0), damage: num(tanks[i].dmgDone, 0), deathT: deathTime[i] != null ? deathTime[i] : null, pickups: pickups[i] || 0, time: isAlive ? time : (deathTime[i] != null ? deathTime[i] : time) };
  });
  var liveList = rankLive.filter(function(x){ return x.alive; }).sort(function(a, b){ return b.kills - a.kills || b.damage - a.damage || a.idx - b.idx; });
  var deadList = rankLive.filter(function(x){ return !x.alive; }).sort(function(a, b){ return (b.deathT || 0) - (a.deathT || 0) || a.idx - b.idx; });
  var aliveCount = num(exA.alive, liveList.length);
  var allOrdered = liveList.concat(deadList);
  for (var oi = 0; oi < allOrdered.length; oi++) allOrdered[oi].place = oi + 1;
  var focusIdx = -1;
  if (state.camLock) focusIdx = findTankIndexByKey({ tanks: tanks }, state.camLock.key);
  if (focusIdx < 0 && state.camMode === 'follow' && state.camFollow && state.camFollow.key) focusIdx = findTankIndexByKey({ tanks: tanks }, state.camFollow.key);
  if (focusIdx < 0 && liveList.length) focusIdx = liveList[0].idx;
  if (focusIdx < 0 && allOrdered.length) focusIdx = allOrdered[0].idx;
  var winnerEv = null;
  for (var wi2 = 0; wi2 < prep.events.length; wi2++) { var we = prep.events[wi2]; if (!we || typeof we.t !== 'number' || we.t > time + 0.001) continue; if (we.type === 'winner') winnerEv = we; }
  var ended = state.frame >= maxF - 0.5 || (prep.result && time >= prep.duration - 0.02);
  var rwinner = prep.result && prep.result.winner;
  if (!rwinner && winnerEv && winnerEv.who != null && meta[winnerEv.who]) rwinner = meta[winnerEv.who];
  var feedInfo = royEventLines({ meta: meta, lootTypes: prep.lootTypes }, prep.events, time, 5);
  var feedLines = feedInfo.lines.filter(function(x){ return time - x.t <= 11 || ended; });
  var fx = [];
  for (var fi = 0; fi < prep.events.length; fi++) {
    var fe = prep.events[fi]; if (!fe || typeof fe.t !== 'number' || fe.t > time || time - fe.t > 1.3) continue;
    if (fe.type === 'kill' || fe.type === 'storm_death' || fe.type === 'airdrop' || fe.type === 'pickup') fx.push(fe);
  }
  var gc = replayGridAt(f0);
  var grid = gc ? gc.grid : prep.grid0;
  var mapKey = 'roy' + prep.epoch + ':' + (gc ? gc.applied : 0) + ':' + ARENA_W + 'x' + ARENA_H;
  return {
    mode: 'replay', kind: 'royale', ffa: true, fps: fps, time: time, timeLimit: prep.duration, seed: prep.seed,
    tanks: tanks, bullets: bullets, crates: crates, storm: storm, extra: exA,
    aliveCount: Math.max(aliveCount, liveList.length), total: meta.length, aliveIdx: aliveIdx,
    rankingLive: allOrdered, liveList: liveList, deadList: deadList,
    leaderIdx: liveList.length ? liveList[0].idx : (allOrdered.length ? allOrdered[0].idx : -1),
    focusIdx: focusIdx, feedEvents: feedLines, fx: fx, pickups: pickups,
    regions: prep.regions, lootTypes: prep.lootTypes,
    grid: grid, terrain: prep.terrain, mapKey: mapKey, meta: meta,
    battle: null, powerups: [], camEvents: [], focus: [liveList.length ? liveList[0].idx : -1, -1],
    ended: ended, winner: rwinner || (liveList.length ? tanks[liveList[0].idx] : null), winnerIdx: rwinner && rwinner.idx != null ? rwinner.idx : (liveList.length ? liveList[0].idx : -1)
  };
}

/* ---------- 吃鸡模式：绘制（区域 / 毒圈 / 补给箱 / 子弹 / 小地图） ---------- */
function drawRoyaleStorm(g, view, cam){
  var st = view.storm; if (!st || !(st.r > 0)) return;
  var cx = st.cx, cy = st.cy, r = st.r;
  var sudden = /突然死亡/.test(st.label || '') || num(st.dmg, 0) >= 45;
  cam = cam || camNow || { x: 0, y: 0, w: ARENA_W, h: ARENA_H };
  g.save();
  g.beginPath(); g.rect(cam.x - 6, cam.y - 6, cam.w + 12, cam.h + 12);
  g.arc(cx, cy, r, 0, TAU, true);
  g.fillStyle = sudden ? 'rgba(132,22,34,.44)' : 'rgba(70,18,104,.36)'; g.fill('evenodd');
  g.beginPath(); g.rect(cam.x - 6, cam.y - 6, cam.w + 12, cam.h + 12);
  g.arc(cx, cy, r, 0, TAU, true);
  g.clip('evenodd');
  g.strokeStyle = sudden ? 'rgba(255,120,110,.22)' : 'rgba(199,146,234,.18)'; g.lineWidth = 2;
  var step = 30, x0 = cam.x - cam.h - step;
  for (var x = x0; x < cam.x + cam.w + step; x += step) { g.beginPath(); g.moveTo(x, cam.y); g.lineTo(x + cam.h, cam.y + cam.h); g.stroke(); }
  g.restore();
  g.save();
  g.strokeStyle = sudden ? 'rgba(255,120,100,.98)' : 'rgba(126,255,220,.96)'; g.lineWidth = 3.4; g.shadowColor = sudden ? '#ff7864' : '#7effdc'; g.shadowBlur = 16;
  g.beginPath(); g.arc(cx, cy, r, 0, TAU); g.stroke();
  g.shadowBlur = 0;
  g.strokeStyle = sudden ? 'rgba(255,120,100,.25)' : 'rgba(126,255,220,.22)'; g.lineWidth = 10;
  g.beginPath(); g.arc(cx, cy, r + 5, 0, TAU); g.stroke();
  g.restore();
  if (st.next_r > 0 && st.next_cx != null && st.next_cy != null) {
    g.save();
    g.strokeStyle = 'rgba(255,228,140,.92)'; g.lineWidth = 2.4; g.setLineDash([12, 9]); g.lineDashOffset = -((view.time || 0) * 26);
    g.beginPath(); g.arc(st.next_cx, st.next_cy, st.next_r, 0, TAU); g.stroke();
    g.setLineDash([]);
    var nt = st.shrinking ? '缩圈中' : (st.shrink_in > 0 ? ('下一圈 ' + Number(st.shrink_in).toFixed(1) + 's') : '下一圈');
    g.font = '800 12px "Microsoft YaHei","PingFang SC",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    var tw = g.measureText(nt).width + 16;
    var lx = st.next_cx, ly = Math.max(cam.y + 26, st.next_cy - st.next_r - 16);
    g.fillStyle = 'rgba(28,24,8,.9)'; roundRect(g, lx - tw / 2, ly - 10, tw, 20, 7); g.fill();
    g.strokeStyle = 'rgba(255,228,140,.65)'; g.lineWidth = 1; roundRect(g, lx - tw / 2, ly - 10, tw, 20, 7); g.stroke();
    g.fillStyle = '#ffe6a8'; g.fillText(nt, lx, ly + 0.5);
    g.restore();
  }
}
function drawRoyaleRegions(g, view){
  var rs = view.regions || []; if (!rs.length) return;
  for (var i = 0; i < rs.length; i++) {
    var r = rs[i]; if (!r) continue;
    var x = num(r.x, 0) * TILE, y = num(r.y, 0) * TILE, w = num(r.w, 0) * TILE, h = num(r.h, 0) * TILE;
    var col = r.color || '#8fb6d8';
    g.save();
    g.fillStyle = hexA(col, 0.055); g.fillRect(x, y, w, h);
    g.strokeStyle = hexA(col, 0.62); g.lineWidth = 2.2; g.setLineDash([10, 7]); g.strokeRect(x + 1, y + 1, w - 2, h - 2); g.setLineDash([]);
    g.strokeStyle = hexA(col, 0.95); g.lineWidth = 4;
    var cl = Math.min(34, w * 0.14, h * 0.14);
    [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]].forEach(function(c){
      g.beginPath(); g.moveTo(c[0] + c[2] * cl, c[1]); g.lineTo(c[0], c[1]); g.lineTo(c[0], c[1] + c[3] * cl); g.stroke();
    });
    g.restore();
  }
}
function drawRoyaleRegionLabels(g, view, cam, dpr){
  var rs = view.regions || []; if (!rs.length) return;
  g.save();
  g.font = '900 11px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'left'; g.textBaseline = 'middle';
  for (var i = 0; i < rs.length; i++) {
    var r = rs[i]; if (!r) continue;
    var x1 = (num(r.x, 0) * TILE - cam.x) * cam.sx, y1 = (num(r.y, 0) * TILE - cam.y) * cam.sy;
    var x2 = ((num(r.x, 0) + num(r.w, 0)) * TILE - cam.x) * cam.sx, y2 = ((num(r.y, 0) + num(r.h, 0)) * TILE - cam.y) * cam.sy;
    if (x2 < 4 || y2 < 4 || x1 > cam.cssW - 4 || y1 > cam.cssH - 4) continue;
    var col = r.color || '#8fb6d8';
    var tier = royTierStars(r.tier), name = r.name || ('区域 ' + r.id);
    var txt = name + (tier ? ' ' + tier : '');
    var tw = g.measureText(txt).width + 16;
    var rcx = (x1 + x2) / 2, rcy = (y1 + y2) / 2;
    var lx = Math.max(8, Math.min(cam.cssW - tw - 8, rcx - tw / 2));
    var ly = Math.max(8, Math.min(cam.cssH - 22, rcy - 10));
    if (miniMapRect && lx + tw > miniMapRect.x - 6 && ly < miniMapRect.y + miniMapRect.h + 6) ly = miniMapRect.y + miniMapRect.h + 10;
    g.fillStyle = 'rgba(6,11,18,.82)'; roundRect(g, lx, ly, tw, 19, 6); g.fill();
    g.strokeStyle = hexA(col, 0.72); g.lineWidth = 1.1; roundRect(g, lx, ly, tw, 19, 6); g.stroke();
    g.fillStyle = col;
    g.beginPath(); g.arc(lx + 7.5, ly + 9.5, 3.2, 0, TAU); g.fill();
    g.fillStyle = '#f1f7ff';
    g.fillText(txt, lx + 13, ly + 10);
  }
  g.restore();
}

function drawRoyaleCrates(g, view, cam, dpr){
  var cs = view.crates || []; if (!cs.length) return;
  g.save();
  for (var i = 0; i < cs.length; i++) {
    var c = cs[i]; if (!c) continue;
    var sx = (c.x - cam.x) * cam.sx, sy = (c.y - cam.y) * cam.sy;
    if (sx < -20 || sy < -20 || sx > cam.cssW + 20 || sy > cam.cssH + 20) continue;
    var def = c.def || { color: '#ffd166', icon: '📦', kind: 'loot', name: '补给' };
    var isAir = !!c.air || def.kind === 'airdrop' || (def.name || '').indexOf('空投') >= 0;
    var size = isAir ? 22 : 16;
    var col = def.color || '#ffd166';
    var pulse = 0.5 + 0.5 * Math.sin((view.time || 0) * 4 + i * 1.7);
    g.save();
    g.translate(sx, sy);
    if (isAir) {
      g.strokeStyle = hexA(col, 0.55 + 0.35 * pulse); g.lineWidth = 2;
      g.beginPath(); g.arc(0, 0, size * 0.9 + pulse * 3, 0, TAU); g.stroke();
      g.fillStyle = hexA('#ffd166', 0.12); g.beginPath(); g.arc(0, 0, size * 0.8, 0, TAU); g.fill();
    } else {
      g.fillStyle = hexA(col, 0.16); g.beginPath(); g.arc(0, 0, size * 0.8, 0, TAU); g.fill();
    }
    g.fillStyle = 'rgba(6,11,18,.92)'; roundRect(g, -size / 2, -size / 2, size, size, 4); g.fill();
    g.strokeStyle = hexA(col, 0.95); g.lineWidth = 1.6; roundRect(g, -size / 2, -size / 2, size, size, 4); g.stroke();
    g.fillStyle = hexA(col, 0.22); roundRect(g, -size / 2 + 2, -size / 2 + 2, size - 4, 3, 1.5); g.fill();
    g.font = (isAir ? 12 : 9) + 'px "Segoe UI Emoji","Microsoft YaHei",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillStyle = '#fff'; g.fillText(def.icon || (isAir ? '🪂' : '📦'), 0, 1);
    if (isAir) {
      g.font = '900 8.5px "Microsoft YaHei","PingFang SC",sans-serif';
      g.fillStyle = '#ffe6a8'; g.fillText('空投', 0, -size / 2 - 7);
    }
    g.restore();
  }
  g.restore();
}
function drawRoyaleBullets(g, view, time){
  if (Forge.active) return;
  var bs = view.bullets || [];
  for (var i = 0; i < bs.length; i++) {
    var b = bs[i]; if (!b) continue;
    var col = b.color || '#ffd166';
    var ang = Math.atan2(b.vy || 0, b.vx || 0);
    g.save();
    g.globalAlpha = b.alpha == null ? 1 : b.alpha;
    g.translate(b.x, b.y);
    if (Math.hypot(b.vx || 0, b.vy || 0) > 30) {
      g.rotate(ang);
      var grd = g.createLinearGradient(-18, 0, 5, 0);
      grd.addColorStop(0, hexA(col, 0)); grd.addColorStop(1, hexA(col, 0.9));
      g.strokeStyle = grd; g.lineWidth = 3; g.lineCap = 'round';
      g.beginPath(); g.moveTo(-18, 0); g.lineTo(2, 0); g.stroke();
    }
    g.shadowColor = col; g.shadowBlur = 10;
    g.fillStyle = '#fff8e6'; g.beginPath(); g.arc(0, 0, 2.4, 0, TAU); g.fill();
    g.shadowBlur = 0; g.fillStyle = col; g.beginPath(); g.arc(0, 0, 4.2, 0, TAU); g.globalAlpha *= 0.45; g.fill();
    g.restore();
  }
}
function drawRoyaleFx(g, view, time){
  if (Forge.active) return;
  var fx = view.fx || [];
  for (var i = 0; i < fx.length; i++) {
    var e = fx[i]; if (!e) continue;
    var age = time - num(e.t, 0); if (age < 0 || age > 1.3) continue;
    Forge.fx(g,e,age,1.3);
    var k = age / 1.3, fade = 1 - k;
    g.save();
    if (e.type === 'kill' || e.type === 'storm_death') {
      var col = e.type === 'storm_death' ? '#c792ea' : '#ffb86b';
      g.globalAlpha = fade * 0.9;
      g.strokeStyle = col; g.lineWidth = 2.4;
      g.beginPath(); g.arc(num(e.x, 0), num(e.y, 0), 8 + k * 26, 0, TAU); g.stroke();
      g.globalAlpha = fade * 0.5;
      g.fillStyle = col; g.beginPath(); g.arc(num(e.x, 0), num(e.y, 0), 4 + k * 10, 0, TAU); g.fill();
    } else if (e.type === 'airdrop') {
      g.globalAlpha = fade * 0.8; g.strokeStyle = '#ffd166'; g.lineWidth = 2;
      g.beginPath(); g.arc(num(e.x, 0), num(e.y, 0), 12 + k * 40, 0, TAU); g.stroke();
    } else if (e.type === 'pickup') {
      g.globalAlpha = fade * 0.8; g.strokeStyle = '#7effdc'; g.lineWidth = 1.8;
      g.beginPath(); g.arc(num(e.x, 0), num(e.y, 0), 6 + k * 16, 0, TAU); g.stroke();
    }
    g.restore();
  }
}

function drawRoyaleMinimap(g, view, cam, cssW, cssH){
  var mw = clamp(Math.round(cssW * 0.15), 112, 190);
  var mh = Math.max(64, Math.round(mw * ARENA_H / ARENA_W));
  var mx = cssW - mw - 10, my = 10;
  miniMapRect = { x: mx, y: my, w: mw, h: mh };
  var layer = ensureMapLayer(view.grid, view.mapKey || 'roy');
  var key = 'roy|' + (view.mapKey || '') + '|' + ARENA_W + 'x' + ARENA_H + '|' + mw + 'x' + mh;
  if (miniMapCache.key !== key || !miniMapCache.canvas) {
    var off = document.createElement('canvas'); off.width = mw; off.height = mh;
    var mg = off.getContext('2d');
    if (mg) {
      mg.fillStyle = '#0a1119'; mg.fillRect(0, 0, mw, mh);
      if (layer) { try { mg.drawImage(layer, 0, 0, mw, mh); } catch (e) {} }
      var rs = view.regions || [];
      for (var ri = 0; ri < rs.length; ri++) {
        var r = rs[ri]; if (!r) continue;
        mg.strokeStyle = hexA(r.color || '#8fb6d8', 0.65); mg.lineWidth = 1;
        mg.strokeRect(num(r.x, 0) * TILE / ARENA_W * mw, num(r.y, 0) * TILE / ARENA_H * mh, num(r.w, 0) * TILE / ARENA_W * mw, num(r.h, 0) * TILE / ARENA_H * mh);
      }
    }
    miniMapCache = { key: key, canvas: off };
  }
  g.save();
  g.fillStyle = 'rgba(5,9,14,.9)'; roundRect(g, mx - 2, my - 2, mw + 4, mh + 4, 8); g.fill();
  g.strokeStyle = 'rgba(160,130,200,.55)'; g.lineWidth = 1; roundRect(g, mx - 1.5, my - 1.5, mw + 3, mh + 3, 8); g.stroke();
  g.drawImage(miniMapCache.canvas, mx, my, mw, mh);
  var st = view.storm;
  if (st && st.r > 0) {
    var scx = mx + clamp(st.cx, 0, ARENA_W) / ARENA_W * mw, scy = my + clamp(st.cy, 0, ARENA_H) / ARENA_H * mh;
    var sr = st.r / ARENA_W * mw;
    g.strokeStyle = 'rgba(126,255,220,.95)'; g.lineWidth = 1.4; g.beginPath(); g.arc(scx, scy, sr, 0, TAU); g.stroke();
    if (st.next_r > 0 && st.next_cx != null) {
      g.strokeStyle = 'rgba(255,228,140,.9)'; g.setLineDash([3, 3]); g.lineWidth = 1.1;
      g.beginPath(); g.arc(mx + clamp(st.next_cx, 0, ARENA_W) / ARENA_W * mw, my + clamp(st.next_cy, 0, ARENA_H) / ARENA_H * mh, st.next_r / ARENA_W * mw, 0, TAU); g.stroke(); g.setLineDash([]);
    }
  }
  var cs = view.crates || [];
  for (var ci = 0; ci < cs.length; ci++) {
    var c = cs[ci], def = c.def || {};
    g.fillStyle = def.color || '#ffd166';
    g.fillRect(mx + c.x / ARENA_W * mw - 1.4, my + c.y / ARENA_H * mh - 1.4, 2.8, 2.8);
  }
  var x0 = clamp(cam.x, 0, ARENA_W), y0 = clamp(cam.y, 0, ARENA_H), x1 = clamp(cam.x + cam.w, 0, ARENA_W), y1 = clamp(cam.y + cam.h, 0, ARENA_H);
  var vwPx = (x1 - x0) / ARENA_W * mw, vhPx = (y1 - y0) / ARENA_H * mh;
  if (vwPx < mw - 1.5 || vhPx < mh - 1.5) { g.strokeStyle = 'rgba(255,214,130,.95)'; g.lineWidth = 1.4; g.strokeRect(mx + x0 / ARENA_W * mw, my + y0 / ARENA_H * mh, Math.max(2, vwPx), Math.max(2, vhPx)); }
  var ts = view.tanks || [], lockIdx = state.camLock ? findTankIndexByKey(view, state.camLock.key) : -1;
  for (var j = 0; j < ts.length; j++) {
    var tk = ts[j]; if (!tk || !tk.alive) continue;
    g.fillStyle = tk.color || '#ffd166';
    g.beginPath(); g.arc(mx + tk.x / ARENA_W * mw, my + tk.y / ARENA_H * mh, tk.idx === view.focusIdx ? 2.8 : 2.1, 0, TAU); g.fill();
    if (tk.idx === view.focusIdx || j === lockIdx) { g.strokeStyle = j === lockIdx ? '#ffd166' : 'rgba(255,255,255,.8)'; g.lineWidth = j === lockIdx ? 1.5 : 1; g.beginPath(); g.arc(mx + tk.x / ARENA_W * mw, my + tk.y / ARENA_H * mh, j === lockIdx ? 5 : 4, 0, TAU); g.stroke(); }
  }
  g.restore();
}
function drawRoyaleScene(view){
  var g = ctx; if (!g || !view) return;
  prepareTankVisuals(view);
  var time = view.time || 0;
  var grid = view.grid;
  var layer;
  view._spec = null; view.spectate = null;
  syncSpectateBar(null, null); syncTacticsBar(null, null);
  var cam = computeCamera(view); camNow = cam;
  var cwDev = (els.cv && els.cv.width) || 960, chDev = (els.cv && els.cv.height) || 640;
  var dpr = (els.cv && els.cv.clientWidth) ? (cwDev / els.cv.clientWidth) : 1;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, cwDev, chDev);
  const gpuFrame=Forge.battle(view,cam,COLS,ROWS,()=>true);
  if(!gpuFrame){layer=ensureMapLayer(grid,view.mapKey||'roy');g.fillStyle='#060a10';g.fillRect(0,0,cwDev,chDev)}
  g.setTransform(cam.sx * dpr, 0, 0, cam.sy * dpr, (cam.ox - cam.x * cam.sx) * dpr, (cam.oy - cam.y * cam.sy) * dpr);
  if (layer) g.drawImage(layer, 0, 0); else if(!gpuFrame) { g.fillStyle = '#0a1018'; g.fillRect(0, 0, ARENA_W, ARENA_H); }
  if (view.terrain) drawTerrainLayer(g, view.terrain, time);
  drawRoyaleRegions(g, view);
  drawRoyaleStorm(g, view, cam);
  for (var w = 0; w < view.tanks.length; w++) { var tw = view.tanks[w]; if (tw && !tw.alive) drawWreck(g, tw, time); }
  for (var b = 0; b < view.tanks.length; b++) { var tb = view.tanks[b]; if (tb && tb.alive) drawTankBody(g, tb, time, false); }
  var lockIdxC = state.camLock ? findTankIndexByKey(view, state.camLock.key) : -1;
  var followIdxC = (!state.camLock && state.camMode === 'follow' && state.camFollow && state.camFollow.key) ? findTankIndexByKey(view, state.camFollow.key) : -1;
  var focusIdxC = lockIdxC >= 0 ? lockIdxC : (followIdxC >= 0 ? followIdxC : view.focusIdx);
  for (var o = 0; o < view.tanks.length; o++) {
    var to = view.tanks[o]; if (!to || !to.alive) continue;
    drawTankOverlay(g, to, time, { dense: true, ffa: true, idx: o, focus: (o === focusIdxC || o === lockIdxC), labels: !!(camNow && camNow.zoom >= 1.6), kind: 'royale' });
  }
  drawRoyaleBullets(g, view, time);
  drawRoyaleFx(g, view, time);
  drawLockMarker(g, view, time);
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawRoyaleCrates(g, view, cam, dpr);
  drawRoyaleRegionLabels(g, view, cam, dpr);
  if (cam.avail && view.mode !== 'idle') drawRoyaleMinimap(g, view, cam, cam.cssW, cam.cssH); else miniMapRect = null;
  syncCamView(true, view);
  state.lastDraw = view;
}

function royEquipHTML(view){
  var i = view.focusIdx != null ? view.focusIdx : -1;
  var t = (i >= 0 && view.tanks) ? view.tanks[i] : null;
  if (!t) return '';
  var inv = t.inv || royInvAt({}, i);
  var wpn = num(inv[0], 0), armor = num(inv[1], 0), shield = num(inv[2], 0), engine = num(inv[3], 0), med = num(inv[4], 0), scope = num(inv[5], 0), bounce = num(inv[6], 0), stim = num(inv[7], 0);
  var empty = !(wpn || armor || shield || engine || med || scope || bounce || stim);
  var lockKey = state.camLock && state.camLock.key;
  var isLock = !!(lockKey && t && tankKey(t, i) === lockKey);
  var rn = royRegionName(view, t.regionId);
  var head = '<div class="eq-top"><span class="eq-dot" style="background:' + esc(t.color || '#ffd166') + '"></span><span class="eq-name">' + esc(t.name || '?') + '</span>' +
    (t.rank ? '<span class="eq-rank">' + esc(t.rank) + '</span>' : '') + '<span class="eq-rank">' + (isLock ? '🔒 锁定' : '👁 关注') + '</span></div>' +
    '<div class="eq-meta">' + (t.alive ? ('HP ' + Math.round(t.hp || 0) + '/' + Math.round(t.max_hp || 100) + ' · 护盾 ' + Math.round(t.shield || 0)) : '已淘汰') +
    ' · 📍 ' + esc(rn) + ' · 击杀 ' + num(t.killCount, 0) + ' · 伤害 ' + Math.round(num(t.dmgDone, 0)) + '</div>';
  if (empty) {
    return head + '<div class="eq-empty">✋ 空手 · 开局什么都没有 · 靠近补给箱/空投自动拾取</div>';
  }
  function item(icon, label, val, off){
    return '<div class="eq-item' + (off ? ' off' : '') + '"><b>' + icon + ' ' + label + '</b><small>' + val + '</small></div>';
  }
  var grid = '<div class="eq-grid">' +
    item('🔫', '武器', wpn ? ('Lv.' + wpn) : '—', !wpn) +
    item('🛡', '护甲', armor ? ('Lv.' + armor) : '—', !armor) +
    item('💠', '护盾', shield ? String(Math.round(shield)) : '—', !shield) +
    item('⚙', '引擎', engine ? ('Lv.' + engine) : '—', !engine) +
    item('💉', '急救包', med ? ('×' + med) : '—', !med) +
    item('🎯', '瞄准镜', scope ? ('Lv.' + scope) : '—', !scope) +
    item('🪃', '弹射器', bounce ? ('Lv.' + bounce) : '—', !bounce) +
    item('⚡', '兴奋剂', stim ? (Number(stim).toFixed(1) + 's') : '—', !stim) +
    '</div>';
  return head + grid;
}
function updateRoyaleHud(view){
  if (!view || view.kind !== 'royale') return;
  setV14Mode('royale');
  hideBountyUi();
  var ab = document.getElementById('abHud'); if (ab) ab.hidden = true;
  hideBigUi();
  var hud = $('royaleHud'); if (hud) hud.hidden = false;
  var prep = state.prep || {};
  var st = view.storm || {};
  var phases = (prep.royale_meta && Array.isArray(prep.royale_meta.phases)) ? prep.royale_meta.phases.length : 5;
  var phaseNo = (st.phase != null ? num(st.phase, 0) : 0) + 1;
  var phaseLbl = st.label || '';
  var phaseText = (phaseLbl && phaseLbl.indexOf('阶段') >= 0) ? phaseLbl : ('阶段 ' + phaseNo + '/' + phases + (phaseLbl ? ' · ' + phaseLbl : ''));
  var sudden = /突然死亡/.test(phaseLbl) || num(st.dmg, 0) >= 45;
  var shrinkTxt = st.shrinking ? '缩圈中' : (st.shrink_in > 0 ? ('缩圈 ' + Number(st.shrink_in).toFixed(1) + 's') : '等待缩圈');
  var focus = (view.focusIdx >= 0 && view.tanks) ? view.tanks[view.focusIdx] : null;
  var rn = focus ? royRegionName(view, focus.regionId) : '—';
  var leader = (view.leaderIdx >= 0 && view.tanks) ? view.tanks[view.leaderIdx] : null;
  var html = '<span class="bh-title">🍗 吃鸡模式</span>' +
    '<span class="bh-side a" style="border-color:rgba(199,146,234,.52)"><span class="bh-sub">存活</span><b>' + view.aliveCount + '</b><span class="bh-sub">/ ' + view.total + '</span></span>' +
    '<span class="bh-pill">🌪 ' + esc(phaseText) + '</span>' +
    '<span class="bh-pill ' + (st.shrinking ? 'warn' : '') + '">' + (st.shrinking ? '⚠ ' : '⏳ ') + esc(shrinkTxt) + '</span>' +
    '<span class="bh-pill storm' + (sudden ? ' warn' : '') + '">☠ 风暴 -' + esc(String(st.dmg != null ? st.dmg : '—')) + '/s</span>' +
    '<span class="bh-pill">📍 ' + esc(rn) + '</span>' +
    '<span class="bh-mid"><span class="bh-timer">' + fmtSec(view.time || 0) + '</span><span class="bh-pill">/ ' + fmtSec(view.timeLimit || 0) + '</span></span>' +
    (leader ? '<span class="bh-pill">🎯 领先：' + esc(leader.name || '?') + ' · ' + num(leader.killCount, 0) + ' 杀</span>' : '') +
    '<span class="bh-pill">' + esc(prep.sizeLabel || (prep.size === 'grand' ? '大 120×80' : '巨型 160×100')) + ' · FFA</span>';
  if (royHudSig !== html) { royHudSig = html; if (hud) hud.innerHTML = html; }
  // 击杀/拾取/空投/风暴播报
  var feed = $('royaleFeed');
  if (feed) {
    var lines = view.feedEvents || [];
    var fhtml = lines.map(function(x){ return '<div class="feed-line ' + x.cls + '">' + esc(x.text) + '<small>' + (Math.round(x.t * 10) / 10).toFixed(1) + 's</small></div>'; }).join('');
    if (royFeedSig !== fhtml) { royFeedSig = fhtml; feed.innerHTML = fhtml; feed.hidden = !fhtml; }
    else if (!fhtml) feed.hidden = true;
  }
  // 实时排行
  var rk = $('royaleRank');
  if (rk) {
    if (miniMapRect) rk.style.top = Math.round(miniMapRect.y + miniMapRect.h + 8) + 'px';
    var rows = view.rankingLive || [];
    var rhtml = '<div class="rr-title"><span>🏆 实时排行</span><span>存活 ' + view.aliveCount + '/' + view.total + '</span></div>';
    for (var ri = 0; ri < rows.length; ri++) {
      var x = rows[ri];
      var isFocus = x.idx === view.focusIdx;
      rhtml += '<div class="rr-row' + (x.alive ? '' : ' dead') + (isFocus ? ' me' : '') + '" data-roy-focus="' + x.idx + '" title="' + esc((x.rank || '') + ' · 存活 ' + (x.alive ? '中' : '已淘汰') + ' · 存活时间 ' + fmtSec(x.time) + 's · 拾取 ' + x.pickups + ' · 伤害 ' + Math.round(x.damage)) + '">' +
        '<span class="rr-place">' + x.place + '</span><span class="rr-dot" style="background:' + esc(x.color || '#ffd166') + '"></span>' +
        '<span class="rr-name">' + esc(x.name || '?') + (x.rank ? ' <small style="opacity:.55;font-weight:600">' + esc(x.rank) + '</small>' : '') + '</span>' +
        '<span class="rr-k" title="击杀">' + num(x.kills, 0) + '杀</span><span class="rr-d" title="伤害">' + Math.round(num(x.damage, 0)) + '</span></div>';
    }
    if (royRankSig !== rhtml) { royRankSig = rhtml; rk.innerHTML = rhtml; rk.hidden = !rows.length; }
    if (!rk._brBound) {
      rk._brBound = true;
      rk.addEventListener('click', function(e){
        var row = e.target && e.target.closest ? e.target.closest('[data-roy-focus]') : null;
        if (!row) return;
        var idx = +row.getAttribute('data-roy-focus');
        var v = camCurView();
        if (v && v.tanks && v.tanks[idx] && v.tanks[idx].alive) { lockTankByIndex(idx, false); if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (err) {} } }
        else if (v && v.tanks && v.tanks[idx]) toast('该选手已淘汰，无法锁定', true);
      });
    }
  }
  // 装备栏（锁定 / 跟随 / 当前领先者）
  var eq = $('royaleEquip');
  if (eq) {
    var ehtml = royEquipHTML(view);
    if (royEquipSig !== ehtml) { royEquipSig = ehtml; eq.innerHTML = ehtml; eq.hidden = !ehtml; }
  }
  // 吃鸡横幅（回放结束且结果面板未遮住时）
  var bn = $('royaleBanner');
  if (bn) {
    var winner = view.winner || null;
    var show = !!(view.ended && winner && !state.overlayVisible);
    var bhtml = '';
    if (show) {
      var wname = winner.name || '?';
      var wk = winner.idx != null && view.tanks ? num(view.tanks[winner.idx] && view.tanks[winner.idx].killCount, 0) : 0;
      bhtml = '<div class="rb-title">🍗 大吉大利，今晚吃鸡！</div><div class="rb-sub">冠军：<b>' + esc(wname) + '</b>' + (winner.rank ? ' · ' + esc(winner.rank) : '') + ' · 击杀 ' + wk + '</div>';
    }
    if (royBannerSig !== bhtml) { royBannerSig = bhtml; bn.innerHTML = bhtml; bn.hidden = !bhtml; }
  }
}
function showRoyaleResult(){
  var prep = state.prep;
  if (!prep || prep.kind !== 'royale') return;
  var overlay = els.overlay; if (!overlay) return;
  var r = prep.result || {}, meta = prep.meta || [], stats = prep.stats || [];
  var statMap = {}; stats.forEach(function(s){ if (s && s.idx != null) statMap[s.idx] = s; });
  var ranking = Array.isArray(r.ranking) ? r.ranking.slice() : [];
  if (!ranking.length) {
    meta.forEach(function(t, i){
      var s = statMap[i] || {};
      ranking.push({ place: s.placement != null ? s.placement : (i + 1), idx: i, name: t.name, rank: t.rank, color: t.color, kills: s.kills, damage: s.damage, alive: s.alive, time: s.time });
    });
    ranking.sort(function(a, b){ return num(a.place, 999) - num(b.place, 999); });
  }
  var winner = r.winner && (r.winner.name || r.winner.idx != null) ? r.winner : (ranking[0] || null);
  var wIdx = winner && winner.idx != null ? winner.idx : (ranking[0] ? ranking[0].idx : -1);
  var wName = winner && winner.name ? winner.name : (meta[wIdx] ? meta[wIdx].name : '?');
  var wRank = winner && winner.rank ? winner.rank : (meta[wIdx] ? meta[wIdx].rank : '');
  var wColor = winner && winner.color ? winner.color : (meta[wIdx] ? meta[wIdx].color : '#ffd166');
  var wRow = ranking.filter(function(x){ return x.idx === wIdx; })[0] || ranking[0] || {};
  var aliveEnd = r.alive_end != null ? r.alive_end : (ranking.filter(function(x){ return x.alive; }).length);
  var timeVal = r.time != null ? r.time : prep.duration;
  var reason = '最后存活者吃鸡';
  if (r.reason === 'last_alive' || r.reason === 'last_man' || r.reason === 'kill' || r.reason === 'winner' || r.reason === 'royale' || r.reason === 'solo') reason = '最后存活者吃鸡';
  else if (r.reason === 'wipe') reason = '全场淘汰 · 最后存活者吃鸡';
  else if (r.reason === 'timeout' || r.reason === 'time') reason = '时间到 · 按存活 / 血量 / 击杀排名';
  else if (r.reason) reason = String(r.reason);
  else if (aliveEnd > 1) reason = '时间到 · 按存活 / 血量 / 击杀排名';
  var rows = ranking.map(function(x, k){
    var s = statMap[x.idx] || {};
    var isWin = x.idx === wIdx;
    var place = x.place != null ? x.place : (k + 1);
    var medal = place === 1 ? '🥇' : place === 2 ? '🥈' : place === 3 ? '🥉' : ('#' + place);
    var loot = x.loot_picked != null ? x.loot_picked : s.loot_picked;
    var tm = x.time != null ? x.time : s.time;
    var kills = x.kills != null ? x.kills : s.kills;
    var dmg = x.damage != null ? x.damage : s.damage;
    return '<tr class="' + (isWin ? 'roy-win-row' : '') + '"><td><span class="rank-medal' + (place <= 3 ? ' g' + place : '') + '">' + medal + '</span></td>' +
      '<td><span class="t-name"><span class="dot" style="background:' + esc(x.color || '#ffd166') + ';color:' + esc(x.color || '#ffd166') + '"></span>' + (isWin ? '🍗 ' : '') + esc(x.name || '?') + (x.rank ? ' <span class="kit-chip">' + esc(x.rank) + '</span>' : '') + '</span></td>' +
      '<td>' + num(kills, 0) + '</td><td class="dmg">' + Math.round(num(dmg, 0)) + '</td><td>' + (tm != null ? fmtSec(tm) + 's' : '—') + '</td><td>' + (loot != null ? num(loot, 0) : '—') + '</td><td>' + (x.alive ? '存活' : '淘汰') + '</td></tr>';
  }).join('');
  var table = '<div class="res-table-wrap"><table class="res-table many roy-table"><thead><tr><th>名次</th><th>AI / 算法</th><th>击杀</th><th>伤害</th><th>存活时间</th><th>拾取</th><th>状态</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  var html = '<div class="res-card wide" style="--win:' + esc(wColor || '#ffd166') + '">' +
    '<div class="res-eyebrow">🍗 吃鸡模式 · ' + esc(prep.sizeLabel || (prep.size === 'grand' ? '大 120×80' : '巨型 160×100')) + ' · ' + meta.length + ' 人 FFA' + (prep.seed != null ? ' · 种子 #' + esc(String(prep.seed)) : '') + '</div>' +
    '<div class="roy-result-banner"><div class="rrb-title">🍗 大吉大利，今晚吃鸡！</div><div class="rrb-sub">冠军：<b>' + esc(wName) + '</b>' + (wRank ? ' · ' + esc(wRank) : '') + ' · 击杀 ' + num(wRow.kills, 0) + ' · 用时 ' + fmtSec(timeVal) + ' 秒</div></div>' +
    '<div class="res-sub">' + esc(reason) + ' · 参赛 <b>' + meta.length + '</b> 人 · 存活至最后 <b>' + aliveEnd + '</b> 人 · 拾取/击杀/伤害来自完整排名</div>' +
    table +
    '<div class="res-actions"><button class="btn primary" type="button" data-act="royale-again">↻ 再吃一局</button><button class="btn ghost" type="button" data-act="royale-config">⚙ 吃鸡设置</button><button class="btn ghost" type="button" data-act="replay">↺ 重播回放</button><button class="btn ghost" type="button" data-act="close">查看棋盘</button></div>' +
    '<div class="res-note">经典规则（无技能 / 无车型）· 开局空手 · 12 区域 + 补给箱/空投 · 毒圈 5 阶段（圈外掉血递增）· 最后存活者吃鸡；超时按存活/血量/击杀排名。名次表来自 result.ranking（缺失时由 stats 兜底）。</div>' +
    '</div>';
  overlay.innerHTML = html;
  overlay.classList.add('show');
  if (overlay.scrollTop != null) overlay.scrollTop = 0;
  state.overlayVisible = true; state.resultShown = true; state.lastRanked = false; state.resultKind = 'royale';
  try { playResultSound(0, null); } catch (e) {}
  syncStatusUI();
}

/* 调试 / 测试入口 */
window.__tank = state;
window.__tankApi = {
  refreshBots: refreshBots,
  startFight: startFight,
  applyPreset: applyPreset,
  setMapSize: setMapSize,
  setPace: setPace,
  applyTierWar: applyTierWar,
  onUserMapClick: onUserMapClick,
  tierMapInfo: function(){
    return { mapSize: state.mapSize, table: tierMapTable(), groups: tierMapGroupsRaw(), note: tierMapNoteText(), configNote: tierMapConfigNote(),
      auto: state.mapAuto, manual: state.mapManual, tierWarTier: state.tierWarTier,
      armor5Auto: armor5AutoMap(), armor5Active: mapAutoConditions(),
      mapTierNote: ($('mapTierNote') && $('mapTierNote').textContent) || '',
      mapAutoHint: ($('mapAutoHint') && !$('mapAutoHint').hidden) ? $('mapAutoHint').textContent : '',
      tierWarHint: ($('tierWarHint') && $('tierWarHint').textContent) || '',
      rankTierMap: rankTierMapLine((state.ranked && state.ranked.lobby) || {}, (state.ranked && state.ranked.rules) || {}) };
  },
  setSteel: setSteel,
  steelLabel: steelLabel,
  arenaInfo: arenaInfo,
  openPlayerDialog: openPlayerDialog,
  doPlayerLogin: doPlayerLogin,
  switchPlayer: switchPlayer,
  resetPlayer: resetPlayer,
  restorePlayer: restorePlayer,
  refreshPlayerProfile: refreshPlayerProfile,
  loadLeaderboard: loadLeaderboard,
  openWorlds: openWorlds,
  runWorlds: runWorlds,
  closeWorlds: closeWorlds,
  playWorldMatch: playWorldMatch,
  renderWorlds: renderWorlds,
  startRanked: startRanked,
  openRankDlg: openRankDlg,
  closeRankDlg: closeRankDlg,
  loadRanked: loadRanked,
  refreshRanked: refreshRanked,
  renderRankDlg: renderRankDlg,
  resetRanked: resetRanked,
  loadReplay: loadReplay,
  startBigBattle: startBigBattle,
  startRoyale: startRoyale,
  openBigDlg: openBigDlg,
  openRoyaleDlg: openRoyaleDlg,
  buildRoyaleView: buildRoyaleView,
  bigInfo: function(){
    var v = state.lastDraw, p = state.prep;
    return { mode: state.mode, kind: p && p.kind, resultKind: state.resultKind, opts: state.bigOpts,
      view: v && v.kind === 'big' ? { time: v.time, timeLimit: v.timeLimit, tanks: v.tanks.length, score: v.bigScore, respawn: v.respawn, killFeed: (v.killFeed || []).length } : null,
      hud: ($('bigHud') && !$('bigHud').hidden) ? $('bigHud').innerText.replace(/\s+/g, ' ').trim() : '',
      feed: ($('bigFeed') && !$('bigFeed').hidden) ? $('bigFeed').innerText.replace(/\s+/g, ' ').trim() : '',
      rosterOpen: bigRosterOpen, rosterRows: document.querySelectorAll('#bigRoster .br-row').length };
  },
  royaleInfo: function(){
    var v = state.lastDraw, p = state.prep;
    var t = (v && v.kind === 'royale' && v.focusIdx >= 0 && v.tanks) ? v.tanks[v.focusIdx] : null;
    return { mode: state.mode, kind: p && p.kind, resultKind: state.resultKind, opts: state.royaleOpts,
      view: v && v.kind === 'royale' ? { fps: v.fps, time: v.time, duration: v.timeLimit, alive: v.aliveCount, total: v.total, phase: v.storm && v.storm.phase, label: v.storm && v.storm.label, dmg: v.storm && v.storm.dmg, shrink_in: v.storm && v.storm.shrink_in, shrinking: v.storm && v.storm.shrinking, regions: (v.regions || []).length, crates: (v.crates || []).length, lootTypes: (v.lootTypes || []).length, ranking: (v.rankingLive || []).length, focusIdx: v.focusIdx, focus: t ? { name: t.name, inv: t.inv, region: t.regionId } : null, ended: v.ended, winner: v.winner && v.winner.name, weapon: t ? t.inv[0] : 0 } : null,
      hud: ($('royaleHud') && !$('royaleHud').hidden) ? $('royaleHud').innerText.replace(/\s+/g, ' ').trim() : '',
      feed: ($('royaleFeed') && !$('royaleFeed').hidden) ? $('royaleFeed').innerText.replace(/\s+/g, ' ').trim() : '',
      equip: ($('royaleEquip') && !$('royaleEquip').hidden) ? $('royaleEquip').innerText.replace(/\s+/g, ' ').trim() : '',
      rankRows: document.querySelectorAll('#royaleRank .rr-row').length,
      banner: ($('royaleBanner') && !$('royaleBanner').hidden) ? $('royaleBanner').innerText.replace(/\s+/g, ' ').trim() : '' };
  },
  buildReplayView: buildReplayView,
  buildLiveView: buildLiveView,
  startReplayMatch: startReplayMatch,
  startLive: startLive,
  startTraining: startTraining,
  setTeamCount: setTeamCount,
  setSlot: setSlot,
  randomLineupAndStart: randomLineupAndStart,
  applyDemoLineup: applyDemoLineup,
  drawAbilities: drawAbilities,
  drawArmorPreview: drawArmorPreview,
  drawTankBody: drawTankBody,
  armorArt: ARMOR_ART,
  armorColor: armorColor,
  skillFxColors: SKILL_FX_COLORS,
  togglePlay: togglePlay,
  restartReplay: restartReplay,
  setSpeed: setSpeed,
  onSeekInput: onSeekInput,
  hideOverlay: hideOverlay,
  stopLiveByUser: stopLiveByUser,
  runTournament: runTournament,
  renderOnce: renderOnce,
  tick: tick,
  resizeCanvas: resizeCanvas,
  lineupInfo: lineupInfo,
  previewTanksFromSlots: previewTanksFromSlots,
  updateIdlePreviewHud: updateIdlePreviewHud,
  syncStatusUI: syncStatusUI,
  getAudio: function(){ return audio; },
  audioInfo: function(){ return { enabled: audio.enabled, unlocked: audio.unlocked, hasCtx: !!audio.ctx, state: audio.ctx ? audio.ctx.state : '', pref: audio.prefKey, last: audio.last, replayCursor: audio.replayCursor }; },
  unlockAudio: unlockAudio,
  setSoundEnabled: setSoundEnabled,
  playEventSound: playEventSound,
  getInput: function(){ return input; },
  cameraInfo: function(){
    if (!camNow) return null;
    var lk = state.camLock;
    return { mode: camNow.mode, x: camNow.x, y: camNow.y, w: camNow.w, h: camNow.h, avail: camNow.avail,
      camMode: state.camMode, manual: state.cam.manual, cssW: camNow.cssW, cssH: camNow.cssH,
      zoom: camNow.zoom, tzoom: camNow.tzoom, mapW: ARENA_W, mapH: ARENA_H,
      lock: lk ? { key: lk.key, team: lk.team, slot: lk.slot, label: lk.lastLabel || '' } : null,
      followKey: (state.camFollow && state.camFollow.key) || null,
      followSince: (state.camFollow && state.camFollow.since != null) ? state.camFollow.since : null,
      spectate: state.spectate, dragging: !!(camDrag.active && camDrag.moved),
      minimap: miniMapRect ? { x: miniMapRect.x, y: miniMapRect.y, w: miniMapRect.w, h: miniMapRect.h } : null };
  },
  cameraLog: function(){ return camFollowLog.slice(); },
  bountyRuleText: bountyRuleText,
  updateBountyNote: updateBountyNote,
  updateHud: updateHud,
  updateBountyFeed: updateBountyFeed,
  hideBountyUi: hideBountyUi,
  showResult: showResult,
  bountyInfo: function(view){
    var v = view || state.lastDraw || null;
    var st = bountyState(v);
    var badges = [], locks = [], reviveTags = [], reviveLabels = [];
    if (st.on && v && v.tanks) {
      for (var i = 0; i < v.tanks.length; i++) {
        var t = v.tanks[i]; if (!t || t.alive === false) continue;
        var bi = bountyTankInfo(v, i);
        if (bi.bounty > 0) {
          badges.push({ idx: i, text: bountyBadgeText(v, i), isMax: bi.isMax, bounty: bi.bounty });
          var ll = tankLockLabel(v, i, null);
          locks.push({ idx: i, label: ll.label, bounty: ll.bounty || 0, isMax: !!ll.isMax });
        }
        var rt = tankReviveTag(v, i);
        if (rt) { reviveTags.push({ idx: i, text: rt }); var rl = tankLockLabel(v, i, null); reviveLabels.push({ idx: i, label: rl.label, tag: rt }); }
      }
    }
    var fe = $('bountyFeed'), ha = $('hudA') ? $('hudA').querySelector('.hud-war') : null, hb = $('hudB') ? $('hudB').querySelector('.hud-war') : null;
    return { on: st.on, war: st.war, teamBounty: st.teamBounty, max: st.max, revives: st.revives, reviveMax: st.reviveMax, pending: st.pending,
      rule: bountyRuleText(), configNote: (state.bountyMeta && state.bountyMeta.note) || '',
      badges: badges, locks: locks, reviveTags: reviveTags, reviveLabels: reviveLabels,
      feed: { hidden: !fe || fe.hidden, text: fe ? fe.innerText.replace(/\s+/g, ' ').trim() : '', lines: fe ? Array.prototype.map.call(fe.querySelectorAll('.bf-line'), function(x){ return { text: x.innerText.replace(/\s+/g, ' ').trim(), opacity: x.style.opacity }; }) : [] },
      hudA: ha ? { hidden: ha.hidden, text: ha.innerText.replace(/\s+/g, ' ').trim(), title: ha.title || '' } : null,
      hudB: hb ? { hidden: hb.hidden, text: hb.innerText.replace(/\s+/g, ' ').trim(), title: hb.title || '' } : null,
      feedEl: !!fe };
  },
  setCameraMode: function(mode){ return mode === 'overview' ? setCameraOverview(true) : setCameraFollow(true); },
  setCameraZoom: function(z){ return setCameraZoom(z, true); },
  lockTank: function(idx){ return lockTankByIndex(idx | 0, true); },
  unlockTank: function(){ return unlockCamera(true); },
  setSpectate: function(v){ if (v !== 'A' && v !== 'B') v = 'all'; state.spectate = v; spectateSig = ''; if (state.mode === 'replay' && !state.playing) { try { renderOnce(); } catch (e) {} } return state.spectate; },
  spectateInfo: function(){
    var v = state.lastDraw, b = v && v.battle, spec = v && v._spec;
    var out = { value: state.spectate, battle: !!b, fog: (b && Array.isArray(b.fog)) ? b.fog : null,
      full: spec ? !!spec.full : null, side: spec ? spec.side : null, ghosts: [], eyes: 0,
      hiddenTanks: 0, visibleEnemies: 0, hiddenBullets: 0, hiddenPowerups: 0, hiddenFx: 0 };
    if (!v || !spec) return out;
    out.ghosts = (spec.ghosts || []).slice();
    out.eyes = (spec.eyes || []).length;
    if (spec.full || !spec.fogOn) return out;
    var ts = v.tanks || [];
    for (var i = 0; i < ts.length; i++) {
      var t = ts[i];
      if (t && t.alive && t.team !== spec.side) { if (t.hidden || t.specHidden) out.hiddenTanks++; else out.visibleEnemies++; }
    }
    var bs = v.bullets || [];
    for (var j = 0; j < bs.length; j++) {
      var bl = bs[j];
      if (bl.team !== spec.side && !specSeesPoint(spec, bl.x, bl.y, v)) out.hiddenBullets++;
    }
    var ps = v.powerups || [];
    for (var k = 0; k < ps.length; k++) {
      if (!specSeesPoint(spec, num(ps[k].x, 0), num(ps[k].y, 0), v)) out.hiddenPowerups++;
    }
    var fx = v.fx || [];
    for (var f = 0; f < fx.length; f++) {
      var e = fx[f];
      if (e && e.x != null && !specSeesPoint(spec, e.x, e.y, v)) out.hiddenFx++;
    }
    return out;
  },
  setBigStage: setBigStage,
  toggleCamera: toggleCamera
};
boot();
})();
