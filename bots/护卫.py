# -*- coding: utf-8 -*-
"""
护卫 —— 保镖型
选一个最需要保护的队友（残血 / 远程 / 被集火），站到「队友 ↔ 最近敌人」之间挡枪

实现要点：
  * 保护对象评分：残血 + 正飞向他的子弹数 + 敌人炮口是否瞄着他 + 贴脸敌人 +
    离敌方更远（后排/远程）+ 离自己近；带滞后，不会频繁换人。
  * 站位：在保护对象朝最近敌人的方向上 66px 处找可走、有射界的卡位点；
    队友被贴近时优先卡到中间，平时贴着卡位点左右横移，不挡队友路。
  * 目标：优先打威胁保护对象的敌人（离队友近 / 炮口瞄着队友 / 正在打队友）。
  * 道具：优先护盾 / 治疗（自己挨打多，护盾能多挡几发）；其它道具只顺路捡。
  * 没有队友时保护自己：中距离谨慎对射 + 优先保命道具 + 有退路才后撤。
"""
import math

import tankkit as tk

NAME = "护卫"
TAG = "护卫"
DESC = "保镖：卡在队友与敌人之间挡枪，优先清除威胁队友的敌人"
COLOR = "#4dd0e1"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4

GUARD_R = 66.0             # 卡位点离保护对象的距离
SELF_IDEAL = 195.0


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.lock = None
        self.ehp = 100.0
        self.protect_idx = None
        self.protect_until = 0
        self.protect_hist = {}    # 保护对象 idx -> 保护帧数（角色验证用）
        self.spot = None
        self.spot_key = None
        self.spot_tick = -999
        self.near_ticks = 0       # 离保护对象 <= 95px 的帧数
        self.between_ticks = 0    # 卡在保护对象与最近敌人之间的帧数
        self.guard_ticks = 0      # 有保护对象的总帧数
        self.focus_use_ticks = 0  # 把集火目标当作自己目标的帧数（协作验证用）
        self.pickup_ticks = 0     # 去捡道具的决策帧数（角色验证用）
        self.pu_id = None
        self.pu_info = {}

    # ---------- 选保护对象 ----------
    def _pick_protectee(self, s):
        me = s['me']
        allies = s['allies']
        tick = s['tick']
        if not allies:
            self.protect_idx = None
            return None
        if self.protect_idx is not None and tick < self.protect_until:
            for a in allies:
                if a['idx'] == self.protect_idx:
                    return a
        enemies = s['enemies']
        ds = []
        for a in allies:
            de = min((math.hypot(a['x'] - e['x'], a['y'] - e['y']) for e in enemies), default=999.0)
            ds.append(de)
        mean_d = sum(ds) / len(ds) if ds else 0.0
        best = None
        bs = -1e18
        for a, de in zip(allies, ds):
            hp_frac = a['hp'] / max(1.0, a['max_hp'])
            incoming = tk.bullets_threatening(a['x'], a['y'], s['bullets'], me['team'], 0.7, 26.0)
            aimed = 0
            near = 0
            for e in enemies:
                d_e = math.hypot(e['x'] - a['x'], e['y'] - a['y'])
                if d_e < 360.0 and tk.aimed_at(e, a['x'], a['y'], 10.0):
                    aimed += 1
                if d_e < 150.0:
                    near += 1
            need = (1.0 - hp_frac) * 2.3 + incoming * 0.85 + aimed * 0.40 + near * 0.45
            if de > mean_d + 40.0:
                need += 0.45          # 离敌人更远：多半是后排/远程，优先保
            elif de < mean_d - 40.0:
                need -= 0.25
            d_me = math.hypot(a['x'] - me['x'], a['y'] - me['y'])
            if d_me < 180.0:
                need += 0.30
            elif d_me > 380.0:
                need -= 0.55
            if a['idx'] == self.protect_idx:
                need += 0.35
            if need > bs:
                bs = need
                best = a
        if best is not None:
            self.protect_idx = best['idx']
            self.protect_until = tick + 14
        return best

    # ---------- 选卡位点：保护对象与最近敌人之间 ----------
    def _threat_for(self, s, protectee):
        enemies = s['enemies']
        if not enemies:
            return None
        return min(enemies, key=lambda e: (e['x'] - protectee['x']) ** 2
                   + (e['y'] - protectee['y']) ** 2)

    def _choose_spot(self, s, protectee, threat):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        key = (protectee['idx'], threat['idx'], int(protectee['x'] // TILE),
               int(protectee['y'] // TILE), int(threat['x'] // TILE), int(threat['y'] // TILE),
               int(me['x'] // TILE), int(me['y'] // TILE))
        if self.spot is not None and self.spot_key == key and tick - self.spot_tick < 10:
            return self.spot
        ax, ay = protectee['x'], protectee['y']
        ex, ey = threat['x'], threat['y']
        dx, dy = ex - ax, ey - ay
        dd = math.hypot(dx, dy)
        if dd < 1e-6:
            ux, uy = 1.0, 0.0
        else:
            ux, uy = dx / dd, dy / dd
        best = None
        bs = -1e18
        rows = len(grid)
        cols = len(grid[0])
        for dist in (64.0, 56.0, 72.0, 48.0, 80.0, 90.0):
            for ang in (0.0, 16.0, -16.0, 32.0, -32.0, 52.0, -52.0, 76.0, -76.0):
                r = math.radians(ang)
                cs, sn = math.cos(r), math.sin(r)
                vx = ux * cs - uy * sn
                vy = ux * sn + uy * cs
                px = ax + vx * dist
                py = ay + vy * dist
                if px < 18.0 or px > 942.0 or py < 18.0 or py > 622.0:
                    continue
                c = int(px // TILE)
                rr = int(py // TILE)
                if not (0 <= rr < rows and 0 <= c < cols) or grid[rr][c] not in (T_EMPTY, T_GRASS):
                    continue
                if math.hypot(px - ex, py - ey) < 34.0:
                    continue
                sc = -abs(ang) * 0.75 - abs(dist - GUARD_R) * 0.65
                if tk.line_walkable(grid, ax, ay, px, py):
                    sc += 22.0            # 确实在队友与敌人之间，没被墙隔开
                walk_me = tk.line_walkable(grid, me['x'], me['y'], px, py)
                if walk_me:
                    sc += 26.0
                if tk.ray_type(grid, px, py, ex, ey) == 0:
                    sc += 30.0            # 站这里能打到威胁
                if math.hypot(px - ax, py - ay) < 44.0:
                    sc -= 25.0
                if sc > bs:
                    bs = sc
                    best = (px, py)
        self.spot = best
        self.spot_key = key
        self.spot_tick = tick
        return best

    # ---------- 目标：优先威胁保护对象的敌人 ----------
    def _pick_target(self, s, protectee):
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
            sc = d * 0.65
            if protectee is not None:
                dpa = math.hypot(e['x'] - protectee['x'], e['y'] - protectee['y'])
                sc += dpa * 0.85
                if dpa < 140.0:
                    sc -= 75.0
                if tk.aimed_at(e, protectee['x'], protectee['y'], 12.0):
                    sc -= 55.0
                if tk.bullets_threatening(protectee['x'], protectee['y'], s['bullets'],
                                          me['team'], 0.6, 24.0) > 0:
                    sc -= 25.0
            else:
                sc += d * 0.35
            if ray == 0:
                sc -= 45.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 55.0
            if e['idx'] == fidx:
                sc -= 70.0
            if e['idx'] == self.lock:
                sc -= 15.0
            if sc < bs:
                bs = sc
                best = e
        if best is not None:
            self.lock = best['idx']
        return best

    # ---------- 道具：护盾/治疗优先 ----------
    def _pick_pu(self, s, protectee, hp_frac, urgent):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        ct = tk.cell_of(me['x'], me['y'])
        if not s['powerups']:
            self.pu_id = None
            return None
        if len(self.pu_info) > 60:
            self.pu_info.clear()
        best = None
        ba = -1e9
        for p in s['powerups']:
            pid = p['id']
            ptype = p['type']
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            if d > (380.0 if ptype in ('heal', 'shield') else 240.0):
                continue
            info = self.pu_info.get(pid)
            if info is None or tick - info[1] > 75:
                path = tk.bfs_path(grid, ct, tk.cell_of(p['x'], p['y']))
                info = (path is not None, tick, (len(path) - 1) if path else 0)
                self.pu_info[pid] = info
            ok, _, steps = info
            if not ok:
                continue
            eta = steps * TILE / max(60.0, me['speed']) * 1.08 + 0.25
            if eta > p['ttl'] - 0.30:
                continue
            val = tk.powerup_value(me, p, s['enemies'])
            if ptype in ('heal', 'shield'):
                # 保命道具优先：把 powerup_value 的距离衰减补回来（TTL / 别离队仍会约束）
                val = max(val / max(0.12, 1.0 - d / 380.0), 0.50)
            elif val <= 0.005:
                continue
            pref = {'heal': 2.00, 'shield': 1.90, 'damage': 0.85, 'fire': 0.85,
                    'speed': 0.65, 'bounce': 0.45}.get(ptype, 0.7)
            if ptype == 'heal':
                if hp_frac > 0.86:
                    continue
                pref *= 0.55 + 1.9 * (1.0 - hp_frac)
                if hp_frac < 0.55:
                    pref *= 1.55
            elif ptype == 'shield':
                if me['shield'] > 45.0:
                    continue
                if me['shield'] < 10.0:
                    pref *= 1.35
            if protectee is not None:
                if math.hypot(protectee['x'] - p['x'], protectee['y'] - p['y']) > 420.0:
                    continue
                if ptype in ('heal', 'shield'):
                    # 保命道具优先：护航中只要保护对象还没到生死关头，也尽量去拿
                    if urgent and d > 250.0 and protectee['hp'] < 42.0:
                        continue
                elif urgent or d > 150.0:
                    continue
            attr = val * 1600.0 * pref - d * 0.50 - eta * 22.0
            if pid == self.pu_id:
                attr += 55.0
            if attr > ba:
                ba = attr
                best = p
        if best is None or ba < 70.0:
            self.pu_id = None
            return None
        self.pu_id = best['id']
        return best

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
            self.side_until = tick + 28 + self.rng % 28
        ehp = me['hp'] + me['shield']
        if ehp < self.ehp - 0.5:
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 28
        self.ehp = ehp

        protectee = self._pick_protectee(s)
        target = self._pick_target(s, protectee)
        if s.get('focus') == target['idx']:
            self.focus_use_ticks += 1
        jitter = self.tr.update(target, tick)
        if self.tr.juke_due(me, target, tick):
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 26

        d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
        los = tk.ray_type(grid, me['x'], me['y'], target['x'], target['y']) == 0
        threat = self._threat_for(s, protectee) if protectee is not None else target
        urgent = False
        if protectee is not None:
            self.guard_ticks += 1
            self.protect_hist[self.protect_idx] = self.protect_hist.get(self.protect_idx, 0) + 1
            dd = math.hypot(me['x'] - protectee['x'], me['y'] - protectee['y'])
            if dd <= 95.0:
                self.near_ticks += 1
            if dd <= 115.0 and threat is not None:
                ax, ay = protectee['x'], protectee['y']
                ex, ey = threat['x'], threat['y']
                vx, vy = ex - ax, ey - ay
                vv = vx * vx + vy * vy
                if vv > 1.0:
                    tproj = ((me['x'] - ax) * vx + (me['y'] - ay) * vy) / vv
                    perp = math.hypot((me['x'] - ax) - vx * tproj, (me['y'] - ay) - vy * tproj)
                    if 0.02 <= tproj <= 0.96 and perp <= 32.0:
                        self.between_ticks += 1
            d_t = math.hypot(me['x'] - threat['x'], me['y'] - threat['y']) if threat else 999.0
            d_pt = math.hypot(protectee['x'] - threat['x'], protectee['y'] - threat['y']) if threat else 999.0
            if d_pt < 130.0 or tk.bullets_threatening(protectee['x'], protectee['y'], s['bullets'],
                                                      me['team'], 0.6, 26.0) > 0:
                urgent = True

        # ---- 瞄准 / 开火（只打有视线的；砖墙交给爆破手） ----
        lead_f = 0.50 if jitter else 0.95
        aim = tk.aim_for(me, target, bspeed, lead_f, 0.60, const['turret_turn'])
        fire = False
        if los:
            fire = tk.shot_ok(me, target, aim, d, 10.2 + (2.0 if jitter else 0.0), 130.0, 6.0)

        # ---- 道具 ----
        pu = self._pick_pu(s, protectee, hp_frac, urgent)
        if pu is not None:
            self.pickup_ticks += 1

        # ---- 走位 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        desire = fallback = (0.0, 0.0)

        if pu is not None:
            desire = fallback = self.mv.nav_dir(s, pu['x'], pu['y'])
        elif protectee is not None:
            # 保镖模式：卡到保护对象与最近敌人之间
            spot = self._choose_spot(s, protectee, threat) if threat is not None else None
            if spot is not None:
                sx, sy = spot[0] - me['x'], spot[1] - me['y']
                ds = math.hypot(sx, sy)
                if ds > 16.0:
                    if tk.line_walkable(grid, me['x'], me['y'], spot[0], spot[1]):
                        desire = fallback = (sx / ds, sy / ds)
                    else:
                        desire = fallback = self.mv.nav_dir(s, spot[0], spot[1])
                else:
                    # 到位后保持卡位，带一点横移（别站成死靶）
                    desire = (sx / max(ds, 1.0) * 0.8 + tx * 0.5,
                              sy / max(ds, 1.0) * 0.8 + ty * 0.5)
                    fallback = (tx, ty)
                if urgent and ds > 8.0:
                    if tk.line_walkable(grid, me['x'], me['y'], spot[0], spot[1]):
                        desire = fallback = (sx / ds, sy / ds)
                    else:
                        desire = fallback = self.mv.nav_dir(s, spot[0], spot[1])
            else:
                desire = fallback = self.mv.nav_dir(s, protectee['x'], protectee['y'])
        else:
            # 没有队友：保护自己（谨慎中距离 + 保命优先）
            ideal = SELF_IDEAL
            band = 36.0
            delta = d - ideal
            retreat = d < 92.0 or (hp_frac < 0.36 and target['hp'] > me['hp'] + 8.0)
            if los:
                if retreat:
                    desire = (-ux + tx * 0.5, -uy + ty * 0.5)
                    fallback = tk.open_dir(grid, me, away_from=(target['x'], target['y']))
                elif delta > band:
                    if tk.line_walkable(grid, me['x'], me['y'], target['x'], target['y']):
                        desire = (ux + tx * 0.45, uy + ty * 0.45)
                        fallback = (ux, uy)
                    else:
                        desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
                else:
                    radial = max(-1.0, min(1.0, delta / band))
                    desire = (ux * radial * 0.9 + tx * 1.02, uy * radial * 0.9 + ty * 1.02)
                    if delta > 8.0:
                        fallback = (ux, uy)
                    elif delta < -8.0:
                        fallback = (-ux, -uy)
                    else:
                        fallback = desire
            else:
                desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.65, cont=0.14)
        return {"move": [mx, my], "aim": aim, "fire": fire}
