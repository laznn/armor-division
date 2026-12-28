# -*- coding: utf-8 -*-
"""
爆破手 —— 工兵型
拆墙开路：优先打穿「挡在敌我之间 / 敌人掩体」的砖墙，为队伍撕开进攻路线

实现要点：
  * 用「砖墙可拆」的加权 Dijkstra（空地 1 格 = 1 分，砖 = 5 分，钢/水不可过）
    找突破路线；普通 BFS 走不通 / 绕太远时，就走到砖前把墙打穿。
  * 没视线且弹道上第一块是砖：停下来瞄砖块中心开火（先确认炮口方向第一块
    确实是砖，绝不对钢墙浪费子弹）。
  * 突破路线的下一格如果是砖，也先打掉再通过；砖碎了路线自动更新。
  * 有视线就正常中距离对射（和游击队一样会绕圈、躲弹、反提前量）。
  * 目标优先本队集火标记（state['focus']），其次残血 / 有视线 / 已锁定的敌人。
"""
import heapq
import math

import tankkit as tk

NAME = "爆破手"
TAG = "工兵"
DESC = "拆墙开路：打穿挡路的砖墙，为队伍撕开进攻路线"
COLOR = "#ffa94d"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4

BRICK_COST = 5.0          # 拆一格砖在寻路里的代价（约等于绕 5 格）
IDEAL = 175.0             # 有视线时的对射距离
BAND = 32.0
BRICK_RANGE = 300.0       # 直接挡路的砖在这个距离内就拆
BREAK_HOLD = 125.0        # 离砖这么近就停下来专心拆


def _breach_path(grid, start, goal):
    """加权最短路：空地/草 1 分，砖 5 分，钢/水不可过。返回 [(r,c),...] 或 None。"""
    rows = len(grid)
    cols = len(grid[0])
    sr, sc = start
    gr, gc = goal
    if not (0 <= sr < rows and 0 <= sc < cols):
        return None
    if not (0 <= gr < rows and 0 <= gc < cols):
        return None
    if grid[gr][gc] not in (T_EMPTY, T_GRASS):
        best = None
        bd = 1e9
        for r in range(max(0, gr - 2), min(rows, gr + 3)):
            for c in range(max(0, gc - 2), min(cols, gc + 3)):
                if grid[r][c] in (T_EMPTY, T_GRASS):
                    dd = (r - gr) ** 2 + (c - gc) ** 2
                    if dd < bd:
                        bd = dd
                        best = (r, c)
        if best is None:
            return None
        gr, gc = best
        goal = best
    if start == goal:
        return [start]
    dist = {start: 0.0}
    prev = {}
    pq = [(0.0, start)]
    while pq:
        d, cur = heapq.heappop(pq)
        if d > dist.get(cur, 1e18) + 1e-9:
            continue
        if cur == goal:
            break
        r, c = cur
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            t = grid[nr][nc]
            if t == T_BRICK:
                w = BRICK_COST
            elif t in (T_EMPTY, T_GRASS):
                w = 1.0
            else:
                continue
            nd = d + w
            if nd < dist.get((nr, nc), 1e18) - 1e-9:
                dist[(nr, nc)] = nd
                prev[(nr, nc)] = cur
                heapq.heappush(pq, (nd, (nr, nc)))
    if goal not in dist:
        return None
    path = []
    cur = goal
    while cur != start:
        path.append(cur)
        cur = prev[cur]
    path.append(start)
    path.reverse()
    return path


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.lock = None
        self.ehp = 100.0
        self.bp = None            # 突破路径缓存
        self.bp_key = None
        self.bp_tick = -999
        self.pu_id = None
        self.pu_cache = {}
        self.brick_fire = 0       # 决策里「瞄准砖块开火」的次数（角色验证用）
        self.focus_use_ticks = 0  # 把集火目标当作自己目标的帧数（协作验证用）

    # ---------- 目标：集火标记优先 ----------
    def _pick_target(self, s):
        me = s['me']
        grid = s['grid']
        focus = tk.focus_enemy(s)
        fidx = None
        if focus is not None:
            df = math.hypot(focus['x'] - me['x'], focus['y'] - me['y'])
            if df <= 460.0 or focus['hp'] <= 40.0:
                fidx = focus['idx']
        best = None
        bs = 1e18
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            ray = tk.ray_type(grid, me['x'], me['y'], e['x'], e['y'])
            sc = d - (me['max_hp'] - e['hp']) * 0.45
            if ray == 0:
                sc -= 70.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 65.0
            if e['idx'] == fidx:
                sc -= 85.0
            if e['idx'] == self.lock:
                sc -= 18.0
            if sc < bs:
                bs = sc
                best = e
        if best is not None:
            self.lock = best['idx']
        return best

    # ---------- 小顺路道具：只捡近的保命/强化 ----------
    def _pick_pu(self, s, d_enemy, hp_frac):
        me = s['me']
        best = None
        ba = -1e9
        for p in s['powerups']:
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            if d > 150.0 or d / max(30.0, me['speed']) > p['ttl'] * 0.9:
                continue
            val = tk.powerup_value(me, p, s['enemies'])
            if p['type'] == 'heal':
                val *= 0.5 + 1.7 * (1.0 - hp_frac)
            elif p['type'] == 'shield':
                val *= 1.2
            elif p['type'] == 'bounce':
                val *= 0.5
            a = val * 700.0 - d * 1.4 - d_enemy * 0.15
            if a > ba:
                ba = a
                best = p
        if best is None or ba < 80.0:
            self.pu_id = None
            return None
        ok = self.pu_cache.get(best['id'])
        if ok is None:
            ok = tk.bfs_path(s['grid'], tk.cell_of(me['x'], me['y']),
                             tk.cell_of(best['x'], best['y'])) is not None
            self.pu_cache[best['id']] = ok
        if not ok:
            return None
        self.pu_id = best['id']
        return best

    # ---------- 突破寻路 ----------
    def _breach(self, s, gx, gy):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        ct = tk.cell_of(me['x'], me['y'])
        gt = tk.cell_of(gx, gy)
        if not (0 <= gt[0] < len(grid) and 0 <= gt[1] < len(grid[0])):
            return None
        if self.bp is not None and self.bp_key == (ct, gt) and 0 <= tick - self.bp_tick < 8:
            return self.bp
        p = _breach_path(grid, ct, gt)
        self.bp = p
        self.bp_key = (ct, gt)
        self.bp_tick = tick
        return p

    def _brick_aim(self, grid, me, bx, by):
        """瞄砖块中心；确认炮口方向第一块挡子弹的确实是砖。返回 (角度, 可打, 距离)。"""
        aim = tk.ang_to(me['x'], me['y'], bx, by)
        a = math.radians(aim)
        ex = me['x'] + math.cos(a) * 430.0
        ey = me['y'] + math.sin(a) * 430.0
        bt, cx, cy, bd = tk.first_block(grid, me['x'], me['y'], ex, ey)
        if bt == T_BRICK:
            return tk.ang_to(me['x'], me['y'], cx, cy), True, bd
        return aim, False, 0.0

    # ---------- 主决策 ----------
    def decide(self, s):
        me = s['me']
        grid = s['grid']
        enemies = s['enemies']
        tick = s['tick']
        if not enemies:
            return {"move": [0.0, 0.0], "aim": me['turret'], "fire": False}
        const = s['const']
        bspeed = const['bullet_speed']
        hp_frac = me['hp'] / max(1.0, me['max_hp'])
        if tick >= self.side_until:
            self.rng = (self.rng * 1103515245 + 12345) & 0x7FFFFFFF
            self.side = -self.side
            self.side_until = tick + 30 + self.rng % 26
        ehp = me['hp'] + me['shield']
        if ehp < self.ehp - 0.5:
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 28
        self.ehp = ehp

        target = self._pick_target(s)
        if s.get('focus') == target['idx']:
            self.focus_use_ticks += 1
        jitter = self.tr.update(target, tick)
        if self.tr.juke_due(me, target, tick):
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 26
        d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
        bt, bx, by, bd = tk.first_block(grid, me['x'], me['y'], target['x'], target['y'])
        los = bt == 0

        # ---- 选一块要拆的砖 ----
        brick = None                       # (bx, by, 近似距离)
        bp = None
        if not los:
            if bt == T_BRICK and bd <= BRICK_RANGE:
                brick = (bx, by, bd)
            else:
                bp = self._breach(s, target['x'], target['y'])
                if bp and len(bp) >= 2:
                    nr, nc = bp[1]
                    if grid[nr][nc] == T_BRICK:
                        bx2 = nc * TILE + TILE / 2.0
                        by2 = nr * TILE + TILE / 2.0
                        brick = (bx2, by2, math.hypot(bx2 - me['x'], by2 - me['y']))
                if brick is None and bt == T_BRICK and bd <= 420.0:
                    brick = (bx, by, bd)   # 突破路线没砖，但直线上近处有砖：拆它更快

        # ---- 瞄准 / 开火 ----
        aim = tk.aim_for(me, target, bspeed, 0.50 if jitter else 0.96, 0.55, const['turret_turn'])
        fire = False
        brick_aiming = False
        brick_dist = 0.0
        if brick is not None:
            baim, ok_brick, bdist = self._brick_aim(grid, me, brick[0], brick[1])
            if ok_brick:
                aim = baim
                brick_aiming = True
                brick_dist = bdist
                if tk.shot_ok(me, target, aim, bdist, 9.5, 0.0, 0.0):
                    fire = True
                    self.brick_fire += 1
        elif los:
            fire = tk.shot_ok(me, target, aim, d, 10.0 + (2.0 if jitter else 0.0), 130.0, 6.0)

        # ---- 道具（只顺路） ----
        pu = self._pick_pu(s, d, hp_frac)

        # ---- 走位意图 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        desire = fallback = (0.0, 0.0)
        hold = 0.0
        if pu is not None and d > 90.0:
            desire = fallback = self.mv.nav_dir(s, pu['x'], pu['y'])
        elif brick_aiming:
            # 拆墙：远就靠近，近就停下专心打砖（躲弹仍由 Mover 负责）
            if brick_dist > BREAK_HOLD:
                if tk.line_walkable(grid, me['x'], me['y'],
                                    me['x'] + (brick[0] - me['x']) * 0.8,
                                    me['y'] + (brick[1] - me['y']) * 0.8):
                    dx = brick[0] - me['x']
                    dy = brick[1] - me['y']
                    L = math.hypot(dx, dy) or 1.0
                    desire = fallback = (dx / L, dy / L)
                else:
                    desire = fallback = self.mv.nav_dir(s, brick[0], brick[1])
            else:
                desire = fallback = (0.0, 0.0)
                hold = 0.12
        elif los:
            delta = d - IDEAL
            retreat = d < 78.0 or (hp_frac < 0.22 and target['hp'] > me['hp'] + 6.0)
            if retreat:
                desire = (-ux + tx * 0.45, -uy + ty * 0.45)
                fallback = (-ux, -uy)
            elif delta > BAND:
                if tk.line_walkable(grid, me['x'], me['y'], target['x'], target['y']):
                    desire = (ux + tx * 0.5, uy + ty * 0.5)
                    fallback = (ux, uy)
                else:
                    desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
            else:
                radial = max(-1.0, min(1.0, delta / BAND))
                desire = (ux * radial * 0.9 + tx * 1.05, uy * radial * 0.9 + ty * 1.05)
                if delta > 8.0:
                    fallback = (ux, uy)
                elif delta < -8.0:
                    fallback = (-ux, -uy)
                else:
                    fallback = desire
        else:
            # 没视线、也没有可拆的砖：沿突破路线 / 普通寻路绕过去
            if bp is None:
                bp = self._breach(s, target['x'], target['y'])
            if bp and len(bp) >= 2:
                nr, nc = bp[1]
                wx = nc * TILE + TILE / 2.0
                wy = nr * TILE + TILE / 2.0
                dx = wx - me['x']
                dy = wy - me['y']
                L = math.hypot(dx, dy)
                if L > 1e-6:
                    desire = fallback = (dx / L, dy / L)
                else:
                    desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
            else:
                desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.45, cont=0.12, hold=hold)
        return {"move": [mx, my], "aim": aim, "fire": fire}
