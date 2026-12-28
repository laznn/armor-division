# -*- coding: utf-8 -*-
"""第三代 12 款多复杂度 AI 共享驾驶核心（低级 0~3 / 中级 4~7 / 高级 8~11）。"""
import math
import tankkit as k


def _bank_shot(grid, m, tx, ty, reach):
    """寻找一次钢墙正面折射可命中目标的瞄准点。"""
    x, y = m['x'], m['y']
    _, cx, cy, _ = k.first_block(grid, x, y, tx, ty)
    if not cx:
        return None
    best = None
    for vert in (True, False):
        u, v = (x, y) if vert else (y, x)
        p, q = (tx, ty) if vert else (ty, tx)
        base = cx if vert else cy
        for off in (-96, -64, -32, 0, 32, 64, 96):
            face = base + off
            sgn = 1 if face > u else -1
            face -= 16 * sgn
            if (face - p) * sgn <= 1 or (face - u) * sgn <= 1:
                continue
            cross = v + (q - v) * (face - u) / (2 * face - u - p)
            if not 5 < cross % 32 < 27:
                continue
            wall = (face + sgn, cross) if vert else (cross, face + sgn)
            if k.tile_at(grid, *wall) != k.STEEL:
                continue
            hx, hy = (face - sgn, cross) if vert else (cross, face - sgn)
            dist = math.hypot(x - hx, y - hy) + math.hypot(tx - hx, ty - hy)
            if dist <= reach and (best is None or dist < best[0]):
                if k.los(grid, x, y, hx, hy) and k.los(grid, hx, hy, tx, ty):
                    best = (dist, hx, hy)
    return best


class V3Driver:
    """role: 0..3 低级 | 4..7 中级 | 8..11 高级。"""
    role = 0

    def __init__(self):
        self.nav = k.Mover()
        self.lock = None
        self.vel_hist = {}

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d - hp * .6

    def decide(self, s):
        m, g, c = s['me'], s['grid'], s['const']
        r = self.role
        allies = [a for a in s['allies'] if a['idx'] != m['idx']]
        enemies = s['enemies']
        if not enemies:
            return dict(move=self.nav.nav_dir(s, s['arena']['w'] * .5, s['arena']['h'] * .5),
                        aim=m['turret'], fire=False)

        spd = c['bullet_speed']
        reach = spd * c['bullet_ttl']
        x, y = m['x'], m['y']

        # 低级拾荒手(2)优先捡道具
        if r == 2 and s['powerups']:
            pu = min(s['powerups'], key=lambda p: math.hypot(p['x'] - x, p['y'] - y))
            if math.hypot(pu['x'] - x, pu['y'] - y) < 340:
                mv = self.nav.nav_dir(s, pu['x'], pu['y'])
                e0 = enemies[0]
                aim0 = k.ang_to(x, y, e0['x'], e0['y'])
                return dict(move=mv, aim=aim0, fire=k.los(g, x, y, e0['x'], e0['y']) and k.dist(m, e0) <= reach)

        best_sc, target = -1e18, enemies[0]
        for e in enemies:
            d = max(1.0, k.dist(m, e))
            hp = e['hp'] + e['shield']
            lanes = inc = risk = 0.0
            if r >= 8:
                for a in allies:
                    if abs(a['x'] - x) + abs(a['y'] - y) < 800 and k.los(g, a['x'], a['y'], e['x'], e['y']):
                        lanes += 1
                for b in s['bullets']:
                    if b['team'] == m['team']:
                        ax, ay = e['x'] - b['x'], e['y'] - b['y']
                        tvx, tvy = b['vx'] - e['vx'], b['vy'] - e['vy']
                        t = (ax * tvx + ay * tvy) / max(1.0, tvx * tvx + tvy * tvy)
                        if 0 < t < .45 and math.hypot(ax - tvx * t, ay - tvy * t) < 16:
                            inc += b['damage']
                risk = e['damage'] / (.6 + e['cooldown'])
            sc = self.score_target(s, m, e, d, hp, lanes, inc, risk)
            if r >= 4:
                sc += 210 * k.los(g, x, y, e['x'], e['y']) - 160 * (d > reach) + 20 * (self.lock == e['idx'])
            if r >= 8:
                sc += 85 * (0 < hp - inc <= m['damage'] * 1.1) - 110 * (inc >= hp)
            if sc > best_sc:
                best_sc, target = sc, e

        e = target
        self.lock = e['idx']
        d = k.dist(m, e)

        # 提前量系数：低级 0~0.3，中级 0.65~0.85，高级 0.95~1.0 并带变速衰减
        lead = (0.0, 0.15, 0.10, 0.28, 0.72, 0.65, 0.80, 0.76, 1.0, 0.96, 0.95, 1.0)[r]
        if r >= 8:
            prev = self.vel_hist.get(self.lock)
            self.vel_hist[self.lock] = (s['time'], e['vx'], e['vy'])
            if prev and s['time'] - prev[0] < .28:
                dv = math.hypot(prev[1] - e['vx'], prev[2] - e['vy'])
                lead *= max(.35, 1.0 - dv / 240.0)
        px, py = k.lead_point(m, e, spd, lead) if lead > .01 else (e['x'], e['y'])
        if r >= 4 and not k.los(g, e['x'], e['y'], px, py):
            px, py = e['x'], e['y']

        tile, bx, by, blen = k.first_block(g, x, y, px, py)
        dist_shot = math.hypot(px - x, py - y)
        clear = not tile
        # 高级镜面师(9)主动找钢墙弹射
        if not clear and r in (9, 10) and m['bounce'] and m['cooldown'] < .3:
            bs = _bank_shot(g, m, px, py, reach)
            if bs:
                dist_shot, px, py = bs
                clear = True
        # 中/高级遇砖墙主动破壁
        if not clear and tile == k.BRICK and (r == 5 or r >= 8 or blen < 105):
            dist_shot, px, py = blen, bx, by
            clear = True

        aim = k.ang_to(x, y, px, py)
        tol = 16 if r < 4 else (11 if r < 8 else 8.5)
        fire = clear and dist_shot <= reach + 10 and k.shot_ok(m, e, aim, dist_shot, tol=tol)

        # 走位：低级直走/微摆，中级风筝+躲弹，高级保排/绕后/残血拉扯+高权重躲弹
        ideal = min(reach * .78, (80, 260, 170, 240, 290, 120, 185, 200, 410, 265, 220, 135)[r])
        if r >= 8 and (m['hp'] < m['max_hp'] * .35 or m['cooldown'] > .55):
            ideal += 95
        side = 1 if (m['idx'] + (r % 2)) % 2 == 0 else -1
        if r == 11 and allies:
            # 幽影刺：沿侧翼绕后切入
            cx = sum(a['x'] for a in allies) / len(allies)
            cy = sum(a['y'] for a in allies) / len(allies)
            side = 1 if (e['y'] - y) * (cx - x) > (e['x'] - x) * (cy - y) else -1

        guard_target = None
        if r in (7, 10) and allies:
            weak_ally = min(allies, key=lambda a: a['hp'] / max(1.0, a['max_hp']))
            if k.dist(m, weak_ally) > 135:
                guard_target = weak_ally

        if guard_target is not None:
            mv = self.nav.nav_dir(s, guard_target['x'], guard_target['y'])
        elif not clear:
            mv = self.nav.nav_dir(s, e['x'], e['y'])
        elif r == 1 and d > 210:
            mv = [0.0, 0.0]
        else:
            mv = k.orbit_dir(m, e, ideal, side * (.10 if r < 4 else .68))

        if r >= 4:
            mv = self.nav.move(s, mv, dodge_w=1.8 if r < 8 else 3.4)
        return dict(move=mv, aim=aim, fire=fire, focus=self.lock if r >= 8 else None)
