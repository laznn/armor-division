# -*- coding: utf-8 -*-
"""
全能·大师 —— 全能型
动态控距 + 提前量预判 + 躲弹 + 卡视野，综合最强

风格：在「均衡」的框架上再进一步——更长的侧移节奏、更积极的躲弹、更准的抖步预判、更聪明地打穿砖墙、更积极抢高价值道具、队友不抢目标（集火）。

v2 迷宫图通用内核（每个 bot 独立一份，方便单独调参）：
  * 用 tankkit.bfs_path 在格子上寻路，沿「格中心」走，不会卡 1 格宽走廊；
  * 16 方向采样走位：先剔除会撞墙的方向，再综合 战术意图 / 躲弹预判 / 队友避让 / 惯性；
  * 瞄准：lead_aim 提前量 + 炮塔转向延迟补偿，按「预测落点误差(px)」决定是否开火；
  * 没有视线时：若弹道上是砖墙就开火打穿（钢墙不打），同时继续绕路；
  * 多敌人：按 距离 / 残血 / 有无视线 / 队友抢目标 打分选目标；
  * 道具：用 tankkit.powerup_value 评估，顺路且划算才去，BFS 确认可达；
  * 队友：走位时对 40px 内的队友做软避让，不会堵在队友屁股后面。
"""
import math
import tankkit as tk

NAME = "全能·大师"
TAG = "全能"
DESC = "动态控距 + 提前量预判 + 躲弹 + 卡视野，综合最强"
COLOR = "#ff7ac0"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4
T_PASS = (T_EMPTY, T_GRASS)

P = {
    # --- 走位：偏近的中距离 + 高切向绕圈（比均衡更敢压）---
    'ideal': 170.0, 'band': 40.0, 'radial_gain': 0.90, 'strafe': 1.25,
    'retreat_dist': 78.0, 'retreat_hp': 0.18,
    # --- 瞄准：提前量 + 炮塔转向延迟补偿；目标抖步时保留 60% 提前量 ---
    'lead': 0.97, 'turn_comp': 0.55,
    'miss_tol': 9.5, 'close_d': 120.0, 'close_extra': 6.0,
    'jitter_lead': 0.60, 'jitter_win': 18,
    'brick_fire': True, 'brick_dist': 290.0, 'brick_ang': 8.0, 'smart_brick': True,
    'water_hold': True, 'water_hold_max': 240.0,
    # --- 躲弹：更高安全权重 + 低惯性，反瞄准抖动更果断 ---
    'dodge_w': 3.0, 'cont': 0.08,
    'flip_lo': 36, 'flip_hi': 72,
    'juke': 0.9, 'juke_ticks': 11,
    # --- 目标/道具：集火残血/有视线的目标，高价值道具最积极 ---
    'hp_w': 0.65, 'los_bonus': 85.0, 'kill_bonus': 100.0,
    'ally_target_pen': 0.0, 'lock_bonus': 35.0,
    'pu_bias': 1.15, 'pu_gain': 45.0, 'pu_lock': 45.0, 'pu_risk_d': 95.0,
    'pu_pref': {'heal': 1.25, 'shield': 1.15, 'damage': 1.2, 'fire': 1.15,
                'speed': 1.0, 'bounce': 0.7},
    'dynamic_ideal': False,
}

# 16 个候选移动方向（22.5° 一档，含正方向与斜向）
_DIRS = tuple((math.cos(math.radians(i * 22.5)), math.sin(math.radians(i * 22.5)))
              for i in range(16))


# ====================== 基础几何 / 地图 ======================
def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _tile(grid, x, y):
    c = int(x // TILE)
    r = int(y // TILE)
    if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
        return grid[r][c]
    return T_STEEL


def _cell(x, y):
    return int(y // TILE), int(x // TILE)


def _ray_type(grid, x1, y1, x2, y2):
    """沿线段看第一个挡子弹的格：0=畅通，1=砖，2=钢（水/草不挡）。"""
    dx = x2 - x1
    dy = y2 - y1
    d = math.hypot(dx, dy)
    if d < 2.0:
        return 0
    n = int(d / 8.0)
    if n < 1:
        n = 1
    for i in range(1, n + 1):
        t = i / n
        tt = _tile(grid, x1 + dx * t, y1 + dy * t)
        if tt == T_BRICK:
            return T_BRICK
        if tt == T_STEEL:
            return T_STEEL
    return 0


def _first_block(grid, x1, y1, x2, y2):
    """沿线段找第一个挡子弹的格，返回 (类型, 该格中心x, 该格中心y)；没有则 (0, 0, 0)。"""
    dx = x2 - x1
    dy = y2 - y1
    d = math.hypot(dx, dy)
    if d < 2.0:
        return 0, 0.0, 0.0
    n = int(d / 8.0)
    if n < 1:
        n = 1
    for i in range(1, n + 1):
        t = i / n
        px = x1 + dx * t
        py = y1 + dy * t
        tt = _tile(grid, px, py)
        if tt == T_BRICK or tt == T_STEEL:
            c = int(px // TILE)
            r = int(py // TILE)
            return tt, c * TILE + TILE / 2.0, r * TILE + TILE / 2.0
    return 0, 0.0, 0.0


def _walkable(grid, x1, y1, x2, y2):
    """两点之间坦克能不能直线走过去（水/墙都不行）。"""
    dx = x2 - x1
    dy = y2 - y1
    d = math.hypot(dx, dy)
    if d < 10.0:
        return True
    n = int(d / 8.0)
    for i in range(1, n):
        t = i / n
        if _tile(grid, x1 + dx * t, y1 + dy * t) not in T_PASS:
            return False
    return True


def _can_step(grid, x, y, ux, uy, step=23.0, lat=7.0):
    """沿 (ux,uy) 走一小步会不会蹭墙：中心点 + 两侧各一个点都要可走。

    走廊只有 1 格宽（32px，坦克半径 12），这样能挡住「斜着蹭墙角」的方向。
    """
    px = x + ux * step
    py = y + uy * step
    if _tile(grid, px, py) not in T_PASS:
        return False
    nx = -uy * lat
    ny = ux * lat
    if _tile(grid, px + nx, py + ny) not in T_PASS:
        return False
    if _tile(grid, px - nx, py - ny) not in T_PASS:
        return False
    return True


# ====================== 躲弹 ======================
def _threats(me, bullets, horizon=0.72, radius=76.0):
    """筛出「按我当前速度继续走会擦到我」的敌方子弹（含提前量瞄我的）。"""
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
        rx = mx - b['x']
        ry = my - b['y']
        t = -(rx * rvx + ry * rvy) / vv
        if t > horizon or t < -0.05:
            continue
        if t < 0.0:
            t = 0.0
        cx = rx + rvx * t
        cy = ry + rvy * t
        if math.hypot(cx, cy) > radius:
            continue
        out.append(b)
    return out


def _safety(me, ux, uy, speed, threats, hit_r=18.5):
    """我朝 (ux,uy) 以 speed 走 0.72s 时，离所有威胁子弹的最近距离。"""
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
        for k in range(0, 13):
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


def _choose_move(grid, me, desire, fallback, threats, speed, dodge_w,
                 ally_pts=None, cont=0.16, juke_vec=None, juke_w=0.0):
    """采样 16 个方向，综合 战术进度 / 躲弹安全 / 惯性 / 队友 打分。"""
    dvx, dvy = desire
    fvx, fvy = fallback
    sp = math.hypot(me['vx'], me['vy'])
    cvx = me['vx'] / sp if sp > 12.0 else 0.0
    cvy = me['vy'] / sp if sp > 12.0 else 0.0
    best = None
    best_score = -1e9

    # 候选 0：原地不动（死路被逼时别硬顶敌人；也算一种躲弹选择）
    safe0 = _safety(me, 0.0, 0.0, 0.0, threats)
    if safe0 < 18.5:
        score0 = -6.0 - (18.5 - safe0) * 0.12
    elif threats:
        score0 = min(1.0, (safe0 - 18.5) / 30.0) * dodge_w
    else:
        score0 = 0.0
    best_score = score0
    best = (0.0, 0.0)

    for ux, uy in _DIRS:
        if not _can_step(grid, me['x'], me['y'], ux, uy):
            continue
        score = 0.72 * (ux * dvx + uy * dvy) + 0.28 * (ux * fvx + uy * fvy)
        if sp > 12.0:
            score += cont * (ux * cvx + uy * cvy)
        if juke_vec is not None:
            score += juke_w * (ux * juke_vec[0] + uy * juke_vec[1])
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
            safe = _safety(me, ux, uy, speed, threats)
            if safe < 18.5:
                score -= 6.0 + (18.5 - safe) * 0.12
            else:
                score += min(1.0, (safe - 18.5) / 30.0) * dodge_w
        if score > best_score:
            best_score = score
            best = (ux, uy)
    return best


# ====================== AI ======================
class TankAI:
    def __init__(self):
        self.path = None
        self.path_goal = None
        self.side = 1.0
        self.side_until = 0
        self.rng = 12345
        self.first = True
        self.pu_id = None
        self.pu_cache = {}
        self.prev_x = None
        self.prev_y = None
        self.last_mag = 0.0
        self.stuck = 0
        self.unstick_until = 0
        self.unstick = (0.0, 0.0)
        self.juke_until = 0
        self.juke_ready = 0
        self.t_fired_tick = -999
        self.t_flip_tick = -999
        self.prev_tv = (0.0, 0.0)
        self.prev_ehp = 100.0
        self.lock_idx = None
        self.last_los_tick = -999

    # ---------- 目标选择 ----------
    def _pick_target(self, s):
        me = s['me']
        grid = s['grid']
        best = None
        best_score = 1e18
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            sc = d
            sc -= (me['max_hp'] - e['hp']) * P['hp_w']
            ray = _ray_type(grid, me['x'], me['y'], e['x'], e['y'])
            if ray == 0:
                sc -= P['los_bonus']
            if e['hp'] <= me['damage'] + 0.01:
                sc -= P['kill_bonus']
            sc += e['shield'] * 0.25
            if d < 90.0:
                sc -= 60.0
            for a in s['allies']:
                if (a['x'] - e['x']) ** 2 + (a['y'] - e['y']) ** 2 < d * d:
                    sc += P['ally_target_pen']
                    break
            if e['idx'] == self.lock_idx:
                sc -= P['lock_bonus']
            # 联合作战/团队集火：优先打队伍标记的目标（太远则忽略）
            if s.get('focus') == e['idx'] and d <= 680.0:
                sc -= P.get('focus_bonus', 230.0)
            if sc < best_score:
                best_score = sc
                best = e
        if best is not None:
            self.lock_idx = best['idx']
        return best

    # ---------- 道具 ----------
    def _pick_powerup(self, s, d_enemy, hp_frac):
        ps = s['powerups']
        if not ps:
            self.pu_id = None
            return None
        me = s['me']
        grid = s['grid']
        spd = me['speed']
        best = None
        best_attr = -1e9
        for p in ps:
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            if d / max(30.0, spd) > p['ttl'] * 0.92:
                continue
            val = tk.powerup_value(me, p, s['enemies'])
            pref = P['pu_pref'].get(p['type'], 1.0)
            if p['type'] == 'heal':
                val *= 0.65 + 1.5 * (1.0 - hp_frac)
            elif p['type'] == 'shield' and me['shield'] >= 40.0:
                val *= 0.5
            attr = val * 700.0 * pref * P['pu_bias'] - d * 0.8 - d_enemy * 0.10
            if p['type'] not in ('heal', 'shield') and d_enemy < P['pu_risk_d']:
                attr -= 120.0
            if p['id'] == self.pu_id:
                attr += P['pu_lock']
            for a in s['allies']:
                if (a['x'] - p['x']) ** 2 + (a['y'] - p['y']) ** 2 < (d * 0.75) ** 2:
                    attr -= 150.0
                    break
            if attr > best_attr:
                best_attr = attr
                best = p
        if best is None or best_attr < P['pu_gain']:
            self.pu_id = None
            return None
        pid = best['id']
        ok = self.pu_cache.get(pid)
        if ok is None:
            ct = _cell(me['x'], me['y'])
            pt = _cell(best['x'], best['y'])
            ok = tk.bfs_path(grid, ct, pt) is not None
            if len(self.pu_cache) > 40:
                self.pu_cache.clear()
            self.pu_cache[pid] = ok
        if not ok:
            self.pu_id = None
            return None
        self.pu_id = pid
        return best

    # ---------- 寻路跟随 ----------
    def _nav_dir(self, s, goal_xy):
        me = s['me']
        grid = s['grid']
        ct = _cell(me['x'], me['y'])
        gx, gy = goal_xy
        gt = _cell(gx, gy)
        if _tile(grid, gx, gy) not in T_PASS:
            gt = ct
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
            path = tk.bfs_path(grid, ct, gt)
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
                return (dx / L, dy / L), (dx / L, dy / L)
        dx = gx - me['x']
        dy = gy - me['y']
        L = math.hypot(dx, dy)
        if L > 1e-6:
            return (dx / L, dy / L), (dx / L, dy / L)
        return (0.0, 0.0), (0.0, 0.0)

    # ---------- 瞄准 / 开火 ----------
    def _aim(self, me, target, d, bspeed, jitter=False):
        lf = P['lead']
        if jitter:
            # 目标在高速来回变向（抖步）：提前量不可靠，往当前点收
            lf *= P['jitter_lead']
        rough = tk.lead_aim(me, target, bspeed, lf, 0.0)
        err = abs(tk.adiff(me['turret'], rough))
        extra = min(0.16, err / 340.0 * P['turn_comp'])
        return tk.lead_aim(me, target, bspeed, lf, extra)

    def _should_fire(self, s, me, target, aim, d, ray, los, hp_frac, target_jitter=False):
        grid = s['grid']
        err = abs(tk.adiff(me['turret'], aim))
        if los:
            err_px = d * math.sin(math.radians(min(err, 90.0)))
            tol = P['miss_tol']
            if d < P['close_d']:
                tol += P['close_extra']
            if hp_frac < 0.25:
                tol += 1.5
            if target_jitter:
                tol += 2.0
            return err_px <= tol
        # 没有视线：只有当炮口方向弹道上确实是砖墙时才开火（打穿它）
        if ray == T_BRICK and P['brick_fire'] and d <= P['brick_dist']:
            if err <= P['brick_ang']:
                a = math.radians(aim)
                L = min(d + 36.0, P['brick_dist'])
                bx = me['x'] + math.cos(a) * L
                by = me['y'] + math.sin(a) * L
                if _ray_type(grid, me['x'], me['y'], bx, by) == T_BRICK:
                    return True
        return False

    # ---------- 主决策 ----------
    def decide(self, s):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        enemies = s['enemies']
        if not enemies:
            return {"move": [0.0, 0.0], "aim": me['turret'], "fire": False}
        if self.first:
            self.first = False
            self.rng = 7919 + s['my_idx'] * 104729
            self.side = 1.0 if s['my_idx'] % 2 == 0 else -1.0

        const = s['const']
        bspeed = const['bullet_speed']
        target = self._pick_target(s)
        d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
        ray = _ray_type(grid, me['x'], me['y'], target['x'], target['y'])
        los = ray == 0
        if los:
            self.last_los_tick = tick
        hp_frac = me['hp'] / max(1.0, me['max_hp'])

        # ---- 侧移方向定时翻转（让敌人提前量落空）----
        if tick >= self.side_until:
            self.rng = (self.rng * 1103515245 + 12345) & 0x7FFFFFFF
            span = max(1, P['flip_hi'] - P['flip_lo'] + 1)
            self.side = -self.side
            self.side_until = tick + P['flip_lo'] + (self.rng % span)

        # ---- 被击中 / 敌人炮口快对准我 → 抖一下（反提前量）----
        ehp_now = me['hp'] + me['shield']
        if ehp_now < self.prev_ehp - 0.5:
            self.juke_until = tick + P['juke_ticks']
            self.side = -self.side
            self.side_until = tick + P['flip_lo']
        self.prev_ehp = ehp_now
        # 记录「目标最近真的开过火」：一直不开火（比如瞄不准）的敌人不值得抖
        if target['cooldown'] > 0.08:
            self.t_fired_tick = tick
        # 目标是否在高速抖步（速度频繁反向）
        tvx = target['vx']
        tvy = target['vy']
        pvx, pvy = self.prev_tv
        sp1 = math.hypot(pvx, pvy)
        sp2 = math.hypot(tvx, tvy)
        if sp1 > 40.0 and sp2 > 40.0 and (pvx * tvx + pvy * tvy) < -0.35 * sp1 * sp2:
            self.t_flip_tick = tick
        self.prev_tv = (tvx, tvy)
        target_jitter = (tick - self.t_flip_tick) < P['jitter_win']
        if (P['juke'] > 0.0 and tick >= self.juke_until and tick >= self.juke_ready
                and target['cooldown'] < 0.13 and tick - self.t_fired_tick < 100):
            t_fl = d / bspeed
            leadx = me['x'] + me['vx'] * t_fl
            leady = me['y'] + me['vy'] * t_fl
            ea = tk.ang_to(target['x'], target['y'], leadx, leady)
            if abs(tk.adiff(target['turret'], ea)) < 14.0:
                self.juke_until = tick + P['juke_ticks']
                self.juke_ready = tick + P['juke_ticks'] + 14
                self.side = -self.side
                self.side_until = tick + P['flip_lo']

        aim = self._aim(me, target, d, bspeed, target_jitter)
        fire = self._should_fire(s, me, target, aim, d, ray, los, hp_frac, target_jitter)
        if P['smart_brick'] and ray == T_BRICK and d <= P['brick_dist']:
            # 瞄准挡路的砖块中心，稳定打穿（比朝移动目标预判更靠谱）
            bt, bx, by = _first_block(grid, me['x'], me['y'], target['x'], target['y'])
            if bt == T_BRICK:
                aim = tk.ang_to(me['x'], me['y'], bx, by)
                fire = abs(tk.adiff(me['turret'], aim)) <= P['brick_ang']

        # ---- 道具 ----
        pu = self._pick_powerup(s, d, hp_frac)

        # ---- 走位意图 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        ideal = P['ideal']
        if P['dynamic_ideal']:
            ehp = target['hp'] / max(1.0, target['max_hp'])
            if ehp < 0.32:
                ideal = P['ideal'] * 0.82
            elif hp_frac < 0.35:
                ideal = P['ideal'] * 1.28
            elif hp_frac > ehp + 0.22:
                ideal = P['ideal'] * 0.90
        delta = d - ideal
        band = P['band']
        desire = fallback = None
        if pu is not None:
            desire, fallback = self._nav_dir(s, (pu['x'], pu['y']))
        else:
            retreat = d < P['retreat_dist']
            if (P['retreat_hp'] > 0.0 and hp_frac < P['retreat_hp']
                    and target['hp'] > me['hp'] + 6.0):
                retreat = True
            if los:
                if retreat:
                    desire = (-ux + tx * P['strafe'] * 0.45, -uy + ty * P['strafe'] * 0.45)
                    fallback = (-ux, -uy)
                elif delta > band:
                    if _walkable(grid, me['x'], me['y'], target['x'], target['y']):
                        desire = (ux + tx * P['strafe'] * 0.55, uy + ty * P['strafe'] * 0.55)
                        fallback = (ux, uy)
                    elif P['water_hold'] and d <= P['water_hold_max']:
                        rg = P.get('radial_gain', 0.9)
                        desire = (tx + ux * _clamp(delta / band, -1.0, 1.0) * rg * 0.5,
                                  ty + uy * _clamp(delta / band, -1.0, 1.0) * rg * 0.5)
                        fallback = (ux, uy) if delta > 0.0 else (-ux, -uy)
                    else:
                        desire, fallback = self._nav_dir(s, (target['x'], target['y']))
                else:
                    radial = _clamp(delta / band, -1.0, 1.0)
                    rg = P.get('radial_gain', 0.9)
                    desire = (ux * radial * rg + tx * P['strafe'],
                              uy * radial * rg + ty * P['strafe'])
                    if delta > 8.0:
                        fallback = (ux, uy)
                    elif delta < -8.0:
                        fallback = (-ux, -uy)
                    else:
                        spd = math.hypot(me['vx'], me['vy'])
                        if spd > 20.0:
                            fallback = (me['vx'] / spd, me['vy'] / spd)
                        else:
                            fallback = (ux, uy) if self.side > 0 else (-ux, -uy)
            else:
                desire, fallback = self._nav_dir(s, (target['x'], target['y']))

        # ---- 反瞄准抖动：敌人快开火时反向变向 ----
        juke_vec = None
        if tick < self.juke_until and P['juke'] > 0.0:
            spd = math.hypot(me['vx'], me['vy'])
            if spd > 20.0:
                juke_vec = (-me['vx'] / spd, -me['vy'] / spd)

        # ---- 卡住检测 / 脱困 ----
        if self.prev_x is not None:
            moved = math.hypot(me['x'] - self.prev_x, me['y'] - self.prev_y)
            if moved < 0.3 and self.last_mag > 0.5:
                self.stuck += 1
            else:
                self.stuck = 0
        self.prev_x = me['x']
        self.prev_y = me['y']
        if tick >= self.unstick_until and self.stuck > 14:
            best_u = None
            k = 0
            self.rng = (self.rng * 1103515245 + 12345) & 0x7FFFFFFF
            for ux2, uy2 in _DIRS:
                if _can_step(grid, me['x'], me['y'], ux2, uy2, 20.0, 6.0):
                    k += 1
                    if self.rng % k == 0:
                        best_u = (ux2, uy2)
            if best_u is not None:
                self.unstick = best_u
                self.unstick_until = tick + 12
                self.stuck = 0
                self.path = None
        if tick < self.unstick_until:
            if not _can_step(grid, me['x'], me['y'], self.unstick[0], self.unstick[1], 18.0, 5.0):
                self.unstick_until = tick
            else:
                desire = self.unstick
                fallback = self.unstick
                juke_vec = None

        # ---- 选方向 ----
        allies_xy = [(a['x'], a['y']) for a in s['allies']] if s['allies'] else None
        threats = _threats(me, s['bullets'])
        res = _choose_move(grid, me, desire, fallback, threats, me['speed'],
                           P['dodge_w'], allies_xy, P['cont'], juke_vec, P['juke'])
        if res is None:
            cr, cc = _cell(me['x'], me['y'])
            ex = cc * TILE + TILE / 2.0 - me['x']
            ey = cr * TILE + TILE / 2.0 - me['y']
            L = math.hypot(ex, ey)
            move = [ex / L, ey / L] if L > 1.5 else [0.0, 0.0]
        else:
            move = [res[0], res[1]]
        self.last_mag = math.hypot(move[0], move[1])
        return {"move": move, "aim": aim, "fire": fire}
