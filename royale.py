# -*- coding: utf-8 -*-
"""吃鸡模式（FFA Battle Royale，v14）。

特性：
  * 超大地图：mega 160×100（默认，5120×3200）/ grand 120×80；4×3 = 12 个命名区域（军事基地/旧城区/工业区/农场/医院/港口/森林/矿场/科研所/加油站/废墟/码头），
    程序化建筑/掩体/草丛/水域 + 道路网（保证连通）。
  * 开局空手：基础坦克 100 血、基础炮（无甲/无盾/无改装）；靠捡地图上的补给箱变强：
      武器 Lv1~3（步枪改装/重炮/猎狙）、护甲 Lv1~3（轻型/复合/反应装甲）、能量护盾、强化引擎 Lv1~3、
      急救包（残血自动用）、瞄准镜 Lv1~3、弹射器 Lv1~3、兴奋剂；空投补给（2~3 次，高级物资）。
  * 毒圈（风暴）：5 阶段等待→收缩，圈外按阶段掉血 4/8/14/22/35 每秒；缩到极小的决赛圈；最后存活者吃鸡。
  * 32 人（可 16/24/32/40/48）FFA；可自选算法段位池；跨段位同场。
  * 复用现有 bot：`royale_ai.RoyaleDriver` 包装（躲毒/捡箱/战斗/残血风筝/兜底），保留各 bot 瞄准/开火特色。
  * 观战回放：60Hz 模拟、30fps 录制；frames=[tanks, bullets, crates, storm, extra]；events（秒）；result 完整排名。

入口：
  royale.meta() → /api/config.royale_meta
  royale.pick_players(bots, tiers=None, count=32, seed=0) → [bot meta...]
  royale.run_ids(ids, bots_dir, seed, size="mega", time_limit=120, fps=30) → 回放 dict
  royale.run(metas, seed, ...) → 回放 dict
"""
import math
import os
import random
import time

import engine
import royale_ai

HERE = os.path.dirname(os.path.abspath(__file__))

TILE = engine.TILE
DT = engine.DT
BASE_HP = 100.0
BASE_DAMAGE = 10.0
BASE_FIRE_CD = 0.50
BASE_SPEED = 150.0
BASE_BULLET_SPEED = 480.0
BASE_BULLET_TTL = 2.2
BASE_BOUNCE = 0
PICK_R = 30.0
VISION = 700.0
ARMOR_RED = {0: 0.0, 1: 0.12, 2: 0.22, 3: 0.32}
WPN_DMG = {0: 1.0, 1: 1.20, 2: 1.45, 3: 1.75}
WPN_FIRE = {0: 1.0, 1: 0.92, 2: 1.02, 3: 1.16}
WPN_SPEED = {0: 1.0, 1: 1.0, 2: 0.96, 3: 1.25}
ENGINE_SPEED = {0: 1.0, 1: 1.08, 2: 1.16, 3: 1.24}
SCOPE_SPEED = {0: 1.0, 1: 1.07, 2: 1.14, 3: 1.22}
STIM_TIME = 8.0
STIM_SPEED = 1.22
STIM_FIRE = 1.15
MEDKIT_HEAL = 40.0
MEDKIT_TRIGGER = 0.45
MAX_MEDKITS = 3
SHIELD_MAX = 60.0
SHIELD_PICK = 30.0
AIRDROP_TIMES = (26.0, 56.0, 86.0)

ROYALE_SIZES = {
    "mega": (160, 100),
    "grand": (120, 80),
}
ROYALE_SIZE_LABEL = {"mega": "巨型 160×100", "grand": "大 120×80"}
COUNTS = [16, 24, 32, 40, 48]
DEFAULT_COUNT = 32
DEFAULT_SIZE = "mega"
DEFAULT_TIME = 120.0
MIN_TIME = 60.0
MAX_TIME = 180.0
FPS = 30
DECIDE_STRIDE = 2          # 每 2 tick 调一次 driver（30Hz 决策；内层再自适应降频）

# 12 个区域（4 列 × 3 行）：名称、类型、等级（1~3，越高物资越好）
REGION_DEFS = [
    ("军事基地", "military", 3, "#ff6b6b"),
    ("旧城区", "city", 2, "#ffd166"),
    ("工业区", "industrial", 2, "#f4a261"),
    ("农场", "farm", 1, "#8ecae6"),
    ("医院", "hospital", 2, "#ff8fab"),
    ("港口", "port", 2, "#4dabf7"),
    ("森林", "forest", 1, "#6ee7a8"),
    ("矿场", "mine", 2, "#c9ada7"),
    ("科研所", "lab", 3, "#c792ea"),
    ("加油站", "fuel", 1, "#ffb84d"),
    ("废墟", "ruins", 1, "#9aa5b1"),
    ("码头", "dock", 1, "#48cae4"),
]
REGION_COUNT = len(REGION_DEFS)

# 物资目录（索引 = crates[2] / loot_types[]）
LOOT_TYPES = [
    {"id": "wpn1", "name": "步枪改装", "kind": "weapon", "tier": 1, "color": "#ffd166", "icon": "🔫", "desc": "伤害 +20%，射速略快"},
    {"id": "wpn2", "name": "重炮", "kind": "weapon", "tier": 2, "color": "#ff9f43", "icon": "💥", "desc": "伤害 +45%，弹速略慢"},
    {"id": "wpn3", "name": "猎狙", "kind": "weapon", "tier": 3, "color": "#ff5c4d", "icon": "🎯", "desc": "伤害 +75%，弹速 +25%"},
    {"id": "armor1", "name": "轻型护甲", "kind": "armor", "tier": 1, "color": "#8ecae6", "icon": "🛡", "desc": "减伤 12%"},
    {"id": "armor2", "name": "复合装甲", "kind": "armor", "tier": 2, "color": "#4dabf7", "icon": "🛡", "desc": "减伤 22%"},
    {"id": "armor3", "name": "反应装甲", "kind": "armor", "tier": 3, "color": "#c792ea", "icon": "🛡", "desc": "减伤 32%"},
    {"id": "shield", "name": "能量护盾", "kind": "shield", "tier": 1, "color": "#4dd0e1", "icon": "🔵", "desc": "护盾 +30（上限 60）"},
    {"id": "medkit", "name": "急救包", "kind": "medkit", "tier": 1, "color": "#6ee7a8", "icon": "✚", "desc": "残血自动回复 40（最多带 3）"},
    {"id": "engine1", "name": "强化引擎", "kind": "engine", "tier": 1, "color": "#ffb84d", "icon": "⚙", "desc": "移速 +8%"},
    {"id": "engine2", "name": "涡轮引擎", "kind": "engine", "tier": 2, "color": "#ff9f43", "icon": "⚙", "desc": "移速 +16%"},
    {"id": "engine3", "name": "竞速引擎", "kind": "engine", "tier": 3, "color": "#ff6b6b", "icon": "⚙", "desc": "移速 +24%"},
    {"id": "scope1", "name": "瞄准镜", "kind": "scope", "tier": 1, "color": "#9ad66f", "icon": "🔭", "desc": "弹速 +7%"},
    {"id": "scope2", "name": "高倍镜", "kind": "scope", "tier": 2, "color": "#6ee7a8", "icon": "🔭", "desc": "弹速 +14%"},
    {"id": "scope3", "name": "热成像", "kind": "scope", "tier": 3, "color": "#4dd0e1", "icon": "🔭", "desc": "弹速 +22%"},
    {"id": "bounce1", "name": "弹射器", "kind": "bounce", "tier": 1, "color": "#c792ea", "icon": "↩", "desc": "钢墙弹射 +1"},
    {"id": "bounce2", "name": "强化弹射器", "kind": "bounce", "tier": 2, "color": "#c792ea", "icon": "↩", "desc": "钢墙弹射 +2"},
    {"id": "bounce3", "name": "多重弹射器", "kind": "bounce", "tier": 3, "color": "#c792ea", "icon": "↩", "desc": "钢墙弹射 +3"},
    {"id": "stim", "name": "兴奋剂", "kind": "stim", "tier": 1, "color": "#ff7ac0", "icon": "⚡", "desc": "8 秒移速 +22%、射速 +15%"},
]
LOOT_INDEX = {x["id"]: i for i, x in enumerate(LOOT_TYPES)}
LOOT_BY_KIND_TIER = {(x["kind"], x["tier"]): i for i, x in enumerate(LOOT_TYPES)}

# 毒圈阶段：wait 等待、shrink 收缩、factor=相对初始半径比例、dmg=圈外每秒伤害
PHASES = [
    {"label": "阶段 1 · 安全区收缩", "wait": 12.0, "shrink": 10.0, "factor": 0.68, "dmg": 4.0},
    {"label": "阶段 2 · 安全区收缩", "wait": 10.0, "shrink": 9.0, "factor": 0.45, "dmg": 8.0},
    {"label": "阶段 3 · 安全区收缩", "wait": 9.0, "shrink": 8.0, "factor": 0.28, "dmg": 14.0},
    {"label": "阶段 4 · 安全区收缩", "wait": 8.0, "shrink": 7.0, "factor": 0.14, "dmg": 22.0},
    {"label": "决赛圈", "wait": 7.0, "shrink": 7.0, "factor": 0.055, "dmg": 35.0},
]
FINAL_HOLD = 6.0            # 决赛圈短暂对峙
SUDDEN_SHRINK = 8.0         # 突然死亡：风暴合拢到半径 0
SUDDEN_DMG = 45.0
SUDDEN_HOLD = 8.0
SUDDEN_LABEL = "突然死亡 · 风暴合拢"
STORM_DMG = [4.0, 8.0, 14.0, 22.0, 35.0]
FPS_REC = FPS


def meta():
    return {
        "sizes": [{"id": k, "label": ROYALE_SIZE_LABEL[k], "cols": v[0], "rows": v[1],
                   "w": v[0] * TILE, "h": v[1] * TILE} for k, v in ROYALE_SIZES.items()],
        "default_size": DEFAULT_SIZE,
        "counts": COUNTS,
        "default_count": DEFAULT_COUNT,
        "max_count": 48,
        "fps": FPS,
        "regions": [{"id": i, "name": n, "kind": k, "tier": t, "color": c} for i, (n, k, t, c) in enumerate(REGION_DEFS)],
        "loot_types": LOOT_TYPES,
        "phases": PHASES,
        "final_hold": FINAL_HOLD,
        "sudden": {"shrink": SUDDEN_SHRINK, "dmg": SUDDEN_DMG, "hold": SUDDEN_HOLD, "label": SUDDEN_LABEL},
        "start_items": "none",
        "base": {"hp": BASE_HP, "damage": BASE_DAMAGE, "fire_cooldown": BASE_FIRE_CD,
                 "speed": BASE_SPEED, "bullet_speed": BASE_BULLET_SPEED, "bounce": BASE_BOUNCE},
        "vision": VISION,
        "note": "吃鸡模式：超大地图 12 区域 · 开局空手靠捡装备（武器/护甲/护盾/引擎/急救包/瞄准镜/弹射器/兴奋剂 + 空投）· 毒圈 5 阶段 · 最后存活者吃鸡 · 可自选算法段位池与人数。",
    }


# ---------------- 选人 ----------------
def pick_players(bots, tiers=None, count=DEFAULT_COUNT, seed=0):
    tiers = [t for t in (tiers or []) if t]
    pool = [b for b in bots if b.get("ok") and not b.get("train") and (not tiers or b.get("rank") in tiers)]
    if not pool:
        pool = [b for b in bots if b.get("ok") and not b.get("train")]
    count = max(2, min(48, int(count or DEFAULT_COUNT)))
    rng = random.Random((int(seed or 0) * 1000003 + 501) & 0x7FFFFFFF)
    pool = list(pool)
    rng.shuffle(pool)
    if count > len(pool):
        count = len(pool)
    return pool[:count]


def _load_metas(ids, bots_dir):
    out = []
    for n in ids:
        m = engine.get_bot(bots_dir, n)
        if m is None or not m.get("ok"):
            raise ValueError("未知算法: %s" % n)
        out.append(m)
    return out


# ---------------- 地图 ----------------
def _region_rects(cols, rows):
    ncol, nrow = 4, 3
    w = cols // ncol
    hs = [rows // nrow] * nrow
    for i in range(rows - sum(hs)):
        hs[i] += 1
    out = []
    y = 0
    for ri in range(nrow):
        for ci in range(ncol):
            idx = ri * ncol + ci
            name, kind, tier, color = REGION_DEFS[idx]
            out.append({"id": idx, "name": name, "kind": kind, "tier": tier, "color": color,
                        "x": ci * w, "y": y, "w": w, "h": hs[ri]})
        y += hs[ri]
    return out


THEMES = {
    "military": [("steel_rect", 4), ("brick_rect", 3), ("steel_sq", 3), ("grass", 1), ("brick_line", 1)],
    "city": [("brick_rect", 6), ("brick_line", 3), ("steel_sq", 1), ("grass", 1)],
    "industrial": [("steel_rect", 4), ("brick_rect", 2), ("steel_sq", 2), ("water", 1)],
    "farm": [("brick_line", 2), ("grass", 6), ("water", 2), ("brick_rect", 1)],
    "hospital": [("brick_rect", 5), ("steel_sq", 2), ("grass", 2), ("brick_line", 1)],
    "port": [("water", 4), ("steel_rect", 3), ("brick_rect", 2), ("steel_sq", 2)],
    "forest": [("grass", 7), ("brick_sq", 1), ("water", 2), ("steel_sq", 1)],
    "mine": [("steel_sq", 3), ("brick_sq", 3), ("steel_rect", 1), ("grass", 2)],
    "lab": [("steel_rect", 4), ("brick_rect", 3), ("steel_sq", 2), ("grass", 1)],
    "fuel": [("brick_rect", 2), ("steel_sq", 3), ("grass", 2)],
    "ruins": [("brick_line", 4), ("brick_sq", 4), ("grass", 2)],
    "dock": [("water", 4), ("steel_rect", 3), ("steel_sq", 2), ("brick_rect", 1)],
}
SHAPE_SIZE = {
    "brick_rect": (4, 8, 3, 5), "brick_line": (5, 10, 1, 1), "brick_sq": (2, 3, 2, 3),
    "steel_rect": (2, 4, 2, 3), "steel_sq": (1, 2, 1, 2),
    "grass": (3, 6, 3, 5), "water": (3, 5, 2, 4),
}
SHAPE_TILE = {"brick_rect": engine.T_BRICK, "brick_line": engine.T_BRICK, "brick_sq": engine.T_BRICK,
              "steel_rect": engine.T_STEEL, "steel_sq": engine.T_STEEL,
              "grass": engine.T_GRASS, "water": engine.T_WATER}


def _gen_royale_map(rng, cols, rows, regions):
    grid = [[engine.T_EMPTY] * cols for _ in range(rows)]
    for c in range(cols):
        grid[0][c] = engine.T_STEEL
        grid[rows - 1][c] = engine.T_STEEL
    for r in range(rows):
        grid[r][0] = engine.T_STEEL
        grid[r][cols - 1] = engine.T_STEEL
    # 保护区：边框 1 格 + 道路网（保证所有区域连通）
    prot = [[False] * cols for _ in range(rows)]
    for r in range(rows):
        prot[r][0] = prot[r][cols - 1] = True
    for c in range(cols):
        prot[0][c] = prot[rows - 1][c] = True
    road_rows = [int(rows * f) for f in (0.16, 0.5, 0.84)]
    road_cols = [int(cols * f) for f in (0.125, 0.375, 0.625, 0.875)]
    for rr in road_rows:
        for dr in (-1, 0, 1):
            r2 = rr + dr
            if 1 <= r2 <= rows - 2:
                for c in range(1, cols - 1):
                    grid[r2][c] = engine.T_EMPTY
                    prot[r2][c] = True
    for cc in road_cols:
        for dc in (-1, 0, 1):
            c2 = cc + dc
            if 1 <= c2 <= cols - 2:
                for r in range(1, rows - 1):
                    grid[r][c2] = engine.T_EMPTY
                    prot[r][c2] = True

    def place(kind, x0, y0, x1, y1, w, h):
        tw, th = SHAPE_SIZE[kind][0], SHAPE_SIZE[kind][1]
        # 随机尝试
        for _ in range(12):
            ww = rng.randint(SHAPE_SIZE[kind][0], SHAPE_SIZE[kind][1])
            hh = rng.randint(SHAPE_SIZE[kind][2], SHAPE_SIZE[kind][3])
            if x1 - x0 < ww + 2 or y1 - y0 < hh + 2:
                continue
            r = rng.randint(y0 + 1, y1 - hh - 1)
            c = rng.randint(x0 + 1, x1 - ww - 1)
            ok = True
            for rr in range(r, r + hh):
                for cc2 in range(c, c + ww):
                    if prot[rr][cc2] or grid[rr][cc2] != engine.T_EMPTY:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            tile = SHAPE_TILE[kind]
            for rr in range(r, r + hh):
                for cc2 in range(c, c + ww):
                    grid[rr][cc2] = tile
            return True
        return False

    for reg in regions:
        x0, y0, w, h = reg["x"], reg["y"], reg["w"], reg["h"]
        x1, y1 = x0 + w, y0 + h
        # 区域边界 1 格留空（不建东西），但允许道路穿过
        theme = THEMES.get(reg["kind"], THEMES["city"])
        kinds = [k for k, _ in theme]
        weights = [w_ for _, w_ in theme]
        target = max(7, int((w * h) / 62))
        placed = 0
        for _ in range(target * 6):
            if placed >= target:
                break
            kind = rng.choices(kinds, weights=weights)[0]
            if place(kind, x0 + 1, y0 + 1, x1 - 1, y1 - 1, w, h):
                placed += 1
        # 地标：每个区域中心附近一个 4×4 特征块（按类型）
        if reg["tier"] >= 2 and placed < target + 2:
            place("steel_rect" if reg["tier"] >= 3 else "brick_rect", x0 + 1, y0 + 1, x1 - 1, y1 - 1, w, h)
    return grid


def _region_at(regions, x, y):
    c = int(x // TILE)
    r = int(y // TILE)
    for reg in regions:
        if reg["x"] <= c < reg["x"] + reg["w"] and reg["y"] <= r < reg["y"] + reg["h"]:
            return reg
    return regions[0]


def _tile_center(r, c):
    return c * TILE + TILE / 2.0, r * TILE + TILE / 2.0


def _passable(grid, r, c):
    return 0 <= r < len(grid) and 0 <= c < len(grid[0]) and grid[r][c] in (engine.T_EMPTY, engine.T_GRASS)


def _random_passable(rng, grid, regions=None, rect=None, avoid=None, min_gap=0.0):
    """随机取一个可走格中心；rect=(x0,y0,x1,y1) 格范围；avoid=[(x,y)...] 最小间距。"""
    rows, cols = len(grid), len(grid[0])
    if rect is None:
        x0, y0, x1, y1 = 1, 1, cols - 1, rows - 1
    else:
        x0, y0, x1, y1 = rect
        # 夹到地图内；空间不足则回退全图（防空投在安全区边缘时 rect 越界）
        x0 = max(1, min(cols - 2, int(x0)))
        y0 = max(1, min(rows - 2, int(y0)))
        x1 = max(x0 + 1, min(cols - 1, int(x1)))
        y1 = max(y0 + 1, min(rows - 1, int(y1)))
        if x1 <= x0 or y1 <= y0:
            x0, y0, x1, y1 = 1, 1, cols - 1, rows - 1
    for _ in range(400):
        r = rng.randint(max(1, y0), min(rows - 2, y1 - 1))
        c = rng.randint(max(1, x0), min(cols - 2, x1 - 1))
        if not _passable(grid, r, c):
            continue
        x, y = _tile_center(r, c)
        if avoid and min_gap > 0:
            ok = True
            for ax, ay in avoid:
                if math.hypot(x - ax, y - ay) < min_gap:
                    ok = False
                    break
            if not ok:
                continue
        return x, y
    # 兜底：全图任意可走格
    for _ in range(2000):
        r = rng.randrange(1, rows - 1)
        c = rng.randrange(1, cols - 1)
        if _passable(grid, r, c):
            return _tile_center(r, c)
    return _tile_center(rows // 2, cols // 2)


# ---------------- 物资 ----------------
def _loot_weights(region_tier):
    """按区域等级给 18 种物资权重（返回与 LOOT_TYPES 等长的 weights）。"""
    # kind -> (tier1, tier2, tier3) 相对权重
    t = {1: 0, 2: 1, 3: 2}[max(1, min(3, int(region_tier)))]
    w = [0.0] * len(LOOT_TYPES)

    def W(kind, tier, base):
        idx = LOOT_BY_KIND_TIER.get((kind, tier))
        if idx is not None:
            w[idx] = base

    # 武器：低级区多 wpn1；高级区多 wpn2/3
    W("weapon", 1, [9, 5, 2][t])
    W("weapon", 2, [2, 6, 6][t])
    W("weapon", 3, [0.4, 2.5, 7][t])
    # 护甲
    W("armor", 1, [8, 4, 2][t])
    W("armor", 2, [2, 6, 5][t])
    W("armor", 3, [0.4, 2.5, 6][t])
    W("shield", 1, [5, 6, 6][t])
    W("medkit", 1, [10, 9, 8][t])
    for tr, base in ((1, [7, 4, 2][t]), (2, [2, 5, 5][t]), (3, [0.3, 2, 5][t])):
        W("engine", tr, base)
        W("scope", tr, base * 0.9)
        W("bounce", tr, base * 0.8)
    W("stim", 1, [4, 4, 4][t])
    return w


def _roll_loot(rng, region_tier, high=False):
    w = _loot_weights(region_tier)
    if high:
        # 空投：高级物资（tier3 武器/护甲/引擎 或 护盾/急救包）
        ids = ["wpn3", "wpn2", "armor3", "armor2", "engine3", "scope3", "bounce3", "shield", "medkit"]
        return LOOT_INDEX[rng.choices(ids, weights=[8, 5, 7, 5, 4, 3, 3, 5, 5])[0]]
    return rng.choices(range(len(LOOT_TYPES)), weights=w)[0]


def _crate_count(region_tier):
    return {3: 13, 2: 10, 1: 7}.get(int(region_tier), 8)


# ---------------- 毒圈时间线 ----------------
def _build_storm(rng, cols, rows, time_limit):
    w, h = cols * TILE, rows * TILE
    r0 = math.hypot(w / 2.0, h / 2.0) * 1.02
    cx, cy = w / 2.0, h / 2.0
    segs = []
    t = 0.0
    cur_cx, cur_cy, cur_r = cx, cy, r0
    # 初始等待（让开局先搜物资）: 用 phase0.wait 凑；安全区覆盖全图，不缩
    for i, ph in enumerate(PHASES):
        nr = r0 * ph["factor"]
        # 下一圈中心：在当前圈内随机偏移，保证新圈完全在当前圈内
        max_off = max(0.0, cur_r - nr) * 0.72
        ang = rng.uniform(0, 2 * math.pi)
        off = rng.uniform(0.0, max_off)
        ncx = min(w - nr * 0.35, max(nr * 0.35, cur_cx + math.cos(ang) * off))
        ncy = min(h - nr * 0.35, max(nr * 0.35, cur_cy + math.sin(ang) * off))
        label = ph["label"]
        segs.append({"kind": "wait", "t0": t, "t1": t + ph["wait"], "cx": cur_cx, "cy": cur_cy, "r": cur_r,
                     "ncx": ncx, "ncy": ncy, "nr": nr, "dmg": ph["dmg"], "phase": i, "label": label})
        t += ph["wait"]
        segs.append({"kind": "shrink", "t0": t, "t1": t + ph["shrink"], "cx": cur_cx, "cy": cur_cy, "r": cur_r,
                     "ncx": ncx, "ncy": ncy, "nr": nr, "dmg": ph["dmg"], "phase": i, "label": label})
        t += ph["shrink"]
        cur_cx, cur_cy, cur_r = ncx, ncy, nr
    segs.append({"kind": "final", "t0": t, "t1": t + FINAL_HOLD, "cx": cur_cx, "cy": cur_cy, "r": cur_r,
                 "ncx": cur_cx, "ncy": cur_cy, "nr": cur_r, "dmg": PHASES[-1]["dmg"],
                 "phase": len(PHASES) - 1, "label": "决赛圈"})
    t += FINAL_HOLD
    # 突然死亡：风暴合拢到半径 0（留在圈心也终将被迫接战；吃鸡必分胜负）
    segs.append({"kind": "shrink", "t0": t, "t1": t + SUDDEN_SHRINK, "cx": cur_cx, "cy": cur_cy, "r": cur_r,
                 "ncx": cur_cx, "ncy": cur_cy, "nr": 0.0, "dmg": SUDDEN_DMG,
                 "phase": len(PHASES) - 1, "label": SUDDEN_LABEL})
    t += SUDDEN_SHRINK
    segs.append({"kind": "final", "t0": t, "t1": t + SUDDEN_HOLD, "cx": cur_cx, "cy": cur_cy, "r": 0.0,
                 "ncx": cur_cx, "ncy": cur_cy, "nr": 0.0, "dmg": SUDDEN_DMG,
                 "phase": len(PHASES) - 1, "label": SUDDEN_LABEL})
    return {"segs": segs, "r0": r0, "end": t + SUDDEN_HOLD}


def _storm_at(storm, t):
    segs = storm["segs"]
    seg = segs[-1]
    for s in segs:
        if s["t0"] <= t < s["t1"]:
            seg = s
            break
    if seg["kind"] == "shrink" and seg["t1"] > seg["t0"]:
        k = max(0.0, min(1.0, (t - seg["t0"]) / (seg["t1"] - seg["t0"])))
        cx = seg["cx"] + (seg["ncx"] - seg["cx"]) * k
        cy = seg["cy"] + (seg["ncy"] - seg["cy"]) * k
        r = seg["r"] + (seg["nr"] - seg["r"]) * k
        shrinking = 1
        shrink_in = 0.0
    else:
        cx, cy, r = seg["cx"], seg["cy"], seg["r"]
        shrinking = 0
        shrink_in = max(0.0, seg["t1"] - t) if seg["kind"] == "wait" else 0.0
    return {
        "cx": round(cx, 1), "cy": round(cy, 1), "r": round(r, 1),
        "dmg": round(seg["dmg"], 1), "phase": seg["phase"], "label": seg["label"],
        "next_cx": round(seg["ncx"], 1), "next_cy": round(seg["ncy"], 1), "next_r": round(seg["nr"], 1),
        "shrink_in": round(shrink_in, 2), "shrinking": shrinking,
        "safe_cx": round(cx, 1), "safe_cy": round(cy, 1), "safe_r": round(r, 1),
        "kind": seg["kind"], "t0": seg["t0"], "t1": seg["t1"],
    }


# ---------------- 坦克/快照 ----------------
def _tank_dict(tk, inv):
    return {
        "idx": tk.idx, "team": tk.team, "slot": tk.slot, "bot_id": tk.bot_id,
        "x": tk.x, "y": tk.y, "vx": tk.vx, "vy": tk.vy,
        "angle": tk.angle, "turret": tk.turret,
        "hp": tk.hp, "max_hp": BASE_HP, "alive": tk.alive,
        "cooldown": tk.cooldown, "speed": tk.eff_speed(), "fire_cd": tk.eff_fire_cd(),
        "damage": tk.eff_damage(), "bounce": tk.eff_bounces(), "shield": tk.shield,
        "is_player": False, "armor": inv["armor"], "wpn": inv["wpn"],
    }


def _inv_state(inv):
    """给 AI 的 inv dict；给帧的 inv 8 元组。"""
    return dict(inv)


def _inv_tuple(inv, t):
    return [inv["wpn"], inv["armor"], round(inv["shield"]), inv["engine"], inv["medkits"],
            inv["scope"], inv["bounce"], round(max(0.0, inv["stim_until"] - t), 1)]


def _apply_loot(tk, inv, idx, t):
    """把 loot idx 应用到坦克；返回 (拾取描述, 是否有效)。"""
    lt = LOOT_TYPES[idx]
    kind, tier = lt["kind"], lt["tier"]
    ok = True
    if kind == "weapon":
        if tier > inv["wpn"]:
            inv["wpn"] = tier
        else:
            ok = False
    elif kind == "armor":
        if tier > inv["armor"]:
            inv["armor"] = tier
        else:
            ok = False
    elif kind == "shield":
        if inv["shield"] < SHIELD_MAX - 0.5:
            inv["shield"] = min(SHIELD_MAX, inv["shield"] + SHIELD_PICK)
        else:
            ok = False
    elif kind == "medkit":
        if inv["medkits"] < MAX_MEDKITS:
            inv["medkits"] += 1
        else:
            ok = False
    elif kind == "engine":
        if tier > inv["engine"]:
            inv["engine"] = tier
        else:
            ok = False
    elif kind == "scope":
        if tier > inv["scope"]:
            inv["scope"] = tier
        else:
            ok = False
    elif kind == "bounce":
        if tier > inv["bounce"]:
            inv["bounce"] = tier
        else:
            ok = False
    elif kind == "stim":
        inv["stim_until"] = t + STIM_TIME
    else:
        ok = False
    return lt, ok


# ---------------- 主模拟 ----------------
def run(metas, seed=0, size=DEFAULT_SIZE, time_limit=DEFAULT_TIME, record=True, fps=FPS,
        decide_stride=DECIDE_STRIDE, bots_dir=None):
    """吃鸡主循环。metas: 选手 meta 列表（engine.get_bot 返回）；返回回放 dict。"""
    t_wall0 = time.time()
    seed = int(seed or 0)
    cols, rows = ROYALE_SIZES.get(size, ROYALE_SIZES[DEFAULT_SIZE])
    size = size if size in ROYALE_SIZES else DEFAULT_SIZE
    tl = max(MIN_TIME, min(MAX_TIME, float(time_limit or DEFAULT_TIME)))
    # 兼容 list_bots 精简 meta：缺 cls/func 时按 id 重新加载完整 meta
    bdir = bots_dir or os.path.join(HERE, "bots")
    full = []
    for m in metas:
        mm = m
        if isinstance(m, str):
            mm = engine.get_bot(bdir, m)
        elif isinstance(m, dict) and not (m.get("cls") or m.get("func")) and m.get("id"):
            mm = engine.get_bot(bdir, m["id"]) or m
        full.append(mm or {"id": "?", "name": "?", "ok": False})
    metas = full
    rmap = engine.rank_config().get("bots", {})
    metas = [dict(m, rank=(m.get("rank") or rmap.get(m.get("id", ""), ""))) for m in metas]
    n = len(metas)
    if n < 2:
        raise ValueError("吃鸡至少需要 2 名选手")
    rng = random.Random((seed * 1000003 + 17) & 0x7FFFFFFF)
    prev_dims = getattr(engine._CTX, "dims", None)
    engine.set_arena((cols, rows))
    try:
        regions = _region_rects(cols, rows)
        grid = _gen_royale_map(rng, cols, rows, regions)
        grid0 = [row[:] for row in grid]
        terrain = [engine.TERRAIN_NONE] * (cols * rows)

        # ---- 物资箱 ----
        crates = []                      # [{"x","y","idx"}] 内部
        occupied = set()

        def add_crate(x, y, loot_idx):
            key = (int(x // TILE), int(y // TILE))
            crates.append({"x": round(x, 1), "y": round(y, 1), "idx": int(loot_idx)})
            occupied.add(key)

        for reg in regions:
            cnt = _crate_count(reg["tier"])
            for _ in range(cnt):
                x, y = _random_passable(rng, grid, rect=(reg["x"] + 1, reg["y"] + 1, reg["x"] + reg["w"] - 1, reg["y"] + reg["h"] - 1))
                add_crate(x, y, _roll_loot(rng, reg["tier"]))

        # ---- 选手出生点（尽量分散；避开物资箱，保证开局空手） ----
        spawns = []
        crate_pts = [(cr["x"], cr["y"]) for cr in crates]
        for _ in range(n):
            x, y = _random_passable(rng, grid, avoid=spawns + crate_pts, min_gap=170.0 if spawns else 0.0)
            if spawns:
                # 同时确保离最近箱子 ≥ 75px（开局不会直接踩到箱子）
                for _try in range(40):
                    if all(math.hypot(x - cx, y - cy) > 75.0 for cx, cy in crate_pts):
                        break
                    x, y = _random_passable(rng, grid, avoid=spawns + crate_pts, min_gap=170.0)
            spawns.append((x, y))

        # ---- 坦克 ----
        base_rules = dict(engine.CONST, tank_hp=BASE_HP, fire_cooldown=BASE_FIRE_CD,
                          bullet_damage=BASE_DAMAGE, bullet_speed=BASE_BULLET_SPEED,
                          bullet_ttl=BASE_BULLET_TTL, bounce_base=BASE_BOUNCE,
                          cols=cols, rows=rows, arena_w=cols * TILE, arena_h=rows * TILE)
        tanks = []
        invs = []
        for i, (x, y) in enumerate(spawns):
            ang = rng.uniform(0, 360)
            tk = engine.Tank(i, i, i, x, y, ang)
            tk.rules = dict(base_rules)
            tk.bot_id = metas[i].get("id", "")
            tk.cap = BASE_HP
            tk.hp = BASE_HP
            tanks.append(tk)
            invs.append({"wpn": 0, "armor": 0, "shield": 0.0, "engine": 0, "medkits": 0,
                         "scope": 0, "bounce": 0, "stim_until": -1.0})
        drivers = []
        for i, m in enumerate(metas):
            try:
                drivers.append(royale_ai.make_driver(m, seed=seed + i * 7))
            except Exception:
                drivers.append(_FallbackDriver(i))
        storm = _build_storm(rng, cols, rows, tl)
        scheduled_drops = [t for t in AIRDROP_TIMES if t < tl - 8.0]

        alive = [True] * n
        kills = [0] * n
        dmg_done = [0.0] * n
        loot_picked = [0] * n
        death_t = [None] * n
        death_cause = [None] * n
        last_cause = [None] * n
        heal_cd = [0.0] * n
        events = []
        frames = [] if record else None
        bullets = []
        actions = {}
        ticks = int(round(tl / DT))
        rec_every = max(1, int(round(60.0 / max(1, fps))))
        airdrop_i = 0
        last_storm_phase = -1
        last_storm_key = None
        winner_idx = None
        reason = "timeout"
        t = 0.0
        n_alive = n

        def ev(t_, **kw):
            d = {"t": round(t_, 2)}
            d.update(kw)
            events.append(d)

        def region_of(tk):
            reg = _region_at(regions, tk.x, tk.y)
            return reg

        def eliminate(victim, killer, cause, t_):
            nonlocal n_alive
            if not alive[victim]:
                return
            alive[victim] = False
            n_alive -= 1
            tk = tanks[victim]
            tk.hp = 0.0
            tk.alive = False
            tk.vx = tk.vy = 0.0
            death_t[victim] = t_
            death_cause[victim] = cause
            if killer is not None and killer >= 0 and killer != victim:
                kills[killer] += 1
            ev(t_, type="kill" if cause == "gun" else "storm_death",
               **({"killer": killer, "victim": victim} if cause == "gun" else {"victim": victim}),
               alive=n_alive, x=round(tk.x, 1), y=round(tk.y, 1))
            # 死亡掉落一个箱子（优先掉好装备）
            iv = invs[victim]
            drop = None
            if iv["wpn"] > 0 and rng.random() < 0.6:
                drop = LOOT_BY_KIND_TIER.get(("weapon", min(3, iv["wpn"])))
            elif iv["armor"] > 0 and rng.random() < 0.5:
                drop = LOOT_BY_KIND_TIER.get(("armor", min(3, iv["armor"])))
            if drop is None:
                drop = LOOT_INDEX[rng.choice(["medkit", "shield", "wpn1", "armor1", "stim"])]
            add_crate(tk.x, tk.y, drop)

        # 事件：开场
        for i, m in enumerate(metas):
            ev(0.0, type="start", who=i, x=round(tanks[i].x, 1), y=round(tanks[i].y, 1))
        ev(0.0, type="storm_phase", phase=0, label=PHASES[0]["label"],
           cx=round(cols * TILE / 2.0, 1), cy=round(rows * TILE / 2.0, 1),
           r=round(storm["r0"], 1), dmg=PHASES[0]["dmg"])

        for tick in range(ticks):
            t = tick * DT
            st = _storm_at(storm, t)
            _skey = (st["phase"], st["label"])
            if _skey != last_storm_key and t > 0.05:
                last_storm_phase = st["phase"]
                last_storm_key = _skey
                ev(t, type="storm_phase", phase=st["phase"], label=st["label"],
                   cx=st["cx"], cy=st["cy"], r=st["r"], dmg=st["dmg"])
            # ---- 空投 ----
            while airdrop_i < len(scheduled_drops) and t >= scheduled_drops[airdrop_i]:
                airdrop_i += 1
                if n_alive >= 2:
                    ang = rng.uniform(0, 2 * math.pi)
                    rr = rng.uniform(0.0, max(0.0, st["safe_r"] * 0.72))
                    ax = st["safe_cx"] + math.cos(ang) * rr
                    ay = st["safe_cy"] + math.sin(ang) * rr
                    # 落点夹在地图内（安全区中心可能贴边，避免 rect 越界/负坐标）
                    ax = min(cols * TILE - 2 * TILE, max(2 * TILE, ax))
                    ay = min(rows * TILE - 2 * TILE, max(2 * TILE, ay))
                    rx0 = max(1, min(cols - 2, int((ax - 260) // TILE)))
                    ry0 = max(1, min(rows - 2, int((ay - 260) // TILE)))
                    rx1 = min(cols - 1, max(rx0 + 1, int((ax + 260) // TILE) + 1))
                    ry1 = min(rows - 1, max(ry0 + 1, int((ay + 260) // TILE) + 1))
                    rect = (rx0, ry0, rx1, ry1)
                    gx, gy = _random_passable(rng, grid, rect=rect)
                    li = _roll_loot(rng, 3, high=True)
                    add_crate(gx, gy, li)
                    ev(t, type="airdrop", x=round(gx, 1), y=round(gy, 1),
                       loot=LOOT_TYPES[li]["id"], loot_idx=li, name=LOOT_TYPES[li]["name"])
            # ---- 冷却/增益/自动急救 ----
            for i, tk in enumerate(tanks):
                if not alive[i]:
                    continue
                iv = invs[i]
                if tk.cooldown > 0.0:
                    tk.cooldown = max(0.0, tk.cooldown - DT)
                if heal_cd[i] > 0.0:
                    heal_cd[i] -= DT
                if tk.hp < BASE_HP * MEDKIT_TRIGGER and iv["medkits"] > 0 and heal_cd[i] <= 0.0:
                    iv["medkits"] -= 1
                    before = tk.hp
                    tk.hp = min(BASE_HP, tk.hp + MEDKIT_HEAL)
                    heal_cd[i] = 0.9
                    ev(t, type="heal", who=i, amount=round(tk.hp - before, 1), hp=round(tk.hp, 1))
                # 装备效果挂到 Tank 上
                tk.speed_mult = ENGINE_SPEED[iv["engine"]] * (STIM_SPEED if t < iv["stim_until"] else 1.0)
                tk.fire_mult = WPN_FIRE[iv["wpn"]] * (1.0 / STIM_FIRE if t < iv["stim_until"] else 1.0)
                tk.damage_mult = WPN_DMG[iv["wpn"]]
                tk.bounce_bonus = iv["bounce"]
            # ---- 决策（每 decide_stride tick 刷新） ----
            if tick % decide_stride == 0:
                tds = [_tank_dict(tk, invs[i]) for i, tk in enumerate(tanks)]
                bds = [{"x": b.x, "y": b.y, "vx": b.vx, "vy": b.vy, "owner": b.owner,
                        "team": b.team, "ttl": b.ttl, "damage": b.damage, "bounces": b.bounces}
                       for b in bullets]
                for i, tk in enumerate(tanks):
                    if not alive[i]:
                        actions[i] = None
                        continue
                    reg = region_of(tk)
                    # 附近物资（给 AI 用；royale_ai 自己再按 440 筛）
                    loot_near = []
                    for cr in crates:
                        d = math.hypot(cr["x"] - tk.x, cr["y"] - tk.y)
                        if d <= 560.0:
                            lt = LOOT_TYPES[cr["idx"]]
                            loot_near.append({"x": cr["x"], "y": cr["y"], "type": lt["id"],
                                              "name": lt["name"], "kind": lt["kind"], "tier": lt["tier"], "dist": round(d, 1)})
                    # 可见敌人：700px 内最近 16 个
                    ep = []
                    for j, tj in enumerate(tanks):
                        if j == i or not alive[j]:
                            continue
                        d = math.hypot(tj.x - tk.x, tj.y - tk.y)
                        if d <= VISION:
                            ep.append((d, j))
                    ep.sort()
                    enemies = []
                    for d, j in ep[:16]:
                        ed = dict(tds[j])
                        if len(enemies) == 0:
                            ed["dist"] = round(d, 1)
                        enemies.append(ed)
                    near_all = [tds[j] for _, j in ep[:8]]
                    me = dict(tds[i])
                    dist_safe = math.hypot(tk.x - st["safe_cx"], tk.y - st["safe_cy"]) - st["safe_r"]
                    roy = {
                        "phase": st["phase"], "phase_label": st["label"],
                        "storm": {"cx": st["cx"], "cy": st["cy"], "r": st["r"], "dmg": st["dmg"],
                                  "phase": st["phase"], "label": st["label"],
                                  "next_cx": st["next_cx"], "next_cy": st["next_cy"], "next_r": st["next_r"],
                                  "shrink_in": st["shrink_in"], "shrinking": st["shrinking"],
                                  "safe_cx": st["safe_cx"], "safe_cy": st["safe_cy"], "safe_r": st["safe_r"]},
                        "safe_zone": {"cx": st["safe_cx"], "cy": st["safe_cy"], "r": st["safe_r"]},
                        "next_zone": {"cx": st["next_cx"], "cy": st["next_cy"], "r": st["next_r"], "in": st["shrink_in"]},
                        "outside": dist_safe > -4.0, "dist_safe": round(dist_safe, 1),
                        "alive": n_alive, "region": reg["name"], "region_id": reg["id"],
                        "loot": loot_near, "inv": _inv_state(invs[i]), "fps": 60,
                    }
                    state = {
                        "tick": tick, "time": round(t, 3), "time_left": round(max(0.0, tl - t), 3),
                        "arena": {"w": cols * TILE, "h": rows * TILE, "tile": TILE, "cols": cols, "rows": rows},
                        "my_idx": i, "me": me, "tanks": tds, "allies": near_all[:0],
                        "enemies": enemies, "enemy": enemies[0] if enemies else None,
                        "bullets": bds, "powerups": [], "grid": grid, "walls": None,
                        "focus": None, "const": base_rules, "royale": roy,
                    }
                    try:
                        out = drivers[i].decide(state)
                    except Exception:
                        out = None
                    if not isinstance(out, dict):
                        out = {}
                    actions[i] = out
            # ---- 应用移动 / 瞄准 / 开火 ----
            for i, tk in enumerate(tanks):
                if not alive[i]:
                    continue
                out = actions.get(i) or {}
                prevx, prevy = tk.x, tk.y
                mv = out.get("move")
                if isinstance(mv, (list, tuple)) and len(mv) >= 2:
                    try:
                        dx, dy = float(mv[0]), float(mv[1])
                    except Exception:
                        dx = dy = 0.0
                    L = math.hypot(dx, dy)
                    if L > 1e-9 and math.isfinite(L):
                        scale = min(1.0, L) / L
                        spd = tk.eff_speed()
                        nx = tk.x + dx * scale * spd * DT
                        ny = tk.y + dy * scale * spd * DT
                        nx, ny = engine._resolve_tank_grid(nx, ny, engine.TANK_RADIUS, grid)
                        tk.x, tk.y = nx, ny
                tk.vx = (tk.x - prevx) / DT
                tk.vy = (tk.y - prevy) / DT
                if math.hypot(tk.vx, tk.vy) > 4.0:
                    tk.angle = math.degrees(math.atan2(tk.vy, tk.vx)) % 360.0
                aim = out.get("aim")
                if aim is not None:
                    try:
                        tk.turret = engine._turn_toward(tk.turret, float(aim) % 360.0, engine.TURRET_TURN * DT)
                    except Exception:
                        pass
                if out.get("fire") and tk.cooldown <= 1e-9:
                    iv = invs[i]
                    spd = BASE_BULLET_SPEED * WPN_SPEED[iv["wpn"]] * SCOPE_SPEED[iv["scope"]]
                    a = math.radians(tk.turret)
                    bx = tk.x + math.cos(a) * (engine.TANK_RADIUS + 7.0)
                    by = tk.y + math.sin(a) * (engine.TANK_RADIUS + 7.0)
                    dmg = BASE_DAMAGE * WPN_DMG[iv["wpn"]]
                    b = engine.Bullet(bx, by, math.cos(a) * spd, math.sin(a) * spd,
                                      i, i, dmg, BASE_BOUNCE + iv["bounce"])
                    b.ttl = BASE_BULLET_TTL
                    bullets.append(b)
                    tk.cooldown = BASE_FIRE_CD * WPN_FIRE[iv["wpn"]] * (1.0 / STIM_FIRE if t < iv["stim_until"] else 1.0)
                    tk.shots += 1
            # 坦克互斥
            engine._separate_tanks(tanks, grid)
            # ---- 子弹推进 ----
            remain = []
            for b in bullets:
                b.ttl -= DT
                if b.ttl <= 0.0:
                    continue
                ox, oy = b.x, b.y
                nx = b.x + b.vx * DT
                ny = b.y + b.vy * DT
                c = int(nx // TILE)
                r = int(ny // TILE)
                rows_n, cols_n = rows, cols
                blocked = False
                bounce = False
                if not (0 <= r < rows_n and 0 <= c < cols_n):
                    continue
                tt = grid[r][c]
                if tt == engine.T_BRICK:
                    grid[r][c] = engine.T_EMPTY
                    blocked = True
                elif tt == engine.T_STEEL:
                    if b.bounces > 0:
                        bounce = True
                        b.bounces -= 1
                    else:
                        blocked = True
                if bounce:
                    # 判断撞的是 x 面还是 y 面：分别看只走 x / 只走 y 是否撞墙
                    def _blk(xx, yy):
                        cc2 = int(xx // TILE)
                        rr2 = int(yy // TILE)
                        if not (0 <= rr2 < rows_n and 0 <= cc2 < cols_n):
                            return True
                        return grid[rr2][cc2] in (engine.T_BRICK, engine.T_STEEL)
                    hit_x = _blk(nx, oy)
                    hit_y = _blk(ox, ny)
                    if hit_x and not hit_y:
                        b.vx = -b.vx
                        nx, ny = ox, oy + b.vy * DT
                    elif hit_y and not hit_x:
                        b.vy = -b.vy
                        nx, ny = ox + b.vx * DT, oy
                    else:
                        b.vx = -b.vx
                        b.vy = -b.vy
                        nx, ny = ox, oy
                    if _blk(nx, ny):
                        continue
                    b.x, b.y = nx, ny
                elif blocked:
                    continue
                else:
                    b.x, b.y = nx, ny
                # 命中坦克
                hit = False
                for j, tj in enumerate(tanks):
                    if not alive[j] or j == b.owner:
                        continue
                    dx = b.x - tj.x
                    dy = b.y - tj.y
                    if dx * dx + dy * dy <= (engine.TANK_RADIUS + engine.BULLET_RADIUS) ** 2:
                        ivj = invs[j]
                        raw = b.damage
                        red = ARMOR_RED.get(ivj["armor"], 0.0)
                        dmg = raw * (1.0 - red)
                        if tj.shield > 0.0:
                            ab = min(tj.shield, dmg)
                            tj.shield -= ab
                            dmg -= ab
                        if dmg > 0.0:
                            tj.hp -= dmg
                        tk_owner = tanks[b.owner] if alive[b.owner] else None
                        if tk_owner is not None:
                            tk_owner.hits += 1
                            tk_owner.damage += raw
                        dmg_done[b.owner] += raw
                        hit = True
                        if tj.hp <= 0.0:
                            last_cause[j] = ("gun", b.owner)
                            eliminate(j, b.owner, "gun", t)
                        break
                if not hit:
                    remain.append(b)
                if n_alive <= 1:
                    break
            bullets = remain
            ended = n_alive <= 1
            # ---- 拾取（已分胜负则不再拾取，保留死亡掉落箱） ----
            if (not ended) and crates:
                keep = []
                for cr in crates:
                    picked = False
                    for i, tk in enumerate(tanks):
                        if not alive[i]:
                            continue
                        if math.hypot(tk.x - cr["x"], tk.y - cr["y"]) <= PICK_R:
                            lt, ok = _apply_loot(tk, invs[i], cr["idx"], t)
                            if ok:
                                loot_picked[i] += 1
                                ev(t, type="pickup", who=i, loot=lt["id"], loot_idx=cr["idx"], name=lt["name"])
                                picked = True
                                break
                    if not picked:
                        keep.append(cr)
                crates = keep
            # ---- 毒圈伤害（已分胜负则不再结算风暴） ----
            if not ended:
                for i, tk in enumerate(tanks):
                    if not alive[i]:
                        continue
                    _safe_lim = st["safe_r"] + (3.0 if st["safe_r"] > 1.0 else 0.0)
                    if math.hypot(tk.x - st["safe_cx"], tk.y - st["safe_cy"]) > _safe_lim:
                        tk.hp -= st["dmg"] * DT
                        if tk.hp <= 0.0:
                            last_cause[i] = ("storm", None)
                            eliminate(i, None, "storm", t)
                ended = n_alive <= 1
            # ---- 录制（结束 tick 也强制录终态帧：含最后一次击杀/掉落，与结算一致） ----
            if record and ((tick % rec_every == 0) or ended):
                td = []
                for i, tk in enumerate(tanks):
                    td.append([round(tk.x, 1), round(tk.y, 1), round(tk.angle, 1), round(tk.turret, 1),
                               round(max(0.0, tk.hp), 1), round(tk.shield, 1)])
                bd = [[round(b.x, 1), round(b.y, 1), b.owner] for b in bullets]
                cd = [[round(cr["x"], 1), round(cr["y"], 1), cr["idx"]] for cr in crates]
                stf = {k: st[k] for k in ("cx", "cy", "r", "dmg", "phase", "label", "next_cx", "next_cy", "next_r", "shrink_in", "shrinking")}
                ex = {
                    "alive": n_alive,
                    "alive_idx": [i for i in range(n) if alive[i]],
                    "kills": list(kills),
                    "damage": [int(round(x)) for x in dmg_done],
                    "inv": [_inv_tuple(invs[i], t) for i in range(n)],
                    "region": [region_of(tk)["id"] for tk in tanks],
                    "phase": st["phase"],
                    "heal": [round(max(0.0, heal_cd[i]), 1) for i in range(n)],
                }
                frames.append([td, bd, cd, stf, ex])
            if ended:
                break
        # ---- 结算 ----
        end_t = round(t, 2)
        alive_idx = [i for i in range(n) if alive[i]]
        dead_idx = [i for i in range(n) if not alive[i]]
        # 存活者按击杀/血量/伤害；淘汰者按死亡时间倒序（后死名次高）
        alive_sorted = sorted(alive_idx, key=lambda i: (-kills[i], -tanks[i].hp, -dmg_done[i], i))
        dead_sorted = sorted(dead_idx, key=lambda i: (-(death_t[i] or 0.0), -kills[i], -dmg_done[i], i))
        order = alive_sorted + dead_sorted
        ranking = []
        for place, i in enumerate(order, 1):
            m = metas[i]
            ranking.append({
                "place": place, "idx": i, "id": m.get("id", ""), "name": m.get("name", "?"),
                "color": m.get("color", "#999999"), "rank": m.get("rank", ""),
                "kills": kills[i], "damage": round(dmg_done[i], 1),
                "alive": bool(alive[i]), "time": round(death_t[i] if death_t[i] is not None else end_t, 2),
                "loot_picked": loot_picked[i], "hp": round(max(0.0, tanks[i].hp), 1),
            })
        if n_alive <= 1:
            reason = "last_man" if n_alive == 1 else "wipe"
            winner_idx = order[0] if order else None
        else:
            reason = "timeout"
            winner_idx = order[0] if order else None
        if winner_idx is not None:
            ev(end_t, type="winner", who=winner_idx)
        # 冠军信息
        wm = metas[winner_idx] if winner_idx is not None else None
        winner = ({"idx": winner_idx, "id": wm.get("id", ""), "name": wm.get("name", "?"),
                   "color": wm.get("color", "#999999"), "rank": wm.get("rank", "")} if wm else None)
        # stats
        stats = []
        for i, m in enumerate(metas):
            acc = (tanks[i].hits / tanks[i].shots * 100.0) if tanks[i].shots else 0.0
            pl = next(r["place"] for r in ranking if r["idx"] == i)
            try:
                errs = int(getattr(drivers[i], "errors", 0))
            except Exception:
                errs = 0
            stats.append({
                "idx": i, "id": m.get("id", ""), "name": m.get("name", "?"),
                "rank": m.get("rank", ""), "color": m.get("color", "#999999"),
                "kills": kills[i], "damage": round(dmg_done[i], 1),
                "shots": tanks[i].shots, "hits": tanks[i].hits, "accuracy": round(acc, 1),
                "placement": pl, "loot_picked": loot_picked[i],
                "survived": round(death_t[i] if death_t[i] is not None else end_t, 2),
                "cause": (last_cause[i][0] if last_cause[i] else "alive"),
                "errors": errs,
            })
        tank_meta = []
        for i, m in enumerate(metas):
            tank_meta.append({"idx": i, "id": m.get("id", ""), "name": m.get("name", "?"),
                              "tag": m.get("tag", ""), "color": m.get("color", "#999999"),
                              "rank": m.get("rank", ""), "is_player": False})
        out = {
            "ok": True,
            "mode": "royale",
            "seed": seed,
            "fps": int(fps),
            "size": size,
            "size_label": ROYALE_SIZE_LABEL.get(size, size),
            "time_limit": tl,
            "cols": cols, "rows": rows, "tile": TILE,
            "grid0": grid0,
            "terrain": terrain,
            "regions": regions,
            "loot_types": LOOT_TYPES,
            "tanks": tank_meta,
            "frames": frames if record else [],
            "events": events,
            "result": {
                "winner_idx": winner_idx,
                "winner": winner,
                "ranking": ranking,
                "time": end_t,
                "reason": reason,
                "alive_end": n_alive,
                "kills_total": sum(kills),
                "loot_total": sum(loot_picked),
            },
            "stats": stats,
            "royale_meta": {
                "regions": regions,
                "loot_types": LOOT_TYPES,
                "phases": PHASES,
                "final_hold": FINAL_HOLD,
                "sudden": {"shrink": SUDDEN_SHRINK, "dmg": SUDDEN_DMG, "hold": SUDDEN_HOLD, "label": SUDDEN_LABEL},
                "start_items": "none",
                "counts": COUNTS,
                "sizes": [{"id": k, "label": ROYALE_SIZE_LABEL[k], "cols": v[0], "rows": v[1]} for k, v in ROYALE_SIZES.items()],
                "base": {"hp": BASE_HP, "damage": BASE_DAMAGE, "fire_cooldown": BASE_FIRE_CD, "speed": BASE_SPEED},
                "fps": int(fps),
            },
            "wall_seconds": round(time.time() - t_wall0, 2),
        }
        return out
    finally:
        if prev_dims is None:
            try:
                del engine._CTX.dims
            except Exception:
                pass
        else:
            engine._CTX.dims = prev_dims


def run_ids(ids, bots_dir, seed=0, size=DEFAULT_SIZE, time_limit=DEFAULT_TIME, fps=FPS, record=True):
    metas = _load_metas(ids, bots_dir)
    out = run(metas, seed=seed, size=size, time_limit=time_limit, fps=fps, record=record)
    out["player_ids"] = list(ids)
    return out


class _FallbackDriver:
    """royale_ai 不可用时的极简兜底（不参与正常路径）。"""

    def __init__(self, idx=0):
        self.idx = idx
        self.errors = 0
        self.calls = 0

    def decide(self, state):
        self.calls += 1
        me = state.get("me", {})
        roy = state.get("royale", {})
        storm = roy.get("storm", {})
        tx = storm.get("cx", me.get("x", 0))
        ty = storm.get("cy", me.get("y", 0))
        dx = tx - me.get("x", 0)
        dy = ty - me.get("y", 0)
        L = math.hypot(dx, dy) or 1.0
        en = state.get("enemy")
        aim = me.get("turret", 0.0)
        fire = False
        if en is not None:
            aim = math.degrees(math.atan2(en["y"] - me.get("y", 0), en["x"] - me.get("x", 0))) % 360.0
            fire = math.hypot(en["x"] - me.get("x", 0), en["y"] - me.get("y", 0)) < 520.0
        return {"move": [dx / L, dy / L], "aim": aim, "fire": fire}
