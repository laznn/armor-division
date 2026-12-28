# -*- coding: utf-8 -*-
"""中级保排：紧贴残血友军护航，反击贴近的敌人。"""
from v3_tactics import V3Driver

NAME = "V3-盾卫者"
TAG = "三代中级"
DESC = "中级保排：紧贴残血友军护航，反击贴近的敌人。"
COLOR = "#78b5ff"


class TankAI(V3Driver):
    role = 7

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d * 1.1 - hp * .5
