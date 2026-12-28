# -*- coding: utf-8 -*-
"""
坦克大战 · 电子斗蛐蛐 —— 仿真引擎 v2

v2 新增：
  * 4399 坦克大战式的网格迷宫地图（砖墙 / 钢墙 / 水 / 草丛），自动生成、180° 中心对称
  * 多坦克编队（每队 1~4 台）
  * 子弹可被钢墙弹射（次数有限）
  * 6 种道具
  * 供实时联机/玩家操控用的 on_tick 回调与计时（pace）

坐标：屏幕坐标系，x 向右、y 向下；角度 0°=右，90°=下。
地图：30×20 格，每格 32px → 960×640。
"""
from collections import deque
import importlib.util
from armor import Battle
import json
import math
import os
import random
import threading
import time

# ---------------- 常量 ----------------
TILE = 32
DEFAULT_COLS, DEFAULT_ROWS = 30, 20

# 可选地图尺寸（列 × 行；每格 32px）
ARENA_SIZES = {
    "small": (24, 16),    # 768 × 512
    "medium": (30, 20),   # 960 × 640（默认）
    "large": (40, 26),    # 1280 × 832
    "huge": (48, 30),     # 1536 × 960
    "front": (60, 38),    # 1920 × 1216
    "theater": (76, 48),  # 2432 × 1536
    "grand": (120, 80),   # 3840 × 2560 大战场（32v32）
}
ARENA_SIZE_LABEL = {
    "small": "小 24×16", "medium": "中 30×20",
    "large": "大 40×26", "huge": "超大 48×30",
    "front": "前线 60×38", "theater": "战区 76×48",
    "grand": "大战场 120×80",
}

_CTX = threading.local()


def _dims():
    d = getattr(_CTX, "dims", None)
    return d if d is not None else (DEFAULT_COLS, DEFAULT_ROWS)


def _cols():
    return _dims()[0]


def _rows():
    return _dims()[1]


def _aw():
    return _dims()[0] * TILE


def _ah():
    return _dims()[1] * TILE


def set_arena(size=None):
    """设置当前线程的场地尺寸：'small'/'medium'/'large'/'huge'/'front'/'theater' 或 (cols, rows)。"""
    if isinstance(size, (tuple, list)) and len(size) == 2:
        dims = (max(10, int(size[0])), max(8, int(size[1])))
    else:
        dims = ARENA_SIZES.get(str(size or "medium"), (DEFAULT_COLS, DEFAULT_ROWS))
    _CTX.dims = dims
    return dims

TANK_RADIUS = 12.0
TANK_HP = 120.0
TANK_SPEED = 150.0          # px/s
TURRET_TURN = 340.0         # deg/s
FIRE_COOLDOWN = 0.45        # s
BULLET_SPEED = 500.0        # px/s
BULLET_DAMAGE = 12.0
BULLET_RADIUS = 4.5
BULLET_TTL = 3.0
BOUNCE_BASE = 2             # 基础弹射次数（撞钢墙反弹）
MATCH_TIME = 90.0
DT = 1.0 / 60.0

# 地块
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4
TILE_PASSABLE = (T_EMPTY, T_GRASS)          # 坦克能走
TILE_BLOCKS_BULLET = (T_BRICK, T_STEEL)     # 挡子弹（砖被打碎、钢反弹）

# 地形（可通行地块上的叠加层，独立于 grid，不改变寻路/掩体；0=无）
TERRAIN_NONE, TERRAIN_MUD, TERRAIN_ICE, TERRAIN_BOOST = 0, 1, 2, 3
TERRAIN_LABEL = {TERRAIN_NONE: "平地", TERRAIN_MUD: "泥沼", TERRAIN_ICE: "冰面", TERRAIN_BOOST: "加速带"}
TERRAIN_SPEED = {TERRAIN_NONE: 1.0, TERRAIN_MUD: 0.62, TERRAIN_ICE: 1.22, TERRAIN_BOOST: 1.55}

# 道具
POWERUP_TYPES = ["speed", "fire", "damage", "heal", "shield", "bounce",
                 "spread", "freeze", "invincible", "magnet"]
POWERUP_WEIGHTS = [22, 22, 20, 16, 12, 8, 9, 9, 4, 8]
POWERUP_TTL = 18.0
POWERUP_INTERVAL = 8.0
POWERUP_MAX = 2
POWERUP_PICK_R = TANK_RADIUS + 12.0

POWERUP_LABEL = {
    "speed": "疾速", "fire": "速射", "damage": "强化", "heal": "治疗",
    "shield": "护盾", "bounce": "弹射",
    "spread": "散射", "freeze": "冰冻", "invincible": "无敌", "magnet": "磁力",
}

CONST = {
    "tile": TILE, "cols": _cols(), "rows": _rows(),
    "arena_w": _aw(), "arena_h": _ah(),
    "tank_radius": TANK_RADIUS, "tank_hp": TANK_HP, "tank_speed": TANK_SPEED,
    "turret_turn": TURRET_TURN, "fire_cooldown": FIRE_COOLDOWN,
    "bullet_speed": BULLET_SPEED, "bullet_damage": BULLET_DAMAGE,
    "bullet_radius": BULLET_RADIUS, "bullet_ttl": BULLET_TTL,
    "bounce_base": BOUNCE_BASE, "tick_rate": 60,
    "powerup_ttl": POWERUP_TTL, "powerup_interval": POWERUP_INTERVAL,
}

PALETTE = ["#ff5c4d", "#4db8ff", "#ffb84d", "#6ee7a8", "#c792ea", "#ff7ac0",
           "#4dd0e1", "#ffd166", "#9ad66f", "#ff8a65"]


# ---------------- 载具 ----------------
# 对局参数保存在各自的坦克上，并行回放、实时和循环赛互不覆盖。
TACTICAL = dict(CONST, tank_speed=118.0, fire_cooldown=1.2, bullet_speed=580.0,
                bullet_damage=24.0, bullet_ttl=1.5, bounce_base=1)


class Tank:
    __slots__ = ("idx", "team", "slot", "x", "y", "vx", "vy", "angle", "turret",
                 "hp", "alive", "cooldown", "shots", "hits", "damage", "kills",
                 "is_player", "shield", "rules", "bot_id",
                 "speed_mult", "speed_until", "fire_mult", "fire_until",
                 "damage_mult", "damage_until", "bounce_bonus", "bounce_until",
                 "terrain_mult", "slow_mult", "slow_until",
                 "spread_until", "freeze_until", "inv_until", "magnet_until", "__dict__")

    def __init__(self, idx, team, slot, x, y, angle, is_player=False):
        self.idx = idx
        self.team = team
        self.slot = slot
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.angle = float(angle)
        self.turret = float(angle)
        self.hp = float(TANK_HP)
        self.alive = True
        self.cooldown = 0.0
        self.shots = 0
        self.hits = 0
        self.damage = 0.0
        self.kills = 0
        self.rules = CONST
        self.bot_id = ""
        self.is_player = is_player
        self.shield = 0.0
        self.speed_mult = 1.0
        self.speed_until = -1.0
        self.fire_mult = 1.0
        self.fire_until = -1.0
        self.damage_mult = 1.0
        self.damage_until = -1.0
        self.bounce_bonus = 0
        self.bounce_until = -1.0
        self.terrain_mult = 1.0
        self.slow_mult = 1.0
        self.slow_until = -1.0
        self.spread_until = -1.0
        self.freeze_until = -1.0
        self.inv_until = -1.0
        self.magnet_until = -1.0

    def eff_speed(self):
        return (self.rules["tank_speed"]
                * (self.speed_mult if self.speed_mult > 1.0 else 1.0)
                * self.slow_mult * self.terrain_mult)

    def eff_fire_cd(self):
        return self.rules["fire_cooldown"] * self.fire_mult

    def eff_damage(self):
        return self.rules["bullet_damage"] * self.damage_mult

    def eff_bounces(self):
        return self.rules["bounce_base"] + self.bounce_bonus


class Bullet:
    __slots__ = ("x", "y", "vx", "vy", "owner", "team", "ttl", "damage", "bounces", "freeze", "pen")

    def __init__(self, x, y, vx, vy, owner, team, damage, bounces, freeze=False):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.owner = owner
        self.team = team
        self.ttl = BULLET_TTL
        self.damage = damage
        self.bounces = bounces
        self.freeze = bool(freeze)
        self.pen = 0


# ---------------- 地图 ----------------
MAX_TEAM = 10                 # 常规对局每队最多 10 台 → 最多 10v10
BIG_TEAM = 32                 # 大战场模式每队最多 32 台 → 32v32
SPAWN_ROWS = {1: [10], 2: [7, 13], 3: [5, 10, 15], 4: [4, 8, 12, 16]}


def _spawn_rows(n):
    """n 台坦克在出生侧的行位置（行号可为小数）。
    标准场地(20 行)且 1~4 台时用固定排布；其余按场地高度均匀铺开（行 2 ~ 高-3）。"""
    n = max(1, min(MAX_TEAM, int(n)))
    rows_n = _rows()
    if rows_n == 20 and n in SPAWN_ROWS:
        return SPAWN_ROWS[n]
    if n == 1:
        return [rows_n / 2.0 - 0.5]
    lo, hi = 2.0, float(rows_n - 3)
    return [lo + (hi - lo) * k / (n - 1) for k in range(n)]


def _spawn_layout(n):
    """多列出生布局（大战场用）：n>10 时每队最多 4 列 × ceil(n/4) 行，返回 (A tiles, B tiles)。"""
    n = max(11, int(n))
    rows_n, cols_n = _rows(), _cols()
    ncol = 4 if n > 16 else 2
    nrow = (n + ncol - 1) // ncol
    lo, hi = 2.0, float(rows_n - 3)
    rows = [lo + (hi - lo) * (k / (nrow - 1) if nrow > 1 else 0.5) for k in range(nrow)]
    a, b = [], []
    for k in range(n):
        r = min(rows_n - 2, max(1, int(rows[k % nrow] + 0.5)))
        c = 1 + (k // nrow)
        a.append((r, min(cols_n - 2, max(1, c))))
        b.append((r, min(cols_n - 2, max(1, cols_n - 1 - c))))
    return a, b


def spawn_points(n):
    """返回 (teamA 出生点列表, teamB 出生点列表)。n 为每队坦克数 1~32（>10 用多列布局）。"""
    n = max(1, min(BIG_TEAM, int(n)))
    if n > MAX_TEAM:
        at, bt = _spawn_layout(n)
        return ([(c * TILE + TILE / 2.0, r * TILE + TILE / 2.0) for r, c in at],
                [(c * TILE + TILE / 2.0, r * TILE + TILE / 2.0) for r, c in bt])
    rows = _spawn_rows(n)
    a = [(2 * TILE + TILE / 2.0, (r + 0.5) * TILE) for r in rows]
    b = [((_cols() - 3) * TILE + TILE / 2.0, (r + 0.5) * TILE) for r in rows]
    return a, b


def spawn_tiles(n):
    """出生点所在瓦片坐标 (row, col)。n 为每队坦克数 1~32。"""
    n = max(1, min(BIG_TEAM, int(n)))
    if n > MAX_TEAM:
        return _spawn_layout(n)
    rows = _spawn_rows(n)
    a = [(int(r + 0.5), 2) for r in rows]
    b = [(int(r + 0.5), _cols() - 3) for r in rows]
    return a, b


def _mirror(r, c):
    return _rows() - 1 - r, _cols() - 1 - c


def _clear_spawn(g, na, nb=None):
    if nb is None:
        nb = na
    for tiles in (spawn_tiles(na)[0], spawn_tiles(nb)[1]):
        for (r, c) in tiles:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    rr, cc = r + dr, c + dc
                    if 1 <= rr <= _rows() - 2 and 1 <= cc <= _cols() - 2:
                        g[rr][cc] = T_EMPTY


def _connected(g, na, nb=None):
    if nb is None:
        nb = na
    starts = spawn_tiles(na)[0] + spawn_tiles(nb)[1]
    if not starts:
        return True
    seen = set()
    stack = [starts[0]]
    seen.add(starts[0])
    while stack:
        r, c = stack.pop()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < _rows() and 0 <= nc < _cols() and (nr, nc) not in seen and g[nr][nc] in TILE_PASSABLE:
                seen.add((nr, nc))
                stack.append((nr, nc))
    return all(s in seen for s in starts)


def _fallback_map(g):
    """生成失败时的保底地图：简单的对称迷宫。"""
    for r in range(_rows()):
        for c in range(_cols()):
            g[r][c] = T_EMPTY
    for c in range(_cols()):
        g[0][c] = T_STEEL
        g[_rows() - 1][c] = T_STEEL
    for r in range(_rows()):
        g[r][0] = T_STEEL
        g[r][_cols() - 1] = T_STEEL
    for r in (6, 13):
        for c in range(5, 12):
            g[r][c] = T_BRICK
            mr, mc = _mirror(r, c)
            g[mr][mc] = T_BRICK
    for r in (4, 15):
        for c in (9, 10):
            g[r][c] = T_STEEL
    return g


def _place_patch(g, tile, rng, w=2, h=2):
    """在左半场随机找一块空地放 w×h 的瓦片块（并镜像）。成功返回 True。"""
    half = _cols() // 2
    for _ in range(30):
        r = rng.randint(2, _rows() - 2 - h)
        c = rng.randint(2, half - w)
        pts = [(r + dr, c + dc) for dr in range(h) for dc in range(w)]
        if any(rr < 1 or rr >= _rows() - 1 or cc < 1 or cc >= half for rr, cc in pts):
            continue
        if any(g[rr][cc] != T_EMPTY for rr, cc in pts):
            continue
        for rr, cc in pts:
            g[rr][cc] = tile
            mr, mc = _mirror(rr, cc)
            g[mr][mc] = tile
        return True
    return False


def _gen_steel_maze(rng, na, nb):
    """钢墙迷宫（钢墙数量拉满）：内部几乎全是钢墙，用生成树开出 1 格宽通道 + 少量环路/中庭。"""
    for attempt in range(120):
        g = [[T_STEEL] * _cols() for _ in range(_rows())]
        rooms = [(r, c) for r in range(1, _rows() - 1, 2) for c in range(1, _cols() - 1, 2)]
        if not rooms:
            break
        # 随机 DFS 生成树（房间格在奇数坐标，通道挖在中间格）
        start = rng.choice(rooms)
        seen = {start}
        stack = [start]
        while stack:
            r, c = stack[-1]
            nbrs = []
            for dr, dc in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                nr, nc = r + dr, c + dc
                if 1 <= nr < _rows() - 1 and 1 <= nc < _cols() - 1 and (nr, nc) not in seen:
                    nbrs.append((nr, nc, dr, dc))
            if not nbrs:
                stack.pop()
                continue
            nr, nc, dr, dc = rng.choice(nbrs)
            seen.add((nr, nc))
            stack.append((nr, nc))
            g[r][c] = T_EMPTY
            g[r + dr // 2][c + dc // 2] = T_EMPTY
            g[nr][nc] = T_EMPTY
        for (r, c) in rooms:
            g[r][c] = T_EMPTY
        # 随机多开几个缺口 → 环路，方便绕后
        for _ in range(max(4, int(len(rooms) * 0.16))):
            r = rng.randrange(1, _rows() - 1, 2)
            c = rng.randrange(1, _cols() - 1, 2)
            opts = []
            for dr, dc in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                nr, nc = r + dr, c + dc
                if 1 <= nr < _rows() - 1 and 1 <= nc < _cols() - 1:
                    opts.append((r + dr // 2, c + dc // 2))
            if opts:
                mr, mc = rng.choice(opts)
                g[mr][mc] = T_EMPTY
        # 中央小广场（交火区）
        cr, cc = (_rows() - 1) // 2, (_cols() - 1) // 2
        for rr in range(cr - 2, cr + 3):
            for c2 in range(cc - 2, cc + 3):
                if 1 <= rr < _rows() - 1 and 1 <= c2 < _cols() - 1 and rng.random() < 0.82:
                    g[rr][c2] = T_EMPTY
        _clear_spawn(g, na, nb)
        if _connected(g, na, nb):
            return g
    return _fallback_map([[T_EMPTY] * _cols() for _ in range(_rows())])


# 钢墙数量 → 场内（不含边框）钢墙目标格数（标准 30×20 场地）。
# 0=无；50≈旧标准；90/95=大量钢墙；100 走 _gen_steel_maze（纯钢墙迷宫，约 215 格）。
_STEEL_CURVE = [(0, 0), (25, 12), (50, 40), (75, 85), (90, 135), (95, 170), (100, 215)]


def _steel_target_cells(steel):
    s = max(0.0, min(100.0, float(steel)))
    if s <= 0:
        return 0.0
    for i in range(len(_STEEL_CURVE) - 1):
        x0, y0 = _STEEL_CURVE[i]
        x1, y1 = _STEEL_CURVE[i + 1]
        if s <= x1:
            return y0 + (y1 - y0) * (s - x0) / (x1 - x0)
    return float(_STEEL_CURVE[-1][1])


def _interior_steel(g):
    return sum(1 for r in range(1, _rows() - 1) for c in range(1, _cols() - 1)
               if g[r][c] == T_STEEL)


def _add_steel(g, rng, target_total):
    """在基础布局（砖/水/草）之上按目标格数追加钢墙块；中心对称、最多 2×2。"""
    target = max(0, int(target_total))
    rows, cols = _rows(), _cols()
    half = cols // 2
    placed = _interior_steel(g)
    if placed >= target:
        return
    cells = [(r, c) for r in range(2, rows - 2) for c in range(2, half)]
    shapes = [((1, 1), 3), ((2, 1), 3), ((1, 2), 3), ((2, 2), 2)]
    weights = [s[1] for s in shapes]
    for _ in range(160):
        if placed >= target:
            break
        rng.shuffle(cells)
        moved = False
        for (r, c) in cells:
            if placed >= target:
                break
            if g[r][c] != T_EMPTY:
                continue
            w, h = rng.choices([s[0] for s in shapes], weights=weights)[0]
            pts = [(r + dr, c + dc) for dr in range(h) for dc in range(w)]
            ok = True
            for rr, cc in pts:
                if rr < 1 or rr >= rows - 1 or cc < 1 or cc >= half:
                    ok = False
                    break
                if g[rr][cc] != T_EMPTY:
                    ok = False
                    break
                mr, mc = _mirror(rr, cc)
                if g[mr][mc] != T_EMPTY:
                    ok = False
                    break
            if not ok:
                continue
            for rr, cc in pts:
                g[rr][cc] = T_STEEL
                mr, mc = _mirror(rr, cc)
                g[mr][mc] = T_STEEL
            placed += 2 * len(pts)
            moved = True
        if not moved:
            break


def _terrain_at(terrain, x, y):
    if not terrain:
        return TERRAIN_NONE
    c = int(x // TILE)
    r = int(y // TILE)
    cols, rows = _cols(), _rows()
    if 0 <= r < rows and 0 <= c < cols:
        i = r * cols + c
        if 0 <= i < len(terrain):
            return terrain[i]
    return TERRAIN_NONE


def _terrain_speed(terrain, x, y):
    return TERRAIN_SPEED.get(_terrain_at(terrain, x, y), 1.0)


def gen_terrain(rng, grid, na, nb=None):
    """生成地形叠加层（0=无 / 1=泥沼 / 2=冰面 / 3=加速带），扁平的 cols*rows 数组。

    只落在地图初始的空地上（不改变 grid 可通行性、寻路与掩体），中心对称；
    避开出生区、不覆盖砖/钢/水/草。泥沼减速 0.62×、冰面 1.22×、加速带 1.55×。
    """
    cols, rows = _cols(), _rows()
    out = [TERRAIN_NONE] * (cols * rows)
    if na <= 0 or cols < 12 or rows < 10:
        return out
    if nb is None:
        nb = na
    area_scale = (cols * rows) / (30.0 * 20.0)
    targets = {
        TERRAIN_MUD: max(4, int(round(22 * area_scale))),
        TERRAIN_ICE: max(3, int(round(14 * area_scale))),
        TERRAIN_BOOST: max(2, int(round(10 * area_scale))),
    }
    spawn_zone = set()
    a_tiles, b_tiles = spawn_tiles(na)[0], spawn_tiles(nb)[1]
    for (sr, sc) in a_tiles + b_tiles:
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                spawn_zone.add((sr + dr, sc + dc))
    half = cols // 2
    occupied = set()
    for kind in (TERRAIN_MUD, TERRAIN_ICE, TERRAIN_BOOST):
        target = targets[kind]
        placed = 0
        for _ in range(160):
            if placed >= target:
                break
            r0 = rng.randint(2, rows - 3)
            c0 = rng.randint(2, max(2, half - 1))
            if (r0, c0) in occupied or (r0, c0) in spawn_zone or grid[r0][c0] != T_EMPTY:
                continue
            pts = [(r0, c0)]
            frontier = [(r0, c0)]
            want = rng.randint(2, 4)
            while len(pts) < want and frontier:
                pr, pc = frontier[rng.randrange(len(frontier))]
                opts = []
                dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
                rng.shuffle(dirs)
                for dr, dc in dirs:
                    rr, cc = pr + dr, pc + dc
                    if rr < 2 or rr > rows - 3 or cc < 2 or cc >= half:
                        continue
                    if (rr, cc) in occupied or (rr, cc) in spawn_zone:
                        continue
                    if (rr, cc) in pts or grid[rr][cc] != T_EMPTY:
                        continue
                    mr, mc = _mirror(rr, cc)
                    if (mr, mc) in occupied or (mr, mc) in spawn_zone:
                        continue
                    if grid[mr][mc] != T_EMPTY:
                        continue
                    opts.append((rr, cc))
                if not opts:
                    frontier.remove((pr, pc))
                    continue
                nxt = opts[rng.randrange(len(opts))]
                pts.append(nxt)
                frontier.append(nxt)
            if len(pts) < 2:
                continue
            for rr, cc in pts:
                out[rr * cols + cc] = kind
                occupied.add((rr, cc))
                mr, mc = _mirror(rr, cc)
                out[mr * cols + mc] = kind
                occupied.add((mr, mc))
            placed += 2 * len(pts)
    return out


def gen_map(rng, n_per_team=1, n_b=None, steel=50):
    """生成 180° 中心对称的迷宫地图。保证出生点连通。
    每队数量越大，障碍越少（5 台以上变成开阔的大战场）。
    steel: 钢墙数量 0~100；0=无钢墙（只留边框），50=标准，90/95=大量钢墙（仍保留砖/水/草），
    仅 100=拉满（整场纯钢墙迷宫）。钢墙按平滑曲线追加，不再在 95 处突变。
    """
    na = max(1, min(BIG_TEAM, int(n_per_team)))
    nb = na if n_b is None else max(1, min(BIG_TEAM, int(n_b)))
    n = max(na, nb)
    big = n > MAX_TEAM
    steel = max(0, min(100, int(round(float(steel or 0)))))
    if steel >= 100:
        return _gen_steel_maze(rng, na, nb)
    if big:
        target_lo, target_hi = 10, 14
    elif n <= 4:
        target_lo, target_hi = 20, 28
    elif n <= 7:
        target_lo, target_hi = 12, 18
    else:
        target_lo, target_hi = 7, 12
    if _cols() >= 60 and not big:
        # 大图留出侧翼通道，同时提供足够的掩体来截断远射。
        target_lo, target_hi = (13, 17) if n >= 5 else (16, 21)
    area_scale = (_cols() * _rows()) / (30.0 * 20.0)
    if big:
        area_scale = min(6.0, area_scale)      # 大战场：密度封顶，保持开阔 + 掩体
    target_lo = max(4, int(round(target_lo * area_scale)))
    target_hi = max(target_lo + 2, int(round(target_hi * area_scale)))
    for attempt in range(300):
        g = [[T_EMPTY] * _cols() for _ in range(_rows())]
        for c in range(_cols()):
            g[0][c] = T_STEEL
            g[_rows() - 1][c] = T_STEEL
        for r in range(_rows()):
            g[r][0] = T_STEEL
            g[r][_cols() - 1] = T_STEEL

        half = _cols() // 2
        cells = [(r, c) for r in range(2, _rows() - 2) for c in range(2, half)]
        rng.shuffle(cells)
        target = rng.randint(target_lo, target_hi)
        placed = 0
        for (r, c) in cells:
            if placed >= target:
                break
            if g[r][c] != T_EMPTY:
                continue
            # 砖/水/草走基础布局；钢墙按 steel 曲线单独追加（见 _add_steel），保证 90/95 平滑变密。
            kind = rng.choices(["bh", "bv", "steel", "water", "grass"],
                               weights=[30, 30, 0, 10, 16])[0]
            pts = []
            if kind == "bh":
                ln = rng.randint(2, 4)
                pts = [(r, c + k) for k in range(ln)]
            elif kind == "bv":
                ln = rng.randint(2, 4)
                pts = [(r + k, c) for k in range(ln)]
            elif kind == "steel":
                w = rng.choice([1, 2])
                h = rng.choice([1, 2])
                pts = [(r + dr, c + dc) for dr in range(h) for dc in range(w)]
            elif kind == "water":
                pts = [(r + dr, c + dc) for dr in range(2) for dc in range(2)]
            else:
                pts = [(r + dr, c + dc) for dr in range(2) for dc in range(2)]
            if not pts:
                continue
            if any(rr >= _rows() - 2 or cc >= half for rr, cc in pts):
                continue
            if any(g[rr][cc] != T_EMPTY for rr, cc in pts):
                continue
            tile = {"bh": T_BRICK, "bv": T_BRICK, "steel": T_STEEL,
                    "water": T_WATER, "grass": T_GRASS}[kind]
            for rr, cc in pts:
                g[rr][cc] = tile
                mr, mc = _mirror(rr, cc)
                g[mr][mc] = tile
            placed += 1

        if steel > 0:
            _add_steel(g, rng, int(round(_steel_target_cells(steel) * area_scale)))

        _clear_spawn(g, na, nb)

        if n >= 5:
            # 大战场保证有草丛（伏击）和水（绕路），别让地图太素
            for _ in range(8):
                if sum(1 for row in g for v in row if v == T_GRASS) >= 8:
                    break
                _place_patch(g, T_GRASS, rng, 2, 2)
            for _ in range(6):
                if sum(1 for row in g for v in row if v == T_WATER) >= 4:
                    break
                _place_patch(g, T_WATER, rng, 2, 2)

        if _connected(g, na, nb):
            return g
    return _fallback_map([[T_EMPTY] * _cols() for _ in range(_rows())])


def grid_rects(grid):
    """把砖/钢瓦片合并成矩形（兼容旧的 walls 字段）。"""
    out = []
    for r in range(_rows()):
        c = 0
        while c < _cols():
            t = grid[r][c]
            if t in TILE_BLOCKS_BULLET:
                c0 = c
                while c < _cols() and grid[r][c] == t:
                    c += 1
                out.append({"x": c0 * TILE, "y": r * TILE,
                            "w": (c - c0) * TILE, "h": TILE})
            else:
                c += 1
    return out


def grid_flat(grid):
    return [v for row in grid for v in row]


# ---------------- 碰撞 ----------------
def _resolve_tank_grid(x, y, r, grid):
    """圆形坦克 vs 网格障碍（砖/钢/水）。"""
    cols, rows = _dims()
    aw = cols * TILE
    ah = rows * TILE
    for _ in range(2):
        c0 = int((x - r) // TILE)
        c1 = int((x + r) // TILE)
        r0 = int((y - r) // TILE)
        r1 = int((y + r) // TILE)
        for rr in range(r0, r1 + 1):
            for cc in range(c0, c1 + 1):
                if rr < 0 or rr >= rows or cc < 0 or cc >= cols:
                    continue
                if grid[rr][cc] not in (T_BRICK, T_STEEL, T_WATER):
                    continue
                rx = cc * TILE
                ry = rr * TILE
                nx = min(max(x, rx), rx + TILE)
                ny = min(max(y, ry), ry + TILE)
                dx = x - nx
                dy = y - ny
                d2 = dx * dx + dy * dy
                if d2 >= r * r - 1e-9:
                    continue
                if d2 > 1e-9:
                    d = math.sqrt(d2)
                    push = r - d
                    x += dx / d * push
                    y += dy / d * push
                else:
                    l = x - rx
                    rt = rx + TILE - x
                    t = y - ry
                    bt = ry + TILE - y
                    m = min(l, rt, t, bt)
                    if m == l:
                        x = rx - r
                    elif m == rt:
                        x = rx + TILE + r
                    elif m == t:
                        y = ry - r
                    else:
                        y = ry + TILE + r
    x = min(max(x, r), aw - r)
    y = min(max(y, r), ah - r)
    return x, y


def _separate_tanks(tanks, grid):
    n = len(tanks)
    for i in range(n):
        a = tanks[i]
        if not a.alive:
            continue
        for j in range(i + 1, n):
            b = tanks[j]
            if not b.alive:
                continue
            dx = b.x - a.x
            dy = b.y - a.y
            d = math.hypot(dx, dy)
            md = TANK_RADIUS * 2.0
            if d < md and d > 1e-6:
                push = (md - d) * 0.5
                ux, uy = dx / d, dy / d
                a.x -= ux * push
                a.y -= uy * push
                b.x += ux * push
                b.y += uy * push
                a.x, a.y = _resolve_tank_grid(a.x, a.y, TANK_RADIUS, grid)
                b.x, b.y = _resolve_tank_grid(b.x, b.y, TANK_RADIUS, grid)


def _turn_toward(cur, target, max_step):
    d = (target - cur + 180.0) % 360.0 - 180.0
    if abs(d) <= max_step:
        return target % 360.0
    return (cur + (max_step if d > 0 else -max_step)) % 360.0


def _tile_at(grid, x, y):
    c = int(x // TILE)
    r = int(y // TILE)
    cols, rows = _dims()
    if 0 <= r < rows and 0 <= c < cols:
        return grid[r][c]
    return T_STEEL


# ---------------- 状态快照 ----------------
def _tank_dict(t, t_now=None):
    # 直接给原始浮点值（不再 round）：数值更准，也省掉每帧几十次 round 调用
    return {
        "idx": t.idx, "team": t.team, "slot": t.slot, "bot_id": t.bot_id,
        "x": t.x, "y": t.y,
        "vx": t.vx, "vy": t.vy,
        "angle": t.angle, "turret": t.turret,
        "hp": t.hp, "max_hp": TANK_HP, "alive": t.alive,
        "cooldown": t.cooldown,
        "speed": t.eff_speed(),
        "fire_cd": t.eff_fire_cd(),
        "damage": t.eff_damage(),
        "bounce": t.eff_bounces(),
        "shield": t.shield,
        "is_player": t.is_player,
    }


def _bullet_dict(b):
    return {
        "x": b.x, "y": b.y,
        "vx": b.vx, "vy": b.vy,
        "owner": b.owner, "team": b.team,
        "ttl": b.ttl, "damage": b.damage,
        "bounces": b.bounces,
    }


def _powerup_dict(p):
    return {"id": p["id"], "x": p["x"], "y": p["y"],
            "type": p["type"], "ttl": p["ttl"]}


def _cell_center(r, c):
    return c * TILE + TILE / 2.0, r * TILE + TILE / 2.0


# ---------------- 加载 AI ----------------
def _pick_color(i):
    return PALETTE[i % len(PALETTE)]


_KIT_MTIME = [0.0]


def _maybe_reload_kit():
    """tankkit.py 被改过就自动热重载，省得重启服务。"""
    try:
        import tankkit
        p = getattr(tankkit, "__file__", None)
        if not p or not os.path.isfile(p):
            return
        m = os.path.getmtime(p)
        if _KIT_MTIME[0] == 0.0:
            _KIT_MTIME[0] = m
            return
        if m != _KIT_MTIME[0]:
            importlib.reload(tankkit)
            _KIT_MTIME[0] = m
    except Exception:
        pass


def load_bot(path, index=0):
    _maybe_reload_kit()
    stem = os.path.splitext(os.path.basename(path))[0]
    meta = {
        "id": stem, "file": os.path.basename(path),
        "name": stem, "tag": "", "desc": "", "color": _pick_color(index),
        "cls": None, "func": None, "ok": True, "error": "", "train": False,
    }
    try:
        mod_name = "tankbot_%d_%s" % (int(time.time() * 1000) % 100000, abs(hash(stem)) % 100000)
        spec = importlib.util.spec_from_file_location(mod_name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as exc:  # noqa
        meta["ok"] = False
        meta["tag"] = "加载失败"
        meta["error"] = "%s: %s" % (type(exc).__name__, exc)
        return meta

    for key in ("NAME", "TAG", "DESC", "COLOR"):
        val = getattr(mod, key, None)
        if isinstance(val, str) and val.strip():
            meta[key.lower()] = val.strip()
    # 训练人机：不进循环赛 / 随机阵容，界面单独分组
    meta["train"] = bool(getattr(mod, "TRAIN", False)) or meta.get("tag", "") == "训练"

    cls = getattr(mod, "TankAI", None)
    func = getattr(mod, "decide", None)
    if isinstance(cls, type):
        meta["cls"] = cls
    elif callable(func):
        meta["func"] = func
    else:
        meta["ok"] = False
        meta["tag"] = "缺少接口"
        meta["error"] = "需要 class TankAI 或 def decide(state)"
    return meta


# ---------------- 段位（ranks.json） ----------------
_RANKS = {"mtime": 0.0, "tiers": [], "bots": {}, "note": ""}
_RANKS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ranks.json")


def protect_peak(bots, previous):
    """普通评级不得授予或撤销选拔席位。"""
    winners = [n for n,t in previous.items() if t == "巅峰" and n in bots][:3]
    for name, tier in bots.items():
        if name in winners:
            bots[name] = "巅峰"
        elif tier == "巅峰":
            bots[name] = "王者"


def rank_config():
    """读取 ranks.json（按 mtime 缓存；改完刷新页面即可生效）。"""
    try:
        m = os.path.getmtime(_RANKS_PATH)
        if m != _RANKS["mtime"]:
            with open(_RANKS_PATH, encoding="utf-8") as f:
                data = json.load(f)
            protect_peak(data["bots"], data["bots"])
            _RANKS.update(mtime=m, tiers=data.get("tiers", []),
                          bots=data.get("bots", {}), note=data.get("_note", ""))
    except Exception:
        pass
    return _RANKS


def list_bots(bots_dir):
    out = []
    if not os.path.isdir(bots_dir):
        return out
    ranks = rank_config()["bots"]
    i = 0
    for fn in sorted(os.listdir(bots_dir)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        m = load_bot(os.path.join(bots_dir, fn), i)
        i += 1
        out.append({
            "id": m["id"], "name": m["name"], "tag": m["tag"], "desc": m["desc"],
            "color": m["color"], "ok": m["ok"], "error": m["error"],
            "train": m.get("train", False),
            "rank": ranks.get(m["id"], ""),
        })
    return out


def get_bot(bots_dir, bot_id):
    if not bot_id:
        return None
    for fn in os.listdir(bots_dir):
        if fn.endswith(".py") and os.path.splitext(fn)[0] == bot_id:
            return load_bot(os.path.join(bots_dir, fn))
    return None


class BotRunner:
    def __init__(self, meta):
        self.meta = meta
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self._inst = None

    def reset(self):
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self._inst = None
        cls = self.meta.get("cls")
        if cls is not None:
            try:
                self._inst = cls()
            except Exception:
                self._inst = None
                self.errors += 1

    def decide(self, state):
        t0 = time.perf_counter()
        out = None
        try:
            if self._inst is not None:
                out = self._inst.decide(state)
            elif self.meta.get("func") is not None:
                out = self.meta["func"](state)
        except Exception:
            self.errors += 1
            out = None
        dt = (time.perf_counter() - t0) * 1000.0
        self.calls += 1
        self.total_ms += dt
        if dt > self.max_ms:
            self.max_ms = dt
        return out


class PlayerRunner:
    """玩家实时操控（由外部写入 input / skill_queue / train_cmds）。"""
    meta = {"id": "player", "name": "玩家", "tag": "玩家", "desc": "手动操控",
            "color": "#ffd166", "cls": None, "func": None, "ok": True, "error": ""}

    def __init__(self):
        self.input = {"mx": 0.0, "my": 0.0, "aim": None, "fire": False}
        self.skill_queue = deque(maxlen=8)
        self.train_cmds = deque(maxlen=8)
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self._inst = None

    def push_skill(self, key):
        if key in (0, 1, 2):
            self.skill_queue.append(int(key))

    def push_train_cmd(self, cmd):
        if cmd:
            self.train_cmds.append(str(cmd))

    def reset(self):
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self.skill_queue.clear()
        self.train_cmds.clear()

    def decide(self, state):
        inp = self.input
        aim = inp.get("aim")
        if aim is None:
            aim = state["me"]["turret"]
        sk = self.skill_queue.popleft() if self.skill_queue else inp.pop("skill", None)
        return {"move": [float(inp.get("mx", 0.0)), float(inp.get("my", 0.0))],
                "aim": aim, "fire": bool(inp.get("fire")), "skill": sk}


TRAINING_PLAYER_SPAWN = (180.0, 320.0)
TRAINING_DUMMY_SPAWNS = {
    1: [(500, 320)],
    2: [(490, 250), (490, 390)],
    3: [(470, 230), (560, 320), (470, 410)],
    5: [(480, 170), (560, 250), (640, 320), (560, 390), (480, 470)],
}


def _training_grid(cols, rows):
    """木桩靶场：30×20 空地 + 钢墙边框，干净、方便对比伤害。"""
    g = [[T_EMPTY] * cols for _ in range(rows)]
    for c in range(cols):
        g[0][c] = T_STEEL
        g[rows - 1][c] = T_STEEL
    for r in range(rows):
        g[r][0] = T_STEEL
        g[r][cols - 1] = T_STEEL
    return g


def _training_spawns(n_b):
    pts = TRAINING_DUMMY_SPAWNS.get(n_b)
    if pts is None:
        base = TRAINING_DUMMY_SPAWNS[5]
        pts = [base[i % len(base)] for i in range(n_b)]
    return [(float(x), float(y)) for x, y in pts[:max(0, n_b)]]


class DummyRunner:
    """训练木桩：不移动、不开火、不放技能、不拾取道具；由 training 分支负责血量与重生。"""
    meta = {"id": "dummy", "name": "木桩", "tag": "训练靶", "desc": "站桩不还手",
            "color": "#c9a37a", "cls": None, "func": None, "ok": True, "error": "",
            "dummy": True}

    def __init__(self, slot=0, name=None, color=None):
        self.meta = dict(DummyRunner.meta)
        self.meta["slot"] = slot
        self.meta["name"] = name or ("木桩 %d" % (slot + 1))
        if color:
            self.meta["color"] = color
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.max_ms = 0.0

    def reset(self):
        pass

    def decide(self, state):
        return {}


# ---------------- 对局辅助（弹道 / 移动 / 结算） ----------------
def _bullet_spawn_pos(tk, rad_angle, grid):
    """计算炮口出弹坐标；贴墙开火时防止子弹直接生成在墙体内部。"""
    ca, sa = math.cos(rad_angle), math.sin(rad_angle)
    bx = tk.x + ca * (TANK_RADIUS + 7.0)
    by = tk.y + sa * (TANK_RADIUS + 7.0)
    if _tile_at(grid, bx, by) in TILE_BLOCKS_BULLET:
        bx = tk.x + ca * (TANK_RADIUS - 1.0)
        by = tk.y + sa * (TANK_RADIUS - 1.0)
    return bx, by


def _seg_hits_circle(x0, y0, x1, y1, cx, cy, rad):
    """线段 (x0,y0)->(x1,y1) 是否与圆 (cx,cy,rad) 相交（防高速炮弹穿透）。"""
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return (cx - x0) ** 2 + (cy - y0) ** 2 <= rad * rad
    t = max(0.0, min(1.0, ((cx - x0) * dx + (cy - y0) * dy) / l2))
    px, py = x0 + dx * t, y0 + dy * t
    return (cx - px) ** 2 + (cy - py) ** 2 <= rad * rad


def _apply_training_commands(runners, tanks, battle, training, dummy_indices, dummy_spawn, respawn_at, train_hp):
    """处理木桩靶场实时控制指令（满能量 / 切换移动靶 / 重置木桩血量）。"""
    for r in runners:
        if not isinstance(r, PlayerRunner):
            continue
        while r.train_cmds:
            cmd = r.train_cmds.popleft()
            if cmd == "full_energy":
                for tk in tanks:
                    if tk.is_player and hasattr(tk, "energy"):
                        tk.energy = 100.0
                        tk.cd = [0.0, 0.0, 0.0]
            elif cmd == "toggle_moving":
                training["moving"] = not bool(training.get("moving", False))
            elif cmd == "heal_dummies":
                for di in dummy_indices:
                    tk = tanks[di]
                    sx, sy = dummy_spawn[di]
                    tk.alive = True
                    tk.hp = tk.cap = train_hp
                    tk.x, tk.y = sx, sy
                    tk.shield = 0.0
                    if battle:
                        u = battle.tanks[di]
                        u.alive = True
                        u.hp = u.cap = train_hp
                        u.guard = u.shield = 0.0
                        u.buff = {}
                    respawn_at.pop(di, None)


def _step_tanks_movement(tanks, outs, team_focus, grid, tactical, battle, training, dummy_indices, dummy_spawn, t):
    """应用本 tick 的集火、炮塔转向、移动、坦克分离与靶场木桩定位。"""
    for i, tk in enumerate(tanks):
        if not tk.alive:
            continue
        prev_x, prev_y = tk.vx, tk.vy
        tk.vx = 0.0
        tk.vy = 0.0
        out = outs[i]
        if not isinstance(out, dict):
            continue
        if "focus" in out:
            fv = out.get("focus")
            if fv is None or (isinstance(fv, (int, float)) and int(fv) < 0):
                team_focus[tk.team] = None
            else:
                try:
                    fi = int(fv)
                except Exception:
                    fi = -1
                if 0 <= fi < len(tanks) and tanks[fi].alive and tanks[fi].team != tk.team:
                    team_focus[tk.team] = fi
        aim = out.get("aim")
        if aim is not None:
            try:
                tk.turret = _turn_toward(
                    tk.turret, float(aim),
                    TURRET_TURN * DT * (.45 if battle and "炮塔" in tk.buff else 1),
                )
            except Exception:
                pass
        mv = out.get("move")
        if isinstance(mv, (list, tuple)) and len(mv) >= 2:
            try:
                dx, dy = float(mv[0]), float(mv[1])
            except Exception:
                dx = dy = 0.0
            if tactical:
                speed = tk.eff_speed()
                norm = max(1, math.hypot(dx, dy))
                ax, ay = dx / norm - prev_x / speed, dy / norm - prev_y / speed
                step = min(1, 9 * DT / max(1e-9, math.hypot(ax, ay)))
                dx, dy = prev_x / speed + ax * step, prev_y / speed + ay * step
            L = math.hypot(dx, dy)
            if L > 1e-9:
                scale = min(1.0, L) / L
                spd = tk.eff_speed()
                nx = tk.x + dx * scale * spd * DT
                ny = tk.y + dy * scale * spd * DT
                nx, ny = _resolve_tank_grid(nx, ny, TANK_RADIUS, grid)
                tk.vx = (nx - tk.x) / DT
                tk.vy = (ny - tk.y) / DT
                tk.x, tk.y = nx, ny
                if math.hypot(tk.vx, tk.vy) > 4.0:
                    direction = math.degrees(math.atan2(tk.vy, tk.vx)) % 360.0
                    if tactical:
                        if abs((direction - tk.angle + 180) % 360 - 180) > 100:
                            direction = (direction + 180) % 360
                        tk.angle = _turn_toward(tk.angle, direction, 255 * DT)
                    else:
                        tk.angle = direction

    _separate_tanks(tanks, grid)
    if training is not None:
        moving = bool(training.get("moving", False))
        for k_idx, i in enumerate(dummy_indices):
            tk = tanks[i]
            if tk.alive:
                sx, sy = dummy_spawn[i]
                if moving:
                    amp = min(115.0, max(50.0, (_ah() * 0.5) - abs(sy - _ah() * 0.5) - 48.0))
                    phase = t * 1.45 + k_idx * 1.7
                    ty = max(56.0, min(_ah() - 56.0, sy + math.sin(phase) * amp))
                    tk.vy = (ty - tk.y) / DT
                    tk.vx = 0.0
                    tk.x, tk.y = sx, ty
                else:
                    tk.x, tk.y = sx, sy
                    tk.vx = tk.vy = 0.0
                tk.angle = 180.0
                tk.turret = 180.0


def _step_tanks_firing(tanks, outs, bullets, grid, battle, tick, t, add_event):
    """处理坦克冷却、增益过期、联合作战技能释放与开火。"""
    for tk in tanks:
        if tk.cooldown > 0.0:
            tk.cooldown = max(0.0, tk.cooldown - DT)
        if tk.speed_until > 0 and t >= tk.speed_until:
            tk.speed_mult = 1.0
            tk.speed_until = -1.0
        if tk.fire_until > 0 and t >= tk.fire_until:
            tk.fire_mult = 1.0
            tk.fire_until = -1.0
        if tk.damage_until > 0 and t >= tk.damage_until:
            tk.damage_mult = 1.0
            tk.damage_until = -1.0
        if tk.bounce_until > 0 and t >= tk.bounce_until:
            tk.bounce_bonus = 0
            tk.bounce_until = -1.0

    if battle:
        for tk, order in zip(tanks, outs):
            if tk.alive and order:
                sk = order.get("skill")
                if sk in (0, 1, 2):
                    cd_before = tk.cd[sk]
                    hp_before = [u.hp for u in tanks]
                    battle.skill(tk, sk, bullets, Bullet)
                    if tk.cd[sk] != cd_before or (sk == 2 and tk.energy == 0):
                        from armor import CHASSIS
                        sname = CHASSIS[tk.kit][10 + sk]
                        add_event(tick, type="cast", who=tk.idx, team=tk.team,
                                  name=sname, key=sk, x=round(tk.x, 1), y=round(tk.y, 1))
                        for u, h0 in zip(tanks, hp_before):
                            dh = u.hp - h0
                            if dh >= 1.0:
                                add_event(tick, type="heal", who=u.idx, by=tk.idx,
                                          x=round(u.x, 1), y=round(u.y, 1), amt=round(dh, 1))

    for i, tk in enumerate(tanks):
        if not tk.alive:
            continue
        out = outs[i]
        if not isinstance(out, dict) or not out.get("fire") or tk.cooldown > 1e-9:
            continue
        spread = t < tk.spread_until
        angles = (tk.turret - 12.0, tk.turret, tk.turret + 12.0) if spread else (tk.turret,)
        dmg = tk.eff_damage() * (0.65 if spread else 1.0)
        freezing = t < tk.freeze_until
        speed = tk.rules["bullet_speed"]
        kit_name = getattr(tk, "kit", "")
        if battle:
            tk.reveal = t + 1.5
            if kit_name == "双星" and not spread:
                angles = (tk.turret - 1.5, tk.turret + 1.5)
            if "猎" in tk.buff:
                dmg *= 1.4
            if "震" in tk.buff:
                dmg *= 1.6
                freezing = True
            if "穿" in tk.buff and "猎" not in tk.buff:
                dmg *= 1.2
        for ang in angles:
            a = math.radians(ang)
            bx, by = _bullet_spawn_pos(tk, a, grid)
            shell = Bullet(bx, by, math.cos(a) * speed, math.sin(a) * speed,
                           i, tk.team, dmg, tk.eff_bounces(), freeze=freezing)
            shell.ttl = tk.rules["bullet_ttl"]
            if battle:
                shell.pen = 1 if "穿" in tk.buff else tk.pen
            bullets.append(shell)
            add_event(tick, type="fire", who=i, team=tk.team, kit=kit_name,
                      x=round(bx, 1), y=round(by, 1), a=round(ang, 1))
        tk.cooldown = tk.eff_fire_cd()
        if battle:
            tk.cooldown *= (.56 if "急" in tk.buff else 1) * (1.5 if "弹架" in tk.buff else 1)
        tk.shots += len(angles)


def _step_bullets(bullets, tanks, grid, battle, team_focus, record, grid_changes,
                  respawn_on, respawn_at, training, train_max_hit, tick, t, add_event):
    """推进子弹（砖墙破坏 / 钢墙反弹 / 线段扫掠命中判定），返回 (alive_bullets, grid_delta, train_max_hit)。"""
    alive_bullets = []
    grid_delta = 0
    hit_r = TANK_RADIUS + BULLET_RADIUS
    for b in bullets:
        b.ttl -= DT
        if b.ttl <= 0.0:
            continue
        dead = False
        old_x, old_y = b.x, b.y
        nx = b.x + b.vx * DT
        ny = b.y + b.vy * DT

        tx = _tile_at(grid, nx, b.y)
        if tx in TILE_BLOCKS_BULLET:
            if tx == T_BRICK:
                grid[int(b.y // TILE)][int(nx // TILE)] = T_EMPTY
                grid_delta += 1
                if record:
                    grid_changes.append({"t": tick, "r": int(b.y // TILE), "c": int(nx // TILE)})
                add_event(tick, type="brick", x=round(nx, 1), y=round(b.y, 1))
                dead = True
            elif b.bounces > 0:
                b.vx = -b.vx
                b.bounces -= 1
                add_event(tick, type="bounce", x=round(b.x, 1), y=round(b.y, 1))
            else:
                dead = True
                add_event(tick, type="wall", x=round(nx, 1), y=round(b.y, 1))
        else:
            b.x = nx
        if dead:
            continue

        ty = _tile_at(grid, b.x, ny)
        if ty in TILE_BLOCKS_BULLET:
            if ty == T_BRICK:
                grid[int(ny // TILE)][int(b.x // TILE)] = T_EMPTY
                grid_delta += 1
                if record:
                    grid_changes.append({"t": tick, "r": int(ny // TILE), "c": int(b.x // TILE)})
                add_event(tick, type="brick", x=round(b.x, 1), y=round(ny, 1))
                dead = True
            elif b.bounces > 0:
                b.vy = -b.vy
                b.bounces -= 1
                add_event(tick, type="bounce", x=round(b.x, 1), y=round(b.y, 1))
            else:
                dead = True
                add_event(tick, type="wall", x=round(b.x, 1), y=round(ny, 1))
        else:
            b.y = ny
        if dead or b.x < 0 or b.x > _aw() or b.y < 0 or b.y > _ah():
            continue

        hit_tank = None
        for j, tgt in enumerate(tanks):
            if not tgt.alive or tgt.team == b.team:
                continue
            if _seg_hits_circle(old_x, old_y, b.x, b.y, tgt.x, tgt.y, hit_r):
                hit_tank = j
                break
        if hit_tank is not None:
            tgt = tanks[hit_tank]
            owner = tanks[b.owner]
            if t < tgt.inv_until:
                add_event(tick, type="hit", who=hit_tank, by=b.owner,
                          x=round(b.x, 1), y=round(b.y, 1), inv=1)
                continue
            tgt._last_hit_meta = None
            dmg = battle.hit(b, owner, tgt) if battle else b.damage
            meta_h = getattr(tgt, "_last_hit_meta", None) or {}
            guard_blk = float(meta_h.get("guard", 0.0))
            absorbed = 0.0
            if tgt.shield > 0:
                absorbed = min(tgt.shield, dmg)
                tgt.shield -= absorbed
                dmg -= absorbed
            if dmg > 0:
                tgt.hp = max(0.0, tgt.hp - dmg)
                owner.damage += dmg
                owner.hits += 1
                if training is not None and owner.is_player and getattr(tgt, "is_dummy", False):
                    train_max_hit = max(train_max_hit, dmg)
            if b.freeze and tgt.alive:
                tgt.slow_mult = 0.55
                tgt.slow_until = t + 2.5
            ev_kw = {}
            if b.freeze:
                ev_kw["freeze"] = 1
            if meta_h.get("crit"):
                ev_kw["crit"] = 1
            if meta_h.get("pierce"):
                ev_kw["pierce"] = 1
            if absorbed + guard_blk > 0.5:
                ev_kw["shielded"] = round(absorbed + guard_blk, 1)
            add_event(tick, type="hit", who=hit_tank, by=b.owner,
                      x=round(b.x, 1), y=round(b.y, 1), dmg=round(dmg, 1), **ev_kw)
            if tgt.hp <= 0.0 and tgt.alive:
                tgt.alive = False
                owner.kills += 1
                if battle is not None and hasattr(battle, "on_kill"):
                    battle.on_kill(owner, tgt, t)
                add_event(tick, type="death", who=hit_tank, by=owner.idx,
                          team=tgt.team, killer_team=owner.team,
                          x=round(tgt.x, 1), y=round(tgt.y, 1))
                if respawn_on:
                    respawn_at[hit_tank] = t + respawn_on
                for tm in (0, 1):
                    if team_focus[tm] == hit_tank:
                        team_focus[tm] = None
            continue
        alive_bullets.append(b)
    return alive_bullets, grid_delta, train_max_hit


def _step_respawns(tanks, battle, training, dummy_indices, dummy_spawn, train_hp, train_respawn,
                   respawn_on, respawn_at, home_spawn, last_action, tick, t, add_event):
    """处理木桩靶场重生与大战场无限增援。"""
    if training is not None:
        for i in dummy_indices:
            tk = tanks[i]
            if not tk.alive:
                due = respawn_at.get(i)
                if due is None:
                    respawn_at[i] = t + train_respawn
                elif t >= due:
                    sx, sy = dummy_spawn[i]
                    tk.alive = True
                    tk.hp = tk.cap = train_hp
                    tk.x, tk.y = sx, sy
                    tk.vx = tk.vy = 0.0
                    tk.angle = tk.turret = 180.0
                    tk.shield = tk.cooldown = tk.reveal = 0.0
                    tk.slow_mult = 1.0
                    tk.slow_until = -1.0
                    tk.buff = {}
                    if battle:
                        u = battle.tanks[i]
                        u.alive = True
                        u.hp = u.cap = train_hp
                        u.shield = u.guard = u.energy = 0.0
                        u.buff = {}
                        u.cd = [0.0, 0.0, 0.0]
                        u.slow_mult = 1.0
                        u.slow_until = -1.0
                        u.cargo = u.bank = u.extract = 0
                    respawn_at.pop(i, None)
                    add_event(tick, type="respawn", who=i, x=round(sx, 1), y=round(sy, 1))
            else:
                respawn_at.pop(i, None)

    if respawn_on and respawn_at:
        for i2, due in list(respawn_at.items()):
            if t < due:
                continue
            tk2 = tanks[i2]
            sx, sy = home_spawn[i2]
            tk2.alive = True
            tk2.hp = tk2.rules.get("tank_hp", TANK_HP)
            tk2.x, tk2.y = sx, sy
            tk2.vx = tk2.vy = 0.0
            tk2.angle = 0.0 if tk2.team == 0 else 180.0
            tk2.turret = tk2.angle
            tk2.shield = tk2.cooldown = 0.0
            tk2.speed_mult = tk2.fire_mult = tk2.damage_mult = tk2.terrain_mult = tk2.slow_mult = 1.0
            tk2.speed_until = tk2.fire_until = tk2.damage_until = tk2.bounce_until = -1.0
            tk2.bounce_bonus = 0
            tk2.slow_until = tk2.spread_until = tk2.freeze_until = tk2.inv_until = tk2.magnet_until = -1.0
            respawn_at.pop(i2, None)
            last_action.pop(i2, None)
            add_event(tick, type="respawn", who=i2, x=round(sx, 1), y=round(sy, 1))


def _resolve_match_result(tanks, battle, training, respawn_on):
    """计算对局胜负与结束原因。"""
    a_alive = any(tk.alive for tk in tanks if tk.team == 0)
    b_alive = any(tk.alive for tk in tanks if tk.team == 1)
    hp_a = round(sum(tk.hp for tk in tanks if tk.team == 0), 1)
    hp_b = round(sum(tk.hp for tk in tanks if tk.team == 1), 1)
    kills_a = sum(tk.kills for tk in tanks if tk.team == 0)
    kills_b = sum(tk.kills for tk in tanks if tk.team == 1)

    if respawn_on:
        winner = (0 if kills_a > kills_b else 1 if kills_b > kills_a else
                  (0 if hp_a > hp_b + 1e-9 else 1 if hp_b > hp_a + 1e-9 else None))
        reason = "big"
    elif not a_alive and not b_alive:
        winner, reason = None, "double_ko"
    elif not b_alive:
        winner, reason = 0, "kill"
    elif not a_alive:
        winner, reason = 1, "kill"
    elif battle is not None and getattr(battle, "bounty_on", False):
        wa, wb = getattr(battle, "war_score", [0, 0])
        if wa > wb + 1e-9:
            winner, reason = 0, "timeout"
        elif wb > wa + 1e-9:
            winner, reason = 1, "timeout"
        elif hp_a > hp_b + 1e-9:
            winner, reason = 0, "timeout"
        elif hp_b > hp_a + 1e-9:
            winner, reason = 1, "timeout"
        else:
            winner, reason = None, "timeout"
    elif hp_a > hp_b + 1e-9:
        winner, reason = 0, "timeout"
    elif hp_b > hp_a + 1e-9:
        winner, reason = 1, "timeout"
    else:
        winner, reason = None, "timeout"

    if battle and battle.mode != "歼灭":
        if battle.mode == "搜打撤" or battle.done or (a_alive and b_alive and battle.mode == "三点争夺"):
            x, y = battle.score
            winner, reason = (0 if x > y else 1 if y > x else None), battle.mode
    if training is not None:
        winner, reason = None, "training"
    return winner, reason, hp_a, hp_b, kills_a, kills_b


# ---------------- 对局 ----------------
def run_match(team_a, team_b, seed=0, record=True, time_limit=MATCH_TIME,
              powerups=True, on_tick=None, pace=False, stop_event=None,
              size="medium", on_batch=None, tactical=False, steel=50, armor=None,
              training=None, respawn=None, ai_stride=1):
    """跑一局（兼容回放录制、流式推流、60Hz 实时操控、木桩靶场与大战场增援）。"""
    training = dict(training) if isinstance(training, dict) else (dict() if training else None)
    prev_dims = getattr(_CTX, "dims", None)
    set_arena("medium" if training is not None else size)
    n_a, n_b = len(team_a), len(team_b)
    rng = random.Random(seed)
    if training is not None:
        grid = _training_grid(_cols(), _rows())
        terrain = [TERRAIN_NONE] * (_cols() * _rows())
        spawn_a, spawn_b = [TRAINING_PLAYER_SPAWN], _training_spawns(n_b)
    else:
        grid = gen_map(rng, n_a, n_b, steel=steel)
        terrain = ([TERRAIN_NONE] * (_cols() * _rows()) if steel >= 100
                   else gen_terrain(rng, grid, n_a, n_b))
        spawn_a, spawn_b = spawn_points(n_a)[0], spawn_points(n_b)[1]
    grid0 = [row[:] for row in grid]
    grid_rev = 0

    runners = list(team_a) + list(team_b)
    tanks = []
    idx = 0
    for k in range(n_a):
        x, y = spawn_a[k % len(spawn_a)]
        tanks.append(Tank(idx, 0, k, x, y, 0.0, is_player=runners[idx].meta.get("id") == "player"))
        idx += 1
    for k in range(n_b):
        x, y = spawn_b[k % len(spawn_b)]
        tanks.append(Tank(idx, 1, k, x, y, 180.0, is_player=runners[idx].meta.get("id") == "player"))
        idx += 1

    rules = TACTICAL if tactical else CONST
    for tank, runner in zip(tanks, runners):
        tank.rules = rules
        tank.bot_id = runner.meta.get("id", "")
        runner.reset()

    respawn_on = max(0.0, float(respawn or 0.0))
    respawn_at = {}
    home_spawn = {i: (tk.x, tk.y) for i, tk in enumerate(tanks)}
    if isinstance(ai_stride, dict):
        stride_map = {str(k): max(1, int(v)) for k, v in ai_stride.items()}
        ai_stride_default = 1
    else:
        stride_map = {}
        ai_stride_default = max(1, int(ai_stride or 1))
    last_action = {}
    frame_stride = 1
    battle = Battle(armor, tanks, grid, seed) if isinstance(armor, dict) else None

    dummy_indices = [i for i, r in enumerate(runners) if r.meta.get("dummy")]
    train_hp = float(training.get("hp", 3000)) if training is not None else 0.0
    train_respawn = float(training.get("respawn", 1.2)) if training is not None else 0.0
    train_max_hit = 0.0
    dummy_spawn = {}
    if training is not None:
        for i in dummy_indices:
            tk = tanks[i]
            tk.is_dummy = True
            dummy_spawn[i] = (tk.x, tk.y)
            tk.hp = tk.cap = train_hp
            tk.rules = dict(tk.rules, tank_hp=train_hp)
            if battle:
                u = battle.tanks[i]
                u.hp = u.cap = train_hp
                u.rules = dict(u.rules, tank_hp=train_hp)
                u.armor = u.pen = u.guard = u.shield = 0.0

    bullets = []
    powerups_on = bool(powerups)
    powerups = []
    next_pu_id, next_pu_t = 1, 6.0
    team_focus = [None, None]

    frames = [] if record else None
    events = [] if record else None
    grid_changes = [] if record else None
    tick_events = [] if on_tick is not None else None

    def add_event(tk_tick, **kw):
        if record or on_tick is not None:
            ev = {"t": tk_tick}
            ev.update(kw)
            if record:
                events.append(ev)
            if tick_events is not None:
                tick_events.append(ev)

    max_ticks = max(1, int(round(time_limit / DT)))
    tick = 0
    t = 0.0
    t_wall0 = time.perf_counter()
    walls_cache, walls_rev = None, -1
    const_now = dict(rules, tactical=tactical, cols=_cols(), rows=_rows(), arena_w=_aw(), arena_h=_ah())
    size_name = "range" if training is not None else (size if isinstance(size, str) else "custom")

    tanks_meta = [{
        "idx": i, "team": tk.team, "slot": tk.slot,
        "name": runners[i].meta.get("name", "?"), "tag": runners[i].meta.get("tag", ""),
        "color": runners[i].meta.get("color", "#999999"),
        "is_player": tk.is_player, "id": runners[i].meta.get("id", ""),
        "kit": getattr(tk, "kit", ""), "dummy": bool(runners[i].meta.get("dummy")),
    } for i, tk in enumerate(tanks)]

    sent_frames = sent_events = sent_changes = 0

    def flush_batch():
        nonlocal sent_frames, sent_events, sent_changes
        if not on_batch or not frames or sent_frames == len(frames):
            return
        packet = dict(frames=frames[sent_frames:], events=events[sent_events:],
                      grid_changes=grid_changes[sent_changes:], offset=sent_frames)
        if not sent_frames:
            packet.update(seed=seed, tactical=tactical, size=size_name, tile=TILE, cols=_cols(), rows=_rows(),
                          steel=steel, grid0=grid0, terrain=terrain,
                          heights=battle.heights if battle else None,
                          tanks=tanks_meta, time_limit=time_limit)
        on_batch(packet)
        sent_frames, sent_events, sent_changes = len(frames), len(events), len(grid_changes)

    for tick in range(max_ticks):
        t = tick * DT
        time_left = time_limit - t

        if training is not None:
            _apply_training_commands(runners, tanks, battle, training, dummy_indices, dummy_spawn, respawn_at, train_hp)

        for tk in tanks:
            tk.terrain_mult = _terrain_speed(terrain, tk.x, tk.y) if tk.alive else 1.0
            if tk.slow_until > 0 and t >= tk.slow_until:
                tk.slow_mult = 1.0
                tk.slow_until = -1.0
        if battle:
            battle.begin(tick, grid_rev)

        if powerups:
            for p in powerups:
                p["ttl"] -= DT
            powerups = [p for p in powerups if p["ttl"] > 0]

        if powerups_on and next_pu_t <= t:
            if len(powerups) < POWERUP_MAX:
                cands = [(rr, cc) for rr in range(1, _rows() - 1)
                         for cc in range(1, _cols() - 1) if grid[rr][cc] in (T_EMPTY, T_GRASS)]
                if cands:
                    rr, cc = rng.choice(cands)
                    cx, cy = _cell_center(rr, cc)
                    ptype = rng.choices(POWERUP_TYPES, weights=POWERUP_WEIGHTS)[0]
                    powerups.append({"id": next_pu_id, "x": cx, "y": cy, "type": ptype, "ttl": POWERUP_TTL})
                    next_pu_id += 1
                    add_event(tick, type="powerup_spawn", x=round(cx, 1), y=round(cy, 1), ptype=ptype)
                    next_pu_t = t + POWERUP_INTERVAL
            else:
                next_pu_t = t + 2.0

        if (not respawn_on) and walls_rev != grid_rev:
            walls_cache = grid_rects(grid)
            walls_rev = grid_rev

        tanks_snap = [_tank_dict(tk) for tk in tanks]
        bullets_snap = [_bullet_dict(b) for b in bullets]
        powerups_snap = [_powerup_dict(p) for p in powerups]
        alive_by_team = (
            [j for j, tk in enumerate(tanks) if tk.team == 0 and tk.alive],
            [j for j, tk in enumerate(tanks) if tk.team == 1 and tk.alive],
        )
        if battle:
            masked = [battle.prepare(tanks_snap, side) for side in (0, 1)]
            contacts = [[j for j in alive_by_team[1 - side] if j in battle.visible[side]] for side in (0, 1)]
            visible_shells = []
            for side in (0, 1):
                mask = battle.cells[side]
                visible_shells.append([b for b in bullets_snap if mask is None or b["team"] == side or
                                       int(b["y"] // 32) * battle.w + int(b["x"] // 32) in mask])
                if team_focus[side] not in contacts[side]:
                    team_focus[side] = None

        outs = []
        for i, tk in enumerate(tanks):
            my_team = tk.team
            ally_idx = alive_by_team[my_team]
            enemy_idx = contacts[my_team] if battle else alive_by_team[1 - my_team]
            tsnap = masked[my_team] if battle else tanks_snap
            if respawn_on:
                tx_, ty_ = tk.x, tk.y
                apairs = sorted(((tsnap[j]["x"] - tx_) ** 2 + (tsnap[j]["y"] - ty_) ** 2, j)
                                for j in ally_idx if j != i)
                epairs = sorted(((tsnap[j]["x"] - tx_) ** 2 + (tsnap[j]["y"] - ty_) ** 2, j)
                                for j in enemy_idx)
                allies_alive = [tsnap[j] for _, j in apairs[:10]]
                enemies_alive = [tsnap[j] for _, j in epairs[:16]]
                enemy_for_nearest = [j for _, j in epairs[:16]]
            else:
                allies_alive = [tsnap[j] for j in ally_idx if j != i]
                enemies_alive = [tsnap[j] for j in enemy_idx]
                enemy_for_nearest = enemy_idx
            nearest_enemy = None
            if enemy_for_nearest:
                best_d, bx, by = 1e18, tk.x, tk.y
                for j in enemy_for_nearest:
                    e = tsnap[j]
                    d2 = (e["x"] - bx) ** 2 + (e["y"] - by) ** 2
                    if d2 < best_d:
                        best_d, nearest_enemy = d2, e
            st = {
                "tick": tick, "time": round(t, 3), "time_left": round(max(time_left, 0.0), 3),
                "arena": {"w": _aw(), "h": _ah(), "tile": TILE, "cols": _cols(), "rows": _rows()},
                "my_idx": i, "me": tsnap[i], "tanks": tsnap,
                "allies": allies_alive, "enemies": enemies_alive, "enemy": nearest_enemy,
                "bullets": visible_shells[my_team] if battle else bullets_snap,
                "powerups": powerups_snap, "grid": grid, "walls": walls_cache,
                "focus": team_focus[my_team],
                "const": (dict(const_now, **{k: tk.rules[k] for k in ("tank_speed", "bullet_speed", "fire_cooldown", "bullet_damage", "bounce_base", "bullet_ttl", "tank_hp")})
                          if battle else const_now),
            }
            if tk.alive:
                if getattr(tk, "is_dummy", False):
                    outs.append({})
                else:
                    st_i = stride_map.get(getattr(tk, "bot_id", ""), ai_stride_default)
                    if st_i > 1 and (tick % st_i) and i in last_action:
                        action = last_action[i]
                    else:
                        action = runners[i].decide(st) if enemy_idx or not battle or tk.is_player else {}
                        last_action[i] = action
                    outs.append(battle.brain(tk, st, action) if battle else action)
            else:
                outs.append(None)

        _step_tanks_movement(tanks, outs, team_focus, grid, tactical, battle, training, dummy_indices, dummy_spawn, t)
        _step_tanks_firing(tanks, outs, bullets, grid, battle, tick, t, add_event)
        bullets, g_delta, train_max_hit = _step_bullets(
            bullets, tanks, grid, battle, team_focus, record, grid_changes,
            respawn_on, respawn_at, training, train_max_hit, tick, t, add_event,
        )
        grid_rev += g_delta

        # 磁力与道具拾取
        if powerups:
            for tk in tanks:
                if not tk.alive or getattr(tk, "is_dummy", False) or t >= tk.magnet_until:
                    continue
                for p in powerups:
                    dx, dy = tk.x - p["x"], tk.y - p["y"]
                    d = math.hypot(dx, dy)
                    if 0.01 < d <= 190.0:
                        step = min(d, 260.0 * DT)
                        p["x"] += dx / d * step
                        p["y"] += dy / d * step
            remain = []
            for p in powerups:
                picked = False
                for tk in tanks:
                    if not tk.alive or getattr(tk, "is_dummy", False):
                        continue
                    rad = POWERUP_PICK_R + (16.0 if t < tk.magnet_until else 0.0)
                    if math.hypot(tk.x - p["x"], tk.y - p["y"]) <= rad:
                        hp0 = tk.hp
                        _apply_powerup(tk, p["type"], t)
                        add_event(tick, type="pickup", who=tk.idx, x=round(p["x"], 1),
                                  y=round(p["y"], 1), ptype=p["type"])
                        if p["type"] == "heal" and tk.hp - hp0 >= 1.0:
                            add_event(tick, type="heal", who=tk.idx, by=tk.idx,
                                      x=round(tk.x, 1), y=round(tk.y, 1), amt=round(tk.hp - hp0, 1))
                        picked = True
                        break
                if not picked:
                    remain.append(p)
            powerups = remain

        if battle:
            battle.objectives()

        _step_respawns(tanks, battle, training, dummy_indices, dummy_spawn, train_hp, train_respawn,
                       respawn_on, respawn_at, home_spawn, last_action, tick, t, add_event)

        train_info = None
        if training is not None:
            pidx = next((i for i, tk in enumerate(tanks) if tk.is_player), 0)
            pt = tanks[pidx]
            train_info = {
                "player": pidx, "chassis": getattr(pt, "kit", ""),
                "damage": round(pt.damage, 1), "hits": pt.hits, "shots": pt.shots,
                "kills": pt.kills, "max_hit": round(train_max_hit, 1),
                "elapsed": round(t, 2), "dummy_hp": train_hp, "respawn": train_respawn,
                "moving": bool(training.get("moving", False)),
                "dummies": [
                    {"idx": i, "hp": round(tanks[i].hp, 1), "cap": round(tanks[i].cap, 1),
                     "alive": bool(tanks[i].alive),
                     "respawn_in": 0 if tanks[i].alive else round(max(0.0, respawn_at.get(i, t) - t), 2)}
                    for i in dummy_indices
                ],
            }

        if record or on_tick is not None:
            focus_frame = [team_focus[0] if team_focus[0] is not None else -1,
                           team_focus[1] if team_focus[1] is not None else -1]
            frame = [
                [[int(round(tk.x)), int(round(tk.y)), int(round(tk.angle)) % 360,
                  int(round(tk.turret)) % 360, int(round(tk.hp)), int(round(tk.shield))]
                 for tk in tanks],
                [[int(round(b.x)), int(round(b.y)), b.team] for b in bullets],
                [[int(round(p["x"])), int(round(p["y"])), POWERUP_TYPES.index(p["type"])]
                 for p in powerups],
                focus_frame,
            ]
            if battle:
                frame.append(battle.snapshot(False))
            if record:
                frames.append(frame)
                if on_batch and (tick == 11 or len(frames) - sent_frames >= 24):
                    flush_batch()
            if on_tick is not None:
                live_bullets = [[int(round(b.x)), int(round(b.y)), b.team, int(round(b.vx)), int(round(b.vy))] for b in bullets]
                live_tanks = [row[:] for row in frame[0]]
                hidden = []
                live_info = None
                if battle:
                    live_info = battle.snapshot(False if training is not None else True)
                    hidden = live_info["hidden"]
                    if live_info["mask"] is not None:
                        mask = battle.cells[battle.viewer]
                        live_bullets = [b for b in live_bullets if b[2] == battle.viewer or (b[1] // 32) * battle.w + b[0] // 32 in mask]
                    for j in hidden:
                        live_tanks[j] = [-999, -999, 0, 0, 0, 0]
                    tick_events = [e for e in tick_events if e.get("who") not in hidden]
                    focus_frame = [j if j not in hidden else -1 for j in focus_frame]
                on_tick({
                    "tick": tick, "time": round(t, 2), "time_left": round(max(time_left, 0.0), 2),
                    "t": live_tanks, "b": live_bullets, "p": frame[2], "focus": focus_frame,
                    "battle": live_info, "heights": battle.heights if battle else None,
                    "cols": _cols(), "rows": _rows(), "tile": TILE,
                    "ev": tick_events, "g": grid_flat(grid), "rev": grid_rev, "terrain": terrain,
                    "alive": [tk.alive and (not battle or tk.idx not in hidden) for tk in tanks],
                    "training": training is not None, "train": train_info,
                })
                tick_events = []

        a_alive = any(tk.alive for tk in tanks if tk.team == 0)
        b_alive = any(tk.alive for tk in tanks if tk.team == 1)
        if training is None:
            if battle and battle.done:
                break
            if battle and battle.mode == "搜打撤" and (a_alive or b_alive):
                a_alive = b_alive = True
            if not respawn_on:
                _pend = getattr(battle, "revive_pending", None) if battle is not None else None
                _a_pend = bool(_pend and any(p.get("team") == 0 for p in _pend))
                _b_pend = bool(_pend and any(p.get("team") == 1 for p in _pend))
                if (not a_alive and not _a_pend) or (not b_alive and not _b_pend):
                    break
        if time_left <= DT:
            break

        if pace:
            target = t_wall0 + (tick + 1) * DT
            wait = target - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            if stop_event is not None and stop_event.is_set():
                break

    flush_batch()
    winner, reason, hp_a, hp_b, kills_a, kills_b = _resolve_match_result(tanks, battle, training, respawn_on)
    a_alive_n = sum(1 for tk in tanks if tk.team == 0 and tk.alive)
    b_alive_n = sum(1 for tk in tanks if tk.team == 1 and tk.alive)

    stats = [{
        "idx": i, "team": tk.team, "slot": tk.slot,
        "shots": tk.shots, "hits": tk.hits,
        "accuracy": round((tk.hits / tk.shots * 100.0) if tk.shots else 0.0, 1),
        "damage": round(tk.damage, 1), "kills": tk.kills,
        "hp": round(tk.hp, 1), "alive": tk.alive,
        "repair": round(tk.repair) if battle else 0, "bank": tk.banked if battle else 0,
        "errors": runners[i].errors, "calls": runners[i].calls,
        "avg_ms": round(runners[i].total_ms / max(1, runners[i].calls), 3),
        "max_ms": round(runners[i].max_ms, 2),
    } for i, tk in enumerate(tanks)]

    train_out = None
    if training is not None:
        pidx = next((i for i, tk in enumerate(tanks) if tk.is_player), 0)
        pst = stats[pidx] if pidx < len(stats) else {}
        train_out = {
            "chassis": getattr(tanks[pidx], "kit", ""),
            "damage": pst.get("damage", 0.0), "hits": pst.get("hits", 0),
            "shots": pst.get("shots", 0), "accuracy": pst.get("accuracy", 0.0),
            "kills": pst.get("kills", 0), "max_hit": round(train_max_hit, 1),
            "time": round((tick + 1) * DT, 2), "dummy_hp": train_hp,
            "dummies": len(dummy_indices), "respawn": train_respawn,
            "powerups": bool(powerups_on), "moving": bool(training.get("moving", False)),
        }

    def _ev_team(e):
        v = e.get("team", e.get("side")) if isinstance(e, dict) else None
        return int(v) if v in (0, 1) else None

    _oevs = list(getattr(battle, "outplay_events", []) or []) if battle is not None else []
    _sevs = list(getattr(battle, "surprise_events", []) or []) if battle is not None else []
    _outplay = {
        "attempts": [sum(1 for e in _oevs if e.get("kind") == "attempt" and _ev_team(e) == sd) for sd in (0, 1)],
        "kills": [sum(1 for e in _oevs if e.get("kind") == "outplay_kill" and _ev_team(e) == sd) for sd in (0, 1)],
        "surprise": [sum(1 for e in _sevs if _ev_team(e) == sd) for sd in (0, 1)],
    } if battle is not None else None

    bounty_on = bool(getattr(battle, "bounty_on", False)) if battle is not None else False
    out = {
        "seed": seed, "time_limit": time_limit,
        "size": size_name, "tactical": tactical, "steel": steel,
        "tile": TILE, "cols": _cols(), "rows": _rows(),
        "grid0": grid0, "grid_final": [row[:] for row in grid],
        "terrain": terrain, "heights": battle.heights if battle else None,
        "grid_changes": grid_changes or [],
        "frames": frames if record else [], "events": events if record else [],
        "tanks": tanks_meta,
        "result": {
            "winner": winner, "reason": reason,
            "score": ([kills_a, kills_b] if respawn_on else ([round(v, 1) for v in battle.score] if battle else None)),
            "kills": [kills_a, kills_b], "hp": [hp_a, hp_b],
            "time": round((tick + 1) * DT, 2), "ticks": tick + 1,
            "mvp": ([max((tk for tk in tanks if tk.team == 0), key=lambda x: (x.kills, x.damage)).idx,
                     max((tk for tk in tanks if tk.team == 1), key=lambda x: (x.kills, x.damage)).idx]
                    if respawn_on else None),
            "bounty_on": bounty_on,
            "war_score": list(getattr(battle, "war_score", [0, 0])) if bounty_on else None,
            "bounty": list(getattr(battle, "bounty", [])) if bounty_on else None,
            "timeout_rule": "war_score_then_hp" if bounty_on else None,
            "revives": list(getattr(battle, "revives", [0, 0])) if bounty_on else None,
            "revive_max": getattr(battle, "revive_max", None) if bounty_on else None,
            "revive_bonus": list(getattr(battle, "revive_bonus", [0, 0])) if bounty_on else None,
            "revive_caps": list(getattr(battle, "revive_caps", [2, 2])) if bounty_on else None,
            "box_claims": list(getattr(battle, "box_claims", [])) if bounty_on else None,
            "blood_on": bool(getattr(battle, "blood_on", False)) if battle is not None else False,
            "neutral_on": bool(getattr(battle, "neutral_on", False)) if battle is not None else False,
            "outplay": _outplay,
            "arch": list(getattr(battle, "team_arch", [None, None])) if battle is not None else None,
        },
        "big": ({"team_size": n_a, "respawn": respawn_on, "time_limit": time_limit,
                 "size": size_name, "kills": [kills_a, kills_b], "alive": [a_alive_n, b_alive_n],
                 "frame_stride": frame_stride if record else 1} if respawn_on else None),
        "stats": stats,
        "training": train_out,
    }
    if prev_dims is None:
        try:
            del _CTX.dims
        except Exception:
            pass
    else:
        _CTX.dims = prev_dims
    return out


def _apply_powerup(tk, ptype, t):
    if ptype == "speed":
        tk.speed_mult = 1.45
        tk.speed_until = t + 8.0
    elif ptype == "fire":
        tk.fire_mult = 0.6
        tk.fire_until = t + 8.0
    elif ptype == "damage":
        tk.damage_mult = 1.5
        tk.damage_until = t + 8.0
    elif ptype == "heal":
        tk.hp = min(getattr(tk,"cap",TANK_HP), tk.hp + 45.0)
    elif ptype == "shield":
        tk.shield = min(70.0, tk.shield + 35.0)
    elif ptype == "bounce":
        tk.bounce_bonus = 2
        tk.bounce_until = t + 10.0
    elif ptype == "spread":
        tk.spread_until = t + 8.0
    elif ptype == "freeze":
        tk.freeze_until = t + 8.0
    elif ptype == "invincible":
        tk.inv_until = t + 4.0
    elif ptype == "magnet":
        tk.magnet_until = t + 10.0


# ---------------- 批量并行（本地提速核心） ----------------
_META_CACHE = {}


def _get_meta_map(bots_dir):
    """当前进程内按目录缓存 bot 元数据（多进程 worker 用）。"""
    key = os.path.abspath(bots_dir)
    mm = _META_CACHE.get(key)
    if mm is None:
        mm = {}
        idx = 0
        for fn in sorted(os.listdir(bots_dir)):
            if not fn.endswith(".py") or fn.startswith("_"):
                continue
            meta = load_bot(os.path.join(bots_dir, fn), idx)
            idx += 1
            if meta["ok"]:
                mm[meta["id"]] = meta
        _META_CACHE[key] = mm
    return mm


def _job_match(job):
    """子进程任务：跑一场对局，只返回精简结果（不录制）。"""
    bots_dir, a_ids, b_ids, seed, time_limit, size, powerups, tactical, steel = job
    mm = _get_meta_map(bots_dir)
    try:
        ra = [BotRunner(mm[bid]) for bid in a_ids]
        rb = [BotRunner(mm[bid]) for bid in b_ids]
    except KeyError as exc:
        return {"winner": None, "reason": "missing_bot", "hp": [0.0, 0.0],
                "time": 0.0, "ticks": 0, "errors": 0, "error": str(exc)}
    try:
        r = run_match(ra, rb, seed=int(seed), record=False, time_limit=time_limit,
                      powerups=powerups, size=size, tactical=tactical, steel=steel)
    except Exception as exc:  # 不让一场异常拖垮整批
        return {"winner": None, "reason": "error", "hp": [0.0, 0.0],
                "time": 0.0, "ticks": 0, "errors": 1, "error": str(exc)}
    return {"winner": r["result"]["winner"], "reason": r["result"]["reason"],
            "hp": r["result"]["hp"], "time": r["result"]["time"],
            "ticks": r["result"]["ticks"],
            "errors": sum(st["errors"] for st in r["stats"])}


def run_match_batch(bots_dir, matchups, time_limit=45.0, size="medium",
                    powerups=True, tactical=False, workers=None, steel=50):
    """并行跑一批对局（不录制）。

    matchups: [(a_ids, b_ids, seed), ...]；a_ids/b_ids 为 bot id 列表。
    返回与 matchups 同序的精简结果列表。
    workers: None / 0 → 自动（CPU 核数-1）；1 → 串行（调试用）。
    steel: 钢墙数量 0~100（传给地图生成；≥95=钢墙迷宫）。
    """
    if not matchups:
        return []
    bdir = os.path.abspath(bots_dir)
    jobs = [(bdir, list(a), list(b), int(seed), float(time_limit), size,
             bool(powerups), bool(tactical), int(steel)) for (a, b, seed) in matchups]
    n = len(jobs)
    if workers is None or int(workers) <= 0:
        workers = max(1, (os.cpu_count() or 1) - 1)
    workers = max(1, min(int(workers), n))
    if workers == 1:
        return [_job_match(j) for j in jobs]
    from concurrent.futures import ProcessPoolExecutor
    chunk = max(1, n // (workers * 4))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_job_match, jobs, chunksize=chunk))


# ---------------- 循环赛（1v1） ----------------
def _tournament_metas(bots_dir):
    metas = []
    for fn in sorted(os.listdir(bots_dir)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        m = load_bot(os.path.join(bots_dir, fn), len(metas))
        if m["ok"] and not m.get("train"):
            metas.append(m)
    return metas


def _tournament_table(metas):
    return {m["id"]: {"id": m["id"], "name": m["name"], "tag": m["tag"],
                       "color": m["color"], "wins": 0, "draws": 0, "losses": 0,
                       "points": 0, "hp_for": 0.0, "hp_against": 0.0,
                       "games": 0} for m in metas}


def _tournament_apply(table, pairs, results):
    matches = []
    for (ma, mb), res in zip(pairs, results):
        w = res["winner"]
        ia, ib = ma["id"], mb["id"]
        hp = res["hp"]
        table[ia]["games"] += 1
        table[ib]["games"] += 1
        table[ia]["hp_for"] += hp[0]
        table[ib]["hp_for"] += hp[1]
        table[ia]["hp_against"] += hp[1]
        table[ib]["hp_against"] += hp[0]
        if w == 0:
            table[ia]["wins"] += 1
            table[ib]["losses"] += 1
            table[ia]["points"] += 3
        elif w == 1:
            table[ib]["wins"] += 1
            table[ia]["losses"] += 1
            table[ib]["points"] += 3
        else:
            table[ia]["draws"] += 1
            table[ib]["draws"] += 1
            table[ia]["points"] += 1
            table[ib]["points"] += 1
        matches.append({"a": ia, "b": ib, "winner": w,
                        "reason": res["reason"], "hp": hp, "time": res["time"]})
    standings = sorted(table.values(),
                       key=lambda x: (-x["points"], -(x["hp_for"] - x["hp_against"]),
                                      -x["wins"], x["name"]))
    for rank, row in enumerate(standings, 1):
        row["rank"] = rank
    return standings, matches


def _tournament_matchups(metas, matches_per_pair, seed):
    matchups = []
    pairs = []
    for i in range(len(metas)):
        for j in range(i + 1, len(metas)):
            for k in range(matches_per_pair):
                ma, mb = (metas[i], metas[j]) if k % 2 == 0 else (metas[j], metas[i])
                matchups.append(([ma["id"]], [mb["id"]], seed + i * 100 + j * 10 + k))
                pairs.append((ma, mb))
    return matchups, pairs


def run_tournament(bots_dir, matches_per_pair=3, time_limit=45.0, seed=20261226,
                   workers=None, steel=50):
    metas = _tournament_metas(bots_dir)
    table = _tournament_table(metas)
    t_start = time.time()
    matchups, pairs = _tournament_matchups(metas, matches_per_pair, seed)
    results = run_match_batch(bots_dir, matchups, time_limit=time_limit, size="medium",
                              workers=workers, steel=steel)
    standings, matches = _tournament_apply(table, pairs, results)
    return {
        "standings": standings,
        "matches": matches,
        "elapsed": round(time.time() - t_start, 2),
        "matches_per_pair": matches_per_pair,
    }


def run_tournament_multi(bots_dir, seeds, matches_per_pair=3, time_limit=45.0, workers=None,
                         steel=50):
    """多种子循环赛：所有 seed 的对局打包成一批并行跑（进程只启动一次）。"""
    metas = _tournament_metas(bots_dir)
    t_start = time.time()
    all_matchups = []
    all_pairs = []
    owners = []
    for si, seed in enumerate(seeds):
        mu, pr = _tournament_matchups(metas, matches_per_pair, seed)
        all_matchups.extend(mu)
        all_pairs.extend(pr)
        owners.extend([si] * len(mu))
    results = run_match_batch(bots_dir, all_matchups, time_limit=time_limit,
                              size="medium", workers=workers, steel=steel)
    per = {}
    for si, seed in enumerate(seeds):
        idxs = [k for k, o in enumerate(owners) if o == si]
        table = _tournament_table(metas)
        standings, matches = _tournament_apply(
            table, [all_pairs[k] for k in idxs], [results[k] for k in idxs])
        per[seed] = {"standings": standings, "matches": matches}
    return {"results": per, "elapsed": round(time.time() - t_start, 2)}


# ---------------- 世界赛（5v5 · 16 队 · 小组赛 BO1 + 淘汰赛） ----------------
WORLDS_TEAM_NAMES = ["T1", "GEN", "HLE", "BLG", "TES", "LNG", "WBG", "DK",
                     "G2", "FNC", "TL", "FLY", "C9", "PSG", "GAM", "MAD"]


def _worlds_play_batch(bots_dir, pairs, seed_base, time_limit, size, steel, workers, pool=None):
    """pairs: [(a_roster, b_roster), ...] → [{winner:0/1, hp, time, seed}, ...]（平局会加赛）"""
    matchups = []
    for i, (ra, rb) in enumerate(pairs):
        matchups.append((list(ra), list(rb), int(seed_base) + i * 17))
    if pool is not None:
        bdir = os.path.abspath(bots_dir)
        jobs = [(bdir, list(a), list(b), int(mseed), float(time_limit), size,
                 True, False, int(steel)) for (a, b, mseed) in matchups]
        results = list(pool.map(_job_match, jobs))
    else:
        results = run_match_batch(bots_dir, matchups, time_limit=time_limit, size=size,
                                  steel=steel, workers=workers)
    out = []
    for i, res in enumerate(results):
        w = res["winner"]
        hp = res["hp"]
        mseed = matchups[i][2]
        tries = 0
        while w is None and tries < 3:
            tries += 1
            mseed += 101
            rr = run_match_batch(bots_dir, [(list(pairs[i][0]), list(pairs[i][1]), mseed)],
                                 time_limit=time_limit, size=size, steel=steel, workers=1)[0]
            if rr["winner"] is not None:
                w, hp, res = rr["winner"], rr["hp"], rr
                break
        if w is None:
            w = 0 if hp[0] >= hp[1] else 1
        out.append({"winner": w, "hp": hp, "time": res["time"], "seed": mseed,
                    "reason": res.get("reason", "")})
    return out


def run_worlds(bots_dir, seed=None, size="medium", steel=50, workers=None,
               time_limit=45.0):
    """S16 世界赛赛制：16 队（每队 5 台 AI）→ 4 组小组赛 BO1 → 8 强/4 强/决赛 BO1。

    赛制：小组赛单循环（每组 4 队 × BO1，共 24 场），每组前 2 晋级；
    淘汰赛：1A-2B、1B-2A、1C-2D、1D-2C → 半决赛 → 决赛（都是 BO1，平局加赛）。
    """
    import random as _random
    t_start = time.time()
    if seed is None:
        seed = int(time.time() * 1000) % 1000000
    seed = int(seed)
    rng = _random.Random(seed)
    metas = [m for m in list_bots(bots_dir) if m.get("ok") and not m.get("train")]
    if len(metas) < 2:
        return {"ok": False, "error": "可用 AI 太少，无法开世界赛"}
    pool = [m["id"] for m in metas]
    names = list(WORLDS_TEAM_NAMES)
    rng.shuffle(names)
    team_n = min(16, len(names))
    team_size = min(5, len(pool))
    teams = []
    for i in range(team_n):
        roster = rng.sample(pool, team_size)
        teams.append({"id": "W%02d" % (i + 1), "name": names[i], "roster": roster})
    rng.shuffle(teams)
    tmap = {t["id"]: t for t in teams}

    # 整个赛程共用一个进程池：进程只启动一次（省掉后面 3 次进程池启动开销）
    exec_pool = None
    n_workers = workers
    if n_workers is None or int(n_workers) <= 0:
        n_workers = max(1, (os.cpu_count() or 1) - 1)
    n_workers = max(1, min(int(n_workers), 31))
    if n_workers > 1:
        try:
            from concurrent.futures import ProcessPoolExecutor
            exec_pool = ProcessPoolExecutor(max_workers=n_workers)
        except Exception:
            exec_pool = None

    try:
        # 分组：4 组 × 4 队
        groups = []
        gnames = ["A", "B", "C", "D"]
        for gi in range(4):
            members = teams[gi * 4:(gi + 1) * 4]
            groups.append({"name": gnames[gi], "members": members})

        # 小组赛单循环
        group_pairs = []
        group_meta = []
        for gi, g in enumerate(groups):
            ids = [t["id"] for t in g["members"]]
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    group_pairs.append((tmap[ids[i]]["roster"], tmap[ids[j]]["roster"]))
                    group_meta.append((gi, ids[i], ids[j]))
        resc = _worlds_play_batch(bots_dir, group_pairs, seed * 7 + 11, time_limit, size, steel, workers, pool=exec_pool)

        table = {t["id"]: {"wins": 0, "losses": 0, "hp_for": 0.0, "hp_against": 0.0} for t in teams}
        h2h = {}
        gmatches = [[] for _ in groups]
        for (gi, aid, bid), r in zip(group_meta, resc):
            w = r["winner"]
            win_id, lose_id = (aid, bid) if w == 0 else (bid, aid)
            table[win_id]["wins"] += 1
            table[lose_id]["losses"] += 1
            table[aid]["hp_for"] += r["hp"][0]
            table[aid]["hp_against"] += r["hp"][1]
            table[bid]["hp_for"] += r["hp"][1]
            table[bid]["hp_against"] += r["hp"][0]
            h2h[(aid, bid)] = win_id
            gmatches[gi].append({"a": aid, "b": bid, "winner": win_id, "hp": r["hp"],
                                 "time": r["time"], "seed": r["seed"]})

        def rank_key(tid):
            t = table[tid]
            return (-t["wins"], -(t["hp_for"] - t["hp_against"]), -t["hp_for"], tid)

        def sort_group(ids):
            ids = sorted(ids, key=rank_key)
            changed = True
            guard = 0
            while changed and guard < 20:
                changed = False
                guard += 1
                for i in range(len(ids) - 1):
                    a, b = ids[i], ids[i + 1]
                    if table[a]["wins"] == table[b]["wins"]:
                        w = h2h.get((a, b)) or h2h.get((b, a))
                        if w == b:
                            ids[i], ids[i + 1] = b, a
                            changed = True
            return ids

        group_out = []
        for gi, g in enumerate(groups):
            ids = [t["id"] for t in g["members"]]
            order = sort_group(ids)
            rows = []
            for rank, tid in enumerate(order, 1):
                t = table[tid]
                rows.append({"team": tid, "rank": rank, "wins": t["wins"], "losses": t["losses"],
                             "hp_diff": round(t["hp_for"] - t["hp_against"], 1)})
            group_out.append({"name": g["name"], "teams": ids, "standings": rows,
                              "matches": gmatches[gi]})

        qual = {g["name"]: [r["team"] for r in g["standings"][:2]] for g in group_out}
        # 八强：1A-2B、1B-2A、1C-2D、1D-2C
        qf_pairs = [("A", qual["A"][0], "B", qual["B"][1]),
                    ("B", qual["B"][0], "A", qual["A"][1]),
                    ("C", qual["C"][0], "D", qual["D"][1]),
                    ("D", qual["D"][0], "C", qual["C"][1])]
        pairs = [(tmap[a]["roster"], tmap[b]["roster"]) for (_, a, _, b) in qf_pairs]
        res = _worlds_play_batch(bots_dir, pairs, seed * 7 + 511, time_limit, size, steel, workers, pool=exec_pool)
        qf_matches = []
        for (ga, aid, gb, bid), r in zip(qf_pairs, res):
            win_id = aid if r["winner"] == 0 else bid
            qf_matches.append({"a": aid, "b": bid, "winner": win_id, "hp": r["hp"],
                               "time": r["time"], "seed": r["seed"], "ga": ga, "gb": gb})
        rounds = [{"round": "QF", "label": "八强赛", "matches": qf_matches}]

        # 半决赛
        sf_pairs = [(qf_matches[0]["winner"], qf_matches[1]["winner"]),
                    (qf_matches[2]["winner"], qf_matches[3]["winner"])]
        pairs = [(tmap[a]["roster"], tmap[b]["roster"]) for a, b in sf_pairs]
        res = _worlds_play_batch(bots_dir, pairs, seed * 7 + 733, time_limit, size, steel, workers, pool=exec_pool)
        sf_matches = []
        for (a, b), r in zip(sf_pairs, res):
            win_id = a if r["winner"] == 0 else b
            sf_matches.append({"a": a, "b": b, "winner": win_id, "hp": r["hp"],
                               "time": r["time"], "seed": r["seed"]})
        rounds.append({"round": "SF", "label": "四强赛", "matches": sf_matches})

        # 决赛
        fa, fb = sf_matches[0]["winner"], sf_matches[1]["winner"]
        res = _worlds_play_batch(bots_dir, [(tmap[fa]["roster"], tmap[fb]["roster"])],
                                 seed * 7 + 911, time_limit, size, steel, workers, pool=exec_pool)
        fr = res[0]
        champ = fa if fr["winner"] == 0 else fb
        runner = fb if champ == fa else fa
        final = {"a": fa, "b": fb, "winner": champ, "hp": fr["hp"], "time": fr["time"], "seed": fr["seed"]}
        rounds.append({"round": "F", "label": "决赛", "matches": [final]})

        mbyid = {m["id"]: m for m in metas}
        teams_out = []
        for t in sorted(teams, key=lambda x: x["id"]):
            players = []
            for bid in t["roster"]:
                m = mbyid.get(bid)
                if not m:
                    continue
                players.append({"id": bid, "name": m.get("name", bid),
                                "tag": m.get("tag", ""), "color": m.get("color", "#999999"),
                                "rank": m.get("rank", "")})
            teams_out.append({"id": t["id"], "name": t["name"], "roster": t["roster"],
                              "players": players})

        return {
            "ok": True,
            "seed": seed,
            "size": size,
            "steel": steel,
            "team_size": team_size,
            "time_limit": time_limit,
            "teams": teams_out,
            "groups": group_out,
            "bracket": rounds,
            "champion": champ,
            "runner_up": runner,
            "elapsed": round(time.time() - t_start, 2),
        }
    finally:
        if exec_pool is not None:
            try:
                exec_pool.shutdown(wait=True)
            except Exception:
                pass
