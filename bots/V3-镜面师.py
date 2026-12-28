# -*- coding: utf-8 -*-
"""高级弹射：主动计算钢墙正面折射角并保持侧翼火力压制。"""
from v3_tactics import V3Driver

NAME = "V3-镜面师"
TAG = "三代高级"
DESC = "高级弹射：主动计算钢墙正面折射角并保持侧翼火力压制。"
COLOR = "#ff9d6e"


class TankAI(V3Driver):
    role = 9

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return 35 * min(3, lanes) + risk * 1.6 - hp * .55 - d * .25
