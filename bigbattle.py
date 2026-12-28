# -*- coding: utf-8 -*-
"""大战场 32v32：经典规则（无技能/车型）+ 120×80 超大地图 + 阵亡 4 秒增援 + 限时比击杀。

对外：
  bigbattle.meta() → /api/config.bigbattle_meta
  bigbattle.pick_teams(bots, tiers=None, seed=0, per_side=32) → (a_ids, b_ids)（按段位蛇形均衡；池不足循环复用）
  bigbattle.run(team_a, team_b, seed, time_limit=120, ai_stride=2, record=True) → engine replay dict（含 big/result.mvp）
"""
import random
import time

import engine

TEAM_SIZE = 32
RESPAWN = 4.0
SIZE = "grand"
DEFAULT_TIME = 60.0
MIN_TIME = 20.0
MAX_TIME = 240.0
TIMES = [60.0, 90.0, 120.0]
STEEL = 30
AI_STRIDE = None              # None=按 bot 自动（见 stride_for）；也可传 int 或 {bot_id: stride}
TIER_ORDER = ["巅峰", "王者", "大师", "钻石", "铂金", "黄金", "白银", "青铜"]
# 大战场降载：慢 bot（GPT 高 role 每 tick 做多目标评估）少决策；经典/GPT 中低 role 次之
STRIDE_SLOW = {"GPT-指挥协击": 10, "GPT-救援拦截": 10, "GPT-弹球折射": 10, "GPT-侧袭猎隼": 10}
STRIDE_GPT = 7
STRIDE_CLASSIC = 6


def stride_for(bot_id):
    if bot_id in STRIDE_SLOW:
        return STRIDE_SLOW[bot_id]
    if str(bot_id).startswith("GPT-"):
        return STRIDE_GPT
    return STRIDE_CLASSIC


def stride_map(ids):
    return {str(b): stride_for(b) for b in ids}


def meta():
    cols, rows = engine.ARENA_SIZES[SIZE]
    return {
        "team_size": TEAM_SIZE,
        "max_team": TEAM_SIZE,
        "size": SIZE,
        "cols": cols,
        "rows": rows,
        "tile": engine.TILE,
        "respawn": RESPAWN,
        "default_time": DEFAULT_TIME,
        "min_time": MIN_TIME,
        "max_time": MAX_TIME,
        "times": TIMES,
        "steel": STEEL,
        "tiers": TIER_ORDER,
        "rules": "经典规则（无技能/车型）；每队 32 台；阵亡 4 秒在原出生点增援（无限）；限时结束按团队击杀数定胜负，击杀相同比存活总血量。",
        "note": "大战场 32v32：120×80 超大地图、无限增援、限时比击杀；可选算法段位池（池不足时循环复用）。",
    }


def _strength(b):
    r = b.get("rank") or ""
    return TIER_ORDER.index(r) if r in TIER_ORDER else len(TIER_ORDER)


def pool_bots(bots, tiers=None):
    tiers = [t for t in (tiers or []) if t]
    out = [b for b in bots if b.get("ok") and not b.get("train") and (not tiers or b.get("rank") in tiers)]
    if not out:
        out = [b for b in bots if b.get("ok") and not b.get("train") and b.get("rank")]
    return out


def pick_teams(bots, tiers=None, seed=0, per_side=TEAM_SIZE):
    """按段位强度蛇形分配（A,B,B,A 循环）；同侧尽量不重复（池够则各侧 32 个不同 bot），池不足循环复用。同 seed 可复现。"""
    per_side = max(1, min(TEAM_SIZE, int(per_side or TEAM_SIZE)))
    pool = pool_bots(bots, tiers)
    if not pool:
        return [], []
    rng = random.Random((int(seed or 0) * 1000003 + 77) & 0x7FFFFFFF)
    order = sorted(pool, key=lambda b: (_strength(b), rng.random()))
    n = len(order)
    ids = [b["id"] for b in order]
    pat = (0, 1, 1, 0)
    a, b = [], []
    # 1) 按蛇形把 49 个不同 bot 分到两侧（A,B,B,A…）
    for k, bid in enumerate(ids):
        (a if pat[k % 4] == 0 else b).append(bid)
    # 2) 补到 32：先从全池补「本侧还没有的」（同侧绝不重复；池够时即各 32 不同）
    for arr in (a, b):
        for bid in ids:
            if len(arr) >= per_side:
                break
            if bid not in arr:
                arr.append(bid)
    # 3) 池 < per_side：只能循环复用（允许重复）
    k = 0
    while len(a) < per_side:
        a.append(ids[k % n])
        k += 1
    k = 2
    while len(b) < per_side:
        b.append(ids[k % n])
        k += 1
    rng.shuffle(a)
    rng.shuffle(b)
    return a[:per_side], b[:per_side]


def build_runners(ids, bots_dir="bots"):
    out = []
    for n in ids:
        meta_ = engine.get_bot(bots_dir, n)
        if meta_ is None or not meta_.get("ok"):
            raise ValueError("未知算法: %s" % n)
        out.append(engine.BotRunner(meta_))
    return out


def run(team_a, team_b, seed=0, time_limit=DEFAULT_TIME, ai_stride=AI_STRIDE, record=True, steel=STEEL):
    tl = max(MIN_TIME, min(MAX_TIME, float(time_limit or DEFAULT_TIME)))
    if ai_stride is None:
        ids = [getattr(r, "meta", {}).get("id", "") for r in list(team_a) + list(team_b)]
        ai_stride = stride_map(ids)
    return engine.run_match(
        team_a, team_b, seed=int(seed), record=record, time_limit=tl,
        powerups=True, size=SIZE, tactical=False, steel=steel, armor=None,
        respawn=RESPAWN, ai_stride=ai_stride,
    )


def run_ids(a_ids, b_ids, seed=0, time_limit=DEFAULT_TIME, bots_dir="bots", ai_stride=AI_STRIDE, record=True):
    t0 = time.time()
    out = run(build_runners(a_ids, bots_dir), build_runners(b_ids, bots_dir), seed=seed,
              time_limit=time_limit, ai_stride=ai_stride, record=record)
    out["wall_seconds"] = round(time.time() - t0, 2)
    out["ok"] = True
    out["big"] = dict(out.get("big") or {}, mode="bigbattle", team_size=len(a_ids))
    return out
