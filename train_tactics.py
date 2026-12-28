# -*- coding: utf-8 -*-
"""训练人机战术：三档难度（简单/中等/困难），故意弱化，方便玩家练手。

目标：
  * 三档都弱于最基础的「游骑兵」；
  * 逐档增强：简单 < 中等 < 困难；
  * 玩家用鼠标瞄准（不预判）应该能打得过。

和正式 AI 的区别：故意走得慢、瞄准带随机误差、开火间隔长、会发呆、很少躲弹。
"""
import random

import tankkit as tk

LEVELS = {
    # speed: 移动速度比例；keep: 靠近到这个距离以内就停/绕；lead: 提前量系数
    # aim_err: 瞄准随机误差（度）；reaim: 每隔多少 tick 换一次误差
    # fire_tol: 炮口容差（度）；fire_gap: 最短开火间隔（tick）
    # dodge: 躲弹权重；orbit: 绕圈强度；idle_*: 发呆周期
    "easy": dict(speed=0.40, keep=215.0, lead=0.0, aim_err=16.0, reaim=110,
                 fire_tol=14.0, fire_gap=120, dodge=0.0, orbit=0.0,
                 idle_every=200, idle_len=75),
    "medium": dict(speed=0.56, keep=250.0, lead=0.55, aim_err=13.0, reaim=48,
                   fire_tol=9.5, fire_gap=74, dodge=0.75, orbit=0.55,
                   idle_every=420, idle_len=40),
    "hard": dict(speed=0.70, keep=205.0, lead=0.85, aim_err=7.5, reaim=30,
                 fire_tol=7.5, fire_gap=60, dodge=1.1, orbit=0.70,
                 idle_every=0, idle_len=0),
}


class Trainer:
    """训练人机基类；子类只写 level = 'easy' / 'medium' / 'hard'。"""
    level = "easy"

    def __init__(self):
        self.cfg = LEVELS.get(self.level, LEVELS["easy"])
        self.nav = tk.Mover()
        self.rng = random.Random(20261226 + sum(ord(ch) for ch in self.level))
        self.err = 0.0
        self.err_until = -1
        self.fire_at = 0
        self.side = 1
        self.side_until = 0

    def decide(self, s):
        me = s["me"]
        enemies = s["enemies"]
        if not enemies:
            return {"move": [0, 0], "aim": me["turret"], "fire": False}
        cfg = self.cfg
        tgt = min(enemies, key=lambda e: tk.dist(me, e))
        d = tk.dist(me, tgt)
        tick = s["tick"]

        # ---- 瞄准：带随机误差，隔一阵子“手抖”一次 ----
        if tick >= self.err_until:
            self.err = self.rng.uniform(-cfg["aim_err"], cfg["aim_err"])
            self.err_until = tick + cfg["reaim"]
        if cfg["lead"] > 0:
            base = tk.lead_aim(me, tgt, 500.0, cfg["lead"])
        else:
            base = tk.ang_to(me["x"], me["y"], tgt["x"], tgt["y"])
        aim = base + self.err

        # ---- 开火：炮口大致对上 + 冷却间隔 ----
        fire = False
        if abs(tk.adiff(me["turret"], aim)) <= cfg["fire_tol"] and tick >= self.fire_at:
            if self.level != "easy" and tk.ray_type(s["grid"], me["x"], me["y"],
                                                    tgt["x"], tgt["y"]) == 2:
                fire = False          # 别对着钢墙浪费子弹
            else:
                fire = True
                self.fire_at = tick + cfg["fire_gap"]

        # ---- 走路 ----
        if cfg["idle_every"] and (tick % cfg["idle_every"]) < cfg["idle_len"]:
            mx, my = 0.0, 0.0          # 发呆
        elif d > cfg["keep"]:
            ux, uy = self.nav.nav_dir(s, tgt["x"], tgt["y"])
            mx, my = ux * cfg["speed"], uy * cfg["speed"]
        elif d < cfg["keep"] * 0.62:
            ux, uy = self.nav.nav_dir(s, me["x"] + (me["x"] - tgt["x"]),
                                      me["y"] + (me["y"] - tgt["y"]))
            mx, my = ux * cfg["speed"] * 0.85, uy * cfg["speed"] * 0.85
        elif cfg["orbit"] > 0:
            if tick >= self.side_until:
                self.side = self.rng.choice((-1, 1))
                self.side_until = tick + self.rng.randint(80, 160)
            ox, oy = tk.orbit_dir(me, tgt, cfg["keep"] * 0.8, self.side)
            mx, my = ox * cfg["speed"] * cfg["orbit"], oy * cfg["speed"] * cfg["orbit"]
        else:
            # 简单档：够近就站定，偶尔往前挪两步
            if (tick % 150) < 40:
                ux, uy = self.nav.nav_dir(s, tgt["x"], tgt["y"])
                mx, my = ux * cfg["speed"] * 0.4, uy * cfg["speed"] * 0.4
            else:
                mx, my = 0.0, 0.0

        # ---- 躲弹：简单完全不躲；中等/困难只躲一点 ----
        if cfg["dodge"] > 0:
            dx, dy = tk.dodge(me, s["bullets"], s["my_idx"], radius=42.0,
                              weight=cfg["dodge"] * 0.9)
            mx += dx * 0.55
            my += dy * 0.55

        mx, my = tk.steer(s["grid"], me, mx, my)
        return {"move": [mx, my], "aim": aim, "fire": fire}
