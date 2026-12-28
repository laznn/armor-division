# -*- coding: utf-8 -*-
"""static_bridge.py —— 在 Pyodide Web Worker（/game）内运行的全量后端桥接。

设计目标：**不修改** engine / armor / ranked / players / ai_ladder / server，
在浏览器里复用这些模块与 server.Handler 的路由/校验/结算逻辑：

  * handle(method, path, body_json)       普通接口（config/bots/armor/match/player/ranked/leaderboard/
                                          bigbattle/royale/tournament/worlds ...）
  * prepare(kind, body_json)              实时/训练/排位开局：校验 + 构建 runners/lobby，返回 spec 与前端响应
  * run_live(spec_json, sid)              阻塞运行 engine.run_match(pace=True, on_tick=...)，流式推快照、读 SAB 输入
  * init(restore_json) / armor_payload()  持久化恢复 / 提前返回车型表
  * persist_files()                       players.json / ai_ranks.json / ranks.json 快照

约束：Pyodide 无 pthread，因此**不启动** threading/LiveSession 线程；实时对局在 worker 内以
pace=True 阻塞运行，输入经 SAB（JS 读函数）进入，快照经 postMessage 流式推送。
与 server.LiveSession._run 的结算保持一致：不实例化 LiveSession，仅借用其 _record_player /
_record_ranked（纯函数式结算方法，不涉及线程），避免复制逻辑导致与 server 漂移。
"""
import hashlib
import json
import os
import sys
import time
import traceback
import urllib.parse
import uuid

GAME_DIR = "/game"
BOTS_DIR = os.path.join(GAME_DIR, "bots")
PERSIST_FILES = ("players.json", "ai_ranks.json", "ranks.json")

# 循环赛静态版：浏览器内不可能跑 61 台全量两两 3 场（约 5490 局，Pyodide 需数十分钟）。
# 折中：按段位邀请 12 台种子 AI（每档按 ai_ranks LP 取种子）做单循环，每对最多 2 场、
# 单局最长 12s（约 66~132 局，实测 10~25s）；积分/排名/血量差仍复用 engine 原生实现。
TOURNAMENT_SEED_SLOTS = (
    ("巅峰", 2), ("王者", 2), ("大师", 2), ("钻石", 2),
    ("铂金", 1), ("黄金", 1), ("白银", 1), ("青铜", 1),
)
TOURNAMENT_MAX_MPP = 2
TOURNAMENT_TIME_CAP = 12.0
TOURNAMENT_STATIC_NOTE = (
    "静态浏览器版为算力折中：从 8 个段位按 LP 邀请 12 台种子 AI（巅峰2/王者2/大师2/钻石2/"
    "铂金1/黄金1/白银1/青铜1）打单循环；每对最多 2 场、单局最长 12 秒。"
    "积分/排名/血量差规则与本地全量循环赛一致；本地 Python 服务端仍跑全量 61 台两两循环。"
)

# 延迟加载的模块（service 名字，稍后由 _load 填充）
server = None
engine = None
players = None
ranked = None
ai_ladder = None
bigbattle = None
royale = None
armor = None
_HANDLER_CLS = None
_LOADED = False

_pending = {}          # token -> {"team_a": [...], "team_b": [...], ...}
_inited = False
_last_hash = {}
_js = {}
_STATS = {"handle": {}, "live": [], "prepare": []}


# ---------------------------------------------------------------------------
# 轻量工具
# ---------------------------------------------------------------------------
def _load():
    """导入后端模块（Pyodide 首次较慢；worker 会在返回车型表后再调用 warm()）。"""
    global server, engine, players, ranked, ai_ladder, bigbattle, royale, armor, _HANDLER_CLS, _LOADED
    if _LOADED:
        return
    if GAME_DIR not in sys.path:
        sys.path.insert(0, GAME_DIR)
    try:
        os.chdir(GAME_DIR)
    except Exception:
        pass
    import server as _server
    import engine as _engine
    import players as _players
    import ranked as _ranked
    import ai_ladder as _ai_ladder
    import bigbattle as _bigbattle
    import royale as _royale
    import armor as _armor

    server, engine, players, ranked = _server, _engine, _players, _ranked
    ai_ladder, bigbattle, royale, armor = _ai_ladder, _bigbattle, _royale, _armor
    server.BOTS = BOTS_DIR

    class _Handler(server.Handler):
        """伪 Handler：不调用 BaseHTTPRequestHandler.__init__，不碰 socket；
        覆盖 _send/_err/_read_json 后直接复用 server.py 的全部路由与校验。"""

        def __init__(self, method, path, body):
            self.command = method
            self.path = path
            self.headers = {}
            self._body = body if isinstance(body, dict) else {}
            self._resp = (500, '{"ok":false,"error":"empty"}', "application/json; charset=utf-8")
            self.close_connection = False
            self.client_address = ("127.0.0.1", 0)

        def log_message(self, fmt, *args):
            pass

        def _read_json(self):
            return self._body

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
            elif isinstance(body, bytes):
                text = body.decode("utf-8", "replace")
            else:
                text = str(body)
            self._resp = (int(code), text, str(ctype or "application/json; charset=utf-8"))

        def send_response(self, *a, **kw):
            pass

        def send_header(self, *a, **kw):
            pass

        def end_headers(self):
            pass

    _HANDLER_CLS = _Handler
    _LOADED = True


def warm():
    """预热：导入全部后端模块（对应 server.py 的 import 集合）。"""
    _load()
    return "ok"


def version():
    return "static-bridge/1.0"


# ---------------------------------------------------------------------------
# 持久化：/game/{players.json, ai_ranks.json, ranks.json} <-> 主线程 localStorage
# ---------------------------------------------------------------------------
def _read_text(name):
    try:
        with open(os.path.join(GAME_DIR, name), encoding="utf-8") as f:
            return f.read()
    except Exception:
        return None


def _write_text(name, text):
    path = os.path.join(GAME_DIR, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _file_hash(name):
    txt = _read_text(name)
    if txt is None:
        return ""
    return hashlib.sha1(txt.encode("utf-8")).hexdigest()


def _refresh_hashes():
    for fn in PERSIST_FILES:
        _last_hash[fn] = _file_hash(fn)


def _ensure_inited():
    global _inited
    if not _inited:
        _refresh_hashes()
        _inited = True


def init(restore_json="{}"):
    """恢复主线程 localStorage 里的持久化文件（先于任何后端读取执行）。"""
    global _inited
    try:
        restore = json.loads(restore_json or "{}")
    except Exception:
        restore = {}
    if not isinstance(restore, dict):
        restore = {}
    for fn in PERSIST_FILES:
        txt = restore.get(fn)
        if not isinstance(txt, str) or not txt.strip():
            continue
        try:
            json.loads(txt)          # 只接受合法 JSON，避免坏缓存拖垮后端
        except Exception:
            continue
        try:
            _write_text(fn, txt)
        except Exception:
            traceback.print_exc()
    _refresh_hashes()
    _inited = True
    return "ok"


def persist_files(force=False):
    """返回自上次以来发生变化的持久化文件内容；仅变化时包含，避免反复写 localStorage。"""
    _ensure_inited()
    out = {}
    for fn in PERSIST_FILES:
        h = _file_hash(fn)
        if force or _last_hash.get(fn) != h:
            txt = _read_text(fn)
            if txt is not None:
                out[fn] = txt
            _last_hash[fn] = h
    return out


def _resp_json(status, obj, persist=None, ctype="application/json; charset=utf-8"):
    """统一封装：{status, json:<body 文本>, ctype, persist}。"""
    if isinstance(obj, (dict, list)):
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    elif isinstance(obj, bytes):
        text = obj.decode("utf-8", "replace")
    else:
        text = str(obj)
    if persist is None:
        persist = persist_files()
    return json.dumps({"status": int(status), "json": text, "ctype": ctype,
                       "persist": persist or {}}, ensure_ascii=False)


def _err_resp(status, msg):
    return _resp_json(status, {"ok": False, "error": msg})


# ---------------------------------------------------------------------------
# 车型表提前返回（worker 在导入全部后端前先发一次，避免 /api/armor 4s 超时）
# ---------------------------------------------------------------------------
def armor_payload():
    """只导入 armor（不含 engine/server）并返回 {types, skills} JSON 文本。"""
    if GAME_DIR not in sys.path:
        sys.path.insert(0, GAME_DIR)
    import armor as _armor
    return json.dumps({"types": _armor.CHASSIS, "skills": _armor.SKILLS},
                      ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------------------
# 普通接口：复用 server.Handler
# ---------------------------------------------------------------------------
_LIVE_ONLY = {
    "/api/live/start", "/api/live/input", "/api/live/stop", "/api/live/state",
    "/api/training/start", "/api/training/action", "/api/ranked/start",
}


def _record_stat(kind, key, ms):
    try:
        d = _STATS[kind]
        d[key] = d.get(key, 0.0) + round(ms, 3)
    except Exception:
        pass


def stats_json():
    return json.dumps(_STATS, ensure_ascii=False)


def handle(method, path, body_json="{}"):
    """普通接口入口。返回 {status, json, ctype, persist} 的 JSON 文本。"""
    _load()
    t0 = time.time()
    method = str(method or "GET").upper()
    path = str(path or "/")
    try:
        body = json.loads(body_json or "{}")
        if not isinstance(body, dict):
            body = {}
    except Exception:
        body = {}
    parsed = urllib.parse.urlparse(path)
    route = parsed.path
    try:
        if route == "/api/tournament" and method == "POST":
            out = _static_tournament(body)
            _record_stat("handle", "POST " + route, (time.time() - t0) * 1000.0)
            return out
        if method == "GET":
            h = _HANDLER_CLS("GET", path, {})
            h.do_GET()
        else:
            if route in _LIVE_ONLY:
                return _err_resp(400, "实时/训练/排位接口由 static_shim 经 prepare/run_live 处理（%s）" % route)
            b = dict(body)
            if route == "/api/match":
                b["stream"] = False          # 静态版忽略 NDJSON，返回完整回放 JSON（app.js 已兼容）
            elif route == "/api/worlds":
                b["workers"] = 1             # 无多进程：串行跑 31 场
            h = _HANDLER_CLS("POST", path, b)
            h.do_POST()
        status, text, ctype = h._resp
        out = _resp_json(status, text, ctype=ctype)
        _record_stat("handle", method + " " + route, (time.time() - t0) * 1000.0)
        return out
    except Exception as exc:
        traceback.print_exc()
        return _err_resp(500, "引擎错误: %s" % exc)


# ---------------------------------------------------------------------------
# 循环赛（静态精简版）：结构/字段/积分算法复用 engine 原生实现
# ---------------------------------------------------------------------------
def _static_tournament_seeds(metas, seed):
    """按段位种子槽选 12 台：各档按 ai_ranks.json 的 LP 取前 N（同 LP 按 id），保证可复现。"""
    tier_order = {t: i for i, t in enumerate(bigbattle.TIER_ORDER)}
    rank_map = engine.rank_config().get("bots", {})
    try:
        with open(os.path.join(GAME_DIR, "ai_ranks.json"), encoding="utf-8") as f:
            ai_ranks = json.load(f)
        if not isinstance(ai_ranks, dict):
            ai_ranks = {}
    except Exception:
        ai_ranks = {}
    pools = {}
    for m in metas:
        tier = rank_map.get(m["id"], "")
        pools.setdefault(tier, []).append(m)

    def lp_of(m):
        try:
            return float((ai_ranks.get(m["id"]) or {}).get("lp", 0) or 0)
        except Exception:
            return 0.0

    picked = []
    seen = set()
    for tier, cnt in TOURNAMENT_SEED_SLOTS:
        pool = sorted(pools.get(tier, []), key=lambda m: (-lp_of(m), m["id"]))
        # 按 seed 在「LP 前 2N 名」内做确定性轮换，换种子会换部分种子选手，但同种子可复现
        cand = pool[:max(cnt, cnt * 2)]
        if cand and len(cand) > cnt:
            import random as _random
            rng = _random.Random((int(seed or 0) * 131 + tier_order.get(tier, 0) * 17) & 0x7FFFFFFF)
            rng.shuffle(cand)
            cand = cand[:cnt]
        for m in cand:
            if m["id"] not in seen:
                seen.add(m["id"])
                picked.append(m)
    if len(picked) < 2:
        # 兜底：按段位强度取前 12
        rest = sorted(metas, key=lambda m: (tier_order.get(rank_map.get(m["id"], ""), 9), -lp_of(m), m["id"]))
        picked = rest[:12]
    seen = set(m["id"] for m in picked)
    for tier, _cnt in TOURNAMENT_SEED_SLOTS:
        for m in sorted(pools.get(tier, []), key=lambda m: (-lp_of(m), m["id"])):
            if len(picked) >= 12:
                break
            if m["id"] not in seen:
                seen.add(m["id"])
                picked.append(m)
    return picked[:12], rank_map, ai_ranks


def _static_tournament(body):
    try:
        mpp = int(body.get("matches_per_pair", 3))
    except Exception:
        mpp = 3
    mpp = max(1, min(TOURNAMENT_MAX_MPP, mpp))
    try:
        tl = float(body.get("time_limit", 45.0))
    except Exception:
        tl = 45.0
    tl = max(10.0, min(TOURNAMENT_TIME_CAP, tl))
    seed = body.get("seed")
    if seed is None:
        seed = int(time.time() * 1000) % 1000000
    try:
        seed = int(seed)
    except Exception:
        seed = 0
    t_start = time.time()
    metas = engine._tournament_metas(BOTS_DIR)
    n_all = len(metas)
    if n_all < 2:
        return _err_resp(400, "可用算法太少，无法开循环赛")
    seeds, rank_map, ai_ranks = _static_tournament_seeds(metas, seed)
    table = engine._tournament_table(seeds)
    m = len(seeds)
    matchups = []
    pairs = []
    for i in range(m):
        for j in range(i + 1, m):
            for g in range(mpp):
                ma, mb = (seeds[i], seeds[j]) if g % 2 == 0 else (seeds[j], seeds[i])
                matchups.append(([ma["id"]], [mb["id"]], seed + i * 100 + j * 10 + g))
                pairs.append((ma, mb))
    results = engine.run_match_batch(BOTS_DIR, matchups, time_limit=tl, size="medium",
                                     workers=1, steel=50)
    standings, matches = engine._tournament_apply(table, pairs, results)
    res = {
        "standings": standings,
        "matches": matches,
        "elapsed": round(time.time() - t_start, 2),
        "matches_per_pair": mpp,
        "seed": seed,
        "ok": True,
        "static_degraded": True,
        "static_note": TOURNAMENT_STATIC_NOTE,
        "static_format": "invitational-12-single-rr",
        "static_seed_bots": [
            {"id": m_["id"], "name": m_.get("name", m_["id"]),
             "tier": rank_map.get(m_["id"], ""),
             "lp": int(round(float((ai_ranks.get(m_["id"]) or {}).get("lp", 0) or 0)))}
            for m_ in seeds
        ],
        "matches_total": len(matchups),
        "bots_total": m,
        "bots_available": n_all,
        "time_cap": TOURNAMENT_TIME_CAP,
        "max_matches_per_pair": TOURNAMENT_MAX_MPP,
    }
    return _resp_json(200, res)


# ---------------------------------------------------------------------------
# 实时 / 训练 / 排位：prepare
# ---------------------------------------------------------------------------
def _norm_ids(v):
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        return [str(x) for x in v]
    return []


def _store_pending(spec, state):
    if len(_pending) > 24:
        for k in list(_pending.keys())[:12]:
            _pending.pop(k, None)
    tok = uuid.uuid4().hex
    spec["token"] = tok
    _pending[tok] = state
    return tok


def _prepare_live(body):
    a_ids = _norm_ids(body.get("a")) or ["player"]
    b_ids = _norm_ids(body.get("b")) or ["全能_均衡"]
    if len(a_ids) > engine.MAX_TEAM or len(b_ids) > engine.MAX_TEAM:
        return {"ok": False, "status": 400, "error": "每边最多 %d 台坦克" % engine.MAX_TEAM}
    if a_ids.count("player") + b_ids.count("player") > 1:
        return {"ok": False, "status": 400, "error": "只能有一台玩家坦克"}
    player_name = players.sanitize_name(body.get("player_name", ""))
    try:
        ra = server._build_runners(a_ids, BOTS_DIR, player_name)
        rb = server._build_runners(b_ids, BOTS_DIR, player_name)
    except ValueError as exc:
        return {"ok": False, "status": 400, "error": str(exc)}
    seed = body.get("seed")
    if seed is None:
        seed = int(time.time() * 1000) % 1000000
    try:
        seed = int(seed)
    except Exception:
        seed = 0
    try:
        tl = float(body.get("time_limit", engine.MATCH_TIME))
    except Exception:
        tl = engine.MATCH_TIME
    tl = max(10.0, min(180.0, tl))
    powerups = bool(body.get("powerups", True))
    tactical = body.get("tactical") is True
    size = body.get("size") or "medium"
    if size not in engine.ARENA_SIZES:
        size = "medium"
    try:
        steel = max(0, min(100, int(body.get("steel", 50))))
    except Exception:
        steel = 50
    armor_cfg = body.get("armor")
    if not isinstance(armor_cfg, dict):
        armor_cfg = None
    spec = {
        "kind": "live", "a_ids": a_ids, "b_ids": b_ids, "player_name": player_name,
        "seed": seed, "time_limit": tl, "powerups": powerups, "size": size,
        "tactical": tactical, "steel": steel, "armor": armor_cfg,
        "training": None, "ranked_info": None,
        "has_player": ("player" in a_ids or "player" in b_ids),
    }
    _store_pending(spec, {"team_a": ra, "team_b": rb})
    return {"ok": True, "status": 200, "response": {
        "ok": True, "seed": seed, "player_name": player_name,
    }, "spec": spec}


def _prepare_ranked(body):
    name = players.sanitize_name(body.get("name", ""))
    if not name:
        return {"ok": False, "status": 400, "error": "排位需要先输入玩家名"}
    try:
        st = ranked.ensure_state(name)
    except ValueError as exc:
        return {"ok": False, "status": 400, "error": str(exc)}
    bots = engine.list_bots(BOTS_DIR)
    seed = body.get("seed")
    try:
        seed = int(seed) if seed is not None else None
    except Exception:
        seed = None
    lobby = ranked.build_lobby(bots, st, name, seed=seed)
    a_ids = [s["bot"] for s in lobby["a"]]
    b_ids = [s["bot"] for s in lobby["b"]]
    if not a_ids or a_ids[0] != "player":
        return {"ok": False, "status": 500, "error": "排位阵容生成异常"}
    try:
        ra = server._build_runners(a_ids, BOTS_DIR, name)
        rb = server._build_runners(b_ids, BOTS_DIR, name)
    except ValueError as exc:
        return {"ok": False, "status": 400, "error": str(exc)}
    try:
        tl = float(body.get("time_limit", ranked.RANKED_TIME_LIMIT))
    except Exception:
        tl = ranked.RANKED_TIME_LIMIT
    tl = max(10.0, min(180.0, tl))
    mseed = body.get("match_seed")
    if mseed is None:
        mseed = int(time.time() * 1000) % 1000000
    try:
        mseed = int(mseed)
    except Exception:
        mseed = 0
    armor_cfg = (dict(mode="歼灭", picks=[body.get("chassis")], fog=True, hills=True)
                 if "chassis" in body else None)
    spec = {
        "kind": "ranked", "a_ids": a_ids, "b_ids": b_ids, "player_name": name,
        "seed": mseed, "time_limit": tl, "powerups": True, "size": lobby["size"],
        "tactical": ranked.RANKED_TACTICAL, "steel": ranked.RANKED_STEEL,
        "armor": armor_cfg, "training": None,
        "ranked_info": {"name": name, "lobby": lobby},
        "has_player": True,
    }
    _store_pending(spec, {"team_a": ra, "team_b": rb})
    return {"ok": True, "status": 200, "response": {
        "ok": True, "seed": mseed, "name": name, "lobby": lobby,
        "ranked": ranked.public_state(st),
    }, "spec": spec}


def _prepare_training(body):
    try:
        chassis = str(body.get("chassis") or "游骑")
        if chassis not in armor.CHASSIS:
            chassis = "游骑"
        n = int(body.get("dummies", 3))
        n = max(1, min(5, n))
        hp = float(body.get("hp", 3000))
        hp = max(100.0, min(99999.0, hp))
        powerups = bool(body.get("powerups", False))
    except Exception:
        return {"ok": False, "status": 400, "error": "训练参数不合法"}
    seed = body.get("seed")
    if seed is None:
        seed = int(time.time() * 1000) % 1000000
    try:
        seed = int(seed)
    except Exception:
        seed = 0
    try:
        tl = float(body.get("time_limit", 3600.0))
    except Exception:
        tl = 3600.0
    tl = max(10.0, min(7200.0, tl))
    pr = engine.PlayerRunner()
    dummies = [engine.DummyRunner(slot=i) for i in range(n)]
    meta = []
    for i, r in enumerate([pr] + dummies):
        m = r.meta
        meta.append({
            "idx": i, "team": 0 if i == 0 else 1,
            "slot": 0 if i == 0 else m.get("slot", i - 1),
            "name": "玩家" if i == 0 else m.get("name", "木桩"),
            "tag": m.get("tag", ""), "color": m.get("color", "#c9a37a"),
            "is_player": i == 0, "id": m.get("id", ""),
            "dummy": bool(m.get("dummy")),
            "kit": chassis if i == 0 else "铁卫",
        })
    armor_cfg = dict(mode="歼灭", picks=[chassis] + ["铁卫"] * n, fog=False, hills=False)
    train_cfg = {"chassis": chassis, "dummies": n, "hp": int(hp), "respawn": 1.2,
                 "powerups": powerups, "moving": bool(body.get("moving", False))}
    spec = {
        "kind": "training", "a_ids": ["player"], "b_ids": ["dummy"] * n, "player_name": "",
        "seed": seed, "time_limit": tl, "powerups": powerups, "size": "medium",
        "tactical": True, "steel": 0, "armor": armor_cfg,
        "training": train_cfg, "ranked_info": None, "has_player": True,
    }
    _store_pending(spec, {"team_a": [pr], "team_b": dummies})
    return {"ok": True, "status": 200, "response": {
        "ok": True, "seed": seed, "time_limit": tl, "training": train_cfg, "meta": meta,
    }, "spec": spec}


def prepare(kind, body_json="{}"):
    """实时对局准备。返回 {ok, status, error?, response?, spec?, persist} 的 JSON 文本。"""
    _load()
    t0 = time.time()
    try:
        body = json.loads(body_json or "{}")
        if not isinstance(body, dict):
            body = {}
    except Exception:
        body = {}
    try:
        kind = str(kind or "live")
        if kind == "live":
            out = _prepare_live(body)
        elif kind == "ranked":
            out = _prepare_ranked(body)
        elif kind == "training":
            out = _prepare_training(body)
        else:
            out = {"ok": False, "status": 404, "error": "未知实时类型: %s" % kind}
    except Exception as exc:
        traceback.print_exc()
        out = {"ok": False, "status": 500, "error": "准备对局失败: %s" % exc}
    out["persist"] = persist_files()
    _record_stat("prepare", kind, (time.time() - t0) * 1000.0)
    return json.dumps(out, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 实时运行：run_live(spec, sid)
# ---------------------------------------------------------------------------
class _StopFlag(object):
    """替代 threading.Event：engine.run_match 只要求 .is_set()。"""

    def __init__(self):
        self._v = False

    def set(self):
        self._v = True

    def is_set(self):
        return self._v


def _js_funcs():
    if _js:
        return _js
    try:
        from js import readLiveInput, readLiveAction, readLiveStop, postLiveTick
        _js.update(input=readLiveInput, action=readLiveAction, stop=readLiveStop,
                   post_tick=postLiveTick)
    except Exception:
        # 非 Pyodide 环境（本地单测）：没有 SAB 回调时按“无输入”处理
        _js.update(input=None, action=None, stop=None, post_tick=None)
    return _js


def _rebuild(spec):
    """pending 丢失时按可序列化 spec 重建 runner。"""
    kind = spec.get("kind") or "live"
    if kind == "training":
        tr = spec.get("training") or {}
        n = max(1, min(5, int(tr.get("dummies", 3) or 3)))
        return {"team_a": [engine.PlayerRunner()],
                "team_b": [engine.DummyRunner(slot=i) for i in range(n)]}
    a_ids = spec.get("a_ids") or ["player"]
    b_ids = spec.get("b_ids") or ["全能_均衡"]
    name = spec.get("player_name", "")
    return {"team_a": server._build_runners(a_ids, BOTS_DIR, name),
            "team_b": server._build_runners(b_ids, BOTS_DIR, name)}


def _emit_tick(state, snap):
    """把 on_tick 快照流式发给主线程；网格/地形/高度在 rev 未变时省略（主线程用缓存补全）。"""
    recs = []
    evs = snap.get("ev")
    if evs:
        at = round((snap.get("tick") or 0) / 60.0, 3)
        for e in evs:
            state["seq"] += 1
            rec = dict(e)
            rec["seq"] = state["seq"]
            rec["at"] = at
            recs.append(rec)
            state["ev"].append(rec)
        if len(state["ev"]) > 320:
            del state["ev"][:-320]
    rev = snap.get("rev")
    out = snap
    if state["last_rev"] == rev:
        out = dict(snap)
        for k in ("g", "terrain", "heights", "ev"):
            out.pop(k, None)
        out["grid_unchanged"] = True
    else:
        out = dict(snap)
        out.pop("ev", None)
        state["last_rev"] = rev
    payload = {"snap": out, "events": recs, "ev_seq": state["seq"]}
    js = _js_funcs()
    post = js.get("post_tick")
    if post is not None:
        post(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def _apply_input(player, training, stop_flag):
    """每 tick 从 SAB 读取输入/技能/训练动作/停止标记。"""
    js = _js_funcs()
    fn_in = js.get("input")
    if fn_in is not None:
        raw = fn_in()
        if raw and player is not None:
            try:
                inp = json.loads(raw)
                player.input["mx"] = float(inp.get("mx", 0.0))
                player.input["my"] = float(inp.get("my", 0.0))
                aim = inp.get("aim")
                player.input["aim"] = None if aim is None else float(aim)
                player.input["fire"] = bool(inp.get("fire", False))
                for sk in (inp.get("skills") or []):
                    if sk in (0, 1, 2):
                        player.push_skill(int(sk))
            except Exception:
                pass
    fn_act = js.get("action")
    if training is not None and fn_act is not None and player is not None:
        raw_a = fn_act()
        if raw_a:
            try:
                acts = json.loads(raw_a)
            except Exception:
                acts = []
            for a in (acts or []):
                if a in ("full_energy", "toggle_moving", "heal_dummies"):
                    player.push_train_cmd(a)
    fn_stop = js.get("stop")
    if fn_stop is not None:
        try:
            if fn_stop():
                stop_flag.set()
        except Exception:
            pass


class _FakeSession(object):
    """仅承载 server.LiveSession 结算方法所需字段，不创建线程、不启动 LiveSession。"""
    pass


def _build_result(res, training, ranked_info, player_name):
    """与 server.LiveSession._run 的结果结构一致；玩家/排位结算复用 server 的原方法。"""
    r = res["result"]
    result = {
        "winner": r["winner"], "score": r.get("score"),
        "reason": r["reason"], "hp": r["hp"], "time": r["time"],
        "stats": res["stats"], "tanks": res["tanks"],
        "training": res.get("training"),
        "size": res.get("size"), "cols": res.get("cols"), "rows": res.get("rows"),
        "bounty_on": r.get("bounty_on"), "war_score": r.get("war_score"),
        "bounty": r.get("bounty"), "timeout_rule": r.get("timeout_rule"),
        "kills": r.get("kills"), "revives": r.get("revives"),
        "revive_max": r.get("revive_max"), "revive_bonus": r.get("revive_bonus"),
        "revive_caps": r.get("revive_caps"), "box_claims": r.get("box_claims"),
        "blood_on": r.get("blood_on"), "neutral_on": r.get("neutral_on"),
        "outplay": r.get("outplay"), "arch": r.get("arch"),
    }
    fs = _FakeSession()
    fs.player_name = "" if training else players.sanitize_name(player_name or "")
    fs.ranked_info = ranked_info if (ranked_info and not training) else None
    fs.training = training
    fs.result = result
    if fs.player_name:
        server.LiveSession._record_player(fs, res)
    if fs.ranked_info and not training:
        server.LiveSession._record_ranked(fs, res)
    return result


def run_live(spec_json="{}", sid=""):
    """阻塞运行实时/训练/排位对局；每 tick 经 postLiveTick 推快照，结束时返回结果 JSON。"""
    _load()
    t0 = time.time()
    s_id = str(sid or "")
    try:
        spec = json.loads(spec_json or "{}")
        if not isinstance(spec, dict):
            spec = {}
    except Exception:
        spec = {}
    tok = spec.get("token") or ""
    state = _pending.pop(tok, None) if tok else None
    if state is None:
        try:
            state = _rebuild(spec)
        except Exception as exc:
            traceback.print_exc()
            return json.dumps({"result": None, "error": "构建对局失败: %s" % exc,
                               "persist": persist_files()}, ensure_ascii=False)
    team_a = state["team_a"]
    team_b = state["team_b"]
    kind = spec.get("kind") or "live"
    training = spec.get("training") if kind == "training" else None
    if not isinstance(training, dict):
        training = None
    ranked_info = spec.get("ranked_info") if kind == "ranked" else None
    player_name = spec.get("player_name", "") or ""
    player = None
    for r in list(team_a) + list(team_b):
        if isinstance(r, engine.PlayerRunner):
            player = r
            break

    stop_flag = _StopFlag()
    run_state = {"seq": 0, "ev": [], "last_rev": -1}

    def on_tick(snap):
        try:
            _emit_tick(run_state, snap)
            _apply_input(player, training, stop_flag)
        except Exception:
            traceback.print_exc()

    res = None
    error = ""
    try:
        res = engine.run_match(
            team_a, team_b,
            seed=int(spec.get("seed", 0) or 0),
            record=False,
            time_limit=float(spec.get("time_limit", engine.MATCH_TIME) or engine.MATCH_TIME),
            powerups=bool(spec.get("powerups", True)),
            on_tick=on_tick,
            pace=True,
            stop_event=stop_flag,
            size=spec.get("size") or "medium",
            tactical=bool(spec.get("tactical")),
            steel=spec.get("steel", 50),
            armor=spec.get("armor"),
            training=training,
        )
    except Exception as exc:
        traceback.print_exc()
        error = str(exc)
    result = None
    if res is not None:
        try:
            result = _build_result(res, training, ranked_info, player_name)
        except Exception as exc:
            traceback.print_exc()
            error = error or ("结算失败: %s" % exc)
    elapsed = round(time.time() - t0, 2)
    _STATS["live"].append({"sid": s_id, "kind": kind, "elapsed": elapsed,
                           "error": error, "ticks": (res or {}).get("result", {}).get("ticks")})
    if len(_STATS["live"]) > 40:
        del _STATS["live"][:-40]
    return json.dumps({"result": result, "error": error, "persist": persist_files()},
                      ensure_ascii=False)
