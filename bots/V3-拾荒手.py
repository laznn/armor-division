# -*- coding: utf-8 -*-
"""低级道具流：优先冲向附近战场道具并顺带开火。"""
from v3_tactics import V3Driver

NAME = "V3-拾荒手"
TAG = "三代低级"
DESC = "低级道具流：优先冲向附近战场道具并顺带开火。"
COLOR = "#7edfb2"


class TankAI(V3Driver):
    role = 2

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d - hp * .3
