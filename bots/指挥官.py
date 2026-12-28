# -*- coding: utf-8 -*-
"""
指挥官 —— 指挥型
战术指挥：保持中远距离、有退路，用 {"focus": 敌方下标} 给全队标记集火目标，自己也精准输出

实现要点：
  * 集火目标评分 = 残血 + 无掩体（我方有几人能直接看到它）+ 离我方阵型近；
    带 1.5 秒滞回，到期后新目标要明显更好才换，不会每帧乱跳。
  * 每帧返回 {"focus": 目标下标}，本队其他 bot 读 state['focus'] 配合集火；
    目标死亡由引擎自动清除，下一帧立刻补标。1v1 时 focus 就是对手。
  * 走位：中远距离（~265px，残血/目标残血时动态调整），敌人贴近就后撤到
    开阔处（tk.open_dir 找「有退路」的方向），不钻死胡同。
  * 瞄准最认真：提前量 + 炮塔转向补偿 + 抖步修正；有视线才开火，不浪费子弹。
  * 道具只捡高价值且顺路的（强化/速射/治疗）。
"""
import math

import tankkit as tk

NAME = "指挥官"
TAG = "指挥"
DESC = "战术指挥：标记集火目标，保持中远距离精准输出"
COLOR = "#ffd166"

TILE = 32
T_EMPTY, T_BRICK, T_STEEL, T_WATER, T_GRASS = 0, 1, 2, 3, 4

FOCUS_HOLD = 90            # 集火目标至少保持 1.5s
FOCUS_SWITCH_MARGIN = 0.75
IDEAL = 265.0
BAND = 40.0


class TankAI:
    def __init__(self):
        self.mv = tk.Mover()
        self.tr = tk.TargetTracker()
        self.side = 1.0
        self.side_until = 0
        self.rng = 7919
        self.ehp = 100.0
        self.lock = None
        self.focus_idx = None
        self.focus_since = -999
        self.focus_cache_until = 0
        self.focus_ticks = 0       # 返回有效 focus 的帧数（角色验证用）
        self.focus_switches = 0    # 集火目标切换次数
        self.pu_id = None
        self.pu_info = {}

    # ---------- 集火目标 ----------
    def _pick_focus(self, s):
        me = s['me']
        grid = s['grid']
        enemies = s['enemies']
        tick = s['tick']
        if not enemies:
            self.focus_idx = None
            return None
        alive_ids = {e['idx'] for e in enemies}
        fstate = s.get('focus')
        cur = fstate if (fstate is not None and fstate >= 0 and fstate in alive_ids) else None
        if cur is None and self.focus_idx in alive_ids:
            cur = self.focus_idx
        if cur is not None and cur != self.focus_idx:
            # 队友（另一个指挥官）改了标记：同步并重新计时
            if self.focus_idx is not None:
                self.focus_switches += 1
            self.focus_idx = cur
            self.focus_since = tick
        if cur is not None and tick - self.focus_since < FOCUS_HOLD:
            return cur
        if cur is not None and tick < self.focus_cache_until:
            return cur
        self.focus_cache_until = tick + 6
        pts = [(me['x'], me['y'])] + [(a['x'], a['y']) for a in s['allies']]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        scores = {}
        for e in enemies:
            hp_frac = e['hp'] / max(1.0, e['max_hp'])
            n_los = 0
            for a in s['allies']:
                if tk.ray_type(grid, a['x'], a['y'], e['x'], e['y']) == 0:
                    n_los += 1
            me_los = tk.ray_type(grid, me['x'], me['y'], e['x'], e['y']) == 0
            d_team = math.hypot(e['x'] - cx, e['y'] - cy)
            d_me = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            sc = (1.0 - hp_frac) * 3.0
            sc += min(n_los, 3) * 0.45 + (0.35 if me_los else 0.0)   # 无掩体
            sc -= d_team / 500.0 * 1.15                              # 离我方近
            sc -= d_me / 600.0 * 0.50
            sc -= e['shield'] * 0.008
            if e['hp'] <= me['damage'] + 0.01:
                sc += 0.50                                           # 能一枪收掉
            if d_team > 620.0:
                sc -= 0.60
            scores[e['idx']] = sc
        best = max(scores, key=lambda k: scores[k])
        if cur is not None and best != cur and scores[best] < scores[cur] + FOCUS_SWITCH_MARGIN:
            best = cur
        if best != self.focus_idx:
            if self.focus_idx is not None:
                self.focus_switches += 1
            self.focus_since = tick
            self.focus_idx = best
        return best

    # ---------- 自己打谁：优先集火目标 ----------
    def _pick_target(self, s):
        me = s['me']
        grid = s['grid']
        ft = None
        for e in s['enemies']:
            if e['idx'] == self.focus_idx:
                ft = e
                break
        if ft is not None:
            dft = math.hypot(ft['x'] - me['x'], ft['y'] - me['y'])
            if dft <= 470.0 or tk.ray_type(grid, me['x'], me['y'], ft['x'], ft['y']) == 0:
                return ft
        best = None
        bs = 1e18
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            ray = tk.ray_type(grid, me['x'], me['y'], e['x'], e['y'])
            sc = d - (me['max_hp'] - e['hp']) * 0.5
            if ray == 0:
                sc -= 60.0
            if e['hp'] <= me['damage'] + 0.01:
                sc -= 70.0
            if e['idx'] == self.focus_idx:
                sc -= 70.0
            if e['idx'] == self.lock:
                sc -= 18.0
            if sc < bs:
                bs = sc
                best = e
        if best is not None:
            self.lock = best['idx']
        return best

    # ---------- 高价值顺路道具 ----------
    def _pick_pu(self, s, hp_frac):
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
            if d > 230.0:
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
            pref = {'heal': 1.25, 'shield': 1.10, 'damage': 1.25, 'fire': 1.20,
                    'speed': 0.90, 'bounce': 0.60}.get(ptype, 0.8)
            if ptype == 'heal':
                pref *= 0.55 + 1.8 * (1.0 - hp_frac)
            elif ptype == 'shield' and me['shield'] > 35.0:
                pref *= 0.45
            attr = val * 1400.0 * pref - d * 0.55 - eta * 24.0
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
            self.side_until = tick + 34 + self.rng % 34
        ehp = me['hp'] + me['shield']
        if ehp < self.ehp - 0.5:
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 30
        self.ehp = ehp

        self._pick_focus(s)
        target = self._pick_target(s)
        jitter = self.tr.update(target, tick)
        if self.tr.juke_due(me, target, tick):
            self.mv.trigger_juke(tick, 10)
            self.side = -self.side
            self.side_until = tick + 26

        d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
        los = tk.ray_type(grid, me['x'], me['y'], target['x'], target['y']) == 0

        # ---- 瞄准 / 开火（精准）：有视线才打 ----
        lead_f = 0.55 if jitter else 0.98
        aim = tk.aim_for(me, target, bspeed, lead_f, 0.72, const['turret_turn'])
        fire = False
        if los:
            fire = tk.shot_ok(me, target, aim, d, 9.5 + (2.0 if jitter else 0.0), 125.0, 5.0)

        # ---- 道具 ----
        pu = self._pick_pu(s, hp_frac)

        # ---- 走位 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        tx = -uy * self.side
        ty = ux * self.side
        # 动态控距：目标残血就压上去收；自己残血就拉远保命
        ideal = IDEAL
        if target['hp'] <= 40.0:
            ideal = 215.0
        elif hp_frac < 0.35:
            ideal = 300.0
        band = BAND
        delta = d - ideal
        desire = fallback = (0.0, 0.0)

        if pu is not None:
            desire = fallback = self.mv.nav_dir(s, pu['x'], pu['y'])
        elif los:
            retreat = d < 145.0 or (hp_frac < 0.30 and target['hp'] > me['hp'] + 8.0)
            if retreat:
                desire = (-ux + tx * 0.55, -uy + ty * 0.55)
                fallback = tk.open_dir(grid, me, away_from=(target['x'], target['y']))
            elif delta > band:
                if tk.line_walkable(grid, me['x'], me['y'], target['x'], target['y']):
                    desire = (ux + tx * 0.40, uy + ty * 0.40)
                    fallback = (ux, uy)
                else:
                    desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])
            else:
                radial = max(-1.0, min(1.0, delta / band))
                desire = (ux * radial * 0.85 + tx * 0.95, uy * radial * 0.85 + ty * 0.95)
                if delta > 8.0:
                    fallback = (ux, uy)
                elif delta < -8.0:
                    fallback = (-ux, -uy)
                else:
                    fallback = desire
        else:
            desire = fallback = self.mv.nav_dir(s, target['x'], target['y'])

        mx, my = self.mv.move(s, desire, fallback, dodge_w=2.6, cont=0.10)
        if self.focus_idx is not None:
            self.focus_ticks += 1
            return {"move": [mx, my], "aim": aim, "fire": fire, "focus": self.focus_idx}
        return {"move": [mx, my], "aim": aim, "fire": fire}
