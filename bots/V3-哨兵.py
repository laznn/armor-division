# -*- coding: utf-8 -*-
"""低级防守：偏向原地架枪，优先射击射程内目标。"""
from v3_tactics import V3Driver

NAME = "V3-哨兵"
TAG = "三代低级"
DESC = "低级防守：偏向原地架枪，优先射击射程内目标。"
COLOR = "#7edfb2"


class TankAI(V3Driver):
    role = 1

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d * 1.15
