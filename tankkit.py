# -*- coding: utf-8 -*-
"""
tankkit —— 给 bot 用的公共工具箱

用法（放在 bots/ 里的 .py 直接 import 就行）：
    import tankkit as tk

    w = tk.next_waypoint(s['grid'], s['me'], (enemy['x'], enemy['y']))
    aim = tk.lead_aim(s['me'], enemy, s['const']['bullet_speed'])
    dx, dy = tk.dodge(s['me'], s['bullets'], s['my_idx'])

地图约定：grid[r][c]  0=空地 1=砖墙 2=钢墙 3=水 4=草丛
坦克能走：空地 / 草丛（0, 4）
"""
import heapq
import math
from collections import deque

TILE = 32
ROWS, COLS = 20, 30

EMPTY, BRICK, STEEL, WATER, GRASS = 0, 1, 2, 3, 4
PASSABLE = (EMPTY, GRASS)
BULLET_BLOCK = (BRICK, STEEL)


# ---------------- 基础几何 ----------------
def ang_to(x1, y1, x2, y2):
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 360.0


def adiff(a, b):
    return (b - a + 180.0) % 360.0 - 180.0


def dist(a, b):
    return math.hypot(a['x'] - b['x'], a['y'] - b['y'])


def dist_xy(x1, y1, x2, y2):
    return math.hypot(x2 - x1, y2 - y1)


def nearest(me, items):
    """返回列表里离 me 最近的（没有则 None）。"""
    best = None
    bd = 1e18
    for it in items:
        d = math.hypot(it['x'] - me['x'], it['y'] - me['y'])
        if d < bd:
            bd = d
            best = it
    return best


# ---------------- 地图查询 ----------------
def tile_at(grid, x, y, tile=TILE):
    c = int(x // tile)
    r = int(y // tile)
    if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
        return grid[r][c]
    return STEEL


def passable_at(grid, x, y, tile=TILE):
    c = int(x // tile)
    r = int(y // tile)
    if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
        tt = grid[r][c]
        return tt == EMPTY or tt == GRASS
    return False


def is_water(grid, x, y, tile=TILE):
    c = int(x // tile)
    r = int(y // tile)
    if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
        return grid[r][c] == WATER
    return False


def los(grid, x1, y1, x2, y2, tile=TILE):
    """两点之间有没有被砖/钢挡住（水、草不挡）。DDA 网格步进（大战场更快、判定更准）。"""
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return True
    g = grid
    rows = len(g)
    cols = len(g[0])
    c = int(x1 // tile)
    r = int(y1 // tile)
    c2 = int(x2 // tile)
    r2 = int(y2 // tile)
    if not (0 <= r < rows and 0 <= c < cols) or not (0 <= r2 < rows and 0 <= c2 < cols):
        return False
    step_c = 1 if dx > 0 else (-1 if dx < 0 else 0)
    step_r = 1 if dy > 0 else (-1 if dy < 0 else 0)
    if dx != 0:
        t_max_c = ((c + (1 if dx > 0 else 0)) * tile - x1) / dx
        t_delta_c = tile / abs(dx)
    else:
        t_max_c = float('inf')
        t_delta_c = float('inf')
    if dy != 0:
        t_max_r = ((r + (1 if dy > 0 else 0)) * tile - y1) / dy
        t_delta_r = tile / abs(dy)
    else:
        t_max_r = float('inf')
        t_delta_r = float('inf')
    guard = 0
    while (r != r2 or c != c2) and guard < 600:
        guard += 1
        if t_max_c < t_max_r:
            c += step_c
            t_max_c += t_delta_c
        else:
            r += step_r
            t_max_r += t_delta_r
        if 0 <= r < rows and 0 <= c < cols:
            tt = g[r][c]
            if tt == BRICK or tt == STEEL:
                return False
        else:
            return False
    if 0 <= r2 < rows and 0 <= c2 < cols:
        tt = g[r2][c2]
        if tt == BRICK or tt == STEEL:
            return False
    return True


def bfs_path(grid, start_rc, goal_rc, tile=TILE):
    """瓦片间最短路（A*，曼哈顿启发；与 BFS 同代价）。返回 [(r,c), ...]，走不通返回 None。"""
    sr, sc = start_rc
    gr, gc = goal_rc
    rows, cols = len(grid), len(grid[0])
    if not (0 <= sr < rows and 0 <= sc < cols and 0 <= gr < rows and 0 <= gc < cols):
        return None
    if (sr, sc) == (gr, gc):
        return [(sr, sc)]
    if grid[gr][gc] not in PASSABLE:
        return None
    n = rows * cols
    start = sr * cols + sc
    goal = gr * cols + gc
    INF = 1 << 30
    gscore = [INF] * n
    prev = [-1] * n
    seen = bytearray(n)
    gscore[start] = 0
    heap = [(abs(sr - gr) + abs(sc - gc), start)]
    found = False
    while heap:
        _, cur = heapq.heappop(heap)
        if seen[cur]:
            continue
        seen[cur] = 1
        if cur == goal:
            found = True
            break
        r, c = divmod(cur, cols)
        g0 = gscore[cur] + 1
        for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= nr < rows and 0 <= nc < cols:
                ni = nr * cols + nc
                if seen[ni] or grid[nr][nc] not in PASSABLE:
                    continue
                if g0 < gscore[ni]:
                    gscore[ni] = g0
                    prev[ni] = cur
                    heapq.heappush(heap, (g0 + abs(nr - gr) + abs(nc - gc), ni))
    if not found:
        return None
    path = []
    cur = goal
    while cur != -1:
        r, c = divmod(cur, cols)
        path.append((r, c))
        cur = prev[cur]
    path.reverse()
    return path


def next_waypoint(grid, me, goal_xy, tile=TILE):
    """给 me 规划下一步该往哪走（一个像素坐标点）。直线可走时直接返回目标。"""
    gx, gy = goal_xy
    if line_walkable(grid, me['x'], me['y'], gx, gy, tile):
        return gx, gy
    start = (int(me['y'] // tile), int(me['x'] // tile))
    goal = (int(gy // tile), int(gx // tile))
    p = bfs_path(grid, start, goal, tile)
    if p is None or len(p) <= 1:
        return gx, gy
    r, c = p[1]
    return c * tile + tile / 2.0, r * tile + tile / 2.0


def steer(grid, me, vx, vy, tile=TILE, look=28.0):
    """把期望方向 (vx,vy) 修正为不撞墙的方向（返回单位向量，找不到返回 0,0）。"""
    L = math.hypot(vx, vy)
    if L < 1e-9:
        return 0.0, 0.0
    ux, uy = vx / L, vy / L
    for a in (0, 20, -20, 40, -40, 65, -65, 90, -90, 130, -130):
        r = math.radians(a)
        c, s = math.cos(r), math.sin(r)
        nx = ux * c - uy * s
        ny = ux * s + uy * c
        px = me['x'] + nx * look
        py = me['y'] + ny * look
        if px < 16 or px > len(grid[0]) * tile - 16 or py < 16 or py > len(grid) * tile - 16:
            continue
        if passable_at(grid, px, py, tile):
            return nx, ny
    return 0.0, 0.0


def clear_line(grid, me, vx, vy, tile=TILE, look=34.0):
    """沿 (vx,vy) 方向看 look 距离内是否畅通。"""
    L = math.hypot(vx, vy)
    if L < 1e-9:
        return False
    ux, uy = vx / L, vy / L
    return passable_at(grid, me['x'] + ux * look, me['y'] + uy * look, tile)


# ---------------- 瞄准 ----------------
def lead_aim(me, target, bullet_speed, factor=1.0, extra=0.0):
    """算打移动目标的提前量角度（度）。"""
    d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
    t = d / bullet_speed + extra
    px, py = target['x'], target['y']
    for _ in range(3):
        px = target['x'] + target['vx'] * t * factor
        py = target['y'] + target['vy'] * t * factor
        t = math.hypot(px - me['x'], py - me['y']) / bullet_speed + extra
    return math.degrees(math.atan2(py - me['y'], px - me['x'])) % 360.0


def lead_point(me, target, bullet_speed, factor=1.0):
    d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
    t = d / bullet_speed
    px, py = target['x'], target['y']
    for _ in range(3):
        px = target['x'] + target['vx'] * t * factor
        py = target['y'] + target['vy'] * t * factor
        t = math.hypot(px - me['x'], py - me['y']) / bullet_speed
    return px, py


# ---------------- 走位 ----------------
def dodge(me, bullets, my_idx, radius=50.0, weight=2.2):
    """躲子弹：返回让开的位移方向（单位向量之和，可能为 0）。"""
    ax = ay = 0.0
    for b in bullets:
        if b['owner'] == my_idx:
            continue
        vx, vy = b['vx'], b['vy']
        sp = math.hypot(vx, vy)
        if sp < 1e-6:
            continue
        rx = me['x'] - b['x']
        ry = me['y'] - b['y']
        vv = vx * vx + vy * vy
        t = -(rx * vx + ry * vy) / vv
        if t < 0 or t > 1.0:
            continue
        cx = rx + vx * t
        cy = ry + vy * t
        d = math.hypot(cx, cy)
        if d > radius:
            continue
        nx = -vy / sp
        ny = vx / sp
        s = rx * nx + ry * ny
        if abs(s) < 4.0:
            s = ((480.0 - me['x']) * nx + (320.0 - me['y']) * ny) or 1.0
        sign = 1.0 if s >= 0 else -1.0
        urgency = max(0.0, 1.0 - t) * (1.0 - d / radius) * weight
        ax += nx * sign * urgency
        ay += ny * sign * urgency
    return ax, ay


def dodge_walls(grid, me, dx, dy, tile=TILE):
    """如果躲的方向会撞墙，就换一个能躲的方向。"""
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return 0.0, 0.0
    ux, uy = dx / L, dy / L
    for a in (0, 35, -35, 70, -70, 110, -110, 150, -150):
        r = math.radians(a)
        c, s = math.cos(r), math.sin(r)
        nx = ux * c - uy * s
        ny = ux * s + uy * c
        if passable_at(grid, me['x'] + nx * 26.0, me['y'] + ny * 26.0, tile):
            return nx, ny
    return 0.0, 0.0


def orbit_dir(me, target, ideal, side, radial_gain=1.0):
    """绕目标旋转：径向保持理想距离 + 切向绕圈。返回单位向量。"""
    dx = target['x'] - me['x']
    dy = target['y'] - me['y']
    d = math.hypot(dx, dy) or 1.0
    ux, uy = dx / d, dy / d
    radial = max(-1.0, min(1.0, (d - ideal) / 90.0))
    mx = ux * radial * radial_gain - uy * side
    my = uy * radial * radial_gain + ux * side
    L = math.hypot(mx, my) or 1.0
    return mx / L, my / L


def powerup_value(me, p, enemies):
    """简单评估一个道具值不值得去捡（返回 0~1 的吸引力）。"""
    d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
    base = {
        "heal": 1.0, "shield": 0.8, "damage": 0.9, "fire": 0.85,
        "speed": 0.75, "bounce": 0.55,
        "spread": 0.9, "freeze": 0.85, "invincible": 1.05, "magnet": 0.65,
    }.get(p.get('type'), 0.5)
    if p.get('type') == 'heal' and me['hp'] > 80:
        base *= 0.3
    # 离敌人太近会危险
    for e in enemies:
        if e.get('alive') and math.hypot(e['x'] - p['x'], e['y'] - p['y']) < 70:
            base *= 0.45
            break
    return base * max(0.0, 1.0 - d / 380.0)


# ==========================================================================
# 以下为「职能专精」bot 追加的公共战术件（只追加，不改上面旧函数的行为）
# ==========================================================================
DIRS16 = tuple((math.cos(math.radians(i * 22.5)), math.sin(math.radians(i * 22.5)))
               for i in range(16))


def cell_of(x, y, tile=TILE):
    """像素坐标 → 瓦片坐标 (row, col)。"""
    return int(y // tile), int(x // tile)


def ray_type(grid, x1, y1, x2, y2, tile=TILE, step=8.0):
    """沿线段找第一个挡子弹的格：0=畅通，1=砖，2=钢（水/草不挡）。DDA 网格步进。"""
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return EMPTY
    g = grid
    rows = len(g)
    cols = len(g[0])
    c = int(x1 // tile)
    r = int(y1 // tile)
    c2 = int(x2 // tile)
    r2 = int(y2 // tile)
    if not (0 <= r < rows and 0 <= c < cols):
        return STEEL
    step_c = 1 if dx > 0 else (-1 if dx < 0 else 0)
    step_r = 1 if dy > 0 else (-1 if dy < 0 else 0)
    if dx != 0:
        t_max_c = ((c + (1 if dx > 0 else 0)) * tile - x1) / dx
        t_delta_c = tile / abs(dx)
    else:
        t_max_c = float('inf')
        t_delta_c = float('inf')
    if dy != 0:
        t_max_r = ((r + (1 if dy > 0 else 0)) * tile - y1) / dy
        t_delta_r = tile / abs(dy)
    else:
        t_max_r = float('inf')
        t_delta_r = float('inf')
    guard = 0
    while guard < 800:
        guard += 1
        if r == r2 and c == c2:
            break
        if t_max_c < t_max_r:
            c += step_c
            t_max_c += t_delta_c
        else:
            r += step_r
            t_max_r += t_delta_r
        if 0 <= r < rows and 0 <= c < cols:
            tt = g[r][c]
            if tt == BRICK:
                return BRICK
            if tt == STEEL:
                return STEEL
        else:
            return STEEL
    if 0 <= r2 < rows and 0 <= c2 < cols:
        tt = g[r2][c2]
        if tt == BRICK:
            return BRICK
        if tt == STEEL:
            return STEEL
    return EMPTY


def first_block(grid, x1, y1, x2, y2, tile=TILE, step=8.0):
    """沿线段第一个挡子弹的格（DDA）。
    返回 (类型, 该格中心x, 该格中心y, 格中心到起点距离)；畅通返回 (0, 0, 0, 0)。
    """
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return EMPTY, 0.0, 0.0, 0.0
    g = grid
    rows = len(g)
    cols = len(g[0])
    c = int(x1 // tile)
    r = int(y1 // tile)
    c2 = int(x2 // tile)
    r2 = int(y2 // tile)
    step_c = 1 if dx > 0 else (-1 if dx < 0 else 0)
    step_r = 1 if dy > 0 else (-1 if dy < 0 else 0)
    if dx != 0:
        t_max_c = ((c + (1 if dx > 0 else 0)) * tile - x1) / dx
        t_delta_c = tile / abs(dx)
    else:
        t_max_c = float('inf')
        t_delta_c = float('inf')
    if dy != 0:
        t_max_r = ((r + (1 if dy > 0 else 0)) * tile - y1) / dy
        t_delta_r = tile / abs(dy)
    else:
        t_max_r = float('inf')
        t_delta_r = float('inf')
    guard = 0
    while guard < 800:
        guard += 1
        if r == r2 and c == c2:
            break
        if t_max_c < t_max_r:
            c += step_c
            t_max_c += t_delta_c
        else:
            r += step_r
            t_max_r += t_delta_r
        if 0 <= r < rows and 0 <= c < cols:
            tt = g[r][c]
        else:
            tt = STEEL
        if tt == BRICK or tt == STEEL:
            cx = c * tile + tile / 2.0
            cy = r * tile + tile / 2.0
            return tt, cx, cy, math.hypot(cx - x1, cy - y1)
    if 0 <= r2 < rows and 0 <= c2 < cols:
        tt = g[r2][c2]
        if tt == BRICK or tt == STEEL:
            cx = c2 * tile + tile / 2.0
            cy = r2 * tile + tile / 2.0
            return tt, cx, cy, math.hypot(cx - x1, cy - y1)
    return EMPTY, 0.0, 0.0, 0.0


def line_walkable(grid, x1, y1, x2, y2, tile=TILE, step=8.0):
    """两点之间坦克能否直线通过（砖/钢/水都挡，草可走）。DDA。"""
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return True
    g = grid
    rows = len(g)
    cols = len(g[0])
    c = int(x1 // tile)
    r = int(y1 // tile)
    c2 = int(x2 // tile)
    r2 = int(y2 // tile)
    if not (0 <= r < rows and 0 <= c < cols) or not (0 <= r2 < rows and 0 <= c2 < cols):
        return False

    def ok(rr, cc):
        tt = g[rr][cc]
        return tt == EMPTY or tt == GRASS

    if not ok(r, c) or not ok(r2, c2):
        return False
    step_c = 1 if dx > 0 else (-1 if dx < 0 else 0)
    step_r = 1 if dy > 0 else (-1 if dy < 0 else 0)
    if dx != 0:
        t_max_c = ((c + (1 if dx > 0 else 0)) * tile - x1) / dx
        t_delta_c = tile / abs(dx)
    else:
        t_max_c = float('inf')
        t_delta_c = float('inf')
    if dy != 0:
        t_max_r = ((r + (1 if dy > 0 else 0)) * tile - y1) / dy
        t_delta_r = tile / abs(dy)
    else:
        t_max_r = float('inf')
        t_delta_r = float('inf')
    guard = 0
    while (r != r2 or c != c2) and guard < 800:
        guard += 1
        if t_max_c < t_max_r:
            c += step_c
            t_max_c += t_delta_c
        else:
            r += step_r
            t_max_r += t_delta_r
        if 0 <= r < rows and 0 <= c < cols:
            if not ok(r, c):
                return False
        else:
            return False
    return True


def dir_ok(grid, x, y, ux, uy, step=20.0, lat=6.5, tile=TILE):
    """沿 (ux,uy) 走一小步会不会蹭墙：中心 + 两侧各一点都要可走。

    走廊只有 1 格宽（32px，坦克半径 12），这样能挡住「斜着蹭墙角」的方向。
    """
    L = math.hypot(ux, uy)
    if L < 1e-9:
        return False
    ux /= L
    uy /= L
    px = x + ux * step
    py = y + uy * step
    g = grid
    rows = len(g)
    cols = len(g[0])
    c = int(px // tile)
    r = int(py // tile)
    if not (0 <= r < rows and 0 <= c < cols):
        return False
    tt = g[r][c]
    if tt != EMPTY and tt != GRASS:
        return False
    nx = -uy * lat
    ny = ux * lat
    c = int((px + nx) // tile)
    r = int((py + ny) // tile)
    if not (0 <= r < rows and 0 <= c < cols):
        return False
    tt = g[r][c]
    if tt != EMPTY and tt != GRASS:
        return False
    c = int((px - nx) // tile)
    r = int((py - ny) // tile)
    if not (0 <= r < rows and 0 <= c < cols):
        return False
    tt = g[r][c]
    return tt == EMPTY or tt == GRASS


def threat_bullets(me, bullets, horizon=0.72, radius=76.0):
    """筛出「按我当前速度继续走会擦到我」的敌方子弹。"""
    out = []
    mx = me['x']
    my = me['y']
    mvx = me['vx']
    mvy = me['vy']
    for b in bullets:
        if b['team'] == me['team']:
            continue
        rvx = b['vx'] - mvx
        rvy = b['vy'] - mvy
        vv = rvx * rvx + rvy * rvy
        if vv < 1e-6:
            continue
        rx = b['x'] - mx
        ry = b['y'] - my
        t = -(rx * rvx + ry * rvy) / vv
        if t > horizon or t < -0.05:
            continue
        if t < 0.0:
            t = 0.0
        cx = rx + rvx * t
        cy = ry + rvy * t
        if cx * cx + cy * cy > radius * radius:
            continue
        out.append(b)
    return out


def step_safety(me, ux, uy, speed, threats, hit_r=18.5):
    """朝 (ux,uy) 以 speed 走 0.72s 时，离所有威胁子弹的最近距离。"""
    if not threats:
        return 999.0
    mx = me['x']
    my = me['y']
    safe = 999.0
    for b in threats:
        bx = b['x']
        by = b['y']
        bvx = b['vx']
        bvy = b['vy']
        md = 999.0
        for k in range(13):
            tt = 0.02 + k * 0.06
            ex = mx + ux * speed * tt - (bx + bvx * tt)
            ey = my + uy * speed * tt - (by + bvy * tt)
            dd = ex * ex + ey * ey
            if dd < md:
                md = dd
                if md < 1.0:
                    break
        md = math.sqrt(md)
        if md < safe:
            safe = md
    return safe


def pick_move(grid, me, desire, fallback, threats, speed, dodge_w=2.2,
              ally_pts=None, cont=0.14, extra_vec=None, extra_w=0.0,
              idle_bonus=0.0, juke=None, juke_w=0.0, hit_r=18.5):
    """从 16 个方向 + 原地里选一个：战术意图 / 躲弹 / 惯性 / 队友避让 综合打分。"""
    dvx, dvy = desire
    fvx, fvy = fallback
    sp = math.hypot(me['vx'], me['vy'])
    cvx = me['vx'] / sp if sp > 12.0 else 0.0
    cvy = me['vy'] / sp if sp > 12.0 else 0.0

    # 候选 0：原地不动。躲弹时可以是正确选择；hold 时加分（伏击者蹲草）
    safe0 = step_safety(me, 0.0, 0.0, 0.0, threats, hit_r)
    if safe0 < hit_r:
        score0 = -6.0 - (hit_r - safe0) * 0.12
    elif threats:
        score0 = min(1.0, (safe0 - hit_r) / 30.0) * dodge_w
    else:
        score0 = 0.0
    score0 += idle_bonus
    best = (0.0, 0.0)
    best_score = score0

    for ux, uy in DIRS16:
        if not dir_ok(grid, me['x'], me['y'], ux, uy):
            continue
        score = 0.72 * (ux * dvx + uy * dvy) + 0.28 * (ux * fvx + uy * fvy)
        if sp > 12.0:
            score += cont * (ux * cvx + uy * cvy)
        if extra_vec is not None:
            score += extra_w * (ux * extra_vec[0] + uy * extra_vec[1])
        if juke is not None:
            score += juke_w * (ux * juke[0] + uy * juke[1])
        if ally_pts:
            for ax, ay in ally_pts:
                adx = ax - me['x']
                ady = ay - me['y']
                ad2 = adx * adx + ady * ady
                if 1.0 < ad2 < 1600.0:
                    ad = math.sqrt(ad2)
                    toward = (ux * adx + uy * ady) / ad
                    if toward > 0.45:
                        score -= 1.1 * (1.0 - ad / 40.0) * toward
        if threats:
            safe = step_safety(me, ux, uy, speed, threats, hit_r)
            if safe < hit_r:
                score -= 6.0 + (hit_r - safe) * 0.12
            else:
                score += min(1.0, (safe - hit_r) / 30.0) * dodge_w
        if score > best_score:
            best_score = score
            best = (ux, uy)

    # 方向全被否决 / 贴墙角动不了时：先挪回所在格中心（格中心一定可走）
    if best == (0.0, 0.0) and not threats and idle_bonus <= 0.0:
        cr, cc = cell_of(me['x'], me['y'])
        ex = cc * TILE + TILE / 2.0 - me['x']
        ey = cr * TILE + TILE / 2.0 - me['y']
        L = math.hypot(ex, ey)
        if L > 2.0:
            return ex / L, ey / L
    return best


def open_dir(grid, me, away_from=None, prefer_center=True, probe=8):
    """挑一个「最空旷、有退路」的可行方向；away_from=(x,y) 时偏好远离它。"""
    best = (0.0, 0.0)
    bs = -1e18
    for ux, uy in DIRS16:
        if not dir_ok(grid, me['x'], me['y'], ux, uy):
            continue
        o = 0.0
        for i in range(1, probe + 1):
            if tile_at(grid, me['x'] + ux * i * 12.0, me['y'] + uy * i * 12.0) not in PASSABLE:
                break
            o += 1.0
        sc = o
        if away_from is not None:
            ax, ay = away_from
            dx = me['x'] - ax
            dy = me['y'] - ay
            L = math.hypot(dx, dy) or 1.0
            sc += 2.2 * (ux * dx / L + uy * dy / L)
        if prefer_center:
            cx = 480.0 - me['x']
            cy = 320.0 - me['y']
            L2 = math.hypot(cx, cy) or 1.0
            sc += 1.0 * (ux * cx / L2 + uy * cy / L2)
        if sc > bs:
            bs = sc
            best = (ux, uy)
    return best


def aim_for(me, target, bullet_speed, lead=1.0, comp=0.55, turn_rate=340.0):
    """带炮塔转向延迟补偿的提前量瞄准角（度）。"""
    rough = lead_aim(me, target, bullet_speed, lead, 0.0)
    err = abs(adiff(me['turret'], rough))
    extra = min(0.16, err / max(1.0, turn_rate) * comp)
    return lead_aim(me, target, bullet_speed, lead, extra)


def shot_ok(me, target, aim, d, tol=10.0, close_d=130.0, close_extra=5.0):
    """按「落点横向误差(px)」判断这一枪能不能开（炮塔当前角已基本对准）。"""
    err = abs(adiff(me['turret'], aim))
    err_px = d * math.sin(math.radians(min(err, 90.0)))
    return err_px <= tol + (close_extra if d < close_d else 0.0)


def aimed_at(shooter, tx, ty, tol=9.0):
    """shooter 的炮塔是否已经大致对准 (tx,ty)。"""
    return abs(adiff(shooter.get('turret', 0.0),
                     ang_to(shooter['x'], shooter['y'], tx, ty))) <= tol


def bullets_threatening(x, y, bullets, team, horizon=0.7, radius=26.0):
    """飞向 (x,y) 附近的敌方子弹数（用来判断队友是不是被集火）。"""
    n = 0
    for b in bullets:
        if b['team'] == team:
            continue
        vx = b['vx']
        vy = b['vy']
        vv = vx * vx + vy * vy
        if vv < 1e-6:
            continue
        rx = x - b['x']
        ry = y - b['y']
        t = (rx * vx + ry * vy) / vv
        if t < 0.0 or t > horizon:
            continue
        if math.hypot(rx - vx * t, ry - vy * t) <= radius:
            n += 1
    return n


def focus_enemy(s, max_dist=None):
    """本队当前集火标记 (state['focus']) 对应的敌人（存活）；无标记/已死/太远返回 None。"""
    f = s.get('focus')
    if f is None or f < 0:
        return None
    me = s['me']
    for e in s['enemies']:
        if e['idx'] == f:
            if max_dist is not None and math.hypot(e['x'] - me['x'], e['y'] - me['y']) > max_dist:
                return None
            return e
    return None


class TargetTracker:
    """跟踪当前目标的「抖步 / 开火时机」，用来反提前量和预判抖动。

    典型用法（每个 bot 持有一个实例）：
        jitter = self.tr.update(target, tick)          # 目标刚反向变向？
        if self.tr.juke_due(me, target, tick):          # 目标炮口快对准我？
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
        aim = tk.aim_for(me, target, bspeed, 0.5 if jitter else 0.96, 0.55)
    """

    def __init__(self):
        self.tv = (0.0, 0.0)
        self.flip_tick = -999
        self.fired_tick = -999
        self.next_juke = 0

    def reset(self):
        self.tv = (0.0, 0.0)
        self.flip_tick = -999
        self.fired_tick = -999
        self.next_juke = 0

    def update(self, target, tick):
        """喂入目标当前状态；返回目标是否正在高速抖步（刚反向变向）。"""
        tvx = target.get('vx', 0.0)
        tvy = target.get('vy', 0.0)
        pvx, pvy = self.tv
        sp1 = math.hypot(pvx, pvy)
        sp2 = math.hypot(tvx, tvy)
        if sp1 > 40.0 and sp2 > 40.0 and (pvx * tvx + pvy * tvy) < -0.35 * sp1 * sp2:
            self.flip_tick = tick
        self.tv = (tvx, tvy)
        if target.get('cooldown', 0.0) > 0.08:
            self.fired_tick = tick
        return tick - self.flip_tick < 16

    def juke_due(self, me, target, tick, tol=14.0, window=100, cooldown=0.13, gap=24):
        """目标最近开过火且炮口已快对准我的提前位置 → 该反向抖步了。"""
        if tick < self.next_juke:
            return False
        if target.get('cooldown', 0.0) >= cooldown:
            return False
        if tick - self.fired_tick > window:
            return False
        t_fl = math.hypot(target['x'] - me['x'], target['y'] - me['y']) / 500.0
        lx = me['x'] + me['vx'] * t_fl
        ly = me['y'] + me['vy'] * t_fl
        ea = ang_to(target['x'], target['y'], lx, ly)
        if abs(adiff(target['turret'], ea)) < tol:
            self.next_juke = tick + gap
            return True
        return False


class Mover:
    """寻路 + 走位 + 卡墙脱困，每个 bot 持有一个实例：mv = tk.Mover()。

    用法：
        d = mv.nav_dir(s, gx, gy)                 # 沿 BFS 格中心路径走向目标
        d2 = tk.orbit_dir(me, target, 190, side)  # 对枪时的绕圈意图
        mx, my = mv.move(s, d, d2)                # 综合躲弹/避让/脱困，返回 move 向量

    - nav_dir 会缓存 BFS 路径，只在目标格变化 / 走偏时重算；
    - move 自带「卡住 14 帧 → 随机可行方向脱困 12 帧」「被墙挡住时回格中心」；
    - 命中后调用 trigger_juke(tick) 可触发一次反向抖步（反提前量）。
    """

    def __init__(self):
        self.path = None
        self.path_goal = None
        self.px = None
        self.py = None
        self.last_mag = 0.0
        self.stuck = 0
        self.unstick_until = 0
        self.unstick = (0.0, 0.0)
        self.rng = 12345
        self.juke_until = 0
        self.juke_w = 0.7
        self.nav_fail = None

    def reset(self):
        self.path = None
        self.path_goal = None
        self.px = None
        self.py = None
        self.last_mag = 0.0
        self.stuck = 0
        self.unstick_until = 0
        self.unstick = (0.0, 0.0)
        self.juke_until = 0
        self.nav_fail = None

    def trigger_juke(self, tick, ticks=10):
        self.juke_until = max(self.juke_until, tick + ticks)
        self.stuck = 0

    @staticmethod
    def _goal_cell(grid, gx, gy):
        rows = len(grid)
        cols = len(grid[0])
        gr, gc = cell_of(gx, gy)
        if 0 <= gr < rows and 0 <= gc < cols and grid[gr][gc] in PASSABLE:
            return (gr, gc), False
        best = None
        best_d = 1e18
        for r in range(max(0, gr - 2), min(rows, gr + 3)):
            for c in range(max(0, gc - 2), min(cols, gc + 3)):
                if grid[r][c] in PASSABLE:
                    dd = (r - gr) ** 2 + (c - gc) ** 2
                    if dd < best_d:
                        best_d = dd
                        best = (r, c)
        return best, True

    def nav_dir(self, s, gx, gy):
        """沿 BFS 格中心路径走向 (gx,gy)，返回单位方向 (ux,uy)。"""
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        ct = cell_of(me['x'], me['y'])
        gt, sub = self._goal_cell(grid, gx, gy)
        if gt is None:
            return 0.0, 0.0
        want_x, want_y = (gt[1] * TILE + TILE / 2.0, gt[0] * TILE + TILE / 2.0) if sub else (gx, gy)
        nf = self.nav_fail
        if nf is not None and nf[0] == gt and tick - nf[1] < 18:
            dx = want_x - me['x']
            dy = want_y - me['y']
            L = math.hypot(dx, dy)
            return (dx / L, dy / L) if L > 1e-6 else (0.0, 0.0)
        # 直线可走时不走 BFS（大地图开阔地大幅提速）
        if line_walkable(grid, me['x'], me['y'], want_x, want_y):
            self.path = None
            self.path_goal = None
            dx = want_x - me['x']
            dy = want_y - me['y']
            L = math.hypot(dx, dy)
            if L > 1e-6:
                return dx / L, dy / L
        path = self.path
        if path is not None and self.path_goal == gt:
            if path[0] != ct:
                if ct in path:
                    path = path[path.index(ct):]
                else:
                    path = None
        else:
            path = None
        if path is None:
            path = bfs_path(grid, ct, gt)
            if path is None:
                self.nav_fail = (gt, tick)
                self.path = None
                self.path_goal = None
                dx = want_x - me['x']
                dy = want_y - me['y']
                L = math.hypot(dx, dy)
                return (dx / L, dy / L) if L > 1e-6 else (0.0, 0.0)
            self.nav_fail = None
        self.path = path
        self.path_goal = gt
        if path and len(path) >= 2:
            nr, nc = path[1]
            wx = nc * TILE + TILE / 2.0
            wy = nr * TILE + TILE / 2.0
            dx = wx - me['x']
            dy = wy - me['y']
            L = math.hypot(dx, dy)
            if L > 1e-6:
                return dx / L, dy / L
        dx = want_x - me['x']
        dy = want_y - me['y']
        L = math.hypot(dx, dy)
        if L > 1e-6:
            return dx / L, dy / L
        return 0.0, 0.0

    def move(self, s, desire, fallback=None, dodge_w=2.2, cont=0.14,
             avoid_ally=True, hold=0.0, extra_vec=None, extra_w=0.0):
        """综合走位：返回 (mx,my)，可直接放进 decide 的 "move"。"""
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        if fallback is None:
            fallback = desire
        dx, dy = desire
        fx, fy = fallback

        # ---- 卡住检测 / 脱困 ----
        if self.px is not None:
            moved = math.hypot(me['x'] - self.px, me['y'] - self.py)
            if moved < 0.3 and self.last_mag > 0.5:
                self.stuck += 1
            else:
                self.stuck = 0
        self.px = me['x']
        self.py = me['y']
        if tick >= self.unstick_until and self.stuck > 14:
            cand = []
            self.rng = (self.rng * 1103515245 + 12345) & 0x7FFFFFFF
            for ux2, uy2 in DIRS16:
                if dir_ok(grid, me['x'], me['y'], ux2, uy2, 20.0, 6.0):
                    cand.append((ux2, uy2))
            if cand:
                self.unstick = cand[self.rng % len(cand)]
                self.unstick_until = tick + 12
                self.stuck = 0
                self.path = None
                self.path_goal = None
                self.nav_fail = None
        if tick < self.unstick_until:
            if not dir_ok(grid, me['x'], me['y'], self.unstick[0], self.unstick[1], 18.0, 5.0):
                self.unstick_until = tick
            else:
                dx, dy = self.unstick
                fx, fy = self.unstick
                hold = 0.0

        threats = threat_bullets(me, s['bullets'])
        ally_pts = [(a['x'], a['y']) for a in s['allies']] if (avoid_ally and s['allies']) else None
        juke = None
        jw = 0.0
        if tick < self.juke_until:
            sp = math.hypot(me['vx'], me['vy'])
            if sp > 20.0:
                juke = (-me['vx'] / sp, -me['vy'] / sp)
                jw = self.juke_w
        mx, my = pick_move(grid, me, (dx, dy), (fx, fy), threats, me['speed'],
                           dodge_w, ally_pts, cont, extra_vec, extra_w,
                           hold, juke, jw)
        self.last_mag = math.hypot(mx, my)
        return mx, my
