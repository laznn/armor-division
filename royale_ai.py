# -*- coding: utf-8 -*-
"""吃鸡（FFA 大逃杀）AI 包装层 —— 让现有 52 个 bot 在 royale 里正常工作，并会「躲毒圈 / 捡装备 / 打架 / 苟 / 残局」。

设计（给 `royale.py` 的接口）：
    from royale_ai import RoyaleDriver, make_driver
    drv = make_driver(meta, seed=...)        # meta = engine.get_bot(..., id)（带 cls/func 的完整 meta）
    out = drv.decide(state)                  # 每 tick 调；返回 {"move":[x,y], "aim":deg, "fire":bool}
    drv.errors / drv.calls / drv.total_ms    # 统计（errors 只统计内层异常/非法输出/包装异常）

输入 state = 经典 bot state（tick/time/time_left/arena/me/tanks/allies/enemies/enemy/bullets/
powerups/grid/walls/focus/const）+ `royale` 字段（见 README / royale.py 约定）：
    royale = {phase, phase_label, storm{...}, outside, dist_safe, alive, region, region_id,
              loot[{x,y,type,name,kind,tier,dist}], inv{wpn,armor,shield,engine,medkits,
              stim_until,scope,bounce}, safe_zone{cx,cy,r}, next_zone{cx,cy,r,in}, fps}

行为优先级（每 tick）：
  1) 毒圈：outside / 下一圈快缩且自己不在下一圈 → 往下一圈/安全区中心走（毒越痛越急）；
     过程中仍可开火；毒圈紧急时不做「绕路捡箱」。
  2) 残血/被多人盯/无甲 + 急救包 → 不无脑冲：远离最近敌人 + 靠安全区/掩体拉扯（边退边打）。
  3) 拾取：附近 loot 里「更优武器 > 护甲 > 护盾 > 急救包 > 引擎 > 瞄准镜 > 弹射 > 兴奋剂」，
     在安全/没有近敌时去捡；近敌（<~260px）战斗优先。
  4) 战斗：敌人在视野/射程内 → 尽量沿用内层 bot 的 aim/fire/move（保留各 bot 特色）；
     远/无视线时不开火省暴露。
  5) 兜底：内层 bot 缺失/异常/返回 None → 自带简单 AI（预判瞄准、LOS/开火判定、绕圈/风筝、躲毒、捡箱），
     绝不抛异常；`errors` 记录内层错误。

性能：
  * 内层 decide 只在「有可见敌人」且到达固定降频档位时调用（经典/其它 2、GPT 3、GPT 高 role 4；
    **固定档位而非墙钟 EMA** → 同 seed 可复现；空档 tick 仍每 tick 用轻量逻辑刷新瞄准/开火/走位/毒圈/拾取）。
    （历史：曾按实测耗时 EMA 自适应，会因计时抖动改变内层调用节奏 → 同 seed 结果不可复现，已改为固定档位。）
  * 传给内层的 enemies 只保留最近 8 个（<=~950px），tanks 仍全量（避免 GPT 系按下标取 tanks 越界）；
    实测可把 31 敌的 FFA 内层耗时从 ~0.43-0.57ms 降到 ~0.16-0.26ms。
  * 自身走位用 tankkit.Mover 缓存 BFS + pick_move（只有需要覆盖内层走位时才走 nav），
    空档 tick 只做 O(敌人数) 的轻量判断，避免 32 人局 90s 超时（实测见 _royale_ai_test.py）。
"""
import math
import os
import random
import time

import tankkit as tk

try:
    import engine
except Exception:                                     # pragma: no cover
    engine = None

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- 可调常量 ----
MAX_ENEMIES_INNER = 8          # 传给内层 bot 的最近敌人数（tanks 仍全量）
INNER_ENEMY_RANGE = 950.0      # 内层只关心这个距离内的敌人
FIRE_RANGE = 980.0             # 包装层认为「在射程内」的最大距离（最远狙击 ~1100）
LOOT_RANGE = 440.0             # 主动去捡箱子的最大距离
NEAR_ENEMY_RANGE = 360.0       # 近敌统计半径
SAFE_MARGIN = 30.0             # 毒圈边缘安全余量
SAFE_TARGET_MARGIN = 26.0
# 固定降频档位（按 bot 类型；不依赖墙钟 → 同 seed 可复现）
INTERVAL_CLASSIC = 2           # 经典/其他 bot
INTERVAL_GPT = 3               # 二代 GPT 普通 role
INTERVAL_GPT_HIGH = 4          # GPT 高 role（多重目标评估，最慢）
GPT_HIGH_ROLES = frozenset(("GPT-救援拦截", "GPT-指挥协击", "GPT-弹球折射", "GPT-侧袭猎隼"))
MOVE_BLEND_STORM = 0.75        # 毒圈非紧急时与内层走位的混合权重

# 装备优先级（越大越优先）；同优先级再按距离
LOOT_BASE = {
    'weapon': 100.0, 'armor': 88.0, 'shield': 76.0, 'medkit': 72.0,
    'engine': 58.0, 'scope': 46.0, 'bounce': 38.0, 'stim': 34.0,
}


# ---------------- 小工具 ----------------
def _num(v, default=0.0):
    try:
        x = float(v)
    except Exception:
        return float(default)
    if math.isnan(x) or math.isinf(x):
        return float(default)
    return x


def _finite(v, default=0.0):
    return _num(v, default)


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _clamp_move(mx, my):
    mx = _finite(mx)
    my = _finite(my)
    L = math.hypot(mx, my)
    if L > 1.0:
        mx /= L
        my /= L
    return [mx, my]


def _norm(dx, dy):
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return (0.0, 0.0)
    return (dx / L, dy / L)


def _blend(a, b, wa, wb):
    ax, ay = _num(a[0]), _num(a[1])
    bx, by = _num(b[0]), _num(b[1])
    return _clamp_move(ax * wa + bx * wb, ay * wa + by * wb)


def _kind_of(item):
    k = str(item.get('kind') or '').lower()
    if k in LOOT_BASE:
        return k
    typ = str(item.get('type') or '').lower()
    name = str(item.get('name') or '')
    s = (k + ' ' + typ + ' ' + name).lower()
    if 'wpn' in s or 'weapon' in s or 'gun' in s or '枪' in s or '炮' in s or '武器' in s:
        return 'weapon'
    if 'armor' in s or 'vest' in s or '甲' in s:
        return 'armor'
    if 'shield' in s or '护盾' in s or '盾' in s:
        return 'shield'
    if 'med' in s or 'heal' in s or 'kit' in s or '急救' in s or '药' in s:
        return 'medkit'
    if 'engine' in s or '引擎' in s or '机动' in s:
        return 'engine'
    if 'scope' in s or '瞄准' in s or '镜' in s:
        return 'scope'
    if 'bounce' in s or '弹射' in s:
        return 'bounce'
    if 'stim' in s or '兴奋' in s or '肾上腺素' in s:
        return 'stim'
    return 'other'


def _tier_of(item):
    return int(_clamp(_num(item.get('tier'), 0), 0, 9))


# ---------------- 主类 ----------------
class RoyaleDriver:
    """把任意经典/GPT bot 包装成吃鸡 AI；始终返回合法动作，不抛异常。"""

    def __init__(self, meta, seed=0):
        self.meta = dict(meta) if isinstance(meta, dict) else {}
        self.name = str(self.meta.get('id') or self.meta.get('name') or 'bot')
        self.seed = int(_num(seed, 0))
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.inner_errors = 0
        self.inner_calls = 0
        self.fallback_calls = 0
        self.skipped = 0
        self.ema_inner_ms = 0.18
        self.ema_full_ms = 0.25
        self.interval = self._base_interval()
        self._since_inner = 10 ** 9
        self._runner = None
        self._use_inner = False
        self._init_error = ''
        self._rng = random.Random((self.seed * 2654435761 + sum((i + 1) * ord(c) for i, c in enumerate(self.name))) & 0x7FFFFFFF)
        self._phase = (self.seed + sum(ord(c) for c in self.name)) % 7
        self._since_inner = self._phase % max(1, self.interval)
        self._mover = tk.Mover()
        self._last_inner = None
        self._last_inner_move = [0.0, 0.0]
        self._last_out = self._neutral()
        self._last_err = ''
        self._reset_inner()

    # ---- 生命周期 ----
    def _reset_inner(self):
        if engine is None:
            self._use_inner = False
            self._init_error = 'engine 不可用'
            return
        try:
            if not self.meta.get('cls') and not self.meta.get('func'):
                raise RuntimeError('meta 缺少 cls/func')
            self._runner = engine.BotRunner(self.meta)
            self._runner.reset()
            self._use_inner = True
        except Exception as exc:
            self._runner = None
            self._use_inner = False
            self._init_error = repr(exc)

    def reset(self):
        """重置整场统计/缓存（建议每场新对局调用；也可每场 make_driver）。"""
        self.errors = 0
        self.calls = 0
        self.total_ms = 0.0
        self.inner_errors = 0
        self.inner_calls = 0
        self.fallback_calls = 0
        self.skipped = 0
        self.ema_inner_ms = 0.18
        self.ema_full_ms = 0.25
        self.interval = self._base_interval()
        self._since_inner = self._phase % max(1, self.interval)
        self._last_inner = None
        self._last_inner_move = [0.0, 0.0]
        self._mover = tk.Mover()
        self._last_out = self._neutral()
        self._last_err = ''
        if self._use_inner and self._runner is not None:
            try:
                self._runner.reset()
            except Exception:
                pass

    def stats(self):
        return {
            'name': self.name, 'calls': self.calls, 'errors': self.errors,
            'error_rate': round(self.errors * 100.0 / max(1, self.calls), 2),
            'inner_calls': self.inner_calls, 'inner_errors': self.inner_errors,
            'fallback_calls': self.fallback_calls, 'skipped': self.skipped,
            'total_ms': round(self.total_ms, 1), 'avg_ms': round(self.total_ms / max(1, self.calls), 3),
            'ema_inner_ms': round(self.ema_inner_ms, 3), 'interval': self.interval,
            'use_inner': self._use_inner, 'init_error': self._init_error,
        }

    # ---- 对外入口 ----
    def decide(self, state):
        t0 = time.perf_counter()
        self.calls += 1
        out = None
        try:
            out = self._decide(state if isinstance(state, dict) else {})
        except Exception as exc:                       # 包装层任何异常都兜底，绝不让 core 崩
            self.errors += 1
            self._last_err = 'wrapper: %r' % (exc,)
            try:
                me = (state or {}).get('me') if isinstance(state, dict) else None
            except Exception:
                me = None
            out = self._neutral(me)
        if not isinstance(out, dict):
            out = self._neutral((state or {}).get('me') if isinstance(state, dict) else None)
        dt = (time.perf_counter() - t0) * 1000.0
        self.total_ms += dt
        self.ema_full_ms = 0.9 * self.ema_full_ms + 0.1 * dt
        self._last_out = out
        return out

    def _neutral(self, me=None):
        try:
            aim = _finite(me.get('turret'), 0.0) if isinstance(me, dict) else 0.0
        except Exception:
            aim = 0.0
        return {'move': [0.0, 0.0], 'aim': aim % 360.0, 'fire': False}

    # ---- 主决策 ----
    def _decide(self, state):
        me = state.get('me')
        if not isinstance(me, dict):
            return self._neutral()
        mx0, my0 = _num(me.get('x')), _num(me.get('y'))
        if 'x' not in me or 'y' not in me or not (math.isfinite(mx0) and math.isfinite(my0)):
            return self._neutral(me)
        if me.get('alive') is False:
            return self._neutral(me)
        self._since_inner += 1
        tick = int(_num(state.get('tick'), self.calls))
        now = _num(state.get('time'), 0.0)
        grid = state.get('grid') if isinstance(state.get('grid'), list) else None
        const = state.get('const') if isinstance(state.get('const'), dict) else {}
        roy = state.get('royale') if isinstance(state.get('royale'), dict) else {}
        inv = roy.get('inv') if isinstance(roy.get('inv'), dict) else {}
        bullets = state.get('bullets') if isinstance(state.get('bullets'), list) else []

        me_x, me_y = mx0, my0
        hp = _num(me.get('hp'), 1.0)
        max_hp = max(1.0, _num(me.get('max_hp'), 100.0))
        hp_frac = _clamp(hp / max_hp, 0.0, 1.0)

        # ---- 敌人：最近/射程内/近敌数（O(n)，不排序全部）----
        enemies = []
        raw_enemies = state.get('enemies')
        if isinstance(raw_enemies, list):
            for e in raw_enemies:
                if not isinstance(e, dict) or e.get('alive') is False:
                    continue
                if 'x' not in e or 'y' not in e:
                    continue
                enemies.append(e)
        nearest = None
        nearest_d = 1e18
        target = None
        target_d = 1e18
        near_count = 0
        for e in enemies:
            d = math.hypot(_num(e.get('x')) - me_x, _num(e.get('y')) - me_y)
            if d < nearest_d:
                nearest_d = d
                nearest = e
            if d <= NEAR_ENEMY_RANGE:
                near_count += 1
            if d <= FIRE_RANGE and d < target_d:
                target_d = d
                target = e
        # 射程外但仍在感知范围内（用于瞄准/准备，不开火）
        far_target = target or nearest

        # ---- 毒圈 ----
        st = self._storm_info(me_x, me_y, roy)
        storm_u = st['urgency']
        storm_out = st['outside']
        storm_target = st['target']
        storm_priority = storm_out or storm_u >= 0.45

        # ---- 残血 / 被围 / 无甲 → 风筝 ----
        armor = int(_clamp(_num(inv.get('armor'), 0), 0, 3))
        shield = _num(me.get('shield'), _num(inv.get('shield'), 0.0))
        medkits = int(_clamp(_num(inv.get('medkits'), 0), 0, 9))
        danger = (hp_frac < 0.36
                  or (hp_frac < 0.46 and armor <= 0 and shield <= 0)
                  or (hp_frac < 0.56 and near_count >= 2)
                  or (hp_frac < 0.42 and medkits > 0)
                  or (nearest is not None and nearest_d < 170.0 and hp_frac < 0.50))
        kite = danger and nearest is not None and nearest_d < 540.0
        # 被子弹瞄准也算危险（轻量）
        if not kite and hp_frac < 0.45 and bullets:
            try:
                if tk.threat_bullets(me, bullets) >= 2:
                    kite = True
            except Exception:
                pass

        # ---- 拾取目标 ----
        loot = None
        if not storm_priority and not kite:
            loot = self._best_loot(me_x, me_y, roy, inv, hp_frac, nearest_d, now)
            if loot is not None:
                ld = loot[1]
                # 近敌优先战斗：只有很近/高优先级的箱子才顺路捡
                if nearest is not None and nearest_d < 250.0:
                    prio = loot[2]
                    if not (ld <= 95.0 and prio >= 85.0):
                        loot = None
                elif nearest is not None and nearest_d < 380.0 and ld > 150.0:
                    loot = None

        # ---- 内层 bot：有射程内敌人且到间隔才调用 ----
        inner = None
        if self._use_inner and target is not None and self._since_inner >= self.interval:
            cand = []
            for e in enemies:
                d = math.hypot(_num(e.get('x')) - me_x, _num(e.get('y')) - me_y)
                if d <= FIRE_RANGE:
                    cand.append((d, e))
            cand.sort(key=lambda t: t[0])
            inner = self._call_inner(state, me, [e for _, e in cand[:MAX_ENEMIES_INNER]], tick)
        if inner is None:
            self.skipped += 1
        inner_move = None
        if inner is not None:
            inner_move = inner.get('move')
            self._last_inner_move = inner_move
        else:
            inner_move = self._last_inner_move if self._last_inner is not None else None

        # ---- 走位 ----
        move = self._choose_move(state, me, grid, roy, inv, hp_frac, nearest, nearest_d,
                                 target, target_d, storm_out, storm_u, storm_target,
                                 storm_priority, kite, danger, loot, inner_move, near_count, tick)

        # ---- 瞄准 / 开火 ----
        aim, fire = self._choose_aimfire(state, me, const, grid, target, far_target, inner)
        if target is None:
            fire = False
        # 内层本 tick 有效：沿用其 aim/fire（保留各 bot 特色）；只有明显越界时修正
        if inner is not None:
            aim = inner['aim']
            fire = bool(inner['fire']) and target is not None
        # 兜底：没有内层输出时，用包装层 aim/fire（空档 tick 也保持响应）
        out = {'move': _clamp_move(move[0], move[1]), 'aim': _clamp(aim, 0.0, 360.0), 'fire': bool(fire)}
        return out

    # ---- 毒圈信息 ----
    def _storm_info(self, x, y, roy):
        storm = roy.get('storm') if isinstance(roy.get('storm'), dict) else {}
        safe = roy.get('safe_zone') if isinstance(roy.get('safe_zone'), dict) else {}
        nz = roy.get('next_zone') if isinstance(roy.get('next_zone'), dict) else {}

        def _circle(d, kx, ky, kr):
            return (_num(d.get('cx'), _num(storm.get('cx'), 0.0)),
                    _num(d.get('cy'), _num(storm.get('cy'), 0.0)),
                    _num(d.get('r'), _num(storm.get('r'), 0.0)),
                    d.get('in', storm.get('shrink_in')))

        scx, scy, sr, _ = _circle(safe, 'safe_cx', 'safe_cy', 'safe_r')
        if not sr:
            scx = _num(storm.get('safe_cx'), _num(storm.get('cx'), 0.0))
            scy = _num(storm.get('safe_cy'), _num(storm.get('cy'), 0.0))
            sr = _num(storm.get('safe_r'), _num(storm.get('r'), 0.0))
        ncx, ncy, nr, nin = _circle(nz, 'next_cx', 'next_cy', 'next_r')
        if not nr:
            ncx = _num(storm.get('next_cx'), scx)
            ncy = _num(storm.get('next_cy'), scy)
            nr = _num(storm.get('next_r'), 0.0)
        shrink_in = _num(nin, _num(storm.get('shrink_in'), 999.0))
        dmg = _num(storm.get('dmg'), 0.0)
        ds = math.hypot(x - scx, y - scy) if sr else 0.0
        dist_safe = _num(roy.get('dist_safe'), ds - sr) if roy.get('dist_safe') is not None else (ds - sr)
        outside = bool(roy.get('outside', False)) or (sr > 0.0 and ds > sr - 6.0)
        if sr <= 0.0 and not sr:
            outside = bool(roy.get('outside', False))
        next_out = bool(nr > 0.0 and math.hypot(x - ncx, y - ncy) > nr - SAFE_TARGET_MARGIN)
        # 目标：下一圈快缩/不在这圈 → 下一圈中心；否则当前安全区中心
        target = None
        if nr > 0.0 and (outside or next_out or shrink_in <= 10.0):
            target = (ncx, ncy)
        elif sr > 0.0:
            target = (scx, scy)
        elif nz or safe:
            target = (ncx, ncy) if nr > 0.0 else (scx, scy)
        # 紧急度：毒越痛越急；outside 最急；下一圈将排除自己按剩余时间递增
        u = 0.0
        if outside:
            u = _clamp(0.80 + 0.04 * dmg, 0.80, 1.0)
        elif next_out and nr > 0.0:
            if shrink_in <= 0.0:
                u = 0.95
            elif shrink_in <= 3.0:
                u = 0.88
            elif shrink_in <= 6.0:
                u = 0.70
            elif shrink_in <= 10.0:
                u = 0.50
            elif shrink_in <= 14.0:
                u = 0.32
        if sr > 0.0 and not outside and ds > sr * 0.86 and u < 0.30:
            u = 0.30
        if outside and isinstance(storm, dict) and storm.get('shrinking'):
            u = max(u, 0.9)
        return {'outside': outside, 'urgency': u, 'target': target, 'safe': (scx, scy, sr),
                'next': (ncx, ncy, nr, shrink_in), 'dmg': dmg, 'shrink_in': shrink_in,
                'next_out': next_out, 'dist_safe': dist_safe}

    # ---- 拾取评估 ----
    def _loot_priority(self, item, inv, hp_frac, now, dist):
        kind = _kind_of(item)
        tier = _tier_of(item)
        w = _num(inv.get('wpn'), 0)
        a = _num(inv.get('armor'), 0)
        sh = _num(inv.get('shield'), 0)
        eng = _num(inv.get('engine'), 0)
        med = _num(inv.get('medkits'), 0)
        sc = _num(inv.get('scope'), 0)
        bo = _num(inv.get('bounce'), 0)
        stim = _num(inv.get('stim_until'), 0)
        base = 0.0
        if kind == 'weapon':
            if tier > w:
                base = LOOT_BASE['weapon'] + tier * 4.0
        elif kind == 'armor':
            if tier > a:
                base = LOOT_BASE['armor'] + tier * 3.0
        elif kind == 'shield':
            if sh < 56.0:
                base = LOOT_BASE['shield'] + (10.0 if sh < 20.0 else 0.0)
        elif kind == 'medkit':
            if med < 3:
                base = LOOT_BASE['medkit'] + (12.0 if hp_frac < 0.6 else 0.0) + (6.0 if med < 1 else 0.0)
        elif kind == 'engine':
            if tier > eng:
                base = LOOT_BASE['engine'] + tier * 3.0
        elif kind == 'scope':
            if tier > sc:
                base = LOOT_BASE['scope'] + tier * 2.0
        elif kind == 'bounce':
            if tier > bo:
                base = LOOT_BASE['bounce'] + tier * 2.0
        elif kind == 'stim':
            if stim <= now and hp_frac < 0.85:
                base = LOOT_BASE['stim']
        else:
            base = 18.0                       # 未知类型：顺路可捡
        if base <= 0.0:
            return 0.0
        # 距离惩罚：太远的低优先级箱子宁可不要
        if dist > LOOT_RANGE:
            return 0.0
        return base - dist * 0.10

    def _best_loot(self, x, y, roy, inv, hp_frac, nearest_d, now):
        loot = roy.get('loot')
        if not isinstance(loot, list) or not loot:
            return None
        best = None
        best_sc = 0.0
        for it in loot:
            if not isinstance(it, dict) or 'x' not in it or 'y' not in it:
                continue
            d = math.hypot(_num(it.get('x')) - x, _num(it.get('y')) - y)
            if d > LOOT_RANGE:
                continue
            sc = self._loot_priority(it, inv, hp_frac, now, d)
            if sc <= 0.0:
                continue
            # 附近有敌但还很远：只顺路捡更近的；没有敌：按分数
            if nearest_d < 320.0 and d > 130.0:
                sc -= 25.0
            if sc > best_sc:
                best_sc = sc
                best = (it, d, sc)
        return best

    # ---- 内层调用 ----
    def _validate_inner(self, raw):
        if not isinstance(raw, dict):
            return None
        mv = raw.get('move')
        if not isinstance(mv, (list, tuple)) or len(mv) < 2:
            return None
        mx, my = _num(mv[0], float('nan')), _num(mv[1], float('nan'))
        if math.isnan(mx) or math.isnan(my):
            return None
        aim = raw.get('aim')
        if aim is None:
            return None
        aim = _num(aim, float('nan'))
        if math.isnan(aim):
            return None
        return {'move': _clamp_move(mx, my), 'aim': aim % 360.0, 'fire': bool(raw.get('fire', False))}

    def _call_inner(self, state, me, enemies, tick):
        if not self._use_inner or self._runner is None:
            return None
        # 浅拷贝视图：只替换 enemies/enemy/powerups，tanks/grid 保持全量引用（避免 GPT 系越界/深拷贝开销）
        view = dict(state)
        view['enemies'] = list(enemies[:MAX_ENEMIES_INNER])
        view['enemy'] = view['enemies'][0] if view['enemies'] else None
        view['powerups'] = []
        if 'allies' not in view:
            view['allies'] = []
        t0 = time.perf_counter()
        e0 = self._runner.errors
        raw = None
        exc = None
        try:
            raw = self._runner.decide(view)
        except Exception as ex:                       # BotRunner 一般自己吞异常；双保险
            exc = repr(ex)
        ms = (time.perf_counter() - t0) * 1000.0
        self.inner_calls += 1
        self._since_inner = 0
        self.ema_inner_ms = 0.8 * self.ema_inner_ms + 0.2 * ms
        self._update_interval()
        bad = exc is not None or self._runner.errors > e0 or raw is None
        out = None if bad else self._validate_inner(raw)
        if out is None:
            self.inner_errors += 1
            self.errors += 1
            self._last_err = exc or ('inner invalid/None: %r' % (type(raw).__name__,))
            return None
        self._last_inner = out
        self._last_inner_move = out['move']
        return out

    def _base_interval(self):
        """固定降频档位：只由 bot 类型决定（不读墙钟），保证同 seed 决策可复现。"""
        name = self.name or ''
        if name in GPT_HIGH_ROLES:
            return INTERVAL_GPT_HIGH
        if name.startswith('GPT-'):
            return INTERVAL_GPT
        return INTERVAL_CLASSIC

    def _update_interval(self):
        # 保持固定档位（EMA 仅用于 stats，不参与决策）；避免计时抖动导致同 seed 结果漂移
        self.interval = self._base_interval()

    # ---- 瞄准 / 开火 ----
    def _choose_aimfire(self, state, me, const, grid, target, far_target, inner):
        bspeed = _num(const.get('bullet_speed'), 520.0)
        turret_turn = _num(const.get('turret_turn'), 340.0)
        # 内层本 tick 有效 → 由调用方覆盖为 inner.aim/inner.fire；这里仍返回兜底值
        tgt = target or far_target
        if tgt is None:
            aim = _num(me.get('turret'), 0.0) % 360.0
            return aim, False
        d = math.hypot(_num(tgt.get('x')) - _num(me.get('x')), _num(tgt.get('y')) - _num(me.get('y')))
        # 兜底瞄准：预判 + 炮塔转向补偿（与经典 bot 同源的 tankkit.aim_for）
        try:
            aim = tk.aim_for(me, tgt, bspeed, 0.94, 0.55, turret_turn)
        except Exception:
            aim = tk.ang_to(_num(me.get('x')), _num(me.get('y')), _num(tgt.get('x')), _num(tgt.get('y')))
        aim = _num(aim, _num(me.get('turret'), 0.0)) % 360.0
        fire = False
        if target is not None and d <= FIRE_RANGE:
            fire = self._fallback_fire(me, tgt, aim, d, grid, const)
        return aim, fire

    def _fallback_fire(self, me, tgt, aim, d, grid, const):
        """无内层输出时的开火判定：先看遮挡（砖墙可打穿），再按落点误差容忍度。"""
        try:
            if isinstance(grid, list):
                blk = tk.first_block(grid, _num(me.get('x')), _num(me.get('y')),
                                     _num(tgt.get('x')), _num(tgt.get('y')))
                tile = blk[0] if isinstance(blk, (list, tuple)) and blk else 0
                if tile == 1:                          # 砖墙：近距打穿（若炮口已对准墙块）
                    bx, by = _num(blk[1] if len(blk) > 1 else tgt.get('x')), _num(blk[2] if len(blk) > 2 else tgt.get('y'))
                    waim = tk.ang_to(_num(me.get('x')), _num(me.get('y')), bx, by) % 360.0
                    if d <= 300.0 and abs(tk.adiff(_num(me.get('turret')), waim)) <= 8.0:
                        return True
                    return False
                if tile == 2 or tile == 3:             # 钢墙/水挡弹 → 不打
                    return False
            return bool(tk.shot_ok(me, tgt, aim, d, 11.0, 130.0, 6.0))
        except Exception:
            return False

    # ---- 走位 ----
    def _steer_to(self, state, tx, ty, fallback=None, dodge_w=2.0):
        me = state['me']
        grid = state.get('grid') if isinstance(state.get('grid'), list) else None
        mx, my = _num(me.get('x')), _num(me.get('y'))
        want = None
        if grid:
            try:
                want = self._mover.nav_dir(state, tx, ty)
            except Exception:
                want = None
        if want is None or (abs(want[0]) + abs(want[1]) < 1e-6):
            want = _norm(tx - mx, ty - my)
        fb = fallback if fallback is not None else want
        try:
            threats = tk.threat_bullets(me, state.get('bullets') or [])
        except Exception:
            threats = []
        if grid:
            try:
                ox, oy = tk.pick_move(grid, me, want, fb, threats, _num(me.get('speed'), 150.0), dodge_w)
                return [ox, oy]
            except Exception:
                pass
        return list(fallback or want)

    def _orbit_move(self, state, target, dist, side, dodge_w=2.0):
        me = state['me']
        grid = state.get('grid') if isinstance(state.get('grid'), list) else None
        try:
            if dist > 360.0:
                des = _norm(_num(target.get('x')) - _num(me.get('x')), _num(target.get('y')) - _num(me.get('y')))
            elif dist < 150.0:
                des = _norm(_num(me.get('x')) - _num(target.get('x')), _num(me.get('y')) - _num(target.get('y')))
            else:
                des = tk.orbit_dir(me, target, 210.0, side)
        except Exception:
            des = (0.0, 0.0)
        try:
            threats = tk.threat_bullets(me, state.get('bullets') or [])
        except Exception:
            threats = []
        if grid:
            try:
                ox, oy = tk.pick_move(grid, me, des, des, threats, _num(me.get('speed'), 150.0), dodge_w)
                return [ox, oy]
            except Exception:
                pass
        return list(des)

    def _kite_move(self, state, nearest, storm_target, inner_move=None):
        """残血/被围：远离最近敌人（+ 安全区方向），边退边打。"""
        me = state['me']
        mx, my = _num(me.get('x')), _num(me.get('y'))
        ex, ey = _num(nearest.get('x')), _num(nearest.get('y'))
        away = _norm(mx - ex, my - ey)
        if away == (0.0, 0.0):
            away = (1.0, 0.0)
        des = [away[0], away[1]]
        if storm_target is not None:
            safe_dir = _norm(storm_target[0] - mx, storm_target[1] - my)
            des = _blend(des, safe_dir, 0.65, 0.55)
        # 轻微侧移，避免一条直线被预判
        _sgn = 1.0 if (int(_num(state.get('tick'), 0)) // 30) % 2 == 0 else -1.0
        perp = (-away[1] * _sgn, away[0] * _sgn)
        des = _blend(des, perp, 1.0, 0.22)
        grid = state.get('grid') if isinstance(state.get('grid'), list) else None
        try:
            threats = tk.threat_bullets(me, state.get('bullets') or [])
        except Exception:
            threats = []
        if grid:
            try:
                ox, oy = tk.pick_move(grid, me, des, des, threats, _num(me.get('speed'), 150.0), 2.6)
                return [ox, oy]
            except Exception:
                pass
        return list(des)

    def _choose_move(self, state, me, grid, roy, inv, hp_frac, nearest, nearest_d, target, target_d,
                     storm_out, storm_u, storm_target, storm_priority, kite, danger,
                     loot, inner_move, near_count, tick):
        mx, my = _num(me.get('x')), _num(me.get('y'))
        # 1) 毒圈优先
        if storm_priority and storm_target is not None:
            mv = self._steer_to(state, storm_target[0], storm_target[1], fallback=inner_move, dodge_w=2.0)
            if (not storm_out) and inner_move is not None and storm_u < 0.85:
                mv = _blend(mv, inner_move, MOVE_BLEND_STORM, 1.0 - MOVE_BLEND_STORM)
            # 毒圈里别为了追人往回走；若在内层走位和毒圈之间，毒圈优先（上面已覆盖）
            return mv
        # 2) 残血/被围 → 风筝（往安全区/远离敌人）
        if kite and nearest is not None:
            mv = self._kite_move(state, nearest, storm_target, inner_move)
            return mv
        # 3) 拾取：没有近敌（或箱子极近）时去捡
        if loot is not None and (nearest is None or nearest_d > 380.0 or loot[1] <= 110.0):
            mv = self._steer_to(state, _num(loot[0].get('x')), _num(loot[0].get('y')), fallback=inner_move, dodge_w=2.0)
            if inner_move is not None and nearest is not None and nearest_d < 430.0:
                mv = _blend(mv, inner_move, 0.65, 0.35)
            return mv
        # 4) 有射程内敌人且状态健康：尽量沿用内层走位（保留各 bot 特色）
        if target is not None and not danger:
            if inner_move is not None and (abs(inner_move[0]) + abs(inner_move[1])) > 0.06:
                return list(inner_move)
            return self._orbit_move(state, target, target_d, 1.0, 2.0)
        if nearest is not None and not danger:
            # 敌人在射程外但可见：健康时靠近/绕圈（内层走位优先）
            if inner_move is not None and (abs(inner_move[0]) + abs(inner_move[1])) > 0.06:
                return list(inner_move)
            return self._orbit_move(state, nearest, nearest_d, 1.0, 2.0)
        # 5) 没有敌人：毒圈软提醒 / 去下一圈 / 巡逻；否则保留内层走位或静止
        if storm_target is not None and (storm_u > 0.0 or (nearest is None and hp_frac < 0.9)):
            return self._steer_to(state, storm_target[0], storm_target[1], fallback=inner_move, dodge_w=1.8)
        if inner_move is not None and (abs(inner_move[0]) + abs(inner_move[1])) > 0.06:
            return list(inner_move)
        if storm_target is not None:
            return self._steer_to(state, storm_target[0], storm_target[1], fallback=inner_move, dodge_w=1.6)
        return [0.0, 0.0]


# ---------------- 工厂 ----------------
def make_driver(meta, seed=0):
    """给 royale.py 用：meta 为 engine.get_bot(...) 的完整 meta（或 bot id 字符串）。"""
    if isinstance(meta, str):
        try:
            m = engine.get_bot(os.path.join(HERE, 'bots'), meta)
            meta = m or {'id': meta}
        except Exception:
            meta = {'id': meta}
    return RoyaleDriver(meta, seed=seed)


def make_drivers(metas, seed=0):
    """批量构造（seed 可按 index 错开；核心可自行决定）。"""
    out = []
    for i, m in enumerate(metas):
        out.append(make_driver(m, seed=(int(seed or 0) + i * 101)))
    return out


__all__ = ['RoyaleDriver', 'make_driver', 'make_drivers']
