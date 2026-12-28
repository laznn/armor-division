# -*- coding: utf-8 -*-
"""
拾荒者 —— 拾荒型
道具猎人：场上有道具就优先去捡；没道具时中距离谨慎游击，拿到强化后更敢打

实现要点：
  * 每个道具用 tk.bfs_path 确认「可达 + 路程」，按 TTL 算跑不跑得到；
    被墙围死 / 跑不到 / 敌人明显更近的，果断放弃，绝不死磕一个不可达的。
  * 估值 = tk.powerup_value × 类型偏好 × 自身状态（残血时治疗/护盾暴涨）；
    去抢的途中也保持开火，不会为了道具白挨打。
  * 拿到 speed/fire/damage/护盾/bounce 后进入「强化期」：拉近到 ~155px 更敢压。
  * 没道具时比游骑兵更谨慎：理想距离 ~205px，血少/被贴近就拉开；
    被瞄准/中弹时反向抖步 + 换边，跑得比谁都快。
"""
import math

import tankkit as tk

NAME = "拾荒者"
TAG = "拾荒"
DESC = "道具猎人：优先抢可达道具，没道具时谨慎游击、拿强化就压上"
COLOR = "#b4e33d"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4

PU_PREF = {
    'heal': 1.40, 'shield': 1.20, 'damage': 1.25, 'fire': 1.20,
    'speed': 1.15, 'bounce': 0.70,
}
IDEAL = 205.0
BAND = 36.0


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.lock = None
        self.ehp = 100.0
        self.pu_target = None
        self.pu_info = {}         # powerup id -> (reachable, checked_tick, path_steps)
        self.pickup_ticks = 0     # 正在去捡道具的决策帧数（角色验证用）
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
            sc = d - (me['max_hp'] - e['hp']) * 0.55
            if ray == 0:
                sc -= 50.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 60.0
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

    # ---------- 道具评估：可达 + 抢得到 + 值得绕 ----------
    def _pick_pu(self, s, d_enemy, hp_frac):
        me = s['me']
        grid = s['grid']
        tick = s['tick']
        enemies = s['enemies']
        ps = s['powerups']
        ct = tk.cell_of(me['x'], me['y'])
        if not ps:
            self.pu_target = None
            return None
        if len(self.pu_info) > 60:
            self.pu_info.clear()
        best = None
        ba = -1e9
        for p in ps:
            pid = p['id']
            ptype = p['type']
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            info = self.pu_info.get(pid)
            if info is None or tick - info[1] > 75:
                path = tk.bfs_path(grid, ct, tk.cell_of(p['x'], p['y']))
                if path is None:
                    info = (False, tick, 0)
                else:
                    info = (True, tick, len(path) - 1)
                self.pu_info[pid] = info
            ok, _, steps = info
            if not ok:
                continue
            eta = steps * TILE / max(60.0, me['speed']) * 1.08 + 0.25
            if eta > p['ttl'] - 0.30:
                continue
            # 用 tk.powerup_value 打底；它带距离衰减（380px 外归零），
            # 但拾荒者本来就愿意跑远，所以把距离因子补回来、保留类型/危险折减
            val_tk = tk.powerup_value(me, p, enemies)
            base = {'heal': 1.0, 'shield': 0.8, 'damage': 0.9, 'fire': 0.85,
                    'speed': 0.75, 'bounce': 0.55}.get(ptype, 0.5)
            danger = 1.0
            for e in enemies:
                if math.hypot(e['x'] - p['x'], e['y'] - p['y']) < 70.0:
                    danger = 0.45
                    break
            val = max(val_tk / max(0.12, 1.0 - d / 380.0), base * danger)
            pref = PU_PREF.get(ptype, 1.0)
            if ptype == 'heal':
                pref *= 0.55 + 1.9 * (1.0 - hp_frac)
                if hp_frac < 0.35:
                    pref *= 1.45
            elif ptype == 'shield' and me['shield'] > 35.0:
                pref *= 0.45
            # 敌人到道具的预计到达时间：明显抢不过就让给对面（残血保命道具除外）
            e_eta = 9e9
            for e in enemies:
                t = math.hypot(e['x'] - p['x'], e['y'] - p['y']) / 155.0 * 1.15
                if t < e_eta:
                    e_eta = t
            urgent = (ptype == 'heal' and hp_frac < 0.45) or (ptype == 'shield' and hp_frac < 0.50)
            if e_eta + 0.35 < eta and not urgent:
                continue
            attr = val * 900.0 * pref - d * 0.32 - eta * 18.0
            if e_eta + 0.35 < eta:
                attr *= 0.55
            if ptype not in ('heal', 'shield') and d_enemy < 105.0 and d > 170.0:
                attr *= 0.45          # 贴脸打架时，不为非保命道具跑远
            if pid == self.pu_target:
                attr += 65.0
            if attr > ba:
                ba = attr
                best = p
        if best is None or ba < 60.0:
            self.pu_target = None
            return None
        self.pu_target = best['id']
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
            self.side_until = tick + 26 + self.rng % 26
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

        # ---- 瞄准 / 开火：有视线就顺手打，不耽误捡道具 ----
        aim = tk.aim_for(me, target, bspeed, 0.48 if jitter else 0.93, 0.50, const['turret_turn'])
        fire = False
        if los:
            fire = tk.shot_ok(me, target, aim, d, 10.3 + (2.0 if jitter else 0.0), 130.0, 6.0)

        # ---- 强化期判定 ----
        boost = (me['damage'] > const['bullet_damage'] + 0.1
                 or me['fire_cd'] < const['fire_cooldown'] - 0.01
                 or me['speed'] > const['tank_speed'] + 1.0
                 or me['bounce'] > const['bounce_base']
                 or me['shield'] > 0.5)

        # ---- 道具优先 ----
        pu = self._pick_pu(s, d, hp_frac)
        if pu is not None:
            self.pickup_ticks += 1

        side_flip = self.side
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * side_flip
        ty = ux * side_flip
        ideal = 155.0 if boost else IDEAL
        band = 30.0 if boost else BAND
        delta = d - ideal

        desire = fallback = (0.0, 0.0)
        if pu is not None:
            desire = fallback = self.mv.nav_dir(s, pu['x'], pu['y'])
        elif los:
            retreat = d < 88.0 or (hp_frac < 0.34 and target['hp'] > me['hp'] + 8.0)
            if boost and hp_frac > 0.35:
                retreat = d < 55.0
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
                desire = (ux * radial * 0.9 + tx * 1.12, uy * radial * 0.9 + ty * 1.12)
                if delta > 8.0:
                    fallback = (ux, uy)
                elif delta < -8.0:
                    fallback = (-ux, -uy)
                else:
                    fallback = desire
        else:
            # 没视线：先找道具，没道具就绕路接近
            desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.75, cont=0.14)
        return {"move": [mx, my], "aim": aim, "fire": fire}
