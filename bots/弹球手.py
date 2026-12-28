# -*- coding: utf-8 -*-
"""
弹球手 —— 弹射型
台球手：没有直接视线 / 敌人躲在掩体后时，用射线模拟算钢墙反弹角度，隔墙打人

实现要点：
  * 射线模拟完全按引擎规则：每 tick 先 X 后 Y、子弹 500px/s、砖墙吸收、
    钢墙按轴反射（最多 2 次，吃到 bounce 道具后 3 次）、命中半径 16px。
  * 角度扫描：5° 一档扫 72 个方向，找「至少反弹 1 次且能命中」的解；
    对最优解再 ±2.5° 精修。敌人位置按当前速度外推（撞墙则停在墙前）。
  * 扫描缓存：无视线时每 8 tick 扫一次，之后每 tick 只校验当前解（单角度模拟）；
    有视线时偶尔（~2s 一次）试一发反弹，不耽误正面输出。
  * 开火时机：当炮塔与解角度差 <= 5.4° 时，引擎这一帧会把炮塔转到精确角度再开火，
    所以验证通过就开火，命中率有保证。
  * 优先捡 bounce 道具；中距离对枪是保底手段（有视线就正常提前量对射）。
"""
import math

import tankkit as tk

NAME = "弹球手"
TAG = "弹射"
DESC = "台球手：算钢墙反弹角度，隔墙打人；优先捡弹射道具"
COLOR = "#e879f9"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4
ROWS, COLS = 20, 30
DT = 1.0 / 60.0
BULLET_V = 500.0
SPAWN_OFF = 19.0            # TANK_RADIUS(12) + 7
HIT_R = 16.0                # 引擎命中半径 12 + 4.5，留 0.5px 余量
MAX_TICKS = 84              # 最远模拟 1.4s（约 700px 路程）
MAX_BOUNCES = 3
SCAN_EVERY = 8
OPP_COOLDOWN = 115          # 有视线时约 2s 试一次反弹
IDEAL = 195.0
BAND = 36.0


def _tile(g, x, y):
    c = int(x // TILE)
    r = int(y // TILE)
    if 0 <= r < len(g) and 0 <= c < len(g[0]):
        return g[r][c]
    return T_STEEL


def _predict_enemy(grid, e, nticks):
    """按当前速度外推敌人位置；前方不可走就停在原地（模拟撞墙/被挡）。"""
    x = e['x']
    y = e['y']
    vx = e['vx']
    vy = e['vy']
    out = [(x, y)]
    for _ in range(nticks):
        nx = x + vx * DT
        ny = y + vy * DT
        if nx < 12.0 or nx > len(grid[0]) * TILE - 12.0 or ny < 12.0 or ny > len(grid) * TILE - 12.0 \
                or not tk.passable_at(grid, nx, ny):
            vx = 0.0
            vy = 0.0
            nx, ny = x, y
        x, y = nx, ny
        out.append((x, y))
    return out


def _sim_bullet(grid, sx, sy, ang, preds, max_bounces, max_ticks=MAX_TICKS):
    """按引擎规则模拟一发子弹。preds=[(enemy_idx, [(x,y),...]), ...]。

    返回 (命中tick, 反弹次数, 敌人下标, 路程px)；没命中返回 None。
    """
    a = math.radians(ang)
    x = sx
    y = sy
    vx = math.cos(a) * BULLET_V
    vy = math.sin(a) * BULLET_V
    bounces = max_bounces
    used = 0
    ROWS = len(grid)
    COLS = len(grid[0])
    g = grid
    for t in range(1, max_ticks + 1):
        nx = x + vx * DT
        ny = y + vy * DT
        # X 轴
        c = int(nx // TILE)
        r = int(y // TILE)
        tx = g[r][c] if (0 <= r < ROWS and 0 <= c < COLS) else T_STEEL
        if tx == T_BRICK:
            return None
        if tx == T_STEEL:
            if bounces <= 0:
                return None
            vx = -vx
            bounces -= 1
            used += 1
        else:
            x = nx
        # Y 轴（用移动后的 x）
        c = int(x // TILE)
        r = int(ny // TILE)
        ty = g[r][c] if (0 <= r < ROWS and 0 <= c < COLS) else T_STEEL
        if ty == T_BRICK:
            return None
        if ty == T_STEEL:
            if bounces <= 0:
                return None
            vy = -vy
            bounces -= 1
            used += 1
        else:
            y = ny
        if x < 0.0 or x > COLS * TILE or y < 0.0 or y > ROWS * TILE:
            return None
        for (eidx, tr) in preds:
            px, py = tr[t]
            dx = px - x
            dy = py - y
            if dx * dx + dy * dy <= HIT_R * HIT_R:
                return (t, used, eidx, t * BULLET_V * DT)
    return None


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.lock = None
        self.ehp = 100.0
        self.sol = None            # (angle, enemy_idx, bounces, ticks, score, found_tick)
        self.sol_scan = -999
        self.next_opp = 70
        self.opp_until = -1
        self.bounce_fire = 0       # 以反弹解开火的次数（角色验证用）
        self.bounce_scans = 0
        self.focus_use_ticks = 0   # 把集火目标当作自己目标的帧数（协作验证用）
        self.pu_id = None
        self.pu_info = {}

    # ---------- 目标 ----------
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
            sc = d - (me['max_hp'] - e['hp']) * 0.55
            if ray == 0:
                sc -= 55.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 65.0
            if e['idx'] == fidx:
                sc -= 80.0
            if e['idx'] == self.lock:
                sc -= 18.0
            if sc < bs:
                bs = sc
                best = e
        if best is not None:
            self.lock = best['idx']
        return best

    # ---------- 道具：bounce 优先 ----------
    def _pick_pu(self, s, d_enemy, hp_frac):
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
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            if d > 240.0:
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
            if val <= 0.02:
                continue
            ptype = p['type']
            pref = {'heal': 1.25, 'shield': 1.10, 'damage': 1.10, 'fire': 1.05,
                    'speed': 0.95, 'bounce': 2.20}.get(ptype, 1.0)
            if ptype == 'heal':
                pref *= 0.55 + 1.8 * (1.0 - hp_frac)
            elif ptype == 'shield' and me['shield'] > 35.0:
                pref *= 0.45
            elif ptype == 'bounce' and me['bounce'] > s['const']['bounce_base']:
                pref *= 0.35
            attr = val * 1400.0 * pref - d * 0.55 - eta * 22.0
            if pid == self.pu_id:
                attr += 55.0
            if attr > ba:
                ba = attr
                best = p
        if best is None or ba < 75.0:
            self.pu_id = None
            return None
        self.pu_id = best['id']
        return best

    # ---------- 反弹扫描 ----------
    def _cand_enemies(self, s, me):
        es = []
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            if d <= 480.0:
                es.append((d, e))
        es.sort(key=lambda x: x[0])
        return [e for _, e in es[:3]]

    def _scan(self, s):
        me = s['me']
        grid = s['grid']
        cands = self._cand_enemies(s, me)
        if not cands:
            return None
        preds = [(e['idx'], _predict_enemy(grid, e, MAX_TICKS)) for e in cands]
        max_b = min(MAX_BOUNCES, int(me['bounce']))
        if max_b < 1:
            return None
        best = None
        for i in range(72):
            ang = i * 5.0
            a = math.radians(ang)
            sx = me['x'] + math.cos(a) * SPAWN_OFF
            sy = me['y'] + math.sin(a) * SPAWN_OFF
            r = _sim_bullet(grid, sx, sy, ang, preds, max_b)
            if r is None or r[1] < 1:
                continue
            t, used, eidx, dist = r
            score = 100.0 - t * 0.55 - used * 20.0 - dist * 0.02
            for e in cands:
                if e['idx'] == eidx:
                    if e['hp'] <= me['damage'] + 0.01:
                        score += 26.0
                    if e['idx'] == self.lock:
                        score += 14.0
                    break
            if best is None or score > best[0]:
                best = (score, ang, used, eidx, t)
        if best is None:
            return None
        # 在最优角附近 ±2.5° 精修
        base = best[1]
        for off in (-2.5, -1.25, 1.25, 2.5):
            ang = (base + off) % 360.0
            a = math.radians(ang)
            sx = me['x'] + math.cos(a) * SPAWN_OFF
            sy = me['y'] + math.sin(a) * SPAWN_OFF
            r = _sim_bullet(grid, sx, sy, ang, preds, max_b)
            if r is None or r[1] < 1:
                continue
            t, used, eidx, dist = r
            score = 100.0 - t * 0.55 - used * 20.0 - dist * 0.02
            for e in cands:
                if e['idx'] == eidx:
                    if e['hp'] <= me['damage'] + 0.01:
                        score += 26.0
                    if e['idx'] == self.lock:
                        score += 14.0
                    break
            if score > best[0]:
                best = (score, ang, used, eidx, t)
        return best

    def _validate(self, s, ang, ref_idx):
        """用最新位置/速度校验当前解是否仍能命中（至少反弹 1 次）。"""
        me = s['me']
        grid = s['grid']
        cands = self._cand_enemies(s, me)
        if not cands:
            return False
        preds = [(e['idx'], _predict_enemy(grid, e, MAX_TICKS)) for e in cands]
        max_b = min(MAX_BOUNCES, int(me['bounce']))
        if max_b < 1:
            return False
        a = math.radians(ang)
        sx = me['x'] + math.cos(a) * SPAWN_OFF
        sy = me['y'] + math.sin(a) * SPAWN_OFF
        r = _sim_bullet(grid, sx, sy, ang, preds, max_b)
        return r is not None and r[1] >= 1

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

        # ---- 反弹解：无视线持续找；有视线偶尔试一发 ----
        if self.sol is not None:
            if tick - self.sol[5] > 18 or not any(e['idx'] == self.sol[1] for e in enemies):
                self.sol = None
        if not los:
            if self.sol is None or tick - self.sol_scan >= SCAN_EVERY:
                sol = self._scan(s)
                self.bounce_scans += 1
                self.sol_scan = tick
                if sol is not None:
                    self.sol = (sol[1], sol[3], sol[2], sol[4], sol[0], tick)
        elif tick >= self.next_opp and self.sol is None and 110.0 <= d <= 430.0:
            sol = self._scan(s)
            self.bounce_scans += 1
            self.sol_scan = tick
            self.next_opp = tick + OPP_COOLDOWN + self.rng % 55
            if sol is not None:
                self.sol = (sol[1], sol[3], sol[2], sol[4], sol[0], tick)
                self.opp_until = tick + 28

        use_bounce = self.sol is not None and (not los or tick < self.opp_until)
        if los and not use_bounce:
            self.sol = None
        bounce_valid = False
        bounce_aim = 0.0
        if use_bounce:
            bounce_aim = self.sol[0]
            bounce_valid = self._validate(s, bounce_aim, self.sol[1])
            if not bounce_valid:
                self.sol = None
                self.sol_scan = -999
                use_bounce = False

        # ---- 瞄准 / 开火 ----
        aim = tk.aim_for(me, target, bspeed, 0.50 if jitter else 0.96, 0.55, const['turret_turn'])
        fire = False
        if use_bounce and bounce_valid:
            aim = bounce_aim
            # 炮塔差 <= 5.4° 时，引擎本帧会先精确转到 aim 再开火
            if abs(tk.adiff(me['turret'], aim)) <= 5.4:
                fire = True
                self.bounce_fire += 1
        elif los and not use_bounce:
            fire = tk.shot_ok(me, target, aim, d, 10.2 + (2.0 if jitter else 0.0), 130.0, 6.0)

        # ---- 道具 ----
        pu = self._pick_pu(s, d, hp_frac)

        # ---- 走位 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        desire = fallback = (0.0, 0.0)
        hold = 0.0

        if pu is not None:
            desire = fallback = self.mv.nav_dir(s, pu['x'], pu['y'])
        elif use_bounce and bounce_valid:
            # 站定让炮塔对准反弹角；有子弹过来时 Mover 仍会躲
            if not los or not tk.aimed_at(target, me['x'], me['y'], 10.0):
                desire = fallback = (0.0, 0.0)
                hold = 0.22
            else:
                # 有视线且被瞄着：边绕边找机会
                delta = d - IDEAL
                radial = max(-1.0, min(1.0, delta / BAND))
                desire = (ux * radial * 0.85 + tx * 1.0, uy * radial * 0.85 + ty * 1.0)
                fallback = (ux, uy) if delta > 8.0 else ((-ux, -uy) if delta < -8.0 else desire)
        elif los:
            delta = d - IDEAL
            retreat = d < 82.0 or (hp_frac < 0.22 and target['hp'] > me['hp'] + 6.0)
            if retreat:
                desire = (-ux + tx * 0.45, -uy + ty * 0.45)
                fallback = tk.open_dir(grid, me, away_from=(target['x'], target['y']))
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
            desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.4, cont=0.12, hold=hold)
        return {"move": [mx, my], "aim": aim, "fire": fire}
