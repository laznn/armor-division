# -*- coding: utf-8 -*-
"""中级工兵：主动击碎砖墙打开射界并压进推进。"""
from v3_tactics import V3Driver

NAME = "V3-破壁者"
TAG = "三代中级"
DESC = "中级工兵：主动击碎砖墙打开射界并压进推进。"
COLOR = "#78b5ff"


class TankAI(V3Driver):
    role = 5

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d * .8 - hp * .5
