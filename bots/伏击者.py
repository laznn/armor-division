# -*- coding: utf-8 -*-
"""
伏击者 —— 伏击型
草丛刺客：找敌人会经过的草格埋伏，静默预瞄，等敌人靠近就贴脸爆发

实现要点：
  * 用 BFS 把所有可达草格按「离最近敌人 ~210px、在敌人来路上、离中场近、成片」
    打分，挑一个埋伏点；太近（<110px）会先被发现，扣分。
  * 进草后停住不露头、炮塔预瞄目标；草内不开火，除非：
      - 敌人贴近（<=185px）/ 敌人也进草；
      - 敌人炮口已经锁定自己或自己刚中弹（已暴露）。
  * 敌人进入 ~185px：贴脸爆发（近身绕打），敌人跑远（>270px）就收手。
  * 中弹暴露 / 敌人走远（>390px）就重新挑一个更近的草丛换位置。
  * 无草可蹲时退回中距离对射，保证 1v1 也能打。
"""
import math
from collections import deque

import tankkit as tk

NAME = "伏击者"
TAG = "伏击"
DESC = "草丛刺客：蹲草静默预瞄，等敌人靠近就贴脸爆发"
COLOR = "#a78bfa"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4


def _bfs_dist(grid, start):
    """从 start 出发的 4 邻 BFS 距离表 {cell: steps}（只走空地/草）。"""
    rows = len(grid)
    cols = len(grid[0])
    dist = {start: 0}
    q = deque([start])
    while q:
        r, c = q.popleft()
        nd = dist[(r, c)] + 1
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in dist \
                    and grid[nr][nc] in (T_EMPTY, T_GRASS):
                dist[(nr, nc)] = nd
                q.append((nr, nc))
    return dist


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.lock = None
        self.ehp = 100.0
        self.grass_cells = None
        self.ambush_cell = None
        self.ambush_until = 0
        self.burst_until = 0
        self.hit_until = 0
        self.grass_ticks = 0      # 在草里的决策帧数（角色验证用）
        self.hold_ticks = 0       # 草里静默蹲守帧数
        self.burst_ticks = 0      # 贴脸爆发帧数
        self.focus_use_ticks = 0  # 把集火目标当作自己目标的帧数（协作验证用）

    # ---------- 目标 ----------
    def _pick_target(self, s):
        me = s['me']
        grid = s['grid']
        focus = tk.focus_enemy(s)
        fidx = None
        if focus is not None:
            df = math.hypot(focus['x'] - me['x'], focus['y'] - me['y'])
            if df <= 430.0 or focus['hp'] <= 40.0:
                fidx = focus['idx']
        # 有可见敌人时优先打看得见的（别盯着墙后的集火目标发呆）
        any_vis = False
        for e in s['enemies']:
            if math.hypot(e['x'] - me['x'], e['y'] - me['y']) <= 420.0 \
                    and tk.ray_type(grid, me['x'], me['y'], e['x'], e['y']) == 0:
                any_vis = True
                break
        best = None
        bs = 1e18
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            ray = tk.ray_type(grid, me['x'], me['y'], e['x'], e['y'])
            sc = d - (me['max_hp'] - e['hp']) * 0.45
            if ray == 0:
                sc -= 70.0
            elif any_vis:
                sc += 85.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 55.0
            if e['idx'] == fidx:
                sc -= 55.0
            if e['idx'] == self.lock:
                sc -= 16.0
            if sc < bs:
                bs = sc
                best = e
        if best is not None:
            self.lock = best['idx']
        return best

    # ---------- 选埋伏的草格 ----------
    def _choose_grass(self, s):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        enemies = s['enemies']
        if self.grass_cells is None:
            self.grass_cells = [(r, c) for r in range(len(grid))
                                for c in range(len(grid[0])) if grid[r][c] == T_GRASS]
        cells = self.grass_cells
        if not cells:
            self.ambush_cell = None
            return None
        ct = tk.cell_of(me['x'], me['y'])
        dm = _bfs_dist(grid, ct)
        # 最近敌人来我这边的 BFS 路线：草格在路线上 = 敌人会经过
        e0 = min(enemies, key=lambda e: (e['x'] - me['x']) ** 2 + (e['y'] - me['y']) ** 2)
        ep = tk.bfs_path(grid, tk.cell_of(e0['x'], e0['y']), ct)
        ep_set = set(ep) if ep else set()
        my_ed = math.hypot(e0['x'] - me['x'], e0['y'] - me['y'])
        cur = tk.cell_of(me['x'], me['y'])
        best = None
        bs = -1e18
        for (r, c) in cells:
            steps = dm.get((r, c))
            if steps is None:
                continue
            cx = c * TILE + TILE / 2.0
            cy = r * TILE + TILE / 2.0
            ed = 1e9
            los_from_enemy = False
            for e in enemies:
                dd = math.hypot(e['x'] - cx, e['y'] - cy)
                if dd < ed:
                    ed = dd
                if tk.ray_type(grid, e['x'], e['y'], cx, cy) == 0:
                    los_from_enemy = True
            # 我跑到草格的 ETA vs 敌人摸到草格附近的 ETA：跑不过敌人就别选
            eta_me = steps * TILE / 150.0 * 1.1 + 0.30
            eta_enemy = ed / 150.0 * 1.25
            sc = -abs(ed - 250.0) * 0.55 - steps * 2.8
            sc -= max(0.0, eta_me - eta_enemy + 0.8) * 45.0
            if ed < 110.0:
                sc -= 130.0
            if not los_from_enemy:
                sc += 55.0              # 敌人看不到草里，才会傻乎乎摸过来
            nbr = 0
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]) and grid[nr][nc] == T_GRASS:
                    nbr += 1
            if nbr >= 1:
                sc += 20.0
            sc -= 0.02 * math.hypot(cx - 480.0, cy - 320.0)   # 中场附近，敌人更可能经过
            if (r, c) in ep_set:
                sc += 65.0
            if ed < my_ed - 30.0:
                sc += 42.0
            if (r, c) == cur:
                sc += 90.0
                if tick < self.hit_until:
                    sc -= 170.0         # 刚在草里挨打：赶紧换一个
            if sc > bs:
                bs = sc
                best = (r, c)
        self.ambush_cell = best
        return best

    def _refresh_grass(self, s, in_grass, d, burst):
        tick = s['tick']
        me = s['me']
        if self.ambush_cell is not None and tick < self.ambush_until:
            return
        if in_grass and d <= 390.0 and not burst and tick >= self.hit_until:
            # 还没暴露、敌人也不远：继续蹲当前草丛
            self.ambush_cell = tk.cell_of(me['x'], me['y'])
            self.ambush_until = tick + 80
            return
        if burst and tick < self.burst_until:
            self.ambush_until = max(self.ambush_until, self.burst_until)
            return
        self._choose_grass(s)
        self.ambush_until = tick + 80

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
            self.side_until = tick + 28 + self.rng % 26
        ehp = me['hp'] + me['shield']
        if ehp < self.ehp - 0.5:
            self.hit_until = tick + 32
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
        los = tk.ray_type(grid, me['x'], me['y'], target['x'], target['y']) == 0
        in_grass = tk.tile_at(grid, me['x'], me['y']) == T_GRASS
        enemy_in_grass = False
        for e in enemies:
            if math.hypot(e['x'] - me['x'], e['y'] - me['y']) <= 260.0 \
                    and tk.tile_at(grid, e['x'], e['y']) == T_GRASS:
                enemy_in_grass = True
                break
        if d <= 185.0 or (enemy_in_grass and d <= 240.0):
            self.burst_until = tick + 80
        burst = tick < self.burst_until or (in_grass and d <= 190.0)
        exposed = los and (tick < self.hit_until or tk.aimed_at(target, me['x'], me['y'], 12.0))
        if exposed and d <= 330.0:
            self.burst_until = max(self.burst_until, tick + 28)
            burst = True
        engage = burst or exposed or (los and d <= 260.0)
        fighting = engage

        if in_grass:
            self.grass_ticks += 1
        self._refresh_grass(s, in_grass, d, burst)
        cell = self.ambush_cell
        cell_xy = (cell[1] * TILE + TILE / 2.0, cell[0] * TILE + TILE / 2.0) if cell else None

        # ---- 瞄准：无论开不开火都先预瞄目标 ----
        lead_f = 0.50 if jitter else 0.96
        aim = tk.aim_for(me, target, bspeed, lead_f, 0.55, const['turret_turn'])

        # ---- 开火：草内静默；贴脸/敌人进草/已暴露/近距离有视线才开 ----
        fire = False
        if los:
            if in_grass:
                if burst or enemy_in_grass or exposed or d <= 260.0:
                    fire = tk.shot_ok(me, target, aim, d, 9.8 + (2.0 if jitter else 0.0), 135.0, 7.0)
            else:
                fire = tk.shot_ok(me, target, aim, d, 10.3 + (2.0 if jitter else 0.0), 130.0, 6.0)
        if in_grass and not fire:
            self.hold_ticks += 1
        if burst:
            self.burst_ticks += 1

        # ---- 走位 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        desire = fallback = (0.0, 0.0)
        hold = 0.0

        if fighting:
            # 贴脸爆发：近身绕打
            ideal = 128.0 if d < 185.0 else 182.0
            band = 28.0
            delta = d - ideal
            if d < 60.0:
                desire = (-ux + tx * 0.4, -uy + ty * 0.4)
                fallback = (-ux, -uy)
            elif delta > band:
                if tk.line_walkable(grid, me['x'], me['y'], target['x'], target['y']):
                    desire = (ux + tx * 0.45, uy + ty * 0.45)
                    fallback = (ux, uy)
                else:
                    desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
            else:
                radial = max(-1.0, min(1.0, delta / band))
                desire = (ux * radial * 0.95 + tx * 1.02, uy * radial * 0.95 + ty * 1.02)
                if delta > 8.0:
                    fallback = (ux, uy)
                elif delta < -8.0:
                    fallback = (-ux, -uy)
                else:
                    fallback = desire
            if hp_frac < 0.22 and target['hp'] > me['hp'] + 8.0:
                desire = (-ux + tx * 0.5, -uy + ty * 0.5)
                fallback = tk.open_dir(grid, me, away_from=(target['x'], target['y']))
        elif in_grass:
            if cell is not None and tk.cell_of(me['x'], me['y']) != cell and cell_xy is not None:
                desire = fallback = self.mv.nav_dir(s, cell_xy[0], cell_xy[1])
            else:
                # 停住不露头，炮塔预瞄；躲弹交给 Mover
                desire = fallback = (0.0, 0.0)
                hold = 0.46
        else:
            cell_dist = math.hypot(cell_xy[0] - me['x'], cell_xy[1] - me['y']) if cell_xy else 1e9
            if cell is not None and not (los and d < 230.0 and cell_dist > 140.0):
                desire = fallback = self.mv.nav_dir(s, cell_xy[0], cell_xy[1])
            else:
                # 没草可蹲 / 草太远而敌人已贴上来：正常中距离对射
                ideal = 178.0
                band = 32.0
                delta = d - ideal
                retreat = d < 78.0 or (hp_frac < 0.24 and target['hp'] > me['hp'] + 6.0)
                if retreat:
                    desire = (-ux + tx * 0.45, -uy + ty * 0.45)
                    fallback = tk.open_dir(grid, me, away_from=(target['x'], target['y']))
                elif delta > band:
                    if tk.line_walkable(grid, me['x'], me['y'], target['x'], target['y']):
                        desire = (ux + tx * 0.5, uy + ty * 0.5)
                        fallback = (ux, uy)
                    else:
                        desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
                else:
                    radial = max(-1.0, min(1.0, delta / band))
                    desire = (ux * radial * 0.9 + tx * 1.0, uy * radial * 0.9 + ty * 1.0)
                    if delta > 8.0:
                        fallback = (ux, uy)
                    elif delta < -8.0:
                        fallback = (-ux, -uy)
                    else:
                        fallback = desire

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.5, cont=0.12, hold=hold)
        return {"move": [mx, my], "aim": aim, "fire": fire}
