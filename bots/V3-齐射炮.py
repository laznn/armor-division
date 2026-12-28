# -*- coding: utf-8 -*-
"""低级火力：偏好瞄准剩余生命最少的敌方坦克。"""
from v3_tactics import V3Driver

NAME = "V3-齐射炮"
TAG = "三代低级"
DESC = "低级火力：偏好瞄准剩余生命最少的敌方坦克。"
COLOR = "#7edfb2"


class TankAI(V3Driver):
    role = 3

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -hp * 1.4 - d * .35
