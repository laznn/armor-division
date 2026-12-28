# -*- coding: utf-8 -*-
"""低级突击：锁定最近敌人直线猛冲。"""
from v3_tactics import V3Driver

NAME = "V3-冲锋兵"
TAG = "三代低级"
DESC = "低级突击：锁定最近敌人直线猛冲。"
COLOR = "#7edfb2"


class TankAI(V3Driver):
    role = 0

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d
